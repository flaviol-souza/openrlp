#!/usr/bin/env bash
# m4a-step3-check.sh — M4a step 3: FUNCTIONAL check of the cell switch (H0 with drop). Not a statistical measurement.
#
# Brings up the stack, puts the drone UE in cell 1 of 2, runs a 25 Hz probe, and at about t = 5 s switches the UE to
# cell 2 with T_HO = 1 s (cellctl switch). Records:
#  1. captures on the gNB ran interface (downlink, after the queue) and on ifb0 (uplink, after the queue); the analysis
#     shows RLS control passing in both directions during the drop and zero data PDUs (tools/m4a-step3-analyze.py);
#  2. the drone's C2 IP before and after;
#  3. rlf_lines before/after (same filter as m3-step.sh) and PDU-session log lines before/after;
#  4. the number of PDU interfaces in the UE before/after and `check.sh` after the switch;
#  5. the switch log (effective instants and tc latencies).
# Output: results/m4a_step3_check_<date-time>/ (a new name every time; nothing is deleted) and check.txt with one
# PASS/FAIL line per item. Usage: tools/m4a-step3-check.sh [t_ho_seconds=1.0]
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/compose/env.sh"
T_HO="${1:-1.0}"
CAP_IMG="${CAP_IMG:-free5gc-compose-gcs}"
RUN="m4a_step3_check_$(date +%Y%m%d-%H%M%S)"
OUT="$ROOT/results/$RUN"; GRES="/results/$RUN"
mkdir -p "$OUT"
"$ROOT/tools/run-meta.sh" --check-ac
"$ROOT/tools/run-meta.sh" > "$OUT/meta.txt"
echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)" > "$OUT/session.txt"
RES_LINE() { echo "$1" | tee -a "$OUT/check.txt"; }

"$ROOT/compose/up.sh" >/dev/null 2>&1
for _ in $(seq 1 120); do docker logs drone 2>&1 | grep -q "Startup script returned successfully" && break; sleep 1; done
sleep 10
trap 'docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1; docker restart drone >/dev/null 2>&1' EXIT

C2_IF=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {print $2; exit}')
drone_ip() { docker exec ue ip -4 -o addr show "$C2_IF" | awk '{print $4}' | cut -d/ -f1; }
n_pdu() { docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ {n++} END {print n+0}'; }
rlf_count() { { docker logs ue 2>&1; docker logs ueransim 2>&1; } | { grep -i -E "lost|rlf|radio link" || true; } | { grep -v -i "authentication" || true; } | wc -l; }
pdu_lines() { { docker logs ue 2>&1; docker logs ueransim 2>&1; } | { grep -c -i "PDU Session" || true; }; }
UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1)
GNB_RAN_IF=$(docker exec ueransim ip -4 -o addr show | awk 'index($4,"10.100.202.")==1 {print $2; exit}')
IP_BEFORE=$(drone_ip); PDU_BEFORE=$(n_pdu); RLF_BEFORE=$(rlf_count); PDUL_BEFORE=$(pdu_lines)
echo "ue_ran=$UE_RAN_IP gnb_ran_if=$GNB_RAN_IF drone_ip_before=$IP_BEFORE pdu_if_before=$PDU_BEFORE rlf_before=$RLF_BEFORE pdu_log_lines_before=$PDUL_BEFORE" >> "$OUT/session.txt"
"$ROOT/compose/check.sh" > "$OUT/check_before.txt" 2>&1; tail -1 "$OUT/check_before.txt" >> "$OUT/session.txt"

