#!/usr/bin/env bash
# m4a-r3-session.sh — R3 functional regression of the new phase-2 actuator.
# Fixed by the V2 preregistration in logbook.md (2026-12-16): v1 step-C plan, one-way streams at 200 Hz,
# stick/no video, 3 runs at T_HO=100 and 3 at 300 ms, interleaved 100,300,100,300,100,300, one boot.
# This is a functional gate, not paper data. It stops before V2 if any run fails.
# Usage: nohup tools/m4a-r3-session.sh [prefix=m4a_r3_YYYY-MM-DD] > results/m4a-r3.log 2>&1 &
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
PFX="${1:-m4a_r3_$(date +%Y-%m-%d)}"
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
RES="$ROOT/results"
if [ "$DRY" = 1 ]; then
  i=0; for T in 100 300 100 300 100 300; do i=$((i + 1)); echo "${PFX}_run${i}_t${T}"; done; exit 0
fi
[ ! -e "$RES/${PFX}_boot.txt" ] || { echo "prefix exists; names are never reused"; exit 1; }
"$ROOT/tools/run-meta.sh" --check-ac || exit 1
[ -z "$C2_CPUSET_NET$C2_CPUSET_SIM" ] || { echo "CPU pinning is not used"; exit 1; }
BOOT="$(cat /proc/sys/kernel/random/boot_id)"
# R3 uses the same boot as its six runs, but must not reuse a previous measurement boot.
if grep -lq "^boot_id=$BOOT\$" "$RES"/m4a_gap*_boot*.txt "$RES"/m4a_r3*_boot.txt 2>/dev/null; then
  echo "boot was used by an earlier measurement session; reboot first"; exit 1
fi
for m in gtp5g sctp; do grep -q "^$m " /proc/modules || "$ROOT/host/load-modules.sh" > "$RES/${PFX}_modules.log" 2>&1; done
for m in gtp5g sctp; do grep -q "^$m " /proc/modules || { echo "module $m missing"; exit 1; }; done
echo "boot_id=$BOOT" > "$RES/${PFX}_boot.txt"

wait_drone() { for _ in $(seq 1 120); do docker logs drone 2>&1 | grep "Startup script returned successfully" >/dev/null && break; sleep 1; done; sleep 10; }
RUNS=()
I=0
for T in 100 300 100 300 100 300; do
  I=$((I + 1))
  RUN="${PFX}_run${I}_t${T}"
  echo "########## $RUN"
  RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
  C2_TELEMETRY_PROFILE=stick "$ROOT/compose/up.sh" > "$RES/${PFX}_up.log" 2>&1 || exit 1
  wait_drone
  C2_TELEMETRY_PROFILE=stick "$ROOT/tools/m4a-gap-run.sh" "$RUN" "$T" stick
  RUNS+=("$RES/$RUN")
done
RUN_NAME="${PFX}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1
python3 "$ROOT/tools/m4a-r3-evaluate.py" "${RUNS[@]}" | tee "$RES/${PFX}_verdict.txt"
RC=${PIPESTATUS[0]}
python3 - "${RUNS[@]}" <<'PYEOF'
import json,sys
from pathlib import Path
for x in sys.argv[1:]:
    p=Path(x)/"validity.txt"
    if p.exists() and "instrument_valid=1" in p.read_text():
        pass
PYEOF
exit "$RC"
