#!/usr/bin/env python3
"""fig_signal_vs_gap.py — "the signal does not see the interruption" (spec D; logbook 2026-12-15, C-6).

One step-C run, two panels on the same time axis (trace time, CLOCK_MONOTONIC of the controller):
  top:    MODELLED level of the serving cell (dBm) and the threshold of a signal-level monitor (-100 dBm, [H])
  bottom: C2 receive gap per direction (ms) and the limit R + T_s (T_s = 0) of the mode
Usage: fig_signal_vs_gap.py [--run m4a_gap_c1_stick_t300_1] [--out results/figures]
"""
import argparse
import re

from common import C, DEFAULT_OUT, R_MS, RESULTS, kv, plt, read_csv, save, style


def receive_gaps(path, t0):
    rows = sorted((int(r["t_recv_ns"]), int(r["seq"])) for r in read_csv(path))
    seen, arr = set(), []
    for t, s in rows:
        if s not in seen:
            seen.add(s)
            arr.append(t)
    t = [(b - t0) / 1e9 for b in arr[1:]]
    g = [(b - a) / 1e6 for a, b in zip(arr, arr[1:])]
    return t, g


def main(run_name, out):
    style()
    run = RESULTS / run_name
    mode = kv(run / "meta.txt", "mode")
    t_ho = kv(run / "meta.txt", "t_ho_ms")
    t0 = int(re.search(r"t0_monotonic_ns=(\d+)", (run / "cell_run.txt").read_text()).group(1))
    sig = read_csv(run / "signal.csv")
    ts = [(int(r["actual_ns"]) - t0) / 1e9 for r in sig]
    lv = [float(r["serving_dbm"]) for r in sig]
    sw = [(int(r["t_drop_on_ns"]) - t0) / 1e9 for r in read_csv(run / "switch.csv")]
    limit = R_MS[mode]

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.5, 3.6), sharex=True, gridspec_kw={"height_ratios": [1, 1.2]})
    a1.step(ts, lv, where="post", color=C["blue"], label="serving cell (modelled)")
    a1.axhline(-100, color=C["red"], ls="--", lw=1, label="monitor threshold (-100 dBm)")
    a1.set_ylabel("signal level (dBm)")
    a1.set_ylim(-105, -78)
    a1.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, borderaxespad=0.2)
    for x in sw:
        for ax in (a1, a2):
            ax.axvline(x, color=C["grey"], lw=0.6, ls=":")
    for f, name, col in (("g2d_recv.csv", "GCS -> drone", C["green"]), ("d2g_recv.csv", "drone -> GCS", C["orange"])):
        t, g = receive_gaps(run / f, t0)
        a2.plot(t, g, color=col, lw=0.8, label=name)
    a2.axhline(limit, color=C["red"], ls="--", lw=1, label=f"R = {limit:g} ms ({mode})")
    a2.set_ylabel("C2 receive gap (ms)")
    a2.set_xlabel("time (s)")
    a2.set_xlim(0, 90)
    a2.set_ylim(0, 360)
    a2.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, borderaxespad=0.2)
    fig.text(0.99, -0.02, f"dotted: cell switches (T_HO = {t_ho} ms, {mode}{', no video' if mode == 'stick' else ''}); "
             "signal level is modelled", ha="right", fontsize=7, color=C["grey"])
    fig.subplots_adjust(hspace=0.45)
    save(fig, out, "fig_signal_vs_gap")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", default="m4a_gap_c1_stick_t300_1")
    p.add_argument("--out", default=str(DEFAULT_OUT))
    a = p.parse_args()
    main(a.run, a.out)
