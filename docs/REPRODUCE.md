# Reproduce the paper's figures and tables from the published data

One command, from a fresh clone, with no Docker, no 5G stack and no login:

```bash
tools/reproduce.sh                  # all figures and tables -> results/figures/
tools/reproduce.sh --only L         # claim L only (about 120 MB of data)
tools/reproduce.sh --only I         # claim I only (about 160 MB of data)
tools/reproduce.sh --dest /tmp/r    # somewhere else than results/
```

Needs `bash`, `curl`, `tar`, `sha256sum` and `python3` with `matplotlib`. It runs in about a minute plus the download.

## What it does

1. **`tools/fetch-data.sh`** downloads only the release assets the figures need. Each tarball is checked twice: against `data/releases.sha256`, which records in git what was published, and against the `.sha256` file published next to it. After unpacking, every run is checked file by file against its manifest, `data/manifests/<run>/SHA256SUMS`. A failed check stops the script before anything is written. Nothing already in `results/` is overwritten.
2. **Claim I only:** the gap analysis is recomputed from the raw one-way streams with the current `tools/c2-gaps.py`, into `<dest>/figures/c2gaps/`.
   - The `analysis/` directory shipped inside `data-stepC` was made by the 2026-12-15 version of that tool, before `e960fa5`, and is kept as published.
   - Recomputed from the same raw files, the lab copy and the published copy give identical analyses.
   - The two versions give the same violation table; some D values differ by up to about 0.2 ms, because the newer version assigns gaps to switch windows differently.
3. **`tools/figures/make_all.py`** draws every figure and writes every table. Nothing in them is typed by hand.

## Figures and tables of the v1 paper (claims L and I)

| Output (`results/figures/`) | Claim | Data release (assets) | Runs | What it shows |
|---|---|---|---|---|
| `fig_step_delay.{pdf,png}`, `tab_step_delay.{csv,tex}` | **L**: the abstract radio sets the C2 delay | `data-m3` (`data-m3-rep-1..5`) and `data-m3b` (`data-m3b-rep-1..5`) | `m3_rep_2026-12-04_1..5` (boot 1) and `m3_rep_2026-12-19_1..5` (boot 2) | added C2 delay per step of the trace 1 Mb/s → 100 kb/s → 1 Mb/s, measured against predicted (`tools/overhead.md`), with the ±10 % band. Recomputed from the raw probe files by `tools/m3-analyze.py`'s `analyze()` |
| `tab_outliers.{csv,tex}`, `tab_outliers_runs.csv` | **L**: every outlier classified and listed, < 1 % not explained per run (roadmap M3) | `data-m3` (rep, ctl) and `data-m3b` (rep, byp) | the 10 claim-L runs; the ctl and byp runs in descriptive columns | one row per outlier (RTT > step median + 1 ms) with its class; per run, samples, outliers and the share not explained. Recomputed from raw by `analyze()` and `tools/m3-outliers.py`'s `classify()` |
| `fig_violations.{pdf,png}`, `tab_violations.{csv,tex}` | **I**: a cell switch with a drop of T_HO interrupts the C2 for D within [effective drop window, window + 10 ms] | `data-stepC` | `m4a_gap_c1_{stick,waypoints}_t{0,100,300}_{1..5}` | share of switches with D > R + T_s, with the 95 % Clopper–Pearson interval, against the prediction |
| `fig_residual.{pdf,png}`, `fig_residual.csv` | **I** | `data-stepC` | same | D minus the effective drop window for each switch and direction, with the band [0, 10] ms |
| `fig_signal_vs_gap.{pdf,png}` | **I**, supporting | `data-stepC` | `m4a_gap_c1_stick_t300_1` | modelled signal level against the measured C2 gap on one time axis |
| `fig_signal_vs_distance.{pdf,png}` | model only (thesis, not the Salão paper) | none | none | signal level against inter-site distance |
| `docs/img/architecture.svg` | none | none | none | testbed architecture with the planned parts, drawn by hand, no data |
| `docs/img/architecture-v1.svg` | none | none | none | v1 only, with the check D > R + T_s (paper figure), drawn by hand, no data |

`python3 tools/figures/make_all.py --list` prints this list.

## How reproduction is checked

**The gate (logbook 2026-12-19, item 6).** Run `tools/reproduce.sh` in a fresh clone with an empty `results/`. Reproduction holds when:
- every download passes both hash checks and every run manifest verifies;
- `tab_step_delay.{csv,tex}`, `tab_violations.{csv,tex}` and `fig_residual.csv` are **byte-identical** to the ones made from the lab `results/`;
- every figure is produced.

Images are compared through these data files, not pixel by pixel, because the rendering depends on the matplotlib version. `fig_signal_vs_gap` plots raw run files directly, and those files are covered by the run manifests.

## Other published data

`tools/fetch-data.sh --list` prints every tag and asset. None of these is needed for the figures above.

| Release | Content |
|---|---|
| `data-m2` | probe baselines and the TIMESYNC cross-check; a historical stage-1 dataset and an invalid burst baseline, both kept as evidence |
| `data-m3` | claim L: the first step run, 5 repetitions, 5 control-mode runs (`bypass` / `shared`), and the end-to-end run |
| `data-m3b` | claim L, second boot (item 8): 5 repetitions with RLS control `shared` (`data-m3b-rep-*`, in the figure), 5 with `bypass` (`data-m3b-byp-*`, descriptive), and the session logs (`data-m3b-session`) |
| `data-iso-2026-12-04`, `data-m4a` | isolation studies, the cell-switch regression and the step-4 switch measurements |
| `data-stepC` | claim I: step C, 30 gap runs on 2 boots, plus the smoke runs |
| `data-r3b2` | the R3b2 regression (12 runs, PASS): the current actuator reproduces every step-C cell; also the first R3b session (FAIL, actuator bug), kept as evidence |
| `data-artifact` | the raw runs of the two closing runs of the minimal artifact test: lab host and clean 4 vCPU VM (logbook 2026-12-18 and 2026-12-19). Their manifests are in `data/manifests/artifact/<run>/` |

Policy (three layers: git manifests, GitHub Releases, Zenodo at submission): `docs/DATA.md`.
