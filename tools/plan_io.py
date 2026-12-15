"""plan_io.py — reads a cell plan, v1 (`t_s,serving_cell`, steps 3/4/C) or v2 (`t_start_s,event,from_cell,to_cell,
interruption_ms,cause`, signal-triggered switch), and returns the list of events in the v2 form.

v1 is translated into HO events with interruption_ms = the T_HO given by the caller (the `--t-ho` of `cellctl run`);
a row with the same cell as the previous one is not an event. Comment lines start with '#'.
"""
import csv

V2_FIELDS = ("t_start_s", "event", "from_cell", "to_cell", "interruption_ms", "cause")


def _rows(path):
    with open(path) as f:
        return [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]


def read_plan(path, t_ho_ms=None):
    rows = _rows(path)
    if not rows:
        raise ValueError(f"empty plan {path}")
    if "serving_cell" in rows[0]:
        pr = sorted((float(r["t_s"]), int(r["serving_cell"])) for r in rows)
        if pr[0][0] != 0:
            raise ValueError("a v1 plan must start at t_s=0")
        if t_ho_ms is None:
            raise ValueError("a v1 plan needs the T_HO of the run")
        ev = [{"t_start_s": t, "event": "HO", "from_cell": a, "to_cell": b, "interruption_ms": float(t_ho_ms),
               "cause": "plan v1"} for (_, a), (t, b) in zip(pr, pr[1:]) if a != b]
        return {"version": 1, "initial_cell": pr[0][1], "events": ev}
    ev = []
    for r in rows:
        e = {"t_start_s": float(r["t_start_s"]), "event": r["event"], "from_cell": int(r["from_cell"]),
             "to_cell": int(r["to_cell"]), "interruption_ms": float(r["interruption_ms"]), "cause": r.get("cause", "")}
        if e["event"] not in ("HO", "RLF", "OUTAGE"):
            raise ValueError(f"unknown event {e['event']}")
        if e["event"] == "HO" and e["from_cell"] == e["to_cell"]:
            raise ValueError("an HO event must change the cell")
        ev.append(e)
    ev.sort(key=lambda e: e["t_start_s"])
    for a, b in zip(ev, ev[1:]):
        if b["t_start_s"] < a["t_start_s"] + a["interruption_ms"] / 1000:
            raise ValueError(f"events overlap at t = {b['t_start_s']} s")
    return {"version": 2, "initial_cell": ev[0]["from_cell"] if ev else None, "events": ev}


def write_plan_v2(path, events, header_lines=()):
    with open(path, "w") as f:
        for h in header_lines:
            f.write(f"# {h}\n")
        f.write(",".join(V2_FIELDS) + "\n")
        for e in events:
            f.write(f"{e['t_start_s']:.3f},{e['event']},{e['from_cell']},{e['to_cell']},{e['interruption_ms']:g},"
                    f"{e['cause'].replace(',', ';')}\n")
