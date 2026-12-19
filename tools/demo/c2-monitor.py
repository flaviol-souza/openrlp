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
  4  event strip: one line per switch, with the margin to R + T_s.
Live, before cellctl writes its logs (it writes them only at the end of a run), the switches and the signal are drawn
from the PLAN (plan_pending.txt / switch_long_<n>.pending, written by tools/demo-switch.sh), dashed and labelled
"planned"; the logged values replace them when they appear. Live window buttons: "Plan (8 x 300 ms)" and "Long switch"
run tools/demo-switch.sh plan|long (the same command as in a terminal; disabled while one runs), and "Mode" switches
R between waypoints and stick on the same data.
Rules (logbook 2026-12-19, item 10b): R1 live = replay (only logged files are drawn; the plan is drawn only until the
logs exist); R2 works without a screen (--save); R3 out of the claims; R4 the monitor reads files; its only action is
the buttons, which call tools/demo-switch.sh, never the C2 path.
Gap D per switch (own implementation, cross-checked against tools/c2-gaps.py in test T1): the largest gap between
consecutive received messages whose later message arrives in [t_drop_on - 0.5 s, min(t_drop_off + 2 s, next t_drop_on)].

Usage:
  c2-monitor.py [DIR]                live, re-reads the files every 0.5 s. Without DIR it FOLLOWS the running demo
                                     (checked every 5 s, so a demo-down/demo-up is picked up), else the newest
                                     results/demo_*; --window 120 shows the last 120 s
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
import time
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
    extra = (glob.glob(str(d / "plan_prev_*" / "switch_plan.csv")) + glob.glob(str(d / "switch_long_*.csv"))
             + glob.glob(str(d / "switch_reset_*.csv")))
    for name in ["switch.csv", "switch_plan.csv"] + sorted(os.path.relpath(p, d) for p in extra):
        for r in read_csv(d / name):
            if r.get("t_drop_on_ns") and r.get("t_drop_off_ns"):
                rows.append({"from": int(r["from"]), "to": int(r["to"]), "t_ho_s": float(r["t_ho_s"]),
                             "on": int(r["t_drop_on_ns"]), "off": int(r["t_drop_off_ns"]), "src": name})
    rows.sort(key=lambda r: r["on"])
    return rows


def signal_runs(d):
    """The modelled signal of each plan run in the folder: earlier plans (plan_prev_<k>/) first, then the current."""
    files = sorted(glob.glob(str(d / "plan_prev_*" / "signal.csv")),
                   key=lambda p: int(re.search(r"plan_prev_(\d+)", p).group(1))) + [str(d / "signal.csv")]
    runs = [[(int(r["actual_ns"]), int(r["serving_cell"]), float(r["serving_dbm"])) for r in read_csv(Path(f))]
            for f in files]
    return [r for r in runs if r]


def signal(d):
    return [x for run in signal_runs(d) for x in run]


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
    if (d / "demo.txt").exists():          # demo run: a fixed origin (first record), so the live axis never jumps
        cands = [x for x in (arr[0] if arr else None, rel[0][0] if rel else None) if x]
        if cands:
            return min(cands)
    m = re.search(r"t0_monotonic_ns=(\d+)", (d / "cell_run.txt").read_text()) if (d / "cell_run.txt").exists() else None
    if m:
        return int(m.group(1))
    cands = [x for x in (sig[0][0] if sig else None, arr[0] if arr else None, rel[0][0] if rel else None) if x]
    return min(cands) if cands else 0


def _kv(path):
    try:
        return dict(x.split("=", 1) for x in Path(path).read_text().split() if "=" in x)
    except FileNotFoundError:
        return {}


def _local(tools_path):
    return ROOT / tools_path.lstrip("/") if tools_path.startswith("/tools/") else Path(tools_path)


