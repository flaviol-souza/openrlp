#!/usr/bin/env bash
# m4a-switch-session.sh — M4a step 4: the runs of ONE BOOT of the cell-switch measurement (rules S4-3, S4-7).
#
# Boot 1 = repetitions 1-3 of T_HO 100 and 300 ms (interleaved 100, 300, 100, 300, ...): 6 runs.
# Boot 2 = repetitions 4-5: 4 runs. Start each boot on an EMPTY machine (browser closed), on AC power, no CPU pinning,
# after a host reboot (boot 2 refuses to start in the boot of boot 1). One new stack session per run.
# Before the runs (S4-7): check.sh must say ALL OK and the loopback calibration of the probe at 200 Hz, 30 s, must give
# an achieved rate within 1% of 200 Hz and a scheduling delay p99 <= 0.5 ms; otherwise the session stops, nothing is run.
# An instrument-invalid run is renamed DESCARTADA_<run> (never deleted) and repeated once as <run>b; a second failure
# is listed and the session goes on. At the end: tools/m4a-aggregate.py over every run of the prefix.
#
#   boot 1:  nohup tools/m4a-switch-session.sh 1 > results/m4a-switch-boot1.log 2>&1 &
#   boot 2 (after a reboot):  nohup tools/m4a-switch-session.sh 2 > results/m4a-switch-boot2.log 2>&1 &
# Usage: tools/m4a-switch-session.sh <1|2> [--dry-run] [prefix=m4a_sw_<date of boot 1>]  (prefix must be the same in boot 2)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
BOOT="${1:?usage: m4a-switch-session.sh <1|2> [--dry-run] [prefix]}"; shift
DRY=0; [ "${1:-}" = "--dry-run" ] && { DRY=1; shift; }
PFX="${1:-m4a_sw_$(date +%Y-%m-%d)}"
RES="$ROOT/results"
case "$BOOT" in 1) REPS="1 2 3" ;; 2) REPS="4 5" ;; *) echo "boot must be 1 or 2"; exit 1 ;; esac

schedule() { local r t; for r in $REPS; do for t in 100 300; do echo "$t $r"; done; done; }
if [ "$DRY" = 1 ]; then
  n=0; while read -r t r; do echo "${PFX}_t${t}_${r}  (T_HO ${t} ms, repetition ${r})"; n=$((n+1)); done < <(schedule); echo "$n runs"; exit 0
fi

mkdir -p "$RES"
"$ROOT/tools/run-meta.sh" --check-ac || exit 1
[ -z "$C2_CPUSET_NET$C2_CPUSET_SIM" ] || { echo "CPU pinning is not used from M4a on"; exit 1; }
THIS_BOOT="$(cat /proc/sys/kernel/random/boot_id)"
[ ! -e "$RES/${PFX}_boot${BOOT}.txt" ] || { echo "$RES/${PFX}_boot${BOOT}.txt exists: names are never reused"; exit 1; }
if [ "$BOOT" = 2 ]; then
  [ -f "$RES/${PFX}_boot1.txt" ] || { echo "boot 1 of prefix $PFX not found"; exit 1; }
  grep -q "^boot_id=$THIS_BOOT\$" "$RES/${PFX}_boot1.txt" && { echo "same boot as boot 1: reboot the host first"; exit 1; }
fi

wait_drone() { for _ in $(seq 1 120); do docker logs drone 2>&1 | grep "Startup script returned successfully" >/dev/null && break; sleep 1; done; sleep 10; }

echo "### $(date -Is) boot $BOOT: bring-up, check.sh and calibration"
# Kernel modules are lost at every reboot: load them here (host/load-modules.sh is idempotent and aborts on a
# module built for another kernel), then check again.
# Read /proc/modules directly: `lsmod | grep -q` fails under `set -o pipefail` when grep exits early and lsmod gets
# SIGPIPE (exit 141), which made a loaded module look missing.
mod_loaded() { grep -q "^$1 " /proc/modules; }
if ! mod_loaded gtp5g || ! mod_loaded sctp; then
  echo "loading kernel modules (host/load-modules.sh)"
  "$ROOT/host/load-modules.sh" > "$RES/${PFX}_boot${BOOT}_modules.log" 2>&1 \
    || { echo "host/load-modules.sh failed: see $RES/${PFX}_boot${BOOT}_modules.log; nothing was run"; exit 1; }
