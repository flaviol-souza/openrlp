#!/usr/bin/env python3
"""cellctl.py — cell controller (M3): the abstract "radio" on the gNB node.
(Uses the tc CLI: pyroute2 0.9.5 fails with ERANGE on netem rate changes; see apply().)

Model: one cell = one queue class on the gNB `ran` link (K cells, M4a).
  Downlink: HTB on the egress of the gNB interface on the `ran` network (class 1:<100+n> = cell n),
            leaf `netem rate R limit N`; each UE is placed in its serving cell's class by a filter
            on the UE IP as DESTINATION (prio 10+i, one filter per UE).
  Uplink  : the ingress of that interface is redirected (mirred) to ifb0, with the same
            class structure (2:<100+n>) and a netem leaf; the ifb0 filter of each UE matches its
            IP as SOURCE (prio 10+i).
  Cells do not borrow from each other: every cell class has rate = ceil (1 Gb/s, never the limit),
  so no class can take capacity from a sibling; the netem leaf models serialization and queueing
  (HTB alone does not delay an isolated packet: see tools/overhead.md). Classes: <root>:1 (total),
  <root>:20 (RLS control, outside every cell), <root>:30 (default), <root>:<100+n> (cell n).
  Class numbers are hexadecimal in tc; the code uses the same string everywhere.
  Only the `ran` link is shaped; N3 (GTP-U, privnet) never is. Only RLS (UDP/4997) enters the classes:
  non-RLS traffic in the UE namespace (Gazebo, multicast) is not radio and is not shaped.

Subcommands (run in the `cell` container, gNB netns):
  setup    --ue-ip IP[@CELL] (repeatable; default cell 1) [--cells K] [--queue-limit 50]
           [--rate-down BPS] [--rate-up BPS]       (the rates apply to every cell)
  run      --trace CSV --duration S [--dt 0.1] [--cell N] --out CSV   (trace-driven controller)
           [--cell-trace N:CSV:OUT ...]    more cells in the same loop (one tc update per cell per change)
           [--plan CSV --plan-ue IP --t-ho S [--switch-log CSV]]   cell plan: H0 switches during the run
  switch   --ue-ip IP --to N --t-ho S [--log CSV]    one H0 switch now (data of the UE dropped for T_HO)
  teardown
  show

Cell plan (CSV): t_s,serving_cell — the serving cell is valid from t_s on; the first row is t_s = 0 and must be
the cell chosen at setup. A later row with a different cell makes the UE switch at that time (H0:
break-before-make, data dropped for --t-ho in both directions; RLS control is never dropped). A switch runs
in its own thread, so the tick loop keeps its rate; exit code 4 if a switch fails (run INVALID). The format is
deliberately simple: M6 will derive the same two columns from the flight plan.

Trace (CSV): t_s,down_bps,up_bps — piecewise constant, valid from t_s on.

Self-check: `run` measures the update rate actually achieved and exits with code 3
if it deviates by more than --tol (5%) from the requested one (1/dt). Clock: CLOCK_MONOTONIC.
"""
import argparse
import bisect
import csv
import queue
import re
import subprocess
import sys
import threading
import time
try:
    from plan_io import read_plan
except ImportError:
    from tools.plan_io import read_plan
RAN_PREFIX = "10.100.202."
LINK_RATE = "1gbit"          # HTB ceiling: never limits; the leaf netem does the limiting
RLS_PORT = 4997              # only RLS is the "radio"; the rest of the ran is NOT shaped
MIN_RATE_BPS = 100_000        # M3 floor (see tools/overhead.md)
# RLS control (heartbeat 4, heartbeat ack 5, PDU ack 7, RRC PDU = type 6 with pduType 1) is an
# emulator artifact: in "bypass" mode it goes to its own class OUTSIDE the data serializer (it does
# not queue with the C2) and its average rate is subtracted from the data capacity. Rates measured in the
# captures of results/m3_rep_2026-12-04_{1..5} (tools/overhead.md, Revision 2).
CTRL_BPS_DOWN = 645           # heartbeat ack 59 B/s + MIB 71 B and SIB1 156 B every 10 s
CTRL_BPS_UP = 525             # heartbeat 67 B/s
RLS_TYPE_AT = 32              # offset of the RLS type from the IP header (20 B IP + 8 B UDP + 4)
RLS_PDUTYPE_AT = 41           # offset of pduType (type 6)
clock = time.monotonic_ns


