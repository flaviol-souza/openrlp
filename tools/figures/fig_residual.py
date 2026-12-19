#!/usr/bin/env python3
"""fig_residual.py — C-14b / C-11: measured interruption D minus the effective drop window (window_ms), per switch
and direction, for T_HO = 100 and 300 ms; the band is the validation interval [0, two send periods] = [0, 10] ms.
T_HO = 0 (no drop) is shown as D itself.
Usage: fig_residual.py [--prefix m4a_gap_c1] [--out results/figures]
"""
import argparse
import csv
import random
from pathlib import Path

from common import C, DEFAULT_OUT, PREFIX, gaps, kv, plt, save, style, valid_runs

DIRS = (("GCS->drone", "left of each pair: GCS -> drone (downlink)", C["green"]),
        ("drone->GCS", "right of each pair: drone -> GCS (uplink)", C["orange"]))


def main(prefix, out):
    style()
    pts = {}
    rows = []
    for run in valid_runs(prefix):
        tho = int(float(kv(run / "meta.txt", "t_ho_ms")))
        for s in gaps(run)["switches"]:
            for key, _, _ in DIRS:
                if s["unterminated"][key]:
                    continue
                pts.setdefault((tho, key), []).append(s["D_ms"][key] - s["window_ms"])
                rows.append((run.name, tho, s.get("event", ""), key, f'{s["D_ms"][key]:.3f}', f'{s["window_ms"]:.3f}',
                             f'{s["D_ms"][key] - s["window_ms"]:.3f}'))
    Path(out).mkdir(parents=True, exist_ok=True)
    with open(Path(out) / "fig_residual.csv", "w", newline="") as f:   # the plotted points, for comparison
        w = csv.writer(f)
        w.writerow(["run", "t_ho_ms", "event", "direction", "D_ms", "window_ms", "residual_ms"])
        w.writerows(rows)
    rnd = random.Random(1)
    fig, ax = plt.subplots(figsize=(4.2, 2.4))
    groups = [(t, d) for t in (0, 100, 300) for d in DIRS]
    for i, (tho, (key, label, col)) in enumerate(groups):
        y = pts.get((tho, key), [])
        x = [i + rnd.uniform(-0.18, 0.18) for _ in y]
        ax.plot(x, y, "o", ms=2.2, color=col, alpha=0.6, mew=0, label=label if tho == 0 else None)
    ax.axhspan(0, 10, color=C["grey"], alpha=0.12, lw=0)
    ax.set_xticks([0.5, 2.5, 4.5], ["0 ms", "100 ms", "300 ms"])
    for xb in (1.5, 3.5):
        ax.axvline(xb, color="#CCCCCC", lw=0.6)
    ax.set_xlabel("T_HO")
    ax.set_ylabel("D \u2212 effective drop window (ms)")
    ax.set_ylim(-1, 12)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=1, borderaxespad=0.2, markerscale=2)
    fig.text(0.99, -0.14, "grey band: validation interval [0, 2 send periods]; T_HO = 0 has no drop, so D itself",
             ha="right", fontsize=7, color=C["grey"])
    save(fig, out, "fig_residual")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prefix", default=PREFIX)
    p.add_argument("--out", default=str(DEFAULT_OUT))
    a = p.parse_args()
    main(a.prefix, a.out)