def planned_switches(d, logged):
    """Switches announced by demo-switch.sh whose cellctl log is not written yet (live only)."""
    out = []
    pp = _kv(d / "plan_pending.txt")
    if pp and not (d / "switch_plan.csv").exists():
        start, tho = int(pp["start_ns"]), float(pp["t_ho_s"])
        rows = [(float(r["t_s"]), int(r["serving_cell"])) for r in read_csv(_local(pp["plan"]))]
        for (t_a, c_a), (t_b, c_b) in zip(rows, rows[1:]):
            if c_b != c_a:
                on = start + int(t_b * 1e9)
                out.append({"from": c_a, "to": c_b, "t_ho_s": tho, "on": on, "off": on + int(tho * 1e9),
                            "src": "plan_pending", "planned": True})
    for f in sorted(glob.glob(str(d / "switch_long_*.pending"))):
        if not Path(f[:-len(".pending")] + ".csv").exists():
            k = _kv(f)
            on = int(k["start_ns"])
            out.append({"from": int(k["from"]), "to": int(k["to"]), "t_ho_s": float(k["t_ho_s"]), "on": on,
                        "off": on + int(float(k["t_ho_s"]) * 1e9), "src": Path(f).name, "planned": True})
    return sorted(out, key=lambda r: r["on"])


def planned_signal(d, now_ns):
    """The MODELLED signal of the plan, up to now, while cellctl has not written signal.csv (live only)."""
    pp = _kv(d / "plan_pending.txt")
    if not pp or (d / "signal.csv").exists():
        return []
    start = int(pp["start_ns"])
    plan = [(float(r["t_s"]), int(r["serving_cell"])) for r in read_csv(_local(pp["plan"]))]
    out = []
    for r in read_csv(_local(pp["signal"])):
        t = float(r["t_s"])
        if start + t * 1e9 > now_ns:
            break
        cell = [c for ts, c in plan if ts <= t][-1]
        out.append((start + int(t * 1e9), cell, float(r[f"cell{cell}_dbm"])))
    return out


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


def px4_states(rel, max_severity=7):
    """[(t_ns, field, value)] for every CHANGE of armed / mode / landed, and every STATUSTEXT with severity <=
    max_severity (MAV_SEVERITY: 0 emergency ... 4 warning, 5 notice, 6 info, 7 debug)."""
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
                if pl[0] <= max_severity:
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
def fmt_ms(x):
    return "> 2 s" if x == float("inf") else ("n/a" if x != x else f"{x:,.0f}".replace(",", " "))


def make_axes(fig, live):
    gs = fig.add_gridspec(4, 1, height_ratios=[3, 3, 2.2, 1.6], left=0.13, right=0.97, top=0.93,
                          bottom=0.16 if live else 0.07, hspace=0.28)
    ax1 = fig.add_subplot(gs[0])
    axes = [ax1] + [fig.add_subplot(gs[i], sharex=ax1) for i in (1, 2, 3)]
    return axes


