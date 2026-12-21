#!/usr/bin/env python3
"""signal-model.py — offline compiler of the signal-triggered cell switch (spec docs/specs/spec-disparo-por-sinal.md).

  compile  --model M.yaml --seed N --out DIR    -> DIR/plan_v2.csv, DIR/signal_v2.csv, DIR/summary.json
  selftest                                      -> V0 cases 1-3, antenna check, reproducibility, R1 (phase 1)

The plan is the prediction, event by event, known before the testbed runs. All parameters come from the YAML, each
with its provenance (docs/3gpp-check.md); the model is a MODEL: geometry, propagation and shadowing are not measured.
Phase 1: A3 handovers only (no RLF/OUTAGE yet: spec 3.5 is phase 4).
"""
import argparse
import hashlib
import json
import math
import sys
from importlib import util
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_io  # noqa: E402
import signal_model_lib as sm  # noqa: E402

VERSION = "signal-model.py phase-1 2026-12-15"
ROOT = Path(__file__).resolve().parent.parent
R_MS = {"stick": 40.0, "waypoints": 1000.0}
TS_GRID = (0, 100, 300, 1000)
C14B_BAND_MS = 10.0
STATE = {0: "normal", 1: "ttt", 2: "decision", 3: "interruption"}


def load(path):
    b = Path(path).read_bytes()
    return yaml.safe_load(b), hashlib.sha256(b).hexdigest()


def summarize(cfg, res, seed):
    ev = res["events"]
    t = res["t"]
    hours = (t[-1] - t[0]) / 3600.0
    mts = float(sm.val(cfg["metrics"]["ping_pong_mts_ms"])) / 1000.0
    pp = 0
    for a, b in zip(ev, ev[1:]):        # return to the previous cell within MTS (TR 36.777 Table A.2.1-1)
        if b["to_cell"] == a["from_cell"] and b["t_start_s"] - a["t_start_s"] < mts:
            pp += 1
    pred = {}
    pred_d_ms = float(sm.val(cfg["handover"]["interruption_ms"])) + 7.0
    for mode, r in R_MS.items():
        for ts in TS_GRID:
            limit = r + ts
            margin = 10.0
            if pred_d_ms > limit + margin:
                cls = "violate"
            elif pred_d_ms < limit - margin:
                cls = "no_violation"
            else:
                cls = "uncertain"
            pred[f"{mode}_Ts{ts}"] = {"predicted_D_ms": pred_d_ms, "limit_ms": limit,
                                       "classification": cls, "events": sum(cls == "violate" for _ in ev),
                                       "per_flight_hour": (sum(cls == "violate" for _ in ev) / hours if hours else None)}
    dist = float(sm.val(cfg["trajectory"]["speed_mps"])) * (t[-1] - t[0]) / 1000.0
    return {"seed": seed, "duration_s": float(t[-1] - t[0]), "distance_km": dist,
            "events_by_type": {k: sum(1 for e in ev if e["event"] == k) for k in ("HO", "RLF", "OUTAGE")},
            "ping_pong": pp, "ho_per_km": len(ev) / dist if dist else None,
            "no_data_time_s": sum(e["interruption_ms"] for e in ev) / 1000.0,
            "eval_period_s": res["eval_period_s"], "measurement_interval_s": res["measurement_interval_s"],
            "filter_k": res["filter_k"], "filter_alpha": res["filter_alpha"], "rsrp_error_db": res["rsrp_error_db"],
            "ttt_ms": float(sm.val(cfg["a3"]["ttt_ms"])), "t_decision_ms": float(sm.val(cfg["handover"]["t_decision_ms"])),
            "handover_interruption_ms": float(sm.val(cfg["handover"]["interruption_ms"])),
            "handover_interruption_variants_ms": [float(sm.val(x)) for x in cfg["handover"].get("interruption_variants_ms", [])],
            "effective_ttt_ms": math.ceil(float(sm.val(cfg["a3"]["ttt_ms"])) / (res["eval_period_s"] * 1000) - 1e-9)
            * res["eval_period_s"] * 1000,
            "los_links": int(sum(res["los"])), "links": len(res["los"]),
            "predicted_violations": pred,
            "note": "predicted D = interruption_ms + 7 ms; violate if D > R + T_s + 10 ms, no_violation if D < R + T_s - 10 ms, else uncertain (C-14b band); MODEL output"}


