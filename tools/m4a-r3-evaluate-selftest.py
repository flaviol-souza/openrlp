#!/usr/bin/env python3
"""m4a-r3-evaluate-selftest.py — synthetic selftest of the R3/R3b gate (logbook 2026-12-18, R3b-5).

Builds synthetic run directories (validity.txt, meta.txt, switch.csv, gaps.json) in a temporary folder and checks
that clean runs pass and that each injected fault is detected by tools/m4a-r3-evaluate.py:
T_HO = 0 switch with D = 15 ms; a waypoints switch that violates; a missing event; start_lag_ms of 6 ms;
plus: C-14b missing at T_HO > 0, C-14b out, stick T_HO = 100 without the predicted violations, an unassigned
violation, an invalid instrument, and a non-HO event.
"""
import contextlib
import copy
import importlib.util
import io
import json
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ev", HERE / "m4a-r3-evaluate.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)
R = {"stick": 40.0, "waypoints": 1000.0}
DIRS = ("GCS->drone", "drone->GCS")


def clean(mode, t_ho):
    """A run as the current actuator produces it: D = window + ~6 ms, window = T_HO + ~2 ms (0 at T_HO = 0)."""
    sw = []
    for i in range(1, 9):
        window = 0.0 if t_ho == 0 else t_ho + 2.2
        d = 6.4 if t_ho == 0 else window + 6.0
        rec = {"i": i, "event": "HO", "t_ho_ms": float(t_ho), "window_ms": window,
               "D_ms": {k: d for k in DIRS}, "unterminated": {k: False for k in DIRS}, "c14b_ok": {},
               "violation": {f"{mode}_Ts{ts}": d > R[mode] + ts for ts in ev.T_S}}
        if t_ho:
            rec["c14b_ok"] = {k: window <= d <= window + 10 for k in DIRS}
        sw.append(rec)
    gaps = {"R_ms": {mode: R[mode]}, "switches": sw, "unassigned_violations": []}
    return {"mode": mode, "t_ho": t_ho, "valid": True, "lags": [1.3] * 8, "gaps": gaps}


def write(base, name, r):
    run = base / name
    run.mkdir()
    (run / "validity.txt").write_text(f"instrument_valid={1 if r['valid'] else 0}\n")
    (run / "meta.txt").write_text(f"mode={r['mode']}\nt_ho_ms={r['t_ho']}\n")
    (run / "switch.csv").write_text("event,start_lag_ms\n" + "".join(f"HO,{x}\n" for x in r["lags"]))
    g = base / "gaps" / name
    g.mkdir(parents=True)
    (g / "gaps.json").write_text(json.dumps(r["gaps"]))
    return str(run)


def verdict(base, runs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = ev.main(["--gaps-root", str(base / "gaps")] + runs)
    return rc, out.getvalue()


def fault(name, mode, t_ho, mutate, expect):
    r = clean(mode, t_ho)
    mutate(r)
    return name, r, expect


def m_d15(r):
    r["gaps"]["switches"][3]["D_ms"]["drone->GCS"] = 15.0


def m_wp_violate(r):
    e = r["gaps"]["switches"][5]
    e["D_ms"]["GCS->drone"] = 1050.0
    e["violation"]["waypoints_Ts0"] = True


def m_missing(r):
    r["gaps"]["switches"].pop()
    r["lags"].pop()


def m_lag6(r):
    r["lags"][2] = 6.0


def m_c14_missing(r):
    r["gaps"]["switches"][0]["c14b_ok"] = {}


def m_c14_out(r):
    r["gaps"]["switches"][1]["c14b_ok"]["GCS->drone"] = False


def m_stick100_none(r):
    for e in r["gaps"]["switches"]:
        e["violation"]["stick_Ts0"] = False


def m_unassigned(r):
    r["gaps"]["unassigned_violations"] = [{"direction": "GCS->drone", "gap_ms": 60.0, "later_ns": 1}]


def m_invalid(r):
    r["valid"] = False


def m_not_ho(r):
    r["gaps"]["switches"][4]["event"] = "OUTAGE"


FAULTS = [
    fault("t0_D15", "stick", 0, m_d15, "(c)"),
    fault("waypoints_violates", "waypoints", 100, m_wp_violate, "(d)"),
    fault("missing_event", "waypoints", 0, m_missing, "(a)"),
    fault("lag6", "stick", 0, m_lag6, "(e) start_lag_ms"),
    fault("c14b_missing", "waypoints", 300, m_c14_missing, "(b)"),
    fault("c14b_out", "waypoints", 100, m_c14_out, "(b)"),
    fault("stick100_no_violation", "stick", 100, m_stick100_none, "(d)"),
    fault("unassigned", "waypoints", 300, m_unassigned, "(e)"),
    fault("invalid", "stick", 0, m_invalid, "(a) instrument"),
    fault("not_ho", "waypoints", 0, m_not_ho, "(a)"),
]


def main():
    ok = True
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        # clean: the 12-run R3b design plus the R3 cells
        cells = [("stick", 0), ("waypoints", 0), ("waypoints", 100), ("waypoints", 300)] * 3 + [("stick", 100), ("stick", 300)]
        runs = [write(base, f"clean{i}_{m}_t{t}", clean(m, t)) for i, (m, t) in enumerate(cells)]
        rc, out = verdict(base, runs)
        good = rc == 0 and "verdict=PASS" in out
        print(f"{'OK' if good else 'FAIL'} clean set of {len(runs)} runs passes")
        ok &= good
        for name, r, expect in FAULTS:
            # each fault run is evaluated together with clean runs, so the lag p99 is over a realistic number of events
            # except lag6, which is evaluated alone (8 events: p99 is the maximum)
            fr = write(base, f"fault_{name}", copy.deepcopy(r))
            rc, out = verdict(base, [fr] if name == "lag6" else [fr] + runs[:3])
            good = rc == 1 and "verdict=FAIL" in out and expect in out
            print(f"{'OK' if good else 'FAIL'} fault {name} detected ({expect})")
            if not good:
                print(out)
            ok &= good
    print("selftest " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
