# Step C: C2 interruption during a cell switch (18 valid runs of 18)

Metric 2 (interruption, D > R + T_s, worst case: a message sent at the start of the outage). Metric 1 (latency per message) is in its own table at the end. Signal levels are MODELLED.

## Primary (C-9): violating switches k/n, two-sided 95% Clopper-Pearson, prediction (C-3b)

| Mode | T_HO | T_s | k/n | proportion | 95% CI | predicted k/40 | per-run k/8 | pooled |
|---|---|---|---|---|---|---|---|---|
| stick (no video) | 0 ms | 0 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 0 ms | 100 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 0 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 0 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 100 ms | 0 ms | 24/24 | 1.000 | [0.858, 1.000] | 40/40 | 8/8 8/8 8/8 | yes |
| stick (no video) | 100 ms | 100 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 100 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 100 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 300 ms | 0 ms | 24/24 | 1.000 | [0.858, 1.000] | 40/40 | 8/8 8/8 8/8 | yes |
| stick (no video) | 300 ms | 100 ms | 24/24 | 1.000 | [0.858, 1.000] | 40/40 | 8/8 8/8 8/8 | yes |
| stick (no video) | 300 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| stick (no video) | 300 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 0 ms | 0 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 0 ms | 100 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 0 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 0 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 100 ms | 0 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 100 ms | 100 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 100 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 100 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 300 ms | 0 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 300 ms | 100 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 300 ms | 300 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |
| waypoints | 300 ms | 1000 ms | 0/24 | 0.000 | [0.000, 0.142] | 0/40 | 0/8 0/8 0/8 | yes |

The cells are descriptive (no correction for multiple comparisons). With 0/40 the upper limit is 8.8%: the design characterises the interruption; it does not demonstrate a small epsilon.

## Instrument validation (C-14b): D in [window_ms, window_ms + 2 periods], every switch, both directions

Checked 192 switch-directions; outside: 0 -> **instrument validated**


## Secondary (C-11), no verdict

| Mode | T_HO | residual D - window_ms per direction (median / max, ms) | D_any by switch direction A->B / B->A (median, ms) | D_any by boot (median, ms) | unterminated | warm-up loss runs |
|---|---|---|---|---|---|---|
| stick | 0 ms | GCS->drone: 6.38 / 6.83; drone->GCS: 5.91 / 6.65 | 6.40 / 6.50 | b0c131be: 6.42 | 0 | 0 |
| stick | 100 ms | GCS->drone: 3.14 / 8.26; drone->GCS: 7.39 / 8.95 | 110.50 / 109.54 | b0c131be: 109.62 | 0 | 0 |
| stick | 300 ms | GCS->drone: 2.81 / 3.40; drone->GCS: 7.38 / 8.45 | 310.46 / 309.50 | b0c131be: 309.55 | 0 | 0 |
| waypoints | 0 ms | GCS->drone: 5.86 / 6.33; drone->GCS: 5.90 / 6.34 | 5.96 / 6.01 | b0c131be: 5.99 | 0 | 0 |
| waypoints | 100 ms | GCS->drone: 3.63 / 8.86; drone->GCS: 7.12 / 8.85 | 110.93 / 109.27 | b0c131be: 110.12 | 0 | 0 |
| waypoints | 300 ms | GCS->drone: 5.30 / 9.02; drone->GCS: 7.07 / 8.73 | 310.86 / 309.27 | b0c131be: 310.11 | 0 | 0 |

## Metric 1: one-way latency per message outside the switch windows (median over runs of p50 / p99, ms)

| Mode | T_HO | direction | p50 | p99 |
|---|---|---|---|---|
| stick | 0 ms | GCS->drone | 0.703 | 1.554 |
| stick | 0 ms | drone->GCS | 0.756 | 1.348 |
| stick | 100 ms | GCS->drone | 0.670 | 1.236 |
| stick | 100 ms | drone->GCS | 0.831 | 2.121 |
| stick | 300 ms | GCS->drone | 0.619 | 1.174 |
| stick | 300 ms | drone->GCS | 0.800 | 2.207 |
| waypoints | 0 ms | GCS->drone | 1.086 | 1.843 |
| waypoints | 0 ms | drone->GCS | 1.036 | 1.895 |
| waypoints | 100 ms | GCS->drone | 0.984 | 1.964 |
| waypoints | 100 ms | drone->GCS | 1.195 | 1.864 |
| waypoints | 300 ms | GCS->drone | 1.026 | 2.031 |
| waypoints | 300 ms | drone->GCS | 1.020 | 1.875 |

MODELLED signal: alert ticks (threshold -100 dBm) in all runs: 0; lowest serving level at any switch: -85.03 dBm (model output, C-6/C-6b).