def write_outputs(cfg, res, seed, yaml_sha, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    nc = len(res["cells"])
    sig = out / "signal_v2.csv"
    with open(sig, "w") as f:
        f.write("t_s,serving_cell,serving_sinr_db,state," + ",".join(f"cell{c}_rsrp_dbm" for c in range(1, nc + 1))
                + "," + ",".join(f"cell{c}_filtered_dbm" for c in range(1, nc + 1)) + "\n")
        for i, ti in enumerate(res["t"]):
            s = res["serving"][i]
            f.write(f"{ti:.3f},{s},{res['sinr'][s - 1, i]:.3f},{STATE[int(res['state'][i])]},"
                    + ",".join(f"{v:.3f}" for v in res["rsrp"][:, i]) + ","
                    + ",".join("" if np.isnan(v) else f"{v:.3f}" for v in res["filtered"][:, i]) + "\n")
    sig_sha = hashlib.sha256(sig.read_bytes()).hexdigest()
    plan_io.write_plan_v2(out / "plan_v2.csv", res["events"],
                          [f"compiler={VERSION}", f"yaml_sha256={yaml_sha}", f"seed={seed}", f"signal_sha256={sig_sha}",
                           f"initial_cell={res['serving'][0]}", "MODEL output: the signal is modelled, not measured"])
    summ = summarize(cfg, res, seed)
    summ.update(yaml_sha256=yaml_sha, signal_sha256=sig_sha, compiler=VERSION)
    (out / "summary.json").write_text(json.dumps(summ, indent=1))
    return summ


# ---------------------------------------------------------------- selftest (V0 1-3, R1) ---------------------------
def stepc_cfg(ttt_ms=0):
    """The step-C geometry as a phase-1 model: 2 cells, log-distance, omni, no shadowing, no filter (k = 0)."""
    sp = util.spec_from_file_location("sp", ROOT / "tools" / "signal-plan.py")
    m = util.module_from_spec(sp)
    sp.loader.exec_module(m)
    d = m.delta_for(1000.0)
    return {
        "duration_s": 90, "initial_cell": 1,
        "layout": {"type": "points", "sites_xy_m": [[0, 0], [1000, 0]], "bs_height_m": 0.0},
        "antenna": {"type": "omni", "gain_dbi": 0},
        "trajectory": {"type": "triangle", "height_m": 120, "speed_mps": 20, "x_lo_m": 400, "x_hi_m": 600,
                       "t_start_s": 10 - (100 + d) / 20},
        "propagation": {"model": "loglog", "p1_dbm": -24.0, "exponent": 2.2},
        "radio": {"p_re_dbm": 0.0, "noise_dbm_per_re": -300.0},
        "shadowing": {"type": "none"},
        "measurement": {"interval_ms": 10, "l1_period_ms": 10, "filter_k": 0, "rsrp_error_db": 0},
        "a3": {"hysteresis_db": 3.0, "offset_db": 0.0, "ttt_ms": ttt_ms},
        "handover": {"t_decision_ms": 0, "interruption_ms": 100},
        "metrics": {"ping_pong_mts_ms": 1000},
    }, m


def selftest():
    ok = True

    def check(name, cond, info=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'PASS' if cond else 'FAIL'}  {name}  {info}")

    # V0-1: no filter, TTT 0 -> switch at the first evaluation after the 3 dB crossing (10, 20, ..., 80 s)
    cfg, sp = stepc_cfg(0)
    r = sm.compile_flight(cfg, 1)
    ts = [e["t_start_s"] for e in r["events"]]
    exp = [10.0 * k for k in range(1, 9)]
    check("V0-1 eight switches, alternating, within one 10 ms evaluation after the analytic instant",
          len(ts) == 8 and all(0 <= a - b <= 0.010 + 1e-9 for a, b in zip(ts, exp))
          and [e["to_cell"] for e in r["events"]] == [2, 1] * 4, f"{[round(x, 3) for x in ts]}")
    lv = []
    for e in r["events"]:
        i = int(round(e["t_start_s"] / 0.010))
        lv.append(r["rsrp"][e["from_cell"] - 1, i])
    check("V0-1 serving level at the switch within 0.1 dB of signal-plan.py (-85.03 dBm)",
          all(abs(v - (-85.03)) < 0.1 for v in lv), f"{[round(v, 2) for v in lv]}")
    # V0-2: TTT 160 ms on a 10 ms grid -> every switch exactly 160 ms later
    cfg2, _ = stepc_cfg(160)
    r2 = sm.compile_flight(cfg2, 1)
    ts2 = [e["t_start_s"] for e in r2["events"]]
    check("V0-2 TTT 160 ms delays every switch by exactly ceil(160/10)*10 = 160 ms",
          len(ts2) == 8 and all(abs((a - b) - 0.160) < 1e-6 for a, b in zip(ts2, ts)), f"{[round(x, 3) for x in ts2]}")
    # V0-2b: same with X = 200 ms: effective TTT = ceil(160/200)*200 = 200 ms after the first 200 ms evaluation
    cfg2b, _ = stepc_cfg(160)
    cfg2b["measurement"]["l1_period_ms"] = 200
    r2b = sm.compile_flight(cfg2b, 1)
    ts1b = sm.compile_flight({**cfg2b, "a3": {**cfg2b["a3"], "ttt_ms": 0}}, 1)["events"]
    d2b = [a["t_start_s"] - b["t_start_s"] for a, b in zip(r2b["events"], ts1b)]
    check("V0-2b with X = 200 ms the effective TTT is 200 ms", len(d2b) == 8 and all(abs(x - 0.2) < 1e-6 for x in d2b),
          f"{[round(x, 3) for x in d2b]}")
    # V0-3: A3-1 holds for (600 - 582.46) * 2 / 20 = 1.754 s; TTT 2560 ms -> no switch
    cfg3, _ = stepc_cfg(2560)
    r3 = sm.compile_flight(cfg3, 1)
    check("V0-3 TTT 2560 ms longer than the 1.754 s during which A3-1 holds: no switch", len(r3["events"]) == 0,
          f"{len(r3['events'])} events")
    cfg3b, _ = stepc_cfg(1280)
    check("V0-3b TTT 1280 ms (< 1.754 s): eight switches", len(sm.compile_flight(cfg3b, 1)["events"]) == 8)
    # V0-6: no overlap in any case above
    for name, rr in (("V0-1", r), ("V0-2", r2), ("V0-2b", r2b)):
        e = rr["events"]
        check(f"V0-6 no overlapping events ({name})",
              all(b["t_start_s"] >= a["t_start_s"] + a["interruption_ms"] / 1000 for a, b in zip(e, e[1:])))
    # antenna: boresight gain of TR 38.901 element (8 dBi) + 8-element array (10 log10 8 = 9.03 dB)
    an = {"antenna": {"type": "tr38901", "theta_3db_deg": 65, "phi_3db_deg": 65, "sla_v_db": 30, "a_max_db": 30,
                      "g_e_max_dbi": 8, "n_vertical": 8, "spacing_lambda": 0.8, "theta_etilt_deg": 100}}
    cell = {"x": 0.0, "y": 0.0, "h": 25.0, "azimuth_deg": 0.0}
    d = 1000.0
    ux, uy = np.array([d]), np.array([0.0])
    uh = np.array([25.0 - d * math.tan(math.radians(10))])           # 10 degrees below the horizon: theta = 100
    g = float(sm.antenna_gain_db(an, cell, ux, uy, uh)[0])
    a_v = -12 * (10 / 65) ** 2                       # element (not tilted) seen 10 degrees below its boresight
    g_exp = 8 + a_v + 10 * math.log10(8)             # + full array gain at the electrical tilt
    check("antenna gain at the electrical tilt (theta = 100, phi = 0) = 8 - 0.28 + 10 log10(8) = 16.75 dBi",
          abs(g - g_exp) < 0.01, f"{g:.2f}")
    gb = float(sm.antenna_gain_db(an, cell, np.array([-d]), uy, uh)[0])
    check("antenna back lobe (phi = 180): element pattern capped at A_max = 30 dB, so 8 - 30 + 9.03 = -12.97 dBi",
          abs(gb - (8 - 30 + 10 * math.log10(8))) < 0.01, f"{gb:.2f}")
    # Co-located sectors share the station's large-scale link: with omni antennas their RSRP must match exactly.
    sec_cfg, _ = stepc_cfg(0)
    sec_cfg["layout"]["sector_azimuths_deg"] = [0, 180]
    sec_r = sm.compile_flight(sec_cfg, 1)
    check("co-located omni sectors share station RSRP", np.array_equal(sec_r["rsrp"][0], sec_r["rsrp"][1]))
    check("co-located omni sectors share LOS state", sec_r["los"][0] == sec_r["los"][1])
    # Seeded RSRP measurement error reproducibility
    a1 = sm.compile_flight(cfg, 7)["rsrp"]
    a2 = sm.compile_flight(cfg, 7)["rsrp"]
    check("reproducibility (same seed, same model)", np.array_equal(a1, a2))
    cfg_noise, _ = stepc_cfg(0)
    cfg_noise["measurement"]["rsrp_error_db"] = 1.22
    n1 = sm.compile_flight(cfg_noise, 7)["filtered"]
    n2 = sm.compile_flight(cfg_noise, 7)["filtered"]
    n3 = sm.compile_flight(cfg_noise, 8)["filtered"]
    check("flight-seeded RSRP error reproducible, and different seeds differ", np.array_equal(n1, n2) and not np.array_equal(n1, n3))
    # R1: the step-C plan read as v1 gives the same 8 events (instants and cells)
    p = plan_io.read_plan(ROOT / "tools" / "traces" / "plan_stepC.csv", t_ho_ms=100)
    check("R1 plan_stepC.csv read as v1: 8 HO events at 10, 20, ..., 80 s, cells 1->2->1...",
          [round(e["t_start_s"], 3) for e in p["events"]] == exp and [e["to_cell"] for e in p["events"]] == [2, 1] * 4)
    print("selftest", "OK" if ok else "FAILED")
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compile")
    c.add_argument("--model", required=True)
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--out", required=True)
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(0 if selftest() else 1)
    cfg, sha = load(a.model)
    res = sm.compile_flight(cfg, a.seed)
    s = write_outputs(cfg, res, a.seed, sha, a.out)
    print(json.dumps({k: s[k] for k in ("events_by_type", "ping_pong", "ho_per_km", "distance_km", "effective_ttt_ms",
                                         "los_links", "links")}))
