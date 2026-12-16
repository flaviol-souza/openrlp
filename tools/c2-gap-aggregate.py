#!/usr/bin/env python3
"""c2-gap-aggregate.py <out.md> <run_dir>... — step C aggregate (logbook 2026-12-15, C-3b, C-9 to C-12, C-14b).

Valid runs only (validity.txt instrument_valid=1); excluded runs listed with the reason, and the number of runs
invalidated by radio-link failure or re-registration is reported. Reads results/analysis/c2gaps/<run>/gaps.json
(made by tools/c2-gaps.py; computed here if missing). Groups by condition (meta t_ho_ms), mode (meta mode) and boot.
  Primary (C-9): per condition x mode x T_s, k/n violating switches (D > R + T_s, any direction), two-sided 95%
  Clopper-Pearson interval, pooled; descriptive cells, no multiple-comparison correction; next to the C-3b prediction.
  C-10: per-run proportions; if max - min >= 0.5 the cell is reported per run and NOT pooled.
  C-14b: instrument validation in the 100 and 300 ms conditions, both directions.
  C-11: per direction, by switch direction, by boot, residual D - window_ms, latency per message (separate table).
"""
import json
import os
import re
import statistics as st
import sys
from importlib import util
from pathlib import Path

from scipy.stats import beta

ROOT = Path(__file__).resolve().parent.parent
TS_GRID = (0, 100, 300, 1000)
R_MS = {"stick": 40.0, "waypoints": 1000.0}
# C-3b, fixed before any run: expected k/40 per (mode, T_HO) and T_s
PRED = {("stick", 0): (0, 0, 0, 0), ("stick", 100): (40, 0, 0, 0), ("stick", 300): (40, 40, 0, 0),
        ("waypoints", 0): (0, 0, 0, 0), ("waypoints", 100): (0, 0, 0, 0), ("waypoints", 300): (0, 0, 0, 0)}
DIVERGENCE = 0.5


def cp(k, n, conf=0.95):
    a = 1 - conf
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def kv(path, key):
    p = Path(path)
    m = re.search(rf"^{key}=(.*)$", p.read_text(), re.M) if p.exists() else None
    return m.group(1).strip() if m else ""


OUT_ROOT = Path(os.environ.get("C2GAPS_ROOT", ROOT / "results" / "analysis" / "c2gaps"))   # selftest: a scratch dir


def gaps_json(run):
    j = OUT_ROOT / run.name / "gaps.json"
    if not j.exists():
        spec = util.spec_from_file_location("c2gaps", ROOT / "tools" / "c2-gaps.py")
        mod = util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.analyse(run, OUT_ROOT, None)
    return json.loads(j.read_text())


