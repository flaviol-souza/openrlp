#!/usr/bin/env bash
# m3-boot2-session.sh — item 8: claim L on a second boot, as pre-registered in logbook.md (2026-12-19).
#
# Ten runs of tools/m3-step.sh in a fixed order, one new stack session each (tools/m3-repeat.sh):
#   A1 B1 A2 B2 A3 B3 A4 B4 A5 B5      A = C2_CONTROL=shared (replication of m3_rep_2026-12-04)
#                                      B = C2_CONTROL=bypass (current default; descriptive)
# Names: m3_rep_<date>_1..5 (A), m3_byp_<date>_1..5 (B). After each run, guard G (tools/boot-compare.py
# --guard): an invalid run is renamed DESCARTADA_<run> (results/ and data/manifests/), and ONE replacement
# per condition (_6) runs at the end. Then the aggregates and the verdict (tools/boot-compare.py).
#
# Preconditions, checked before anything runs:
#   a fresh boot used only for this session (no results/*/session.txt with this boot_id), AC power,
#   no run name already taken, check.sh ALL OK on a fresh stack. It records the image manifests first.
#
# Start it from a plain terminal after a reboot, close everything else, and leave the machine alone:
#   ./host/load-modules.sh && nohup tools/m3-boot2-session.sh > results/m3b_session_$(date +%Y-%m-%d).log 2>&1 &
# Usage: tools/m3-boot2-session.sh [--dry-run]     --dry-run: preconditions and plan only, nothing runs
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
DATE="${C2_SESSION_DATE:-$(date +%Y-%m-%d)}"
PA="m3_rep_${DATE}"; PB="m3_byp_${DATE}"
BOOT=$(cat /proc/sys/kernel/random/boot_id)
VERDICT="$ROOT/data/manifests/m3b_${DATE}_verdict.txt"
say() { echo "[m3b $(date +%H:%M:%S)] $*"; }
die() { say "STOP: $*"; exit 1; }

