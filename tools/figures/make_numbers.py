#!/usr/bin/env python3
"""make_numbers.py — every number the paper quotes, as LaTeX macros computed from the data (numbers.tex).

  python3 tools/figures/make_numbers.py [--out DIR]     (also called by make_all.py --only all)

Inputs, all published:
  - the tables make_all.py has just written to DIR (tab_step_delay.csv, tab_outliers_runs.csv, tab_violations.csv),
    themselves computed from the runs of data-m3, data-m3b and data-stepC;
  - the step-C gap analysis (C2_C2GAPS or results/analysis/c2gaps/<run>/gaps.json, as in common.py);
  - the R3b2 runs of release data-r3b2 (switch.csv), for the actuator start delay;
  - files in git: VERSIONS.md, data/manifests/install/, data/manifests/artifact/, tools/*-selftest.*, common.py.
Every macro carries a comment with its source. Output: DIR/numbers.tex and DIR/numbers-check.md, which compares
each macro with the value already published in README.md or logbook.md (listed, never corrected).
Nothing is measured; nothing outside DIR is written.
"""
import argparse
import csv
import re
import statistics as st
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DEFAULT_OUT, PREFIX, R_MS, RESULTS, ROOT, TS_GRID, gaps, load_tool, valid_runs  # noqa: E402

M3_BOOT = {"1": "m3_rep_2026-12-04", "2": "m3_rep_2026-12-19"}
R3B2 = "m4a_r3b2_run"
INSTALL_LOGS = ("data/manifests/install/install_20261218T203835Z.log",    # item 4, attempt 3, before the reboot
                "data/manifests/install/install_20261218T204110Z.log")    # item 4, attempt 3, after the reboot
ARTIFACT_VM = "data/manifests/artifact/artifact_20261219T135620Z_vm"     # item 5, closing run 4 (tested minimum)
WORDS = ["Zero", "One", "Two", "Three", "Four", "Five"]

