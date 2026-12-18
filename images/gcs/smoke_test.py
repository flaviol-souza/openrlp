#!/usr/bin/env python3
"""
smoke_test.py — end-to-end flight smoke test over the 5G C2 session (v1 artifact, "the drone flies"):
  1. heartbeat and position from the drone (MAVLink over the C2 PDU session);
  2. arm (retried until PX4's preflight checks pass, within --timeout);
  3. take off to --altitude and confirm it from GLOBAL_POSITION_INT (relative altitude >= 80 % of target);
  4. hover --hold seconds, land, and confirm the drone is back on the ground and disarmed.
It relies only on command ACKs, HEARTBEAT (armed flag) and GLOBAL_POSITION_INT, which every telemetry profile
of tools/telemetry/ carries (the waypoints profile sends them at 1 Hz), so it works with any profile.
Exit code 0 and "SMOKE TEST PASSED" on success; non-zero with the failing step otherwise.
Usage: python3 smoke_test.py [--mavsdk-port 14550] [--timeout 120] [--altitude 5] [--hold 5]
"""
import argparse
import asyncio
import os
import sys
import time
import warnings

# mavsdk 3.17.4 is pinned in the Dockerfile on purpose (v4 changed the API); its rename notice is noise here
warnings.filterwarnings("ignore", message="The 'mavsdk' package has been renamed", category=FutureWarning)
from mavsdk import System  # noqa: E402
from mavsdk.action import ActionError  # noqa: E402


DRONE = None


def finish(code):
    """Stop mavsdk_server and exit at once. A normal interpreter exit can hang: MAVSDK's log reader thread waits for
    the server, which its atexit handler kills only after threads are joined; and System.__del__ is noisy at exit."""
    if DRONE is not None:
        DRONE._stop_mavsdk_server()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


def fail(step, msg):
    print(f"[gcs] FAIL ({step}): {msg}", file=sys.stderr)
    print("[gcs] SMOKE TEST FAILED")
    finish(1)


async def first(aiter, timeout):
    """First item of an async generator, or None after timeout seconds."""
    async def get():
        async for x in aiter:
            return x
    try:
        return await asyncio.wait_for(get(), timeout)
    except asyncio.TimeoutError:
        return None


async def wait_alt(drone, cond, timeout):
    """Wait until cond(relative_altitude_m) holds; return (ok, last altitude, max altitude)."""
    last, top = float("nan"), float("-inf")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pos = await first(drone.telemetry.position(), max(0.1, deadline - time.monotonic()))
        if pos is None:
            break
        last = pos.relative_altitude_m
        top = max(top, last)
        if cond(last):
            return True, last, top
    return False, last, top


async def wait_armed(drone, want, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        armed = await first(drone.telemetry.armed(), max(0.1, deadline - time.monotonic()))
        if armed is None:
            return False
        if armed == want:
            return True
    return False


async def run(port, timeout, altitude, hold):
    t0 = time.monotonic()
    global DRONE
    drone = DRONE = System()
    addr = f"udpin://0.0.0.0:{port}"
    print(f"[gcs] Connecting to {addr}; waiting for heartbeat...")
    # mavsdk_server starts its gRPC API only after it discovers a system: connect() itself waits for the drone
    try:
        await asyncio.wait_for(drone.connect(system_address=addr), timeout)
    except asyncio.TimeoutError:
        fail("heartbeat", f"no MAVLink system on {addr} within {timeout} s")

    # connection_state() yields only on changes: the timeout must wrap the wait, not be checked inside the loop
    async def connected():
        async for state in drone.core.connection_state():
            if state.is_connected:
                return True
    try:
        await asyncio.wait_for(connected(), timeout)
    except asyncio.TimeoutError:
        fail("heartbeat", f"system discovered but not connected within {timeout} s")
    print("[gcs] Heartbeat received: drone connected.")

    pos = await first(drone.telemetry.position(), timeout)
    if pos is None:
        fail("position", f"no GLOBAL_POSITION_INT within {timeout} s")
    print(f"[gcs] Position: lat={pos.latitude_deg:.6f} lon={pos.longitude_deg:.6f} alt_rel={pos.relative_altitude_m:.1f} m")
    ground = pos.relative_altitude_m

    try:
        await drone.action.set_takeoff_altitude(altitude)
    except ActionError as exc:
        fail("takeoff altitude", str(exc))

    print("[gcs] Arming (retried while PX4 preflight checks are not yet passing)...")
    deadline = time.monotonic() + timeout
    while True:
        try:
            await drone.action.arm()
            break
        except ActionError as exc:
            if time.monotonic() > deadline:
                fail("arm", f"refused for {timeout} s: {exc}")
            print(f"[gcs]   arm refused, retrying: {exc}")
            await asyncio.sleep(2)
    print("[gcs] Arm accepted by PX4.")

    print(f"[gcs] Taking off to {altitude:.1f} m...")
    try:
        await drone.action.takeoff()
    except ActionError as exc:
        fail("takeoff", str(exc))
    ok, last, top = await wait_alt(drone, lambda a: a - ground >= 0.8 * altitude, timeout)
    if not ok:
        fail("climb", f"relative altitude {last:.1f} m (max {top:.1f} m) did not reach {0.8 * altitude:.1f} m in {timeout} s")
    print(f"[gcs] Airborne: relative altitude {last:.1f} m.")

    await asyncio.sleep(hold)
    _, last, top = await wait_alt(drone, lambda a: True, 5)
    print(f"[gcs] Hovered {hold:.0f} s: relative altitude {last:.1f} m (max so far {top:.1f} m).")

    print("[gcs] Landing...")
    try:
        await drone.action.land()
    except ActionError as exc:
        fail("land", str(exc))
    ok, last, _ = await wait_alt(drone, lambda a: a - ground < 0.5, timeout)
    if not ok:
        fail("descent", f"relative altitude still {last:.1f} m after {timeout} s")
    print(f"[gcs] On the ground: relative altitude {last:.1f} m. Waiting for PX4 auto-disarm...")
    if not await wait_armed(drone, False, 30):
        try:
            await drone.action.disarm()
        except ActionError as exc:
            fail("disarm", f"not auto-disarmed in 30 s and disarm refused: {exc}")
        if not await wait_armed(drone, False, 10):
            fail("disarm", "still armed")
        print("[gcs] Disarmed by command (no auto-disarm in 30 s).")
    else:
        print("[gcs] Disarmed.")
    print(f"[gcs] SMOKE TEST PASSED: heartbeat, position, arm, takeoff to {altitude:.1f} m, hover, land, disarm "
          f"in {time.monotonic() - t0:.0f} s.")
    finish(0)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mavsdk-port", type=int, default=14550,
                   help="UDP listen port (default 14550: destination of the PX4 GCS link)")
    p.add_argument("--timeout", type=int, default=120, help="timeout of each step in seconds (default 120)")
    p.add_argument("--altitude", type=float, default=5.0, help="takeoff altitude in metres (default 5)")
    p.add_argument("--hold", type=float, default=5.0, help="hover time in seconds (default 5)")
    a = p.parse_args()
    asyncio.run(run(a.mavsdk_port, a.timeout, a.altitude, a.hold))
