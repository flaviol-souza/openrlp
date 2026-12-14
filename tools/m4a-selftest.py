#!/usr/bin/env python3
"""m4a-selftest.py — checks tools/m4a-analyze.py on a SYNTHETIC run with a known truth (no testbed, no results/).

Builds a run directory in a temporary folder: probe at 200 Hz for 88 s, cells A (2 Mb/s) and B (1 Mb/s), two switches
(20 s and 50 s) with a drop of T_HO, per-direction loss generated from the drop window, and RTT from the M3 prediction.
Asserts: N per direction and per switch is within one probe of T_HO/5 ms; the RTT windows reproduce the prediction;
a run without the server log is invalid (exit 2); a shorter drop than T_HO is flagged (exit 1).
Run: python3 tools/m4a-selftest.py     (prints OK or fails with a message)
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SER = {1: 1568 / 1999355 * 1e3 + 1568 / 1999475 * 1e3, 2: 1568 / 999355 * 1e3 + 1568 / 999475 * 1e3}   # ms, round trip
REF_MS = 0.43
T0 = 1_000_000_000_000
PERIOD = 5_000_000


def build(d, t_ho_ms, drop_ms, with_server_log=True):
    d.mkdir(parents=True, exist_ok=True)
    t0p = T0 + 500_000_000
    n = 88 * 200
    sw = [(20.0021, 1, 2), (50.0013, 2, 1)]
    wins = [(T0 + int(t * 1e9), T0 + int(t * 1e9) + int(drop_ms * 1e6)) for t, _, _ in sw]
    probe, srv = ["seq,t_send_ns,t_srv_rx_ns,t_recv_ns,proc_ns"], ["seq,t_srv_rx_ns"]
    for s in range(n):
        ts = t0p + s * PERIOD
        trel = (ts - T0) / 1e9
        cell = 1 if trel < 20 else (2 if trel < 50 else 1)
        half = (REF_MS + SER[cell]) / 2
        dl_pass = ts + 100_000
        t_rx = ts + int(half * 1e6)
        ul_pass = t_rx + 10_000 + 100_000
        dl_lost = any(a <= dl_pass < b for a, b in wins)
        if not dl_lost:
            srv.append(f"{s},{t_rx}")
        ul_lost = (not dl_lost) and any(a <= ul_pass < b for a, b in wins)
        if dl_lost or ul_lost:
            probe.append(f"{s},,,,")
        else:
            probe.append(f"{s},{ts},{t_rx},{t_rx + 10_000 + int(half * 1e6)},10000")
    (d / "probe.csv").write_text("\n".join(probe) + "\n")
    if with_server_log:
        (d / "server_rx.csv").write_text("\n".join(srv) + "\n")
    (d / "probe.txt").write_text("SEND: duration=87.99s achieved_rate=200.000Hz deviation=0.00%\n")
    ref = ["seq,t_send_ns,t_srv_rx_ns,t_recv_ns,proc_ns"]
    for s in range(4000):
        ts = T0 - 30_000_000_000 + s * PERIOD
        ref.append(f"{s},{ts},{ts + 200_000},{ts + int(REF_MS * 1e6)},10000")
    (d / "probe_ref.csv").write_text("\n".join(ref) + "\n")
    (d / "cell_run.txt").write_text(f"CONTROLLER: ticks=800 dt=0.1s duration=79.90s | t0_monotonic_ns={T0}\n")
    rows = ["ue,from,to,t_ho_s,t_drop_on_ns,t_drop_off_ns,add_ms,point_ms,del_ms,late_ms,window_ms"]
    for (a, b), (_, f, t) in zip(wins, sw):
        rows.append(f"10.100.202.3,{f},{t},{t_ho_ms / 1000},{a},{b},2.0,3.9,2.4,0.001,{(b - a) / 1e6}")
    (d / "switch.csv").write_text("\n".join(rows) + "\n")


def run(d):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "m4a-analyze.py"), str(d)], capture_output=True, text=True)
    return r.returncode, r.stdout


def main():
    base = Path(os.environ.get("KIROCREW_SCRATCH") or tempfile.mkdtemp())
    d = base / "m4a_selftest_good"
    build(d, 100, 100)
    rc, out = run(d)
    assert rc == 0, f"good run: rc={rc}\n{out}"
    import json
    a = json.loads((d / "analysis.json").read_text())
    for sw in a["switches"]:
        assert abs(sw["n_down"] - 20) <= 1 and abs(sw["n_total"] - 20) <= 2 and sw["n_up"] <= 1, sw
    for st_ in a["steps"]:
        assert abs(st_["err"]) < 0.01, st_
    d2 = base / "m4a_selftest_short_drop"
    build(d2, 300, 150)                      # configured 300 ms, only 150 ms dropped: must be flagged
    rc, out = run(d2)
    assert rc == 1 and "interruption_outside_10pct" in out, f"short drop: rc={rc}\n{out}"
    d3 = base / "m4a_selftest_no_server_log"
    build(d3, 100, 100, with_server_log=False)
    rc, out = run(d3)
    assert rc == 2, f"no server log: rc={rc}\n{out}"
    print("m4a-selftest OK (synthetic data, no testbed)")


if __name__ == "__main__":
    main()
