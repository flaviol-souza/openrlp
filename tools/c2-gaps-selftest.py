#!/usr/bin/env python3
"""c2-gaps-selftest.py — checks tools/c2-gaps.py and tools/c2-gap-aggregate.py on SYNTHETIC runs with a known answer.

No testbed and nothing under results/: everything goes to $KIROCREW_SCRATCH (or a temp dir). The numbers mean nothing
for the testbed. Builds the 6 combinations of step C (stick/waypoints x T_HO 0/100/300 ms), 5 runs x 8 switches, two
one-way streams at 200 Hz with a fixed one-way delay; in each switch the effective drop in each direction starts up
to 2 ms before t_drop_on and ends up to 2 ms before t_drop_off (as the tc calls do), with window_ms = T_HO + 2.2 ms and
one tail switch per T_HO at T_HO + 11.2 ms. Asserts:
  - C-14b passes in every switch-direction of the 100 and 300 ms conditions (instrument validated);
  - the primary table equals the C-3b prediction in every cell;
  - Clopper-Pearson 0/40 upper limit = 0.0881 and 40/40 lower limit = 0.9119;
  - a run with a never-ending drop gives `unterminated_gap` and a violation for every R + T_s;
  - T_HO = 0 gives D = one period (5 ms).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERIOD = 5_000_000
LAT = 300_000
T0 = 10_000_000_000_000


def build(d, mode, tho, boot, tail=False, never_end=False):
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.txt").write_text(f"mode={mode}\nt_ho_ms={tho}\n")
    (d / "session.txt").write_text(f"boot_id={boot}\n")
    (d / "validity.txt").write_text("instrument_valid=1\ninvalid_reasons=\nresult_flags=\n")
    (d / "cell_run.txt").write_text(f"CONTROLLER: ticks=900 dt=0.1s | t0_monotonic_ns={T0}\n")
    sw, drops = ["ue,event,from,to,t_ho_s,t_drop_on_ns,t_drop_off_ns,window_ms"], {"g2d": [], "d2g": []}
    event_types = ("HO", "OUTAGE", "RLF")
    for i in range(8):
        t_on = T0 + (10 + 10 * i) * 1_000_000_000 + 1_234_567
        extra = 11.2 if (tail and i == 3) else 2.2
        wms = 0.0 if tho == 0 else tho + extra
        t_off = t_on + int(wms * 1e6)
        if never_end and i == 7:
            t_off = t_on + int((tho + 2.2) * 1e6)
        sw.append(f"10.100.202.3,{event_types[i % 3]},{1 if i % 2 == 0 else 2},{2 if i % 2 == 0 else 1},{tho / 1000},{t_on},{t_off},{wms}")
        if tho:
            drops["g2d"].append((t_on - 2_000_000, t_off - 1_000_000))       # downlink filter: first call, first delete
            drops["d2g"].append((t_on - 1_000_000, t_off))                   # uplink filter: second call, second delete
    (d / "switch.csv").write_text("\n".join(sw) + "\n")
    n = 98 * 200
    for k in ("g2d", "d2g"):
        tx, rx = ["seq,t_send_ns"], ["seq,t_send_ns,t_recv_ns"]
        phase = 0 if k == "g2d" else 2_500_000
        for s in range(n):
            ts = T0 - 2_000_000_000 + phase + s * PERIOD
            tx.append(f"{s},{ts}")
            if not (never_end and i == 7 and ts >= drops["g2d"][-1][1]) and not any(a <= ts + 100_000 < b for a, b in drops[k]):
                rx.append(f"{s},{ts},{ts + LAT}")
        (d / f"{k}_send.csv").write_text("\n".join(tx) + "\n")
        (d / f"{k}_recv.csv").write_text("\n".join(rx) + "\n")


def main():
    base = Path(os.environ.get("KIROCREW_SCRATCH") or tempfile.mkdtemp()) / "c2gaps_selftest"
    runs = []
    for mode in ("stick", "waypoints"):
        for tho in (0, 100, 300):
            for r in range(5):
                d = base / "runs" / f"syn_{mode}_t{tho}_{r}"
                build(d, mode, tho, "boot1" if r < 3 else "boot2", tail=(r == 0))
                runs.append(str(d))
    env = dict(os.environ, C2GAPS_ROOT=str(base / "analysis"))
    for r in runs:
        subprocess.run([sys.executable, str(ROOT / "tools" / "c2-gaps.py"), r, "--out-root", str(base / "analysis")],
                       check=True, capture_output=True)
    agg = base / "aggregate.md"
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "c2-gap-aggregate.py"), str(agg), *runs],
                         check=True, capture_output=True, text=True, env=env).stdout
    assert "**instrument validated**" in out and "HO" in out and "OUTAGE" in out and "RLF" in out, "event-type aggregate missing or instrument failed"
    primary_text = out.split("## Event types", 1)[0]
    rows = [l for l in primary_text.splitlines() if l.startswith("| stick") or l.startswith("| waypoints")]
    prim = [l for l in rows if "/40 |" in l]
    assert len(prim) == 24, len(prim)
    for l in prim:
        c = [x.strip() for x in l.split("|")]
        assert c[4].split("/")[0] == c[7].split("/")[0], f"prediction mismatch: {l}"
    import importlib.util as u
    sp = u.spec_from_file_location("agg", ROOT / "tools" / "c2-gap-aggregate.py")
    m = u.module_from_spec(sp)
    sp.loader.exec_module(m)
    assert abs(m.cp(0, 40)[1] - 0.0881) < 5e-4 and abs(m.cp(40, 40)[0] - 0.9119) < 5e-4, (m.cp(0, 40), m.cp(40, 40))
    # never-ending drop: censored, violation everywhere
    d = base / "runs" / "syn_unterminated"
    build(d, "waypoints", 300, "boot1", never_end=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "c2-gaps.py"), str(d), "--out-root", str(base / "analysis")],
                   check=True, capture_output=True)
    g = json.loads((base / "analysis" / "syn_unterminated" / "gaps.json").read_text())
    last = g["switches"][-1]
    assert any(last["unterminated"].values()) and all(last["violation"].values()), last
    # T_HO = 0: D = one period
    g0 = json.loads((base / "analysis" / "syn_stick_t0_1" / "gaps.json").read_text())
    assert all(abs(s["D_any_ms"] - 5.0) < 0.01 for s in g0["switches"]), [s["D_any_ms"] for s in g0["switches"]]
    print(f"c2-gaps selftest OK (synthetic data, no testbed); aggregate in {agg}")


if __name__ == "__main__":
    main()
