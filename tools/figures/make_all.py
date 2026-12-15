#!/usr/bin/env python3
"""make_all.py — regenerates every paper figure from the data: `python3 tools/figures/make_all.py [--out DIR]`.

Inputs: the step-C runs in results/ (release data-stepC) and their analysis in results/analysis/c2gaps/
(tools/c2-gaps.py). Re-run after any change to the experiment; nothing in a figure is typed by hand.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fig_residual  # noqa: E402
import fig_signal_vs_distance  # noqa: E402
import fig_signal_vs_gap  # noqa: E402
import fig_violations  # noqa: E402
from common import DEFAULT_OUT, PREFIX  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--prefix", default=PREFIX)
    p.add_argument("--run", default=f"{PREFIX}_stick_t300_1", help="run shown in fig_signal_vs_gap")
    a = p.parse_args()
    fig_signal_vs_gap.main(a.run, a.out)
    fig_signal_vs_distance.main(a.out)
    fig_violations.main(a.prefix, a.out)
    fig_residual.main(a.prefix, a.out)