# ---- preconditions
[ "$DATE" != "2026-12-04" ] || die "date 2026-12-04 would reuse the names of boot 1"
USED=$(grep -l "boot_id=$BOOT" "$ROOT"/results/*/session.txt 2>/dev/null || true)
[ -z "$USED" ] || die "this boot already has measurement runs ($(echo "$USED" | head -3 | xargs -n1 dirname | xargs -n1 basename | tr '\n' ' ')): reboot first (one session per boot)"
for p in "$PA" "$PB"; do
  for i in 1 2 3 4 5 6; do
    for d in "$ROOT/results/${p}_$i" "$ROOT/results/DESCARTADA_${p}_$i" "$ROOT/data/manifests/${p}_$i"; do
      [ ! -e "$d" ] || die "run name already taken: $d"
    done
  done
done
"$ROOT/tools/run-meta.sh" --check-ac || die "not on AC power"
[ -d /sys/module/gtp5g ] || die "gtp5g not loaded: run ./host/load-modules.sh first"   # not 'lsmod | grep -q': under pipefail, grep -q can exit first and lsmod dies of SIGPIPE (false STOP, 2026-12-19)
ORDER=(A1 B1 A2 B2 A3 B3 A4 B4 A5 B5)
say "boot $BOOT, up $(uptime -p | sed 's/^up //'); date $DATE"
say "plan: ${ORDER[*]} (A=${PA}_i shared, B=${PB}_i bypass); one replacement _6 per condition if needed; ~50 min"
say "verdict -> $VERDICT"
[ "$DRY" = 1 ] && { say "dry run: preconditions OK, nothing ran"; exit 0; }

# ---- start gate: fresh stack, check.sh ALL OK, image manifests
RUN_NAME="m3b_${DATE}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1 || true
"$ROOT/compose/up.sh" > "$ROOT/results/m3b_${DATE}_up.log" 2>&1 || die "up.sh failed (results/m3b_${DATE}_up.log)"
for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
sleep 10
"$ROOT/compose/check.sh" > "$ROOT/results/m3b_${DATE}_check.txt" 2>&1 || die "check.sh not ALL OK (results/m3b_${DATE}_check.txt)"
say "check.sh ALL OK"
if "$ROOT/tools/image-manifest.sh" > /dev/null 2>&1; then say "image manifests recorded (git diff data/manifests/images/)"; else say "WARNING: image-manifest.sh failed"; fi

# ---- runs
declare -A NEED6=([A]=0 [B]=0)
one() {   # one <A|B> <i>
  local c="$1" i="$2" pfx ctl run
  if [ "$c" = A ]; then pfx="$PA"; ctl=shared; else pfx="$PB"; ctl=bypass; fi
  run="${pfx}_$i"
  say "run $c$i: $run (C2_CONTROL=$ctl)"
  C2_CONTROL="$ctl" "$ROOT/tools/m3-repeat.sh" "$i" "$i" "$pfx" > "$ROOT/results/m3b_${DATE}_${c}${i}.log" 2>&1 || true
  if [ ! -d "$ROOT/results/$run" ]; then
    say "run $c$i produced no directory: counted invalid"; NEED6[$c]=$((NEED6[$c] + 1)); return
  fi
  grep -q "^rls_control=$ctl$" "$ROOT/results/$run/meta.txt" || say "WARNING: $run meta.txt does not show rls_control=$ctl"
  if python3 "$ROOT/tools/boot-compare.py" --guard "$ROOT/results/$run"; then
    return
  fi
  mv "$ROOT/results/$run" "$ROOT/results/DESCARTADA_$run"
  [ -d "$ROOT/data/manifests/$run" ] && mv "$ROOT/data/manifests/$run" "$ROOT/data/manifests/DESCARTADA_$run"
  say "run $c$i INVALID: renamed DESCARTADA_$run"
  NEED6[$c]=$((NEED6[$c] + 1))
}
for o in "${ORDER[@]}"; do one "${o:0:1}" "${o:1}"; done
for c in A B; do
  if [ "${NEED6[$c]}" -gt 0 ]; then say "replacement for $c (${NEED6[$c]} invalid; only one is allowed)"; one "$c" 6; fi
done
RUN_NAME="m3b_${DATE}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1 || true

# ---- aggregates and verdict (tables only from tools)
shopt -s nullglob
A1=("$ROOT"/results/m3_rep_2026-12-04_[1-5])
A2=("$ROOT"/results/"${PA}"_[1-6])
B2=("$ROOT"/results/"${PB}"_[1-6])
if [ "${#A2[@]}" -gt 0 ]; then python3 "$ROOT/tools/m3-aggregate.py" "${A2[@]}" > /dev/null || true; fi
if [ "${#B2[@]}" -gt 0 ]; then python3 "$ROOT/tools/m3-aggregate.py" "${B2[@]}" > /dev/null || true; fi
[ "${#A2[@]}" -gt 0 ] && for f in "$ROOT"/results/"${PA}"_aggregate.md "$ROOT"/results/"${PB}"_aggregate.md; do
  [ -f "$f" ] && cp "$f" "$ROOT/data/manifests/"
done
if [ "${#A2[@]}" -eq 0 ]; then
  say "no valid A run on this boot: INCONCLUSIVE"; echo "VERDICT (claim L on boot 2): INCONCLUSIVE (no valid A run)" > "$VERDICT"; exit 1
fi
RC=0
ARGS=(--a1 "${A1[@]}" --a2 "${A2[@]}"); [ "${#B2[@]}" -gt 0 ] && ARGS+=(--b "${B2[@]}")
python3 "$ROOT/tools/boot-compare.py" "${ARGS[@]}" --out "$VERDICT" || RC=$?
say "session done: $(tail -1 "$VERDICT")"
exit "$RC"
