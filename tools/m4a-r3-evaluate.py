#!/usr/bin/env python3
"""m4a-r3-evaluate.py [--gaps-root DIR] <run_dir>... — fixed gate of R3 (2026-12-16) and R3b (2026-12-18).

Functional regression of the phase-2 actuator on the v1 step-C plan; not paper data. Per run:
  (a) instrument valid (validity.txt), exactly 8 events, all HO, with the run's T_HO;
  (b) T_HO > 0: C-14b present and OK in both directions for every switch;
  (c) T_HO = 0: D <= 10 ms in both directions for every switch (c2-gaps.py computes no C-14b at window 0);
  (d) classification equals the step-C prediction (C-3b): per T_s, the number of switches whose D exceeds
      R + T_s equals the fixed table EXPECTED below;
  (e) zero unassigned violations; over all runs, start_lag_ms p99 <= 5 ms.
Mode and T_HO are read from meta.txt and must agree with gaps.json. The script does not change any file.
"""
import argparse
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
T_S = (0, 100, 300, 1000)
D_T0_MAX_MS = 10.0
LAG_P99_MAX_MS = 5.0
N_EVENTS = 8
# Step-C table (data/manifests/m4a_gap_c1_boot2_aggregate.md), C-3b: violating switches out of 8, per T_s.
EXPECTED = {
    ("stick", 0): {0: 0, 100: 0, 300: 0, 1000: 0},
    ("stick", 100): {0: 8, 100: 0, 300: 0, 1000: 0},
    ("stick", 300): {0: 8, 100: 8, 300: 0, 1000: 0},
    ("waypoints", 0): {0: 0, 100: 0, 300: 0, 1000: 0},
    ("waypoints", 100): {0: 0, 100: 0, 300: 0, 1000: 0},
    ("waypoints", 300): {0: 0, 100: 0, 300: 0, 1000: 0},
}


def p99(xs):
    s = sorted(xs)
    return s[min(len(s) - 1, int(round(.99 * (len(s) - 1))))] if s else float("nan")


def read_kv(path):
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def eval_run(run, gaps_root):
    """Return (ok, reasons, lags) for one run directory."""
    why = []
    valid = (run / "validity.txt").exists() and "instrument_valid=1" in (run / "validity.txt").read_text()
    if not valid:
        why.append("(a) instrument not valid")
    meta = read_kv(run / "meta.txt")
    mode = meta.get("mode")
    try:
        t_ho = int(float(meta.get("t_ho_ms", "nan")))
    except ValueError:
        t_ho = None
    if (mode, t_ho) not in EXPECTED:
        why.append(f"meta.txt mode/t_ho_ms unknown: {mode}/{t_ho}")
    lags = []
    sw = run / "switch.csv"
    if sw.exists():
        with open(sw) as f:
            lags = [float(r["start_lag_ms"]) for r in csv.DictReader(f) if r.get("start_lag_ms")]
    gap = gaps_root / run.name / "gaps.json"
    if not gap.exists():
        return False, why + ["missing gaps.json"], lags
    g = json.loads(gap.read_text())
    ev = g.get("switches", [])
    if mode not in g.get("R_ms", {}):
        why.append(f"gaps.json R_ms {list(g.get('R_ms', {}))} does not match mode {mode}")
    # (a)
    if len(ev) != N_EVENTS:
        why.append(f"(a) {len(ev)} events, expected {N_EVENTS}")
    if len(lags) != N_EVENTS:
        why.append(f"(a) switch.csv has {len(lags)} start_lag_ms rows, expected {N_EVENTS}")
    for e in ev:
        if e.get("event") != "HO":
            why.append(f"(a) event {e.get('i')} is {e.get('event')}, expected HO")
        if t_ho is not None and abs(float(e.get("t_ho_ms", -1)) - t_ho) > 1e-6:
            why.append(f"(a) event {e.get('i')} t_ho_ms={e.get('t_ho_ms')} != {t_ho}")
    for e in ev:
        d = e.get("D_ms", {})
        unterm = any(e.get("unterminated", {}).values())
        if len(d) != 2:
            why.append(f"event {e.get('i')}: D in {len(d)} directions, expected 2")
        if t_ho == 0:  # (c)
            bad = {k: v for k, v in d.items() if not (isinstance(v, (int, float)) and math.isfinite(v) and v <= D_T0_MAX_MS)}
            if bad or unterm:
                why.append(f"(c) event {e.get('i')}: D > {D_T0_MAX_MS:g} ms or unterminated: {bad or 'unterminated'}")
        else:  # (b)
            c14 = e.get("c14b_ok", {})
            if len(c14) != 2 or not all(c14.values()):
                why.append(f"(b) event {e.get('i')}: C-14b {c14 or 'not computed'}")
    # (d)
    if (mode, t_ho) in EXPECTED:
        for ts, want in EXPECTED[(mode, t_ho)].items():
            key = f"{mode}_Ts{ts}"
            got = sum(1 for e in ev if e.get("violation", {}).get(key))
            if any(key not in e.get("violation", {}) for e in ev):
                why.append(f"(d) {key} missing in some event")
            if got != want:
                why.append(f"(d) {key}: {got} of {len(ev)} switches violate, step C predicts {want}")
    # (e) per run
    un = len(g.get("unassigned_violations", []))
    if un:
        why.append(f"(e) {un} unassigned violations")
    return not why, why, lags


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gaps-root", default=str(ROOT / "results" / "analysis" / "c2gaps"))
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args(argv)
    ok, all_lag = True, []
    for name in a.runs:
        run = Path(name)
        run_ok, why, lags = eval_run(run, Path(a.gaps_root))
        all_lag += lags
        meta = read_kv(run / "meta.txt")
        print(f"{'PASS' if run_ok else 'FAIL'} {run.name}: mode={meta.get('mode')} t_ho={meta.get('t_ho_ms')} "
              f"lag_max={(max(lags) if lags else float('nan')):.3f} ms" + ("" if run_ok else " | " + "; ".join(why)))
        ok &= run_ok
    lag = p99(all_lag)
    if not all_lag or lag > LAG_P99_MAX_MS:
        print(f"FAIL (e) start_lag_ms p99={lag:.3f} ms over {len(all_lag)} events (limit {LAG_P99_MAX_MS:g} ms)")
        ok = False
    print(f"summary: runs={len(a.runs)} events={len(all_lag)} lag_p99={lag:.3f} ms verdict={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