docker exec cell python3 /tools/cellctl.py setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 1000000 --rate-up 1000000 | tail -1
docker exec drone pgrep -f "c2probe.py server" >/dev/null || docker exec -d drone python3 /tools/c2probe.py server
sleep 2
cap() { docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout "$CAP_IMG" 22 tcpdump -i "$1" -s 0 -w "/out/$2" 'udp port 4997' >/dev/null 2>&1; }
cap "$GNB_RAN_IF" dl.pcap & C1=$!
cap ifb0 ul.pcap & C2=$!
sleep 2
docker exec gcs python3 /tools/c2probe.py client --dst "$IP_BEFORE" --rate 25 --size 100 --duration 14 --out "$GRES/probe.csv" > "$OUT/probe.txt" 2>&1 & PRB=$!
sleep 5
docker exec cell python3 /tools/cellctl.py switch --ue-ip "$UE_RAN_IP" --to 2 --t-ho "$T_HO" --log "$GRES/switch.csv" > "$OUT/switch.txt" 2>&1; SWRC=$?
wait "$PRB"; wait "$C1"; wait "$C2"
docker exec cell python3 /tools/cellctl.py show > "$OUT/cell_show_after.txt" 2>&1
for f in dl ul; do
  docker run --rm -v "$OUT":/out --entrypoint sh "$CAP_IMG" -c \
    "tshark -r /out/$f.pcap -T fields -e frame.time_epoch -e ip.src -e frame.len -e udp.payload 2>/dev/null" > "$OUT/$f.tsv"
done
IP_AFTER=$(drone_ip); PDU_AFTER=$(n_pdu); RLF_AFTER=$(rlf_count); PDUL_AFTER=$(pdu_lines)
"$ROOT/compose/check.sh" > "$OUT/check_after.txt" 2>&1
echo "drone_ip_after=$IP_AFTER pdu_if_after=$PDU_AFTER rlf_after=$RLF_AFTER pdu_log_lines_after=$PDUL_AFTER" >> "$OUT/session.txt"
echo "rlf_lines_before=$RLF_BEFORE rlf_lines_after=$RLF_AFTER" > "$OUT/rlf.txt"

: > "$OUT/check.txt"
[ "$SWRC" = 0 ] && RES_LINE "PASS switch command ran: $(cat "$OUT/switch.txt" | cut -c1-200)" || RES_LINE "FAIL switch command rc=$SWRC"
python3 "$ROOT/tools/m4a-step3-analyze.py" "$OUT" > "$OUT/analysis.txt" 2>&1 && RES_LINE "PASS 1. captures: RLS control passes in both directions during the drop, zero data PDUs" || RES_LINE "FAIL 1. captures (see analysis.txt)"
cat "$OUT/analysis.txt" | tee -a "$OUT/check.txt"
[ "$IP_BEFORE" = "$IP_AFTER" ] && RES_LINE "PASS 2. drone C2 IP unchanged ($IP_BEFORE)" || RES_LINE "FAIL 2. drone IP $IP_BEFORE -> $IP_AFTER"
[ "$RLF_BEFORE" = "$RLF_AFTER" ] && RES_LINE "PASS 3a. rlf lines unchanged ($RLF_BEFORE)" || RES_LINE "FAIL 3a. rlf lines $RLF_BEFORE -> $RLF_AFTER"
[ "$PDUL_BEFORE" = "$PDUL_AFTER" ] && RES_LINE "PASS 3b. no new PDU-session log lines ($PDUL_BEFORE)" || RES_LINE "FAIL 3b. PDU-session log lines $PDUL_BEFORE -> $PDUL_AFTER"
{ [ "$PDU_BEFORE" = "$PDU_AFTER" ] && [ "$PDU_AFTER" = 2 ]; } && RES_LINE "PASS 4a. 2 PDU interfaces before and after" || RES_LINE "FAIL 4a. PDU interfaces $PDU_BEFORE -> $PDU_AFTER"
tail -2 "$OUT/check_after.txt" | grep -q "ALL OK" && RES_LINE "PASS 4b. check.sh ALL OK after the switch" || RES_LINE "FAIL 4b. check.sh after the switch (see check_after.txt)"
RES_LINE "INFO 5. switch log: $(tail -1 "$OUT/switch.csv" 2>/dev/null | cut -c1-300)"
RES_LINE "INFO probe: $(grep -o 'sent=.*loss=[0-9.]*%' "$OUT/probe.txt" | head -1)"
echo "results in $OUT"
