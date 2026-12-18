#!/usr/bin/env python3
"""Offline test for m4a-v2p-analyze.py with synthetic data of known answers (no testbed).

One clean run must PASS, including short windows that hold no control frame (the V2 flaw). Each injected fault must
make the verdict FAIL and name the right check.
"""
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from plan_io import read_plan  # noqa: E402
import cellctl  # noqa: E402

T0 = 1_000_000_000_000
SHIFT = 1_790_000_000_000_000_000
MS = 1_000_000
UE, GNB = "10.100.202.3", "10.100.202.2"
HDR = ["ue", "event", "from", "to", "t_ho_s", "interruption_ms", "start_lag_ms", "t_start_ns", "t_drop_on_ns",
       "t_drop_off_ns", "window_ms", "epoch_drop_on_ns", "epoch_drop_off_ns", "t_add_dl_ns", "t_add_ul_ns",
       "t_del_dl_ns", "t_del_ul_ns", "cause"]


def payload(typ, pdu=2):
    b = bytearray(14)
    b[4] = typ
    if typ == 6:
        b[13] = pdu
    return b.hex()


def build(faults=()):
    plan = cellctl.validate_events(read_plan(ROOT / "tools/traces/plan_v2p_synthetic.csv")["events"])
    ev = []
    for e in plan:
        start = T0 + int(e["t_start_s"] * 1e9) + int(1.2 * MS)
        add_dl = start + int(0.9 * MS)
        add_ul = add_dl + int(1.0 * MS)
        deadline = add_ul + int(e["interruption_ms"] * MS)
        del_dl = deadline + int(0.5 * MS)
        del_ul = del_dl + int(1.0 * MS)
        ev.append(dict(e, add_dl=add_dl, add_ul=add_ul, del_dl=del_dl, del_ul=del_ul, lag=1.2))
    if "lag" in faults:
        ev[2]["lag"] = 6.0
    if "short" in faults:
        ev.pop(0)
    # heartbeat schedule: gaps 1.0, 1.1, 1.2 s in turn, like the older captures (max 1.2 s)
    hb, t, k = [], T0 + 300 * MS, 0
    while t < T0 + 58_000 * MS:
        hb.append(t)
        t += (1000 + 100 * (k % 3)) * MS
        k += 1
    dl_rows, ul_rows = [], []        # (epoch_ns, src, rls type, kind)
    for t in hb:
        dl_rows.append((t + SHIFT, UE, 4))
        ul_rows.append((t + 10_000 + SHIFT, UE, 4))
        dl_rows.append((t + 30_000 + SHIFT, GNB, 5))
    for t in range(T0, T0 + 58_000 * MS, 5 * MS):                       # data PDUs, both directions
        dl_rows.append((t + SHIFT, GNB, 6))
        ul_rows.append((t + SHIFT, UE, 6))

    def window(i, a, b):
        return [r for r in range(len(hb)) if ev[i][a] <= hb[r] <= ev[i][b]]
    drop = {"dl": set(), "ul": set(), "ack": set()}
    if "lost_ul" in faults:
        drop["ul"].add(window(4, "add_ul", "del_ul")[0])                # long OUTAGE 1
    if "lost_ack" in faults:
        drop["ack"].add(window(5, "add_dl", "del_dl")[0])               # long OUTAGE 2
    if "no_ctl_long" in faults:
        for r in window(6, "add_dl", "del_ul"):                          # long OUTAGE 3
            drop["dl"].add(r)
            drop["ul"].add(r)
            drop["ack"].add(r)
    dl_out, ul_out = [], []
    hb_i = {t + SHIFT: r for r, t in enumerate(hb)}
    for t, src, ty in dl_rows:
        if ty == 4 and hb_i.get(t) in drop["dl"]:
            continue
        if ty == 5 and any(abs(t - 30_000 - (hb[r] + SHIFT)) < 1 for r in drop["ack"]):
            continue
        dl_out.append((t, src, ty))
    for t, src, ty in ul_rows:
        if ty == 4 and any(abs(t - 10_000 - (hb[r] + SHIFT)) < 1 for r in drop["ul"]):
            continue
        ul_out.append((t, src, ty))
    # one-way streams, 200 Hz, delay 1.2 ms
    streams = {"g2d": [], "d2g": []}
    for name, a_key, b_key in (("g2d", "add_dl", "del_dl"), ("d2g", "add_ul", "del_ul")):
        wins = [(x[a_key], x[b_key]) for x in ev]
        for ts in range(T0, T0 + 58_000 * MS, 5 * MS):
            if any(a <= ts < b - int(0.5 * MS) for a, b in wins):
                continue                                                  # dropped
            streams[name].append((ts, ts + int(1.2 * MS)))
        for n, (a, b) in enumerate(wins):                                 # legitimate edge messages
            lat = 1.5
            if name == "g2d" and "slow" in faults and n == 3:
                lat = 3.0
            streams[name].append((a - int(0.4 * MS), a - int(0.4 * MS) + int(lat * MS)))   # in flight at the start
            streams[name].append((b - int(0.3 * MS), b - int(0.3 * MS) + int(1.2 * MS)))   # entered after removal
    if "inside" in faults:
        a = ev[1]["add_ul"] + 50 * MS
        streams["d2g"].append((a, a + int(1.2 * MS)))
    return ev, dl_out, ul_out, streams


