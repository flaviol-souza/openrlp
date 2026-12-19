# M3: repeated step test (5 runs, 1 distinct boot(s))

| Run | boot | ref. (ms) | step 1 error | step 2 error | step 3 error | losses | outliers | not explained | host load (base rate) | result flags |
|---|---|---|---|---|---|---|---|---|---|---|
| m3_rep_2026-12-19_1 | faa0670f | 0.532 | -2.4% | +0.7% | -3.6% | 0 | 29 | 0 | 0 (0%) | - |
| m3_rep_2026-12-19_2 | faa0670f | 0.546 | -2.5% | +0.7% | -3.1% | 0 | 30 | 0 | 0 (0%) | - |
| m3_rep_2026-12-19_3 | faa0670f | 0.456 | +2.2% | +1.0% | +0.7% | 0 | 28 | 1 | 0 (0%) | - |
| m3_rep_2026-12-19_4 | faa0670f | 0.392 | +3.5% | +0.6% | +1.9% | 0 | 30 | 0 | 0 (0%) | - |
| m3_rep_2026-12-19_5 | faa0670f | 0.659 | -5.9% | +0.4% | -6.1% | 0 | 27 | 0 | 0 (0%) | - |

| Step | R | predicted (ms) | added: mean ± sd (ms) | error: mean ± sd | error min / max | all within ±10%? |
|---|---|---|---|---|---|---|
| 1 (0–30 s) | 1000 kb/s | 3.136 | 3.103 ± 0.120 | -1.04% ± 3.83 | -5.9% / +3.5% | yes |
| 2 (30–60 s) | 100 kb/s | 31.360 | 31.574 ± 0.075 | +0.68% ± 0.24 | +0.4% / +1.0% | yes |
| 3 (60–90 s) | 1000 kb/s | 3.136 | 3.072 ± 0.103 | -2.05% ± 3.28 | -6.1% / +1.9% | yes |

| Transition | T90: mean ± sd (ms) | T90 min / max | tc apply: mean / max (ms) |
|---|---|---|---|
| 30 s: 1000 → 100 kb/s | 11.1 ± 0.4 | 10.7 / 11.8 | 2.45 / 2.58 |
| 60 s: 100 → 1000 kb/s | 11.1 ± 0.4 | 10.7 / 11.7 | 2.48 / 2.66 |

T90 has a resolution of 40 ms (probe period); without load the queue does not fill and T90 only measures the sampling.

| Outlier class (all runs) | points |
|---|---|
| UE heartbeat | 135 |
| RRC | 8 |
| not explained (drone->GCS, no queue on ran; candidate: host event) | 1 |
