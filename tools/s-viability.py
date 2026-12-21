#!/usr/bin/env python3
"""s-viability.py — offline viability check of claim S (logbook 2026-12-21). MODEL output, no testbed.

  s-viability.py DIR     DIR holds seed<N>/plan_v2.csv and seed<N>/summary.json from `signal-model.py compile`
Prints one row per seed (handovers, distinct cells, minimum time between events, ping-pong, duration) and the
stop-rule verdict fixed before the run: STOP if the median handover count is below 4, or if any seed has two
events closer than 0.5 s. More than 9 distinct cells is reported, not a stop.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_io import read_plan  # noqa: E402

MIN_MEDIAN_HO, MIN_GAP_S, MAX_CELLS = 4, 0.5, 9


def main(d):
    rows = []
    for sd in sorted(Path(d).glob("seed*"), key=lambda p: int(p.name[4:]) if p.name[4:].isdigit() else 1e9):
        if not sd.is_dir():
            continue
        summ = json.loads((sd / "summary.json").read_text())
        ev = read_plan(str(sd / "plan_v2.csv"))["events"]
        ho = [e for e in ev if e["event"] == "HO"]
        cells = {e["from_cell"] for e in ev} | {e["to_cell"] for e in ev}
        gaps = [b["t_start_s"] - a["t_start_s"] for a, b in zip(ev, ev[1:])]
        rows.append((summ["seed"], len(ho), len(ev) - len(ho), len(cells), min(gaps) if gaps else None,
                     summ["ping_pong"], summ["duration_s"]))
    print("seed  HO  other  cells  min_gap_s  ping_pong  duration_s")
    for s, h, o, c, g, pp, dur in rows:
        print(f"{s:>4} {h:>3} {o:>6} {c:>6} {('%.2f' % g) if g is not None else '-':>10} {pp:>10} {dur:>11.1f}")
    med = statistics.median(r[1] for r in rows)
    close = [r[0] for r in rows if r[4] is not None and r[4] < MIN_GAP_S]
    many = [r[0] for r in rows if r[3] > MAX_CELLS]
    print(f"median HO = {med}  (stop if < {MIN_MEDIAN_HO})")
    print(f"seeds with events closer than {MIN_GAP_S} s: {close or 'none'}  (stop if any)")
    print(f"seeds with more than {MAX_CELLS} distinct cells: {many or 'none'}  (recorded, not a stop)")
    stop = med < MIN_MEDIAN_HO or bool(close)
    print("VERDICT:", "STOP (option A)" if stop else "GO (claim S continues to its pre-registration)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
