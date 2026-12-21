#!/usr/bin/env bash
# m4a-gap-session.sh — step C: the runs of ONE BOOT (logbook 2026-12-15, C-8, C-13).
#
# 6 combinations (stick, waypoints) x (T_HO 0, 100, 300 ms). Boot 1: repetitions 1-3 of each (18 runs); boot 2, after
# a reboot: repetitions 4-5 (12 runs). Order inside a boot: Python random.Random(seed).shuffle of the list
# [(mode, t_ho, rep) for rep in reps for mode in (stick, waypoints) for t_ho in (0, 100, 300)], seed 20261215 (boot 1)
# and 20261216 (boot 2); the schedule is written to <prefix>_boot<N>_schedule.txt before the first run.
# Preflight (C-13): kernel modules (loaded if missing), AC power, no CPU pinning, boot_id different from every earlier
# isolation, switch and step-C session, check.sh ALL OK, loopback calibration of each stream sender at 200 Hz (GCS and
# drone containers, 30 s): rate deviation <= 1% and scheduling delay p99 <= 0.5 ms. The boot marker is written only
# after the preflight passed. An invalid run is renamed DESCARTADA_<run> (kept) and repeated once as <run>b.
# At the end: tools/c2-gap-aggregate.py over every run of the prefix (both boots).
#
#   boot 1:                     nohup tools/m4a-gap-session.sh 1 > results/m4a-gap-boot1.log 2>&1 &
#   boot 2 (after a reboot):    nohup tools/m4a-gap-session.sh 2 > results/m4a-gap-boot2.log 2>&1 &
# Usage: tools/m4a-gap-session.sh <1|2> [--dry-run] [prefix=m4a_gap_c1]   (the same prefix in both boots)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
BOOT="${1:?usage: m4a-gap-session.sh <1|2> [--dry-run] [prefix]}"; shift
DRY=0; [ "${1:-}" = "--dry-run" ] && { DRY=1; shift; }
PFX="${1:-m4a_gap_c1}"
RES="$ROOT/results"
case "$BOOT" in 1) SEED=20261215; REPS="1,2,3" ;; 2) SEED=20261216; REPS="4,5" ;; *) echo "boot must be 1 or 2"; exit 1 ;; esac

schedule() {
  python3 -c "
import random
reps = [$REPS]
runs = [(m, t, r) for r in reps for m in ('stick', 'waypoints') for t in (0, 100, 300)]
random.Random($SEED).shuffle(runs)
for m, t, r in runs:
    print(m, t, r)"
}
if [ "$DRY" = 1 ]; then
  schedule | awk -v p="$PFX" '{print p "_" $1 "_t" $2 "_" $3 "  (mode " $1 ", T_HO " $2 " ms, repetition " $3 ")"} END {print NR " runs"}'
  exit 0
fi

mkdir -p "$RES"
"$ROOT/tools/run-meta.sh" --check-ac || exit 1
[ -z "$C2_CPUSET_NET$C2_CPUSET_SIM" ] || { echo "CPU pinning is not used from M4a on"; exit 1; }
[ ! -e "$RES/${PFX}_boot${BOOT}.txt" ] || { echo "$RES/${PFX}_boot${BOOT}.txt exists: names are never reused"; exit 1; }
THIS_BOOT="$(cat /proc/sys/kernel/random/boot_id)"
if grep -lq "^boot_id=$THIS_BOOT\$" "$RES"/m4a_iso*/session.txt "$RES"/m4a_sw*/session.txt "$RES"/m4a_gap*/session.txt \
     "$RES"/m4a_sw*_boot*.txt "$RES"/m4a_gap*_boot[12].txt 2>/dev/null; then
  echo "boot_id $THIS_BOOT was already used by an earlier session: reboot the host first; nothing was run"; exit 1
fi

echo "### $(date -Is) boot $BOOT: preflight"
mod_loaded() { grep -q "^$1 " /proc/modules; }
if ! mod_loaded gtp5g || ! mod_loaded sctp; then
  "$ROOT/host/load-modules.sh" > "$RES/${PFX}_boot${BOOT}_modules.log" 2>&1 \
    || { echo "host/load-modules.sh failed: see $RES/${PFX}_boot${BOOT}_modules.log; nothing was run"; exit 1; }