def sh(*args, check=True):
    r = subprocess.run(args, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"failed: {' '.join(args)}\n{r.stderr.strip()}")
    return r.stdout


def ran_iface():
    for line in sh("ip", "-4", "-o", "addr", "show").splitlines():
        f = line.split()
        if f[3].startswith(RAN_PREFIX):
            return f[1]
    sys.exit(f"no interface with IP {RAN_PREFIX}x in this namespace")


def netem_args(bps, limit):
    return ["netem", "rate", f"{int(bps)}bit", "limit", str(limit)]


def data_rate(bps, ctrl_bps, mode):
    return int(bps - ctrl_bps) if mode == "bypass" else int(bps)


def control_filters(dev, parent, flow, base):
    """Classify RLS control into `flow` (prio 1, before the data filter, prio 2)."""
    for t in ("0x04", "0x05", "0x07"):
        sh("tc", "filter", "add", "dev", dev, "protocol", "ip", "parent", parent, "prio", "1",
           "u32", *base, "match", "u8", t, "0xff", "at", str(RLS_TYPE_AT), "flowid", flow)
    sh("tc", "filter", "add", "dev", dev, "protocol", "ip", "parent", parent, "prio", "1",
       "u32", *base, "match", "u8", "0x06", "0xff", "at", str(RLS_TYPE_AT),
       "match", "u8", "0x01", "0xff", "at", str(RLS_PDUTYPE_AT), "flowid", flow)


def cell_class(n):
    return str(100 + n)


def cell_handle(root, n):
    """netem handle of cell n: down (root 1) 11..19, up (root 2) 21..29 -> K <= 9."""
    return f"{root * 10 + n}:"


def build_tree(dev, root, bps, limit, cells):
    """root = HTB 'handle' (1 or 2). Classes: root:1 (total), root:20 (RLS control, no netem),
    root:30 (default), root:<100+n> (cell n, data, with a netem leaf). rate = ceil in every class."""
    total = f"{cells}gbit"
    sh("tc", "qdisc", "replace", "dev", dev, "root", "handle", f"{root}:", "htb", "default", "30")
    sh("tc", "class", "replace", "dev", dev, "parent", f"{root}:", "classid", f"{root}:1",
       "htb", "rate", total, "ceil", total)
    for cid in ["20", "30"] + [cell_class(n) for n in range(1, cells + 1)]:
        sh("tc", "class", "replace", "dev", dev, "parent", f"{root}:1", "classid", f"{root}:{cid}",
           "htb", "rate", LINK_RATE, "ceil", LINK_RATE)
    for n in range(1, cells + 1):
        sh("tc", "qdisc", "replace", "dev", dev, "parent", f"{root}:{cell_class(n)}",
           "handle", cell_handle(root, n), *netem_args(bps, limit))


def parse_ue(spec, cells):
    ip, _, c = spec.partition("@")
    n = int(c) if c else 1
    if not 1 <= n <= cells:
        sys.exit(f"UE {ip}: cell {n} outside 1..{cells}")
    return ip, n


