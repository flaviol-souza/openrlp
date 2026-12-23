# OpenRLP: Checking Drone C2 Requirements under 5G Handover Interruptions

**Required C2 Link Performance (RLP)** is the concept published by JARUS in 2016 (*Required C2 Link Performance (RLP) concept*) for the performance a drone's command-and-control (C2) link must deliver. OpenRLP checks drone C2 against RLP-style requirements: it replays 5G handover interruptions with controlled timing and duration over a real 5G core, and checks each one against a C2 requirement fixed before the measurement.

**Roadmap in three verbs:** *check* (v1: interruptions set by a script, checked against R + T_s) → *predict from the signal* (after v1: cell switches compiled from a modelled 3GPP signal) → *prepare and act* (thesis: the network prepares from the flight plan and acts on the KPI).

> This is the full English reference. The artifact README for the SBRC Tools Showcase committee, in the committee's template (section headings kept in Portuguese, as the template names them), is [`README.md`](README.md).

A reproducible 5G testbed for **command-and-control (C2) of BVLOS drones**, built for a PhD thesis at ITA.

A simulated drone (PX4 SITL + Gazebo) talks to a ground control station (GCS) **only through a real 5G core** (free5GC) and a simulated RAN (UERANSIM). The radio is abstract: one `tc` queue per cell inside the gNB node, driven by a capacity trace. The testbed measures C2 latency at the application layer with a validated probe.

> **Status (v1 in progress):** M0–M3 and M3.1 done: host, 5G core, drone over 5G, validated probe, trace-driven radio, RLS control kept out of the data queue. Next: M4a (K cells and cell switch, no load). Scope, criteria and plan: [`docs/roadmap.md`](docs/roadmap.md). Every step, problem and measurement: [`logbook.md`](logbook.md).

## Architecture

![Testbed architecture](docs/img/architecture.svg)

Solid boxes exist in v1; dashed boxes marked *(planned)* (USS, USSF, θ₁ edge agent, θ₂, background load) are outside v1. USSF is the thesis's own network function, not a 3GPP name. The core and the gNB are real at the protocol level (N2, N3, N4, N6); only the radio is abstract. A v1-only version, with the check D > R + T_s and the logs that feed it, is [`docs/img/architecture-v1.svg`](docs/img/architecture-v1.svg).

- **The UE has no path to the GCS except the 5G user plane.** Three Docker networks: `ran` (UE ↔ gNB radio link, UDP/4997), `privnet` (core, N2/N3/N4), `dn` (UPF ↔ GCS, N6). `ue` is only on `ran`; `gcs` is only on `dn`. The topology enforces this, not a route someone must remember.
- The PX4 container shares the network namespace of the `ue` container (`network_mode: service:ue`), like an onboard computer behind a modem.
- The UE opens two PDU sessions with fixed roles:

| Session | S-NSSAI | UE pool | Use |
|---|---|---|---|
| PSI 2 | SST 1, SD 112233 | `10.61.0.0/16` | **C2** (MAVLink, latency probe) |
| PSI 1 | SST 1, SD 010203 | `10.60.0.0/16` | payload (reserved) |

  The interface name (`uesimtun0/1`) changes between sessions, so scripts select the C2 interface by its pool prefix, never by name.
- The UPF does **not** NAT traffic from the UE pools to `dn`, so the GCS sees the drone's real IP (`10.61.x.x`).

## Requirements

| Item | Requirement |
|---|---|
| OS | Linux with a real kernel (native or full VM). WSL2 and Docker Desktop do **not** work: `gtp5g` is a kernel module. |
| Tested on | Ubuntu 22.04.5, kernel 6.8.0-149: lab host (12 vCPU, 31 GB RAM): install and artifact test PASS; a clean VM (4 vCPU, 8 GB RAM): install and artifact test PASS (`logbook.md`, 2026-12-19, closing run 4) |
| CPU | AVX (MongoDB 4.4 used by free5GC) |
| Disk | free space on the filesystem of `/var/lib` (Docker), see *Sizing* below. The Ubuntu **Server** installer's default LVM layout does not use the whole disk; extend it first: `sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv` |
| Kernel | the 22.04 HWE 6.8 kernel (`linux-generic-hwe-22.04`): `gtp5g` is built with gcc-12, the compiler of that kernel |
| Software | Docker Engine + Compose v2, `git`, `curl`, `python3`, `linux-headers-$(uname -r)`; gcc-12 and DKMS run inside a container (`host/Dockerfile`). `host/install-ubuntu2204.sh` installs all of it |
| Kernel modules | `sctp`, `gtp5g` v0.9.5; `ifb`, `sch_htb`, `sch_netem`, `cls_u32`, `act_mirred`, `sch_ingress` for the radio |