def draw(fig, axes, d, a, now_ns=None):
    import matplotlib.patches as mp
    ax1, ax2, ax3, ax4 = axes
    for ax in axes:
        ax.cla()
    logged = switches(d)
    pl = planned_switches(d, logged) if now_ns else []
    sws = sorted(logged + pl, key=lambda r: r["on"])
    runs = signal_runs(d)
    sig = [x for run in runs for x in run]
    psig = planned_signal(d, now_ns) if now_ns else []      # empty once the current plan's signal.csv exists
    rel = relay_records(d)
    parr = probe_arrivals(d)
    src = a.source if a.source != "auto" else ("probe" if parr else "relay")
    arr = parr if src == "probe" else [t for t, _ in rel]
    t0 = t0_of(d, sig, arr, rel)
    S = lambda t: (t - t0) / 1e9  # noqa: E731
    limit = R_MS[a.mode] + a.ts
    D = switch_gaps(arr, sws)
    if now_ns:                              # live: a switch whose window is still open is not "> 2 s" yet
        D = [float("nan") if (dv == float("inf") and now_ns < s["off"] + 2_000_000_000) else dv
             for s, dv in zip(sws, D)]
    ends = ([sig[-1][0]] if sig else []) + ([psig[-1][0]] if psig else []) + arr[-1:] + ([rel[-1][0]] if rel else [])
    if now_ns:
        ends.append(now_ns)
    tmax = max([S(x) for x in ends] or [1])
    xlo = max(0.0, tmax - a.window) if a.window else 0.0
    fig.suptitle(f"C2 over 5G — demo monitor (visual aid, not a measurement)   mode: {a.mode}, "
                 f"R + T_s = {limit:g} ms\n{d.name}", fontsize=9)

    # 1 modelled serving-cell signal (the "zig-zag")
    for k, (series, style, tag) in enumerate([(r, "-", "") for r in runs] + [(psig, "--", " (planned)")]):
        for c in (1, 2):               # one line per run and cell: runs are never joined across the pause between them
            ax1.plot([S(t) if cell == c else float("nan") for t, cell, _ in series],
                     [v if cell == c else float("nan") for _, cell, v in series], style, color=CELL_COLOUR[c],
                     lw=1.6, label=(f"cell {c}{tag}" if series and (k == 0 or tag) else None))
    serving_cell_band(ax1, sws, S, xlo, tmax, d)
    ax1.axhline(-100, color="grey", ls=":", lw=1)
    ax1.text(0.99, -100, "signal monitor threshold -100 dBm ", va="bottom", ha="right", fontsize=7, color="grey",
             transform=ax1.get_yaxis_transform())
    ax1.set_ylabel("serving level\n(dBm, MODELLED)", fontsize=8)
    lv = [x for _, _, x in sig + psig]
    ax1.set_ylim(min(lv + [-100]) - 3, max(lv + [-80]) + 3)
    if sig or psig:
        ax1.legend(fontsize=7, loc="upper right", ncol=2)
    if not sws:
        ax1.text(0.5, 0.55, "no cell switch yet\npress 'Plan (8 x 300 ms)' or run: tools/demo-switch.sh plan",
                 transform=ax1.transAxes, ha="center", va="center", fontsize=9, color="#555555",
                 bbox=dict(boxstyle="round", fc="#f4f4f4", ec="#bbbbbb"))

    # 2 downlink receive gap: background in grey, the gap of each switch highlighted
    g = [(S(t), x) for t, x in gaps(arr)]
    if g:
        ax2.plot([x for x, _ in g], [y for _, y in g], "-", lw=0.8, color="#8a8a8a", drawstyle="steps-post",
                 label=f"gap between received messages (normal: {st_period(g):.0f} ms)")
    ax2.axhline(limit, color=BAD, ls="--", lw=1.2)
    ax2.text(xlo, limit, f" R + T_s = {limit:g} ms ({a.mode})", va="bottom", fontsize=7.5, color=BAD)
    ax2.set_yscale("log")
    ax2.set_ylabel("downlink receive\ngap (ms)", fontsize=8)
    ax2.set_ylim(1, max([limit * 4] + [y * 2 for _, y in g]))
    gt = gaps(arr)
    for i, (s, dv) in enumerate(zip(sws, D)):
        planned = s.get("planned")
        for ax in (ax1, ax2, ax3):
            ax.axvspan(S(s["on"]), S(s["off"]), color=CELL_COLOUR[s["to"]], alpha=0.10 if planned else 0.18, lw=0)
        ax1.axvline(S(s["on"]), color="k", lw=0.6, alpha=0.5, ls="--" if planned else "-")
        if dv != dv:
            continue
        ok = dv <= limit
        col = OK if ok else BAD
        # the received message that closes the largest gap of this switch
        lo = s["on"] - 500_000_000
        hi = min(s["off"] + 2_000_000_000, sws[i + 1]["on"] if i + 1 < len(sws) else s["off"] + 2_000_000_000)
        pts = [(t, x) for t, x in gt if lo <= t <= hi]
        if pts and dv != float("inf"):
            t_pk, x_pk = max(pts, key=lambda p: p[1])
            ax2.plot([S(t_pk)], [x_pk], "o", ms=9, mfc=col, mec="k", mew=0.8, zorder=5)
            ax2.annotate(fmt_ms(dv), (S(t_pk), x_pk), xytext=(0, 8 if i % 2 == 0 else -15),
                         textcoords="offset points", ha="center", fontsize=7, fontweight="bold", color=col, zorder=6)
    if g:
        ax2.legend(fontsize=6.5, loc="lower right")
    ax2.text(1.0, 1.01, f"source: {src} ({'one-way probe, claim I instrument' if src == 'probe' else 'relay log, telemetry period resolution'})",
             transform=ax2.transAxes, ha="right", fontsize=6.5, color="grey")

    # 3 PX4 state as bars (each state from the message that reported it to the next change), warning texts as ticks
    st = px4_states(rel, max_severity=4)
    rows = {"armed": 3, "mode": 2, "landed": 1, "text": 0}
    rel_t = [t for t, _ in rel]
    t_end = S(max(([rel[-1][0]] if rel else []) + ([now_ns] if now_ns else []), default=t0))
    span = max(1.0, (max(tmax, xlo + 10) - xlo))
    for k in ("armed", "mode", "landed"):
        ch = [(S(t), v) for t, kk, v in st if kk == k]
        for j, (x, v) in enumerate(ch):
            x2 = ch[j + 1][0] if j + 1 < len(ch) else t_end
            if x2 < xlo:
                continue
            ax3.broken_barh([(x, max(x2 - x, 0.05))], (rows[k] - 0.32, 0.64), facecolor=state_colour(k, v),
                            edgecolor="white", lw=0.6)
            closed = j + 1 < len(ch)
            name = v.replace("AUTO.", "") if k == "mode" else v
            label = f"{name} {x2 - x:.0f} s" if closed else name
            if (x2 - max(x, xlo)) / span > 0.0075 * len(label) + 0.01:   # the label fits inside the bar
                ax3.text(max(x, xlo) + 0.004 * span, rows[k], label, va="center", fontsize=5.8, clip_on=True,
                         color="black")
            else:                                    # short state: small label in the space above / below the bar
                up = j % 2 == 0
                ax3.text(x, rows[k] + (0.36 if up else -0.36), label, va="bottom" if up else "top", fontsize=5,
                         clip_on=True, color="#333333")
    last_x, level = -1e9, 0
    for t, k, v in st:
        x = S(t)
        if x < xlo:
            continue
        prev = max((u for u in rel_t if u < t), default=t)
        if any(prev < s["on"] and t > s["off"] for s in sws):     # first seen right after a switch window:
            ax3.add_patch(mp.Rectangle((S(prev), rows[k] - 0.4), x - S(prev), 0.8, fill=False, hatch="xx",
                                       edgecolor="#9467bd", lw=0))   # it changed somewhere inside the gap
        if k == "text":
            ax3.plot([x], [rows[k]], "|", color=BAD, ms=10)
            level = (level + 1) % 3 if x - last_x < 6 else 0     # stagger close labels
            last_x = x
            ax3.text(x, rows[k] + 0.15 - 0.3 * level, v[:34], fontsize=6.3, clip_on=True, color=BAD)
    ax3.set_yticks(list(rows.values()), ["armed", "mode", "landed", "warnings"], fontsize=7)
    ax3.set_ylim(-0.7, 3.8)
    ax3.set_ylabel("PX4 state\n(reported)", fontsize=8)

    # 4 one line per switch, with the margin to R + T_s
    ax4.set_yticks([])
    ax4.set_ylim(0, 1)
    for i, (s, dv) in enumerate(zip(sws, D)):
        if S(s["on"]) < xlo:
            continue
        head = f"{s['from']}→{s['to']} {s['t_ho_s'] * 1000:.0f}" + ("?" if s.get("planned") else "")
        if dv != dv:
            tail, col = "…", "#555555"
        elif dv == float("inf"):
            tail, col = "> 2 s", BAD
        elif dv <= limit:
            tail, col = f"{fmt_ms(dv)} +{fmt_ms(limit - dv)}", OK
        else:
            tail, col = f"{fmt_ms(dv)} −{fmt_ms(dv - limit)}", BAD
        ax4.text(S(s["on"]), 0.80 - 0.30 * (i % 3), head + "\n" + tail, fontsize=6, color=col, clip_on=True,
                 linespacing=1.0)
    ax4.text(1.0, 1.02, "per switch: from→to T_HO (ms; ? = planned) / gap D (ms) and margin to R + T_s (+ ok, − over)",
             transform=ax4.transAxes, ha="right", fontsize=6, color="grey")
    ax4.set_xlabel("time (s)", fontsize=8)
    right = max(tmax, xlo + 10)
    ax4.set_xlim(xlo, right + max(4.0, 0.12 * (right - xlo)))    # room on the right for the newest labels
    for ax in axes:
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.25)
    for ax in axes[:-1]:
        ax.tick_params(labelbottom=False)
    return sws, D


