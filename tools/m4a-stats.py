#!/usr/bin/env python3
"""m4a-stats.py — RTT window statistics for the M4a isolation test (step 2).

  baseline  <run>...                   between-run SD of p50 and p99 of the RTT over the 1 Mb/s windows
                                       of step-trace runs (windows [2,30) s and [62,90) s of the trace)
  isolation3 <results_dir> <pairs.txt>  verdict of rule 3 (tools/m4a-isolation3.sh): equivalence, margin 0.5 ms
  isolation2 <results_dir> <pairs.txt>  verdict of rule 2 (tools/m4a-isolation2.sh), logbook 2026-12-05
  isolation <results_dir> <pairs.txt>   verdict of tools/m4a-isolation.sh: per test (a, b), Delta = metric(step run) -
                                       metric(control run) over trace window [30+guard, 60) s, 5 pairs

Window = [start + GUARD_S, end) in seconds from the controller's t0 (cell_run.txt), the same clock and
the same guard as tools/m3-analyze.py. p50 = median, p99 = nearest rank as `pct` in m3-analyze.py.
"""
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path

GUARD_S = 2.0
# Thresholds 2*SD, FIXED in logbook.md (2026-12-04, "M4a step 2: isolation criterion") before the test:
LIMIT_P50_MS = 0.0186
LIMIT_P99_MS = 0.3957
B_WINDOW = (30, 60)    # B at 100 kb/s in the step run


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def probe_t_rtt(run, probe_csv="probe.csv"):
    run = Path(run)
    t0 = int(re.search(r"t0_monotonic_ns=(\d+)", (run / "cell_run.txt").read_text()).group(1))
    out = []
    for r in csv.DictReader(open(run / probe_csv)):
        if r["t_recv_ns"]:
            ts, rc = int(r["t_send_ns"]), int(r["t_recv_ns"])
            out.append(((ts - t0) / 1e9, (rc - ts) / 1e6))
    return out


def window_stats(run, start, end, probe_csv="probe.csv"):
    v = [rtt for t, rtt in probe_t_rtt(run, probe_csv) if start + GUARD_S <= t < end]
    return {"n": len(v), "p50": st.median(v), "p99": pct(v, 99)}


def baseline(runs):
    res = {}
    for name, (a, b) in {"step 1 [2,30) s": (0, 30), "step 3 [62,90) s": (60, 90)}.items():
        per = [window_stats(r, a, b) for r in runs]
        res[name] = {"n_runs": len(per), "samples_per_run": [x["n"] for x in per],
                     "p50_ms": [round(x["p50"], 4) for x in per], "p99_ms": [round(x["p99"], 4) for x in per],
                     "sd_p50_ms": st.stdev(x["p50"] for x in per), "sd_p99_ms": st.stdev(x["p99"] for x in per)}
    sd50 = max(v["sd_p50_ms"] for v in res.values())
    sd99 = max(v["sd_p99_ms"] for v in res.values())
    return res, sd50, sd99


def isolation(results, pairs_file):
    results = Path(results)
    tests = {}
    for line in open(pairs_file):
        t, k, ctl, step = line.split()
        tests.setdefault(t, []).append((int(k), ctl, step))
    out = []
    for t in sorted(tests):
        rows, inconclusive = [], False
        for k, ctl, step in tests[t]:
            if ctl == "INVALID":
                inconclusive = True
                out.append(f"test ({t}) pair {k}: no valid pair (both attempts invalid)")
                continue
            c = window_stats(results / ctl, *B_WINDOW)
            s_ = window_stats(results / step, *B_WINDOW)
            rows.append((k, s_["p50"] - c["p50"], s_["p99"] - c["p99"], c, s_))
            out.append(f"test ({t}) pair {k}: control p50={c['p50']:.4f} p99={c['p99']:.4f} n={c['n']} | "
                       f"step p50={s_['p50']:.4f} p99={s_['p99']:.4f} n={s_['n']} | "
                       f"d50={s_['p50'] - c['p50']:+.4f} d99={s_['p99'] - c['p99']:+.4f} ms")
        if len(rows) < 5:
            inconclusive = True
        d50 = [r[1] for r in rows]
        d99 = [r[2] for r in rows]
        m50, m99 = (st.mean(d50), st.mean(d99)) if rows else (float("nan"),) * 2
        ok50, ok99 = abs(m50) <= LIMIT_P50_MS, abs(m99) <= LIMIT_P99_MS
        out.append(f"test ({t}): mean d50 = {m50:+.4f} ms (limit {LIMIT_P50_MS}) {'PASS' if ok50 else 'FAIL'}; "
                   f"mean d99 = {m99:+.4f} ms (limit {LIMIT_P99_MS}) {'PASS' if ok99 else 'FAIL'}; "
                   f"SD of d50 = {st.stdev(d50) if len(d50) > 1 else float('nan'):.4f}, "
                   f"SD of d99 = {st.stdev(d99) if len(d99) > 1 else float('nan'):.4f}")
        out.append(f"VERDICT test ({t}): " + ("INCONCLUSIVE (fewer than 5 valid pairs)" if inconclusive
                                              else ("ISOLATED" if ok50 and ok99 else "NOT ISOLATED")))
    print("\n".join(out))


