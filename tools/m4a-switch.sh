#!/usr/bin/env bash
# m4a-switch.sh — M4a step 4: ONE run of the cell-switch measurement (H0, drop), probe at 200 Hz.
# Rules: logbook.md 2026-12-14 "M4a step 4: acceptance rules (S4)". Needs the stack up (the session script does it).
#
#   cells: A = 2 Mb/s, B = 1 Mb/s (both directions); plan A 0-20 s, B 20-50 s, A 50-80 s (tools/traces/plan_A_B_A_20_50.csv)
#   1. reference: both cells at 100 Mb/s, 20 s of probe at 200 Hz
#   2. trace: 80 s, cellctl run (capacities constant + the cell plan with T_HO), probe 200 Hz for 88 s, ran capture,
#      per-process host load; the probe server writes a receive log (per-direction loss)
#   3. analysis (tools/m4a-analyze.py), outliers (tools/m3-outliers.py on the analysis.json), validity.txt, manifest
# Instrument-invalid (excluded by the aggregator): probe or controller exit code != 0 (a failed switch is 4), switch
# log without the planned events, empty ran capture, missing/incomplete server receive log, incomplete probe CSV.
# Result flags (run kept): radio-link-failure lines changed; a primary item outside its tolerance; lost probes outside
# the switch windows.
#
# Usage: tools/m4a-switch.sh <run_name> <t_ho_ms>        (T_HO in milliseconds: 100 or 300)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN="${1:?usage: m4a-switch.sh <run_name> <t_ho_ms>}"
T_HO_MS="${2:?usage: m4a-switch.sh <run_name> <t_ho_ms>}"
T_HO_S=$(python3 -c "print($T_HO_MS / 1000)")
TRACE_S=80
PROBE_S=$((TRACE_S + 8))
RATE=200
QLIM=50
PLAN="step_plan"
CAP_IMG="${CAP_IMG:-free5gc-compose-gcs}"
OUT="$ROOT/results/$RUN"
GRES="/results/$RUN"
[ ! -e "$OUT" ] || { echo "$OUT exists: names are never reused"; exit 1; }
mkdir -p "$OUT"

"$ROOT/tools/run-meta.sh" --check-ac || exit 1
{ "$ROOT/tools/run-meta.sh"; echo "queue_limit_pkts=$QLIM"; echo "rls_control=bypass"; echo "t_ho_ms=$T_HO_MS"
  echo "probe_rate_hz=$RATE"; echo "cells=A:2Mb/s,B:1Mb/s"; echo "plan=plan_A_B_A_20_50.csv"
  echo "drone_started_at=$(docker inspect -f '{{.State.StartedAt}}' drone)"; } > "$OUT/meta.txt"
echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)" > "$OUT/session.txt"

C2_IF=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {print $2; exit}')
DRONE_IP=$(docker exec ue ip -4 -o addr show "$C2_IF" | awk '{print $4}' | cut -d/ -f1)
UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1)
GNB_RAN_IF=$(docker exec ueransim ip -4 -o addr show | awk 'index($4,"10.100.202.")==1 {print $2; exit}')
INVALID=""; FLAGS=""
{ [ -n "$DRONE_IP" ] && [ -n "$UE_RAN_IP" ] && [ -n "$GNB_RAN_IF" ]; } || INVALID="$INVALID ue_not_found"
echo "ue_ran=$UE_RAN_IP drone=$DRONE_IP gnb_ran_if=$GNB_RAN_IF" >> "$OUT/session.txt"
echo "sizing: probe 200 Hz x 196 B on the ran = 313.6 kb/s per direction; cell A 2 Mb/s (15.7%), cell B 1 Mb/s (31.4%)" >> "$OUT/session.txt"

cleanup() {
  docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1 || true
  docker restart drone >/dev/null 2>&1 || true
}
trap cleanup EXIT

cell() { docker exec cell python3 /tools/cellctl.py "$@"; }
rlf_count() { { docker logs ue 2>&1; docker logs ueransim 2>&1; } | { grep -i -E "lost|rlf|radio link" || true; } | { grep -v -i "authentication" || true; } | wc -l; }
probe() { docker exec gcs python3 /tools/c2probe.py client --dst "$DRONE_IP" --rate $RATE --size 100 "$@"; }

# probe server with a receive log (restarted if one is already running without it)
docker exec drone pkill -f "c2probe.py server" >/dev/null 2>&1 || true
sleep 1
docker exec -d drone python3 /tools/c2probe.py server --rx-log /tmp/server_rx.csv
docker exec drone /opt/px4-gazebo/bin/px4-mavlink stop -u 18570 >/dev/null 2>&1 || true   # no load (as M3)
sleep 2
RLF_BEFORE=$(rlf_count)

