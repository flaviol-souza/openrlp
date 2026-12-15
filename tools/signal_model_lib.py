"""signal_model_lib.py — radio model of the signal-triggered cell switch (spec docs/specs/spec-disparo-por-sinal.md,
phase 1: geometry, propagation, shadowing, antenna, RSRP/SINR, layer-3 filter, event A3 with time to trigger).

Every number comes from the YAML of the run (tools/signal-models/*.yaml), each with a `provenance` field: a 3GPP
document and clause (checked in docs/3gpp-check.md) or [H] for a modelling assumption. Nothing is hard-coded here
except the formulas, whose clauses are cited next to them. Units: metres, seconds, dB/dBm, GHz for fc.
"""
import hashlib
import math

import numpy as np

C_LIGHT = 299_792_458.0


def val(p):
    """Value of a YAML parameter written as {value: ..., provenance: ...} (or a bare value in tests)."""
    return p["value"] if isinstance(p, dict) and "value" in p else p


# ---------------------------------------------------------------- geometry ----------------------------------------
def build_cells(cfg):
    """List of cells (one per sector): dict(id, site, x, y, h, azimuth_deg or None for omni)."""
    lay = cfg["layout"]
    kind = val(lay["type"])
    h_bs = float(val(lay["bs_height_m"]))
    if kind == "line":
        n, isd = int(val(lay["n_sites"])), float(val(lay["isd_m"]))
        sites = [(i * isd, 0.0) for i in range(n)]
    elif kind == "points":
        sites = [tuple(map(float, p)) for p in val(lay["sites_xy_m"])]
    else:
        raise ValueError(f"layout type {kind}")
    az = val(lay.get("sector_azimuths_deg", {"value": None}))
    cells = []
    for s, (x, y) in enumerate(sites):
        for a in (az if az else [None]):
            cells.append({"id": len(cells) + 1, "site": s + 1, "x": x, "y": y, "h": h_bs, "azimuth_deg": a})
    return cells


def trajectory(cfg, t):
    """UE position (x, y, h) at times t (array). Straight line (TR 36.777 A.2.2) or the step-C triangle."""
    tr = cfg["trajectory"]
    kind = val(tr["type"])
    h = float(val(tr["height_m"]))
    v = float(val(tr["speed_mps"]))
    if kind == "straight":
        x0, y0 = map(float, val(tr["start_xy_m"]))
        if "lateral_offset_m" in tr:
            y0 = float(val(tr["lateral_offset_m"]))
        hd = math.radians(float(val(tr["heading_deg"])))
        s = v * t
        return x0 + s * math.cos(hd), y0 + s * math.sin(hd), np.full_like(t, h), s
    if kind == "triangle":          # step C: hover at x_lo until t_start, then x_lo <-> x_hi at speed v (y fixed)
        x_lo, x_hi = float(val(tr["x_lo_m"])), float(val(tr["x_hi_m"]))
        t0 = float(val(tr["t_start_s"]))
        span = x_hi - x_lo
        s = np.clip(t - t0, 0, None) * v
        ph = s % (2 * span)
        x = x_lo + np.where(ph <= span, ph, 2 * span - ph)
        return x, np.full_like(t, float(val(tr.get("y_m", 0.0)))), np.full_like(t, h), s
    raise ValueError(f"trajectory type {kind}")


