# OpenRLP: Checking Drone C2 Requirements under 5G Handover Interruptions

**Required C2 Link Performance (RLP)** is the concept published by JARUS in 2016 (*Required C2 Link Performance (RLP) concept*) for the performance a drone's command-and-control (C2) link must deliver. OpenRLP checks drone C2 against RLP-style requirements: it replays 5G handover interruptions with controlled timing and duration over a real 5G core, and checks each one against a C2 requirement fixed before the measurement.

**Roadmap in three verbs:** *check* (v1: interruptions set by a script, checked against R + T_s) → *predict from the signal* (after v1: cell switches compiled from a modelled 3GPP signal) → *prepare and act* (thesis: the network prepares from the flight plan and acts on the KPI).

> Full reference, with every detail of the measurements: [`README.en.md`](README.en.md). This README follows the template of the SBRC artifact committee (CTA); its section headings are kept in Portuguese, exactly as in the template.

**Paper:** *OpenRLP: Checking Drone C2 Requirements under 5G Handover Interruptions*.

**Abstract (draft).** Drone operations beyond visual line of sight (BVLOS) depend on a command-and-control (C2) link with known latency and availability. This artifact is a testbed that connects a simulated drone (PX4 SITL + Gazebo) to a ground control station (GCS) **only** through the user plane of a real 5G core (free5GC) and a simulated RAN (UERANSIM). The radio is abstract: one `tc` queue per cell, driven by a capacity trace. The testbed measures C2 delay and interruption at the application layer, with validated instruments. The artifact checks two claims of the paper:
- **(L)** the abstract radio determines the C2 delay: every step is within ±10 % of the prediction, over 10 runs and 2 boots;
- **(I)** a cell switch with a drop of duration T_HO interrupts the C2 for D within [effective drop window, window + 10 ms], and the table of survival-time violations matches the prediction written before the measurements.

![Testbed architecture](docs/img/architecture.svg)

# Estrutura do readme.md

*(Structure of this README.)* The README follows the template of the SBRC artifact committee (CTA, 2026 instructions). Its sections are:

| Section (template name) | In English | Content |
|---|---|---|
| Selos Considerados | Badges considered | the four badges requested and where the evidence for each one is |
| Informações básicas | Basic information | hardware and software needed, architecture, repository layout |
| Dependências | Dependencies | pinned versions of everything used |
| Preocupações com segurança | Security concerns | risks for the evaluator and how to reduce them |
| Instalação | Installation | one command, from a clean Ubuntu 22.04 to `ALL OK` |
| Teste mínimo | Minimal test | a quick check that the installation works |
| Experimentos | Experiments | one subsection per claim (L and I), each with two paths: measure again, or regenerate the figures from the published data |
| LICENSE | License | licences of the code, the data and the third-party components |

Repository layout:

```
openrlp/
├── host/              kernel modules (gtp5g via DKMS, sctp, tc), CPU power mode, installer
├── compose/           compose override, UE and gNB configs, subscribers, up / down / check
├── images/            drone (PX4 + Gazebo), gcs (MAVSDK, capture), cell (radio controller)
├── tools/             c2probe, cellctl (radio), analysis, artifact test, data download, figures/, demo/
├── third_party/       free5gc-compose (git submodule, pinned to v4.3.0, never edited)
├── data/              SHA-256 manifests, release hashes, run metadata and aggregates
├── docs/              roadmap, data policy, reproduction, VM test, QGC demo, figures
├── results/           raw output per run (outside git; published as GitHub Releases)
├── VERSIONS.md        pinned versions, commits and digests
├── THIRD_PARTY.md     third-party licences
└── logbook.md         dated lab notebook: decisions, problems, fixes, measurements
```

# Selos Considerados

*(Badges considered.)* The badges considered are: **Available (SeloD), Functional (SeloF), Sustainable (SeloS) and Reproducible (SeloR).**

