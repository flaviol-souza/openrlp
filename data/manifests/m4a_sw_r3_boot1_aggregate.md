# M4a step 4: cell switch, probe at 200 Hz (6 valid runs of 6)

## T_HO = 100 ms (3 runs, boots: c22a6fe9)

| Run | boot | switch | total N / est (ms) | downlink N / est (ms) | uplink N (not observable) | gap between replies (ms) | window (ms) | tc add/point/del (ms) | flags |
|---|---|---|---|---|---|---|---|---|---|
| m4a_sw_r3_t100_1 | c22a6fe9 | 1->2 @ 20.0 s | 20 / 100.0 ok | 20 / 100.0 ok | 0 | 106.7 | 102.21 | 2.1/3.9/2.2 | interruption_outside_10pct(t=50s) |
| m4a_sw_r3_t100_1 | c22a6fe9 | 2->1 @ 50.0 s | 23 / 115.0 OUT | 22 / 110.0 ok | 1 | 118.3 | 111.21 | 13.4/25.4/11.2 | interruption_outside_10pct(t=50s) |
| m4a_sw_r3_t100_2 | c22a6fe9 | 1->2 @ 20.0 s | 21 / 105.0 ok | 21 / 105.0 ok | 0 | 111.7 | 102.21 | 2.0/3.8/2.2 | - |
| m4a_sw_r3_t100_2 | c22a6fe9 | 2->1 @ 50.0 s | 21 / 105.0 ok | 21 / 105.0 ok | 0 | 108.6 | 102.30 | 2.0/3.9/2.3 | - |
| m4a_sw_r3_t100_3 | c22a6fe9 | 1->2 @ 20.0 s | 20 / 100.0 ok | 20 / 100.0 ok | 0 | 106.7 | 102.19 | 2.0/3.9/2.2 | - |
| m4a_sw_r3_t100_3 | c22a6fe9 | 2->1 @ 50.0 s | 20 / 100.0 ok | 20 / 100.0 ok | 0 | 103.7 | 102.12 | 1.9/3.9/2.1 | - |

Total interruption estimate: min 100.0, mean 104.2, max 115.0 ms (allowed 90 to 110 ms).

| Run | window | R | RTT median (ms) | p99 (ms) | added (ms) | predicted (ms) | error |
|---|---|---|---|---|---|---|---|
| m4a_sw_r3_t100_1 | 1 (cell 1) | 2 Mb/s | 1.917 | 2.358 | 1.643 | 1.568 | +4.7% ok |
| m4a_sw_r3_t100_1 | 2 (cell 2) | 1 Mb/s | 3.635 | 4.881 | 3.360 | 3.138 | +7.1% ok |
| m4a_sw_r3_t100_1 | 3 (cell 1) | 2 Mb/s | 1.990 | 2.908 | 1.715 | 1.568 | +9.3% ok |
| m4a_sw_r3_t100_2 | 1 (cell 1) | 2 Mb/s | 1.903 | 2.405 | 1.634 | 1.568 | +4.2% ok |
| m4a_sw_r3_t100_2 | 2 (cell 2) | 1 Mb/s | 3.438 | 3.794 | 3.170 | 3.138 | +1.0% ok |
| m4a_sw_r3_t100_2 | 3 (cell 1) | 2 Mb/s | 1.901 | 2.399 | 1.633 | 1.568 | +4.1% ok |
| m4a_sw_r3_t100_3 | 1 (cell 1) | 2 Mb/s | 1.968 | 2.341 | 1.688 | 1.568 | +7.6% ok |
| m4a_sw_r3_t100_3 | 2 (cell 2) | 1 Mb/s | 3.392 | 3.903 | 3.112 | 3.138 | -0.8% ok |
| m4a_sw_r3_t100_3 | 3 (cell 1) | 2 Mb/s | 1.908 | 2.319 | 1.628 | 1.568 | +3.8% ok |

Mean error per window: window 1: +5.51% (sd 1.84); window 2: +2.43% (sd 4.13); window 3: +5.76% (sd 3.10)

