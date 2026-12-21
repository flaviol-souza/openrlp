# Roadmap of the 5G emulation testbed for BVLOS drone C2

Dec 3, 2026 · @Flavio

> **Editor's notes (2026-12-04), not part of the original roadmap.** The body below is the roadmap as written on 2026-12-03. Since then: (1) M3.1 is done, with RLS control in its own class outside the data queue and its mean rate deducted, not with a priority class: a non-preemptive priority cannot remove a control frame already in transmission (see logbook, 2026-12-04); (2) the cell controller uses the `tc` CLI, not pyroute2 (pyroute2 0.9.5 and 0.9.7 fail with ERANGE when changing a netem rate); (3) the PX4 telemetry figure of ~593 kb/s was the cost on the `ran` link with an earlier filter; the MAVLink payload of the lab profile is 123.8 kb/s, and the v1 default profile is now `waypoints` (1.08 kb/s); (4) `overhead.md` is in `tools/`, not `docs/`.

## Goal and scope

The testbed emulates a 5G network with an abstract radio, over which simulated drones (PX4) exchange C2 and payload with a ground station. It exists to measure whether the network, preparing from the flight plan and acting on the KPI, keeps the command link within requirement R with a violation probability ≤ ε, spending fewer resources than a permanent reservation.

**What the testbed must demonstrate** (one thesis contribution per row):

| Contribution | What the testbed provides |
| --- | --- |
| C2 — degradation | Distribution of KPI worsening (M\_H) per background-load class |
| C3 — thresholds θ with guarantee ε | Violation of R below ε with θ₁ (request QoS) and θ₂ (switch cell), against the baselines |
| C4 — preparation from the plan, and scale | Resource cost and drones per cell against permanent reservation and against reacting only at R |

C1 (translation of SAIL and control mode into R and ε) is analytical and does not depend on the testbed; it only supplies the values of R and ε used in the experiments.

**Out of scope:**

- Real physical layer, MAC and radio scheduler (the radio is abstract, see Architecture).
- O-RAN, RIC and xApps.
- Real USS and DSS: the USS is a script that sends the operational intent.
- Route deviation and attacks; wind enters only as variation in flight timing.

**Engineering principle:** each piece exists because it feeds a measurement. What does not feed a contribution does not go in.

## v1 scope and done criteria

v1 is the tool that goes to the SBRC 2027 Tools Track (Salão de Ferramentas): real drone C2 over a real 5G core, a trace-driven abstract radio, cells with cell switch, and a validated C2 KPI. Background load, the θ thresholds and the USSF are left out: they belong to the thesis, not to the tool.

| In v1 | Milestone | Status |
| --- | --- | --- |
| Host, 5G core, drone over 5G, validated probe, trace-driven radio | M0–M3 | Done |
| RLS control (heartbeats and SI) in a priority class | M3.1 | Done (2026-12-04): a separate class outside the data queue ("bypass"), not strict priority (logbook 2026-12-04) |
| K cells and cell switch (H0), no load | M4a | Done with known limitations (2026-12-14) |
| C2 interruption during a cell switch (one-way streams, survival time, modelled signal) | Step C | Done (2026-12-15) |
| Signal-triggered switch: a cell plan compiled from a modelled flight under 3GPP rules (A3), run by the same actuator | Signal trigger | Phases 0–3 done, V2' passed (2026-12-16). Claim S (handovers only): its offline viability check gave STOP, so after v1 (logbook 2026-12-21). Phase 4 (RLF, OUTAGE) and Experiment E: after v1 |
| Pluggable load interface, validated only with constant UDP | M4c | Not included in v1 (optional; left out of the scope, 2026-12-19) |
| Demo mode with QGroundControl | Demo | Done (2026-12-19, items 10 and 10b) |
| Artifact package: badges README, evaluation VM, minimal test | Artifact | Done (2026-12-18/19, items 4–8) |

**Outside v1:** load models (crowd or another requested by the co-advisor, M4d); application profiles from TS 22.125 and SAIL (C1, M4b); θ₁ (M5), θ₂ (M6) and USSF (M7); more than one drone; payload video.