| Badge | Evidence in this repository |
|---|---|
| SeloD | public GitHub repository; data in GitHub Releases, with their SHA-256 versioned in git (`data/releases.sha256`); this README, with every section of the template |
| SeloF | one-command installer tested on a clean VM with the minimum configuration (4 vCPU, 8 GB): installation, `ALL OK` and a test flight in about 10 min; artifact test PASS in 12.7 min on the same VM (`logbook.md`, 2026-12-18 and 2026-12-19; `data/manifests/install/`, `data/manifests/artifact/`) |
| SeloS | code split by role (`host/`, `compose/`, `images/`, `tools/`), every script with a usage header; self-tests (`tools/artifact-evaluate-selftest.py`, `tools/perf-mode-selftest.sh`); every claim points to the script and the data behind it (section Experimentos, `docs/REPRODUCE.md`) |
| SeloR | `tools/reproduce.sh` regenerates every figure and table of the paper from the published data; tested from a fresh clone, with tables byte-identical to the lab's (`logbook.md`, 2026-12-19, item 6); `tools/artifact-test.sh` measures both claims again on the evaluator's machine |

# Informações básicas

*(Basic information.)* A simulated drone (PX4 SITL + Gazebo) talks to the GCS **only** through the 5G core (free5GC) and the simulated RAN (UERANSIM). The core and the gNB are real at the protocol level (N2, N3, N4, N6); only the radio is abstract.

- **The UE has no path to the GCS outside the 5G user plane.** There are three Docker networks: `ran` (UE ↔ gNB), `privnet` (core) and `dn` (UPF ↔ GCS). The `ue` is only on `ran`; the `gcs` is only on `dn`. The topology guarantees this.
- PX4 shares the network namespace of the `ue`, like an onboard computer behind a modem.
- The UE opens two PDU sessions: **C2** (`10.61.0.0/16`) and a reserved payload session (`10.60.0.0/16`).

**Hardware and operating system:**

| Item | Minimum: run the artifact | Recommended: measure |
|---|---|---|
| System | Ubuntu 22.04 (native or full VM), x86_64 with AVX. **WSL2 and Docker Desktop do not work**: `gtp5g` is a kernel module | same |
| vCPU | 4 (in a VM, CPU mode host-passthrough) | 8, dedicated |
| RAM | 8 GB | 16 GB |
| Free disk in `/var/lib` | 20 GB | 40 GB |
| Disk of a new VM | 60 GB | 80 GB |
| Network | internet access to download about 4.5 GB of images and packages | same |
| Secure Boot | off, or signed DKMS modules | same |

The minimum was tested, not estimated: a clean VM (QEMU/KVM, 4 vCPU, 8 GB, 60 GB disk) went from the first command to `RESULT: PASS` in about 10 minutes, kernel reboot included. With fewer than 8 dedicated vCPUs the testbed runs, but CPU contention between PX4, Gazebo and the core changes the latencies. This is why the pass bands of the artifact test are wider than the paper's (see Experimentos). On Ubuntu Server, the default LVM does not use the whole disk: `sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv`.

To **regenerate the figures** from the published data you only need bash, curl, tar, sha256sum and python3 with matplotlib and numpy, and about 1.9 GB of free disk. Neither Docker nor 5G is needed.

# Dependências

*(Dependencies.)* The installer installs everything (section Instalação). Exact versions, commits and image digests: [`VERSIONS.md`](VERSIONS.md).

| Component | Version |
|---|---|
| Ubuntu / kernel | 22.04.5 LTS / 6.8 HWE (`linux-generic-hwe-22.04`); `gtp5g` is built with gcc-12, the compiler of that kernel |
| Docker Engine / Compose | 29.6.2 / v2 (plugin v5.3.1) |
| free5GC (free5gc-compose) | v4.3.0 (submodule `third_party/free5gc-compose`) |
| gtp5g | v0.9.5 (DKMS, built in a container with gcc-12: `host/Dockerfile`) |
| UERANSIM | image `free5gc/ueransim:v4.3.0` |
| MongoDB | 4.4 (used by free5GC; requires AVX) |
| PX4 SITL + Gazebo Harmonic | v1.18.0, image `px4io/px4-sitl-gazebo:v1.18.0` (pinned digest) |
| MAVSDK-Python / pymavlink / pyulog | 3.17.4 / 2.4.50 / 1.4.0 |
| Kernel modules | `sctp`, `gtp5g`; `ifb`, `sch_htb`, `sch_netem`, `cls_u32`, `act_mirred`, `sch_ingress` for the radio |
| Analysis and figures (host) | python3 3.10, numpy 1.26, matplotlib 3.10 |

