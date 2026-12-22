# provenance-R: where R (40 ms stick, 1000 ms waypoints) and the T_s values come from

Source of every statement below: `logbook.md` at commit `b243b39c689e` (line numbers given), and `README.en.md` where noted. Quotations are verbatim. The excerpt files hold the full entries.

## R = 40 ms (direct stick steering) and R = 1000 ms (steer to waypoints)

- **Document recorded:** 3GPP TS 22.125 **v19.2.0**, **Table 7.2-1**, read in the original (`22125-j20.zip`, SHA-256 `8b6dcea53624bdbac62971fc28480fa24df2f9c6fae02fb72b912eccc000d602`). Logbook 2026-12-04, "RLS control outside the data queue (validated), host load, C2 telemetry profile", line 441.
- **Values in that table, as transcribed in the logbook (lines 445–448):** steer to waypoints, to the UAV: interval ≥ 1 s, 100 B, **latency 1 s**, reliability 99.9 %; direct stick steering, to the UAV: interval 40 ms, 24 B, **latency 40 ms**, reliability 99.9 %.
- **How the step-C pre-registration uses them** (logbook 2026-12-15, "Step C pre-registration", C-3, line 820): "R: **stick 40 ms, waypoints 1000 ms** (TS 22.125 Table 7.2-1, typical KPI)." R is the *latency* column of the table, not the message interval.
- **Message sizes** of the two modes come from the same table (C-1, line 818: "Message size per mode (TS 22.125 Table 7.2-1): **stick 24 B, waypoints 100 B**").
- **Caveat recorded:** TS 22.125 note 5 requires return video for stick (logbook line 454); step C runs "stick, no video", labelled not conformant (C-4, line 831).

## T_s grid: 0, 100, 300, 1000 ms

- **No document gives these values.** Pre-registration C-3 (line 820): "T_s grid, an analysis parameter only, no norm gives it [H]: **0, 100, 300, 1000 ms**." [H] marks a hypothesis of the design.
- **The survival-time concept** is cited in `README.en.md` line 194 as "TS 22.261 §3.1, note 4: a service is unavailable when a message is not received within latency + survival time". The version of TS 22.261 read: **fonte não registrada** (no version or file hash is recorded, unlike TS 22.125).
- `README.md` (claim I) cites "3GPP TS 22.125 and TS 22.261" for R and T_s together; the split above (R from TS 22.125, the T_s concept from TS 22.261, the T_s values from no norm) is what the logbook records.

## What the paper can say

- R values: TS 22.125 v19.2.0, Table 7.2-1 (latency column), typical KPI.
- T_s: a grid chosen by the authors; the concept of survival time from TS 22.261 (version to be recorded before citing).