### Sizing (one drone)

| | Minimum: to run the artifact | Recommended: to measure |
|---|---|---|
| vCPU | 4 (x86_64 with AVX; in a VM, CPU mode host-passthrough) | 8, dedicated (in a VM, reserve them) |
| RAM | 8 GB | 16 GB |
| Free disk on `/var/lib` | 20 GB | 40 GB |
| Disk of a new VM | 60 GB (the OS takes about 7 GB) | 80 GB or more |
| What it gives | install, `ALL OK` and the smoke flight | the timing results of this repository |

The minimum is tested, not estimated. On 2026-12-18, a clean Ubuntu 22.04.5 server VM (QEMU/KVM, 4 vCPU, 8 GB, 60 GB disk) went from the first command to `RESULT: PASS` in about 10 minutes, including the kernel reboot. The install used about 9 GB of disk (see `logbook.md` and `data/manifests/install/`). The recommended column is the sizing for measurements. With fewer vCPUs, the stack still runs, but CPU contention between PX4, Gazebo and the core changes the latencies, so those timings are not comparable with ours. The installer stops below 20 GB free, and warns below the recommended values.

Exact versions, commits and image digests are pinned in [`VERSIONS.md`](VERSIONS.md). Change them only on purpose, and record the change in `VERSIONS.md` and `logbook.md`.

## Security note

The host scripts load kernel modules and change `/sys` through **privileged containers**. Membership in the `docker` group is therefore equivalent to root on the host. This is acceptable on a dedicated lab machine; on a shared host, agree on it with the administrator first. The free5GC WebConsole (default login `admin/free5gc`) is published on `127.0.0.1` only.

## Repository layout

```
openrlp/
├── host/              kernel modules (gtp5g via DKMS, sctp, tc modules), CPU power mode
├── compose/           compose override, UE and gNB configs, subscribers, up / down / check
├── images/            drone (PX4 + Gazebo), gcs (MAVSDK, capture), cell (radio controller)
├── tools/             c2probe, cellctl (radio), analysis, outliers, aggregation, data packaging, figures/
├── third_party/       free5gc-compose (git submodule, pinned to v4.3.0, never edited)
├── data/manifests/    SHA-256 manifests, run metadata, aggregates, image package lists (in git)
├── docs/              roadmap, execution plan, data policy, upstream issue drafts, figures
├── results/           raw output per run (git-ignored; published as GitHub Release assets)
├── VERSIONS.md        pinned versions, commits and digests
└── logbook.md         dated lab notebook: decisions, problems, corrections, measurements
```

Clone with the submodule:

```bash
git clone --recurse-submodules https://github.com/flaviol-souza/openrlp.git
# or, in an existing clone:
git submodule update --init --recursive
```

## Install on a fresh Ubuntu 22.04 (one command)

