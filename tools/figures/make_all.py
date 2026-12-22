#!/usr/bin/env python3
"""make_all.py — regenerates every paper figure and table from the data (docs/REPRODUCE.md).

  python3 tools/figures/make_all.py [--only L|I|all] [--out DIR]
  python3 tools/figures/make_all.py --list

Inputs: the runs in results/ (or $C2_RESULTS), as published in the releases listed by --list, and for claim I
their analysis in results/analysis/c2gaps/ (tools/c2-gaps.py, shipped in data-stepC). Nothing in a figure is
typed by hand; tools/fetch-data.sh downloads and checks the data.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fig_residual  # noqa: E402
import fig_signal_vs_distance  # noqa: E402
import fig_signal_vs_gap  # noqa: E402
import fig_step_delay  # noqa: E402
import fig_switch_timeline  # noqa: E402
import fig_violations  # noqa: E402
import make_numbers  # noqa: E402
import tab_outliers  # noqa: E402
from common import DEFAULT_OUT, PREFIX  # noqa: E402

M3_PREFIX = ["m3_rep_2026-12-04", "m3_rep_2026-12-19"]   # claim L: 2 boots (logbook 2026-12-19, item 8)
# (claim, output, data release, what it shows); "model" = no measured data
TARGETS = [
    ("L", "fig_step_delay + tab_step_delay.{csv,tex}", "data-m3 (m3-rep-1..5) + data-m3b (m3b-rep-1..5)", "added C2 delay per capacity step vs prediction"),
    ("L", "tab_outliers.{csv,tex} + tab_outliers_runs.csv", "data-m3 (rep, ctl) + data-m3b (rep, byp)", "every probe outlier classified and listed; < 1 % not explained per run"),
    ("I", "fig_violations + tab_violations.{csv,tex}", "data-stepC", "share of switches with D > R + T_s, 95 % CI"),
    ("I", "fig_residual", "data-stepC", "D minus the effective drop window, band [0, 10] ms"),
    ("I", "fig_signal_vs_gap", "data-stepC", "modelled signal vs C2 gap, one run"),
    ("I", "fig_switch_timeline", "data-stepC", "one switch: messages, drop window, D, R + T_s (example fixed by rule)"),
    ("all", "numbers.tex + numbers-check.md", "the tables above + data-r3b2 + files in git", "every number the paper quotes, with its source"),
    ("model", "fig_signal_vs_distance", "none (model only; thesis, not the Salao paper)", "signal level vs inter-site distance"),
]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--only", choices=["L", "I", "all"], default="all")
    p.add_argument("--list", action="store_true", help="print the figures, their claim and their data release")
    p.add_argument("--prefix", default=PREFIX)
    p.add_argument("--run", default=f"{PREFIX}_stick_t300_1", help="run shown in fig_signal_vs_gap")
    a = p.parse_args()
    if a.list:
        for t in TARGETS:
            print(f"{t[0]:5s}  {t[1]:45s}  {t[2]:48s}  {t[3]}")
        sys.exit(0)
    if a.only in ("L", "all"):
        fig_step_delay.main(M3_PREFIX, a.out)
        tab_outliers.main(a.out)
    if a.only in ("I", "all"):
        fig_signal_vs_gap.main(a.run, a.out)
        fig_violations.main(a.prefix, a.out)
        fig_residual.main(a.prefix, a.out)
        fig_switch_timeline.main(a.out)
    if a.only == "all":
        fig_signal_vs_distance.main(a.out)
        make_numbers.main(a.out)
