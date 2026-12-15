#!/usr/bin/env bash
# m4a-gap-run.sh — step C: ONE run of the C2-interruption measurement (logbook 2026-12-15, C-1 to C-12).
# Needs the stack up with C2_TELEMETRY_PROFILE=<mode> (the session script does it).
#
#   two one-way streams at 200 Hz (c2probe send/recv): GCS -> drone (port 15001) and drone -> GCS (port 15002),
#   message size 24 B (stick) or 100 B (waypoints); telemetry MAVLink of the mode ON as background (measured rate kept)
#   cells A = 2 Mb/s, B = 1 Mb/s; synthetic trajectory and MODELLED signal (tools/signal-plan.py): 8 switches at
#   10, 20, ..., 80 s; T_HO 0 (re-point only), 100 or 300 ms; trace 90 s, streams 98 s; 20 s reference at 100 Mb/s
# Instrument-invalid (C-12): stream or controller exit code != 0, not 8 switch events, missing/incomplete receive or
# send logs, empty ran capture, new UE registration or PDU-session lines, RLF lines changed, check.sh not ALL OK
# after the run, boot_id changed, battery. Analysis: tools/c2-gaps.py -> results/analysis/c2gaps/<run>/.
#
# Usage: tools/m4a-gap-run.sh <run_name> <t_ho_ms> <stick|waypoints>
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
RUN="${1:?usage: m4a-gap-run.sh <run> <t_ho_ms> <stick|waypoints>}"
T_HO_MS="${2:?}"
MODE="${3:?}"
case "$MODE" in stick) SIZE=24; R_MS=40 ;; waypoints) SIZE=100; R_MS=1000 ;; *) echo "mode must be stick or waypoints"; exit 1 ;; esac
T_HO_S=$(python3 -c "print($T_HO_MS / 1000)")
TRACE_S=90; STREAM_S=98; RATE=200; QLIM=50
CAP_IMG="${CAP_IMG:-free5gc-compose-gcs}"
OUT="$ROOT/results/$RUN"; GRES="/results/$RUN"
[ ! -e "$OUT" ] || { echo "$OUT exists: names are never reused"; exit 1; }
mkdir -p "$OUT"
INVALID=""; FLAGS=""
"$ROOT/tools/run-meta.sh" --check-ac || INVALID="$INVALID battery"
BOOT0="$(cat /proc/sys/kernel/random/boot_id)"
{ "$ROOT/tools/run-meta.sh"; echo "mode=$MODE"; echo "t_ho_ms=$T_HO_MS"; echo "msg_size_B=$SIZE"; echo "R_ms=$R_MS"
  echo "stream_rate_hz=$RATE"; echo "cells=A:2Mb/s,B:1Mb/s"; echo "plan=plan_stepC.csv signal=signal_stepC.csv (MODELLED)"
  echo "telemetry_profile_requested=${C2_TELEMETRY_PROFILE:-waypoints}"; echo "rls_control=bypass"; echo "queue_limit_pkts=$QLIM"
  [ "$MODE" = stick ] && echo "label=stick, no video (not conformant: TS 22.125 note 5)"; } > "$OUT/meta.txt"
echo "boot_id=$BOOT0" > "$OUT/session.txt"

DRONE_IP=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {split($4,a,"/"); print a[1]; exit}')
UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{split($4,a,"/"); print a[1]}')
GNB_RAN_IF=$(docker exec ueransim ip -4 -o addr show | awk 'index($4,"10.100.202.")==1 {print $2; exit}')
{ [ -n "$DRONE_IP" ] && [ -n "$UE_RAN_IP" ] && [ -n "$GNB_RAN_IF" ]; } || INVALID="$INVALID ue_not_found"
echo "ue_ran=$UE_RAN_IP drone=$DRONE_IP gcs=$GCS_IP gnb_ran_if=$GNB_RAN_IF" >> "$OUT/session.txt"

trap 'docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1' EXIT
cell() { docker exec cell python3 /tools/cellctl.py "$@"; }
ue_logs() { docker logs ue 2>&1; docker logs ueransim 2>&1; }
rlf_count() { ue_logs | { grep -i -E "lost|rlf|radio link" || true; } | { grep -v -i "authentication" || true; } | wc -l; }
reg_count() { ue_logs | { grep -c -i -E "registration|PDU Session" || true; }; }

# measured telemetry rate of the mode (C-4), before the trace
"$ROOT/tools/telemetry-rate.sh" 10 > "$OUT/telemetry_rate.txt" 2>&1   # its capture ends by timeout: rc != 0 is normal
grep "^application:" "$OUT/telemetry_rate.txt" >/dev/null || FLAGS="$FLAGS telemetry_rate_unmeasured"
RLF0=$(rlf_count); REG0=$(reg_count)

# streams: receivers first, then senders. run_streams <duration> <prefix>
run_streams() {
  local DUR="$1" P="$2"
  docker exec -d drone sh -c "timeout $((DUR + 6)) python3 /tools/c2probe.py recv --port 15001 --duration $((DUR + 4)) --out /tmp/${P}g2d_recv.csv > /tmp/${P}g2d_recv.txt 2>&1"
  docker exec -d gcs sh -c "timeout $((DUR + 6)) python3 /tools/c2probe.py recv --port 15002 --duration $((DUR + 4)) --out $GRES/${P}d2g_recv.csv > $GRES/${P}d2g_recv.txt 2>&1"
  sleep 1
  docker exec gcs python3 /tools/c2probe.py send --dst "$DRONE_IP" --port 15001 --rate $RATE --size $SIZE --duration "$DUR" \
    --out "$GRES/${P}g2d_send.csv" > "$OUT/${P}g2d_send.txt" 2>&1 &
  S1=$!
  docker exec drone python3 /tools/c2probe.py send --dst "$GCS_IP" --port 15002 --rate $RATE --size $SIZE --duration "$DUR" \
    --out "/tmp/${P}d2g_send.csv" > "$OUT/${P}d2g_send.txt" 2>&1 &
  S2=$!
}
collect_streams() {
  local P="$1"
  sleep 6
  for f in "${P}g2d_recv.csv" "${P}g2d_recv.txt" "${P}d2g_send.csv"; do
    docker cp "drone:/tmp/$f" "$OUT/$f" >/dev/null 2>&1 || INVALID="$INVALID missing_${P}${f%%.*}"
  done
}

