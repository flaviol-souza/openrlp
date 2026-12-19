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

## Steps (item 10b: two cells and the monitor)

```bash
tools/demo-up.sh --telemetry waypoints-pilot --cells 2   # --home ita (default) | px4 | LAT,LON,ALT
python3 tools/demo/c2-monitor.py                         # live, in a narrow window beside QGC
tools/demo-switch.sh plan                                # 90 s: 8 switches of 300 ms at t = 10..80 s
tools/demo-switch.sh long                                # one switch with a window of COM_DL_LOSS_T + 2 s
tools/demo-down.sh
```

- **Telemetry `waypoints-pilot`.** 1 Hz: HEARTBEAT, GLOBAL_POSITION_INT, SYS_STATUS, EXTENDED_SYS_STATE and ATTITUDE.
  - Measured: **191 B/s of MAVLink payload, about 1.5 kb/s, 6.5 datagrams/s.** This is above the 84–140 B typical
    size of TS 22.125 for steer to waypoints. PX4 also sends some messages that were not requested, such as EVENT.
  - With the 3-message `waypoints` profile, QGC cannot show that the vehicle is flying. That is the profile used in
    the measurements, and it is not changed.
- **Two cells at 100 Mb/s each,** so the only effect of a switch is its drop window. The plan and the signal are the
  step C files: the trajectory is **synthetic**, and the flight in QGC does not cause the switches.
- **Home:** ITA, São José dos Campos, in front of the Computer Science building (-23.209581, -45.875311).
  - The altitude is 646 m. This is the elevation of the SBSJ airport, used as a **provisional** value.
  - The site is in controlled airspace next to the airport. Captions must say "simulation".
  - Measurements keep the PX4 default origin.
- **A downlink probe runs during the demo:** 50 Hz, 100 B, drone → GCS, about 40 kb/s. It is the claim I instrument,
  used only by the monitor's gap panel. Telemetry at 1 Hz cannot show a 300 ms gap against R = 1 s.

### Monitor (`tools/demo/c2-monitor.py`): a visual aid, not a measurement

Its four panels share one time axis:
1. The modelled serving-cell level, the "zig-zag" of step C.
2. The downlink receive gap against R + T_s. R comes from `tools/figures/common.py`.
3. The PX4 state, read from the relay's MAVLink log. A change first seen right after a switch window is drawn as an
   interval over the gap: the drop window discards messages, and HEARTBEAT and STATUSTEXT carry no drone timestamp.
4. One line per switch.

**Live window (since 2026-12-19, owner's T3):**
- Buttons **Plan (8 x 300 ms)** and **Long switch** run `tools/demo-switch.sh plan|long`, the same command as in a terminal. They are disabled while one runs, and the output goes to `demo_switch_<what>_<time>.txt` in the demo folder.
- **Mode** switches R between waypoints (1000 ms) and stick (40 ms) on the same data. The same 300 ms switch is green in one mode and red in the other.
- `cellctl` writes its logs only when a run ends. Until then, the monitor draws the **planned** switches and signal, dashed and marked "?", from the plan and the start instant that `demo-switch.sh` records. The logged values replace them when they appear.
- **How to read panel 2:**
  - the grey line at about 20 ms is the normal spacing of the probe (50 Hz), not a delay;
  - the large dots are the gap of each switch, green below R + T_s and red above;
  - the strip at the bottom gives the margin to R (+) or the excess over R (−).
- **Panel 1** has a band at the bottom: the serving cell over time. It comes from every switch log (plan, long, the return to cell 1), and the drop window of each switch is hatched. The zig-zag (modelled signal) exists only for plans; earlier plans in the same demo stay drawn.
- **Panel 2** draws the gap between received messages as a line: about 20 ms, with a spike at each switch.
- **Panel 3** draws the states the drone reports (armed, mode, landed) as bars, with their duration. The resolution is about 1 s: these messages are sent at 1 Hz in `waypoints-pilot`. PX4 texts are shown only for severity warning or worse. A cross-hatched box means the state changed somewhere inside a gap.
- While a switch runs, **Plan** and **Long switch** are greyed out, and the running one shows its progress (for example "Plan running… 29/90 s"). **Mode** stays active.
- A **Plan** started while the UE is in cell 2 (after a long switch) first returns it to cell 1, with no drop (T_HO = 0), and logs that switch.

The monitor draws only logged files (and the plan, until its log exists), so the live view equals the replay:

```bash
python3 tools/demo/c2-monitor.py results/demo_<stamp> --save fig.pdf
```

**Test (2026-12-19, logbook):**
- **T1, replay of the published step C run `m4a_gap_c1_stick_t300_1`:**
  - panel 1 matches the input of `fig_signal_vs_gap.py`: 900 ticks, the same 8 switch instants and the same t0;
  - the gap of each of the 8 switches equals `c2-gaps.py` to within **0.000 ms**, with independent code.
- **T2, headless demo run:**
  - the 300 ms switches give a gap of 320 ms, below R = 1 s;
  - the 12 s switch gives 12 020 ms, above R;
  - PX4 reported "Connection to ground station lost". The drone was on the ground and disarmed, so no failsafe
    action was taken.

### Earlier steps (item 10)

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
