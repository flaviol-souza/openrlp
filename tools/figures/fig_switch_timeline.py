#!/usr/bin/env python3
"""fig_switch_timeline.py — the timeline of ONE cell switch: C2 messages, drop window, largest gap D, R + T_s.

  python3 tools/figures/fig_switch_timeline.py [--out DIR]     (also called by make_all.py --only I|all)

The example is fixed by rule, before the figure existed (logbook 2026-12-22, "Paper inputs: selection rule"):
run m4a_gap_c1_stick_t100_1, switch i = 1, both directions, R = 40 ms (stick), T_s = 0, from 0.2 s before to 0.4 s
after the effective start of the switch. Data: the raw one-way streams and switch log of that run (data-stepC),
read with the loaders of tools/c2-gaps.py, so D is the same quantity the analysis uses.
"""
import argparse
from pathlib import Path

import common
from common import C, DEFAULT_OUT, R_MS, RESULTS, save, style

RUN, SWITCH, MODE, TS_MS = "m4a_gap_c1_stick_t100_1", 1, "stick", 0
BEFORE_MS, AFTER_MS = 200, 400
CAPTION = ("One cell switch (stick mode, T_HO = 100 ms): each tick is a received C2 message, per direction. "
           "The shaded band is the drop window applied by the controller; D is the largest gap between two received "
           "messages; the switch violates the requirement if D > R + T_s (here 40 ms, T_s = 0).")


def main(out=DEFAULT_OUT):
    g = common.load_tool("c2gaps", "c2-gaps.py")
    run = RESULTS / RUN
    _, dirs, _ = g.load_directions(run)
    ev = g.load_events(run)[SWITCH - 1]
    t0 = ev["t_start_ns"]
    lim = R_MS[MODE] + TS_MS
    style()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.6, 2.3))
    ax.axvspan(0, (ev["t_end_ns"] - t0) / 1e6, color=C["grey"], alpha=0.18, lw=0, label=f"drop window ({ev['window_ms']:.1f} ms)")
    rows = list(dirs.items())
    for y, (name, arr) in enumerate(rows):
        ts = [(a[0] - t0) / 1e6 for a in arr]
        vis = [t for t in ts if -BEFORE_MS <= t <= AFTER_MS]
        ax.vlines(vis, y - 0.28, y + 0.28, color=C["blue"], lw=0.6)
        inwin = [(a, b) for a, b in zip(arr, arr[1:]) if ev["lo_ns"] <= b[0] <= ev["hi_ns"]]
        a, b = max(inwin, key=lambda p: p[1][0] - p[0][0])
        xa, xb = (a[0] - t0) / 1e6, (b[0] - t0) / 1e6
        ax.annotate("", xy=(xb, y + 0.42), xytext=(xa, y + 0.42),
                    arrowprops=dict(arrowstyle="<->", color=C["red"], lw=1.0, shrinkA=0, shrinkB=0))
        ax.text((xa + xb) / 2, y + 0.5, f"D = {xb - xa:.1f} ms", color=C["red"], ha="center", va="bottom", fontsize=8)
        ax.vlines(xa + lim, y - 0.36, y + 0.36, color=C["orange"], lw=1.4,
                  label=f"last message + R + T_s ({lim:g} ms)" if y == 0 else None)
    ax.set_yticks(range(len(rows)), [n for n, _ in rows])
    ax.set_ylim(-0.6, len(rows) - 0.4 + 0.45)
    ax.set_xlim(-BEFORE_MS, AFTER_MS)
    ax.set_xlabel("time from the start of the switch (ms)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper right", bbox_to_anchor=(1.0, 1.32), ncol=2)
    save(fig, out, "fig_switch_timeline")
    (Path(out) / "fig_switch_timeline.caption.txt").write_text(CAPTION + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(DEFAULT_OUT))
    main(p.parse_args().out)
