#!/usr/bin/env python3
"""fig_signal_vs_distance.py — C-6b: level of the serving cell at the handover vs inter-site distance (MODEL ONLY).

Same model as tools/signal-plan.py (altitude 120 m, exponent 2.2 [H], P(1 m) = -24 dBm, 3 dB margin); no measurement.
Usage: fig_signal_vs_distance.py [--out results/figures]
"""
import argparse

import numpy as np

from common import C, DEFAULT_OUT, load_tool, plt, save, style


def main(out):
    style()
    sp = load_tool("signal_plan", "signal-plan.py")
    L = np.linspace(200, 10000, 200)
    lv = [sp.level(x / 2 + sp.delta_for(x), 0.0) for x in L]
    lo, hi = 1000.0, 20000.0
    for _ in range(100):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if sp.level(m / 2 + sp.delta_for(m), 0.0) > -100 else (lo, m)
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    ax.plot(L / 1000, lv, color=C["blue"], label="serving cell at handover")
    ax.axhline(-100, color=C["red"], ls="--", lw=1, label="monitor threshold")
    ax.axvline(hi / 1000, color=C["grey"], ls=":", lw=0.8)
    ax.annotate(f"{hi / 1000:.1f} km", (hi / 1000, -100), xytext=(6, 8), textcoords="offset points", fontsize=8)
    ax.plot([1.0], [sp.level(500 + sp.delta_for(1000), 0.0)], "o", color=C["orange"], ms=4, label="testbed geometry (1 km)")
    ax.set_xlabel("inter-site distance (km)")
    ax.set_ylabel("signal level (dBm)")
    ax.set_xlim(0, 10)
    ax.legend(loc="upper right")
    ax.set_title("Modelled level at handover (model only)", loc="left")
    save(fig, out, "fig_signal_vs_distance")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(DEFAULT_OUT))
    main(p.parse_args().out)