def main(out, runs):
    runs = [Path(r) for r in runs if (Path(r) / "validity.txt").exists()]
    valid, excluded = [], []
    for r in runs:
        v = (r / "validity.txt").read_text()
        (valid if "instrument_valid=1" in v else excluded).append(r)
    L = [f"# Step C: C2 interruption during a cell switch ({len(valid)} valid runs of {len(runs)})", "",
         "Metric 2 (interruption, D > R + T_s, worst case: a message sent at the start of the outage). "
         "Metric 1 (latency per message) is in its own table at the end. Signal levels are MODELLED.", ""]
    if excluded:
        reasons = {r.name: kv(r / "validity.txt", "invalid_reasons") for r in excluded}
        n_rlf = sum(1 for x in reasons.values() if "radio_link_failure" in x or "re_registration" in x or "new_pdu_session" in x)
        L += ["Excluded runs (not in any statistic):", ""] + [f"- {n}: {x}" for n, x in reasons.items()]
        L += ["", f"Runs invalidated by radio-link failure or re-registration: {n_rlf} (could be effects of the switch).", ""]
    data = {}
    for r in valid:
        g = gaps_json(r)
        key = (kv(r / "meta.txt", "mode"), int(float(kv(r / "meta.txt", "t_ho_ms"))))
        data.setdefault(key, []).append((r.name, kv(r / "session.txt", "boot_id")[:8], g, kv(r / "validity.txt", "result_flags")))

    L += ["## Primary (C-9): violating switches k/n, two-sided 95% Clopper-Pearson, prediction (C-3b)", "",
          "| Mode | T_HO | T_s | k/n | proportion | 95% CI | predicted k/40 | per-run k/8 | pooled |", "|---|---|---|---|---|---|---|---|---|"]
    for (mode, tho) in sorted(data):
        rs = data[(mode, tho)]
        for j, ts in enumerate(TS_GRID):
            key = f"{mode}_Ts{ts:g}"
            per = [sum(1 for s in g["switches"] if s["violation"].get(key)) for _, _, g, _ in rs]
            nper = [len(g["switches"]) for _, _, g, _ in rs]
            k, n = sum(per), sum(nper)
            props = [a / b for a, b in zip(per, nper) if b]
            pooled = (max(props) - min(props)) < DIVERGENCE if props else False
            lo, hi = cp(k, n) if n else (float("nan"), float("nan"))
            L.append(f"| {mode}{' (no video)' if mode == 'stick' else ''} | {tho} ms | {ts} ms | {k}/{n} | {k / n if n else float('nan'):.3f} | "
                     f"[{lo:.3f}, {hi:.3f}] | {PRED.get((mode, tho), ('?',) * 4)[j]}/40 | {' '.join(f'{a}/{b}' for a, b in zip(per, nper))} | "
                     f"{'yes' if pooled else 'NO: report per run (C-10)'} |")
    L += ["", "## Event types (B3/B4)", "", "| Mode | T_HO | Event | Switches | C-14b outside | Unassigned flight-level violations |", "|---|---|---|---|---|---|"]
    for (mode, tho), rs in sorted(data.items()):
        by_type = {}
        for _, _, g, _ in rs:
            for s in g["switches"]:
                by_type.setdefault(s.get("event", "HO"), []).append(s)
        un = sum(len(g.get("unassigned_violations", [])) for _, _, g, _ in rs)
        for event, sws in sorted(by_type.items()):
            outside = sum(1 for s in sws for ok in s.get("c14b_ok", {}).values() if not ok)
            L.append(f"| {mode} | {tho} ms | {event} | {len(sws)} | {outside} | {un} |")
    L += ["", "## Planned versus measured (B4)", "", "| Mode | T_HO | R/T_s | comparable events | agreement | excluded uncertain |", "|---|---|---|---|---|---|"]
    for (mode, tho), rs in sorted(data.items()):
        for ts in TS_GRID:
            key = f"{mode}_Ts{ts:g}"
            pairs = [(s["predicted"].get(key), bool(s["violation"].get(key))) for _, _, g, _ in rs for s in g["switches"]]
            comp = [(p, m) for p, m in pairs if p != "uncertain"]
            agree = sum((p == "violate") == m for p, m in comp)
            L.append(f"| {mode} | {tho} ms | T_s={ts} ms | {len(comp)} | {agree}/{len(comp)} | {len(pairs)-len(comp)} |")
    L += ["", "Events within the pre-registered ±10 ms resolution band are excluded from concordance and listed separately.", ""]

    L += ["## Instrument validation (C-14b): D in [window_ms, window_ms + 2 periods], every switch, both directions", ""]
    out_c14 = []
    n_c14 = 0
    for (mode, tho), rs in sorted(data.items()):
        if tho == 0:
            continue
        for name, _, g, _ in rs:
            for s in g["switches"]:
                for dn, ok in s.get("c14b_ok", {}).items():
                    n_c14 += 1
                    if not ok:
                        out_c14.append(f"- {name} switch {s['i']} {dn}: D={s['D_ms'][dn]} window={s['window_ms']:.2f} bound={s['c14b_bound_ms'][dn]}")
    L += [f"Checked {n_c14} switch-directions; outside: {len(out_c14)} -> "
          + ("**instrument validated**" if not out_c14 and n_c14 else "**instrument NOT validated**"), ""] + out_c14 + [""]

    L += ["## Secondary (C-11), no verdict", "", "| Mode | T_HO | residual D - window_ms per direction (median / max, ms) | "
          "D_any by switch direction A->B / B->A (median, ms) | D_any by boot (median, ms) | unterminated | warm-up loss runs |",
          "|---|---|---|---|---|---|---|"]
    for (mode, tho), rs in sorted(data.items()):
        sws = [(b, s) for _, b, g, _ in rs for s in g["switches"]]
        res_txt = []
        for dn in rs[0][2]["directions"]:
            rr = [s["D_ms"][dn] - s["window_ms"] for _, s in sws if not s["unterminated"][dn]]
            res_txt.append(f"{dn}: {st.median(rr):.2f} / {max(rr):.2f}" if rr else f"{dn}: -")
        ab = [s["D_any_ms"] for _, s in sws if s["from"] == 1 and s["D_any_ms"] != float("inf")]
        ba = [s["D_any_ms"] for _, s in sws if s["from"] == 2 and s["D_any_ms"] != float("inf")]
        boots = sorted({b for b, _ in sws})
        bt = "; ".join(f"{b}: {st.median([s['D_any_ms'] for bb, s in sws if bb == b and s['D_any_ms'] != float('inf')]):.2f}" for b in boots)
        unt = sum(1 for _, s in sws if any(s["unterminated"].values()))
        wl = sum(1 for _, _, g, _ in rs if g.get("warmup_lost"))
        L.append(f"| {mode} | {tho} ms | {'; '.join(res_txt)} | {st.median(ab) if ab else float('nan'):.2f} / {st.median(ba) if ba else float('nan'):.2f} | {bt} | {unt} | {wl} |")

    L += ["", "## Metric 1: one-way latency per message outside the switch windows (median over runs of p50 / p99, ms)", "",
          "| Mode | T_HO | direction | p50 | p99 |", "|---|---|---|---|---|"]
    for (mode, tho), rs in sorted(data.items()):
        for dn in rs[0][2]["directions"]:
            l50 = [g["directions"][dn].get("latency_outside_switch_windows_ms", {}).get("p50") for _, _, g, _ in rs]
            l99 = [g["directions"][dn].get("latency_outside_switch_windows_ms", {}).get("p99") for _, _, g, _ in rs]
            l50 = [x for x in l50 if x is not None]
            l99 = [x for x in l99 if x is not None]
            if l50:
                L.append(f"| {mode} | {tho} ms | {dn} | {st.median(l50):.3f} | {st.median(l99):.3f} |")
    sig = [g["signal"] for rs in data.values() for _, _, g, _ in rs if g.get("signal")]
    if sig:
        mins = [s["min_serving_dbm_at_switch"] for s in sig if s["min_serving_dbm_at_switch"] is not None]
        L += ["", f"MODELLED signal: alert ticks (threshold -100 dBm) in all runs: {sum(s['alert_ticks'] for s in sig)}; "
                  f"lowest serving level at any switch: {min(mins):.2f} dBm (model output, C-6/C-6b)."]
    Path(out).write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