echo "== reference: both cells at 100 Mb/s, 20 s"
cell setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 100000000 --rate-up 100000000 --queue-limit "$QLIM" | tail -1
sleep 2
run_streams 20 ref_
wait "$S1" || INVALID="$INVALID ref_g2d_send_rc=$?"
wait "$S2" || INVALID="$INVALID ref_d2g_send_rc=$?"
collect_streams ref_

echo "== trace ${TRACE_S} s: mode $MODE, T_HO ${T_HO_MS} ms, 8 switches"
cell setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 1000000 --rate-up 1000000 --queue-limit "$QLIM" | tail -1
docker run --rm --pid host -v "$ROOT/tools":/tools:ro -v "$OUT":/out --entrypoint python3 "$CAP_IMG" \
  /tools/procload.py --interval 1 --duration $((STREAM_S + 10)) --out /out/procload.csv >/dev/null 2>&1 &
PLD=$!
docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout \
  "$CAP_IMG" $((STREAM_S + 20)) tcpdump -i "$GNB_RAN_IF" -s 128 -w /out/ran_rls.pcap 'udp port 4997' >/dev/null 2>&1 &
CAP=$!
run_streams "$STREAM_S" ""
sleep 2
docker exec cell python3 /tools/cellctl.py run --trace /tools/traces/const_2M.csv --cell 1 --out "$GRES/cell_updates.csv" \
  --cell-trace "2:/tools/traces/const_1M.csv:$GRES/cell_updates_B.csv" \
  --plan /tools/traces/plan_stepC.csv --plan-ue "$UE_RAN_IP" --t-ho "$T_HO_S" --switch-log "$GRES/switch.csv" \
  --signal /tools/traces/signal_stepC.csv --signal-log "$GRES/signal.csv" --signal-alert-dbm -100 \
  --duration "$TRACE_S" --dt 0.1 --queue-limit "$QLIM" > "$OUT/cell_run.txt" 2>&1
CRC=$?
[ "$CRC" = 0 ] || INVALID="$INVALID controller_rc=$CRC"
wait "$S1" || INVALID="$INVALID g2d_send_rc=$?"
wait "$S2" || INVALID="$INVALID d2g_send_rc=$?"
collect_streams ""
wait "$CAP" || true
wait "$PLD" || true
docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1

# validity (C-12)
NSW=$(($(grep -c . "$OUT/switch.csv" 2>/dev/null || echo 1) - 1))
[ "$NSW" = 8 ] || INVALID="$INVALID switch_events=$NSW"
for f in g2d_send.csv g2d_recv.csv d2g_send.csv d2g_recv.csv; do
  [ "$(grep -c . "$OUT/$f" 2>/dev/null || echo 0)" -gt $((RATE * STREAM_S / 2)) ] || INVALID="$INVALID incomplete_${f%%.*}"
done
[ "$(stat -c %s "$OUT/ran_rls.pcap" 2>/dev/null || echo 0)" -gt 100000 ] || INVALID="$INVALID ran_capture_empty"
RLF1=$(rlf_count); REG1=$(reg_count)
echo "rlf_lines_before=$RLF0 rlf_lines_after=$RLF1" > "$OUT/rlf.txt"
echo "registration_or_pdu_lines_before=$REG0 after=$REG1" >> "$OUT/rlf.txt"
[ "$RLF1" = "$RLF0" ] || INVALID="$INVALID radio_link_failure"
[ "$REG1" = "$REG0" ] || INVALID="$INVALID re_registration_or_new_pdu_session"
C2_TELEMETRY_PROFILE="$MODE" "$ROOT/compose/check.sh" > "$OUT/check_after.txt" 2>&1
tail -2 "$OUT/check_after.txt" | grep "ALL OK" >/dev/null || INVALID="$INVALID check_after_failed"
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$BOOT0" ] || INVALID="$INVALID boot_id_changed"
"$ROOT/tools/run-meta.sh" --thermal > "$OUT/meta_fim.txt"

python3 "$ROOT/tools/c2-gaps.py" "$OUT" > "$OUT/c2gaps.stdout" 2>&1 || INVALID="$INVALID analysis_failed"
python3 -c "import json,sys; g=json.load(open('$ROOT/results/analysis/c2gaps/$RUN/gaps.json')); sys.exit(1 if g.get('warmup_lost') else 0)" \
  || FLAGS="$FLAGS warmup_loss"
{
  if [ -z "$INVALID" ]; then echo "instrument_valid=1"; else echo "instrument_valid=0"; fi
  echo "invalid_reasons=${INVALID# }"
  echo "result_flags=${FLAGS# }"
} > "$OUT/validity.txt"
cat "$OUT/validity.txt"
"$ROOT/tools/hash-results.sh" "$RUN" >/dev/null
grep "instrument_valid=1" "$OUT/validity.txt" >/dev/null
