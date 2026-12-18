#!/usr/bin/env bash
# m4a-v2p-check.sh — V2' functional gate for the phase-2 actuator (logbook 2026-12-16, amendment V2').
#
# Plan tools/traces/plan_v2p_synthetic.csv: HO, OUTAGE, cross-cell RLF, same-cell RLF and 3 OUTAGE of 2000 ms.
# One live stack session, two one-way 200 Hz streams (100 B), RLS capture at the gNB `ran` interface (UE frames at
# ingress, gNB frames at egress) and at ifb0 egress. tools/m4a-v2p-analyze.py judges V2'-C (no control frame lost)
# and V2'-D (no message sent inside a drop is delivered; in-flight messages below L_q). Also checked: C-14b per
# event, p99 start_lag_ms <= 5 ms, zero unassigned gaps, same C2 IP, unchanged RLF/PDU logs, check.sh ALL OK.
# Functional evidence only, not paper data. One run per boot. Run only after the owner pushes the code.
#
# Usage: tools/m4a-v2p-check.sh [run_name=m4a_v2p_check_<timestamp>]
#        tools/m4a-v2p-check.sh --dry-run   (no docker, no measurement: checks the plan, the files and the syntax)
#        tools/m4a-v2p-check.sh --help
set -euo pipefail
# Never exit silently: report the line and exit code of any command that aborts the script.
trap 'rc=$?; echo "m4a-v2p-check: aborted at line $LINENO (rc=$rc)" >&2' ERR
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLAN="tools/traces/plan_v2p_synthetic.csv"

case "${1:-}" in
  -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 0 ;;
  --dry-run)
    bash -n "${BASH_SOURCE[0]}"
    for f in tools/m4a-v2p-analyze.py tools/m4a-v2p-selftest.py tools/c2-gaps.py tools/cellctl.py tools/run-meta.sh \
             tools/hash-results.sh compose/up.sh compose/down.sh compose/check.sh; do
      [ -e "$ROOT/$f" ] || { echo "missing: $f"; exit 1; }
    done
    for f in tools/m4a-v2p-analyze.py tools/m4a-v2p-selftest.py tools/run-meta.sh tools/hash-results.sh compose/up.sh \
             compose/down.sh compose/check.sh; do
      [ -x "$ROOT/$f" ] || { echo "not executable: $f"; exit 1; }
    done
    python3 - "$ROOT" "$PLAN" <<'PYEOF'
import sys
sys.path.insert(0, sys.argv[1] + "/tools")
from plan_io import read_plan
import cellctl
ev = cellctl.validate_events(read_plan(sys.argv[1] + "/" + sys.argv[2])["events"])
assert len(ev) == 8, len(ev)
assert sum(e["interruption_ms"] == 2000 for e in ev) == 3
assert {e["event"] for e in ev} == {"HO", "OUTAGE", "RLF"}
last = ev[-1]
assert last["t_start_s"] + last["interruption_ms"] / 1000 < 50, "plan must end before cellctl --duration 50"
print("plan ok:", ", ".join(f"{e['event']}@{e['t_start_s']:g}s/{e['interruption_ms']:g}ms" for e in ev))
PYEOF
    echo "dry run ok: syntax, files, execute bits and plan; nothing was started"
    exit 0 ;;
esac

source "$ROOT/compose/env.sh"
RUN="${1:-m4a_v2p_check_$(date +%Y%m%d-%H%M%S)}"
OUT="$ROOT/results/$RUN"; GRES="/results/$RUN"; CAP_IMG="${CAP_IMG:-free5gc-compose-gcs}"
[ ! -e "$OUT" ] || { echo "$OUT exists; names are never reused"; exit 1; }
"$ROOT/tools/run-meta.sh" --check-ac
BOOT0="$(cat /proc/sys/kernel/random/boot_id)"
# One measurement per boot: an earlier gap, R3, V2 or V2' session in this boot makes this boot used.
if grep -lq "^boot_id=$BOOT0\$" "$ROOT/results"/m4a_gap*_boot*.txt "$ROOT/results"/m4a_r3*_boot.txt "$ROOT/results"/m4a_v2*_boot.txt 2>/dev/null \
   || grep -lEq "^boot_id=$BOOT0( |\$)" "$ROOT/results"/m4a_v2*_check_*/session.txt 2>/dev/null; then
  echo "boot_id was used by an earlier measurement session; reboot first"; exit 1
