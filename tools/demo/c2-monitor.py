#!/usr/bin/env python3
"""c2-monitor.py — live monitor of the QGC demo (item 10b). A VISUAL AID: no claim and no paper number comes from it.

Four panels on one time axis (s since the start of the cell controller run, or of the first record):
  1  MODELLED serving-cell level (dBm), coloured by cell, a mark at every switch, the -100 dBm monitor threshold
     (signal.csv of cellctl; the step C "zig-zag": the trajectory is synthetic)
  2  downlink C2 receive gap (ms, log scale) with the switch windows shaded and the limit R + T_s.
     R comes from tools/figures/common.py (R_MS), never typed here. Source: the one-way probe receive log
     (d2g_recv.csv, the claim I instrument; demo-up runs it at 50 Hz), else the relay log (resolution = the
     telemetry period). Each switch is labelled with its gap D, green if D <= R + T_s, red otherwise.
  3  PX4 state read from the MAVLink telemetry the relay logged: armed, flight mode, landed state, STATUSTEXT.
     A change first seen right after a gap happened somewhere inside it: it is drawn as an interval from the last
     message before to the first after, because the drop window discards messages and HEARTBEAT/STATUSTEXT carry
     no drone timestamp.
  4  event strip: one line per switch.
Rules (logbook 2026-12-19, item 10b): R1 live = replay (only logged files are drawn); R2 works without a screen
(--save); R3 out of the claims; R4 reads files only, never the C2 path.
Gap D per switch (own implementation, cross-checked against tools/c2-gaps.py in test T1): the largest gap between
consecutive received messages whose later message arrives in [t_drop_on - 0.5 s, min(t_drop_off + 2 s, next t_drop_on)].

Usage:
  c2-monitor.py [DIR]                live, re-reads the files every 0.5 s (DIR default: the running demo, else the
                                     newest results/demo_*); --window 120 shows the last 120 s
  c2-monitor.py DIR --save fig.pdf   replay of any demo run or step C run directory, no screen needed
  c2-monitor.py DIR --gaps           print the gap D of every switch (CSV) and exit (used by test T1)
  options: --mode waypoints|stick (R; default waypoints) --ts MS (T_s, default 0) --source auto|probe|relay
           --backend TkAgg (live GUI; default)
"""
import argparse
import csv
import glob
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "figures"))
from common import R_MS  # noqa: E402  (single source of R; common.py also selects the Agg backend)

CELL_COLOUR = {1: "#1f77b4", 2: "#ff7f0e"}
OK, BAD = "#2ca02c", "#d62728"
PX4_MAIN = {1: "MANUAL", 2: "ALTCTL", 3: "POSCTL", 4: "AUTO", 5: "ACRO", 6: "OFFBOARD", 7: "STABILIZED", 8: "RATTITUDE"}
PX4_AUTO = {1: "READY", 2: "TAKEOFF", 3: "LOITER", 4: "MISSION", 5: "RTL", 6: "LAND", 8: "FOLLOW", 9: "PRECLAND"}
LANDED = {0: "?", 1: "on ground", 2: "in air", 3: "taking off", 4: "landing"}


def read_csv(path):
    try:
        with open(path) as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


# ---------- inputs ----------
def switches(d):
    rows = []
    for name in ["switch.csv", "switch_plan.csv"] + sorted(os.path.basename(p) for p in glob.glob(str(d / "switch_long_*.csv"))):
        for r in read_csv(d / name):
            if r.get("t_drop_on_ns") and r.get("t_drop_off_ns"):
                rows.append({"from": int(r["from"]), "to": int(r["to"]), "t_ho_s": float(r["t_ho_s"]),
                             "on": int(r["t_drop_on_ns"]), "off": int(r["t_drop_off_ns"]), "src": name})
    rows.sort(key=lambda r: r["on"])
    return rows


def signal(d):
    return [(int(r["actual_ns"]), int(r["serving_cell"]), float(r["serving_dbm"])) for r in read_csv(d / "signal.csv")]


def probe_arrivals(d):
    seen, out = set(), []
    for r in read_csv(d / "d2g_recv.csv"):
        try:
            s, t = int(r["seq"]), int(r["t_recv_ns"])
        except (KeyError, TypeError, ValueError):
            continue
        if s not in seen:
            seen.add(s)
            out.append(t)
    out.sort()
    return out


