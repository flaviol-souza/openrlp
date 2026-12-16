#!/usr/bin/env python3
"""c2-gaps.py <run_dir> [...] — C2 interruption analysis (step C, logbook 2026-12-15, C-2, C-3, C-14b; spec B2).

Measures, per direction, the gaps between consecutive messages RECEIVED by the application (losses lengthen a gap),
and for every cell switch the interruption D inside [t_sw - 2 s, t_sw + 2 s]. A gap belongs to the window if its
later message is received inside it. If no message is received in a direction between the end of the switch
(t_drop_off) and the end of the window, D is censored (> 2 s, `unterminated_gap`). Interruption: gap > R + T_s.
T_s is an analysis parameter: one run is analysed for every T_s without a rerun. Not used: UPF/N6 delay, PDB, PER, 5QI.

Input formats (detected from the files of the run directory; the run directory is only READ):
  oneway   g2d_recv.csv, d2g_recv.csv (+ g2d_send.csv, d2g_send.csv): step C one-way streams, both directions
  echo200  probe.csv + server_rx.csv (M4a step 4): GCS->drone from the server receive log; drone->GCS from the echo
           replies, CONFOUNDED by GCS->drone losses (a request lost downstream never produces a reply)
  echo     probe.csv only (M4a step 3 check, 25 Hz): drone->GCS echo replies only
Switch events: switch.csv (cellctl); t_sw = t_drop_on_ns (for T_HO = 0 the re-point instant), t_end = t_drop_off_ns.
R: from meta.txt `mode=` (stick 40 ms, waypoints 1000 ms); if absent, both values are reported.
Output: results/analysis/c2gaps/<run>/{gaps.txt, gaps.json, switches.csv} (never inside the run directory).
"""
import argparse
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R_MS = {"stick": 40.0, "waypoints": 1000.0}
TS_GRID = (0.0, 100.0, 300.0, 1000.0)
WIN_S = 2.0
WARMUP = (2.0, 8.0)


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))] if v else float("nan")