fi
mkdir -p "$OUT"
echo "boot_id=$BOOT0" > "$ROOT/results/${RUN}_boot.txt"
echo "boot_id=$BOOT0" > "$OUT/session.txt"
# Start from containers created now: docker logs survive a restart, and check.sh counts PDU sessions in them.
RUN_NAME="${RUN}_down_before" "$ROOT/compose/down.sh" --purge > "$OUT/down_before.log" 2>&1
"$ROOT/compose/up.sh" > "$OUT/up.log" 2>&1
for _ in $(seq 1 120); do docker logs drone 2>&1 | grep "Startup script returned successfully" >/dev/null && break; sleep 1; done
sleep 10
trap 'docker exec cell python3 /tools/cellctl.py teardown >/dev/null 2>&1 || true' EXIT
C2_IF=$(docker exec ue ip -4 -o addr show | awk '$2 ~ /^uesimtun/ && index($4,"10.61.")==1 {print $2; exit}')
DRONE_IP=$(docker exec ue ip -4 -o addr show "$C2_IF" | awk '{print $4}' | cut -d/ -f1)
UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1)
GNB_RAN_IF=$(docker exec ueransim ip -4 -o addr show | awk 'index($4,"10.100.202.")==1 {print $2; exit}')
RLF0=$({ docker logs ue 2>&1; docker logs ueransim 2>&1; } | grep -i -E "lost|rlf|radio link" | grep -v -i authentication | wc -l || true)
PDU0=$({ docker logs ue 2>&1; docker logs ueransim 2>&1; } | grep -c -i "PDU Session" || true)
echo "boot_id=$BOOT0 ue_ran=$UE_RAN_IP drone_ip_before=$DRONE_IP" > "$OUT/session.txt"
"$ROOT/compose/check.sh" > "$OUT/check_before.txt" 2>&1
grep "ALL OK" "$OUT/check_before.txt" >/dev/null || { echo "check.sh before the run is not ALL OK:"; grep FAIL "$OUT/check_before.txt"; exit 1; }

docker exec cell python3 /tools/cellctl.py setup --cells 2 --ue-ip "$UE_RAN_IP@1" --rate-down 1000000 --rate-up 1000000 | tail -1
# Capture the gNB ran interface (UE frames at ingress, gNB frames at egress) and ifb0 egress (UE frames after the queue).
docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout \
  "$CAP_IMG" 75 tcpdump -i "$GNB_RAN_IF" -s 128 -w /out/dl.pcap 'udp port 4997' >/dev/null 2>&1 & C1=$!
docker run --rm --net container:ueransim --cap-add NET_RAW --cap-add NET_ADMIN -v "$OUT":/out --entrypoint timeout \
  "$CAP_IMG" 75 tcpdump -i ifb0 -s 128 -w /out/ul.pcap 'udp port 4997' >/dev/null 2>&1 & C2=$!
# Start one-way receivers, then senders.
docker exec -d drone sh -c "timeout 70 python3 /tools/c2probe.py recv --port 15001 --duration 65 --out /tmp/g2d_recv.csv > /tmp/g2d_recv.txt 2>&1"
docker exec -d gcs sh -c "timeout 70 python3 /tools/c2probe.py recv --port 15002 --duration 65 --out $GRES/d2g_recv.csv > $GRES/d2g_recv.txt 2>&1"
sleep 1
docker exec gcs python3 /tools/c2probe.py send --dst "$DRONE_IP" --port 15001 --rate 200 --size 100 --duration 60 --out "$GRES/g2d_send.csv" > "$OUT/g2d_send.txt" 2>&1 & S1=$!
docker exec drone python3 /tools/c2probe.py send --dst "$GCS_IP" --port 15002 --rate 200 --size 100 --duration 60 --out /tmp/d2g_send.csv > "$OUT/d2g_send.txt" 2>&1 & S2=$!
sleep 2
docker exec cell python3 /tools/cellctl.py run --trace /tools/traces/const_2M.csv --cell 1 --out "$GRES/cell_updates.csv" \
  --cell-trace "2:/tools/traces/const_1M.csv:$GRES/cell_updates_B.csv" \
  --plan "/$PLAN" --plan-ue "$UE_RAN_IP" --switch-log "$GRES/switch.csv" \
  --duration 50 --dt 0.1 --queue-limit 50 > "$OUT/cell_run.txt" 2>&1 & CTL=$!