def relay_records(d):
    out = []
    try:
        with open(d / "relay.log") as f:
            for line in f:
                if line.startswith("#"):
                    continue
                p = line.split()
                if len(p) == 3:
                    out.append((int(p[0]), bytes.fromhex(p[2])))
    except FileNotFoundError:
        pass
    return out


def t0_of(d, sig, arr, rel):
    m = re.search(r"t0_monotonic_ns=(\d+)", (d / "cell_run.txt").read_text()) if (d / "cell_run.txt").exists() else None
    if m:
        return int(m.group(1))
    cands = [x for x in (sig[0][0] if sig else None, arr[0] if arr else None, rel[0][0] if rel else None) if x]
    return min(cands) if cands else 0


# ---------- MAVLink v2 (only the fields needed; payload zero-truncation handled) ----------
def mavlink_msgs(data):
    i = 0
    while i + 12 <= len(data):
        if data[i] != 0xFD:
            i += 1
            continue
        ln, incompat = data[i + 1], data[i + 2]
        msgid = data[i + 7] | data[i + 8] << 8 | data[i + 9] << 16
        payload = data[i + 10:i + 10 + ln]
        yield msgid, payload
        i += 10 + ln + 2 + (13 if incompat & 1 else 0)


def px4_states(rel):
    """[(t_ns, field, value)] for every CHANGE of armed / mode / landed, and every STATUSTEXT."""
    out, last = [], {}
    for t, data in rel:
        for msgid, pl in mavlink_msgs(data):
            if msgid == 0:                       # HEARTBEAT: custom_mode u32, type, autopilot, base_mode, ...
                pl = pl.ljust(9, b"\0")
                cm, base = struct.unpack_from("<I", pl, 0)[0], pl[6]
                main, sub = (cm >> 16) & 0xFF, (cm >> 24) & 0xFF
                mode = PX4_MAIN.get(main, f"main{main}")
                if main == 4:
                    mode += "." + PX4_AUTO.get(sub, f"sub{sub}")
                vals = {"armed": "ARMED" if base & 128 else "disarmed", "mode": mode}
            elif msgid == 245:                   # EXTENDED_SYS_STATE: vtol_state, landed_state
                pl = pl.ljust(2, b"\0")
                vals = {"landed": LANDED.get(pl[1], str(pl[1]))}
            elif msgid == 253:                   # STATUSTEXT: severity, text[50]
                txt = pl[1:51].split(b"\0")[0].decode("ascii", "replace")
                out.append((t, "text", txt.strip()))
                continue
            else:
                continue
            for k, v in vals.items():
                if last.get(k) != v:
                    out.append((t, k, v))
                    last[k] = v
    return out


# ---------- gaps ----------
def gaps(arr):
    return [(b, (b - a) / 1e6) for a, b in zip(arr, arr[1:])]


def switch_gaps(arr, sws):
    g = gaps(arr)
    res = []
    for i, s in enumerate(sws):
        lo = s["on"] - 500_000_000
        hi = s["off"] + 2_000_000_000
        if i + 1 < len(sws):
            hi = min(hi, sws[i + 1]["on"])
        inside = [x for t, x in g if lo <= t <= hi]
        after = [t for t in arr if s["off"] <= t <= hi]
        res.append(float("inf") if not after else (max(inside) if inside else float("nan")))
    return res