def setup(a):
    dev = ran_iface()
    if not 1 <= a.cells <= 9:
        sys.exit("--cells must be 1..9")
    ues = [parse_ue(u, a.cells) for u in a.ue_ip]
    teardown(None, quiet=True)   # idempotent: always starts from a clean tree
    down = data_rate(a.rate_down, CTRL_BPS_DOWN, a.control)
    up = data_rate(a.rate_up, CTRL_BPS_UP, a.control)
    # Downlink
    build_tree(dev, 1, down, a.queue_limit, a.cells)
    # Uplink: ifb0
    if "ifb0" not in sh("ip", "-o", "link", "show"):
        sh("ip", "link", "add", "ifb0", "type", "ifb")
    sh("ip", "link", "set", "ifb0", "up")
    build_tree("ifb0", 2, up, a.queue_limit, a.cells)
    if a.control == "bypass":
        control_filters("ifb0", "2:", "2:20", [])
    sh("tc", "qdisc", "replace", "dev", dev, "ingress")
    for i, (ip, n) in enumerate(ues):
        prio = str(10 + i)
        dl_base = ["match", "ip", "dst", f"{ip}/32", "match", "ip", "protocol", "17", "0xff",
                   "match", "ip", "sport", str(RLS_PORT), "0xffff"]
        if a.control == "bypass":
            control_filters(dev, "1:", "1:20", dl_base)
        sh("tc", "filter", "add", "dev", dev, "protocol", "ip", "parent", "1:", "prio", prio,
           "u32", *dl_base, "flowid", f"1:{cell_class(n)}")
        sh("tc", "filter", "add", "dev", "ifb0", "protocol", "ip", "parent", "2:", "prio", prio,
           "u32", "match", "ip", "src", f"{ip}/32", "flowid", f"2:{cell_class(n)}")
        sh("tc", "filter", "replace", "dev", dev, "parent", "ffff:", "protocol", "ip", "prio", prio,
           "u32", "match", "ip", "src", f"{ip}/32", "match", "ip", "protocol", "17", "0xff",
           "match", "ip", "dport", str(RLS_PORT), "0xffff",
           "action", "mirred", "egress", "redirect", "dev", "ifb0")
    print(f"ok: dev={dev} cells={a.cells} ues={','.join(f'{ip}@{n}' for ip, n in ues)} control={a.control} "
          f"nominal down={a.rate_down} up={a.rate_up} bit/s data down={down} up={up} bit/s "
          f"limit={a.queue_limit} pkts")


# ---- M4a step 3: cell switch (H0 = break-before-make with DROP) -------------------------------------------
# Only the DATA filters of the UE move; RLS control (prio 1 filters, class :20) is never touched, so heartbeats
# are never dropped by a switch. Sequence (t = instant of the switch):
#   1. add a DROP filter (prio 5, before the data filters at prio 10+i) for the UE, both directions -> class :40,
#      leaf `netem loss 100%`: from here on the UE's data packets are discarded;
#   2. re-point the data filters (prio 10+i) to the new cell class (the drop filter still shadows them);
#   3. wait until t + T_HO; 4. delete the drop filter: data flows into the new cell.
# Interruption window = [step 1 returns, step 4 returns] ~ T_HO (+ one tc call).
DROP_CLASS = "40"
DROP_PRIO = "5"


def ue_hex(ip):
    return "".join(f"{int(x):02x}" for x in ip.split("."))


def find_ue(dev, ip):
    """(prio of the UE data filter, current cell) from the downlink filters on the ran egress."""
    h = ue_hex(ip)
    for prio in range(10, 20):
        out = sh("tc", "filter", "show", "dev", dev, "parent", "1:", "prio", str(prio), check=False)
        m = re.search(r"flowid 1:(\d+)", out)
        if h in out and m:
            return prio, int(m.group(1)) - 100
    sys.exit(f"no data filter for UE {ip} on {dev}")


def ensure_drop_class(dev):
    for d, root in ((dev, 1), ("ifb0", 2)):
        sh("tc", "class", "replace", "dev", d, "parent", f"{root}:1", "classid", f"{root}:{DROP_CLASS}",
           "htb", "rate", LINK_RATE, "ceil", LINK_RATE)
        sh("tc", "qdisc", "replace", "dev", d, "parent", f"{root}:{DROP_CLASS}", "handle", f"{root}90:",
           "netem", "loss", "100%")


def dl_match(ip):
    return ["match", "ip", "dst", f"{ip}/32", "match", "ip", "protocol", "17", "0xff",
            "match", "ip", "sport", str(RLS_PORT), "0xffff"]


def point_data_filters(dev, prio, ip, cell):
    """(Re)create the UE data filters (downlink on the ran egress, uplink on ifb0) towards `cell`."""
    p = str(prio)
    sh("tc", "filter", "del", "dev", dev, "parent", "1:", "prio", p, check=False)
    sh("tc", "filter", "add", "dev", dev, "protocol", "ip", "parent", "1:", "prio", p, "u32",
       *dl_match(ip), "flowid", f"1:{cell_class(cell)}")
    sh("tc", "filter", "del", "dev", "ifb0", "parent", "2:", "prio", p, check=False)
    sh("tc", "filter", "add", "dev", "ifb0", "protocol", "ip", "parent", "2:", "prio", p, "u32",
       "match", "ip", "src", f"{ip}/32", "flowid", f"2:{cell_class(cell)}")