# ---------------------------------------------------------------- antenna -----------------------------------------
def antenna_gain_db(cfg, cell, ux, uy, uh):
    """BS antenna gain towards the UE (dB). omni: constant. tr38901: element pattern TR 38.901 Table 7.3-1 with a
    vertical array of M elements and tilt weights TR 38.901 eq. 7.3-1 (TR 36.777 Table A.1-1: M = 8, 0.8 lambda)."""
    an = cfg["antenna"]
    if val(an["type"]) == "omni":
        return np.full_like(ux, float(val(an.get("gain_dbi", 0.0))))
    dx, dy, dz = ux - cell["x"], uy - cell["y"], uh - cell["h"]
    d2 = np.hypot(dx, dy)
    theta = np.degrees(np.arctan2(d2, dz))                      # zenith angle, 0 = up, 90 = horizon
    phi = np.degrees(np.arctan2(dy, dx)) - cell["azimuth_deg"]
    phi = (phi + 180.0) % 360.0 - 180.0
    th3, ph3 = float(val(an["theta_3db_deg"])), float(val(an["phi_3db_deg"]))
    sla, amax = float(val(an["sla_v_db"])), float(val(an["a_max_db"]))
    a_v = -np.minimum(12 * ((theta - 90.0) / th3) ** 2, sla)
    a_h = -np.minimum(12 * (phi / ph3) ** 2, amax)
    a = -np.minimum(-(a_v + a_h), amax)
    g_e = float(val(an["g_e_max_dbi"]))
    m = int(val(an["n_vertical"]))
    dv = float(val(an["spacing_lambda"]))                       # d_V / lambda
    tilt = math.radians(float(val(an["theta_etilt_deg"])))
    k = np.arange(m)
    w = np.exp(-1j * 2 * np.pi * k * dv * math.cos(tilt)) / math.sqrt(m)
    v = np.exp(1j * 2 * np.pi * np.outer(np.cos(np.radians(theta)), k) * dv)   # element phases towards the UE
    af = np.abs(v @ w) ** 2
    return g_e + a + 10 * np.log10(np.maximum(af, 1e-12))


# ---------------------------------------------------------------- propagation -------------------------------------
def p_los(cfg, d2d, h):
    """LOS probability, TR 36.777 Table B-1 (aerial heights only)."""
    sc = val(cfg["propagation"]["model"])
    if sc == "uma_av":
        if h > 100:
            return 1.0
        if not 22.5 < h <= 100:
            raise ValueError("UMa-AV LOS formula of Table B-1 covers 22.5 < h <= 100 m (above 100 m: 100%)")
        p1, d1 = 4300 * math.log10(h) - 3800, max(460 * math.log10(h) - 700, 18)
    elif sc == "rma_av":
        if h > 40:
            return 1.0
        if not 10 < h <= 40:
            raise ValueError("RMa-AV LOS formula of Table B-1 covers 10 < h <= 40 m")
        p1, d1 = max(15021 * math.log10(h) - 16053, 1000), max(1350.8 * math.log10(h) - 1602, 18)
    else:
        return 1.0
    if d2d <= d1:
        return 1.0
    return d1 / d2d + math.exp(-d2d / p1) * (1 - d1 / d2d)


def pathloss_db(cfg, d3d, h, los):
    """Pathloss, TR 36.777 Table B-2 (uma_av, rma_av) or the step-C log-distance model (loglog)."""
    pr = cfg["propagation"]
    sc = val(pr["model"])
    if sc == "loglog":
        return -float(val(pr["p1_dbm"])) + 10 * float(val(pr["exponent"])) * np.log10(d3d)
    fc = float(val(cfg["radio"]["fc_ghz"]))
    if sc == "uma_av":
        if los:
            return 28.0 + 22 * np.log10(d3d) + 20 * math.log10(fc)
        return -17.5 + (46 - 7 * math.log10(h)) * np.log10(d3d) + 20 * math.log10(40 * math.pi * fc / 3)
    if sc == "rma_av":
        pl_los = max(23.9 - 1.8 * math.log10(h), 20) * np.log10(d3d) + 20 * math.log10(40 * math.pi * fc / 3)
        if los:
            return pl_los
        return np.maximum(pl_los, -12 + (35 - 5.3 * math.log10(h)) * np.log10(d3d) + 20 * math.log10(40 * math.pi * fc / 3))
    raise ValueError(f"propagation model {sc}")


def sigma_sf_db(cfg, h, los):
    """Shadow-fading standard deviation, TR 36.777 Table B-3."""
    sc = val(cfg["propagation"]["model"])
    if sc == "uma_av":
        return 4.64 * math.exp(-0.0066 * h) if los else 6.0
    if sc == "rma_av":
        return 4.2 * math.exp(-0.0046 * h) if los else 6.0
    return 0.0