On a fresh Ubuntu 22.04 (native or full VM; see Requirements), as a normal user with sudo rights:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone --recurse-submodules https://github.com/flaviol-souza/openrlp.git
cd openrlp
./host/install-ubuntu2204.sh            # --preflight-only: check the machine, change nothing
```

The installer goes from the clean system to `ALL OK` and a smoke-test flight. It checks the machine (Ubuntu 22.04, x86_64, not WSL, AVX, disk), then installs the 22.04 HWE 6.8 kernel if another kernel runs (asks for one reboot; run it again afterwards), `git curl python3 linux-headers-$(uname -r)`, and Docker Engine with Compose v2 from Docker's apt repository. It adds you to the `docker` group (see the security note) and registers and loads `gtp5g`. Finally, it runs `compose/up.sh` (about 4.5 GB of images on the first run), `compose/check.sh` and the smoke test. Each stage is timed in `results/install_<time>.log`. The stack stays up at the end; stop it with `./compose/down.sh`. If the installer added you to the `docker` group, log out and back in first (or run `newgrp docker`): the shell you ran it from does not have the group yet. Afterwards, the Quick start below is all you need.

Never edit files inside `third_party/`. Our changes live in `compose/` and are layered over the submodule with `docker compose -f`. The free5GC NRF rewrites `cert/nrf.pem` inside the submodule at run time, so the submodule is marked `ignore = dirty` in `.gitmodules`.

## Minimal artifact test (about 15 minutes)

After the install, with the stack up, one command checks that this machine reproduces the **behaviour** behind the two claims of the paper. It ends in `ARTIFACT TEST: PASS` or `FAIL`:

```bash
tools/artifact-test.sh --dry-run    # preflight and plan only: nothing runs
tools/artifact-test.sh              # about 15 min (limit 30); stops the stack at the end
```

| Check | What it runs | Passes when |
|---|---|---|
| (L) the abstract radio sets the C2 delay | `tools/m3-step.sh`: 1 Mb/s → 100 kb/s → 1 Mb/s | every step within ±10 % of its predicted added delay |
| (I) a cell switch with a drop of T_HO interrupts the C2 for D within [effective drop window, window + 10 ms] | `tools/m4a-gap-run.sh`, stick mode (R = 40 ms), T_HO = 0, 100 and 300 ms, 8 switches each | the violation table of the paper (8 switches per row), and every interruption D within [drop window, window + 20 ms] (D ≤ 20 ms at T_HO = 0) |

The pass bands were fixed before any artifact run (`logbook.md`, 2026-12-18). They are wider than the paper's +10 ms so that the test also passes on the minimum sizing (4 vCPU); the +10 ms check is printed for information. An invalid run is kept as `DESCARTADA_<run>` and repeated once. Output: `results/artifact_<UTC>/summary.txt` and `fig_artifact.svg`. Artifact runs are not paper data. The gate is checked on synthetic data by `python3 tools/artifact-evaluate-selftest.py`.

### Where to test: the lab host or a clean VM

| Where | When | What runs there |
|---|---|---|
| **Lab host** | every day: each code change, the self-tests (`tools/artifact-evaluate-selftest.py`, `tools/perf-mode-selftest.sh`), the artifact test and every measurement | everything except a clean install |
| **Clean VM** at the tested minimum (4 vCPU, 8 GB; `docs/vm-install-test.md`) | only at a release point: a change to `host/install-ubuntu2204.sh`, to a Dockerfile or base image, or to the Ubuntu release, and before each version (v1, a submission) | install from `clean-os`, then `tools/artifact-test.sh`, on one pushed commit |

The VM exists because it differs from the lab host in ways the host cannot show: no `cpufreq` in sysfs, no AC power state, fewer cores, a fresh package cache. A fix for something only the VM showed is closed only by a VM run. The lab host is never used to measure while the VM runs.

## Quick start

```bash
# 1. Kernel modules (once per boot, or after a kernel update)
./host/dkms-register-gtp5g.sh           # once: DKMS registration
./host/load-modules.sh

# 2. Start everything: core, subscribers, cell controller, UE, drone, GCS
./compose/up.sh                         # ~2 min; PX4 needs another ~45 s

# 3. Run the checks
./compose/check.sh                      # prints "ALL OK" on success, exits non-zero otherwise

# 4. Smoke test over the 5G C2 session: heartbeat, position, arm, take off to 5 m, hover, land, disarm (~30 s)
docker exec gcs python3 /gcs/smoke_test.py      # prints "SMOKE TEST PASSED", exit code 0

# 5. Stop: saves the logs of the run to results/<run>/, then removes containers and networks
./compose/down.sh                       # --purge also drops the MongoDB volume (up.sh re-provisions)