def apply_event(dev, ip, event, planned_t_ns=None):
    """Execute one v2 event. HO re-points data; OUTAGE and same-cell RLF only drop data.
    The four tc calls are shared by every event type, preserving C-14b."""
    prio, frm = find_ue(dev, ip)
    kind, to, t_ho = event["event"], int(event["to_cell"]), float(event["interruption_ms"]) / 1000.0
    if kind == "HO" and frm == to:
        sys.exit(f"UE {ip} is already in cell {to} for HO")
    if kind not in ("HO", "RLF", "OUTAGE"):
        sys.exit(f"unknown event {kind}")
    t_start = clock()
    if t_ho == 0:
        if kind == "OUTAGE":
            sys.exit("OUTAGE needs interruption_ms > 0")
        point_data_filters(dev, prio, ip, to)
        t1 = clock()
        e = time.time_ns()
        return {"event": kind, "planned_t_start_s": event.get("t_start_s"), "interruption_ms": 0.0,
                "start_lag_ms": (t_start - planned_t_ns) / 1e6 if planned_t_ns else 0.0,
                "epoch_drop_on_ns": e, "epoch_drop_off_ns": e, "ue": ip, "from": frm, "to": to,
                "t_ho_s": 0.0, "t_start_ns": t_start, "t_drop_on_ns": t1, "t_pointed_ns": t1,
                "t_deadline_ns": t1, "t_del_start_ns": t1, "t_drop_off_ns": t1,
                "add_ms": 0.0, "point_ms": (t1 - t_start) / 1e6, "del_ms": 0.0, "late_ms": 0.0,
                "window_ms": 0.0, "t_add_dl_ns": t1, "t_add_ul_ns": t1, "t_del_dl_ns": t1, "t_del_ul_ns": t1,
                "cause": event.get("cause", "")}
    ensure_drop_class(dev)
    sh("tc", "filter", "add", "dev", dev, "protocol", "ip", "parent", "1:", "prio", DROP_PRIO, "u32",
       *dl_match(ip), "flowid", f"1:{DROP_CLASS}")
    t_add_dl = clock()
    sh("tc", "filter", "add", "dev", "ifb0", "protocol", "ip", "parent", "2:", "prio", DROP_PRIO, "u32",
       "match", "ip", "src", f"{ip}/32", "flowid", f"2:{DROP_CLASS}")
    t_drop_on = clock()
    t_pointed = t_drop_on
    if kind == "HO" or (kind == "RLF" and frm != to):
        point_data_filters(dev, prio, ip, to)
        t_pointed = clock()
    deadline = t_drop_on + int(t_ho * 1e9)
    if t_pointed >= deadline:
        sys.exit(f"event {kind}: interruption is shorter than filter updates")
    while True:
        rem = deadline - clock()
        if rem <= 0:
            break
        if rem > 2_000_000:
            time.sleep(0.0005)
    t_del0 = clock()
    sh("tc", "filter", "del", "dev", dev, "parent", "1:", "prio", DROP_PRIO)
    t_del_dl = clock()
    sh("tc", "filter", "del", "dev", "ifb0", "parent", "2:", "prio", DROP_PRIO)
    t_drop_off = clock()
    # Wall-clock window: sample the end once and derive the start from the monotonic window length.
    e_off = time.time_ns()
    e_on = e_off - (t_drop_off - t_drop_on)
    return {"event": kind, "planned_t_start_s": event.get("t_start_s"), "interruption_ms": t_ho * 1000,
            "start_lag_ms": (t_start - planned_t_ns) / 1e6 if planned_t_ns else 0.0,
            "epoch_drop_on_ns": e_on, "epoch_drop_off_ns": e_off, "ue": ip, "from": frm, "to": to,
            "t_ho_s": t_ho, "t_start_ns": t_start, "t_drop_on_ns": t_drop_on, "t_pointed_ns": t_pointed,
            "t_deadline_ns": deadline, "t_del_start_ns": t_del0, "t_drop_off_ns": t_drop_off,
            "add_ms": (t_drop_on - t_start) / 1e6, "point_ms": (t_pointed - t_drop_on) / 1e6,
            "del_ms": (t_drop_off - t_del0) / 1e6, "late_ms": (t_del0 - deadline) / 1e6,
            "window_ms": (t_drop_off - t_drop_on) / 1e6, "t_add_dl_ns": t_add_dl, "t_add_ul_ns": t_drop_on,
            "t_del_dl_ns": t_del_dl, "t_del_ul_ns": t_drop_off, "cause": event.get("cause", "")}


