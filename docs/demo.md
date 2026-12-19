# QGroundControl demo (item 10)

The demo shows a pilot station (QGroundControl, QGC) operating the simulated drone **through the 5G testbed**.
It is a demonstration, not a measurement: while it runs, every measuring tool refuses to start
(`tools/run-meta.sh --check-ac`).

## The path

```
PX4 (drone) -> UE uesimtun (C2 session, 10.61.0.0/16) -> gNB -> UPF -> N6 (dn) -> gcs:14550
                                                                                  |  tools/demo/qgc-relay.py
                                                                                  v
                                                                   QGC on the host, UDP 14550 (dn bridge)
```

- Telemetry and commands both cross the 5G user plane. The relay sits on the ground side, after the UPF, which is
  where a real pilot station sits in a BVLOS operation: on the operator's network behind the 5G core.
- The hop from the relay to QGC is the ground station's own display link. It is not part of the radio path.
- The relay changes nothing in the testbed. While QGC is connected, `check.sh` still shows **no MAVLink in clear text
  on the UE `eth0`**, and MAVLink only inside the C2 tunnel.

## Steps

1. Install QGroundControl on the host. Use the AppImage from the official site, and record its version in
   `logbook.md`.
2. Start the demo. Pick the telemetry profile:
   ```bash
   tools/demo-up.sh                          # px4-default: the PX4 lab streams, about 124 kb/s, smooth display (NOT conformant)
   tools/demo-up.sh --telemetry waypoints    # conformant steer-to-waypoints profile (TS 22.125), 1 Hz: what the pilot really sees
   ```
   It brings up a fresh stack, requires `check.sh` ALL OK, and starts the relay. This takes about 1.5 min.
3. Open QGC. It connects by itself on UDP 14550. Fly: arm, take off, run a mission, return and land.
4. Stop:
   ```bash
   tools/demo-down.sh
   ```
   Before any measurement, bring the normal profile back with `./compose/up.sh && ./compose/check.sh`.

With profile `px4-default`, the relay forwarded about 15 000 drone messages in the time of one smoke flight. With
`waypoints`, it forwarded about 140. The difference shows on the QGC map and instruments.

## Acceptance (fixed in the plan, `logbook.md` 2026-12-19)

1. QGC shows the vehicle, its position and its attitude.
2. From QGC: arm, take off to 10 m, fly a 2-waypoint mission, then return and land.
3. While QGC is connected: `C2_TELEMETRY_PROFILE=<profile> ./compose/check.sh` gives ALL OK. Its captures show that
   MAVLink is only inside GTP-U.
4. After `tools/demo-down.sh`: `./compose/up.sh && ./compose/check.sh` gives ALL OK in the normal profile.

### What the agent already checked without a screen

MAVSDK on the host network stood in for QGC on the same UDP port. On both profiles it ran the smoke flight through
the relay: arm, take off to 5 m, land, disarm. The relay saw the drone at `10.61.0.1`, the C2 session address.
Steps 3 and 4 were also run. QGC itself is checked by the owner.

## Video script (about 3 min)

1. The architecture figure and the 5G-only path, 20 s.
2. `tools/demo-up.sh` and `check.sh` ALL OK, sped up.
3. QGC: arm, take off, mission, 60 s.
4. A terminal on the host: GTP-U on N3, and MAVLink only inside the tunnel. Use the `check.sh` capture lines.
5. The same flight with `--telemetry waypoints`. This is what the pilot sees under the standard's conditions.
6. Optional: a cell switch with T_HO = 300 ms (`tools/cellctl.py`), and what QGC shows during the gap. It is kept
   only if QGC shows something visible.

## Camera (optional; feasibility, 2026-12-19)

The drone image has the `x500_mono_cam` model (airframe 4010) and the Gazebo `GstCameraSystem` plugin. A throwaway
container, outside the testbed, gave these results:

| Question | Result |
|---|---|
| Renders headless? | yes: the camera image topic publishes frames |
| Stream out? | yes: H.264 over UDP to `127.0.0.1:5600`, about 78 kb/s with the drone on the ground |
| CPU cost | **about 570 % of a core** (software rendering), against 30 % for `x500` without a camera, on the 12-core lab host |
| Over the payload session (PSI 1)? | not tested yet. It would need a forwarder in the drone namespace, bound to the `10.60.x` address with a policy route, and `--video-listen 5600` in the relay |

The CPU cost rules the camera out of the minimum configuration (4 vCPU) and out of any measurement. It is possible
only as a demo on the lab host.
