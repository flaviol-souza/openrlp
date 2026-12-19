#!/usr/bin/env bash
# demo-up.sh — QGroundControl demo (item 10). NOT a measurement: never measure while it runs.
#
# Brings up a fresh stack with the chosen C2 telemetry profile, requires check.sh ALL OK, then starts
# tools/demo/qgc-relay.py inside gcs. The drone's MAVLink still reaches the GCS only through 5G; the relay, on the
# ground side after the UPF, forwards it to QGC on this host (UDP 14550 on the dn bridge) and QGC's commands back.
# While the demo is on, tools/run-meta.sh --check-ac makes every measuring tool refuse to start.
#
# Usage: tools/demo-up.sh [--telemetry PROFILE] [--cells 1|2] [--home ita|px4|LAT,LON,ALT]
#   --telemetry px4-default (default)  the PX4 SITL lab streams, about 124 kb/s: smooth display, NOT conformant
#               waypoints-pilot        1 Hz, waypoints + landed state and attitude (what a pilot display needs)
#               waypoints              the measured 3-message 1 Hz profile: QGC cannot show the flight state
#               stick                  direct stick steering streams (stress profile; not conformant without video)
#   --cells 2   two cells (cellctl setup, 100 Mb/s each: the only effect of a switch is its window); then
#               tools/demo-switch.sh plan|long makes the switches
#   --home      world origin: ita (default; ITA, Sao Jose dos Campos, in front of the Computer Science building,
#               -23.209581,-45.875311, alt 646 m = SBSJ airport elevation, confirmed 2026-12-19), px4 (PX4 default
#               origin, as in every measurement), or LAT,LON,ALT
# Then open QGroundControl on this host: it connects by itself on UDP 14550. Monitor: tools/demo/c2-monitor.py
# Logs of the demo: results/demo_<UTC stamp>/ (relay.log, cell logs). Stop: tools/demo-down.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEL=px4-default; CELLS=1; HOME_ARG=ita
usage() { echo "usage: $0 [--telemetry px4-default|waypoints-pilot|waypoints|stick] [--cells 1|2] [--home ita|px4|LAT,LON,ALT]" >&2; exit 2; }
while [ $# -gt 0 ]; do
  case "$1" in
    --telemetry) TEL="${2:?--telemetry needs a profile}"; shift 2 ;;
    --cells) CELLS="${2:?}"; shift 2 ;;
    --home) HOME_ARG="${2:?}"; shift 2 ;;
    *) usage ;;
  esac
done
case "$TEL" in px4-default|waypoints-pilot|waypoints|stick) ;; *) echo "unknown telemetry profile: $TEL" >&2; exit 2 ;; esac
case "$CELLS" in 1|2) ;; *) usage ;; esac
case "$HOME_ARG" in
  ita) export PX4_HOME_LAT=-23.209581 PX4_HOME_LON=-45.875311 PX4_HOME_ALT=646 ;;
  px4) unset PX4_HOME_LAT PX4_HOME_LON PX4_HOME_ALT ;;
  *,*,*) IFS=, read -r PX4_HOME_LAT PX4_HOME_LON PX4_HOME_ALT <<< "$HOME_ARG"; export PX4_HOME_LAT PX4_HOME_LON PX4_HOME_ALT ;;
  *) usage ;;
esac
say() { echo "[demo $(date +%H:%M:%S)] $*"; }
die() { say "STOP: $*"; exit 1; }

# no measurement may be running
if pgrep -f 'm3-step.sh|m3-repeat.sh|m3-boot2-session.sh|m4a-gap-run.sh|m4a-.*session.sh|artifact-test.sh|quiet-session.sh|perf-ab.sh' >/dev/null; then
  die "a measurement tool is running; the demo changes the C2 traffic"