**Third-party resources:** no login or key is needed. Images come from Docker Hub; data comes from this repository's GitHub Releases. The apt and pip packages **inside** the images are not pinned by version; the installed lists are in `data/manifests/images/`.

# Preocupações com segurança

*(Security concerns.)*

- **Privileged containers.** The scripts in `host/` load kernel modules and write to `/sys` through privileged containers. Being in the `docker` group is equivalent to being root on the host. **Recommendation to the evaluator: use a disposable VM** (the tested procedure is in [`docs/vm-install-test.md`](docs/vm-install-test.md)) or a dedicated machine.
- **Kernel.** The installer may replace the kernel with HWE 6.8 (it asks for a reboot) and registers the `gtp5g` module in DKMS. On a daily-use machine this changes the system; again, prefer a VM.
- **Network.** The free5GC WebConsole (default login `admin/free5gc`) is published only on `127.0.0.1`. No testbed port is exposed outside the host.
- **Undo.** `./compose/down.sh --purge` removes containers, networks and the MongoDB volume; `./compose/clean-images.sh --yes --pulled` removes the images.

# Instalação

*(Installation.)* On a clean Ubuntu 22.04, as a regular user with sudo:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone --recurse-submodules https://github.com/flaviol-souza/openrlp.git
cd openrlp
./host/install-ubuntu2204.sh            # --preflight-only: only checks the machine, changes nothing
```

The installer:
1. checks the machine (Ubuntu 22.04, x86_64, no WSL, AVX, disk);
2. installs the HWE 6.8 kernel if another kernel is running, and **asks for a reboot: after it, run the same command again**;
3. installs `git curl python3 linux-headers-$(uname -r)` and Docker Engine with Compose v2;
4. adds the user to the `docker` group, and registers and loads `gtp5g`;
5. starts the stack (`compose/up.sh`, about 4.5 GB of images the first time), runs `compose/check.sh` and the test flight.

**Expected result:** the last line is `RESULT: PASS`, in about 10 min on a 4-vCPU VM. Each stage is timed in `results/install_<time>.log`. The stack is left running at the end.
- **After the installation, log out and log in again** (or `newgrp docker`): the current shell does not have the `docker` group yet.
- **Do not reboot the machine at this point.** If you do, first run `./host/load-modules.sh && ./compose/up.sh`.

# Teste mínimo

*(Minimal test.)* With the stack running (right after the installation, or after `./host/load-modules.sh && ./compose/up.sh`, about 3 min):

```bash
./compose/check.sh                               # under 1 min
docker exec gcs python3 /gcs/smoke_test.py       # about 30 s
```

**Expected result:**
- `check.sh` ends with `ALL OK` (exit code 0). It checks that:
  - the 17 containers run with no restarts;
  - the gNB completed NG Setup, and the UE has both PDU sessions;
  - the UE and the GCS share no Docker network;
  - the C2 session is the `10.61.0.0/16` one, with no NAT;
  - MAVLink appears only inside the GTP-U tunnel;
  - `tc` exists only on the gNB's `ran` interface.
- `smoke_test.py` prints `SMOKE TEST PASSED`: heartbeat, position, arm, take off to 5 m, hover, land and disarm, all over the 5G C2 session.

To stop: `./compose/down.sh` (it keeps the logs in `results/<run>/`).

# Experimentos

*(Experiments.)* Each claim has **two paths**:
- **(A) measure again** on the evaluator's machine: `tools/artifact-test.sh` runs both claims together, with a pass check fixed before any run (`logbook.md`, 2026-12-18);
- **(B) regenerate the paper's figures and tables** from the published data: `tools/reproduce.sh`, with no Docker and no 5G.

Measuring everything again with the paper's full protocol (30 runs over 2 boots for claim I) takes several hours and needs the recommended configuration. Path (A) is therefore a reduced version of the same measurements, and path (B) covers the paper's exact numbers. Map from figure to claim, release and runs: [`docs/REPRODUCE.md`](docs/REPRODUCE.md).

Path (A), both claims in one command:

```bash
tools/artifact-test.sh --dry-run    # only checks and shows the plan; runs nothing
tools/artifact-test.sh              # about 13 min (limit 30); stops the stack at the end
```

- **Resources:** the minimum configuration is enough (4 vCPU, 8 GB RAM), with about 1 GB of disk for the outputs.
- **Output:** `results/artifact_<UTC>/summary.txt` and `fig_artifact.svg`; the last line is `ARTIFACT TEST: PASS` or `FAIL`. An invalid run is kept as `DESCARTADA_<run>` and repeated once.
- **Configuration:** no file needs to be changed.

## Reivindicações #1 (L): the abstract radio determines the C2 delay

*(Claim #1.)* A capacity step in the cell (1 Mb/s → 100 kb/s → 1 Mb/s) changes the C2 delay by the value that serialization and queueing predict. The prediction comes from `tools/overhead.md`.

**(A) Measure again:** part (L) of `tools/artifact-test.sh` above (`tools/m3-step.sh`), about 3 min.
- **Passes when:** every step is within ±10 % of the predicted added delay.
- **Expected result** (4-vCPU VM, 2026-12-19): errors of +1.2 %, +0.9 % and +0.3 %, all within the band.

**(B) Regenerate the paper's figure and table:**

```bash
tools/reproduce.sh --only L         # about 120 MB of data, about 1 min
```

- **Output:** `results/figures/fig_step_delay.pdf` and `tab_step_delay.{csv,tex}`, from 5 repetitions on each of 2 boots: `m3_rep_2026-12-04_1..5` (release `data-m3`) and `m3_rep_2026-12-19_1..5` (release `data-m3b`), both with shared RLS control.
- **Expected result:**
  - **every step of the 10 runs within ±10 %** of the predicted added delay (extremes −6.1 % and +3.5 %);
  - mean error per step: boot 1 −0.43 %, +0.25 % and −0.39 %; boot 2 −1.04 %, +0.68 % and −2.05 %; all 10 runs −0.74 %, +0.47 % and −1.22 %.
- **Outliers** (`tab_outliers.{csv,tex}`, `tab_outliers_runs.csv`): every point with an RTT above the step median + 1 ms is classified from the `ran` capture and listed one per line.
  - Over the 10 runs, **at most 0.24 % of the samples per run are unexplained** (the roadmap criterion is < 1 %); 0.076 % overall.
  - The main cause is the UE heartbeat in the data queue (135 points per boot with shared RLS control). **It disappears in bypass mode** (0 points), the current default.
  - Boot 1 has no per-process load log, so its unexplained points are not reclassified.
- **Limitation, pre-registered and not met:** the criterion of a mean error within ±2 % **failed on boot 2** at step 3 (−2.05 %).
  - In the 1 Mb/s steps (3.1 ms), the error follows the median of the reference probe, measured separately before the step. That median ranged from 0.39 to 0.66 ms on this boot; the correlation is −0.9. This is the likely cause, identified after the verdict.
  - The 100 kb/s step (31 ms) had mean errors of +0.25 % and +0.68 % (`logbook.md`, 2026-12-19, item 8).

## Reivindicações #2 (I): a cell switch with a drop of T_HO interrupts the C2 for D within [effective drop window, window + 10 ms]

*(Claim #2.)* The interruption D is the largest gap between two received messages, in either direction, within ±2 s of a cell switch, measured with two one-way 200 Hz streams. A switch **violates** (R, T_s) if D > R + T_s, with R = 40 ms (stick mode) and survival time T_s ∈ {0, 100, 300, 1000} ms (3GPP TS 22.125 and TS 22.261).

**(A) Measure again:** part (I) of `tools/artifact-test.sh` above (`tools/m4a-gap-run.sh`, stick mode, T_HO = 0, 100 and 300 ms, 8 switches each), about 10 min, including starting the stack with the stick profile.
- **Passes when:** the violation table matches the paper's (8 switches per row), and each D is in [drop window, window + 20 ms] (D ≤ 20 ms for T_HO = 0). This band is wider than the paper's +10 ms, so that the test also passes on the minimum configuration; the +10 ms check is printed for information.
- **Expected result** (4-vCPU VM, 2026-12-19): D of 6.0–9.2 ms, 104.2–110.7 ms and 304.5–310.5 ms for T_HO = 0, 100 and 300 ms, and violations of 0/8, 8/8 and 8/8 at T_s = 0.

**(B) Regenerate the paper's figures and table:**

```bash
tools/reproduce.sh --only I         # about 160 MB of data, under 1 min
```

- **Output:** `results/figures/tab_violations.{csv,tex}`, `fig_violations.pdf`, `fig_residual.pdf` (+ `fig_residual.csv`) and `fig_signal_vs_gap.pdf`, from the 30 runs of step C over 2 boots (release `data-stepC`). The gap analysis is recomputed from the raw streams.
- **Expected result:** the 24 cells of the violation table equal the prediction written before the runs:

| Mode | T_HO | T_s 0 | T_s 100 | T_s 300 | T_s 1000 |
|---|---|---|---|---|---|
| stick (R 40 ms) | 0 ms | 0/40 | 0/40 | 0/40 | 0/40 |
| stick | 100 ms | 40/40 | 0/40 | 0/40 | 0/40 |
| stick | 300 ms | 40/40 | 40/40 | 0/40 | 0/40 |
| waypoints (R 1000 ms) | 0, 100, 300 ms | 0/40 | 0/40 | 0/40 | 0/40 |

All figures at once: `tools/reproduce.sh` (about 280 MB of data, about 1 min, 1.9 GB of disk). Each downloaded package is checked against the SHA-256 versioned in git and against the release's own, and each run against its manifest in `data/manifests/`; nothing is overwritten.

**Known limitations** (details in [`README.en.md`](README.en.md#known-limitations)):
- the radio is abstract (UERANSIM has no scheduler);
- step C covers one configuration, with no congestion and a modelled signal;
- stick mode is not conformant (the standard requires return video);
- 40 switches per cell characterise the interruption, but do not demonstrate a small failure probability.

## Demonstration with QGroundControl (optional, not a measurement)

QGroundControl, on the host, flies the drone **over 5G**. Telemetry and commands cross the 5G user plane to the GCS; a relay in `gcs`, after the UPF, connects the GCS to QGC, like a real ground station.

```bash
tools/demo-up.sh --telemetry waypoints-pilot --cells 2   # 1 Hz with flight state and attitude; 2 cells; takes off at ITA
python3 tools/demo/c2-monitor.py                         # live monitor beside QGC; buttons "Plan", "Long switch" and "Mode"
tools/demo-switch.sh plan                                # (or the button) 8 switches of 300 ms, the synthetic plan of step C
tools/demo-switch.sh long                                # (or the button) 1 long switch (COM_DL_LOSS_T + 2 s): PX4's reaction
tools/demo-down.sh                                       # afterwards: ./compose/up.sh && ./compose/check.sh before measuring
```

**Telemetry profiles:**
- `px4-default`: smooth display, not conformant;
- `waypoints-pilot`: 1 Hz, for the pilot;
- `waypoints`: the measured profile, with 3 messages; QGC does not show the flight state;
- `stick`: the stress profile at 40 ms, without video.

The monitor is **only a visual aid**: no claim comes from it. It shows:
- the serving cell and its modelled signal;
- the C2 gap, compared with R;
- the states PX4 reports, with their durations;
- the margin of each switch to R.

It also redraws any recorded run without a screen: `--save fig.pdf`. While the demo is on, every measuring tool refuses to run. Steps, acceptance criteria and the monitor test: [`docs/demo.md`](docs/demo.md).

![Demo monitor, redrawn from a recorded flight](docs/img/demo-monitor.png)

*A flight over 5G with the ITA home position (`waypoints-pilot` profile, mode waypoints, R = 1000 ms), redrawn with `--save`:*
- *eight 300 ms cell switches give gaps of 320 ms, all within R;*
- *one 12 s switch exceeds R, and PX4 enters failsafe and returns to land.*

# LICENSE

*(License.)*
- **Code:** MIT, see [`LICENSE`](LICENSE).
- **Data** (`data/` and the `data-*` releases): CC BY 4.0, see [`LICENSE-DATA`](LICENSE-DATA).
- **Third-party components** keep their licences: free5GC (Apache-2.0), gtp5g (GPL-2.0), UERANSIM (GPL-3.0, with a commercial licence required for commercial use), MongoDB 4.4 (SSPL), PX4 (BSD-3-Clause), Gazebo (Apache-2.0), MAVSDK-Python (BSD-3-Clause), pymavlink (LGPL-3.0), pyulog (BSD-3-Clause), tshark (GPL-2.0+), tcpdump (BSD-3-Clause). This repository redistributes none of them. Verified table, with the source of each licence: [`THIRD_PARTY.md`](THIRD_PARTY.md).