# 6. Optional: remove this project's images (built images, their pinned base images, build cache), so the next
#    up.sh rebuilds everything from the Dockerfiles. Dry run by default; --pulled also drops free5GC and mongo.
./compose/clean-images.sh --yes
./tools/image-manifest.sh && git diff --stat data/manifests/images/   # after the rebuild: did apt/pip change?
```

apt and pip versions inside the images are not pinned. A rebuild from scratch can change them: between 2026-12-04 and 2026-12-18 gcc-12, libc6, grpcio and protobuf moved by patch releases. Rebuild only at a planned point (before a measurement campaign, or for the artifact test), never between the sessions of one campaign. Then record the manifests and note any change in `logbook.md`.

`up.sh` runs in three phases, because the subscriber must exist before the UE registers: (1) core and gNB; (2) subscriber provisioning; (3) cell controller, UE, drone, GCS. Options: `C2_CORE_ONLY=1`, `FREE5GC_SKIP_PROVISION=1`, `C2_PERF_MODE=1` (CPU performance mode), `C2_CPUSET_NET=4,5,10,11 C2_CPUSET_SIM=2,3,8,9` (pin the network path and the drone to separate whole physical cores; check `lscpu -e`), `C2_TELEMETRY_PROFILE=<profile>`.

## What `check.sh` verifies

- All 17 expected containers are running with no restarts; the gNB got the NG Setup response; the UE has both PDU sessions.
- `ue` and `gcs` share no Docker network, and a ping forced through the UE's `eth0` does not reach the GCS.
- The C2 session is the one in `10.61.0.0/16`, the route to the GCS goes through it, and the UPF does not NAT UE traffic toward `dn`.
- A capture shows **no** MAVLink in clear text on the UE's `eth0`, MAVLink on the C2 tunnel, and GTP-U (UDP/2152) on the host.
- `tc` exists only on the gNB `ran` interface and `ifb0`; N3 and the UPF are not shaped; the `ran` link carries only RLS.
- The CPU sets of the measurement containers are exactly the requested ones, and the drone applied the requested telemetry profile.

## Measuring C2 latency

The KPI is the C2 delay at the **application layer**, not ICMP. `tools/c2probe.py` is a UDP echo between the GCS (client) and the drone (server) at a fixed rate; each packet carries a sequence number and timestamps.

```bash
docker exec -d drone python3 /tools/c2probe.py server                 # inside the drone's namespace
docker exec gcs python3 /tools/c2probe.py client \
    --dst 10.61.0.1 --rate 25 --size 100 --duration 200 --out /results/<run>/probe.csv
