#!/usr/bin/env bash
# demo-up.sh — QGroundControl demo (item 10). NOT a measurement: never measure while it runs.
#
# Brings up a fresh stack with the chosen C2 telemetry profile, requires check.sh ALL OK, then starts
# tools/demo/qgc-relay.py inside gcs. The drone's MAVLink still reaches the GCS only through 5G; the relay, on the
# ground side after the UPF, forwards it to QGC on this host (UDP 14550 on the dn bridge) and QGC's commands back.
# While the demo is on, tools/run-meta.sh --check-ac makes every measuring tool refuse to start.
#
# Usage: tools/demo-up.sh [--telemetry px4-default|waypoints|stick]
#   px4-default (default)  the PX4 SITL lab streams, about 124 kb/s: smooth display, NOT conformant to TS 22.125
#   waypoints              the conformant steer-to-waypoints profile, about 1 kb/s, 1 Hz: what the pilot sees
#                          under the standard's conditions
#   stick                  direct stick steering streams (stress profile; not conformant without video)
# Then open QGroundControl on this host: it connects by itself on UDP 14550. Stop: tools/demo-down.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEL=px4-default
while [ $# -gt 0 ]; do
  case "$1" in
    --telemetry) TEL="${2:?--telemetry needs a profile}"; shift 2 ;;
    *) echo "usage: $0 [--telemetry px4-default|waypoints|stick]" >&2; exit 2 ;;
  esac
done
case "$TEL" in px4-default|waypoints|stick) ;; *) echo "unknown telemetry profile: $TEL" >&2; exit 2 ;; esac
say() { echo "[demo $(date +%H:%M:%S)] $*"; }
die() { say "STOP: $*"; exit 1; }

# no measurement may be running
if pgrep -f 'm3-step.sh|m3-repeat.sh|m3-boot2-session.sh|m4a-gap-run.sh|m4a-.*session.sh|artifact-test.sh|quiet-session.sh|perf-ab.sh' >/dev/null; then
  die "a measurement tool is running; the demo changes the C2 traffic"
fi
[ -d /sys/module/gtp5g ] || die "gtp5g not loaded: run ./host/load-modules.sh first"

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
say "fresh stack, telemetry profile $TEL"
RUN_NAME="demo_${STAMP}_down_before" "$ROOT/compose/down.sh" >/dev/null 2>&1 || true
C2_TELEMETRY_PROFILE="$TEL" "$ROOT/compose/up.sh" > "/tmp/demo_${STAMP}_up.log" 2>&1 || die "up.sh failed (/tmp/demo_${STAMP}_up.log)"
for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
sleep 10
C2_TELEMETRY_PROFILE="$TEL" "$ROOT/compose/check.sh" > "/tmp/demo_${STAMP}_check.txt" 2>&1 \
  || die "check.sh not ALL OK (/tmp/demo_${STAMP}_check.txt)"
say "check.sh ALL OK"

NET=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' gcs)
HOST_IP=$(docker network inspect -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}' "$NET")
[ -n "$HOST_IP" ] || die "no gateway on the gcs network $NET"
docker exec -d gcs sh -c "exec python3 /tools/demo/qgc-relay.py --host $HOST_IP > /tmp/relay.log 2>&1"
for _ in $(seq 1 20); do docker exec gcs test -e /tmp/demo_on && break; sleep 0.5; done
docker exec gcs test -e /tmp/demo_on || die "relay did not start (docker exec gcs cat /tmp/relay.log)"
say "DEMO ON: telemetry $TEL; relay gcs:14550 <-> QGC at $HOST_IP:14550 (this host)"
say "open QGroundControl now; it connects by itself on UDP 14550. Relay log: docker exec gcs cat /tmp/relay.log"
say "stop: tools/demo-down.sh   (measuring tools refuse to run until then)"
