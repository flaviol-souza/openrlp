#!/usr/bin/env bash
# demo-down.sh — stops the QGroundControl demo (item 10): stops the relay in gcs, then the stack.
# Usage: tools/demo-down.sh [--keep-stack]    --keep-stack: stop only the relay
# After it, bring the normal profile up (./compose/up.sh) and check it (./compose/check.sh) before any measurement.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEEP=0; [ "${1:-}" = "--keep-stack" ] && KEEP=1
say() { echo "[demo $(date +%H:%M:%S)] $*"; }
if docker inspect gcs >/dev/null 2>&1; then
  # SIGTERM to every relay process (the slim image has no kill/pkill); the relay removes its marker on exit
  docker exec gcs python3 -c '
import os, signal
for p in os.listdir("/proc"):
    if p.isdigit() and p != str(os.getpid()):
        try:
            cmd = open(f"/proc/{p}/cmdline", "rb").read()
        except OSError:
            continue
        if b"qgc-relay.py" in cmd or b"c2probe.py" in cmd:
            os.kill(int(p), signal.SIGTERM)
' || true
  for _ in $(seq 1 20); do docker exec gcs test -e /tmp/demo_on || break; sleep 0.5; done
  if docker exec gcs test -e /tmp/demo_on; then
    say "WARNING: /tmp/demo_on still present; removing it"; docker exec gcs rm -f /tmp/demo_on
  fi
  say "relay stopped: $(docker exec gcs tail -1 /tmp/relay.log 2>/dev/null || echo 'no log')"
  docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1 || true   # demo cells, if any
  docker exec drone python3 -c 'import os, signal
for p in os.listdir("/proc"):
    if p.isdigit() and p != str(os.getpid()):
        try:
            cmd = open(f"/proc/{p}/cmdline", "rb").read()
        except OSError:
            continue
        if b"c2probe.py" in cmd:
            os.kill(int(p), signal.SIGTERM)' >/dev/null 2>&1 || true   # demo probe sender
fi
if [ "$KEEP" = 0 ]; then
  RUN_NAME="demo_$(date -u +%Y%m%dT%H%M%SZ)_down" "$ROOT/compose/down.sh" >/dev/null 2>&1 || true
  say "stack down. Normal profile: ./compose/up.sh && ./compose/check.sh"
fi