```

- Message sizes follow 3GPP TS 22.125 Table 7.2-1: 100 B (steer to waypoints) and 24 B (direct stick steering).
- It reports RTT and both one-way delays (GCS→drone, drone→GCS) with p50, p99, p99.9 and max, plus loss. Timestamps use `CLOCK_MONOTONIC`, one clock for all containers (same kernel).
- **The probe checks itself:** it exits with code 3 if the achieved send rate is more than 5% off the requested one. A run that exits non-zero is invalid.
- **Calibrate first:** server and client in the same namespace over loopback (`--dst 127.0.0.1`) give the noise of the instrument alone.

Validation so far (all from tool output; details and data hashes in the logbook):

- **Probe vs real C2:** `tools/m2-crosscheck.sh` runs the probe and MAVLink `TIMESYNC` together. With +10 ms injected, both shift by 10.07 and 10.03 ms (p50). The capture shows the MAVLink only inside GTP-U.
- **Trace-driven radio:** `tools/m3-step.sh` (1 Mb/s → 100 kb/s → 1 Mb/s, RLS control shared), 5 repetitions on each of 2 boots.
  - Every step of all 10 runs is within ±10 % of the predicted added delay; the extremes are −6.1 % and +3.5 %.
  - Mean error per step: boot 1 (2026-12-04) −0.43 %, +0.25 %, −0.39 %; boot 2 (2026-12-19) −1.04 %, +0.68 %, −2.05 %.
  - Every outlier (RTT > step median + 1 ms) is classified from the `ran` capture and listed (`tab_outliers.csv`). At most 0.24 % of the samples of any run are not explained (roadmap criterion: < 1 %); pooled, 0.076 %. The main class, the UE heartbeat in the data queue (135 points per boot with RLS control shared), is gone in `bypass` mode (0 points).
  - The pre-registered ±2 % mean rule **failed on boot 2** at step 3; see *Known limitations* (`data/manifests/m3_rep_2026-12-0{4,19}_aggregate.md`, `m3b_2026-12-19_verdict.txt`).
- **RLS control out of the data queue:** sharing the queue, the p99 of the 100 kb/s step is 37.1 ms and 27–28 samples per run wait behind a UERANSIM heartbeat. With `--control bypass`, the p99 falls to 32.2–32.8 ms and that count goes to 0 (`data/manifests/m3_ctl_*_aggregate.md`).
- **Isolation between cells (M4a):** a capacity step in cell B leaves cell A's RTT equivalent within ±0.5 ms (p50 and p99, 90% CI, TOST, 10 balanced step-vs-sham pairs, one boot; `data/manifests/m4a_iso3_2026-12-12_verdict.txt`).
- **C2 interruption at a cell switch (step C):** see the next section.

## Measuring C2 interruptions (step C)

What matters for safety is how long the C2 link goes without a message, not only the delay per message (TS 22.261 §3.1, note 4: a service is unavailable when a message is not received within latency + survival time). The testbed measures this at the application, during cell switches. Packet delay to the UPF, PDB, PER and 5QI are not used as criteria.

- **Instrument:** two independent one-way streams at 200 Hz, GCS→drone and drone→GCS (`c2probe.py send` / `recv`). Each message carries a sequence number and its send time; the receiver logs the receive time. Both use `CLOCK_MONOTONIC`, one clock for all containers.
- **Interruption D:** the largest gap between two consecutive received messages, in either direction, within ±2 s of a switch (`tools/c2-gaps.py`). A switch **violates** (R, T_s) if D > R + T_s. This is the worst case: a C2 message sent at the start of the outage. R is 40 ms (stick) or 1000 ms (waypoints), from TS 22.125 Table 7.2-1. The survival time T_s ∈ {0, 100, 300, 1000} ms is an analysis parameter [H], so one run is analysed for every T_s without a rerun.
- **Two metrics, reported apart:** latency per message (p50/p99) and interruption (count and duration). They are never mixed in one plot without a legend that tells them apart.
- **Pre-registered design** (logbook 2026-12-15): T_HO = 0 (switch with no drop), 100 and 300 ms; modes stick (24 B, labelled "no video") and waypoints (100 B); 5 runs × 8 switches = 40 switches per condition and mode; 30 runs on 2 new boots, in random order with fixed seeds; two-sided 95% Clopper-Pearson intervals; the instrument is validated against the effective drop window of each switch.

Result (`data/manifests/m4a_gap_c1_boot2_aggregate.md`): every one of the 24 cells equals its prediction, written before the runs.

| Mode | T_HO | T_s 0 | T_s 100 | T_s 300 | T_s 1000 |
|---|---|---|---|---|---|
| stick, no video (R 40 ms) | 0 ms | 0/40 | 0/40 | 0/40 | 0/40 |
| stick | 100 ms | 40/40 | 0/40 | 0/40 | 0/40 |
| stick | 300 ms | 40/40 | 40/40 | 0/40 | 0/40 |
| waypoints (R 1000 ms) | 0, 100, 300 ms | 0/40 | 0/40 | 0/40 | 0/40 |

- **The model holds:** D ≈ effective drop window + about one send period. D was 104–111 ms at T_HO = 100 ms and 305–311 ms at T_HO = 300 ms. All 320 switch-directions fell inside [window, window + 10 ms], so the instrument is validated.
- **A switch without a drop does not interrupt the C2:** at T_HO = 0, D = 5.4–6.9 ms.
- **A signal-level monitor stays silent:** the modelled level of the serving cell never fell below −85.03 dBm, so a −100 dBm monitor never alerted, while the C2 was interrupted for up to 311 ms. Under this propagation model, a −100 dBm monitor alerts at a handover only if the cells are more than about 4.9 km apart.
- **Reach:** with 0/40 the upper limit is 8.8%. The design characterises the interruption; it does not demonstrate a small failure probability.

Figures are regenerated from the data with `python3 tools/figures/make_all.py` (output in `results/figures/`, plus `tab_violations.tex`).

### Abstract radio

One cell is one HTB class on the gNB's `ran` link, with a `netem rate R limit N` leaf that models per-packet serialization and the queue. Downlink is shaped on egress of the gNB `ran` interface, uplink on ingress through `ifb0`. Only RLS (UDP/4997) is shaped. `tools/cellctl.py` runs in the `cell` container (gNB network namespace) and follows a capacity trace every 100 ms; it exits with code 3 if its update rate drifts more than 5%.

RLS control (heartbeats, system information) is an emulator artifact. By default (`--control bypass`) it goes to its own class outside the data queue, and its mean rate (645 b/s down, 525 b/s up) is deducted from the data capacity. This is a simplification: real signalling has priority but still uses radio resources in every slot; the model keeps only its average share. `--control shared` reproduces the old behaviour. Overhead arithmetic and predictions: [`tools/overhead.md`](tools/overhead.md).

`tools/m3-outliers.py` explains every probe point above the step median + 1 ms from the `ran` capture (heartbeat, system information, UE side, `tc` update, or host load by a fixed criterion), or marks it "not explained". The host-load class is reported separately, with the base rate of its criterion over all samples.

### C2 telemetry profile

`C2_TELEMETRY_PROFILE` selects the MAVLink streams the drone sends to the GCS (`tools/telemetry/<profile>.txt`), derived from TS 22.125 Table 7.2-1. The applied profile and its file hash are recorded in every run's metadata.

| Profile | Use | Measured MAVLink payload |
|---|---|---|
| `waypoints` | **default in v1**: steer to waypoints, 84–140 B every 1 s | 1.08 kb/s |
| `stick` | stress test only, **not conformant**: direct stick requires video, which is not included | 22.1 kb/s |
| `px4-default` | debugging only: the PX4 SITL lab streams | 123.8 kb/s |

## Measurement conditions

- Always on AC power (the measuring scripts refuse to run on battery).
- No browser or other heavy application on the host during measurements. For the cleanest runs, start `tools/quiet-session.sh` from a plain terminal and leave the machine alone. It runs the CPU-isolation test (two CPU sets: network path and drone), the CPU power-mode blocks (`tools/perf-ab.sh`), the aggregates and the pinning verdict (`tools/isolation-verdict.py`, rule fixed in advance), all interleaved in the same boot.
- Comparisons between conditions use repeated runs (3 to 5 per condition), interleaved A, B, A, B in the same boot, and at least 2 boots for published results.
- Every run records host load per process (`tools/procload.py`), temperature, CPU frequency and governor, power source, container CPU sets and the telemetry profile.
- Every results table is produced by a tool (`tools/m3-aggregate.py`), never by hand. Runs with an instrument failure (probe or controller off rate, empty capture) are excluded and listed; failed results (step outside tolerance, radio link failure) stay in and are flagged.

## Data

Raw data (CSV, pcap) is not in git. SHA-256 manifests are in `data/manifests/`; raw files are GitHub Release assets; Zenodo at publication. See [`docs/DATA.md`](docs/DATA.md).

Every figure and table of the paper is rebuilt from the published data by one command, with every download checked against SHA-256 manifests in git; no Docker or 5G stack is needed:

```bash
tools/reproduce.sh            # or --only L / --only I; outputs in results/figures/
```

Figure → claim → release → run: [`docs/REPRODUCE.md`](docs/REPRODUCE.md).

## Adding a drone

Copy `compose/subscribers/drone-001.json`, change `ueId`, `permanentKeyValue`, `opcValue` and `gpsis`, and run `compose/provision-subscribers.sh`. Subscribers live in versioned files, never only in the MongoDB.

## Roadmap

| Milestone | Content | State |
|---|---|---|
| M0 | Host and repository | done |
| M1 | 5G core and first UE | done |
| M2 | Drone over 5G, validated probe | done |
| M3 | Trace-driven abstract radio | done |
| M3.1 | RLS control out of the data queue | done |
| M4a | K cells and cell switch (H0), no load | done, with known limitations |
| Step C | C2 interruption during a cell switch (one-way streams, survival time, modelled signal) | done |
| Signal trigger | Cell plan compiled from a modelled flight under 3GPP rules (A3) | phases 0–3 done, V2' passed; claim S (handovers only) after v1 (viability check STOP, 2026-12-21); phase 4 (RLF, OUTAGE) and Experiment E after v1 |
| Demo | QGroundControl demonstration profile | done |
| Artifact | Artifact README, evaluation VM, minimal test, tag `v1.0` | done; tag `v1.0` pending |
| M4c | Pluggable background-load interface | not included in v1 |
| After v1 | M4b application profiles, M4d load models, M5 θ₁, M6 θ₂, M7 USSF, M8 automation | planned |

## Known limitations

- The radio is abstract: UERANSIM has no scheduler, and the radio link is a UDP flow (port 4997) shaped with `tc`.
- RLS control is modelled by its mean rate only (see above). On the second boot of the capacity step (2026-12-19), the predicted step-2 shift from `bypass` (+0.185 ms) was not seen (−0.006 ms).
- Capacity step on 2 boots (item 8, pre-registered): every step of the 10 runs is within ±10 %, but the mean-error rule (±2 %) **failed on boot 2** at step 3 (−2.05 %). On the 1 Mb/s steps (3.1 ms), the error follows the median of the separate 20 s reference probe taken before the trace. That median ranged from 0.39 to 0.66 ms on boot 2 (sd 0.09 ms, against 0.02 ms on boot 1), with a correlation of about −0.9. This is the probable cause, found after the verdict. The ±2 % rule on a 3.1 ms step is ±0.06 ms, below the known run-to-run variation of the base RTT (about 0.1 ms).
- Cell switch (M4a step 4, H0 with drop, probe at 200 Hz, 5 runs per T_HO on 2 boots, 20 switches; `data/manifests/m4a_sw_r3_boot2_aggregate.md`): the acceptance criteria were **not all met**. The measured interruption was 300 ms in all 10 switches at T_HO = 300 ms, and 100 or 105 ms in 9 of 10 at T_HO = 100 ms; one switch lasted 115 ms because its `tc` calls took 13 to 25 ms instead of 2 to 4 ms. The effective drop window exceeds T_HO by about 2 ms (median), up to 11 ms. After a switch the RTT follows the new cell, but in the 2 Mb/s cell it was above the M3 prediction by up to 12% (0.19 ms on 1.57 ms), outside the ±2% mean tolerance used for the capacity step.
- Cell isolation is shown as equivalence within ±0.5 ms (p50 and p99, 90% CI, one setup: constant 1 Mb/s cell with a capacity step and a fixed UDP flow in the other cell), not as "no effect".
- Step C (C2 interruption) covers one setup only:
  - **no congestion:** cell utilisation ≤ 31.4%;
  - **modelled signal:** a synthetic trajectory with log-distance propagation (exponent 2.2 [H]); the PX4 vehicle does not fly it;
  - **stick without video:** the stick mode is not conformant (TS 22.125 note 5 requires video);
  - **worst-case violation:** a message sent at the start of the outage;
  - **reach:** 40 switches per cell characterise the interruption but cannot show a small failure probability.
- Ubuntu 22.04 is used instead of the planned 24.04 (same 6.8 kernel).
- Secure Boot must stay off, or DKMS-built modules must be signed. Keep `gcc-12` installed for DKMS rebuilds.
- `cell`, `drone` and `ue` share another container's network namespace (`network_mode: service:...`). If `ueransim` or `ue` restarts, the dependents lose their network; `check.sh` catches this by requiring zero restarts.
- Cells do not borrow from each other (`rate = ceil` per class), but the HTB classes are never the limit (1 Gb/s): the `netem` leaf of each cell does the limiting. The number of cells is capped at 9 (netem handle numbering).
- `pyroute2` 0.9.5 and 0.9.7 fail to change a `netem` rate (`ERANGE`); the controller uses the `tc` CLI (`docs/upstream/pyroute2-netem-erange.md`).

## License

- Code: MIT, see [`LICENSE`](LICENSE).
- Data (`data/` and the `data-*` release assets): CC BY 4.0, see [`LICENSE-DATA`](LICENSE-DATA).
- Third-party components keep their own licences, and none is redistributed by this repository: free5GC (Apache-2.0), gtp5g (GPL-2.0), UERANSIM (GPL-3.0; the upstream README requires a commercial licence for commercial use), MongoDB 4.4 (SSPL), PX4 (BSD-3-Clause), Gazebo (Apache-2.0), MAVSDK-Python (BSD-3-Clause), pymavlink (LGPL-3.0), pyulog (BSD-3-Clause), tshark (GPL-2.0+), tcpdump (BSD-3-Clause). Verified table: [`THIRD_PARTY.md`](THIRD_PARTY.md).