**v1 done criteria** (all must pass; whatever does not pass leaves the scope instead of delaying the delivery):

*Operation*

- [x] On a clean Ubuntu 22.04 VM: `git clone --recurse-submodules`, host preparation, `up.sh` and `check.sh` with ALL OK, with no manual intervention, in under 60 min including downloads. *2026-12-18: PASS in about 10 min 20 s on a clean 4 vCPU / 8 GB VM (QEMU/KVM). The only manual step is the reboot after the HWE kernel, followed by running the same command again, as written in the README (logbook, item 4 CLOSED; `data/manifests/install/`).*
- [x] `check.sh` verifies: C2 only over 5G, `ran` network with RLS only, `tc` only on `ran` and `ifb0`, N3 and UPF without shaping, 2 PDU sessions, all containers without restarts. *Every one of these checks is in `compose/check.sh`, along with "ue and gcs share no network", "UPF without NAT" and "0 clear-text MAVLink on the ue eth0"; `ALL OK` on the clean VM (item 4).*
- [x] Smoke test: heartbeat, position, arm and take off. *2026-12-18: it also hovers, lands and disarms over the 5G C2 session (logbook, item 3; `images/gcs/smoke_test.py`).*

*Validation (the paper's results)*

- [x] Probe: instrument noise by loopback and cross-check with TIMESYNC under a known perturbation. *2026-12-04 (M2):*
  - *loopback p99 is 0.12 ms, against 0.94–1.04 ms for the testbed;*
  - *under an injected netem delay, the probe and MAVLink TIMESYNC differ by less than 0.04 ms (run `m2_crosscheck_2026-12-04`, logbook 2026-12-04).*
- [ ] Capacity step: 5 repetitions on at least 2 boots, mean error within ±2% at each step. *2026-12-19: **not met**, recorded as a known limitation (README, claim L).*
  - *The 5 repetitions were run on each of 2 boots.*
  - *Boot 1 passed; boot 2 failed by 0.05 points at step 3 (−2.05 %), as pre-registered (logbook, item 8).*
  - *What the paper claims instead: every step of the 10 runs is within ±10 % of the prediction.*
- [x] Separate RLS control: at the 100 kb/s step, the points behind a heartbeat drop to near zero and p99 is close to the predicted value. *2026-12-04, interleaved on one boot (`m3_ctl_2026-12-04_{1..5}`):*
  - *points behind the UE heartbeat: 0 in bypass, against 27–28 shared;*
  - *p99 at 100 kb/s: 32.24–32.76 ms in bypass, against 37.1 ms shared;*
  - *about 0.3–0.7 ms above the median (logbook 2026-12-04, "RLS control outside the data queue").*
- [x] Isolation between cells: under a capacity step in cell B (with traffic), cell A's C2 RTT is equivalent within ±0.5 ms at p50 and p99 (TOST, 90% CI, 10 balanced step-vs-sham pairs, one boot, `data/manifests/m4a_iso3_2026-12-12_verdict.txt`). *Rewritten 2026-12-12: the original wording ("does not change ... beyond the noise") is a test of no difference, which failed twice for design reasons (logbook 2026-12-05 and 2026-12-07); the claim is equivalence within a stated margin, not "B does not affect A".*
- [ ] Cell switch: same IP before and after; measured interruption within ±10% of the configured T\_HO (probe at 200 Hz); RTT starts following the capacity of the new cell; 5 repetitions. *2026-12-14: **not met**, recorded as a known limitation (README). Same IP, no RLF and the drop behaviour passed the functional check (step 3); the measurement (step 4) passed at T_HO = 300 ms for the interruption, failed at 100 ms in 1 of 10 switches (115 ms) and failed the RTT mean tolerance (logbook 2026-12-14).*
- [x] C2 interruption at a cell switch (step C, added 2026-12-15 after the M1 review "R->SAIL"): pre-registered design (two one-way streams at 200 Hz; T_HO 0, 100, 300 ms; stick and waypoints; 40 switches per cell; 2 new boots; Clopper-Pearson 95%). Every one of the 24 cells equals the pre-registered prediction. The instrument is validated (320 of 320 switch-directions in [window, window + 10 ms]). A switch with no drop does not interrupt the C2, and a −100 dBm signal monitor stays silent (`data/manifests/m4a_gap_c1_boot2_aggregate.md`).
- [x] Every outlier point classified; the unexplained ones below 1% of the samples and listed. *2026-12-19: `tab_outliers.{csv,tex}`; max 0.24 % per run, 0.076 % pooled, over the 10 claim-L runs on 2 boots (logbook, item 9).*

*Reproducibility and artifact (badges D, F, S and R)*

- [x] Each dataset of the paper in a tagged release, with SHA-256 checked after download. *2026-12-19: `tools/fetch-data.sh`, `data/releases.sha256` (logbook, item 6).*
- [x] README following the artifact committee's template, with the security section (privileged containers, docker group). *2026-12-19: `README.md` (CTA 2026 template), checked by `tools/readme-check.py` (logbook, item 7); in English since 2026-12-19, with the template's section headings kept verbatim.*
- [x] One command reproduces each figure of the paper from the raw data. *2026-12-19: `tools/reproduce.sh`, gate PASS from a fresh clone (`docs/REPRODUCE.md`).*
- [x] Third-party licenses verified. *2026-12-19: `THIRD_PARTY.md`; data under CC BY 4.0 (`LICENSE-DATA`).*

*Demo and paper*

- [x] Demo mode with QGroundControl, in a separate profile; the normal `check.sh` still passes. *2026-12-19: `tools/demo-up.sh` / `demo-down.sh`, the QGC relay in `gcs` (the C2 stays on 5G) and the live monitor `tools/demo/c2-monitor.py`.*
  - *`check.sh` passes during the demo and after `demo-down`.*
  - *Measuring tools refuse to run while the demo is on.*
  - *The owner accepted it with QGC on screen (logbook, items 10 and 10b; `docs/demo.md`).*
- [ ] Demo video.
- [ ] Related work surveyed and the tool's difference written down.
- [ ] Paper reviewed by the advisors.

**Deadline:** the 2027 call has not been published yet. The working hypothesis is a submission between February and March 2027, with v1 frozen (tag `v1.0`) two weeks before.

## Architecture

The 5G core and the gNB are real at the protocol level; only the radio is abstract, as one `tc` queue per cell inside the gNB node.

![Testbed architecture](img/architecture.svg)

The decision stays with the network, in three steps: the USSF (in the core) prepares from the plan, the edge acts on θ₁ and the cell controller acts on θ₂. The USS only sends the operational intent. To the core, all cells belong to a single gNB; that is why the cell switch (H0) does not appear in the signalling.

## Software stack and versions

Everything is open software; Open5GCore was left out for lack of a license. Pin the version of each item in `VERSIONS.md` as soon as it works (tag or commit).

| Function | Software | Where it runs | Note |
| --- | --- | --- | --- |
| Topology | Docker Compose with 3 networks: `ran`, `privnet`, `dn` | Host | Containernet was dropped |
| 5G core | free5GC v4.3.0 (submodule `third_party/free5gc-compose`) | Containers | The UPF depends on gtp5g 0.9.5 in the host kernel (DKMS) |
| gNB | UERANSIM `nr-gnb` (image v4.3.0) | gNB container | Real N2 and N3; radio simulated over UDP/4997 |
| Drone UE | UERANSIM `nr-ue` | `ue` container | 2 PDU sessions: C2 in pool 10.61, payload in 10.60 |
| Autopilot and physics | PX4 v1.18.0 SITL + Gazebo Harmonic, headless | `drone` container, on the `ue` network | `GZ_IP=127.0.0.1` so Gazebo does not use `ran` |
| Abstract radio | `tc`: HTB divides the cells, `netem rate` on the leaf (serialization and queue), IFB for the uplink | gNB container | Trace-driven controller uses the `tc` CLI (pyroute2 0.9.5 fails when changing the netem rate) |
| Measurement GCS | MAVSDK 3.17.4, `c2probe.py`, pymavlink (TIMESYNC) | `gcs` container, on `dn` only | Used in all experiments |
| Demo GCS | QGroundControl | Host, `demo` profile | Never on during measurements: it changes the C2 traffic |
| Capacity traces | Synthetic in v1; Stage A generator (TR 36.777) later | Offline |  |
| Capture and diagnostics | tcpdump/tshark, `m3-outliers.py` | Host and `gcs` | Every outlier point is classified |
| Data | Manifests with SHA-256 in git; raw data in GitHub releases; Zenodo at publication | — | See `docs/DATA.md` |
| Background load | iperf3 or D-ITG | After v1 | Pluggable interface in M4c |
| Radio validation | ns-3 + 5G-LENA | After v1, optional | Only to check the abstraction at a few points |

What the team develops is in the section Components to develop.

## Host requirements

The environment needs a Linux kernel under our control: native Linux or a full Linux VM. WSL2 and Docker Desktop will not do, because the gtp5g module requires loading a module into the host kernel.

| Item | Value | How to check |
| --- | --- | --- |
| System | Ubuntu 24.04 LTS, x86\_64 (plan B: 22.04) | `lsb_release -a`, `uname -m` |
| Kernel | 5.4 up to 7.0.x (24.04's 6.8 is covered) | `uname -r` |
| gtp5g module | v0.9.5, the version required by free5gc-compose | `lsmod \| grep gtp5g` |
| SCTP (used by N2) | Loaded | `sudo modprobe sctp && lsmod \| grep sctp` |
| CPU with AVX | Required by free5GC's MongoDB | `grep -c avx /proc/cpuinfo` > 0 |
| Docker Engine + Compose v2 | Installed from the official documentation | `docker compose version` |
| Resources for 1 drone | 8 vCPUs, 16 GB RAM, 80 GB disk (estimate) | `nproc`, `free -g` |

Each extra drone (PX4 + Gazebo) is heavy; the 20-drone scenario probably needs a server. In a VM, reserve dedicated vCPUs, because scheduling noise contaminates latency measurements.

## Milestones

Milestones M0 to M3 are done, with commits, data releases and a logbook entry. Everything runs in `docker compose` with separate networks (`ran`, `privnet`, `dn`). Containernet was dropped: the cells are queue classes in the gNB node, not different network paths.

1. **M0 — Host and repository.** Done: gtp5g in DKMS, versions pinned, free5gc-compose submodule.
2. **M1 — Core and first UE.** Done: PDU sessions, subscribers provisioned by code.
3. **M2 — Drone over 5G and validated probe.** Done: MAVLink only inside GTP-U, isolation by topology, probe with verified rate and cross-checked with TIMESYNC (release `data-m2`).
4. **M3 — Trace-driven abstract radio.** Done: step 1 Mb/s → 100 kb/s → 1 Mb/s, 5 repetitions, mean error from −0.4% to +0.3%.
5. **M3.1 — RLS control in a priority class** (v1).
   - Done when: at the 100 kb/s step, the points behind a heartbeat drop to near zero and p99 is close to the predicted value.
6. **M4a — Cells and cell switch, no load** (v1).
   - Done when: the v1 criteria for isolation between cells and for cell switch pass.
   - State (2026-12-14): done with known limitations. Isolation shown as equivalence within ±0.5 ms; the cell-switch measurement of step 4 did not meet all criteria (README, known limitations).
6b. **Step C — C2 interruption during a cell switch** (v1, added 2026-12-15 after the M1 review "R->SAIL").
   - It measures the event that matters for safety: the C2 without a message for longer than R + T_s, at the application, in both directions. Packet delay, PDB, PER and 5QI are not used as criteria.
   - Done (2026-12-15): all 24 pre-registered predictions hold; the instrument is validated; release `data-stepC`; figures by `tools/figures/make_all.py`.
7. **Demo — QGroundControl** (v1).
   - Done when: QGC shows the drone, arms and takes off through demo mode, and the normal `check.sh` still passes.
8. **Artifact v1** (v1).
   - Done when: the v1 reproducibility criteria pass and the tag `v1.0` is created.
9. **M4c — Pluggable load interface** (optional in v1).
   - Done when: the delay rises in the cell with constant UDP and does not change in the other.
10. **After v1:** M4b application profiles (C1), M4d load models, M5 θ₁, M6 θ₂, M7 USSF and M8 experiment automation.

Order until submission: M3.1 → M4a → step C → test on a clean VM (the biggest artifact risk, hence early) → demo → paper. M4c is included only if there is time left. *2026-12-15: M3.1, M4a and step C are done; the next item is the clean-VM test.*

## Components to develop

There are five own components; the rest is configuration of ready-made software. The interfaces below are the initial contract and may change until M5.

| Component | Language | Receives | Does | Sends | Milestone |
| --- | --- | --- | --- | --- | --- |
| **USSF** (new network function) | Go, reusing free5GC's OpenAPI models and NRF client | Operational intent from the USS (route, times, R, ε) over REST | Registers with the NRF; computes the windows per cell (± δ); schedules preparation and release | Session requests with QoS to the PCF (Npcf\_PolicyAuthorization); schedule to the cell controller | M5, M7 |
| **Edge agent (θ₁)** | Python | C2 KPI (MAVLink delay measured at the UPF) | Compares the KPI with θ₁ of the current load class | QoS request to the USSF/PCF; events to the log | M5 |
| **Cell controller** | Python + pyroute2 | Edge KPI, capacity and feasibility of each cell (trace), N2 session-modification messages | Maintains the per-cell queues; applies the requested QoS; performs switches due to mobility and to θ₂ | `tc`/nftables rules; events to the log | M4, M5, M6 |
| **USS script** | Python | Scenario file (route, times, application) | Sends the operational intent | REST to the USSF | M7 |
| **Experiment orchestrator** | Python | Experiment configuration file | Brings up the topology, starts the flight, the load and the captures; stops and collects | Standardized results folder | M3 onward, complete in M8 |

**Common event schema** (all components write in the same format, one JSON line per event): `t` (host clock, in ns), `componente`, `drone_id`, `celula`, `evento` (for example `kpi`, `theta1_cruzou`, `qos_pedido`, `qos_aplicado`, `troca_mobilidade`, `troca_theta2`, `janela_inicio`, `janela_fim`) and `valor`.

⚠ free5GC's NEF lists only Traffic Influence; the QoS session service (AsSessionWithQoS) is not ready. That is why the USSF calls the PCF directly, as a specialized UAS NF would.

## Repository structure and conventions

The repository is `openrlp` on GitHub (OpenRLP; renamed on 2026-12-21, see `logbook.md`), with a flattened root and free5gc-compose as a submodule. Raw data stays out of git; the manifests with SHA-256 stay in.

```
openrlp/
  README.md  README.en.md  VERSIONS.md  THIRD_PARTY.md  logbook.md  LICENSE  LICENSE-DATA
  host/              kernel modules (gtp5g in DKMS, sctp), power mode
  compose/           compose override, UE and gNB configs, subscribers, up/down/check
  images/            Dockerfiles: drone (PX4 + Gazebo), gcs (MAVSDK, capture)
  tools/             c2probe, radio controller, analysis, outliers, hashes, data packs
  third_party/       free5gc-compose (submodule, never edited)
  data/manifests/    SHA256SUMS, metadata and summaries of each run
  docs/              plan, DATA.md, overhead.md
  results/           raw output per run (outside git; published in releases)
```

**Conventions:**

- Each run records the configuration used, the repository commit and `VERSIONS.md` together with the results.
- Every version change of a ready-made component goes into `VERSIONS.md` and the logbook.
- Own code has minimal tests for the decision logic (θ₁, θ₂, windows), separate from the infrastructure.
- Event and column names follow the common event schema.

## Measurement, reproducibility and quality

The thesis measures latency tails, so the environment's own noise must be known before any conclusion about the network.

- **One time base:** all captures and events use the clock of the host where everything runs. No comparing clocks of different machines.
- **C2 KPI:** MAVLink round-trip delay, measured at the UPF (edge side). tcpdump on N3 confirms the traffic went through GTP-U.
- **No-load baseline:** for each host configuration, measure the RTT with no load and no `tc` before the experiments. It is the noise floor.
- **Health of each run:** record Gazebo's real-time factor and the CPU usage; a run below the agreed limit is discarded and noted.
- **Seeds and repetitions:** each configuration runs with fixed seeds; comparisons between strategies use the same seeds (paired comparison).
- **Calibration separate from testing:** the traces used to calibrate θ₁, θ₂ and δ are never the ones used to measure the violation.
- **Artifact:** the repository must let another person reproduce a plot from one command and a results folder.

## Risks and pending checks

For v1, the biggest risk is no longer technical: it is installation on a clean machine by the artifact evaluator, because gtp5g requires a kernel module and privileged containers.

| Risk | Impact | Mitigation | When |
| --- | --- | --- | --- |
| Evaluator cannot install (kernel module, privileges) | Loses badges F and R | Ready VM or instructions tested on a clean VM; minimal test under 30 min | Right after M4a |
| RLS control in the data queue dominates the tail | Tail reflects the emulator, not the network | Priority class for RLS control (M3.1) | Before M4a |
| Cell switch with an interruption different from the configured one | H0 validation fails | Measure with the probe at 200 Hz; check in the capture | M4a. *2026-12-15: in step C, D followed the effective drop window + about one period in all 320 switch-directions; in step 4, one `tc` call took up to 25 ms (README).* |
| Variation between runs larger than the measured effects | Comparisons without significance | Repeated, interleaved runs; at least 2 boots | Always |
| Unexplained points in the tail | Reviewer questions the instrument | `m3-outliers.py`; record per-process load during the trace | Always |
| Tool's difference unclear (free5GC + UERANSIM is already common) | Rejection at the Tools Track | Survey related work; highlight real C2, trace-driven radio and validated instrument | Before writing the paper |
| 2027 call deadline earlier than expected | Scope does not fit | Cut M4c and the demo first; never cut validation or the artifact | Follow the SBRC 2027 site |
| Version update breaks the environment | Rework | Digests and tags pinned; image manifests | Always |

## Deferred decisions and glossary

These decisions do not change v1 and are left for after it:

- [ ] Load model: crowd or another type requested by the co-advisor (M4d).
- [ ] Application profiles: control mode from TS 22.125 and SAIL defining the C2 traffic and the pair (R, ε) (M4b, C1).
- [ ] PX4 telemetry profile for the experiments with load (currently about 593 kb/s on the uplink).
- [ ] QoS granularity: only the C2 flow or the whole drone.
- [ ] Main calibration method (conformal) and the role of EVT as a complement.
- [ ] Maximum drone scale on the current host.

**Glossary**

| Term | Meaning |
| --- | --- |
| C2 | Command and control link between the ground station and the drone |
| R | Requirement on the C2 KPI (for example, maximum latency) |
| ε | Tolerated probability of violating R |
| M\_H | Largest KPI worsening within the time H that an action takes to take effect |
| θ₁ | KPI threshold that triggers the request for more QoS (edge agent) |
| θ₂ | KPI threshold that triggers the switch to a prepared cell (cell controller) |
| δ | Slack of the preparation windows, to absorb flight-timing variation |
| T\_act | Time between the QoS request and the effect on the queue |
| T\_HO | Traffic interruption during the cell switch |
| H0 | Cell switch within the same emulated gNB; the core does not see it |
| USSF | The thesis's new network function, in the style of the UAS NF: receives the plan and prepares the network |
| UPF, PCF, SMF, NRF, NEF | 5G core functions: user plane, policy, session, catalogue, exposure |
| N2, N3 | gNB–core interfaces: control (NGAP over SCTP) and data (GTP-U) |