def switch_ue(dev, ip, to, t_ho):
    """Legacy wrapper: execute one HO event using the v1 command interface."""
    return apply_event(dev, ip, {"event": "HO", "to_cell": to, "interruption_ms": t_ho * 1000,
                                 "cause": "plan v1"})


# window_ms = effective drop installed -> effective drop removed (what the probe can see); add_ms/point_ms/del_ms =
# tc apply latencies of the three steps; late_ms = how long after the deadline the removal was issued.
SWITCH_FIELDS = ("event", "planned_t_start_s", "start_lag_ms", "interruption_ms", "cause", "ue", "from", "to", "t_ho_s", "t_start_ns", "t_drop_on_ns", "t_pointed_ns", "t_deadline_ns",
                 "t_del_start_ns", "t_drop_off_ns", "add_ms", "point_ms", "del_ms", "late_ms", "window_ms",
                 "epoch_drop_on_ns", "epoch_drop_off_ns", "t_add_dl_ns", "t_add_ul_ns", "t_del_dl_ns", "t_del_ul_ns")


def write_switch_log(path, events):
    with open(path, "w") as f:
        f.write(",".join(SWITCH_FIELDS) + "\n")
        for e in events:
            f.write(",".join(str(e[k]) for k in SWITCH_FIELDS) + "\n")


def load_plan(path):
    """Cell plan (CSV): t_s,serving_cell. The serving cell is valid from t_s on; the first row is t_s = 0 (the
    cell chosen at setup). Later rows with a different cell trigger a switch at that time."""
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            rows.append((float(r["t_s"]), int(r["serving_cell"])))
    rows.sort()
    if not rows or rows[0][0] != 0:
        sys.exit("the cell plan must start at t_s=0")
    return rows


def switch(a):
    dev = ran_iface()
    ev = switch_ue(dev, a.ue_ip, a.to, a.t_ho)
    if a.log:
        write_switch_log(a.log, [ev])
    print("SWITCH " + " ".join(f"{k}={ev[k]}" for k in SWITCH_FIELDS))


def validate_events(events):
    """Reject overlapping v2 events before touching tc. Returns events sorted by planned start."""
    events = sorted(events, key=lambda e: e["t_start_s"])
    for a, b in zip(events, events[1:]):
        if b["t_start_s"] < a["t_start_s"] + a["interruption_ms"] / 1000.0:
            raise ValueError(f"events overlap at {b['t_start_s']} s")
    return events


def teardown(_, quiet=False):
    dev = ran_iface()
    sh("tc", "qdisc", "del", "dev", dev, "root", check=False)
    sh("tc", "qdisc", "del", "dev", dev, "ingress", check=False)
    sh("ip", "link", "del", "ifb0", check=False)
    if not quiet:
        print("tc removed from", dev, "and ifb0")


def show(_):
    dev = ran_iface()
    for d in (dev, "ifb0"):
        print(f"== {d}")
        print(sh("tc", "-s", "qdisc", "show", "dev", d, check=False).strip())
    print("== all interfaces with a non-default qdisc")
    print(sh("tc", "qdisc", "show").strip())


def load_trace(path):
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            rows.append((float(r["t_s"]), int(r["down_bps"]), int(r["up_bps"])))
    rows.sort()
    if not rows or rows[0][0] != 0:
        sys.exit("the trace must start at t_s=0")
    return rows