def serving_cell_band(ax, sws, S, xlo, tmax, d):
    """Bottom band of panel 1: the serving cell over time, from the switch logs (every switch: plan, long, reset).
    Hatched grey = the drop window of a switch (no cell serves the UE)."""
    tr = ax.get_xaxis_transform()              # x in data, y in axes fraction
    sc = d / "serving_cell"
    first = sws[0]["from"] if sws else (int(sc.read_text().split()[0]) if sc.exists() and sc.read_text().strip() else 1)
    segs, x, cell = [], xlo, first
    for s in sws:
        a_, b_ = S(s["on"]), S(s["off"])
        if b_ < xlo:
            cell = s["to"]
            continue
        segs.append((max(x, xlo), max(a_, xlo), cell))
        segs.append((max(a_, xlo), b_, None))
        x, cell = b_, s["to"]
    segs.append((x, max(tmax, x), cell))
    for lo, hi, c in segs:
        if hi <= lo:
            continue
        if c is None:
            ax.broken_barh([(lo, hi - lo)], (0.0, 0.07), transform=tr, facecolor="#dddddd", edgecolor="#777777",
                           hatch="////", lw=0.5, zorder=4)
        else:
            ax.broken_barh([(lo, hi - lo)], (0.0, 0.07), transform=tr, facecolor=CELL_COLOUR.get(c, "#888888"),
                           alpha=0.85, lw=0, zorder=4)
            ax.text(lo + 0.3, 0.035, f"{c}", transform=tr, va="center", fontsize=6, color="white",
                    fontweight="bold", clip_on=True, zorder=5)
    ax.text(0.0, 0.085, " serving cell (from the switch logs; hatched = drop window)", transform=ax.transAxes,
            fontsize=6.3, color="#555555", va="bottom")


