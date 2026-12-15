#!/usr/bin/env python3
"""signal-plan.py — MODELLED signal and cell plan for step C (logbook 2026-12-15, C-6 and C-6b). No measurement.

Model [H]: cell A at x = 0, cell B at x = L (default 1000 m); drone altitude 120 m; level
P(d) = P1 - 10 n log10(d / 1 m), P1 = -24 dBm, n = 2.2, d = 3-D distance; switch when the target cell exceeds the
serving cell by H = 3 dB. Synthetic trajectory (NOT the PX4 position in Gazebo): hover at x = L/2 - 100 m, then a
triangle between L/2 - 100 and L/2 + 100 m at 20 m/s, starting at t = 10 - (100 + delta)/20 s, so that the switches
fall at t = 10, 20, ..., 80 s (delta = offset from the midpoint where the 3 dB margin is reached).

  plan  --out-plan PLAN.csv --out-signal SIGNAL.csv [--duration 90] [--dt 0.1]
        PLAN.csv: t_s,serving_cell (cellctl --plan); SIGNAL.csv: t_s,x_m,cell1_dbm,cell2_dbm (cellctl --signal)
  curve  level of the serving cell at the switch point for several inter-site distances (C-6b table) and the
         distance at which it reaches -100 dBm
Prints delta, the switch times and the serving/target levels at the switches.
"""
import argparse
import math

H_M, N_EXP, P1, HYST = 120.0, 2.2, -24.0, 3.0
SPEED, HALF_SPAN = 20.0, 100.0


def level(x, xi):
    return P1 - 10 * N_EXP * math.log10(math.hypot(H_M, x - xi))


def delta_for(L):
    lo, hi = 0.0, L / 2
    for _ in range(100):
        m = (lo + hi) / 2
        if level(L / 2 + m, L) - level(L / 2 + m, 0.0) >= HYST:
            hi = m
        else:
            lo = m
    return hi


def position(t, L, delta):
    """Hover at L/2 - 100 until t_start, then a triangle L/2 -100 <-> L/2 + 100 at SPEED."""
    x_lo = L / 2 - HALF_SPAN
    t_start = 10.0 - (HALF_SPAN + delta) / SPEED
    if t < t_start:
        return x_lo
    s = (t - t_start) * SPEED % (4 * HALF_SPAN)          # one period = 400 m of path
    return x_lo + (s if s <= 2 * HALF_SPAN else 4 * HALF_SPAN - s)


def plan(a):
    L = a.distance
    d = delta_for(L)
    n = int(round(a.duration / a.dt))
    serving, sw, rows = 1, [], []
    for k in range(n + 1):
        t = k * a.dt
        x = position(t, L, d)
        lv = (level(x, 0.0), level(x, L))
        # the switch instant is computed exactly from the trajectory (crossing of L/2 +- delta), not from the grid
        rows.append((round(t, 3), x, lv))
    # exact crossing times: first at 10 s, then every 2*HALF_SPAN/SPEED = 10 s while inside the trace
    t_sw = [10.0 + i * (2 * HALF_SPAN / SPEED) for i in range(100)]
    t_sw = [t for t in t_sw if t <= a.duration - a.last_margin]
    for t in t_sw:
        x = position(t, L, d)
        tgt = 2 if serving == 1 else 1
        sv, tv = (level(x, 0.0), level(x, L)) if serving == 1 else (level(x, L), level(x, 0.0))
        assert tv - sv >= HYST - 1e-6, (t, sv, tv)
        sw.append((t, serving, tgt, sv, tv))
        serving = tgt
    with open(a.out_plan, "w") as f:
        f.write("t_s,serving_cell\n0,1\n")
        for t, _, tgt, _, _ in sw:
            f.write(f"{t:.3f},{tgt}\n")
    with open(a.out_signal, "w") as f:
        f.write("t_s,x_m,cell1_dbm,cell2_dbm\n")
        for t, x, lv in rows:
            f.write(f"{t:.3f},{x:.3f},{lv[0]:.3f},{lv[1]:.3f}\n")
    print(f"MODEL (no measurement): L={L:.0f} m altitude={H_M:.0f} m n={N_EXP} P1={P1} dBm hysteresis={HYST} dB "
          f"delta={d:.2f} m t_start={10.0 - (HALF_SPAN + d) / SPEED:.3f} s")
    for t, frm, tgt, sv, tv in sw:
        print(f"switch t={t:.3f}s cell {frm}->{tgt}: serving {sv:.2f} dBm, target {tv:.2f} dBm")
    allv = [v for _, _, lv in rows for v in lv]
    print(f"switches={len(sw)} A->B={sum(1 for s in sw if s[1] == 1)} B->A={sum(1 for s in sw if s[1] == 2)} "
          f"lowest serving level at a switch {min(s[3] for s in sw):.2f} dBm")


def curve(a):
    print("L_km,delta_m,serving_dbm_at_switch")
    for L in (250, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000, 10000):
        d = delta_for(L)
        print(f"{L / 1000:g},{d:.1f},{level(L / 2 + d, 0.0):.2f}")
    lo, hi = 1000.0, 20000.0
    for _ in range(100):
        m = (lo + hi) / 2
        if level(m / 2 + delta_for(m), 0.0) > a.threshold:
            lo = m
        else:
            hi = m
    print(f"level reaches {a.threshold:g} dBm at L = {hi / 1000:.2f} km")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan")
    pl.add_argument("--distance", type=float, default=1000.0)
    pl.add_argument("--duration", type=float, default=90.0)
    pl.add_argument("--dt", type=float, default=0.1)
    pl.add_argument("--last-margin", type=float, default=5.0, help="no switch later than duration - this (s)")
    pl.add_argument("--out-plan", required=True)
    pl.add_argument("--out-signal", required=True)
    cu = sub.add_parser("curve")
    cu.add_argument("--threshold", type=float, default=-100.0)
    a = p.parse_args()
    plan(a) if a.cmd == "plan" else curve(a)
