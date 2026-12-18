#!/usr/bin/env python3
"""Offline cellctl phase-2 tests: no Docker, no tc, no testbed.

Checks the v1->v2 plan conversion, overlap rejection, H0 OUTAGE/RLF drop path, event logs and start_lag_ms.
The tc calls are simulated by monkeypatching cellctl.sh; a 10 ms synthetic drop is used.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cellctl
from plan_io import read_plan



def main():
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= cond
        print(f"{'PASS' if cond else 'FAIL'} {name}")

    v1 = read_plan(Path(__file__).parent / "traces" / "plan_stepC.csv", t_ho_ms=100)
    check("v1 plan produces eight HO events", len(v1["events"]) == 8)
    check("v1 plan alternates cells", [e["to_cell"] for e in v1["events"]] == [2, 1] * 4)
    v2 = read_plan(Path(__file__).parent / "traces" / "plan_v2_synthetic.csv")
    check("v2 synthetic plan keeps HO, OUTAGE and RLF types", [e["event"] for e in v2["events"]] == ["HO", "OUTAGE", "RLF", "RLF", "HO"])
    check("v2 synthetic plan has no overlap", all(b["t_start_s"] >= a["t_start_s"] + a["interruption_ms"] / 1000 for a, b in zip(v2["events"], v2["events"][1:])))
    try:
        cellctl.validate_events([{"t_start_s": 1, "interruption_ms": 100}, {"t_start_s": 1.05, "interruption_ms": 100}])
        overlap = False
    except ValueError:
        overlap = True
    check("overlapping events are rejected before tc", overlap)

    calls = []
    cellctl.sh = lambda *args, **kwargs: calls.append(args) or ""
    cellctl.find_ue = lambda dev, ip: (10, 1)
    cellctl.ensure_drop_class = lambda dev: calls.append(("ensure_drop_class",))
    cellctl.point_data_filters = lambda dev, prio, ip, cell: calls.append(("point_data_filters", cell))
    start = time.monotonic_ns()
    outage = cellctl.apply_event("eth0", "10.0.0.2", {"event": "OUTAGE", "to_cell": 1,
                                                        "interruption_ms": 10, "t_start_s": 2, "cause": "test"}, start)
    check("OUTAGE uses the drop path and keeps the cell", outage["event"] == "OUTAGE" and outage["from"] == outage["to"] == 1)
    check("OUTAGE records start_lag_ms and effective window", "start_lag_ms" in outage and outage["window_ms"] >= 9)
    epoch_ms = (outage["epoch_drop_off_ns"] - outage["epoch_drop_on_ns"]) / 1e6
    check("OUTAGE wall-clock window equals the monotonic window", abs(epoch_ms - outage["window_ms"]) < 0.5 and epoch_ms >= 9)
    check("OUTAGE does not repoint data filters", not any(x[0] == "point_data_filters" for x in calls))
    calls.clear()
    rlf = cellctl.apply_event("eth0", "10.0.0.2", {"event": "RLF", "to_cell": 2,
                                                     "interruption_ms": 10, "t_start_s": 3, "cause": "test"}, start)
    check("RLF can repoint to another cell", rlf["event"] == "RLF" and rlf["to"] == 2 and any(x[0] == "point_data_filters" for x in calls))
    calls.clear()
    h0 = cellctl.apply_event("eth0", "10.0.0.2", {"event": "HO", "to_cell": 2,
                                                    "interruption_ms": 0, "t_start_s": 4, "cause": "test"}, start)
    check("HO at T_HO = 0 repoints only, no drop filter", h0["window_ms"] == 0.0 and any(x[0] == "point_data_filters" for x in calls)
          and not any(x[0] == "ensure_drop_class" for x in calls))
    cellctl.find_ue = lambda dev, ip: (10, 2)
    hw = cellctl.apply_event("eth0", "10.0.0.2", {"event": "HO", "to_cell": 1,
                                                    "interruption_ms": 10, "t_start_s": 5, "cause": "test"}, start)
    # R3b (2026-12-18): the T_HO = 0 return lacked four SWITCH_FIELDS and write_switch_log crashed after the run.
    for name, e in (("OUTAGE", outage), ("RLF", rlf), ("HO T_HO=0", h0), ("HO T_HO=10 ms", hw)):
        missing = [k for k in cellctl.SWITCH_FIELDS if k not in e]
        check(f"{name} event has every SWITCH_FIELDS key", not missing)
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "switch.csv"
        try:
            cellctl.write_switch_log(str(log), [outage, rlf, h0, hw])
            rows = log.read_text().strip().splitlines()
            wrote = len(rows) == 5 and all(len(r.split(",")) == len(cellctl.SWITCH_FIELDS) for r in rows)
        except Exception as exc:  # noqa: BLE001
            print(f"write_switch_log raised {exc!r}")
            wrote = False
    check("write_switch_log writes OUTAGE, RLF and HO at T_HO 0 and > 0", wrote)
    print("cellctl-selftest", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