def shadowing(cfg, s, sigma, rng, los):
    """Shadow fading along the path s (m) for one link. redraw: a new draw every `step_m` (TR 36.777 A.2.4);
    ar1: exponential autocorrelation (TR 38.901 7.4.4) with d_cor (Table 7.5-6, terrestrial value: [H] for aerial)."""
    sh = cfg["shadowing"]
    kind = val(sh["type"])
    if kind == "none" or sigma == 0:
        return np.zeros_like(s)
    if kind == "redraw":
        blk = np.floor(s / float(val(sh["step_m"]))).astype(int)
        draws = rng.normal(0.0, sigma, int(blk.max()) + 1)
        return draws[blk]
    if kind == "ar1":
        dcor = float(val(sh["dcor_los_m" if los else "dcor_nlos_m"]))
        out = np.empty_like(s)
        out[0] = rng.normal(0.0, sigma)
        ds = np.diff(s)
        eps = rng.normal(0.0, 1.0, len(ds))
        for i, (d, e) in enumerate(zip(ds, eps)):
            rho = math.exp(-d / dcor)
            out[i + 1] = rho * out[i] + math.sqrt(1 - rho * rho) * sigma * e
        return out
    raise ValueError(f"shadowing type {kind}")


# ---------------------------------------------------------------- RSRP, SINR, filter, A3 ----------------------------
def received(cfg, cells, t, rng):
    """RSRP/SINR per sector and sample. LOS and shadowing are sampled once per BS site, then shared by co-located
    sectors; sectors differ only through their antenna pattern. This follows the BS-UT link interpretation of
    TR 38.901 7.5 Step 4 and 7.6.3.1 (large-scale/spatially consistent parameters), with the site-level sharing
    explicit as a modelling rule because the text does not state a co-sector sentence."""
    ux, uy, uh, s = trajectory(cfg, t)
    rad = cfg["radio"]
    p_re = float(val(rad["p_re_dbm"]))
    rsrp = np.empty((len(cells), len(t)))
    los_flags, site_values = [], {}
    for site in sorted({c["site"] for c in cells}):
        c0 = next(c for c in cells if c["site"] == site)
        d2 = np.hypot(ux - c0["x"], uy - c0["y"])
        d3 = np.sqrt(d2 ** 2 + (uh - c0["h"]) ** 2)
        h = float(uh[0])
        los = bool(rng.random() < p_los(cfg, float(d2[0]), h))
        sf = shadowing(cfg, s, sigma_sf_db(cfg, h, los), rng, los)
        base = p_re - pathloss_db(cfg, d3, h, los) + sf
        site_values[site] = (los, base)
    for i, c in enumerate(cells):
        los, base = site_values[c["site"]]
        los_flags.append(los)
        rsrp[i] = base + antenna_gain_db(cfg, c, ux, uy, uh)
    noise = float(val(rad["noise_dbm_per_re"]))
    load = float(val(rad.get("load_factor", {"value": 1.0})))
    lin = 10 ** (rsrp / 10)
    interference = load * (lin.sum(axis=0)[None, :] - lin)
    sinr = 10 * np.log10(lin / (interference + 10 ** (noise / 10)))
    return rsrp, sinr, los_flags, (ux, uy, uh)