# value already published (as printed) and where; the check compares after formatting both the same way
PUBLISHED = {
    "CfourteenbCases": ("320", "logbook 2026-12-15 Step C result, line C-14b"),
    "CfourteenbOutside": ("0", "logbook 2026-12-15 Step C result, line C-14b"),
    "StepCRuns": ("30", "logbook 2026-12-15 Step C result, Sessions"),
    "StepCCells": ("24", "logbook 2026-12-15 Step C result, Primary"),
    "StepCCellsMatch": ("24", "logbook 2026-12-15 Step C result, Primary"),
    "StepCSwitchesPerCell": ("40", "logbook 2026-12-15 Step C result, Primary"),
    "StepCDZeroMin": ("5.43", "logbook 2026-12-15 Step C result, Empirical points (a)"),
    "StepCDZeroMax": ("6.90", "logbook 2026-12-15 Step C result, Empirical points (a)"),
    "StepCDHundredMin": ("104.21", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "StepCDHundredMax": ("111.13", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "StepCDThreeHundredMin": ("304.58", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "StepCDThreeHundredMax": ("311.25", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "StepCWindowHundredMax": ("102.36", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "StepCWindowThreeHundredMax": ("302.33", "logbook 2026-12-15 Step C result, Empirical points (b)"),
    "CfourteenbResidualMax": ("9.02", "logbook 2026-12-15 Step C result, Secondary (max over both directions: 9.02 and 8.95)"),
    "OutlierWorstPct": ("0.24", "README.md claim L; logbook item 9"),
    "OutlierPooledPct": ("0.076", "README.md claim L; logbook item 9"),
    "OutlierCriterionRuns": ("10", "logbook item 9 (criterion runs)"),
    "LMeanErrBootOneStepOne": ("-0.43", "logbook item 8 (the one-boot number of the README before item 8)"),
    "LMeanErrBootOneStepTwo": ("+0.25", "logbook item 8"),
    "LMeanErrBootOneStepThree": ("-0.39", "logbook item 8"),
    "LMeanErrBootTwoStepOne": ("-1.04", "logbook item 8 RESULT, P2"),
    "LMeanErrBootTwoStepTwo": ("+0.68", "logbook item 8 RESULT, P2"),
    "LMeanErrBootTwoStepThree": ("-2.05", "logbook item 8 RESULT, P2"),
    "LPOneMinBootTwo": ("-6.1", "logbook item 8 RESULT, P1 extremes"),
    "LRunsBootOne": ("5", "logbook item 8"),
    "LRunsBootTwo": ("5", "logbook item 8 RESULT, P3"),
    "ActLagPNinetyNineRThreeBTwo": ("1.451", "logbook 2026-12-18 R3b2 result (e); data/manifests/m4a_r3b2_verdict.txt"),
    "ActLagMaxRThreeBTwo": ("1.566", "logbook 2026-12-18 R3b2 result (e)"),
    "ActLagEventsRThreeBTwo": ("96", "logbook 2026-12-18 R3b2 result (e)"),
    "InstallMinutes": ("10.3", "logbook 2026-12-18 item 4 CLOSED: about 10 min 20 s from the first command (login), reboot included"),
    "InstallVcpu": ("4", "logbook 2026-12-18 item 4 CLOSED: 4 vCPU"),
    "ArtifactVMMinutes": ("12.7", "README.md Teste mínimo; logbook item 5 closing run 4"),
    "ArtifactVMVcpu": ("4", "README.md (4-vCPU VM)"),
    "SelftestCount": ("9", "logbook 2026-12-21 cleanup (9 self-tests in CI)"),
    "VerFreeFiveGC": ("v4.3.0", "README / VERSIONS.md"),
    "VerUERANSIM": ("v4.3.0", "README / VERSIONS.md"),
    "VerPXFour": ("v1.18.0", "README / VERSIONS.md"),
    "VerKernel": ("6.8.0-149-generic", "README / VERSIONS.md"),
    "RStickMs": ("40", "README.md claim I (R = 40 ms)"),
    "RWaypointsMs": ("1000", "logbook step C pre-registration C-3"),
    "TsGrid": ("0, 100, 300, 1000", "README.md claim I (T_s)"),
}

# a known, explained difference between the macro and the published value (listed in numbers-check.md, not hidden)
EXPLAINED = {
    "StepCDZeroMax": "the macro uses the gap analysis recomputed by the current tools/c2-gaps.py (after e960fa5, window "
                     "assignment), as tools/reproduce.sh does; 6.90 came from the 2026-12-15 version shipped in "
                     "data-stepC/analysis. reproduce.sh documents differences of up to ~0.2 ms; the logbook R3b2 entry "
                     "already quotes step C's maximum as 6.83 ms",
    "InstallMinutes": "different start point: the logbook counts from the login (20:38:11, not in any log file); the macro "
                      "counts from the first installer log line (20:38:35) to RESULT: PASS (20:48:37). The 10 min 20 s is in "
                      "numbers-manual.md",
}


class Out:
    def __init__(self):
        self.rows = []

    def add(self, name, value, src):
        assert re.fullmatch(r"[A-Za-z]+", name), name
        self.rows.append((name, str(value), src))


def f2(x, n=2, sign=False):
    return f"{x:+.{n}f}" if sign else f"{x:.{n}f}"


def step_c(o):
    runs = valid_runs(PREFIX)
    o.add("StepCRuns", len(runs), f"valid step-C runs {PREFIX}_* (validity.txt instrument_valid=1), data-stepC")
    sw = [(int(float(s["t_ho_ms"])), s) for r in runs for s in gaps(r)["switches"]]
    dirs = [(t, s["D_ms"][d], s["window_ms"], s["c14b_ok"][d]) for t, s in sw for d in s["D_ms"] if t > 0]
    o.add("CfourteenbCases", len(dirs), "gaps.json of the step-C runs: switch-directions with T_HO in {100, 300} ms")
    o.add("CfourteenbOutside", sum(1 for x in dirs if not x[3]), "gaps.json: c14b_ok false, T_HO in {100, 300} ms")
    res = [D - w for _, D, w, _ in dirs]
    o.add("CfourteenbResidualMin", f2(min(res)), "gaps.json: min of D - window_ms over the C-14b switch-directions (ms)")
    o.add("CfourteenbResidualMax", f2(max(res)), "gaps.json: max of D - window_ms over the C-14b switch-directions (ms)")
    for t, w in ((0, "Zero"), (100, "Hundred"), (300, "ThreeHundred")):
        d = [s["D_any_ms"] for tt, s in sw if tt == t]
        o.add(f"StepCD{w}Min", f2(min(d)), f"gaps.json: min of D (both directions) over {len(d)} switches at T_HO = {t} ms")
        o.add(f"StepCD{w}Max", f2(max(d)), f"gaps.json: max of D (both directions) over {len(d)} switches at T_HO = {t} ms")
        if t:
            o.add(f"StepCWindow{w}Max", f2(max(s["window_ms"] for tt, s in sw if tt == t)),
                  f"gaps.json: largest effective drop window at T_HO = {t} ms")


def violations(o, out):
    rows = list(csv.DictReader(open(Path(out) / "tab_violations.csv")))
    o.add("StepCCells", len(rows), "tab_violations.csv (make_all.py, data-stepC): mode x T_HO x T_s cells")
    o.add("StepCCellsMatch", sum(1 for r in rows if int(r["k"]) == int(r["predicted_k_of_40"])),
          "tab_violations.csv: cells with k equal to the C-3b prediction")
    o.add("StepCSwitchesPerCell", rows[0]["n"], "tab_violations.csv: n per cell")


def outliers(o, out):
    rows = [r for r in csv.DictReader(open(Path(out) / "tab_outliers_runs.csv")) if r["criterion"] == "1"]
    worst = max(rows, key=lambda r: float(r["unexplained_pct"]))
    pooled = 100 * sum(int(r["unexplained"]) for r in rows) / sum(int(r["samples"]) for r in rows)
    o.add("OutlierCriterionRuns", len(rows), "tab_outliers_runs.csv (make_all.py, data-m3 + data-m3b): criterion runs")
    o.add("OutlierWorstPct", f2(float(worst["unexplained_pct"])), f"tab_outliers_runs.csv: largest unexplained share per run ({worst['run']}), %")
    o.add("OutlierWorstRun", worst["run"].replace("_", r"\_"), "tab_outliers_runs.csv: the run with the largest unexplained share")
    o.add("OutlierPooledPct", f2(pooled, 3), "tab_outliers_runs.csv: unexplained / samples over the criterion runs, %")
    o.add("OutlierUnclassified", sum(int(r["unclassified"]) for r in rows), "tab_outliers_runs.csv: unclassified points")


def claim_l(o, out):
    rows = list(csv.DictReader(open(Path(out) / "tab_step_delay.csv")))
    for b, word in (("1", "One"), ("2", "Two")):
        rb = [r for r in rows if r["boot"] == b]
        err = [float(r["error_pct"]) for r in rb]
        o.add(f"LRunsBoot{word}", len({r["run"] for r in rb}), f"tab_step_delay.csv: runs of boot {b} ({M3_BOOT[b]}_1..5)")
        o.add(f"LPOneMinBoot{word}", f2(min(err), 1, True), f"tab_step_delay.csv: lowest per-step error, boot {b}, % (P1 band +-10 %)")
        o.add(f"LPOneMaxBoot{word}", f2(max(err), 1, True), f"tab_step_delay.csv: highest per-step error, boot {b}, %")
        for s, sw in ((1, "One"), (2, "Two"), (3, "Three")):
            e = [float(r["error_pct"]) for r in rb if int(r["step"]) == s]
            o.add(f"LMeanErrBoot{word}Step{sw}", f2(st.mean(e), 2, True),
                  f"tab_step_delay.csv: mean of error_pct over the runs of boot {b}, step {s}, % (P2 band +-2 %)")


def actuator(o):
    ev = load_tool("r3eval", "m4a-r3-evaluate.py")
    runs = sorted(d for d in RESULTS.glob(f"{R3B2}*") if d.is_dir() and "_down" not in d.name)
    if not runs:
        raise SystemExit(f"no {R3B2}* run in {RESULTS}: fetch release data-r3b2 (tools/reproduce.sh --only all does)")
    lag = [float(r["start_lag_ms"]) for d in runs for r in csv.DictReader(open(d / "switch.csv")) if r.get("start_lag_ms")]
    src = f"switch.csv start_lag_ms of the {len(runs)} R3b2 runs (data-r3b2); p99 as tools/m4a-r3-evaluate.py"
    o.add("ActLagEventsRThreeBTwo", len(lag), src + ": events")
    o.add("ActLagPNinetyNineRThreeBTwo", f2(ev.p99(lag), 3), src + ", ms")
    o.add("ActLagMaxRThreeBTwo", f2(max(lag), 3), src + ": maximum, ms")


def stamp(line):
    return datetime.strptime(re.search(r"\[install (\d\d:\d\d:\d\d)\]", line).group(1), "%H:%M:%S")


def machine(log):
    m = re.search(r"machine: .*?(\d+) vCPU, (\d+) GB RAM", Path(log).read_text())
    return m.group(1), m.group(2)


def install_artifact(o):
    a, b = (ROOT / p for p in INSTALL_LOGS)
    t0 = stamp(a.read_text().splitlines()[0])
    t1 = stamp(next(l for l in b.read_text().splitlines() if "RESULT: PASS" in l))
    o.add("InstallMinutes", f2((t1 - t0).total_seconds() / 60, 1),
          f"{INSTALL_LOGS[0]} first line to the RESULT: PASS line of {INSTALL_LOGS[1]} (installer start to PASS, reboot included), min")
    v, g = machine(a)
    o.add("InstallVcpu", v, f"{INSTALL_LOGS[0]}: machine line (vCPU)")
    o.add("InstallRamGB", g, f"{INSTALL_LOGS[0]}: machine line (RAM as reported by the installer, GB)")
    summ = (ROOT / ARTIFACT_VM / "summary.txt").read_text()
    o.add("ArtifactVMMinutes", re.search(r"^time: ([\d.]+) min", summ, re.M).group(1), f"{ARTIFACT_VM}/summary.txt: time line, min")
    v, g = machine(next((ROOT / ARTIFACT_VM).glob("install_*.log")))
    o.add("ArtifactVMVcpu", v, f"{ARTIFACT_VM}/install_*.log: machine line (vCPU)")
    o.add("ArtifactVMRamGB", g, f"{ARTIFACT_VM}/install_*.log: machine line (RAM as reported by the installer, GB)")


def repo_facts(o):
    tests = sorted(p.name for p in (ROOT / "tools").glob("*-selftest.*"))
    o.add("SelftestCount", len(tests) + 1, "tools/*-selftest.{py,sh} (" + ", ".join(tests) + ") + `signal-model.py selftest`; all run in CI")
    ver = (ROOT / "VERSIONS.md").read_text()
    for name, row in (("VerFreeFiveGC", "free5GC (free5gc-compose)"), ("VerUERANSIM", "UERANSIM (compose image)"),
                      ("VerPXFour", "PX4 SITL"), ("VerKernel", "Kernel"), ("VerGtpFiveG", "gtp5g")):
        m = re.search(rf"^\| {re.escape(row)} \| ([^|]+?) \|", ver, re.M)
        o.add(name, m.group(1), f"VERSIONS.md, row '{row}'")
    o.add("RStickMs", f"{R_MS['stick']:g}", "tools/figures/common.py R_MS (step C pre-registration C-3)")
    o.add("RWaypointsMs", f"{R_MS['waypoints']:g}", "tools/figures/common.py R_MS (step C pre-registration C-3)")
    o.add("TsGrid", ", ".join(str(t) for t in TS_GRID), "tools/figures/common.py TS_GRID (step C pre-registration C-3)")


def norm(s):
    s = s.replace("\\_", "_").strip()
    try:
        return float(s)
    except ValueError:
        return s


def main(out=DEFAULT_OUT):
    out = Path(out)
    o = Out()
    step_c(o)
    violations(o, out)
    outliers(o, out)
    claim_l(o, out)
    actuator(o)
    install_artifact(o)
    repo_facts(o)
    tex = ["% numbers.tex — generated by tools/figures/make_numbers.py; do not edit. Each macro: % source above it.\n"]
    for n, v, s in o.rows:
        tex.append(f"% {s}\n\\newcommand{{\\{n}}}{{{v}}}\n")
    (out / "numbers.tex").write_text("".join(tex))
    chk = ["# numbers-check — each macro of numbers.tex against the value already published\n\n",
           "Generated by `tools/figures/make_numbers.py`. A difference is listed, not corrected.\n\n",
           "| Macro | numbers.tex | Published | Where | Status |\n|---|---|---|---|---|\n"]
    diff = 0
    for n, v, _ in o.rows:
        if n not in PUBLISHED:
            chk.append(f"| `\\{n}` | {v} | — | not published as a number | new |\n")
            continue
        p, where = PUBLISHED[n]
        ok = norm(v) == norm(p)
        diff += not ok
        status = "same" if ok else ("**DIFFERENT**, explained: " + EXPLAINED[n] if n in EXPLAINED else "**DIFFERENT**, not explained")
        chk.append(f"| `\\{n}` | {v} | {p} | {where} | {status} |\n")
    chk.insert(2, f"{len(o.rows)} macros; {len(o.rows) - sum(1 for r in o.rows if r[0] not in PUBLISHED)} with a published value; **{diff} different** ({sum(1 for n, v, _ in o.rows if n in PUBLISHED and norm(v) != norm(PUBLISHED[n][0]) and n not in EXPLAINED)} not explained).\n\n")
    (out / "numbers-check.md").write_text("".join(chk))
    print(f"wrote {out / 'numbers.tex'} ({len(o.rows)} macros) and numbers-check.md ({diff} different)")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(DEFAULT_OUT))
    main(p.parse_args().out)