def value_at(rows, t, times=None):
    """Piecewise trace lookup. Use bisect with cached times for long flights."""
    times = times if times is not None else [r[0] for r in rows]
    i = max(0, bisect.bisect_right(times, t) - 1)
    r = rows[i]
    return r[1], r[2]


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def run(a):
    # Cells driven by this controller: the primary one (--trace/--cell/--out) and any --cell-trace N:CSV:OUT.
    drive = []
    if a.trace:
        drive.append((a.cell, a.trace, a.out))
    for spec in a.cell_trace or []:
        n, trace, out = spec.split(":", 2)
        drive.append((int(n), trace, out))
    if not drive:
        sys.exit("run needs --trace/--out or at least one --cell-trace N:CSV:OUT")
    if len({n for n, _, _ in drive}) != len(drive):
        sys.exit("a cell may be driven by only one trace")
    cells = []
    for n, trace, out in drive:
        rows = load_trace(trace)
        for _, d, u in rows:
            if d < MIN_RATE_BPS or u < MIN_RATE_BPS:
                sys.exit(f"rate below the floor of {MIN_RATE_BPS} b/s (risk of losing RLS heartbeats)")
        # SHAM (M4a rule 2): the cell's trace gives the INSTANTS of the changes, but the value applied at each
        # of them is the unchanged first value: same tc calls, same moments, no capacity change.
        sham = n in (a.sham_cell or [])
        cells.append({"n": n, "rows": rows, "times": [r[0] for r in rows], "out": out, "prev": None, "log": [], "sham": sham,
                      "prev_trace": None})
    dev = ran_iface()

    def apply(ifname, parent, handle, bps):
        # tc CLI, not pyroute2: pyroute2 0.9.5 returns ERANGE (34) on ANY netem rate change
        # on this kernel (tested: change/replace, with/without limit/delay); the CLI works.
        sh("tc", "qdisc", "change", "dev", ifname, "parent", parent, "handle", handle,
           *netem_args(bps, a.queue_limit))

    n_ticks = int(a.duration / a.dt)
    dt_ns = int(a.dt * 1e9)
    # Cell plan: v1 is translated to HO events; v2 carries HO/RLF/OUTAGE and per-event interruption.
    plan_events, sw_thread, sw_queue, sw_events, sw_failed = [], None, None, [], []
    if a.plan:
        if not a.plan_ue:
            sys.exit("--plan needs --plan-ue IP")
        parsed = read_plan(a.plan, t_ho_ms=a.t_ho * 1000)
        _, cur = find_ue(dev, a.plan_ue)
        if parsed["initial_cell"] is not None and parsed["initial_cell"] != cur:
            sys.exit(f"plan starts in cell {parsed['initial_cell']} but UE {a.plan_ue} is in cell {cur}")
        try:
            plan_events = validate_events(parsed["events"])
        except ValueError as e:
            print(f"ERROR: {e}; run INVALID.", file=sys.stderr)
            sys.exit(4)
        ensure_drop_class(dev)
        sw_queue = queue.Queue()

        def worker():
            while True:
                item = sw_queue.get()
                if item is None:
                    sw_queue.task_done()
                    return
                event, planned_ns = item
                try:
                    while True:
                        rem = planned_ns - clock()
                        if rem <= 0:
                            break
                        if rem > 2_000_000:
                            time.sleep(0.0005)
                    sw_events.append(apply_event(dev, a.plan_ue, event, planned_ns))
                except SystemExit as e:
                    sw_failed.append(str(e))
                finally:
                    sw_queue.task_done()

        sw_thread = threading.Thread(target=worker, name="cell-event-executor", daemon=True)
        sw_thread.start()

    # Modelled signal level (step C, C-6): a series from tools/signal-plan.py, or signal_v2.csv.
    sig_rows, sig_log = [], []
    serving = plan_events[0]["from_cell"] if a.plan and plan_events else 1
    if a.signal:
        with open(a.signal) as f:
            rd = csv.DictReader(f)
            if "serving_cell" in rd.fieldnames:
                cols = sorted((c for c in rd.fieldnames if c.startswith("cell") and c.endswith("_dbm")), key=lambda c: int(c[4:-4]))
                for r in rd:
                    sig_rows.append((float(r["t_s"]), [float(r[c]) for c in cols]))
            elif any(c.startswith("cell") and c.endswith("_dbm") for c in rd.fieldnames):
                cols = sorted((c for c in rd.fieldnames if c.startswith("cell") and c.endswith("_dbm")), key=lambda c: int(c[4:-4]))
                for r in rd:
                    sig_rows.append((float(r["t_s"]), [float(r[c]) for c in cols]))
            else:
                cols = sorted((c for c in rd.fieldnames if c.startswith("cell") and c.endswith("_rsrp_dbm")), key=lambda c: int(c[4:-8]))
                for r in rd:
                    sig_rows.append((float(r["t_s"]), [float(r[c]) for c in cols]))
        sig_rows.sort()
        sig_times = [x[0] for x in sig_rows]

    def sig_value(t):
        i = max(0, bisect.bisect_right(sig_times, t + 1e-9) - 1)
        return sig_rows[i][1]

    t0 = clock() + 200_000_000
    event_index = 0
    for k in range(n_ticks):
        due = t0 + k * dt_ns
        while True:
            rem = due - clock()
            if rem <= 0:
                break
            time.sleep(min(rem / 1e9, 0.005) if rem > 2_000_000 else 0)
        actual = clock()
        if sig_rows:
            # logged BEFORE this tick's switch starts: at a switch tick the row shows the cell of origin
            lv = sig_value(k * a.dt)
            s_dbm = lv[serving - 1]
            sig_log.append((k, actual, a.plan_ue, serving, s_dbm, *lv, int(s_dbm < a.signal_alert_dbm)))
        while plan_events and event_index < len(plan_events) and k * a.dt >= plan_events[event_index]["t_start_s"] - a.dt:
            event = plan_events[event_index]
            planned_ns = t0 + int(event["t_start_s"] * 1e9)
            sw_queue.put((event, planned_ns))
            if event["event"] == "HO":
                serving = event["to_cell"]
            event_index += 1
        for c in cells:
            down, up = value_at(c["rows"], k * a.dt, c["times"])
            changed_in_trace = (down, up) != c["prev_trace"]
            c["prev_trace"] = (down, up)
            if c["sham"]:
                down, up = c["rows"][0][1], c["rows"][0][2]
            down_eff = data_rate(down, CTRL_BPS_DOWN, a.control)
            up_eff = data_rate(up, CTRL_BPS_UP, a.control)
            applied = 0
            call_us = 0.0
            if (down, up) != c["prev"] or (c["sham"] and changed_in_trace and k > 0):
                c0 = clock()
                apply(dev, f"1:{cell_class(c['n'])}", cell_handle(1, c["n"]), down_eff)
                apply("ifb0", f"2:{cell_class(c['n'])}", cell_handle(2, c["n"]), up_eff)
                call_us = (clock() - c0) / 1e3
                applied = 1
                c["prev"] = (down, up)
            c["log"].append((k, due, actual, down, up, applied, call_us, down_eff, up_eff))

    if sw_queue is not None:
        sw_queue.join()
        sw_queue.put(None)
        sw_queue.join()
        sw_thread.join()
    if sig_log:
        ncell = len(sig_log[0]) - 6
        with open(a.signal_log or (cells[0]["out"] + ".signal.csv"), "w") as f:
            f.write("tick,actual_ns,ue,serving_cell,serving_dbm," + ",".join(f"cell{i + 1}_dbm" for i in range(ncell))
                    + f",alert_below_{a.signal_alert_dbm:g}dbm\n")
            for r in sig_log:
                f.write(",".join(str(x) for x in r) + "\n")
    if sw_failed:
        print(f"ERROR: cell switch failed: {sw_failed}; run INVALID.", file=sys.stderr)
        sys.exit(4)
    if sw_events:
        lag_p99 = pct([e.get("start_lag_ms", 0.0) for e in sw_events], 99)
        print(f"EVENTS: n={len(sw_events)} start_lag_p99={lag_p99:.3f} ms limit={a.start_lag_max_ms:.3f} ms")
        if lag_p99 > a.start_lag_max_ms:
            print(f"ERROR: event start lag p99 {lag_p99:.3f} ms exceeds limit; run INVALID.", file=sys.stderr)
            sys.exit(4)
    if a.plan:
        write_switch_log(a.switch_log or (cells[0]["out"] + ".switch.csv"), sw_events)
        for e in sw_events:
            print("SWITCH " + " ".join(f"{k}={e[k]}" for k in SWITCH_FIELDS))
    log = cells[0]["log"]
    span = (log[-1][2] - log[0][2]) / 1e9
    got = (n_ticks - 1) / span if span > 0 else float("inf")
    want = 1.0 / a.dt
    dev_rate = abs(got - want) / want
    late = [(r[2] - r[1]) / 1e6 for r in log]
    calls = [r[6] for c in cells for r in c["log"] if r[5]]
    for c in cells:
        with open(c["out"], "w") as f:
            f.write("tick,due_ns,actual_ns,down_bps,up_bps,applied,call_us,down_eff_bps,up_eff_bps\n")
            for r in c["log"]:
                f.write(",".join(str(x) for x in r) + "\n")
    print(f"CONTROLLER: ticks={n_ticks} dt={a.dt}s duration={span:.2f}s achieved_rate={got:.3f}Hz (requested {want:.3f}) "
          f"deviation={100 * dev_rate:.2f}% tick_delay p99={pct(late, 99):.3f} max={max(late):.3f} ms "
          f"| changes_applied={len(calls)} call p99={pct(calls, 99) if calls else 0:.0f} us "
          f"| queue_limit={a.queue_limit} pkts | control={a.control} | cells={','.join(str(c['n']) for c in cells)} "
          f"| t0_monotonic_ns={t0}")
    if dev_rate > a.tol:
        print(f"ERROR: update rate {got:.3f} Hz deviates {100 * dev_rate:.1f}% from the requested one; run INVALID.",
              file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--ue-ip", required=True, action="append", metavar="IP[@CELL]")
    s.add_argument("--cells", type=int, default=1)
    s.add_argument("--queue-limit", type=int, default=50)
    s.add_argument("--rate-down", type=int, default=100_000_000)
    s.add_argument("--rate-up", type=int, default=100_000_000)
    s.add_argument("--control", choices=("bypass", "shared"), default="bypass",
                   help="bypass: RLS control outside the data queue, rate subtracted; shared: old model")
    r = sub.add_parser("run")
    r.add_argument("--trace", help="trace of the primary cell (--cell); stats and the self-check use this cell")
    r.add_argument("--cell-trace", action="append", metavar="N:CSV:OUT",
                   help="trace and log of one more cell, driven in the same loop (repeatable)")
    r.add_argument("--sham-cell", type=int, action="append", metavar="N",
                   help="SHAM: cell N issues the tc calls of its trace at the same instants with the unchanged first value")
    r.add_argument("--plan", help="cell plan CSV (t_s,serving_cell): switches the UE --plan-ue between cells (H0, drop)")
    r.add_argument("--plan-ue", metavar="IP", help="ran IP of the UE that follows the plan")
    r.add_argument("--t-ho", type=float, default=0.1, help="T_HO in s: data of the UE dropped for this long per switch")
    r.add_argument("--switch-log", help="CSV of the switch events (default: <out>.switch.csv)")
    r.add_argument("--start-lag-max-ms", type=float, default=5.0, help="p99 event start lag limit [H, phase 2]")
    r.add_argument("--signal", help="MODELLED signal series (tools/signal-plan.py): t_s,cell1_dbm,cell2_dbm,...")
    r.add_argument("--signal-log", help="CSV of the logged serving-cell level per tick (default: <out>.signal.csv)")
    r.add_argument("--signal-alert-dbm", type=float, default=-100.0, help="threshold of the signal monitor [H]")
    r.add_argument("--duration", type=float, required=True)
    r.add_argument("--dt", type=float, default=0.1)
    r.add_argument("--queue-limit", type=int, default=50)
    r.add_argument("--cell", type=int, default=1, help="cell whose capacity the trace drives")
    r.add_argument("--tol", type=float, default=0.05)
    r.add_argument("--control", choices=("bypass", "shared"), default="bypass")
    r.add_argument("--out", help="log of the primary cell")
    w = sub.add_parser("switch", help="H0 switch of one UE to another cell, data dropped for T_HO")
    w.add_argument("--ue-ip", required=True)
    w.add_argument("--to", type=int, required=True)
    w.add_argument("--t-ho", type=float, required=True, help="seconds")
    w.add_argument("--log", help="CSV with the switch event")
    sub.add_parser("teardown")
    sub.add_parser("show")
    a = p.parse_args()
    {"setup": setup, "run": run, "switch": switch, "teardown": teardown, "show": show}[a.cmd](a)
