#!/usr/bin/env bash
# artifact-test.sh — the minimal artifact test (logbook 2026-12-18, "Item 5 plan", accepted the same day).
# About 15 min (limit 30) on an installed machine with the stack up. It is NOT paper data and NOT a measurement
# session: it may run many times per boot, and its runs never enter data/manifests/.
#
#   (L) tools/m3-step.sh: trace 1 Mb/s -> 100 kb/s -> 1 Mb/s; each step within +-10 % of the predicted added delay
#   (I) tools/m4a-gap-run.sh, stick (R = 40 ms), one run per T_HO in {0, 100, 300} ms, 8 switches each, on one fresh
#       stack with C2_TELEMETRY_PROFILE=stick (a new stack again only before repeating an invalid run); gate (violation table and the window + 20 ms band) in tools/artifact-evaluate.py
#
# An instrument-invalid run is renamed DESCARTADA_<run> (kept, never deleted) and repeated once as <run>b.
# A laptop on battery stops the test; an unknown power state (VM, desktop) is logged and accepted.
# Output: results/artifact_<UTC>/ with runs.txt, timeline.txt, meta.txt, summary.txt, fig_artifact.svg, manifests/,
# SHA256SUMS; each run's raw data stays in results/<run>/. At the end the stack is stopped (./compose/up.sh restarts it).
#
# Usage: tools/artifact-test.sh [--dry-run]      (--dry-run: preflight and plan only, nothing runs)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RES="$ROOT/results"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
NAME="artifact_$(date -u +%Y%m%dT%H%M%SZ)"
DIR="$RES/$NAME"
say() { echo "[artifact $(date +%H:%M:%S)] $*"; }

# ------------------------------------------------------------------ preflight (changes nothing)
PLAN="L:${NAME}_L I0:${NAME}_I_t0 I100:${NAME}_I_t100 I300:${NAME}_I_t300"
for cr in $PLAN; do
  r="${cr#*:}"
  for n in "$r" "${r}b" "DESCARTADA_$r" "DESCARTADA_${r}b"; do
    [ ! -e "$RES/$n" ] || { say "$RES/$n exists: names are never reused"; exit 1; }
  done
done
# every run script records tools/run-meta.sh under set -e: if it fails here, (L) would fail in 1 s with an empty log
# (closing run 2, logbook 2026-12-19), so stop now
META_OUT="$("$ROOT/tools/run-meta.sh" 2>&1)" || {
  say "tools/run-meta.sh failed on this machine; nothing was run. Its output ends with:"; echo "$META_OUT" | tail -5; exit 1; }
AC="$(echo "$META_OUT" | awk -F= '$1=="ac_power" {print $2}')"
"$ROOT/tools/run-meta.sh" --check-ac || { say "on battery: plug the laptop in; nothing was run"; exit 1; }
for m in gtp5g sctp; do
  grep -q "^$m " /proc/modules || { say "kernel module $m not loaded: run ./host/load-modules.sh; nothing was run"; exit 1; }
done
docker info >/dev/null 2>&1 || { say "docker not usable by this shell (log out and back in after the install); nothing was run"; exit 1; }
CHK="$(mktemp)"; trap 'rm -f "$CHK"' EXIT
"$ROOT/compose/check.sh" > "$CHK" 2>&1
if ! tail -2 "$CHK" | grep -q "ALL OK"; then
  say "the stack is not up or not healthy (compose/check.sh): start it with ./compose/up.sh; nothing was run"
  exit 1
fi
CPUS=$(nproc)
say "preflight OK: ac_power=$AC, $CPUS vCPU, stack ALL OK"
[ "$CPUS" -ge 8 ] || say "note: $CPUS vCPU < 8 recommended; the gate is set to pass on the tested minimum (4 vCPU)"
say "plan: $PLAN"
say "steps: (L) m3-step ~2.5 min; new stack with profile stick ~3 min; (I) 3 gap runs ~8 min; evaluation ~1 min"
if [ "$DRY" = 1 ]; then say "dry run: nothing was run"; exit 0; fi

mkdir -p "$DIR"
cp "$CHK" "$DIR/check_before.txt"
{ "$ROOT/tools/run-meta.sh"; echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"; echo "nproc=$CPUS"
  echo "gate=tools/artifact-evaluate.py (band window+20 ms, accepted 2026-12-18)"; } > "$DIR/meta.txt"