def write(base, built):
    ev, dl_out, ul_out, streams = built
    base.mkdir(parents=True, exist_ok=True)
    with open(base / "switch.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HDR)
        for e in ev:
            win = (e["del_ul"] - e["add_ul"]) / 1e6
            w.writerow([UE, e["event"], e["from_cell"], e["to_cell"], e["interruption_ms"] / 1000, e["interruption_ms"],
                        e["lag"], e["add_dl"] - MS, e["add_ul"], e["del_ul"], win, SHIFT + e["del_ul"] - int(win * 1e6),
                        SHIFT + e["del_ul"], e["add_dl"], e["add_ul"], e["del_dl"], e["del_ul"], e["cause"]])
    for name, rows in (("dl.tsv", dl_out), ("ul.tsv", ul_out)):
        with open(base / name, "w") as f:
            for t, src, ty in sorted(rows):
                f.write(f"{t / 1e9:.9f}\t{src}\t60\t{payload(ty)}\n")
    for name, rows in streams.items():
        with open(base / f"{name}_recv.csv", "w") as f:
            f.write("seq,t_send_ns,t_recv_ns\n")
            for n, (ts, tr) in enumerate(sorted(rows)):
                f.write(f"{n},{ts},{tr}\n")


def run(base):
    r = subprocess.run([sys.executable, str(ROOT / "tools/m4a-v2p-analyze.py"), str(base)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main():
    root = Path(os.environ.get("KIROCREW_SCRATCH") or tempfile.mkdtemp()) / "m4a_v2p_selftest"
    write(root / "clean", build())
    rc, out = run(root / "clean")
    assert rc == 0 and "V2' capture verdict: PASS" in out, out
    assert "control uplink: in=0 lost=0" in out, "a short window with no control frame must pass"
    print("PASS clean run passes, including short windows without a control frame")
    expect = {
        "lost_ul": "in=1 lost=1;",
        "lost_ack": "lost=1 (2000 ms",
        "inside": "delivered_inside_drop=1",
        "slow": "limit 2.21) FAIL",
        "no_ctl_long": "(2000 ms: at least 1 per direction) FAIL",
        "lag": "start_lag_ms p99",
        "short": "expected 8 events",
    }
    for fault, needle in expect.items():
        write(root / fault, build((fault,)))
        rc, out = run(root / fault)
        assert rc == 1 and "V2' capture verdict: FAIL" in out and needle in out, (fault, rc, out)
        print(f"PASS fault '{fault}' is detected")
    print("m4a-v2p-selftest OK (synthetic data, no testbed)")


if __name__ == "__main__":
    main()
