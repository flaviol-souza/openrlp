# tools/

Most files here were written for one milestone of the project (`m3-*`, `m4a-*`) and are kept because a published run was made with them. **If you only want to install, test, reproduce or demonstrate the testbed, you need the first table only.** The milestone of each script is in its header comment and in `logbook.md`.

## Main path

| Task | Command | Notes |
|---|---|---|
| Artifact test (claims L and I, about 13 min) | `tools/artifact-test.sh` | gate: `artifact-evaluate.py`; README "Experiments" |
| Reproduce every paper figure and table from the published data | `tools/reproduce.sh [--only L\|I]` | downloads with `fetch-data.sh`; figure scripts in `figures/` (`make_all.py`); `docs/REPRODUCE.md` |
| One step-test run (claim L) | `tools/m3-step.sh` | analysis: `m3-analyze.py`, `m3-outliers.py` |
| One cell-switch interruption run (claim I) | `tools/m4a-gap-run.sh` | analysis: `c2-gaps.py`, `c2-gap-aggregate.py` |
| QGroundControl demo (not a measurement) | `tools/demo-up.sh`, `tools/demo-switch.sh`, `tools/demo-down.sh` | live monitor `demo/c2-monitor.py`, relay `demo/qgc-relay.py`; `docs/demo.md` |
| Cell controller (the abstract radio on the gNB) | `tools/cellctl.py` | called by the run scripts |
| Compile a signal-triggered cell plan (MODEL output) | `tools/signal-model.py compile --model signal-models/uma_av_3p5.yaml --seed N --out DIR` | spec `docs/specs/spec-disparo-por-sinal.md`; not used by any v1 claim |

## Self-tests (offline: no Docker, no testbed; run in CI)

`artifact-evaluate-selftest.py`, `c2-gaps-selftest.py`, `cellctl-selftest.py`, `m4a-r3-evaluate-selftest.py`, `m4a-selftest.py`, `m4a-v2-selftest.py`, `m4a-v2p-selftest.py`, `perf-mode-selftest.sh`, and `signal-model.py selftest`. Python needs `numpy`, `pyyaml` and `scipy` (`c2-gap-aggregate.py`, called by `c2-gaps-selftest.py`).

## Run bookkeeping

| Script | Use |
|---|---|
| `run-meta.sh` | metadata every run records |
| `hash-results.sh <run>` | SHA-256 manifest into `data/manifests/<run>/` |
| `pack-data.sh`, `fetch-data.sh` | pack a run for a GitHub Release; download and verify it |
| `image-manifest.sh` | what each locally built image contains |
| `quiet-session.sh`, `procload.py`, `perf-ab.sh` | measurement sessions alone on the host; host CPU load; CPU power-mode A/B |
| `readme-check.py` | README against the artifact committee template |
| `results-inventory.py` | read-only classification of `results/` (`docs/results-inventory.md`) |

## Milestone scripts (history; kept for the runs they produced)

| Milestone | Scripts |
|---|---|
| M2: probe and C2 cross-check | `c2probe.py`, `m2-crosscheck.sh`, `timesync_check.py`, `pcap-mavlink-summary.sh`, `telemetry-rate.sh`, `overhead.md` |
| M3: step test repetitions and second boot | `m3-repeat.sh`, `m3-aggregate.py`, `m3-boot2-session.sh`, `boot-compare.py`, `rls-types.py`, `pyroute2-netem-erange.py` |
| M4a: isolation between cells | `m4a-isolation.sh`, `m4a-isolation2.sh`, `m4a-isolation3.sh`, `m4a-stats.py`, `isolation-verdict.py` |
| M4a: cell switch, steps 3 and 4 | `m4a-step3-check.sh`, `m4a-step3-analyze.py`, `m4a-switch.sh`, `m4a-switch-session.sh`, `m4a-analyze.py`, `m4a-aggregate.py` |
| Step C sessions and signal plan | `m4a-gap-session.sh`, `signal-plan.py`, `plan_io.py` |
| Actuator regressions (phase 2) | `m4a-v2-check.sh`, `m4a-v2-analyze.py`, `m4a-v2p-check.sh`, `m4a-v2p-analyze.py`, `m4a-r3-session.sh`, `m4a-r3b-session.sh`, `m4a-r3-evaluate.py` |
| Signal trigger (after v1) | `signal_model_lib.py`, `signal-models/`, `s-viability.py` |

Input traces and plans for the run scripts (bandwidth steps, cell plans, the step-C signal, synthetic plans for the actuator gates) are in `traces/`.
