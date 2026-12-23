# paper/inputs — everything needed to write the OpenRLP paper

Paper: *OpenRLP: Checking Drone C2 Requirements under 5G Handover Interruptions* (SBRC Salão de Ferramentas).
Rules: excerpts are verbatim (byte-checked); every number in `numbers.tex` is computed from published data with its source in a comment; numbers that cannot be recomputed are in `numbers-manual.md`; no reference is invented ("fonte não registrada" where none is recorded). Logbook entry: 2026-12-22, "Paper inputs".

## Map: paper section → file (one line per file)

| Section | File | What it holds |
|---|---|---|
| 1 Intro | `figures/architecture.pdf` | OpenRLP v1 in one picture (export of `docs/img/architecture-v1.svg`: only what exists in v1, plus the check D > R + T_s) |
| 2 Problem & Requirements | `excerpts/s2-definitions.md` | step-C pre-registration (D, R, T_s, violation, C-3b prediction) and its result |
| 2 Problem & Requirements | `provenance-R.md` | where R = 40 / 1000 ms and the T_s grid come from (TS 22.125 v19.2.0 Table 7.2-1; T_s: no norm) |
| 3 Architecture | `figures/architecture.pdf` | components, interfaces and the measurement logs that feed the check; nothing planned is drawn |
| 4 Measurement & Reproducibility Controls | `excerpts/s4-controls.md` | V2 and its infeasibility, V2', R3, R3b (T_HO = 0 defect), R3b2, the 2026-12-18 deviation, data releases (item 6) |
| 4 Measurement & Reproducibility Controls | `figures/fig_switch_timeline.pdf` (+ `.caption.txt`) | one switch: messages, drop window, D, R + T_s (example fixed by rule before drawing) |
| 5.1 Artifact / instrument | `excerpts/s5-artifact.md` | items 4 (clean VM, failed attempts), 5 (artifact test, both tool defects), 6 (identical reproduction) |
| 5.1 Artifact / instrument | `excerpts/s5-instrument.md` | C-14b rule and result; outlier classification (M3, item 9) |
| 5.1 Artifact / instrument | `figures/fig_residual.pdf` | D − effective drop window per switch, C-14b band |
| 5.2 Claim L | `excerpts/s5-claimL.md` | item 8: pre-registration, P2 FAIL (−2.05 %), option (1), reproduction gate |
| 5.2 Claim L | `figures/fig_step_delay.pdf`, `figures/tab_step_delay.tex`, `figures/tab_outliers.tex` | added delay per step vs prediction, 2 boots; outlier table |
| 5.3 Claim I | `excerpts/s5-claimI.md` | step-C result |
| 5.3 Claim I | `figures/fig_violations.pdf`, `figures/tab_violations.tex`, `figures/fig_signal_vs_gap.pdf` | violation table with 95 % CI; modelled signal vs C2 gap |
| 5.4 Demo | `excerpts/s5-demo.md` | items 10 and 10b: what the demo shows, acceptance criteria, fixes |
| 5.4 Demo | `figures/demo-monitor.pdf` | headless redraw (`c2-monitor.py --save`) of the owner's T3 run `demo_20261219T185912Z`; a visual aid, not data |
| 6 Discussion | `excerpts/s6-model-finding.md` | claim S: scope, viability STOP, post-hoc note (the "violate" class is empty at T_HO = 40 ms) |
| 7 Threats to Validity | `excerpts/s7-limitations.md` | README Known limitations; M4a step 4 (not passed); the sequence of the M4a isolation rules |
| 8 Related Work | `related-work.csv` | skeleton: 7 works × 7 columns; evaluation cells empty, to fill from the PDFs |
| all | `numbers.tex` | 51 LaTeX macros from the published data, each with its source |
| all | `numbers-check.md` | each macro against the value already published; differences listed and explained |
| all | `numbers-manual.md` | numbers with a source but not recomputable from the releases |

## Architecture figure: v1 only

The paper figure (`docs/img/architecture-v1.svg`, logbook 2026-12-23) shows only what exists in v1. The planned parts (USS, USSF, the θ₁ edge agent, θ₂, background load) are left out; they stay in the README figure `docs/img/architecture.svg`, dashed and marked "(planned)". USSF is the thesis's own network function, in the style of the 3GPP UAS NF; it is not a 3GPP name.

## How to regenerate

```bash
tools/reproduce.sh --only all            # fetches data-m3, data-m3b, data-stepC, data-r3b2; writes results/figures/
tools/paper-excerpts.py check            # every excerpt byte-identical to the logbook lines it names
```

`numbers.tex`, `numbers-check.md` and the files in `figures/` named `fig_*` / `tab_*` are snapshots of `results/figures/` from a fresh clone (logbook 2026-12-22). `architecture.pdf` is a headless Chrome print of `docs/img/architecture-v1.svg`; `demo-monitor.pdf` comes from a demo run that is in no release.

## Tasks for the owner

- Fill the evaluation cells of `related-work.csv` from the PDFs (literal quote and page for each ✓/✗).
- Record the version of TS 22.261 read for the survival-time concept (`provenance-R.md`).
- Optional: publish the R3 runs and the demo run as releases, so the last items of `numbers-manual.md` become macros.
