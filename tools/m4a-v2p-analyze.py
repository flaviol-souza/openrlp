#!/usr/bin/env python3
"""m4a-v2p-analyze.py: V2' capture and stream checks (logbook 2026-12-16, amendment V2').

Usage: m4a-v2p-analyze.py <run_dir>

Inputs in <run_dir>: switch.csv (v2 event log), dl.tsv and ul.tsv (tshark fields: epoch, ip.src, frame.len,
udp.payload), g2d_recv.csv and d2g_recv.csv (seq,t_send_ns,t_recv_ns, CLOCK_MONOTONIC).

Rules (all limits come from data older than the V2 attempts, see the logbook):
  V2'-C control, loss instead of presence.
    (a) every RLS control frame that entered the link also left it, in both directions, in every drop window.
        Uplink:   in = UE frames on the gNB `ran` interface at ingress (dl.tsv, src = UE),
                  out = ifb0 egress (ul.tsv).
        Downlink: the gNB `ran` egress is after the queue and cannot be the "in" point. Observable part: every UE
                  heartbeat (type 4) that left ifb0 makes the gNB send a heartbeat ack (type 5) at once; "in" = the
                  heartbeat that left ifb0, "out" = the ack on the gNB `ran` egress (dl.tsv, src != UE). Other downlink
                  control (MIB/SIB1, every 10 s) is counted at the out point and reported, not judged.
    (b) in each OUTAGE window of 2000 ms: at least 1 control frame per direction, all of them out.
  V2'-D data, classified by the entry into the queue (per direction: downlink = g2d, uplink = d2g).
    (a) no message sent in [filter added, filter removed - L_Q] is delivered.
    (b) messages sent before the filter was added and delivered after it are listed with their delay; each
        delay must be below L_Q.
Also checked: event types, event count, p99 start_lag_ms <= 5 ms.
"""
import bisect
import csv
import sys
from pathlib import Path

L_Q_MS = 2.21          # p99.9 one-way delay, 100 B messages, step C (logbook V2')
PAIR_MS = 10.0         # pairing tolerance; max heartbeat -> ack delay in the 30 step-C captures: 1.403 ms
LONG_MS = 2000.0       # OUTAGE windows that must hold a control frame (V2'-C(b))
N_EVENTS = 8
LAG_LIMIT_MS = 5.0


def kind(hex_payload):
    """Return (rls_type, 'control'|'data'|None)."""
    b = bytes.fromhex(hex_payload.replace(":", ""))
    if len(b) < 14:
        return None, None
    if b[4] in (4, 5, 7):
        return b[4], "control"
    if b[4] == 6:
        return 6, ("control" if b[13] == 1 else "data")
    return b[4], None


def read_frames(path):
    out = []
    for line in open(path):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 4 and p[3]:
            ty, k = kind(p[3])
            if k:
                out.append((float(p[0]) * 1e9, p[1], ty, k))
    return out


def read_stream(path):
    rows = []
    for r in csv.DictReader(open(path)):
        if r.get("t_recv_ns"):
            rows.append((int(r["t_send_ns"]), int(r["t_recv_ns"])))
    return rows


def pair(ins, outs, tol_ns):
    """Greedy one-to-one match of each time in `ins` to a time in sorted `outs` within +-tol_ns.
    Returns the number of unmatched `ins`."""
    used = set()
    lost = 0
    for t in ins:
        i = bisect.bisect_left(outs, t - tol_ns)
        while i < len(outs) and outs[i] <= t + tol_ns and i in used:
            i += 1
        if i < len(outs) and outs[i] <= t + tol_ns:
            used.add(i)
        else:
            lost += 1
    return lost