: > "$DIR/runs.txt"
T_START=$(date +%s)
mark() { echo "$(( $(date +%s) - T_START )) s  $*" >> "$DIR/timeline.txt"; say "$*"; }
wait_drone() {
  for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
  sleep 10
}
discard() {  # keep everything of an invalid run under DESCARTADA_
  local r="$1"
  [ ! -d "$RES/$r" ] || mv "$RES/$r" "$RES/DESCARTADA_$r"
  [ ! -d "$ROOT/data/manifests/$r" ] || mv "$ROOT/data/manifests/$r" "$RES/DESCARTADA_$r/manifests_from_data"
  [ ! -d "$RES/analysis/c2gaps/$r" ] || mv "$RES/analysis/c2gaps/$r" "$RES/analysis/c2gaps/DESCARTADA_$r"
  echo "DESCARTADA_$r" >> "$DIR/discarded.txt"
}
is_valid() { [ -f "$RES/$1/validity.txt" ] && grep -q "instrument_valid=1" "$RES/$1/validity.txt"; }
new_stack() {  # $1 = telemetry profile
  RUN_NAME="${NAME}_down_$2" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1
  C2_TELEMETRY_PROFILE="$1" "$ROOT/compose/up.sh" >> "$DIR/up.log" 2>&1 || { mark "up.sh failed: see $DIR/up.log"; return 1; }
  wait_drone
}

FAILED=""
# ------------------------------------------------------------------ (L)
mark "(L) m3-step: start"
DONE=0
for ATT in "" b; do
  RUN="${NAME}_L${ATT}"
  "$ROOT/tools/m3-step.sh" "$RUN" > "$DIR/L${ATT}.log" 2>&1
  if is_valid "$RUN"; then DONE=1; echo "L $RUN" >> "$DIR/runs.txt"; break; fi
  mark "(L) $RUN instrument-invalid: kept as DESCARTADA_$RUN"
  discard "$RUN"; wait_drone
done
[ "$DONE" = 1 ] || FAILED="$FAILED L"
mark "(L) done"

# ------------------------------------------------------------------ (I)
NEED_STACK=1   # one stack with profile stick for the three runs (plan A-3); a new one only before a repeat
for T in 0 100 300; do
  DONE=0
  for ATT in "" b; do
    RUN="${NAME}_I_t${T}${ATT}"
    if [ "$NEED_STACK" = 1 ]; then
      mark "(I) new stack with profile stick"
      new_stack stick "before_I_t${T}${ATT}" || break
      NEED_STACK=0
    fi
    mark "(I) T_HO $T ms: $RUN"
    C2_TELEMETRY_PROFILE=stick "$ROOT/tools/m4a-gap-run.sh" "$RUN" "$T" stick > "$DIR/I_t${T}${ATT}.log" 2>&1
    if is_valid "$RUN"; then DONE=1; echo "I$T $RUN" >> "$DIR/runs.txt"; break; fi
    mark "(I) $RUN instrument-invalid: kept as DESCARTADA_$RUN"
    discard "$RUN"; NEED_STACK=1
  done
  [ "$DONE" = 1 ] || FAILED="$FAILED I$T"
done
RUN_NAME="${NAME}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1
mark "runs done; stack stopped"

# ------------------------------------------------------------------ manifests out of data/, evaluation
mkdir -p "$DIR/manifests"
while read -r _ r; do
  [ ! -d "$ROOT/data/manifests/$r" ] || mv "$ROOT/data/manifests/$r" "$DIR/manifests/$r"
done < "$DIR/runs.txt"
ELAPSED=$(( $(date +%s) - T_START ))
[ -z "$FAILED" ] || echo "runs invalid twice:$FAILED" >> "$DIR/timeline.txt"
python3 "$ROOT/tools/artifact-evaluate.py" "$DIR" --elapsed-s "$ELAPSED"
RC=$?
(cd "$DIR" && sha256sum summary.txt runs.txt meta.txt timeline.txt check_before.txt fig_artifact.svg > SHA256SUMS 2>/dev/null)
say "results: $DIR   (restart the stack with ./compose/up.sh)"
exit "$RC"
