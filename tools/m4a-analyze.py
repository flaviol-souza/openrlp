#!/usr/bin/env python3
"""m4a-analyze.py <run_dir> — analysis of one M4a step-4 run (cell switch, H0 with drop, probe at 200 Hz).

Rules: logbook.md 2026-12-14, "M4a step 4: acceptance rules (S4)". Numbers fixed there; nothing is tuned here.

Inputs in <run_dir>: probe.csv and probe.txt (c2probe client at 200 Hz), probe_ref.csv (reference at 100 Mb/s),
server_rx.csv (c2probe server --rx-log: seq,t_srv_rx_ns), switch.csv (cellctl switch log), cell_run.txt (t0 of the
controller), and the plan CSV (default tools/traces/plan_A_B_A_20_50.csv).
Outputs: analysis.txt and analysis.json (the steps list has the format of m3-analyze.py, so tools/m3-outliers.py
runs on it unchanged for the points outside the switch windows).

S4-4 interruption, per switch and per direction: downlink loss = probe not received by the server; uplink loss =
received by the server but the reply not received by the client. N = longest run of consecutive lost sequence numbers
among the probes sent within 1 s of the drop window; estimate = N / achieved send rate. Pass: 0.9*T_HO <= estimate <= 1.1*T_HO.
S4-5 RTT: windows [start + guard, end) with start = plan time + T_HO for the segments after a switch, guard 2 s;
added = median RTT - reference median; predicted = 196*8/(R - 645) + 196*8/(R - 525) (ms); pass |error| <= 10%.

Exit code: 0 all primary items pass; 1 some primary item or flag fails (result flags; the run is kept);
2 the run cannot be analyzed (instrument-invalid: missing/inconsistent inputs).
"""
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD_S = 2.0
TOL_ERR = 0.10                 # S4-5 per run
TOL_EST = 0.10                 # S4-4
FRAME_BYTES = 196
CTRL_BPS_DOWN, CTRL_BPS_UP = 645, 525
CELL_RATE = {1: 2_000_000, 2: 1_000_000}       # S4-1: A = 2 Mb/s, B = 1 Mb/s (both directions)
PROBE_RATE_HZ = 200.0
NEAR_S = 1.0                   # probes sent within 1 s of a drop window belong to that switch
OUTSIDE_S = 0.1                # lost probes farther than this from every drop window are "outside"


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def load_probe(path):
    rows = {}
    for r in csv.DictReader(open(path)):
        seq = int(r["seq"])
        rows[seq] = None if not r["t_recv_ns"] else tuple(int(r[k]) for k in ("t_send_ns", "t_srv_rx_ns", "t_recv_ns", "proc_ns"))
    return rows


def longest_run(seqs):
    best = cur = 0
    prev = None
    for s in sorted(seqs):
        cur = cur + 1 if prev is not None and s == prev + 1 else 1
        best = max(best, cur)
        prev = s
    return best


def predicted_ms(rate):
    return (FRAME_BYTES * 8 / (rate - CTRL_BPS_DOWN) + FRAME_BYTES * 8 / (rate - CTRL_BPS_UP)) * 1000


