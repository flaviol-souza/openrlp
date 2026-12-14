#!/usr/bin/env python3
"""m4a-step3-analyze.py <run_dir> — evidence of the M4a step-3 functional check (cell switch, H0 with drop).

Inputs in <run_dir>: switch.csv (cellctl switch log, wall-clock columns epoch_drop_on_ns / epoch_drop_off_ns),
dl.tsv (capture on the gNB ran interface, egress = downlink after the queue) and ul.tsv (capture on ifb0, egress =
uplink after the queue); columns: epoch, ip.src, frame.len, udp.payload (hex), as written by tshark.
RLS frame classes (UERANSIM, see tools/cellctl.py): control = type 4, 5, 7, or type 6 with pduType 1 (RRC);
data = type 6 with another pduType. Counts per direction in three windows: 3 s before the drop, the drop window
itself, and 3 s after. Expected: control > 0 in the drop window in BOTH directions; data == 0 in the drop window;
data > 0 before and after (otherwise "zero" proves nothing).
Exit code 0 if all of that holds, 1 otherwise.
"""
import csv
import sys
from pathlib import Path

PAD = 3.0


def classify(payload_hex):
    b = bytes.fromhex(payload_hex.replace(":", ""))
    if len(b) < 14:
        return None
    t = b[4]
    if t in (4, 5, 7):
        return "control"
    if t == 6:
        return "control" if b[13] == 1 else "data"
    return None


def load(path, with_src=False):
    rows = []
    for line in open(path):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 4 and p[3]:
            c = classify(p[3])
            if c:
                rows.append((float(p[0]), c, p[1]) if with_src else (float(p[0]), c))
    return rows


def main(run):
    run = Path(run)
    sw = list(csv.DictReader(open(run / "switch.csv")))[0]
    on, off = int(sw["epoch_drop_on_ns"]) / 1e9, int(sw["epoch_drop_off_ns"]) / 1e9
    wins = {"before": (on - PAD, on), "during": (on, off), "after": (off, off + PAD)}
    ok = True
    print(f"drop window {off - on:.4f} s (T_HO configured {sw['t_ho_s']} s), window_ms={sw['window_ms']} "
          f"add_ms={sw['add_ms']} point_ms={sw['point_ms']} del_ms={sw['del_ms']} late_ms={sw['late_ms']}")
    for name, f in (("downlink (gNB ran egress)", "dl.tsv"), ("uplink (ifb0 egress)", "ul.tsv")):
        # tcpdump on the gNB ran interface also sees the UE's uplink frames on ingress, BEFORE the ifb0 queue (and
        # before the drop). Downlink = frames NOT sent by the UE; uplink (ifb0 egress) = frames sent by the UE.
        ue = sw["ue"]
        rows = [(t, c) for t, c, src in load(run / f, with_src=True) if (src != ue) == (f == "dl.tsv")]
        cnt = {w: {"control": 0, "data": 0} for w in wins}
        for t, c in rows:
            for w, (a, b) in wins.items():
                if a <= t < b:
                    cnt[w][c] += 1
        print(f"{name}: " + "; ".join(f"{w}: control={cnt[w]['control']} data={cnt[w]['data']}" for w in wins))
        good = cnt["during"]["control"] > 0 and cnt["during"]["data"] == 0 \
            and cnt["before"]["data"] > 0 and cnt["after"]["data"] > 0
        print(f"  -> {'PASS' if good else 'FAIL'}: RLS control passes during the drop, no data PDU forwarded, data flows before and after")
        ok &= good
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1])
