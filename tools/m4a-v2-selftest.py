#!/usr/bin/env python3
"""Offline test for m4a-v2-analyze.py: five typed events, control during drops, no data during drops."""
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def frame(src, typ, pdu=2):
    b = bytearray(14)
    b[4] = typ
    if typ == 6:
        b[13] = pdu
    return b.hex()


def main():
    base = Path(os.environ.get("KIROCREW_SCRATCH") or tempfile.mkdtemp()) / "m4a_v2_selftest"
    base.mkdir(parents=True, exist_ok=True)
    t0 = 1_000_000_000
    events = [("HO", 1, 2, 100), ("OUTAGE", 2, 2, 300), ("RLF", 2, 1, 1000),
              ("RLF", 1, 1, 1000), ("HO", 1, 2, 100)]
    with open(base / "switch.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["ue", "event", "from", "to", "t_ho_s", "t_drop_on_ns", "t_drop_off_ns", "window_ms", "start_lag_ms", "epoch_drop_on_ns", "epoch_drop_off_ns", "cause"])
        for i, (kind, fr, to, ms) in enumerate(events):
            on = t0 + (i * 2 + 1) * 1_000_000_000
            off = on + ms * 1_000_000
            w.writerow(["10.0.0.2", kind, fr, to, ms / 1000, on, off, ms, 1.0, on, off, "selftest"])
    for name, src in (("dl.tsv", "10.100.202.1"), ("ul.tsv", "10.0.0.2")):
        with open(base / name, "w") as f:
            for i, (kind, fr, to, ms) in enumerate(events):
                on = t0 + (i * 2 + 1) * 1_000_000_000
                off = on + ms * 1_000_000
                f.write(f"{(on - 100_000_000) / 1e9}\t{src}\t14\t{frame(src, 6)}\n")
                f.write(f"{(on + ms * 1_000_000 / 2) / 1e9}\t{src}\t14\t{frame(src, 4 if name == 'ul.tsv' else 5)}\n")
                f.write(f"{(off + 100_000_000) / 1e9}\t{src}\t14\t{frame(src, 6)}\n")
    r = subprocess.run([sys.executable, str(ROOT / "tools/m4a-v2-analyze.py"), str(base)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "types=HO,OUTAGE,RLF" in r.stdout
    print("m4a-v2-selftest OK (synthetic data, no testbed)")


if __name__ == "__main__":
    main()
