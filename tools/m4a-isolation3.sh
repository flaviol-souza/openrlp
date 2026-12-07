#!/usr/bin/env bash
# m4a-isolation3.sh — M4a step 2, RULE 3 (logbook.md, 2026-12-07): confirmatory equivalence test (TOST), one quiet
# unattended session in a NEW BOOT, test (b) setup. Rules 1 and 2 (tools/m4a-isolation.sh, m4a-isolation2.sh) are
# left untouched; their sessions are exploratory and are not used in the verdict.
#
# Cell A: drone, 1 Mb/s constant. Cell B: ue2 flow (c2probe, 50 pkt/s x 100 B, 78.4 kb/s per direction).
# B modes: step = 1 Mb/s -> 100 kb/s -> 1 Mb/s; ctl = constant 1 Mb/s, no tc change in B; sham = constant, but cellctl
# issues the same tc calls at the same instants with the unchanged value (cellctl run --sham-cell 2).
# Schedule (30 runs, one new stack session per run, about 135 min): 10 step-vs-sham pairs k = 1..10, step first for
# odd k and sham first for even k; after every even k one null pair (ctl, ctl), 5 in total.
# Run names: <prefix>_<kind>_<k>_r1/_r2 (r1 = earlier), suffix "b" on the repeat. A pair with an instrument-invalid
# run: the invalid run is renamed DESCARTADA_<run> (never deleted), the pair is repeated once under new names, a second
# failure marks it INVALID (verdict INCONCLUSIVE).
# <prefix>_pairs.txt lines: kind k run_first role_first run_second role_second (kind stepsham | null).
# The script REFUSES to start if the boot_id equals that of any earlier M4a isolation session.
# Verdict: tools/m4a-stats.py isolation3 (delta = 0.5 ms; 90% CI of mean(step - sham) = mean +- 1.8331*s/sqrt(10) inside
# [-delta, +delta] for p50 AND p99; window [32,60) s). No rule 4.
#
# Reboot the host first, then start it from a plain terminal on a quiet host:
#   nohup tools/m4a-isolation3.sh > results/m4a-isolation3.log 2>&1 &
# Usage: tools/m4a-isolation3.sh [--dry-run] [prefix=m4a_iso3_<date>]   (--dry-run prints the schedule, runs nothing)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
DRY=0; [ "${1:-}" = "--dry-run" ] && { DRY=1; shift; }
PFX="${1:-m4a_iso3_$(date +%Y-%m-%d)}"
# Schedule: kind k role_first role_second
schedule() {
  local k
  for k in 1 2 3 4 5 6 7 8 9 10; do
    if [ $((k % 2)) -eq 1 ]; then echo "stepsham $k step sham"; else echo "stepsham $k sham step"; fi
    if [ $((k % 2)) -eq 0 ]; then echo "null $((k / 2)) ctl ctl"; fi
  done
}
if [ "$DRY" = 1 ]; then
  n=0; while read -r kind k a b; do echo "${PFX}_${kind}_${k}_r1 ($a) then ${PFX}_${kind}_${k}_r2 ($b)"; n=$((n+2)); done < <(schedule)
  echo "$n runs"; exit 0
fi
TRACE_S=90
QLIM=50
CAP_IMG="${CAP_IMG:-free5gc-compose-gcs}"
RES="$ROOT/results"
mkdir -p "$RES"
"$ROOT/tools/run-meta.sh" --check-ac
[ -n "$C2_CPUSET_NET$C2_CPUSET_SIM" ] && { echo "CPU pinning is not used from M4a on (quiet-session verdict 2026-12-04)"; exit 1; }
[ ! -e "$RES/${PFX}_pairs.txt" ] || { echo "$RES/${PFX}_pairs.txt exists: pick another prefix (names are never reused)"; exit 1; }
# Rule 3 needs a NEW boot: refuse if this boot_id was used by any earlier M4a isolation session.
BOOT="$(cat /proc/sys/kernel/random/boot_id)"
if grep -l "^boot_id=$BOOT\$" "$RES"/m4a_iso_*/session.txt "$RES"/m4a_iso2_*/session.txt "$RES"/m4a_iso3_*/session.txt 2>/dev/null | head -1 | grep -q .; then
  echo "boot_id $BOOT was already used by an earlier isolation session: reboot the host first"; exit 1
fi
echo "boot_id=$BOOT" > "$RES/${PFX}_boot.txt"
: > "$RES/${PFX}_pairs.txt"

cleanup_run() {
  docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1 || true
  docker rm -f ue2-probe-server >/dev/null 2>&1 || true
  docker rm -f ue2 >/dev/null 2>&1 || true
  docker restart drone >/dev/null 2>&1 || true
}