# ---------- drawing ----------
def draw(fig, d, a):
    import matplotlib.patches as mp
    sig, sws = signal(d), switches(d)
    rel = relay_records(d)
    parr = probe_arrivals(d)
    src = a.source if a.source != "auto" else ("probe" if parr else "relay")
    arr = parr if src == "probe" else [t for t, _ in rel]
    t0 = t0_of(d, sig, arr, rel)
    S = lambda t: (t - t0) / 1e9  # noqa: E731
    limit = R_MS[a.mode] + a.ts
    D = switch_gaps(arr, sws)
    tmax = max([S(x) for x in ([sig[-1][0]] if sig else []) + (arr[-1:] if arr else []) + ([rel[-1][0]] if rel else [])] or [1])
    xlo = max(0.0, tmax - a.window) if a.window else 0.0

    fig.clf()
    ax1, ax2, ax3, ax4 = fig.subplots(4, 1, sharex=True, gridspec_kw={"height_ratios": [3, 3, 2.2, 1.6]})
    fig.suptitle(f"C2 over 5G — demo monitor (visual aid, not a measurement)\n{d.name}", fontsize=9)
    # 1 signal
    for c in (1, 2):
        xs = [S(t) if cell == c else None for t, cell, _ in sig]
        ys = [dbm if cell == c else None for _, cell, dbm in sig]
        pts = [(x, y) for x, y in zip(xs, ys)]
        seg_x, seg_y = [], []
        for x, y in pts:
            seg_x.append(x if x is not None else float("nan"))
            seg_y.append(y if y is not None else float("nan"))
        ax1.plot(seg_x, seg_y, color=CELL_COLOUR[c], lw=1.6, label=f"cell {c}")
    ax1.axhline(-100, color="grey", ls=":", lw=1)
    ax1.text(xlo, -100, " signal monitor threshold -100 dBm", va="bottom", fontsize=7, color="grey")
    ax1.set_ylabel("serving level\n(dBm, MODELLED)", fontsize=8)
    if sig:
        lv = [x for _, _, x in sig]
        ax1.set_ylim(min(min(lv), -100) - 3, max(lv) + 3)
    ax1.legend(fontsize=7, loc="lower right", ncol=2)
    # 2 gaps
    g = [(S(t), x) for t, x in gaps(arr)]
    if g:
        ax2.plot([x for x, _ in g], [y for _, y in g], ".", ms=2, color="#555555")
    ax2.axhline(limit, color=BAD, ls="--", lw=1)
    ax2.text(xlo, limit, f" R + T_s = {limit:g} ms ({a.mode})", va="bottom", fontsize=7, color=BAD)
    ax2.set_yscale("log")
    ax2.set_ylabel("downlink receive\ngap (ms)", fontsize=8)
    ax2.set_ylim(1, max([limit * 3] + [y * 1.5 for _, y in g]))
    for s, dv in zip(sws, D):
        for ax in (ax1, ax2, ax3):
            ax.axvspan(S(s["on"]), S(s["off"]), color=CELL_COLOUR[s["to"]], alpha=0.18, lw=0)
        ax1.axvline(S(s["on"]), color="k", lw=0.6, alpha=0.5)
        if dv == dv:
            ax2.annotate(f"{'>2000' if dv == float('inf') else f'{dv:.0f}'} ms", (S(s["on"]), limit),
                         xytext=(2, 8), textcoords="offset points", fontsize=7, rotation=90,
                         color=OK if dv <= limit else BAD)
    ax2.text(1.0, 1.01, f"source: {src} ({'one-way probe, claim I instrument' if src == 'probe' else 'relay log, telemetry period resolution'})",
             transform=ax2.transAxes, ha="right", fontsize=6.5, color="grey")
    # 3 PX4
    st = px4_states(rel)
    rows = {"armed": 3, "mode": 2, "landed": 1, "text": 0}
    rel_t = [t for t, _ in rel]
    current, last_x, stack = {}, {}, {}
    for t, k, v in st:
        x = S(t)
        if x < xlo:                                  # before the view: only remembered as the state at its left edge
            current[k] = v
            continue
        prev = max((u for u in rel_t if u < t), default=t)
        if any(prev < s["on"] and t > s["off"] for s in sws):   # first seen right after a switch window: it
            ax3.add_patch(mp.Rectangle((S(prev), rows[k] - 0.3), x - S(prev), 0.6,   # happened inside the gap
                                       color="#9467bd", alpha=0.25, lw=0))
        ax3.plot([x], [rows[k]], "|", color="#9467bd", ms=10)
        stack[k] = stack.get(k, 0) + 1 if x - last_x.get(k, -1e9) < 3 else 0      # stagger texts that are close
        last_x[k] = x
        ax3.text(x, rows[k] + 0.12 - 0.22 * stack[k] * (k == "text"), v[:38], fontsize=6.5, clip_on=True)
    for k, v in current.items():
        ax3.text(xlo, rows[k] + 0.12, f"[{v[:30]}]", fontsize=6.5, color="grey", clip_on=True)
    ax3.set_yticks(list(rows.values()), list(rows.keys()), fontsize=7)
    ax3.set_ylim(-0.6, 3.8)
    ax3.set_ylabel("PX4 (telemetry)", fontsize=8)
    # 4 events
    ax4.set_yticks([])
    ax4.set_ylim(0, 1)
    for i, (s, dv) in enumerate(zip(sws, D)):
        if S(s["on"]) < xlo:
            continue
        txt = (f"{s['from']}→{s['to']}  T_HO {s['t_ho_s'] * 1000:.0f}\ngap "
               + ("> 2 s" if dv == float("inf") else ("n/a" if dv != dv else f"{dv:.0f}"))
               + ("  ok" if dv <= limit else "  > R"))
        ax4.text(S(s["on"]), 0.72 - 0.45 * (i % 2), txt, fontsize=6, color=OK if dv <= limit else BAD, clip_on=True,
                 linespacing=1.0)
    ax4.set_xlabel("time (s)", fontsize=8)
    ax4.set_xlim(xlo, max(tmax, xlo + 10))
    for ax in (ax1, ax2, ax3, ax4):
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.25)
    fig.text(0.01, 0.005, "Switches follow a synthetic plan; the signal is modelled. Claim I numbers come from the 200 Hz "
             "two-way probes of step C, not from this view.", fontsize=6, color="grey")
    fig.tight_layout(rect=(0, 0.015, 1, 1))
    return sws, D