def mean0(v):
    return st.mean(v) if v else float("nan")


def isolation2(results, pairs_file):
    """Rule 2 (logbook 2026-12-05). pairs.txt lines: `kind k run_first role_first run_second role_second`
    (kind null|sham|plain; roles ctl|step|sham; first = earlier in time; INVALID in place of runs = no valid pair)."""
    results = Path(results)
    pairs = {"null": {}, "sham": {}, "plain": {}}
    for line in open(pairs_file):
        kind, k, r1, role1, r2, role2 = line.split()
        pairs[kind][int(k)] = None if r1 == "INVALID" else {role1: r1, role2: r2, "first": role1}
    out, inconclusive = [], False
    for kind in pairs:
        if sorted(pairs[kind]) != [1, 2, 3, 4, 5] or any(v is None for v in pairs[kind].values()):
            inconclusive = True
            out.append(f"{kind}: fewer than 5 valid pairs")
    if inconclusive:
        out.append("VERDICT rule 2: INCONCLUSIVE")
        print("\n".join(out))
        return

    def w(run):
        return window_stats(results / run, *B_WINDOW)

    def d(a, b, m):      # metric m of run a minus run b
        return w(a)[m] - w(b)[m]

    res = {}
    nulls = {}      # a null pair has two runs with the same role: keep (first, second) by time
    for line in open(pairs_file):
        kind, k, r1, role1, r2, role2 = line.split()
        if kind == "null":
            nulls[int(k)] = (r1, r2)
    for m in ("p50", "p99"):
        dn = [d(nulls[k][1], nulls[k][0], m) for k in range(1, 6)]
        sd = st.stdev(dn)
        limit = 2 * sd / 5 ** 0.5
        dsh = [d(pairs["sham"][k]["step"], pairs["sham"][k]["sham"], m) for k in range(1, 6)]
        dpl = [d(pairs["plain"][k]["step"], pairs["plain"][k]["ctl"], m) for k in range(1, 6)]
        dsp = [d(pairs["sham"][k]["sham"], pairs["plain"][k]["ctl"], m) for k in range(1, 6)]
        ok = abs(st.mean(dsh)) <= limit
        res[m] = ok
        f = lambda v: " ".join(f"{x:+.4f}" for x in v)
        out.append(f"[{m}] null: delta (second - first) = {f(dn)} | mean {st.mean(dn):+.4f} (order effect) | "
                   f"SD_null {sd:.4f} | limit 2*SD/sqrt(5) = {limit:.4f} ms")
        out.append(f"[{m}] PRIMARY step - sham: {f(dsh)} | mean {st.mean(dsh):+.4f} | {'PASS' if ok else 'FAIL'}")
        sf = [x for k, x in zip(range(1, 6), dsh) if pairs["sham"][k]["first"] == "step"]
        so = [x for k, x in zip(range(1, 6), dsh) if pairs["sham"][k]["first"] != "step"]
        out.append(f"[{m}]   split by order: step first (n={len(sf)}) mean {mean0(sf):+.4f}; other first (n={len(so)}) "
                   f"mean {mean0(so):+.4f}")
        out.append(f"[{m}] secondary step - plain: {f(dpl)} | mean {mean0(dpl):+.4f}   "
                   f"sham - plain: {f(dsp)} | mean {mean0(dsp):+.4f}   (limit {limit:.4f}, no verdict)")
        pf = [x for k, x in zip(range(1, 6), dpl) if pairs["plain"][k]["first"] == "step"]
        po = [x for k, x in zip(range(1, 6), dpl) if pairs["plain"][k]["first"] != "step"]
        spf = [x for k, x in zip(range(1, 6), dsp) if pairs["sham"][k]["first"] == "sham"]
        spo = [x for k, x in zip(range(1, 6), dsp) if pairs["sham"][k]["first"] != "sham"]
        out.append(f"[{m}]   step - plain by order: step first {mean0(pf):+.4f} (n={len(pf)}), plain first "
                   f"{mean0(po):+.4f} (n={len(po)}); sham - plain by order of the sham pair: sham first "
                   f"{mean0(spf):+.4f} (n={len(spf)}), step first {mean0(spo):+.4f} (n={len(spo)})")
    out.append("VERDICT rule 2: " + ("NO STEP EFFECT DETECTED beyond the null scatter" if all(res.values())
                                     else "NOT ISOLATED under rule 2"))
    print("\n".join(out))