def compile_flight(cfg, seed):
    """Runs the model and the A3 rule; returns dict with the planned events, the per-sample series and a summary."""
    rng = np.random.default_rng(seed)
    cells = build_cells(cfg)
    me = cfg["measurement"]
    dt = float(val(me["interval_ms"])) / 1000.0              # L1 sample period
    X = float(val(me["l1_period_ms"])) / 1000.0              # L1 measurement period = L3 filter sample period
    dur = float(val(cfg["duration_s"]))
    n = int(round(dur / dt)) + 1
    t = np.arange(n) * dt
    rsrp, sinr, los, _ = received(cfg, cells, t, rng)
    per = int(round(X / dt))
    k = int(val(me["filter_k"]))
    a = 1.0 / 2 ** (k / 4.0)                                  # TS 38.331 5.5.3.2; k = 0 -> a = 1, no filtering
    err = float(val(me["rsrp_error_db"]))
    a3 = cfg["a3"]
    hys, off = float(val(a3["hysteresis_db"])), float(val(a3["offset_db"]))
    ttt = float(val(a3["ttt_ms"])) / 1000.0
    t_dec = float(val(cfg["handover"]["t_decision_ms"])) / 1000.0
    t_ho = float(val(cfg["handover"]["interruption_ms"])) / 1000.0
    serving = int(val(cfg.get("initial_cell", {"value": 0}))) or int(np.argmax(rsrp[:, 0])) + 1
    F = None
    ttt_start = {}
    pending = None             # (t_exec, target)
    busy_until = -1.0
    events, state = [], np.zeros(n, dtype=int)   # state: 0 normal, 1 TTT running, 2 decision pending, 3 interruption
    serv_series = np.zeros(n, dtype=int)
    filt = np.full((len(cells), n), np.nan)
    eval_idx = list(range(per - 1, n, per))
    j = 0
    for i in range(n):
        ti = t[i]
        if pending and ti >= pending[0] - 1e-12 and ti >= busy_until:
            t_exec, tgt, cause = pending
            events.append({"t_start_s": t_exec, "event": "HO", "from_cell": serving, "to_cell": tgt,
                           "interruption_ms": t_ho * 1000, "cause": cause})
            serving, pending, busy_until, ttt_start = tgt, None, t_exec + t_ho, {}
        if j < len(eval_idx) and i == eval_idx[j]:
            j += 1
            m_l1 = 10 * np.log10(np.mean(10 ** (rsrp[:, i - per + 1: i + 1] / 10), axis=1))  # linear average over X
            if err:
                m_l1 = m_l1 + rng.normal(0.0, err, len(cells))
            F = m_l1 if F is None else (1 - a) * F + a * m_l1                                   # dB domain
            filt[:, i] = F
            if ti >= busy_until:                      # no evaluation during an interruption (spec 3.4)
                mp = F[serving - 1]
                if pending:                           # A3-2 for the target: the report is withdrawn [H]
                    tgt = pending[1]
                    if F[tgt - 1] + hys < mp + off:
                        pending = None
                ready = []
                for c in range(1, len(cells) + 1):
                    if c == serving:
                        continue
                    if F[c - 1] - hys > mp + off:     # A3-1, TS 38.331 5.5.4.4, Ofn = Ocn = Ofp = Ocp = 0
                        ttt_start.setdefault(c, ti)
                        if ti - ttt_start[c] >= ttt - 1e-9:
                            ready.append(c)
                    else:
                        ttt_start.pop(c, None)        # entry not met at this evaluation: TTT restarts (5.5.4.1)
                if ready and not pending:
                    tgt = max(ready, key=lambda c: F[c - 1])
                    cause = f"A3 c{tgt}>c{serving} {F[tgt - 1] - mp:+.1f}dB ttt={ttt * 1000:g}ms"
                    pending = (ti + t_dec, tgt, cause)
                    ttt_start = {}
                    if t_dec == 0:                    # report and execution at the same instant
                        events.append({"t_start_s": ti, "event": "HO", "from_cell": serving, "to_cell": tgt,
                                       "interruption_ms": t_ho * 1000, "cause": cause})
                        serving, pending, busy_until = tgt, None, ti + t_ho
        if ti < busy_until:
            state[i] = 3
        elif pending:
            state[i] = 2
        elif ttt_start:
            state[i] = 1
        serv_series[i] = serving
    return {"t": t, "cells": cells, "rsrp": rsrp, "sinr": sinr, "filtered": filt, "serving": serv_series,
            "state": state, "los": los, "events": events, "eval_period_s": X, "measurement_interval_s": dt,
            "filter_alpha": a, "filter_k": k, "rsrp_error_db": err}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()