fi
for m in gtp5g sctp; do
  mod_loaded "$m" || { echo "kernel module $m is still not loaded; nothing was run"; exit 1; }
done
UPLOG="$RES/${PFX}_boot${BOOT}_up.log"
RUN_NAME="${PFX}_boot${BOOT}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
"$ROOT/compose/up.sh" > "$UPLOG" 2>&1 || { echo "up.sh failed: see $UPLOG; nothing was run"; exit 1; }
wait_drone
"$ROOT/compose/check.sh" > "$RES/${PFX}_boot${BOOT}_check.txt" 2>&1
tail -2 "$RES/${PFX}_boot${BOOT}_check.txt" | grep "ALL OK" >/dev/null || { echo "check.sh is not ALL OK: see $RES/${PFX}_boot${BOOT}_check.txt"; exit 1; }
docker exec gcs sh -c 'python3 /tools/c2probe.py server --port 15999 >/dev/null 2>&1 & sleep 1; python3 /tools/c2probe.py client --dst 127.0.0.1 --port 15999 --rate 200 --size 100 --duration 30; rc=$?; kill %1; exit $rc' \
  > "$RES/${PFX}_boot${BOOT}_calibration.txt" 2>&1
CAL_RC=$?
python3 - "$RES/${PFX}_boot${BOOT}_calibration.txt" "$CAL_RC" <<'PYEOF'
import re, sys
t = open(sys.argv[1]).read()
dev = float(re.search(r"deviation=([\d.]+)%", t).group(1))
late = float(re.search(r"scheduling_delay p99=([\d.]+)", t).group(1))
ok = sys.argv[2] == "0" and dev <= 1.0 and late <= 0.5
print(f"calibration 200 Hz loopback: rate deviation {dev:.2f}% (limit 1%), scheduling delay p99 {late:.3f} ms (limit 0.5): {'OK' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
PYEOF
[ $? = 0 ] || { echo "calibration failed: stop and report (S4-7); nothing was run"; exit 1; }
# The boot marker is written only after the preflight passed: a failed preflight does not use up the prefix.
echo "boot_id=$THIS_BOOT" > "$RES/${PFX}_boot${BOOT}.txt"

while read -r T R <&3; do
  for ATTEMPT in "" b; do
    RUN="${PFX}_t${T}_${R}${ATTEMPT}"
    echo "########## $RUN (T_HO ${T} ms): new session"
    RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
    "$ROOT/compose/up.sh" >> "$UPLOG" 2>&1 || { echo "up.sh failed before $RUN: see $UPLOG"; exit 1; }
    wait_drone
    "$ROOT/tools/m4a-switch.sh" "$RUN" "$T"
    if [ $? = 0 ]; then break; fi
    echo "### $RUN instrument-invalid: renamed DESCARTADA_$RUN (kept)"
    mv "$RES/$RUN" "$RES/DESCARTADA_$RUN"
    [ ! -d "$ROOT/data/manifests/$RUN" ] || mv "$ROOT/data/manifests/$RUN" "$ROOT/data/manifests/DESCARTADA_$RUN"
  done
done 3< <(schedule)

RUN_NAME="${PFX}_boot${BOOT}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1
# ls | grep kept as in the published runs: a glob would change the no-match case (literal pattern) and was not proved equivalent.
# shellcheck disable=SC2010
mapfile -t ALL < <(ls -d "$RES/${PFX}"_t*_[0-9]* 2>/dev/null | grep -v "_down_")
python3 "$ROOT/tools/m4a-aggregate.py" "$RES/${PFX}_boot${BOOT}_aggregate.md" "${ALL[@]}" | tail -12
cp "$RES/${PFX}_boot${BOOT}_aggregate.md" "$RES/${PFX}_boot${BOOT}.txt" "$RES/${PFX}_boot${BOOT}_calibration.txt" "$RES/${PFX}_boot${BOOT}_check.txt" "$ROOT/data/manifests/"
echo "### $(date -Is) boot $BOOT done"
