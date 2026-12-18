#!/usr/bin/env bash
# install-ubuntu2204.sh — from a fresh Ubuntu 22.04 (native or full VM) to "ALL OK" and a flying smoke test.
#
# Run it from the cloned repository, as a normal user with sudo rights:
#   git clone --recurse-submodules https://github.com/flaviol-souza/uas-c2-5g-testbed.git
#   cd uas-c2-5g-testbed && ./host/install-ubuntu2204.sh
#   ./host/install-ubuntu2204.sh --preflight-only     (only checks the machine; changes nothing)
#
# Stages (each timed; full log and summary in results/install_<UTC time>.log):
#   0 preflight   Ubuntu 22.04 x86_64, real kernel (not WSL), AVX (MongoDB 4.4), disk, CPU/RAM sizing
#   1 kernel      the HWE 6.8 kernel is required (dkms.conf builds gtp5g with gcc-12, the compiler of the 22.04
#                 HWE 6.8 kernel). If another kernel runs, the HWE kernel is installed and the script asks for a
#                 reboot (exit 2); run it again after the reboot.
#   2 apt         git, curl, ca-certificates, python3, linux-headers-$(uname -r); skipped if all are installed. A failing
#                 apt-get update (e.g. an unrelated broken repository) is a warning; only a failed install is fatal
#   3 docker      Docker Engine + Compose v2 plugin from Docker's apt repository (if missing); user in group docker
#   4 submodule   git submodule update --init --recursive (free5gc-compose v4.3.0)
#   5 gtp5g       host/dkms-register-gtp5g.sh (skipped if the DKMS module for this kernel exists)
#   6 modules     host/load-modules.sh (sctp, gtp5g, tc modules)
#   7 stack       compose/up.sh (pulls ~4.5 GB of images on the first run), waits for PX4
#   8 check       compose/check.sh must print ALL OK
#   9 smoke       docker exec gcs python3 /gcs/smoke_test.py must print SMOKE TEST PASSED (takes off and lands)
# Stages 5-9 need the docker group; a new group membership is used at once through `sg docker`, no new login.
# The stack is left running at the end; stop it with ./compose/down.sh.
# Security: membership in the docker group is equivalent to root on the host (see README, "Security note").
# shellcheck disable=SC2024  # the log belongs to the user: redirects as the user, not through sudo, are intended
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p results
LOG="${C2_INSTALL_LOG:-$ROOT/results/install_$(date -u +%Y%m%dT%H%M%SZ).log}"
export C2_INSTALL_LOG="$LOG"
# Minimum = tested on a clean VM (2026-12-18, logbook): the install itself used about 9 GB of disk.
# Recommended = the sizing of the lab host's measurements.
MIN_DISK_GB=20; MIN_CPUS=4; MIN_RAM_GB=8
REC_DISK_GB=40; REC_CPUS=8; REC_RAM_GB=16