Lost probes outside the switch windows, all runs: 0.

## T_HO = 300 ms (3 runs, boots: c22a6fe9)

| Run | boot | switch | total N / est (ms) | downlink N / est (ms) | uplink N (not observable) | gap between replies (ms) | window (ms) | tc add/point/del (ms) | flags |
|---|---|---|---|---|---|---|---|---|---|
| m4a_sw_r3_t300_1b | c22a6fe9 | 1->2 @ 20.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 306.6 | 302.28 | 2.1/3.9/2.3 | - |
| m4a_sw_r3_t300_1b | c22a6fe9 | 2->1 @ 50.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 303.4 | 302.47 | 1.9/4.0/2.5 | - |
| m4a_sw_r3_t300_2 | c22a6fe9 | 1->2 @ 20.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 306.7 | 302.29 | 2.0/4.0/2.3 | - |
| m4a_sw_r3_t300_2 | c22a6fe9 | 2->1 @ 50.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 303.5 | 302.27 | 1.9/3.9/2.3 | - |
| m4a_sw_r3_t300_3 | c22a6fe9 | 1->2 @ 20.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 306.7 | 302.40 | 2.1/4.1/2.4 | - |
| m4a_sw_r3_t300_3 | c22a6fe9 | 2->1 @ 50.0 s | 60 / 300.0 ok | 60 / 300.0 ok | 0 | 303.4 | 302.28 | 2.0/4.2/2.3 | - |

Total interruption estimate: min 300.0, mean 300.0, max 300.0 ms (allowed 270 to 330 ms).

| Run | window | R | RTT median (ms) | p99 (ms) | added (ms) | predicted (ms) | error |
|---|---|---|---|---|---|---|---|
| m4a_sw_r3_t300_1b | 1 (cell 1) | 2 Mb/s | 1.927 | 2.328 | 1.635 | 1.568 | +4.3% ok |
| m4a_sw_r3_t300_1b | 2 (cell 2) | 1 Mb/s | 3.489 | 3.822 | 3.198 | 3.138 | +1.9% ok |
| m4a_sw_r3_t300_1b | 3 (cell 1) | 2 Mb/s | 1.914 | 2.322 | 1.622 | 1.568 | +3.4% ok |
| m4a_sw_r3_t300_2 | 1 (cell 1) | 2 Mb/s | 1.956 | 2.271 | 1.689 | 1.568 | +7.7% ok |
| m4a_sw_r3_t300_2 | 2 (cell 2) | 1 Mb/s | 3.412 | 3.903 | 3.146 | 3.138 | +0.2% ok |
| m4a_sw_r3_t300_2 | 3 (cell 1) | 2 Mb/s | 1.914 | 2.241 | 1.648 | 1.568 | +5.0% ok |
| m4a_sw_r3_t300_3 | 1 (cell 1) | 2 Mb/s | 1.899 | 2.358 | 1.634 | 1.568 | +4.2% ok |
| m4a_sw_r3_t300_3 | 2 (cell 2) | 1 Mb/s | 3.472 | 3.777 | 3.207 | 3.138 | +2.2% ok |
| m4a_sw_r3_t300_3 | 3 (cell 1) | 2 Mb/s | 1.882 | 2.356 | 1.617 | 1.568 | +3.1% ok |

Mean error per window: window 1: +5.39% (sd 2.01); window 2: +1.45% (sd 1.05); window 3: +3.85% (sd 1.05)

Lost probes outside the switch windows, all runs: 0.

## Verdicts

- T_HO 100 ms: S4-3 (>= 5 runs, >= 2 boots) NOT MET (3 runs, 1 boots); S4-4 interruption FAIL; S4-5 per-run error PASS, mean error within 2% FAIL
- T_HO 300 ms: S4-3 (>= 5 runs, >= 2 boots) NOT MET (3 runs, 1 boots); S4-4 interruption PASS; S4-5 per-run error PASS, mean error within 2% FAIL

