#!/usr/bin/env bash
# m4a-r3b-session.sh — R3b functional regression of the current actuator on the step-C cells R3 did not cover.
# Fixed by the R3b preregistration in logbook.md (2026-12-18, R3b-1 to R3b-5). Functional gate, NOT paper data.
#   combinations stick/0, waypoints/0, waypoints/100, waypoints/300; 3 runs each, 12 runs, one boot
#   order: random.Random(20261218).shuffle over the 12 runs (written below as a fixed list, checked by --dry-run)
#   names: <prefix>_run<i>_<mode>_t<T_HO>, i = 1..12; prefix m4a_r3b2 (amendment of 2026-12-18; m4a_r3b was used by the failed first session)
#   one new stack per run (down.sh --purge, up.sh) with the telemetry profile of the mode
#   instrument-invalid run (C-12, validity.txt of m4a-gap-run.sh): renamed DESCARTADA_<run> (kept, never deleted)
#   and repeated once as <run>b; a second invalid run stops the session.
# Gate: tools/m4a-r3-evaluate.py (R3b-3 a-e) over the 12 valid runs.
# Usage: nohup tools/m4a-r3b-session.sh [prefix=m4a_r3b2] > results/m4a-r3b2.log 2>&1 &
#        tools/m4a-r3b-session.sh [prefix] --dry-run      (prints the 12 names and checks the order against the seed)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
PFX="${1:-m4a_r3b2}"
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
RES="$ROOT/results"

# Fixed order (R3b-1). It must equal the seeded shuffle; the check below refuses to run otherwise.
ORDER="stick:0 waypoints:300 waypoints:0 waypoints:100 waypoints:0 stick:0 waypoints:300 waypoints:100 waypoints:0 waypoints:300 stick:0 waypoints:100"
SEEDED="$(python3 -c "
import random
runs = [(m, t) for m, t in (('stick', 0), ('waypoints', 0), ('waypoints', 100), ('waypoints', 300)) for _ in range(3)]
random.Random(20261218).shuffle(runs)
print(' '.join(f'{m}:{t}' for m, t in runs))")"
[ "$ORDER" = "$SEEDED" ] || { echo "fixed order differs from random.Random(20261218).shuffle: $SEEDED"; exit 1; }

names() { local i=0 mt; for mt in $ORDER; do i=$((i + 1)); echo "${PFX}_run${i}_${mt%%:*}_t${mt##*:} ${mt%%:*} ${mt##*:}"; done; }
if [ "$DRY" = 1 ]; then names | awk '{print $1 "  (mode " $2 ", T_HO " $3 " ms)"} END {print NR " runs"}'; exit 0; fi

# names are never reused: refuse if any run name, its repeat, its discarded form or the boot marker exists
[ ! -e "$RES/${PFX}_boot.txt" ] || { echo "$RES/${PFX}_boot.txt exists: names are never reused"; exit 1; }
while read -r RUN _ _; do
  for n in "$RUN" "${RUN}b" "DESCARTADA_$RUN" "DESCARTADA_${RUN}b"; do
    [ ! -e "$RES/$n" ] || { echo "$RES/$n exists: names are never reused"; exit 1; }
  done
done < <(names)
"$ROOT/tools/run-meta.sh" --check-ac || exit 1
[ -z "$C2_CPUSET_NET$C2_CPUSET_SIM" ] || { echo "CPU pinning is not used"; exit 1; }
BOOT="$(cat /proc/sys/kernel/random/boot_id)"
# one boot that no earlier measurement session used: every boot marker and every run's session.txt
if grep -lq "^boot_id=$BOOT\$" "$RES"/*boot*.txt "$RES"/*/session.txt 2>/dev/null; then
  echo "boot_id $BOOT was used by an earlier measurement session: reboot first; nothing was run"; exit 1
fi
for m in gtp5g sctp; do grep -q "^$m " /proc/modules || "$ROOT/host/load-modules.sh" > "$RES/${PFX}_modules.log" 2>&1; done
for m in gtp5g sctp; do grep -q "^$m " /proc/modules || { echo "module $m missing; nothing was run"; exit 1; }; done
echo "boot_id=$BOOT" > "$RES/${PFX}_boot.txt"
names > "$RES/${PFX}_schedule.txt"; echo "seed=20261218" >> "$RES/${PFX}_schedule.txt"
UPLOG="$RES/${PFX}_up.log"; : > "$UPLOG"

wait_drone() { for _ in $(seq 1 120); do docker logs drone 2>&1 | grep "Startup script returned successfully" >/dev/null && break; sleep 1; done; sleep 10; }
RUNS=()
while read -r BASE MODE T <&3; do
  DONE=0
  for ATTEMPT in "" b; do
    RUN="${BASE}${ATTEMPT}"
    echo "########## $(date -Is) $RUN (mode $MODE, T_HO ${T} ms): new stack"
    RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
    C2_TELEMETRY_PROFILE="$MODE" "$ROOT/compose/up.sh" >> "$UPLOG" 2>&1 || { echo "up.sh failed before $RUN: see $UPLOG; stop"; exit 1; }
    wait_drone
    if C2_TELEMETRY_PROFILE="$MODE" "$ROOT/tools/m4a-gap-run.sh" "$RUN" "$T" "$MODE"; then DONE=1; break; fi
    echo "### $RUN instrument-invalid: renamed DESCARTADA_$RUN (kept)"
    [ ! -d "$RES/$RUN" ] || mv "$RES/$RUN" "$RES/DESCARTADA_$RUN"
    [ ! -d "$ROOT/data/manifests/$RUN" ] || mv "$ROOT/data/manifests/$RUN" "$ROOT/data/manifests/DESCARTADA_$RUN"
    [ ! -d "$RES/analysis/c2gaps/$RUN" ] || mv "$RES/analysis/c2gaps/$RUN" "$RES/analysis/c2gaps/DESCARTADA_$RUN"
  done
  [ "$DONE" = 1 ] || { echo "### $BASE invalid twice (R3b-2): stop and report"; RUN_NAME="${PFX}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1; exit 1; }
  RUNS+=("$RES/$RUN")
done 3< <(names)

RUN_NAME="${PFX}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1
python3 "$ROOT/tools/m4a-r3-evaluate.py" "${RUNS[@]}" | tee "$RES/${PFX}_verdict.txt"
RC=${PIPESTATUS[0]}
cp "$RES/${PFX}_verdict.txt" "$RES/${PFX}_boot.txt" "$RES/${PFX}_schedule.txt" "$ROOT/data/manifests/"
echo "### $(date -Is) R3b done, evaluator rc=$RC"
exit "$RC"