log() { echo "[install $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
die() { log "FAIL: $*"; log "RESULT: FAIL (see $LOG)"; exit 1; }
stage() { STAGE_NAME="$1"; STAGE_T0=$(date +%s); log "=== stage $1"; }
# apt-get update fails if ANY configured repository is broken, even one unrelated to the testbed (a real case on the
# lab host: a third-party repository without a Release file). That is only a warning here: what matters is whether
# the packages we need install, which apt_install checks.
apt_update() {
  local out
  if out=$(sudo apt-get update -qq 2>&1); then echo "$out" >> "$LOG"; return 0; fi
  echo "$out" >> "$LOG"
  log "WARNING: apt-get update reported errors (broken or unrelated repositories); continuing. Errors:"
  echo "$out" | grep '^E:' | sed 's/^/    /' | tee -a "$LOG"
}
apt_install() {  # apt_install <what> <pkg>...: fatal only if the needed packages cannot be installed
  local what="$1"; shift
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >> "$LOG" 2>&1 && return 0
  die "$what could not be installed ($*). If apt-get update warned about a broken repository above, disable that
     repository (move its file out of /etc/apt/sources.list.d/) or fix the network, then run this script again"
}
pkg_missing() { local p; for p in "$@"; do dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || echo "$p"; done; }

stage_done() { local dt=$(( $(date +%s) - STAGE_T0 )); log "--- stage $STAGE_NAME done in ${dt} s"; echo "stage_s $STAGE_NAME $dt" >> "$LOG"; }

# ---------------------------------------------------------------- stages that need the docker group (5-9)
docker_stages() {
  local K; K="$(uname -r)"
  stage 5-gtp5g
  if [ -f "/lib/modules/$K/updates/dkms/gtp5g.ko" ]; then
    log "gtp5g DKMS module for $K exists: skipping registration"
  else
    ./host/dkms-register-gtp5g.sh 2>&1 | tee -a "$LOG" || die "gtp5g DKMS registration"
  fi
  stage_done
  stage 6-modules
  ./host/load-modules.sh 2>&1 | tee -a "$LOG" || die "loading kernel modules"
  stage_done
  stage 7-stack
  ./compose/up.sh >> "$LOG" 2>&1 || die "compose/up.sh (last lines of $LOG show why)"
  log "waiting for PX4 (up to 180 s)..."
  local i
  for i in $(seq 1 180); do
    docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break
    sleep 1
  done
  [ "$i" -lt 180 ] || die "PX4 did not report startup in 180 s (docker logs drone)"
  sleep 10
  stage_done
  stage 8-check
  { ./compose/check.sh 2>&1 || true; } | tee -a "$LOG" | tail -1
  tail -2 "$LOG" | grep -q "ALL OK" || die "compose/check.sh is not ALL OK"
  stage_done
  stage 9-smoke
  { docker exec gcs timeout -s KILL 600 python3 /gcs/smoke_test.py 2>&1 || true; } | tee -a "$LOG" | tail -1
  grep -q "SMOKE TEST PASSED" <(tail -3 "$LOG") || die "smoke test did not pass"
  stage_done
  {
    echo "versions: kernel=$K docker=$(docker version -f '{{.Server.Version}}') compose=$(docker compose version --short)"
    echo "versions: gtp5g=$(modinfo -F version gtp5g 2>/dev/null || echo ?) submodule=$(git submodule status | awk '{print $1}')"
    echo "versions: repo=$(git rev-parse HEAD)$(git diff --quiet || echo -dirty)"
  } | tee -a "$LOG"
}

if [ "${1:-}" = "--docker-stages" ]; then docker_stages; exit 0; fi
PREFLIGHT_ONLY=0; [ "${1:-}" = "--preflight-only" ] && PREFLIGHT_ONLY=1
T_START=$(date +%s)
log "uas-c2-5g-testbed installer, repo $(git rev-parse --short HEAD 2>/dev/null || echo '?'), log $LOG"

# ---------------------------------------------------------------- 0 preflight
stage 0-preflight
. /etc/os-release
[ "${ID:-}" = ubuntu ] && [ "${VERSION_ID:-}" = "22.04" ] || die "Ubuntu 22.04 required (found ${PRETTY_NAME:-unknown})"
[ "$(uname -m)" = x86_64 ] || die "x86_64 required (found $(uname -m))"
if grep -qi microsoft /proc/version || [ -e /.dockerenv ]; then die "WSL or a container: gtp5g needs a real kernel (native or full VM)"; fi
grep -qw avx /proc/cpuinfo || die "the CPU exposes no AVX (MongoDB 4.4). In a VM, use CPU mode host-passthrough"
CPUS=$(nproc); RAM_GB=$(( $(awk '/MemTotal/ {print $2}' /proc/meminfo) / 1024 / 1024 ))
DISK_DIR=/var/lib/docker; [ -d "$DISK_DIR" ] || DISK_DIR=/var/lib
DISK_GB=$(( $(df -Pk "$DISK_DIR" | awk 'NR==2 {print $4}') / 1024 / 1024 ))
log "machine: $PRETTY_NAME, kernel $(uname -r), virt=$(systemd-detect-virt 2>/dev/null || true), $CPUS vCPU, ${RAM_GB} GB RAM, ${DISK_GB} GB free on $DISK_DIR"
# MemTotal is below the nominal RAM size (an 8 GB VM shows 7 GB), hence the "- 1"
[ "$DISK_GB" -ge "$MIN_DISK_GB" ] || die "need >= $MIN_DISK_GB GB free on $DISK_DIR (the install uses about 9 GB; results grow)"
[ "$DISK_GB" -ge "$REC_DISK_GB" ] || log "WARNING: ${DISK_GB} GB free < $REC_DISK_GB GB recommended (room for results and rebuilds)"
if [ "$CPUS" -lt "$MIN_CPUS" ]; then log "WARNING: $CPUS vCPU < $MIN_CPUS, below the tested minimum: the stack may not come up"
elif [ "$CPUS" -lt "$REC_CPUS" ]; then log "WARNING: $CPUS vCPU < $REC_CPUS recommended; the stack runs, but timing results are not comparable"; fi
if [ "$RAM_GB" -lt $((MIN_RAM_GB - 1)) ]; then log "WARNING: ${RAM_GB} GB RAM < $MIN_RAM_GB GB, below the tested minimum"
elif [ "$RAM_GB" -lt $((REC_RAM_GB - 1)) ]; then log "WARNING: ${RAM_GB} GB RAM < $REC_RAM_GB GB recommended"; fi
sudo -n true 2>/dev/null || [ "$PREFLIGHT_ONLY" = 1 ] || log "sudo may ask for your password (only if something must be installed)"
stage_done
if [ "$PREFLIGHT_ONLY" = 1 ]; then log "RESULT: preflight OK (nothing changed)"; exit 0; fi

# ---------------------------------------------------------------- 1 kernel
stage 1-kernel
case "$(uname -r)" in
  6.8.*-generic) log "kernel $(uname -r): HWE 6.8, OK" ;;
  *)
    log "kernel $(uname -r) is not the 22.04 HWE 6.8 kernel: installing linux-generic-hwe-22.04"
    apt_update
    apt_install "the HWE kernel" linux-generic-hwe-22.04
    log "REBOOT NEEDED: run sudo reboot, then run ./host/install-ubuntu2204.sh again (stages already done are skipped)"
    exit 2 ;;