# Rule 3 constants, FIXED in logbook.md (2026-12-07) before any rule-3 data exist:
DELTA_MS = 0.5          # equivalence margin for p50 and p99
T_CRIT_9DF = 1.8331     # Student t, 9 degrees of freedom, two-sided 90% (= two one-sided tests at 5%)
N_STEPSHAM = 10
N_NULL = 5


def isolation3(results, pairs_file):
    """Rule 3 (logbook 2026-12-07): equivalence of cell A under a step in cell B (TOST via the 90% CI).
    pairs.txt lines: `kind k run_first role_first run_second role_second`, kind stepsham (k = 1..10) | null (k = 1..5);
    INVALID in place of the runs = the pair failed twice (verdict INCONCLUSIVE)."""
    results = Path(results)
    ss, nl = {}, {}
    for line in open(pairs_file):
        kind, k, r1, role1, r2, role2 = line.split()
        if r1 == "INVALID":
            continue
        (ss if kind == "stepsham" else nl)[int(k)] = {role1: r1, role2: r2, "order": (r1, r2)}
    if sorted(ss) != list(range(1, N_STEPSHAM + 1)) or sorted(nl) != list(range(1, N_NULL + 1)):
        print(f"stepsham pairs valid: {sorted(ss)}; null pairs valid: {sorted(nl)}")
        print("VERDICT rule 3: INCONCLUSIVE (a pair is missing)")
        return

    def w(run):
        return window_stats(results / run, *B_WINDOW)

    out, ok_all = [], True
    plain = [r for k in nl for r in nl[k]["order"]]            # the 10 control runs of the null pairs
    for m in ("p50", "p99"):
        d = [w(ss[k]["step"])[m] - w(ss[k]["sham"])[m] for k in range(1, N_STEPSHAM + 1)]
        mean, s = st.mean(d), st.stdev(d)
        half = T_CRIT_9DF * s / N_STEPSHAM ** 0.5
        lo, hi = mean - half, mean + half
        ok = (-DELTA_MS <= lo) and (hi <= DELTA_MS)
        ok_all &= ok
        out.append(f"[{m}] step - sham (k=1..10): " + " ".join(f"{x:+.4f}" for x in d))
        out.append(f"[{m}] mean {mean:+.4f} ms, s {s:.4f}, 90% CI [{lo:+.4f}, {hi:+.4f}] vs margin +-{DELTA_MS}: "
                   f"{'EQUIVALENT' if ok else 'NOT SHOWN EQUIVALENT'}")
        sf = [x for k, x in zip(range(1, N_STEPSHAM + 1), d) if ss[k]["order"][0] == ss[k]["step"]]
        so = [x for k, x in zip(range(1, N_STEPSHAM + 1), d) if ss[k]["order"][0] != ss[k]["step"]]
        out.append(f"[{m}]   by order: step first (n={len(sf)}) mean {mean0(sf):+.4f}; sham first (n={len(so)}) mean {mean0(so):+.4f}")
        dn = [w(nl[k]["order"][1])[m] - w(nl[k]["order"][0])[m] for k in range(1, N_NULL + 1)]
        out.append(f"[{m}] REPORTED (no verdict) null pairs (second - first): " + " ".join(f"{x:+.4f}" for x in dn)
                   + f" | mean {st.mean(dn):+.4f} (order effect), SD {st.stdev(dn):.4f} (between-session scatter)")
        pm = st.mean(w(r)[m] for r in plain)
        sm = st.mean(w(ss[k]["step"])[m] for k in ss)
        hm = st.mean(w(ss[k]["sham"])[m] for k in ss)
        out.append(f"[{m}] REPORTED (no verdict, unpaired vs the 10 plain runs): step - plain {sm - pm:+.4f}, sham - plain {hm - pm:+.4f}")
    out.append("VERDICT rule 3: " + ("cell A equivalent to within +-0.5 ms (90% CI) under a step in cell B" if ok_all
                                     else "equivalence within +-0.5 ms NOT SHOWN (record the CI as a limitation; no rule 4)"))
    print("\n".join(out))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "isolation3":
        isolation3(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "isolation2":
        isolation2(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "isolation":
        isolation(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "baseline":
        res, sd50, sd99 = baseline(sys.argv[2:])
        print(json.dumps(res, indent=1))
        print(f"SD_p50 = {sd50:.4f} ms (largest of the two windows) -> threshold 2*SD = {2 * sd50:.4f} ms")
        print(f"SD_p99 = {sd99:.4f} ms (largest of the two windows) -> threshold 2*SD = {2 * sd99:.4f} ms")
    else:
        sys.exit(__doc__)