def default_dir():
    try:
        name = subprocess.run(["docker", "exec", "gcs", "cat", "/tmp/demo_dir"], capture_output=True, text=True,
                              timeout=5).stdout.strip()
        if name and (ROOT / "results" / name).is_dir():
            return ROOT / "results" / name
    except (OSError, subprocess.SubprocessError):
        pass
    c = sorted(p for p in glob.glob(str(ROOT / "results" / "demo_*")) if not p.endswith("_down"))
    if not c:
        sys.exit("no demo folder: give DIR")
    return Path(c[-1])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dir", nargs="?")
    ap.add_argument("--save", help="write the figure (pdf/png) and exit: no screen needed")
    ap.add_argument("--gaps", action="store_true", help="print the gap D of every switch as CSV and exit")
    ap.add_argument("--mode", choices=sorted(R_MS), default="waypoints")
    ap.add_argument("--ts", type=float, default=0.0, help="T_s in ms")
    ap.add_argument("--source", choices=("auto", "probe", "relay"), default="auto")
    ap.add_argument("--window", type=float, default=0.0, help="live: show only the last N s (0: everything)")
    ap.add_argument("--interval", type=float, default=0.5, help="live: redraw period (s)")
    ap.add_argument("--backend", default=os.environ.get("MPLBACKEND", "TkAgg"),
                    help="live: matplotlib GUI backend (default TkAgg: tkinter ships with python3; QtAgg can abort when "
                         "a pip PyQt does not match the system Qt plugins)")
    a = ap.parse_args()
    d = Path(a.dir) if a.dir else default_dir()
    if not d.is_dir():
        sys.exit(f"not a directory: {d}")

    if a.gaps:
        sws = switches(d)
        parr = probe_arrivals(d)
        arr = parr if (a.source == "probe" or (a.source == "auto" and parr)) else [t for t, _ in relay_records(d)]
        print("i,from,to,t_ho_ms,t_drop_on_ns,D_ms")
        for i, (s, dv) in enumerate(zip(sws, switch_gaps(arr, sws)), 1):
            print(f"{i},{s['from']},{s['to']},{s['t_ho_s'] * 1000:g},{s['on']},{dv:.6f}")
        return 0

    import matplotlib
    import matplotlib.pyplot as plt
    if a.save:
        fig = plt.figure(figsize=(6.4, 9.0))
        draw(fig, d, a)
        fig.savefig(a.save, dpi=150)
        print(f"[monitor] wrote {a.save}")
        return 0
    try:
        matplotlib.use(a.backend, force=True)
    except ImportError as e:
        sys.exit(f"[monitor] GUI backend {a.backend} not available ({e}); try --backend QtAgg, or use --save")
    import matplotlib.pyplot as plt  # noqa: F811  (re-import after the backend switch)
    fig = plt.figure(figsize=(6.4, 9.0))
    fig.canvas.manager.set_window_title("C2 monitor")
    plt.ion()
    print(f"[monitor] live on {d} (Ctrl+C to stop)", flush=True)
    try:
        while plt.fignum_exists(fig.number):
            draw(fig, d, a)
            fig.canvas.draw_idle()
            plt.pause(a.interval)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