STATE_COLOURS = {"ARMED": "#f4a6a6", "disarmed": "#e3e3e3", "on ground": "#d9d9d9", "taking off": "#fdd49e",
                 "in air": "#b8e0b0", "landing": "#cbb6e0"}
MODE_PALETTE = ["#aec7e8", "#ffbb78", "#98df8a", "#c5b0d5", "#c49c94", "#f7b6d2", "#dbdb8d", "#9edae5"]


def state_colour(k, v):
    if v in STATE_COLOURS:
        return STATE_COLOURS[v]
    if "RTL" in v or "LAND" in v:
        return "#f4a6a6"
    return MODE_PALETTE[sum(map(ord, v)) % len(MODE_PALETTE)]


def st_period(g):
    v = sorted(y for _, y in g)
    return v[len(v) // 2] if v else 0.0


def running_demo():
    """Folder of the demo that is ON now (written by demo-up in gcs), or None."""
    try:
        name = subprocess.run(["docker", "exec", "gcs", "cat", "/tmp/demo_dir"], capture_output=True, text=True,
                              timeout=5).stdout.strip()
        if name and (ROOT / "results" / name).is_dir():
            return ROOT / "results" / name
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def default_dir():
    r = running_demo()
    if r:
        return r
    c = sorted(p for p in glob.glob(str(ROOT / "results" / "demo_*")) if not p.endswith("_down"))
    if not c:
        sys.exit("no demo folder: give DIR")
    return Path(c[-1])


FOOT = ("Switches follow a synthetic plan; the signal is modelled. Claim I numbers come from the 200 Hz two-way probes "
        "of step C, not from this view.")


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
    ap.add_argument("--no-buttons", action="store_true", help="live: no buttons (view only)")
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
    if a.save:
        import matplotlib.pyplot as plt
        fig = plt.figure(figsize=(6.4, 9.0))
        draw(fig, make_axes(fig, False), d, a)
        fig.text(0.01, 0.005, FOOT, fontsize=6, color="grey")
        fig.savefig(a.save, dpi=150)
        print(f"[monitor] wrote {a.save}")
        return 0
    try:
        matplotlib.use(a.backend, force=True)
    except ImportError as e:
        sys.exit(f"[monitor] GUI backend {a.backend} not available ({e}); try --backend QtAgg, or use --save")
    import matplotlib.pyplot as plt
    from matplotlib.widgets import Button
    fig = plt.figure(figsize=(6.4, 9.4))
    fig.canvas.manager.set_window_title("C2 monitor")
    axes = make_axes(fig, True)
    fig.text(0.01, 0.005, FOOT, fontsize=6, color="grey")
    state = {"proc": None, "what": "", "d": d, "checked": 0.0, "start": 0.0}
    IDLE, BUSY = "0.85", "0.95"
    LABEL = {"plan": "Plan (8 x 300 ms)", "long": "Long switch"}
    buttons = []
    status = fig.text(0.5, 0.105, "", ha="center", fontsize=7.5, color="#555555")

    def run(what):
        if state["proc"] is not None and state["proc"].poll() is None:
            status.set_text(f"busy: '{state['what']}' is still running")
            return
        log = open(state["d"] / f"demo_switch_{what}_{time.strftime('%H%M%S')}.txt", "w")
        state["proc"] = subprocess.Popen([str(ROOT / "tools" / "demo-switch.sh"), what], stdout=log,
                                         stderr=subprocess.STDOUT, cwd=ROOT)
        state["what"], state["start"] = what, time.monotonic()
        status.set_text(f"running: tools/demo-switch.sh {what}")
        show_busy()

    def expected_s(what):
        """Expected duration, for the progress label: the plan lasts 90 s; a long switch lasts its T_HO."""
        if what == "plan":
            return 90.0
        pend = sorted(glob.glob(str(state["d"] / "switch_long_*.pending")), key=os.path.getmtime)
        kv = _kv(Path(pend[-1])) if pend else None
        return float(kv["t_ho_s"]) if kv and "t_ho_s" in kv else None

    def show_busy():
        """While a switch runs, Plan and Long are greyed out and the running one shows its progress.
        Mode stays active: it only changes the colouring, never the network."""
        if not buttons:
            return
        busy = state["proc"] is not None and state["proc"].poll() is None
        for what, b in (("plan", b_plan), ("long", b_long)):
            if busy:
                b.color = b.hovercolor = BUSY
                b.ax.set_facecolor(BUSY)
                b.label.set_color("#999999" if what != state["what"] else "#b00000")
                if what == state["what"]:
                    el, ex = time.monotonic() - state["start"], expected_s(what)
                    b.label.set_text(f"{what.capitalize()} running… {el:.0f}" + (f"/{ex:.0f} s" if ex else " s"))
            else:
                b.color, b.hovercolor = IDLE, "0.95"
                b.ax.set_facecolor(IDLE)
                b.label.set_color("black")
                b.label.set_text(LABEL[what])

    def toggle_mode(_):
        modes = sorted(R_MS)
        a.mode = modes[(modes.index(a.mode) + 1) % len(modes)]
        b_mode.label.set_text(f"Mode: {a.mode}")

    if not a.no_buttons:
        b_plan = Button(fig.add_axes([0.04, 0.045, 0.30, 0.045]), "Plan (8 x 300 ms)")
        b_long = Button(fig.add_axes([0.36, 0.045, 0.27, 0.045]), "Long switch")
        b_mode = Button(fig.add_axes([0.65, 0.045, 0.31, 0.045]), f"Mode: {a.mode}")
        b_plan.on_clicked(lambda _: run("plan"))
        b_long.on_clicked(lambda _: run("long"))
        b_mode.on_clicked(toggle_mode)
        buttons[:] = [b_plan, b_long, b_mode]          # keep references: matplotlib widgets need them
    plt.ion()
    print(f"[monitor] live on {d} (close the window or Ctrl+C to stop)", flush=True)
    try:
        while plt.fignum_exists(fig.number):
            # without an explicit DIR, follow the demo that is ON (a demo-down/demo-up makes a new folder)
            if not a.dir and time.monotonic() - state["checked"] >= 5:
                state["checked"] = time.monotonic()
                r = running_demo()
                if r is None:
                    status.set_text(f"no demo is on: showing {state['d'].name} (buttons need tools/demo-up.sh --cells 2)")
                elif r != state["d"]:
                    state["d"] = r
                    status.set_text(f"now following the running demo {r.name}")
                    print(f"[monitor] now following {r}", flush=True)
            if state["proc"] is not None and state["proc"].poll() is not None:
                rc = state["proc"].returncode
                status.set_text(f"'{state['what']}' finished (rc={rc})" + ("" if rc == 0 else
                                f": see {state['d'].name}/demo_switch_{state['what']}_*.txt"))
                state["proc"] = None
            show_busy()
            draw(fig, axes, state["d"], a, now_ns=time.monotonic_ns())
            fig.canvas.draw_idle()
            plt.pause(a.interval)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