echo "== reference: both cells at 100 Mb/s, 20 s"
cell setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 100000000 --rate-up 100000000 --queue-limit "$QLIM" | tail -1
sleep 2
probe --duration 20 --out "$GRES/probe_ref.csv" > "$OUT/probe_ref.txt" 2>&1
RC_REF=$?
[ "$RC_REF" = 0 ] || INVALID="$INVALID probe_ref_rc=$RC_REF"
# the server log of the reference is not used: restart it so the log covers only the trace
docker exec drone pkill -f "c2probe.py server" >/dev/null 2>&1 || true
sleep 1
docker exec -d drone python3 /tools/c2probe.py server --rx-log /tmp/server_rx.csv
sleep 1

echo "== trace ${TRACE_S} s: A 2 Mb/s, B 1 Mb/s, plan A-B-A, T_HO ${T_HO_MS} ms"
cell setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 1000000 --rate-up 1000000 --queue-limit "$QLIM" | tail -1
docker run --rm --pid host -v "$ROOT/tools":/tools:ro -v "$OUT":/out --entrypoint python3 "$CAP_IMG" \
  /tools/procload.py --interval 1 --duration $((PROBE_S + 10)) --out /out/procload.csv >/dev/null 2>&1 &
PLD=$!
docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout \
  "$CAP_IMG" $((PROBE_S + 20)) tcpdump -i "$GNB_RAN_IF" -s 0 -w /out/ran_rls.pcap 'udp port 4997' >/dev/null 2>&1 &
CAP=$!
sleep 1
docker exec cell python3 /tools/cellctl.py run --trace /tools/traces/const_2M.csv --cell 1 --out "$GRES/cell_updates.csv" \
  --cell-trace "2:/tools/traces/const_1M.csv:$GRES/cell_updates_B.csv" \
  --plan /tools/traces/plan_A_B_A_20_50.csv --plan-ue "$UE_RAN_IP" --t-ho "$T_HO_S" --switch-log "$GRES/switch.csv" \
  --duration "$TRACE_S" --dt 0.1 --queue-limit "$QLIM" > "$OUT/cell_run.txt" 2>&1 &
CTL=$!
probe --duration "$PROBE_S" --out "$GRES/probe.csv" > "$OUT/probe.txt" 2>&1 &
PRB=$!
wait "$CTL" || { r=$?; echo "controller: run INVALID (rc=$r)"; INVALID="$INVALID controller_rc=$r"; }
wait "$PRB" || { r=$?; echo "probe: run INVALID (rc=$r)"; INVALID="$INVALID probe_rc=$r"; }
wait "$CAP" || true
wait "$PLD" || true
docker cp drone:/tmp/server_rx.csv "$OUT/server_rx.csv" >/dev/null 2>&1 || INVALID="$INVALID server_rx_log_missing"

RLF_AFTER=$(rlf_count)
"$ROOT/tools/run-meta.sh" --thermal > "$OUT/meta_fim.txt"
echo "rlf_lines_before=$RLF_BEFORE rlf_lines_after=$RLF_AFTER" | tee "$OUT/rlf.txt"
[ "$RLF_AFTER" -eq "$RLF_BEFORE" ] || FLAGS="$FLAGS radio_link_failure"

docker run --rm -v "$OUT":/out --entrypoint sh "$CAP_IMG" -c \
  "tshark -r /out/ran_rls.pcap -T fields -e frame.time_epoch -e ip.src -e frame.len -e udp.payload 2>/dev/null" \
  > "$OUT/ran_frames.tsv" || true
python3 "$ROOT/tools/rls-types.py" "$OUT/ran_frames.tsv" | tee "$OUT/rls_types.txt"
[ "$(wc -l < "$OUT/ran_frames.tsv")" -gt 100 ] || { echo "ERROR: ran capture empty; run INVALID"; INVALID="$INVALID ran_capture_empty"; }
[ "$(grep -c . "$OUT/probe.csv" 2>/dev/null || echo 0)" -gt $((RATE * PROBE_S)) ] || INVALID="$INVALID probe_csv_short"

python3 "$ROOT/tools/m4a-analyze.py" "$OUT" > "$OUT/analysis.stdout" 2>&1
RC_AN=$?
cat "$OUT/analysis.stdout"
case "$RC_AN" in
  0) ;;
  1) FLAGS="$FLAGS $(python3 -c "import json;print(' '.join(json.load(open('$OUT/analysis.json'))['flags']))")" ;;
  *) INVALID="$INVALID analysis_rc=$RC_AN" ;;
esac
if [ -f "$OUT/analysis.json" ] && [ "$RC_AN" -le 1 ]; then
  python3 "$ROOT/tools/m3-outliers.py" "$OUT" || INVALID="$INVALID outlier_analysis_failed"
fi
{
  if [ -z "$INVALID" ]; then echo "instrument_valid=1"; else echo "instrument_valid=0"; fi
  echo "invalid_reasons=${INVALID# }"
  echo "result_flags=${FLAGS# }"
} > "$OUT/validity.txt"
cat "$OUT/validity.txt"
"$ROOT/tools/hash-results.sh" "$RUN" >/dev/null
grep -q "instrument_valid=1" "$OUT/validity.txt"
