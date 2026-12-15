# M4a step 3: functional checks of the cell switch (H0, drop)

Report required by the specification "Ajustes no experimento após o M1 (R->SAIL)", v1 (2026-12-14), item A.
Functional evidence, not a statistic: one switch, T_HO = 1 s, one boot (`00bbd7d8`), 2026-12-12.

- **Run:** `results/m4a_step3_check_20261212-174100/`. The raw data are in release `data-m4a`, asset `data-m4a-reg-step3.tar.gz`. The manifest is `data/manifests/m4a_step3_check_20261212-174100/`.
- **Script:** `tools/m4a-step3-check.sh 1.0`. Analysis: `tools/m4a-step3-analyze.py`.
- **Setup:** drone UE in cell 1 of 2 at 1 Mb/s, echo probe at 25 Hz × 100 B. At about 5 s the drone switches to cell 2 (`cellctl switch --to 2 --t-ho 1.0`). The run captures on the gNB `ran` interface (downlink, after the queue) and on `ifb0` (uplink, after the queue).

| # | Check | Result | Evidence (in the run directory) |
|---|---|---|---|
| 1 | RLS heartbeats in both directions during the drop window, and zero data PDUs of the UE in that window | **PASS.** Downlink (frames not sent by the UE): control/data before 4/78, **during 1/0**, after 3/79. Uplink (`ifb0` egress): before 2/88, **during 1/0**, after 3/88. The control frame in the window is one heartbeat in each direction. | `dl.pcap`, `ul.pcap`, `dl.tsv`, `ul.tsv`, `check.txt` (analysis lines) |
| 2 | Drone IP the same before and after | **PASS:** 10.61.0.1 before and after | `session.txt` (`drone_ip_before`, `drone_ip_after`) |
| 3 | `rlf.txt` unchanged, no new record | **PASS:** 0 RLF lines before and after; 10 PDU-session log lines before and after | `rlf.txt`, `session.txt` |
| 4 | The 2 PDU sessions intact, `check.sh` ALL OK | **PASS:** 2 `uesimtun` interfaces before and after; `check.sh` ALL OK before and after the switch | `session.txt` (`pdu_if_before/after`), `check_before.txt`, `check_after.txt` |
| 5 | Effective start and end of the drop, with the `tc` latency | **Recorded.** Drop installed at `t_drop_on_ns` = 9531211311092 and removed at `t_drop_off_ns` = 9532213682548 (`CLOCK_MONOTONIC`), so the effective window is **1002.37 ms** for T_HO = 1000 ms. The `tc` latencies are: install 2.04 ms, re-point of the data filters 3.90 ms, removal 2.37 ms. The removal was issued 0.001 ms after the monotonic deadline. Wall-clock instants (`epoch_drop_on_ns`, `epoch_drop_off_ns`) line the window up with the captures. | `switch.csv`, `switch.txt` |

The probe lost 25 of 350 packets (7.14%), as expected for a 1 s drop at 25 Hz (`probe.txt`).

**Analyzer error, found and fixed before this report.** The first check run, `results/m4a_step3_check_20261212-173806/` (same stack, same behaviour), is kept with its FAIL line. It failed because the first version of the analyzer counted the UE's uplink frames, which `tcpdump` sees on the gNB `ran` interface on ingress before the `ifb0` queue and before the drop, as downlink. The fix was made after seeing that result and for that reason only. A fresh run with the fixed analyzer was then made, and it is the run above (logbook, 2026-12-12).

**Interruption view (spec B2, `tools/c2-gaps.py`).** Output is in `results/analysis/c2gaps/m4a_step3_check_20261212-174100/`. The run has only the echo replies, so only the drone→GCS direction is available, and it is confounded by GCS→drone loss. The resolution is 40 ms (25 Hz). The switch gives D = 1040.10 ms against a window of 1002.37 ms. At 25 Hz the send period equals R of the stick mode (40 ms), so every gap counts as a stick interruption: this run cannot be used for the stick mode, and the step-C instrument runs at 200 Hz with two one-way streams for that reason.