def main(run, plan_path):
    run = Path(run)
    invalid, flags, lines = [], [], []
    need = ["probe.csv", "probe.txt", "probe_ref.csv", "server_rx.csv", "switch.csv", "cell_run.txt"]
    missing = [f for f in need if not (run / f).exists()]
    if missing:
        print("INVALID: missing " + " ".join(missing))
        sys.exit(2)
    cr = (run / "cell_run.txt").read_text()
    t0 = int(re.search(r"t0_monotonic_ns=(\d+)", cr).group(1))
    m = re.search(r"ticks=(\d+) dt=([\d.]+)s", cr)
    trace_s = int(m.group(1)) * float(m.group(2))
    rate_got = float(re.search(r"achieved_rate=([\d.]+)Hz", (run / "probe.txt").read_text()).group(1))
    rows = load_probe(run / "probe.csv")
    n = len(rows)
    srv = {int(r["seq"]) for r in csv.DictReader(open(run / "server_rx.csv"))}
    sw = list(csv.DictReader(open(run / "switch.csv")))
    plan = [(float(r["t_s"]), int(r["serving_cell"])) for r in csv.DictReader(open(plan_path))]
    plan.sort()
    expected_sw = sum(1 for (_, a), (_, b) in zip(plan, plan[1:]) if a != b)
    if len(sw) != expected_sw:
        invalid.append(f"switch_events={len(sw)}_expected_{expected_sw}")

    # consistency of the server log: every reply the client got must be in the server log
    got = {s for s, v in rows.items() if v is not None}
    inconsistent = len(got - srv)
    if inconsistent:
        invalid.append(f"server_rx_log_incomplete({inconsistent})")
    dl_lost = {s for s in range(n) if s not in srv and rows.get(s) is None}
    ul_lost = {s for s in srv if rows.get(s) is None}

    # send time of every sequence number (lost ones have no timestamp): the client schedule is t0p + seq * period
    period_ns = int(1e9 / PROBE_RATE_HZ)
    t0p = int(st.median(v[0] - s * period_ns for s, v in rows.items() if v is not None))

    def send_ns(seq):
        return t0p + seq * period_ns

    ref = [(v[2] - v[0]) / 1e6 for v in load_probe(run / "probe_ref.csv").values() if v is not None]
    ref_med = st.median(ref)
    lines.append(f"probe: sent={n} received={len(got)} lost={n - len(got)} (downlink {len(dl_lost)}, uplink {len(ul_lost)}); "
                 f"achieved send rate {rate_got:.3f} Hz; reference (100 Mb/s) n={len(ref)} median={ref_med:.3f} ms")

    # ---- S4-4: interruption per switch and direction ----
    switches = []
    for ev in sw:
        on, off = int(ev["t_drop_on_ns"]), int(ev["t_drop_off_ns"])
        t_ho_ms = float(ev["t_ho_s"]) * 1000
        near = [s for s in range(n) if on - NEAR_S * 1e9 <= send_ns(s) <= off + NEAR_S * 1e9]
        rec = {"from": int(ev["from"]), "to": int(ev["to"]), "t_ho_ms": t_ho_ms, "t_switch_s": (on - t0) / 1e9,
               "window_ms": float(ev["window_ms"]), "add_ms": float(ev["add_ms"]), "point_ms": float(ev["point_ms"]),
               "del_ms": float(ev["del_ms"]), "late_ms": float(ev["late_ms"])}
        # An echo probe cannot observe the uplink window by itself: a probe lost in the downlink never produces a
        # reply, so the uplink drop only hits the (about 0-1) probes that passed the downlink just before the window.
        # "total" = consecutive probes lost at the client (downlink or uplink) is the interruption a C2 operator sees.
        for name, lost in (("down", dl_lost), ("up", ul_lost), ("total", dl_lost | ul_lost)):
            nn = longest_run([s for s in near if s in lost])
            est = nn * 1000 / rate_got
            rec[f"n_{name}"] = nn
            rec[f"est_{name}_ms"] = est
            rec[f"ok_{name}"] = 0.9 * t_ho_ms <= est <= 1.1 * t_ho_ms
        # gap between consecutive received replies across the switch
        recv_t = sorted(rows[s][2] for s in near if rows.get(s) is not None)
        rec["gap_ms"] = max(((b - a) / 1e6 for a, b in zip(recv_t, recv_t[1:])), default=0.0)
        switches.append(rec)
        lines.append(f"switch cell {rec['from']}->{rec['to']} at t={rec['t_switch_s']:.2f}s T_HO={t_ho_ms:.0f} ms: "
                     f"total N={rec['n_total']} est={rec['est_total_ms']:.1f} ms {'OK' if rec['ok_total'] else 'OUT'} | "
                     f"downlink N={rec['n_down']} est={rec['est_down_ms']:.1f} ms {'OK' if rec['ok_down'] else 'OUT'} | "
                     f"uplink (not observable by echo) N={rec['n_up']} | "
                     f"gap between replies {rec['gap_ms']:.1f} ms | effective window {rec['window_ms']:.2f} ms "
                     f"(tc: add {rec['add_ms']:.2f}, point {rec['point_ms']:.2f}, del {rec['del_ms']:.2f}, late {rec['late_ms']:.3f} ms)")
        if not (rec["ok_down"] and rec["ok_total"]):    # S4-4' (logbook 2026-12-14): total + downlink; the uplink is reported only
            flags.append(f"interruption_outside_10pct(t={rec['t_switch_s']:.0f}s)")
    windows_ns = [(int(e["t_drop_on_ns"]), int(e["t_drop_off_ns"])) for e in sw]
    outside = [s for s in (dl_lost | ul_lost)
               if not any(a - OUTSIDE_S * 1e9 <= send_ns(s) <= b + OUTSIDE_S * 1e9 for a, b in windows_ns)]
    if outside:
        flags.append(f"lost_probes_outside_switch({len(outside)})")
        lines.append(f"lost probes outside the switch windows: {len(outside)} (first seq {min(outside)})")

    # ---- S4-5: RTT in the windows after each switch ----
    t_ho_s = float(sw[0]["t_ho_s"]) if sw else 0.0
    segs = []
    for i, (t_start, cell) in enumerate(plan):
        t_end = plan[i + 1][0] if i + 1 < len(plan) else trace_s
        w_start = t_start + (t_ho_s if i > 0 else 0.0)        # the drop of the switch that opens the segment
        segs.append({"start": w_start, "end": t_end, "cell": cell, "rate": CELL_RATE[cell]})
    steps = []
    for sg in segs:
        pts = []
        for s, v in rows.items():
            if v is None:
                continue
            t = (v[0] - t0) / 1e9
            if sg["start"] + GUARD_S <= t < sg["end"]:
                pts.append((v[2] - v[0]) / 1e6)
        sel = [v for s, v in rows.items() if v is not None and sg["start"] + GUARD_S <= (v[0] - t0) / 1e9 < sg["end"]]
        med = st.median(pts)
        pred = predicted_ms(sg["rate"])
        added = med - ref_med
        err = (added - pred) / pred
        sg.update(n=len(pts), median=med, p99=pct(pts, 99), added=added, expected=pred, err=err, ok=abs(err) <= TOL_ERR,
                  median_up=st.median((v[1] - v[0]) / 1e6 for v in sel), median_down=st.median((v[2] - v[1] - v[3]) / 1e6 for v in sel))
        steps.append({"start": sg["start"], "end": sg["end"], "rate": sg["rate"], "eff_down": sg["rate"] - CTRL_BPS_DOWN,
                      "eff_up": sg["rate"] - CTRL_BPS_UP, "median": med, "p99": sg["p99"], "median_up": sg["median_up"],
                      "median_down": sg["median_down"], "n": sg["n"], "added": added, "expected": pred, "err": err, "ok": sg["ok"],
                      "cell": sg["cell"]})
        lines.append(f"window cell {sg['cell']} [{sg['start'] + GUARD_S:.1f}, {sg['end']:.0f}) s R={sg['rate'] / 1e6:.0f} Mb/s n={sg['n']} "
                     f"RTT median={med:.3f} p99={sg['p99']:.3f} ms | added={added:.3f} predicted={pred:.3f} ms error={100 * err:+.1f}% "
                     f"{'OK' if sg['ok'] else 'OUT OF TOLERANCE'}")
        if not sg["ok"]:
            flags.append(f"rtt_outside_10pct(cell{sg['cell']})")

    (run / "analysis.json").write_text(json.dumps({
        "t0_monotonic_ns": t0, "ref_median_ms": ref_med, "guard_s": GUARD_S, "tolerance": TOL_ERR,
        "steps": steps, "switches": switches, "achieved_rate_hz": rate_got, "lost_down": len(dl_lost),
        "lost_up": len(ul_lost), "lost_outside": len(outside), "flags": flags, "invalid": invalid}, indent=1))
    lines.append("flags: " + (" ".join(flags) if flags else "none") + " | invalid: " + (" ".join(invalid) if invalid else "none"))
    (run / "analysis.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(2 if invalid else (1 if flags else 0))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "tools" / "traces" / "plan_A_B_A_20_50.csv"))
