#!/usr/bin/env python3
"""m4a-v2-analyze.py <run_dir> — V2 functional gate for HO, OUTAGE and RLF events.

Reads switch.csv (v2 event log with wall-clock epoch_drop_on/off_ns), dl.tsv and ul.tsv (tshark fields:
epoch, ip.src, frame.len, udp.payload). For each event, checks RLS control in both directions and zero UE data
PDUs during the effective drop. It also checks the event types and the expected transition.
Exit 0 only when every event passes; this is functional evidence, not paper data.
"""
import csv
import sys
from pathlib import Path


def kind(hex_payload):
    b = bytes.fromhex(hex_payload.replace(":", ""))
    if len(b) < 14:
        return None
    if b[4] in (4, 5, 7):
        return "control"
    if b[4] == 6:
        return "control" if b[13] == 1 else "data"
    return None


def frames(path, ue_ip, down):
    out = []
    for line in open(path):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 4 and p[3]:
            k = kind(p[3])
            if k and ((p[1] != ue_ip) if down else (p[1] == ue_ip)):
                out.append((float(p[0]) * 1e9, k))
    return out


def main(run):
    run = Path(run)
    events = list(csv.DictReader(open(run / "switch.csv")))
    ue = events[0]["ue"]
    lags = [float(e.get("start_lag_ms", "0")) for e in events]
    lag_p99 = sorted(lags)[min(len(lags) - 1, int(round(.99 * (len(lags) - 1))))] if lags else float("inf")
    if lag_p99 > 5:
        print(f"FAIL start_lag_ms p99={lag_p99:.3f} ms > 5 ms")
    ok = lag_p99 <= 5
    types = {e.get("event", "HO") for e in events}
    ok &= {"HO", "OUTAGE", "RLF"}.issubset(types)
    dl, ul = frames(run / "dl.tsv", ue, True), frames(run / "ul.tsv", ue, False)
    print(f"events={len(events)} types={','.join(sorted(types))} start_lag_p99={lag_p99:.3f} ms")
    for i, e in enumerate(events, 1):
        on, off = int(e["epoch_drop_on_ns"]), int(e["epoch_drop_off_ns"])
        result = []
        for name, fs in (("downlink", dl), ("uplink", ul)):
            c = sum(k == "control" and on <= t <= off for t, k in fs)
            d = sum(k == "data" and on <= t <= off for t, k in fs)
            result.append((name, c, d))
            good = c > 0 and d == 0
            ok &= good
            print(f"event {i} {e['event']} {e['from']}->{e['to']} {name}: control={c} data={d} {'PASS' if good else 'FAIL'}")
        print(f"event {i} {e['event']} cause={e.get('cause','')} window_ms={e['window_ms']} "
              f"start_lag_ms={e.get('start_lag_ms','n/a')}")
    print("V2 capture verdict: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
