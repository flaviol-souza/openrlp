# M3: repeated step test (5 runs, 1 distinct boot(s))

| Run | boot | ref. (ms) | step 1 error | step 2 error | step 3 error | losses | outliers | not explained | host load (base rate) | result flags |
|---|---|---|---|---|---|---|---|---|---|---|
| m3_byp_2026-12-19_1 | faa0670f | 0.606 | -2.4% | +0.6% | -2.1% | 0 | 1 | 1 | 0 (0%) | - |
| m3_byp_2026-12-19_2 | faa0670f | 0.470 | -2.2% | -0.2% | -2.8% | 0 | 0 | 0 | 0 (0%) | - |
| m3_byp_2026-12-19_3 | faa0670f | 0.401 | +2.0% | +0.1% | +1.4% | 0 | 0 | 0 | 0 (0%) | - |
| m3_byp_2026-12-19_4 | faa0670f | 0.433 | +2.5% | +0.6% | +2.5% | 0 | 2 | 1 | 0 (0%) | - |
| m3_byp_2026-12-19_5 | faa0670f | 0.588 | -5.3% | -0.6% | -5.9% | 0 | 0 | 0 | 0 (0%) | - |

| Step | R | predicted (ms) | added: mean ± sd (ms) | error: mean ± sd | error min / max | all within ±10%? |
|---|---|---|---|---|---|---|
| 1 (0–30 s) | 1000 kb/s | 3.138 | 3.103 ± 0.103 | -1.10% ± 3.28 | -5.3% / +2.5% | yes |
| 2 (30–60 s) | 100 kb/s | 31.545 | 31.568 ± 0.170 | +0.07% ± 0.54 | -0.6% / +0.6% | yes |
| 3 (60–90 s) | 1000 kb/s | 3.138 | 3.095 ± 0.105 | -1.38% ± 3.36 | -5.9% / +2.5% | yes |

| Transition | T90: mean ± sd (ms) | T90 min / max | tc apply: mean / max (ms) |
|---|---|---|---|
| 30 s: 1000 → 100 kb/s | 11.0 ± 0.7 | 10.5 / 12.1 | 2.37 / 2.59 |
| 60 s: 100 → 1000 kb/s | 11.0 ± 0.6 | 10.5 / 12.1 | 2.41 / 2.59 |

T90 has a resolution of 40 ms (probe period); without load the queue does not fill and T90 only measures the sampling.

| Outlier class (all runs) | points |
|---|---|
| not explained (GCS->drone, no queue on ran; candidate: host event) | 1 |
| not explained (drone->GCS, no queue on ran; candidate: host event) | 1 |
| UE/drone side | 1 |