wait "$CTL"
wait "$S1"; wait "$S2"
# tcpdump is bounded by timeout; rc=124 is the expected end, other codes fail.
for cap_pid in "$C1" "$C2"; do
  if wait "$cap_pid"; then :; else rc=$?; [ "$rc" = 124 ] || { echo "capture failed rc=$rc"; exit "$rc"; }; fi
done
docker cp drone:/tmp/g2d_recv.csv "$OUT/g2d_recv.csv"
docker cp drone:/tmp/d2g_send.csv "$OUT/d2g_send.csv"
for f in dl ul; do docker run --rm -v "$OUT":/out --entrypoint sh "$CAP_IMG" -c "tshark -r /out/$f.pcap -T fields -e frame.time_epoch -e ip.src -e frame.len -e udp.payload 2>/dev/null" > "$OUT/$f.tsv"; done
IP_AFTER=$(docker exec ue ip -4 -o addr show "$C2_IF" | awk '{print $4}' | cut -d/ -f1)
RLF1=$({ docker logs ue 2>&1; docker logs ueransim 2>&1; } | grep -i -E "lost|rlf|radio link" | grep -v -i authentication | wc -l || true)
PDU1=$({ docker logs ue 2>&1; docker logs ueransim 2>&1; } | grep -c -i "PDU Session" || true)
echo "rlf_before=$RLF0 rlf_after=$RLF1 pdu_before=$PDU0 pdu_after=$PDU1 drone_ip_after=$IP_AFTER" >> "$OUT/session.txt"
"$ROOT/compose/check.sh" > "$OUT/check_after.txt" 2>&1
grep "ALL OK" "$OUT/check_after.txt" >/dev/null || { echo "check.sh after the run is not ALL OK:"; grep FAIL "$OUT/check_after.txt"; exit 1; }
# A failed verdict must not skip the other checks or the hashes: collect every result, then decide.
FAILED=0
if python3 "$ROOT/tools/m4a-v2p-analyze.py" "$OUT" | tee "$OUT/v2p_capture.txt"; then :; else FAILED=1; fi
python3 "$ROOT/tools/c2-gaps.py" "$OUT" > "$OUT/c2gaps.txt" 2>&1 || { echo "c2-gaps failed, see $OUT/c2gaps.txt"; FAILED=1; }
if python3 - <<PYEOF
import json, pathlib
run=pathlib.Path("$OUT")
g=json.loads((pathlib.Path("$ROOT/results/analysis/c2gaps")/run.name/"gaps.json").read_text())
assert len(g["switches"]) == 8, len(g["switches"])
assert {s.get("event", "HO") for s in g["switches"]} == {"HO", "OUTAGE", "RLF"}
assert all(all(s.get("c14b_ok", {}).values()) for s in g["switches"] if s["t_ho_ms"] > 0), "C-14b"
assert len(g.get("unassigned_violations", [])) == 0, "unassigned violations"
assert "$IP_AFTER" == "$DRONE_IP", "C2 IP changed"
assert "$RLF0" == "$RLF1" and "$PDU0" == "$PDU1", "RLF or PDU log changed"
PYEOF
then :; else echo "post-run assertions failed"; FAILED=1; fi
"$ROOT/tools/hash-results.sh" "$RUN" >/dev/null
if [ "$FAILED" = 0 ]; then echo "V2' functional gate PASS: $OUT"; else echo "V2' functional gate FAIL: $OUT"; exit 1; fi