def main(run):
    run = Path(run)
    events = list(csv.DictReader(open(run / "switch.csv")))
    ok = True

    def fail(msg):
        nonlocal ok
        ok = False
        print("FAIL " + msg)

    lags = [float(e.get("start_lag_ms") or 0) for e in events]
    lag_p99 = sorted(lags)[min(len(lags) - 1, int(round(.99 * (len(lags) - 1))))] if lags else float("inf")
    types = {e.get("event", "HO") for e in events}
    print(f"events={len(events)} types={','.join(sorted(types))} start_lag_p99={lag_p99:.3f} ms")
    if len(events) != N_EVENTS:
        fail(f"expected {N_EVENTS} events, found {len(events)}")
    if not {"HO", "OUTAGE", "RLF"}.issubset(types):
        fail("event types HO, OUTAGE and RLF are all required")
    if lag_p99 > LAG_LIMIT_MS:
        fail(f"start_lag_ms p99={lag_p99:.3f} ms > {LAG_LIMIT_MS} ms")
    long_events = [e for e in events if float(e["interruption_ms"]) >= LONG_MS]
    if len(long_events) != 3:
        fail(f"expected 3 events of {LONG_MS:.0f} ms, found {len(long_events)}")

    ue = events[0]["ue"]
    dl = read_frames(run / "dl.tsv")
    ul = read_frames(run / "ul.tsv")
    ul_in = sorted(t for t, src, ty, k in dl if src == ue and k == "control")
    ul_out = sorted(t for t, src, ty, k in ul if src == ue and k == "control")
    hb_out = sorted(t for t, src, ty, k in ul if src == ue and ty == 4)
    acks = sorted(t for t, src, ty, k in dl if src != ue and ty == 5)
    other_dl = sum(1 for t, src, ty, k in dl if src != ue and k == "control" and ty != 5)
    streams = {"g2d": read_stream(run / "g2d_recv.csv"), "d2g": read_stream(run / "d2g_recv.csv")}
    tol = PAIR_MS * 1e6
    lq = L_Q_MS * 1e6
    print(f"downlink control not judged (not heartbeat acks): {other_dl} frames at the out point")

    for i, e in enumerate(events, 1):
        label = f"event {i} {e.get('event', 'HO')} {e['from']}->{e['to']}"
        shift = int(e["epoch_drop_off_ns"]) - int(e["t_drop_off_ns"])     # monotonic -> epoch, this event
        win = {
            "uplink": (int(e["t_add_ul_ns"]), int(e["t_del_ul_ns"])),
            "downlink": (int(e["t_add_dl_ns"]), int(e["t_del_dl_ns"])),
        }
        # V2'-C
        on, off = (win["uplink"][0] + shift, win["uplink"][1] + shift - tol)
        ins = [t for t in ul_in if on <= t <= off]
        lost_ul = pair(ins, ul_out, tol)
        on, off = (win["downlink"][0] + shift, win["downlink"][1] + shift - tol)
        eligible = [t for t in hb_out if on <= t <= off]
        lost_dl = pair(eligible, acks, tol)
        long_ev = float(e["interruption_ms"]) >= LONG_MS
        good = lost_ul == 0 and lost_dl == 0
        if long_ev:
            good &= len(ins) >= 1 and len(eligible) >= 1
        print(f"{label} control uplink: in={len(ins)} lost={lost_ul}; downlink (heartbeat acks): "
              f"expected={len(eligible)} lost={lost_dl}{' (2000 ms: at least 1 per direction)' if long_ev else ''} "
              f"{'PASS' if good else 'FAIL'}")
        ok &= good
        # V2'-D
        for name, (a, b), rows in (("downlink g2d", win["downlink"], streams["g2d"]),
                                   ("uplink d2g", win["uplink"], streams["d2g"])):
            inside = sum(1 for ts, tr in rows if a <= ts <= b - lq)
            flight = [(tr - ts) / 1e6 for ts, tr in rows if a - 1_000_000_000 <= ts < a <= tr]
            slow = [d for d in flight if d >= L_Q_MS]
            good = inside == 0 and not slow
            listing = ", ".join(f"{d:.2f}" for d in flight) or "none"
            print(f"{label} data {name}: delivered_inside_drop={inside}; in_flight={len(flight)} "
                  f"(delay ms: {listing}; limit {L_Q_MS}) {'PASS' if good else 'FAIL'}")
            ok &= good
        print(f"{label} cause={e.get('cause', '')} window_ms={e['window_ms']} start_lag_ms={e.get('start_lag_ms', 'n/a')}")
    print("V2' capture verdict: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