fi
for m in gtp5g sctp; do mod_loaded "$m" || { echo "kernel module $m is not loaded; nothing was run"; exit 1; }; done
UPLOG="$RES/${PFX}_boot${BOOT}_up.log"
wait_drone() { for _ in $(seq 1 120); do docker logs drone 2>&1 | grep "Startup script returned successfully" >/dev/null && break; sleep 1; done; sleep 10; }
RUN_NAME="${PFX}_boot${BOOT}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
C2_TELEMETRY_PROFILE=waypoints "$ROOT/compose/up.sh" > "$UPLOG" 2>&1 || { echo "up.sh failed: see $UPLOG; nothing was run"; exit 1; }
wait_drone
C2_TELEMETRY_PROFILE=waypoints "$ROOT/compose/check.sh" > "$RES/${PFX}_boot${BOOT}_check.txt" 2>&1
tail -2 "$RES/${PFX}_boot${BOOT}_check.txt" | grep "ALL OK" >/dev/null || { echo "check.sh is not ALL OK; nothing was run"; exit 1; }
CAL="$RES/${PFX}_boot${BOOT}_calibration.txt"; : > "$CAL"
for c in gcs drone; do
  echo "== $c" >> "$CAL"
  docker exec "$c" sh -c 'timeout 40 python3 /tools/c2probe.py recv --port 15990 --duration 34 --out /tmp/cal_recv.csv >/dev/null 2>&1 & sleep 1; python3 /tools/c2probe.py send --dst 127.0.0.1 --port 15990 --rate 200 --size 100 --duration 30' >> "$CAL" 2>&1 \
    || { echo "calibration sender failed in $c: see $CAL; nothing was run"; exit 1; }
done
python3 - "$CAL" <<'PYEOF' || { echo "calibration failed (C-13): stop and report; nothing was run"; exit 1; }
import re, sys
t = open(sys.argv[1]).read()
ok = True
for c, dev, late in re.findall(r"== (\w+)\n(?:.*\n)*?SEND: .*?deviation=([\d.]+)%.*?scheduling_delay p99=([\d.]+)", t):
    good = float(dev) <= 1.0 and float(late) <= 0.5
    ok &= good
    print(f"calibration {c} sender 200 Hz loopback: rate deviation {float(dev):.2f}% (limit 1%), scheduling delay p99 {float(late):.3f} ms (limit 0.5): {'OK' if good else 'FAIL'}")
sys.exit(0 if ok and t.count("SEND:") == 2 else 1)
PYEOF
echo "boot_id=$THIS_BOOT" > "$RES/${PFX}_boot${BOOT}.txt"
schedule > "$RES/${PFX}_boot${BOOT}_schedule.txt"
echo "seed=$SEED" >> "$RES/${PFX}_boot${BOOT}_schedule.txt"

while read -r MODE T REP <&3; do
  [ "$MODE" = "seed=$SEED" ] && continue
  for ATTEMPT in "" b; do
    RUN="${PFX}_${MODE}_t${T}_${REP}${ATTEMPT}"
    echo "########## $RUN (mode $MODE, T_HO ${T} ms): new session"
    RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
    C2_TELEMETRY_PROFILE="$MODE" "$ROOT/compose/up.sh" >> "$UPLOG" 2>&1 || { echo "up.sh failed before $RUN: see $UPLOG"; exit 1; }
    wait_drone
    C2_TELEMETRY_PROFILE="$MODE" "$ROOT/tools/m4a-gap-run.sh" "$RUN" "$T" "$MODE"
    if [ $? = 0 ]; then break; fi
    echo "### $RUN instrument-invalid: renamed DESCARTADA_$RUN (kept)"
    mv "$RES/$RUN" "$RES/DESCARTADA_$RUN"
    [ ! -d "$ROOT/data/manifests/$RUN" ] || mv "$ROOT/data/manifests/$RUN" "$ROOT/data/manifests/DESCARTADA_$RUN"
  done
done 3< <(schedule)

RUN_NAME="${PFX}_boot${BOOT}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1
# ls | grep kept as in the published runs: a glob would change the no-match case (literal pattern) and was not proved equivalent.
# shellcheck disable=SC2010
mapfile -t ALL < <(ls -d "$RES/${PFX}"_stick_t* "$RES/${PFX}"_waypoints_t* 2>/dev/null | grep -v "_down_")
python3 "$ROOT/tools/c2-gap-aggregate.py" "$RES/${PFX}_boot${BOOT}_aggregate.md" "${ALL[@]}" | tail -40
cp "$RES/${PFX}_boot${BOOT}_aggregate.md" "$RES/${PFX}_boot${BOOT}.txt" "$RES/${PFX}_boot${BOOT}_schedule.txt" \
   "$CAL" "$RES/${PFX}_boot${BOOT}_check.txt" "$ROOT/data/manifests/"
echo "### $(date -Is) boot $BOOT done"
