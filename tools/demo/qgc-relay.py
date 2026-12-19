#!/usr/bin/env python3
"""qgc-relay.py — demo only (item 10): bridges the GCS container to QGroundControl on the host.

Runs INSIDE the gcs container. The drone's MAVLink reaches the GCS only through 5G (drone -> UE -> gNB -> UPF ->
N6 -> gcs:14550). This relay is on the ground side, after the UPF, where a real pilot station sits:
  drone -> gcs:LISTEN  ==>  forwarded to QGC at HOST:QGC_PORT (from a second socket)
  QGC   -> that socket ==>  forwarded back to the drone's address, again through 5G
It never touches the radio path, and it changes nothing in the testbed. While it runs, /tmp/demo_on exists in
the container, and every measuring tool refuses to start (tools/run-meta.sh --check-ac).

Usage (tools/demo-up.sh starts it):  python3 /tools/demo/qgc-relay.py --host <ip> [--listen 14550] [--qgc-port 14550]
         [--video-listen 5600 --video-port 5600]   (optional: H.264/RTP video, one way, to the host)
         [--log FILE]   one line per drone datagram: t_recv_ns (CLOCK_MONOTONIC, the clock of cellctl's
                        switch.csv/signal.csv), size, hex bytes. The relay does not parse MAVLink; the monitor
                        (tools/demo/c2-monitor.py) does, in its own process on the host (item 10b, rule R4).
"""
import argparse
import os
import selectors
import signal
import socket
import sys
import time

MARKER = "/tmp/demo_on"


def udp(port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", port))
    s.setblocking(False)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", required=True, help="address of the host (QGC) as seen from the gcs container")
    ap.add_argument("--listen", type=int, default=14550, help="UDP port where the drone's MAVLink arrives")
    ap.add_argument("--qgc-port", type=int, default=14550, help="UDP port QGC listens on, on the host")
    ap.add_argument("--video-listen", type=int, default=0, help="UDP port where the drone video arrives (0: off)")
    ap.add_argument("--video-port", type=int, default=5600, help="UDP port of QGC video on the host")
    ap.add_argument("--log", default="", help="append one line per drone datagram: t_recv_ns size hex")
    a = ap.parse_args()
    log = open(a.log, "a", buffering=1) if a.log else None
    if log:
        log.write("# t_recv_ns size hex  (CLOCK_MONOTONIC; drone -> GCS datagrams, as received by the relay)\n")

    drone_side = udp(a.listen)          # drone <-> relay
    qgc_side = udp()                    # relay <-> QGC (QGC answers to this socket's port)
    sel = selectors.DefaultSelector()
    sel.register(drone_side, selectors.EVENT_READ, "drone")
    sel.register(qgc_side, selectors.EVENT_READ, "qgc")
    video = None
    if a.video_listen:
        video = udp(a.video_listen)
        sel.register(video, selectors.EVENT_READ, "video")

    open(MARKER, "w").write(f"pid={os.getpid()} started={time.time():.0f}\n")
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))
    drone_addr = None
    n = {"drone": 0, "qgc": 0, "video": 0, "dropped_qgc": 0}
    last = time.monotonic()
    print(f"[relay] drone :{a.listen} <-> QGC {a.host}:{a.qgc_port}"
          + (f"; video :{a.video_listen} -> {a.host}:{a.video_port}" if video else ""), flush=True)
    try:
        while not stop:
            for key, _ in sel.select(timeout=1.0):
                try:
                    data, src = key.fileobj.recvfrom(65535)
                except BlockingIOError:
                    continue
                if key.data == "drone":
                    t_ns = time.monotonic_ns()          # stamp at receive, forward first, then log
                    drone_addr = src
                    qgc_side.sendto(data, (a.host, a.qgc_port))
                    n["drone"] += 1
                    if log:
                        log.write(f"{t_ns} {len(data)} {data.hex()}\n")
                elif key.data == "qgc":
                    if drone_addr is None:
                        n["dropped_qgc"] += 1      # nothing heard from the drone yet
                    else:
                        drone_side.sendto(data, drone_addr)
                        n["qgc"] += 1
                else:
                    video.sendto(data, (a.host, a.video_port))
                    n["video"] += 1
            if time.monotonic() - last >= 10:
                last = time.monotonic()
                print(f"[relay] drone->QGC {n['drone']}  QGC->drone {n['qgc']}  video {n['video']}  "
                      f"drone at {drone_addr}", flush=True)
    finally:
        if log:
            log.close()
        try:
            os.remove(MARKER)
        except FileNotFoundError:
            pass
        print(f"[relay] stopped: {n}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
