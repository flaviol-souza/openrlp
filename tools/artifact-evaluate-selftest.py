#!/usr/bin/env python3
"""artifact-evaluate-selftest.py — the artifact gate on synthetic data (no stack, no measurement).

A clean synthetic artifact (L with 3 steps within +-10 %, I at T_HO 0/100/300 like step C) must PASS; each injected
fault must FAIL with the expected tag; a D inside +20 ms but outside the paper's +10 ms band must PASS with an
information line. Exit code 0 if every case behaves as expected.
"""
import copy
import importlib.util
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ae", HERE / "artifact-evaluate.py")
ae = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ae)

RUNS = {"L": "art_L", "I0": "art_t0", "I100": "art_t100", "I300": "art_t300"}


def clean():
    steps = [{"rate": r, "added": e, "expected": e, "err": 0.003} for r, e in ((1e6, 3.136), (1e5, 31.36), (1e6, 3.136))]
    gaps = {}
    for c, t in (("I0", 0), ("I100", 100), ("I300", 300)):
        w = 0.0 if t == 0 else t + 2.0
        d = 6.0 if t == 0 else w + 4.0
        ev = []
        for i in range(1, 9):
            ev.append({"i": i, "event": "HO", "t_ho_ms": float(t), "window_ms": w,
                       "D_ms": {"GCS->drone": d, "drone->GCS": d + 0.5},
                       "unterminated": {"GCS->drone": False, "drone->GCS": False},
                       "violation": {f"stick_Ts{ts}": (d + 0.5) > ae.R_MS + ts for ts in (0, 100, 300, 1000)}})
        gaps[c] = {"switches": ev, "unassigned_violations": []}
    meta = {c: {"mode": "stick", "t_ho_ms": str(t)} for c, t in ae.CLAIMS.items()}
    valid = {c: True for c in RUNS}
    return {"steps": steps, "gaps": gaps, "meta": meta, "valid": valid, "runs": dict(RUNS)}


def write(case, base):
    rr, gr, ad = base / "results", base / "gaps", base / "artifact"
    for d in (rr, gr, ad):
        d.mkdir(parents=True)
    (ad / "runs.txt").write_text("".join(f"{c} {r}\n" for c, r in case["runs"].items()))
    for c, r in RUNS.items():
        (rr / r).mkdir()
        (rr / r / "validity.txt").write_text(f"instrument_valid={1 if case['valid'][c] else 0}\n")
    (rr / RUNS["L"] / "analysis.json").write_text(json.dumps({"steps": case["steps"]}))
    for c in ae.CLAIMS:
        m = case["meta"][c]
        (rr / RUNS[c] / "meta.txt").write_text("".join(f"{k}={v}\n" for k, v in m.items()))
        (gr / RUNS[c]).mkdir()
        (gr / RUNS[c] / "gaps.json").write_text(json.dumps(case["gaps"][c]))
    return ad, rr, gr


def run(case, extra=()):
    with tempfile.TemporaryDirectory() as t:
        ad, rr, gr = write(case, Path(t))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = ae.main([str(ad), "--results-root", str(rr), "--gaps-root", str(gr), *extra])
        return rc, buf.getvalue()


def fault(fn):
    c = copy.deepcopy(clean())
    fn(c)
    return c


def sw(c, claim, i=0):
    return c["gaps"][claim]["switches"][i]


CASES = [
    ("L step error 11 %", lambda c: c["steps"][1].update(err=0.11), "(L) step"),
    ("L run invalid", lambda c: c["valid"].update(L=False), "(L) m3-step run not instrument-valid"),
    ("L only 2 steps", lambda c: c["steps"].pop(), "(L) 2 steps"),
    ("I300 run invalid", lambda c: c["valid"].update(I300=False), "[I300] (V) gap run not instrument-valid"),
    ("I100 missing from runs.txt", lambda c: c["runs"].pop("I100"), "(I100) no run listed"),
    ("I0 D 25 ms", lambda c: sw(c, "I0")["D_ms"].update({"GCS->drone": 25.0}), "(I-b) event 1 GCS->drone: D 25.00"),
    ("I100 D below window", lambda c: sw(c, "I100")["D_ms"].update({"drone->GCS": 90.0}), "outside [102.00, 122.00]"),
    ("I300 D above window+20", lambda c: sw(c, "I300", 3)["D_ms"].update({"GCS->drone": 325.0}), "outside [302.00, 322.00]"),
    ("I100 a switch does not violate T_s 0", lambda c: sw(c, "I100", 2)["violation"].update(stick_Ts0=False),
     "(I-a) T_s 0: 7/8"),
    ("I300 extra violation at T_s 300", lambda c: sw(c, "I300", 5)["violation"].update(stick_Ts300=True),
     "(I-a) T_s 300: 1/8"),
    ("I0 seven events", lambda c: c["gaps"]["I0"]["switches"].pop(), "(V) 7 events"),
    ("I100 unterminated gap", lambda c: sw(c, "I100")["unterminated"].update({"GCS->drone": True}), "unterminated"),
    ("I300 meta says waypoints", lambda c: c["meta"]["I300"].update(mode="waypoints"), "(V) mode waypoints"),
    ("I100 run is T_HO 300", lambda c: c["meta"]["I100"].update(t_ho_ms="300"), "(V) meta t_ho_ms 300"),
    ("I0 event with T_HO 100", lambda c: sw(c, "I0", 4).update(t_ho_ms=100.0), "(V) event 5"),
    ("I300 unassigned violation", lambda c: c["gaps"]["I300"].update(unassigned_violations=[{"t": 1}]),
     "(V) 1 unassigned"),
]


def main():
    ok = True
    rc, out = run(clean(), ["--elapsed-s", "900"])
    good = rc == 0 and "ARTIFACT TEST: PASS" in out and "time: 15.0 min" in out and "OK" in out
    print(f"{'ok  ' if good else 'BAD '} clean artifact passes")
    ok &= good
    c = fault(lambda c: [s["D_ms"].update({"GCS->drone": s["window_ms"] + 15.0}) for s in c["gaps"]["I100"]["switches"]])
    rc, out = run(c)
    good = rc == 0 and "outside paper band" in out
    print(f"{'ok  ' if good else 'BAD '} D within +20 but outside +10 ms passes, with an info line")
    ok &= good
    rc, out = run(clean(), ["--elapsed-s", "1900"])
    good = rc == 0 and "OVER THE LIMIT" in out
    print(f"{'ok  ' if good else 'BAD '} over 30 min is reported apart, verdict unchanged")
    ok &= good
    for name, fn, tag in CASES:
        rc, out = run(fault(fn))
        good = rc == 1 and "ARTIFACT TEST: FAIL" in out and tag in out
        print(f"{'ok  ' if good else 'BAD '} fault caught: {name}" + ("" if good else f"\n{out}"))
        ok &= good
    print(f"selftest: {'PASS' if ok else 'FAIL'} ({3 + len(CASES)} cases)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
