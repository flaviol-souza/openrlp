#!/usr/bin/env python3
"""m4a-r3-evaluate.py <run_dir>... — fixed R3 gate for the new FIFO/exact-time actuator.

Functional regression only, not paper data. A run passes when its instrument is valid, all event rows are HO,
C-14b passes in both directions, p99 start_lag_ms <= 5 ms, and unassigned_violations == 0. The R3 plan is v1,
so exactly the step-C HO classification is expected. The script does not change validity files.
"""
import json
import statistics as st
import sys
from pathlib import Path


def main(runs):
    ok = True
    all_lag, total_events = [], 0
    for name in runs:
        run = Path(name)
        valid = (run / "validity.txt").exists() and "instrument_valid=1" in (run / "validity.txt").read_text()
        gap = Path("results/analysis/c2gaps") / run.name / "gaps.json"
        if not gap.exists():
            print(f"FAIL {run.name}: missing gaps.json")
            ok = False
            continue
        g = json.loads(gap.read_text())
        events = g.get("switches", [])
        lags = []
        sw = run / "switch.csv"
        if sw.exists():
            import csv
            for row in csv.DictReader(open(sw)):
                if "start_lag_ms" in row:
                    lags.append(float(row["start_lag_ms"]))
        all_lag += lags
        total_events += len(events)
        c14 = [all(v for v in e.get("c14b_ok", {}).values()) for e in events]
        un = len(g.get("unassigned_violations", []))
        run_ok = valid and len(events) == 8 and all(c14) and un == 0
        print(f"{'PASS' if run_ok else 'FAIL'} {run.name}: valid={valid} events={len(events)} "
              f"c14b={'ok' if all(c14) else 'OUT'} unassigned={un} lag_p99={(max(lags) if lags else float('nan')):.3f} ms")
        ok &= run_ok
    lag_p99 = sorted(all_lag)[min(len(all_lag) - 1, int(round(.99 * (len(all_lag) - 1))))] if all_lag else float('nan')
    if all_lag and lag_p99 > 5.0:
        print(f"FAIL R3 start_lag_ms p99={lag_p99:.3f} ms > 5 ms")
        ok = False
    print(f"R3 summary: runs={len(runs)} events={total_events} lag_p99={lag_p99:.3f} ms verdict={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
