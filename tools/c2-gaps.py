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


def analyse(run, out_root, r_override):
    run = Path(run)
    fmt, dirs, _ = load_directions(run)
    meta = (run / "meta.txt").read_text() if (run / "meta.txt").exists() else ""
    m = re.search(r"^mode=(\w+)", meta, re.M)
    modes = [m.group(1)] if m and m.group(1) in R_MS else list(R_MS)
    rs = {k: R_MS[k] for k in modes} if not r_override else {f"R{v:g}": v for v in r_override}
    cr = (run / "cell_run.txt").read_text() if (run / "cell_run.txt").exists() else ""
    m0 = re.search(r"t0_monotonic_ns=(\d+)", cr)
    t0 = int(m0.group(1)) if m0 else None
    sw = read_csv(run / "switch.csv") if (run / "switch.csv").exists() else []
    sig = read_csv(run / "signal.csv") if (run / "signal.csv").exists() else []

    res = {"run": run.name, "format": fmt, "R_ms": rs, "T_s_ms": list(TS_GRID), "directions": {}, "switches": []}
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
            wins = [(int(e["t_drop_on_ns"]) - WIN_S * 1e9, int(e["t_drop_on_ns"]) + WIN_S * 1e9) for e in sw]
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
    for i, e in enumerate(sw):
        t_sw, t_end = int(e["t_drop_on_ns"]), int(e["t_drop_off_ns"])
        lo, hi = t_sw - WIN_S * 1e9, t_sw + WIN_S * 1e9
        wms = float(e["window_ms"])
        rec = {"i": i + 1, "from": int(e["from"]), "to": int(e["to"]), "t_ho_ms": float(e["t_ho_s"]) * 1000,
               "t_s": (t_sw - t0) / 1e9 if t0 else None, "window_ms": wms, "D_ms": {}, "unterminated": {}, "c14b_ok": {}}
        for dname, arr in dirs.items():
            g = [x for x, t in gaps_of(arr) if lo <= t <= hi]
            after = [t for t, _, _ in arr if t_end <= t <= hi]
            unterminated = not after
            D = float("inf") if unterminated else (max(g) if g else float("nan"))
            rec["D_ms"][dname] = D
            rec["unterminated"][dname] = unterminated
            if wms > 0:
                # C-14b: [window_ms, window_ms + two send periods]; at 200 Hz that is + 10 ms (the pre-registered value)
                extra = 2 * res["directions"][dname]["gap_p50_ms"]
                rec["c14b_ok"][dname] = (not unterminated) and wms <= D <= wms + extra
                rec.setdefault("c14b_bound_ms", {})[dname] = [wms, wms + extra]
        Dany = max(rec["D_ms"].values())
        rec["D_any_ms"] = Dany
        rec["violation"] = {f"{rn}_Ts{ts:g}": Dany > r + ts for rn, r in rs.items() for ts in TS_GRID}
        if sig:
            before = [r for r in sig if int(r["actual_ns"]) <= t_sw]
            if before:
                rec["serving_dbm_at_switch"] = float(before[-1]["serving_dbm"])
        res["switches"].append(rec)
        rows.append(rec)
        L.append(f"switch {i + 1} cell {rec['from']}->{rec['to']} T_HO={rec['t_ho_ms']:.0f} ms window={wms:.2f} ms: "
                 + "; ".join(f"{dn} D={'>2000 (unterminated_gap)' if rec['unterminated'][dn] else format(rec['D_ms'][dn], '.2f')}"
                             + (f" resid={rec['D_ms'][dn] - wms:+.2f}" if wms > 0 and not rec['unterminated'][dn] else "")
                             + (f" C-14b {'ok' if rec['c14b_ok'][dn] else 'OUT'}" if dn in rec['c14b_ok'] else "")
                             for dn in rec["D_ms"])
                 + " | violations: " + ", ".join(k for k, v in rec["violation"].items() if v))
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
        f.write("i,from,to,t_ho_ms,t_s,window_ms," + ",".join(f"D_ms[{d}],unterminated[{d}]" for d in dn) + ",D_any_ms\n")
        for r in rows:
            f.write(f"{r['i']},{r['from']},{r['to']},{r['t_ho_ms']:g},{r['t_s']},{r['window_ms']},"
                    + ",".join(f"{r['D_ms'][d]},{int(r['unterminated'][d])}" for d in dn) + f",{r['D_any_ms']}\n")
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