# run_one <run> <test a|b> <mode ctl|step|sham>   -> exit 0 and validity.txt in the run directory
run_one() {
  local RUN="$1" TEST="$2" MODE="$3"
  local OUT="$RES/$RUN" GRES="/results/$RUN"
  echo "########## $RUN (test $TEST, B $MODE): new session"
  RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge >/dev/null 2>&1 || true
  "$ROOT/compose/up.sh" >/dev/null 2>&1
  for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
  sleep 10
  mkdir -p "$OUT"
  { echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"; echo "test=$TEST"; echo "b_mode=$MODE"; } > "$OUT/session.txt"
  "$ROOT/tools/run-meta.sh" > "$OUT/meta.txt"
  trap cleanup_run EXIT
  local INVALID="" FLAGS=""

  local C2_IF DRONE_IP UE_RAN_IP UE2_RAN_IP="" UE2_IP=""
  C2_IF=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {print $2; exit}')
  DRONE_IP=$(docker exec ue ip -4 -o addr show "$C2_IF" | awk '{print $4}' | cut -d/ -f1)
  UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1)
  [ -n "$DRONE_IP" ] && [ -n "$UE_RAN_IP" ] || { echo "C2 session or ran IP of ue not found"; INVALID="$INVALID ue_not_found"; }
  local GNB_RAN_IF
  GNB_RAN_IF=$(docker exec ueransim ip -4 -o addr show | awk 'index($4,"10.100.202.")==1 {print $2; exit}')

  if [ "$TEST" = "b" ]; then
    dc up -d ue2 >/dev/null 2>&1
    local C2_IF2=""
    for _ in $(seq 1 60); do
      C2_IF2=$(docker exec ue2 ip -4 -o addr show 2>/dev/null | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {print $2; exit}')
      [ -n "$C2_IF2" ] && break; sleep 1
    done
    if [ -n "$C2_IF2" ]; then
      UE2_IP=$(docker exec ue2 ip -4 -o addr show "$C2_IF2" | awk '{print $4}' | cut -d/ -f1)
      UE2_RAN_IP=$(docker exec ue2 ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1)
      docker exec ue2 ip route replace "$GCS_IP/32" dev "$C2_IF2"
      docker run -d --rm --name ue2-probe-server --net container:ue2 -v "$ROOT/tools":/tools:ro --entrypoint python3 \
        "$CAP_IMG" /tools/c2probe.py server >/dev/null
      echo "ue2: ran=$UE2_RAN_IP c2=$UE2_IP via $C2_IF2" >> "$OUT/session.txt"
    else
      echo "ue2 has no C2 PDU session"; INVALID="$INVALID ue2_no_pdu_session"
    fi
  fi
  echo "ue_ran=$UE_RAN_IP drone=$DRONE_IP ue2_ran=$UE2_RAN_IP ue2=$UE2_IP gnb_ran_if=$GNB_RAN_IF" >> "$OUT/session.txt"

  rlf_count() { { docker logs ue 2>&1; docker logs ueransim 2>&1; docker logs ue2 2>&1 || true; } \
    | { grep -i -E "lost|rlf|radio link" || true; } | { grep -v -i "authentication" || true; } | wc -l; }
  docker exec drone pgrep -f "c2probe.py server" >/dev/null || docker exec -d drone python3 /tools/c2probe.py server
  docker exec drone /opt/px4-gazebo/bin/px4-mavlink stop -u 18570 >/dev/null 2>&1 || true   # no load on A
  sleep 2
  local RLF_BEFORE; RLF_BEFORE=$(rlf_count)

  # step: B follows the step trace; ctl: B constant; sham: B constant value, same tc calls at the same instants.
  local BTRACE="step_1M_100k_1M.csv" SHAM=()
  [ "$MODE" = "ctl" ] && BTRACE="const_1M.csv"
  [ "$MODE" = "sham" ] && SHAM=(--sham-cell 2)
  local UES=(--ue-ip "$UE_RAN_IP@1"); [ -n "$UE2_RAN_IP" ] && UES+=(--ue-ip "$UE2_RAN_IP@2")
  docker exec cell python3 /tools/cellctl.py setup --cells 2 "${UES[@]}" --rate-down 1000000 --rate-up 1000000 \
    --queue-limit "$QLIM" | tail -1
  sleep 2
  docker run --rm --pid host -v "$ROOT/tools":/tools:ro -v "$OUT":/out --entrypoint python3 "$CAP_IMG" \
    /tools/procload.py --interval 1 --duration $((TRACE_S + 10)) --out /out/procload.csv >/dev/null 2>&1 &
  local PLD=$!
  docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout \
    "$CAP_IMG" $((TRACE_S + 20)) tcpdump -i "$GNB_RAN_IF" -s 0 -w /out/ran_rls.pcap 'udp port 4997' >/dev/null 2>&1 &
  local CAP=$!
  sleep 1
  docker exec cell python3 /tools/cellctl.py run --trace /tools/traces/const_1M.csv --cell 1 --out "$GRES/cell_updates.csv" \
    --cell-trace "2:/tools/traces/$BTRACE:$GRES/cell_updates_B.csv" "${SHAM[@]}" --duration "$TRACE_S" --dt 0.1 --queue-limit "$QLIM" \
    > "$OUT/cell_run.txt" 2>&1 &
  local CTL=$!
  docker exec gcs python3 /tools/c2probe.py client --dst "$DRONE_IP" --rate 25 --size 100 --duration $((TRACE_S + 8)) \
    --out "$GRES/probe.csv" > "$OUT/probe.txt" 2>&1 &
  local PRB=$!
  local FLOW=""
  if [ "$TEST" = "b" ] && [ -n "$UE2_IP" ]; then
    docker exec gcs python3 /tools/c2probe.py client --dst "$UE2_IP" --rate 50 --size 100 --duration $((TRACE_S + 8)) \
      --out "$GRES/ue2_flow.csv" > "$OUT/ue2_flow.txt" 2>&1 &
    FLOW=$!
  fi
  wait "$CTL" || { r=$?; INVALID="$INVALID controller_rc=$r"; }
  wait "$PRB" || { r=$?; INVALID="$INVALID probe_rc=$r"; }
  [ -z "$FLOW" ] || wait "$FLOW" || { r=$?; INVALID="$INVALID ue2_flow_rc=$r"; }
  wait "$CAP" || true
  wait "$PLD" || true
  local RLF_AFTER; RLF_AFTER=$(rlf_count)
  echo "rlf_lines_before=$RLF_BEFORE rlf_lines_after=$RLF_AFTER" > "$OUT/rlf.txt"
  [ "$RLF_AFTER" -eq "$RLF_BEFORE" ] || FLAGS="$FLAGS radio_link_failure"
  "$ROOT/tools/run-meta.sh" --thermal > "$OUT/meta_fim.txt"
  [ "$(grep -c . "$OUT/probe.csv" 2>/dev/null || echo 0)" -gt 1000 ] || INVALID="$INVALID probe_csv_short"
  local LOSS; LOSS=$(grep -o 'loss=[0-9.]*%' "$OUT/probe.txt" | head -1 || true)
  echo "probe $LOSS" >> "$OUT/session.txt"
  {
    if [ -z "$INVALID" ]; then echo "instrument_valid=1"; else echo "instrument_valid=0"; fi
    echo "invalid_reasons=${INVALID# }"; echo "result_flags=${FLAGS# }"
  } > "$OUT/validity.txt"
  cat "$OUT/validity.txt"
  "$ROOT/tools/hash-results.sh" "$RUN" >/dev/null || true
  cleanup_run; trap - EXIT
  grep -q "instrument_valid=1" "$OUT/validity.txt"
}

while read -r KIND K ROLE1 ROLE2 <&3; do   # fd 3: nothing inside run_one can eat the schedule from stdin
  for ATTEMPT in "" b; do
    R1="${PFX}_${KIND}_${K}_r1${ATTEMPT}"; R2="${PFX}_${KIND}_${K}_r2${ATTEMPT}"
    ok1=0; ok2=0
    run_one "$R1" b "$ROLE1" && ok1=1 || true
    run_one "$R2" b "$ROLE2" && ok2=1 || true
    if [ "$ok1$ok2" = "11" ]; then echo "$KIND $K $R1 $ROLE1 $R2 $ROLE2" >> "$RES/${PFX}_pairs.txt"; break; fi
    echo "### pair $KIND $K attempt '${ATTEMPT:-a}' invalid: renaming the invalid run(s) to DESCARTADA_<run>"
    for r in "$R1:$ok1" "$R2:$ok2"; do
      [ "${r##*:}" = 1 ] && continue
      mv "$RES/${r%%:*}" "$RES/DESCARTADA_${r%%:*}"
      [ ! -d "$ROOT/data/manifests/${r%%:*}" ] || mv "$ROOT/data/manifests/${r%%:*}" "$ROOT/data/manifests/DESCARTADA_${r%%:*}"
    done
    [ -n "$ATTEMPT" ] && echo "$KIND $K INVALID x INVALID x" >> "$RES/${PFX}_pairs.txt"
  done
done 3< <(schedule)
RUN_NAME="${PFX}_down_final" "$ROOT/compose/down.sh" >/dev/null 2>&1 || true
python3 "$ROOT/tools/m4a-stats.py" isolation3 "$RES" "$RES/${PFX}_pairs.txt" | tee "$RES/${PFX}_verdict.txt"
cp "$RES/${PFX}_verdict.txt" "$RES/${PFX}_pairs.txt" "$RES/${PFX}_boot.txt" "$ROOT/data/manifests/"
echo "### $(date -Is) done"