esac
stage_done

# ---------------------------------------------------------------- 2 apt
stage 2-apt
NEED=(git curl ca-certificates python3 "linux-headers-$(uname -r)")
mapfile -t MISSING < <(pkg_missing "${NEED[@]}")
if [ "${#MISSING[@]}" -eq 0 ]; then
  log "all host packages present (${NEED[*]}): apt not needed"
else
  log "installing: ${MISSING[*]}"
  apt_update
  apt_install "host packages" "${MISSING[@]}"
fi
stage_done

# ---------------------------------------------------------------- 3 docker
stage 3-docker
if docker compose version >/dev/null 2>&1 || sudo docker compose version >/dev/null 2>&1; then
  log "Docker with Compose v2 present: $(docker version -f '{{.Server.Version}}' 2>/dev/null || sudo -n docker version -f '{{.Server.Version}}' 2>/dev/null || echo 'version visible after the docker group is active')"
else
  log "installing Docker Engine + Compose plugin from download.docker.com"
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc || die "Docker GPG key"
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  apt_update
  apt_install "Docker" docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl is-active --quiet docker || sudo systemctl enable --now docker >> "$LOG" 2>&1 || die "starting the Docker daemon"
if ! id -nG "$USER" | tr ' ' '\n' | grep -qx docker; then
  sudo usermod -aG docker "$USER" || die "adding $USER to group docker"
  log "added $USER to group docker (equivalent to root on this host; see README)"
fi
stage_done

# ---------------------------------------------------------------- 4 submodule
stage 4-submodule
git submodule update --init --recursive >> "$LOG" 2>&1 || die "git submodule update"
[ -f third_party/free5gc-compose/docker-compose.yaml ] || die "free5gc-compose submodule is empty"
stage_done

# ---------------------------------------------------------------- 5-9 with the docker group active
if docker info >/dev/null 2>&1; then
  "$0" --docker-stages || exit 1
else
  sg docker -c "\"$0\" --docker-stages" || exit 1
fi
T_TOTAL=$(( $(date +%s) - T_START ))
log "RESULT: PASS — ALL OK and SMOKE TEST PASSED; total $((T_TOTAL / 60)) min $((T_TOTAL % 60)) s in this invocation"
if docker info >/dev/null 2>&1; then
  log "the stack is running; stop it with ./compose/down.sh"
else
  log "the stack is running. This shell is not yet in group docker: log out and back in (or run: newgrp docker),"
  log "then stop it with ./compose/down.sh"
fi
