#!/usr/bin/env python3
"""m4a-aggregate.py <out.md> <run_dir>... — aggregate of the M4a step-4 runs (cell switch, probe at 200 Hz).

Rules: logbook.md 2026-12-14, S4-3, S4-4, S4-5, S4-6. Every table of the paper/thesis for this step comes from here.
Runs with instrument_valid=0 (validity.txt) are excluded and listed with the reason; runs with result flags stay.
Groups by T_HO (meta.txt `t_ho_ms=`). Verdicts:
  S4-4  every switch of every valid run: total and downlink interruption estimate within 0.9..1.1 x T_HO
        (the uplink window cannot be observed by an echo probe and is reported only; see the logbook amendment)
  S4-5  per run |error| <= 10% in every window; mean error over the runs of a T_HO within +-2% in each window
  S4-3  at least 5 valid runs per T_HO, in at least 2 boots
"""
import json
import re
import statistics as st
import sys
from pathlib import Path


def kv(path, key):
    m = re.search(rf"^{key}=(.*)$", Path(path).read_text(), re.M) if Path(path).exists() else None
    return m.group(1).strip() if m else ""


def main(out, runs):
    runs = [Path(r) for r in runs if (Path(r) / "validity.txt").exists()]
    valid, excluded = [], []
    for r in runs:
        v = (r / "validity.txt").read_text()
        if "instrument_valid=1" in v and (r / "analysis.json").exists():
            valid.append(r)
        else:
            excluded.append((r.name, kv(r / "validity.txt", "invalid_reasons") or "no analysis.json"))
    L = [f"# M4a step 4: cell switch, probe at 200 Hz ({len(valid)} valid runs of {len(runs)})", ""]
    if excluded:
        L += ["Excluded runs (instrument-invalid; not in any statistic):", ""] + [f"- {n}: {why}" for n, why in excluded] + [""]
    data = {}
    for r in valid:
        a = json.loads((r / "analysis.json").read_text())
        t_ho = int(float(kv(r / "meta.txt", "t_ho_ms")))
        boot = kv(r / "session.txt", "boot_id")[:8]
        data.setdefault(t_ho, []).append((r.name, boot, a, kv(r / "validity.txt", "result_flags")))
    verdicts = []
    for t_ho in sorted(data):
        rs = data[t_ho]
        boots = sorted({b for _, b, _, _ in rs})
        L += [f"## T_HO = {t_ho} ms ({len(rs)} runs, boots: {', '.join(boots)})", "",
              "| Run | boot | switch | total N / est (ms) | downlink N / est (ms) | uplink N (not observable) | gap between replies (ms) | window (ms) | tc add/point/del (ms) | flags |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        s44 = True
        for name, boot, a, flags in rs:
            for sw in a["switches"]:
                ok = sw["ok_total"] and sw["ok_down"]
                s44 &= ok
                L.append(f"| {name} | {boot} | {sw['from']}->{sw['to']} @ {sw['t_switch_s']:.1f} s | {sw['n_total']} / {sw['est_total_ms']:.1f} "
                         f"{'ok' if sw['ok_total'] else 'OUT'} | {sw['n_down']} / {sw['est_down_ms']:.1f} {'ok' if sw['ok_down'] else 'OUT'} | "
                         f"{sw['n_up']} | {sw['gap_ms']:.1f} | {sw['window_ms']:.2f} | {sw['add_ms']:.1f}/{sw['point_ms']:.1f}/{sw['del_ms']:.1f} | {flags or '-'} |")
        all_est = [sw["est_total_ms"] for _, _, a, _ in rs for sw in a["switches"]]
        L += ["", f"Total interruption estimate: min {min(all_est):.1f}, mean {st.mean(all_est):.1f}, max {max(all_est):.1f} ms "
                  f"(allowed {0.9 * t_ho:.0f} to {1.1 * t_ho:.0f} ms).", ""]
        L += ["| Run | window | R | RTT median (ms) | p99 (ms) | added (ms) | predicted (ms) | error |", "|---|---|---|---|---|---|---|---|"]
        s45_run = True
        nwin = len(rs[0][2]["steps"])
        errs = [[] for _ in range(nwin)]
        for name, _, a, _ in rs:
            for i, s in enumerate(a["steps"]):
                s45_run &= s["ok"]
                errs[i].append(s["err"])
                L.append(f"| {name} | {i + 1} (cell {s['cell']}) | {s['rate'] / 1e6:.0f} Mb/s | {s['median']:.3f} | {s['p99']:.3f} | "
                         f"{s['added']:.3f} | {s['expected']:.3f} | {100 * s['err']:+.1f}% {'ok' if s['ok'] else 'OUT'} |")
        means = [st.mean(e) for e in errs]
        s45_mean = all(abs(m) <= 0.02 for m in means)
        L += ["", "Mean error per window: " + "; ".join(f"window {i + 1}: {100 * m:+.2f}% (sd {100 * (st.stdev(e) if len(e) > 1 else 0):.2f})"
                                                       for i, (m, e) in enumerate(zip(means, errs))), ""]
        lost_out = sum(a["lost_outside"] for _, _, a, _ in rs)
        L += [f"Lost probes outside the switch windows, all runs: {lost_out}.", ""]
        s43 = len(rs) >= 5 and len(boots) >= 2
        verdicts.append(f"T_HO {t_ho} ms: S4-3 (>= 5 runs, >= 2 boots) {'PASS' if s43 else 'NOT MET'} ({len(rs)} runs, {len(boots)} boots); "
                        f"S4-4 interruption {'PASS' if s44 else 'FAIL'}; S4-5 per-run error {'PASS' if s45_run else 'FAIL'}, "
                        f"mean error within 2% {'PASS' if s45_mean else 'FAIL'}")
    L += ["## Verdicts", ""] + [f"- {v}" for v in verdicts] + [""]
    Path(out).write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