def read_csv(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def arrivals_oneway(path):
    seen, out = set(), []
    for r in read_csv(path):
        s = int(r["seq"])
        if s not in seen:
            seen.add(s)
            out.append((int(r["t_recv_ns"]), s, int(r["t_send_ns"])))
    out.sort()
    return out


def load_directions(run):
    if (run / "g2d_recv.csv").exists() and (run / "d2g_recv.csv").exists():
        return "oneway", {"GCS->drone": arrivals_oneway(run / "g2d_recv.csv"),
                          "drone->GCS": arrivals_oneway(run / "d2g_recv.csv")}, {}
    probe = read_csv(run / "probe.csv")
    send = {int(r["seq"]): int(r["t_send_ns"]) for r in probe if r["t_send_ns"]}
    d2g = sorted((int(r["t_recv_ns"]), int(r["seq"]), int(r["t_srv_rx_ns"])) for r in probe if r["t_recv_ns"])
    if (run / "server_rx.csv").exists():
        seen, g2d = set(), []
        for r in read_csv(run / "server_rx.csv"):
            s = int(r["seq"])
            if s not in seen:
                seen.add(s)
                g2d.append((int(r["t_srv_rx_ns"]), s, send.get(s, 0)))
        g2d.sort()
        return "echo200", {"GCS->drone": g2d, "drone->GCS (echo, confounded)": d2g}, send
    return "echo", {"drone->GCS (echo, confounded)": d2g}, send


def gaps_of(arr):
    return [((b[0] - a[0]) / 1e6, b[0]) for a, b in zip(arr, arr[1:])]


def load_events(run):
    """Read v1/v2 switch log and make non-overlapping attribution windows (spec B1)."""
    rows = read_csv(run / "switch.csv") if (run / "switch.csv").exists() else []
    rows.sort(key=lambda r: int(r["t_drop_on_ns"]))
    events = []
    for i, r in enumerate(rows):
        t_start = int(r["t_drop_on_ns"])
        t_end = int(r["t_drop_off_ns"])
        next_start = int(rows[i + 1]["t_drop_on_ns"]) if i + 1 < len(rows) else None
        lo = t_start - 500_000_000
        hi = t_end + 2_000_000_000
        if next_start is not None:
            hi = min(hi, next_start)
        events.append({"i": i + 1, "event": r.get("event", "HO"), "from": int(r["from"]), "to": int(r["to"]),
                       "t_ho_ms": float(r.get("interruption_ms", float(r["t_ho_s"]) * 1000)),
                       "t_start_ns": t_start, "t_end_ns": t_end, "lo_ns": lo, "hi_ns": hi,
                       "window_ms": float(r["window_ms"]), "cause": r.get("cause", "")})
    return events


def analyse(run, out_root, r_override):
    run = Path(run)
    fmt, dirs, _ = load_directions(run)
    meta = (run / "meta.txt").read_text() if (run / "meta.txt").exists() else ""
    mode_match = re.search(r"^mode=(\w+)", meta, re.M)
    rate_match = re.search(r"^stream_rate_hz=([\d.]+)", meta, re.M)
    send_period_ms = 1000.0 / float(rate_match.group(1)) if rate_match else None
    modes = [mode_match.group(1)] if mode_match and mode_match.group(1) in R_MS else list(R_MS)
    rs = {k: R_MS[k] for k in modes} if not r_override else {f"R{v:g}": v for v in r_override}
    cr = (run / "cell_run.txt").read_text() if (run / "cell_run.txt").exists() else ""
    m0 = re.search(r"t0_monotonic_ns=(\d+)", cr)
    t0 = int(m0.group(1)) if m0 else None
    events = load_events(run)
    sig = read_csv(run / "signal.csv") if (run / "signal.csv").exists() else []

    res = {"run": run.name, "format": fmt, "R_ms": rs, "T_s_ms": list(TS_GRID), "send_period_ms": send_period_ms,
            "directions": {}, "switches": []}
    L = [f"run {run.name}: format {fmt}" + (" (drone->GCS from echo replies: confounded by GCS->drone loss)" if fmt != "oneway" else ""),
         "metric 1 = latency per message; metric 2 = interruption (gap > R + T_s); reported separately"]
    for dname, arr in dirs.items():
        g = [x for x, _ in gaps_of(arr)]
        d = {"received": len(arr), "gap_p50_ms": pct(g, 50), "gap_p99_ms": pct(g, 99), "gap_max_ms": max(g) if g else float("nan"),
             "interruptions": {}}
        for rn, r in rs.items():
            for ts in TS_GRID:
                d["interruptions"][f"{rn}_Ts{ts:g}"] = sum(1 for x in g if x > r + ts)
        if fmt == "oneway":
            wins = [(e["lo_ns"], e["hi_ns"]) for e in events]
            lat = [(t_rx - t_tx) / 1e6 for t_rx, _, t_tx in arr if not any(a <= t_rx <= b for a, b in wins)]
            d["latency_outside_switch_windows_ms"] = {"n": len(lat), "p50": pct(lat, 50), "p99": pct(lat, 99)}
        res["directions"][dname] = d
        L.append(f"[{dname}] received {len(arr)}; gaps p50 {d['gap_p50_ms']:.2f} p99 {d['gap_p99_ms']:.2f} max {d['gap_max_ms']:.2f} ms; "
                 + "interruptions " + ", ".join(f"{k}={v}" for k, v in d["interruptions"].items())
                 + (f"; one-way latency outside switch windows p50 {d['latency_outside_switch_windows_ms']['p50']:.3f} "
                    f"p99 {d['latency_outside_switch_windows_ms']['p99']:.3f} ms" if "latency_outside_switch_windows_ms" in d else ""))

    # warm-up losses (one-way only: the send logs give the messages sent)
    if fmt == "oneway" and t0 is not None:
        wl = 0
        for dn, sf, rf in (("GCS->drone", "g2d_send.csv", "g2d_recv.csv"), ("drone->GCS", "d2g_send.csv", "d2g_recv.csv")):
            if (run / sf).exists():
                got = {s for _, s, _ in dirs[dn]}
                wl += sum(1 for r in read_csv(run / sf)
                          if WARMUP[0] <= (int(r["t_send_ns"]) - t0) / 1e9 < WARMUP[1] and int(r["seq"]) not in got)
        res["warmup_lost"] = wl
        L.append(f"messages lost in the warm-up [{WARMUP[0]:g}, {WARMUP[1]:g}) s: {wl}" + ("  -> flag warmup_loss" if wl else ""))

    rows = []
    all_unassigned = []
    all_gap_records = {d: gaps_of(arr) for d, arr in dirs.items()}
    for e in events:
        rec = {"i": e["i"], "event": e["event"], "cause": e["cause"], "from": e["from"], "to": e["to"],
               "t_ho_ms": e["t_ho_ms"], "t_s": (e["t_start_ns"] - t0) / 1e9 if t0 else None,
               "window_ms": e["window_ms"], "D_ms": {}, "unterminated": {}, "c14b_ok": {},
               "window_lo_s": (e["lo_ns"] - t0) / 1e9 if t0 else None,
               "window_hi_s": (e["hi_ns"] - t0) / 1e9 if t0 else None}
        for dname, arr in dirs.items():
            g = [x for x, t in gaps_of(arr) if e["lo_ns"] <= t <= e["hi_ns"]]
            after = [t for t, _, _ in arr if e["t_end_ns"] <= t <= e["hi_ns"]]
            unterminated = not after
            D = float("inf") if unterminated else (max(g) if g else float("nan"))
            rec["D_ms"][dname] = D
            rec["unterminated"][dname] = unterminated
            if e["window_ms"] > 0:
                extra = 2 * (send_period_ms if send_period_ms else res["directions"][dname]["gap_p50_ms"])
                rec["c14b_ok"][dname] = (not unterminated) and e["window_ms"] <= D <= e["window_ms"] + extra
                rec.setdefault("c14b_bound_ms", {})[dname] = [e["window_ms"], e["window_ms"] + extra]
        Dany = max(rec["D_ms"].values())
        rec["D_any_ms"] = Dany
        rec["violation"] = {f"{rn}_Ts{ts:g}": Dany > r + ts for rn, r in rs.items() for ts in TS_GRID}
        rec["predicted"] = {}
        pred_d = e["t_ho_ms"] + 7.0
        for rn, r in rs.items():
            for ts in TS_GRID:
                limit = r + ts
                key = f"{rn}_Ts{ts:g}"
                rec["predicted"][key] = "violate" if pred_d > limit + 10 else ("no_violation" if pred_d < limit - 10 else "uncertain")
        if sig:
            before = [r for r in sig if int(r["actual_ns"]) <= e["t_start_ns"]]
            if before:
                rec["serving_dbm_at_switch"] = float(before[-1]["serving_dbm"])
        rows.append(rec)
        L.append(f"event {e['i']} {e['event']} cell {e['from']}->{e['to']} T_HO={e['t_ho_ms']:.0f} ms window={e['window_ms']:.2f} ms: "
                 + "; ".join(f"{dn} D={'>2000 (unterminated_gap)' if rec['unterminated'][dn] else format(rec['D_ms'][dn], '.2f')}"
                             + (f" resid={rec['D_ms'][dn] - e['window_ms']:+.2f}" if e["window_ms"] > 0 and not rec['unterminated'][dn] else "")
                             + (f" C-14b {'ok' if rec['c14b_ok'][dn] else 'OUT'}" if dn in rec["c14b_ok"] else "")
                             for dn in rec["D_ms"])
                 + " | violations: " + ", ".join(k for k, v in rec["violation"].items() if v))
    # B2: every flight-level gap over a limit must be assigned to one event window.
    for dname, gr in all_gap_records.items():
        for gap_ms, later_ns in gr:
            if any(gap_ms > r + ts for r in rs.values() for ts in TS_GRID):
                assigned = next((e["i"] for e in events if e["lo_ns"] <= later_ns <= e["hi_ns"]), None)
                if assigned is None:
                    all_unassigned.append({"direction": dname, "gap_ms": gap_ms, "later_ns": later_ns})
    res["switches"] = rows
    res["unassigned_violations"] = all_unassigned
    if sig:
        alerts = sum(int(r[[c for c in r if c.startswith("alert_below")][0]]) for r in sig)
        lv = [r["serving_dbm_at_switch"] for r in rows if "serving_dbm_at_switch" in r]
        res["signal"] = {"ticks": len(sig), "alert_ticks": alerts, "min_serving_dbm_at_switch": min(lv) if lv else None}
        L.append(f"MODELLED signal: {len(sig)} ticks, alert ticks {alerts}, lowest serving level at a switch "
                 f"{min(lv) if lv else float('nan'):.2f} dBm")
    out = Path(out_root) / run.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "gaps.txt").write_text("\n".join(L) + "\n")
    (out / "gaps.json").write_text(json.dumps(res, indent=1, default=lambda x: None))
    with open(out / "switches.csv", "w") as f:
        dn = list(dirs)
        f.write("i,event,from,to,t_ho_ms,t_s,window_ms,window_lo_s,window_hi_s," + ",".join(f"D_ms[{d}],unterminated[{d}]" for d in dn) + ",D_any_ms\n")
        for r in rows:
            f.write(f"{r['i']},{r['event']},{r['from']},{r['to']},{r['t_ho_ms']:g},{r['t_s']},{r['window_ms']},"
                    f"{r['window_lo_s']},{r['window_hi_s']}," + ",".join(f"{r['D_ms'][d]},{int(r['unterminated'][d])}" for d in dn) + f",{r['D_any_ms']}\n")
    print("\n".join(L))
    return res


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--out-root", default=str(ROOT / "results" / "analysis" / "c2gaps"))
    p.add_argument("--R", type=float, action="append", help="override R in ms (repeatable)")
    a = p.parse_args()
    for r in a.runs:
        analyse(r, a.out_root, a.R)