fi
[ -d /sys/module/gtp5g ] || die "gtp5g not loaded: run ./host/load-modules.sh first"

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
DEMO="demo_$STAMP"
mkdir -p "$ROOT/results/$DEMO"
say "fresh stack, telemetry profile $TEL, cells $CELLS, home $HOME_ARG${PX4_HOME_LAT:+ ($PX4_HOME_LAT,$PX4_HOME_LON,$PX4_HOME_ALT)}"
RUN_NAME="demo_${STAMP}_down_before" "$ROOT/compose/down.sh" >/dev/null 2>&1 || true
C2_TELEMETRY_PROFILE="$TEL" "$ROOT/compose/up.sh" > "/tmp/demo_${STAMP}_up.log" 2>&1 || die "up.sh failed (/tmp/demo_${STAMP}_up.log)"
for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
sleep 10
C2_TELEMETRY_PROFILE="$TEL" "$ROOT/compose/check.sh" > "/tmp/demo_${STAMP}_check.txt" 2>&1 \
  || die "check.sh not ALL OK (/tmp/demo_${STAMP}_check.txt)"
say "check.sh ALL OK"

NET=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' gcs)
GCS_DN_IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' gcs)
HOST_IP=$(docker network inspect -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}' "$NET")
[ -n "$HOST_IP" ] || die "no gateway on the gcs network $NET"
docker exec -d gcs sh -c "exec python3 /tools/demo/qgc-relay.py --host $HOST_IP --log /results/$DEMO/relay.log > /tmp/relay.log 2>&1"
for _ in $(seq 1 20); do docker exec gcs test -e /tmp/demo_on && break; sleep 0.5; done
docker exec gcs test -e /tmp/demo_on || die "relay did not start (docker exec gcs cat /tmp/relay.log)"
docker exec gcs sh -c "echo $DEMO > /tmp/demo_dir"
# downlink C2 probe for the monitor's gap panel (the claim I instrument, one-way, 50 Hz, 100 B, about 40 kb/s):
# 1 Hz telemetry cannot show a 300 ms gap against R = 1 s. Demo only; stopped by demo-down.
DRONE_IP=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {split($4,a,"/"); print a[1]; exit}')
docker exec -d gcs sh -c "exec python3 /tools/c2probe.py recv --port 15002 --duration 14400 --out /results/$DEMO/d2g_recv.csv > /results/$DEMO/d2g_recv.txt 2>&1"
sleep 1
docker exec -d drone sh -c "exec python3 /tools/c2probe.py send --dst $GCS_DN_IP --port 15002 --rate 50 --size 100 --duration 14400 > /tmp/demo_probe_send.txt 2>&1"
echo "probe=d2g 50Hz 100B drone=$DRONE_IP" >> "$ROOT/results/$DEMO/probe.txt"
if [ "$CELLS" = 2 ]; then
  UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{split($4,a,"/"); print a[1]}')
  docker exec cell python3 /tools/cellctl.py setup --cells 2 --ue-ip "$UE_RAN_IP@1" \
    --rate-down 100000000 --rate-up 100000000 > "$ROOT/results/$DEMO/cell_setup.txt" 2>&1 \
    || die "cellctl setup failed (results/$DEMO/cell_setup.txt)"
  echo "1" > "$ROOT/results/$DEMO/serving_cell"
  say "2 cells at 100 Mb/s, UE $UE_RAN_IP in cell 1. Switches: tools/demo-switch.sh plan | long"
fi
{
  echo "stamp=$STAMP telemetry=$TEL cells=$CELLS home=$HOME_ARG lat=${PX4_HOME_LAT:-} lon=${PX4_HOME_LON:-} alt=${PX4_HOME_ALT:-}"
  echo "git_commit=$(git -C "$ROOT" rev-parse HEAD) git_dirty=$(git -C "$ROOT" status --porcelain | wc -l)"
  docker logs drone 2>&1 | grep -E 'telemetry profile|world origin' || true
} > "$ROOT/results/$DEMO/demo.txt"
say "demo logs: results/$DEMO/"
say "DEMO ON: telemetry $TEL; relay gcs:14550 <-> QGC at $HOST_IP:14550 (this host)"
say "open QGroundControl now; it connects by itself on UDP 14550. Relay log: docker exec gcs cat /tmp/relay.log"
say "stop: tools/demo-down.sh   (measuring tools refuse to run until then)"
