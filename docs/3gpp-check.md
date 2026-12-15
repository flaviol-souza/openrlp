# 3GPP check for the signal-triggered cell switch (spec "disparo por sinal", option 3)

Checked on 2026-12-15 against the copies in `docs/3gpp/`:
- **TS 38.331 V19.4.0** (2026-09, Rel-19)
- **TS 38.133 V19.6.0** (2026-09, Rel-19)
- **TR 36.777 V15.0.0** (2017-12, Rel-15, LTE), `.doc` and PDF
- **TR 38.901 V19.5.0** (2026-09, Rel-19)

File hashes and download URLs are in `docs/3gpp/MANIFEST.md`.

Text was extracted from the Word files and searched. Each row gives the clause where the text was read. **[H]** marks a modelling assumption that the norm does not fix.

## Handover trigger (TS 38.331)

| Parameter | What the norm says | Clause |
|---|---|---|
| Event A3, entering | `Mn + Ofn + Ocn − Hys > Mp + Ofp + Ocp + Off` | 5.5.4.4, inequality A3-1 |
| Event A3, leaving | `Mn + Ofn + Ocn + Hys < Mp + Ofp + Ocp + Off` | 5.5.4.4, inequality A3-2 |
| Units | Mn and Mp in dBm (RSRP) or dB (RSRQ, RS-SINR). Ofn, Ocn, Ofp, Ocp, Hys and Off in dB. | 5.5.4.4 |
| Hysteresis | `Hysteresis ::= INTEGER (0..30)`, actual value = field × 0.5 dB, so 0 to 15 dB in 0.5 dB steps | 6.3.2, IE Hysteresis |
| A3 offset (Off) | `MeasTriggerQuantityOffset`: INTEGER (−30..30) for rsrp, rsrq and sinr. For a3-Offset the actual value = field × 0.5 dB, so −15 to +15 dB. | 6.3.2, IE MeasTriggerQuantityOffset; ReportConfigNR field a3-Offset |
| Time to trigger | `TimeToTrigger ::= ENUMERATED {ms0, ms40, ms64, ms80, ms100, ms128, ms160, ms256, ms320, ms480, ms512, ms640, ms1024, ms1280, ms2560, ms5120}` | 6.3.2, IE TimeToTrigger |
| TTT semantics | The event triggers a **measurement report** when the entry condition is fulfilled "for all measurements after layer 3 filtering taken during timeToTrigger". The handover itself is a later **network decision**, and the norm gives no delay for it. | 5.5.4.1 |

Notes on the trigger:
- **Aerial UEs (Rel-18).** The norm has events H1 and H2 (altitude above or below a threshold, 5.5.4.21 and 5.5.4.22). It also has combined events A3H1 and A3H2, `numberOfTriggeringCells-r18` (2..maxCellReport, for A3, A4 and A5: the number of cells that must fulfil the event) and `HysteresisAltitude-r18` (0..64 m).

## Measurement filter (TS 38.331 and TS 38.133)

| Parameter | What the norm says | Clause |
|---|---|---|
| Layer 3 filter | `Fn = (1 − a)·Fn−1 + a·Mn`, `a = 1/2^(k/4)`, F0 = M1. With k = 0 there is no filtering. Filtering is done in the logarithmic domain for logarithmic measurements. | TS 38.331 5.5.3.2 |
| Filter coefficient k | `FilterCoefficient ::= ENUMERATED {fc0 … fc9, fc11, fc13, fc15, fc17, fc19}`; default `fc4` for RSRP, RSRQ and RS-SINR | TS 38.331 6.3.2 (FilterCoefficient, QuantityConfig) |
| Filter sample rate | k assumes a sample rate of X ms, where X is one intra-frequency L1 measurement period of TS 38.133 without DRX. The filter must keep its time characteristics at other input rates. | TS 38.331 5.5.3.2 |
| L1 measurement period (FR1, no DRX) | `max(200 ms, ceil(5 × Kp) × SMTC period) × CSSFintra` | TS 38.133 Table 9.2.5.2-1 |

With Kp = 1, CSSFintra = 1 and an SMTC period ≤ 40 ms, X = 200 ms [H on Kp, CSSF and SMTC].

## Radio link failure (TS 38.331 and TS 38.133)

| Parameter | What the norm says | Clause |
|---|---|---|
| Start of T310 | After N310 consecutive "out-of-sync" indications for the SpCell, while none of T300, T301, T304, T311, T316 or T319 is running | TS 38.331 5.3.10.1 |
| Stop of T310 | After N311 consecutive "in-sync" indications while T310 is running | TS 38.331 5.3.10.2 |
| RLF | Declared when T310 expires (other triggers exist: random access problem, RLC maximum retransmissions, uplink LBT failure) | TS 38.331 5.3.10.3 |
| T310 values | {0, 50, 100, 200, 500, 1000, 2000, 4000, 6000} ms | TS 38.331 6.3.2, RLF-TimersAndConstants |
| N310 values | {1, 2, 3, 4, 6, 8, 10, 20} | same |
| N311 values | {1, 2, 3, 4, 5, 6, 8, 10} | same |
| T311 values | {1000, 3000, 5000, 10000, 15000, 20000, 30000} ms. T311 starts when re-establishment starts and stops when a suitable cell is selected. It is an upper bound on the search, not its duration. | same; timers 7.1, constants 7.3 |
| Qout and Qin | Defined as the BLER of a hypothetical PDCCH: BLERout = 10 % and BLERin = 2 % (configuration 0). **No SINR value** is given. | TS 38.133 8.1.1, Table 8.1.1-1 |
| Indication interval | Two successive L1 indications are at least `TIndication_interval` apart. Without DRX this is `max(10 ms, TRLM-RS,M)`. | TS 38.133 8.1.6 |
| Evaluation period (FR1, SSB, no DRX) | `TEvaluate_out = max(200, ceil(10·P)·TSSB)` ms; `TEvaluate_in = max(100, ceil(5·P)·TSSB)` ms | TS 38.133 Table 8.1.2.2-1 |

Consequences for the model:
- The mapping Qout/Qin → SINR is **[H]**, and the duration of re-establishment `T_reest` is also **[H]**.
- One out-of-sync indication every `TIndication_interval` (≥ 10 ms) is the clock of N310 and N311.

## Interruption at a successful handover (TS 38.133)

| Parameter | What the norm says | Clause |
|---|---|---|
| Interruption time | "shall be less than" `Tinterrupt = Tsearch + TIU + Tprocessing + TΔ + Tmargin` ms (NR FR1 to NR FR1) | 6.1.1.2.2 |
| Tsearch | 0 ms for a known intra-frequency target | same |
| TIU | up to the SSB-to-PRACH association period + 10 ms | same |
| Tprocessing | up to 20 ms | same |
| TΔ | Trs (SMTC periodicity of the target) for a 20-PRB SSB; 3·Trs for 12 PRB | same |
| Tmargin | up to 2 ms | same |
| Handover delay | Dhandover = RRC procedure delay (TS 38.331 clause 12) + interruption time | 6.1.1.2.1 |

This is an **upper bound** (a requirement), not a typical value. Example, known intra-frequency cell, SMTC 20 ms and association period 10 ms [H]: Tinterrupt < 0 + 20 + 20 + 20 + 2 = **62 ms**. The T_HO values used in step C (100 and 300 ms) are above this bound.

## Aerial channel model (TR 36.777 V15.0.0, Rel-15, LTE)

| Parameter | What the report says | Clause |
|---|---|---|
| Scenarios | RMa-AV, UMa-AV, UMi-AV; base-station heights 35 m, 25 m, 10 m | Annex B, Table B-1 note 1 |
| LOS probability | Table B-1, per scenario and UE height; refers to TR 38.901 V14.0.0 Table 7.4.2-1 | Annex B |
| Pathloss | Table B-2, LOS and NLOS per scenario; refers to TR 38.901 Table 7.4.1-1 | Annex B |
| Shadow fading | log-normal; standard deviation in Table B-3 | Annex B |
| Trajectory (mobility evaluation) | Straight line at constant speed and constant height from a random start | A.2.2 |
| LOS or NLOS | fixed for the whole simulation from the initial draw | A.2.3 |
| Time-varying shadow fading | **recalculated after every 25 m travelled** (a new draw), not an autocorrelated process | A.2.4 |

The formulas below were read on pages 24–26 of `36777-f00_1.pdf`, rendered as images: they are equation objects, and text extraction cannot read them. d is in metres, fc is in GHz, and h_UT is the aerial UE height.

**Table B-1, LOS probability** (for the low heights, the TR 38.901 Table 7.4.2-1 formula of the terrestrial scenario applies):

| Scenario | Height range | P_LOS |
|---|---|---|
| RMa-AV | 10 m < h_UT ≤ 40 m | `1` if d2D ≤ d1, else `d1/d2D + exp(−d2D/p1)(1 − d1/d2D)`, with `p1 = max(15021 log10(h_UT) − 16053, 1000)` and `d1 = max(1350.8 log10(h_UT) − 1602, 18)` |
| RMa-AV | 40 m < h_UT ≤ 300 m | 100% |
| UMa-AV | 22.5 m < h_UT ≤ 100 m | same form, with `p1 = 4300 log10(h_UT) − 3800` and `d1 = max(460 log10(h_UT) − 700, 18)` |
| UMa-AV | 100 m < h_UT ≤ 300 m | 100% |
| UMi-AV | 22.5 m < h_UT ≤ 300 m | same form, with `p1 = 233.98 log10(h_UT) − 0.95` and `d1 = max(294.05 log10(h_UT) − 432.94, 18)` |

Note 1 of the table: the base-station heights are 35 m (RMa-AV), 25 m (UMa-AV) and 10 m (UMi-AV).

**Table B-2, pathloss [dB]:**

| Scenario | Height and distance range | Pathloss |
|---|---|---|
| RMa-AV LOS | 10 m < h_UT ≤ 300 m, d2D ≤ 10 km | `max(23.9 − 1.8 log10(h_UT), 20) log10(d3D) + 20 log10(40π fc / 3)` |
| RMa-AV NLOS | 10 m < h_UT ≤ 300 m, d2D ≤ 10 km | `max(PL_RMa-AV-LOS, −12 + (35 − 5.3 log10(h_UT)) log10(d3D) + 20 log10(40π fc / 3))` |
| UMa-AV LOS | 22.5 m < h_UT ≤ 300 m, d2D ≤ 4 km | `28.0 + 22 log10(d3D) + 20 log10(fc)` (no breakpoint, note 1) |
| UMa-AV NLOS | 10 m < h_UT ≤ 100 m, d2D ≤ 4 km | `−17.5 + (46 − 7 log10(h_UT)) log10(d3D) + 20 log10(40π fc / 3)` |
| UMi-AV LOS | 22.5 m < h_UT ≤ 300 m, d2D ≤ 4 km | `max(PL', 30.9 + (22.25 − 0.5 log10(h_UT)) log10(d3D) + 20 log10(fc))`, where PL' = free-space path loss |
| UMi-AV NLOS | 22.5 m < h_UT ≤ 300 m, d2D ≤ 4 km | `max(PL_UMi-AV-LOS, 32.4 + (43.2 − 7.6 log10(h_UT)) log10(d3D) + 20 log10(fc))` |

Below these heights, the terrestrial formulas of TR 38.901 Table 7.4.1-1 apply.

**Table B-3, shadow-fading standard deviation σ_SF [dB]:**

| Scenario | LOS | NLOS |
|---|---|---|
| RMa-AV | `4.2 exp(−0.0046 h_UT)`, 10 m < h_UT ≤ 300 m | `6`, 10 m < h_UT ≤ 40 m |
| UMa-AV | `4.64 exp(−0.0066 h_UT)`, 22.5 m < h_UT ≤ 300 m | `6`, 22.5 m < h_UT ≤ 100 m |
| UMi-AV | `max(5 exp(−0.01 h_UT), 2)`, 22.5 m < h_UT ≤ 300 m | `8`, 22.5 m < h_UT ≤ 300 m |

**Table B-4, fast fading:** above the terrestrial heights, TR 36.777 Annex B.1 applies. The testbed models large-scale fading only, so fast fading is not modelled [H]. The layer 3 filter would average most of it out anyway.

## Shadow-fading autocorrelation and the Release-19 link (TR 38.901 V19.5.0)

| Item | What the report says | Clause |
|---|---|---|
| Autocorrelation of shadow fading | Exponential in the horizontal distance Δx, with a correlation length d_cor that depends on the environment | 7.4.4, eq. 7.4-5 |
| d_cor of SF (terrestrial) [m] | UMi LOS 10, NLOS 13; UMa LOS 37, NLOS 50; RMa LOS 37, NLOS 120 (O2I 7, 7, 120) | Table 7.5-6, parts 1 and 2 |
| Aerial UEs in Rel-19 | For TRP–aerial-UE links of the UMa-AV, UMi-AV and RMa-AV scenarios in FR1, the Rel-19 report reuses TR 36.777 Annexes A and B (in its sensing chapter) | 7.9 (ISAC-UAV) |

Consequences:
- **Default shadowing:** a new draw every 25 m (TR 36.777 A.2.4).
- **AR(1) variant:** this is a sensitivity case. It uses the terrestrial d_cor of TR 38.901 Table 7.5-6, because TR 36.777 gives no d_cor for aerial UEs. That use is [H].
- **Release:** TR 38.901 V19.5.0 points back to TR 36.777 for aerial links. That is the basis for using a Rel-15 report inside the Rel-19 policy.

## Base-station antenna and layout (TR 38.901 V19.5.0, TR 36.777 V15.0.0)

| Parameter | Value | Clause |
|---|---|---|
| Element pattern, vertical cut | `A(θ″) = −min{12((θ″ − 90°)/θ3dB)², SLA_V}`, θ3dB = 65°, SLA_V = 30 dB, θ″ ∈ [0°, 180°] | TR 38.901 Table 7.3-1 (read from the tokens of the equation preview, `docx` `media/image115.wmf`) |
| Element pattern, horizontal cut | `A(φ″) = −min{12(φ″/φ3dB)², A_max}`, φ3dB = 65°, A_max = 30 dB, φ″ ∈ [−180°, 180°] | same (`image116.wmf`) |
| Element pattern, 3D | `A(θ″, φ″) = −min{−(A(θ″, φ″ = 0°) + A(θ″ = 90°, φ″)), A_max}` | same (`image117.wmf`) |
| Maximum element gain | G_E,max = 8 dBi | same |
| Vertical tilt (legacy array) | weights `w_m = (1/√M) exp(−j (2π/λ)(m − 1) d_V cos θ_etilt)`, m = 1 … M; θ_etilt from 0° to 180°, and 90° is perpendicular to the array | TR 38.901 7.3.1, eq. 7.3-1 |
| BS antenna pattern (non FD-MIMO) | (M, N, P) = (8, 1, 2), element pattern of TR 38.901, vertical spacing 0.8λ, vertical virtualization with a downtilt ϑ | TR 36.777 Table A.1-1 |
| Downtilt | ϑ = 100° for UMa-AV (10° below the horizon), 96° for RMa-AV, 104° for UMi-AV | TR 36.777 Table C.1-1 (large-scale calibration) |
| Layout | Hexagonal grid, 19 macro sites, 3 sectors per site, ISD = 500 m (UMa, UMa-AV); RMa-AV ISD = 1732 m (optionally 5000 m) | TR 38.901 Table 7.2-1; TR 36.777 Table A.1-1 |
| BS height, BS power, carrier | 25 m, 46 dBm (10 MHz), 2 GHz for UMa-AV; 35 m, 46 dBm, 700 MHz for RMa-AV | TR 36.777 Table A.1-1 |
| UE antenna and noise figure | Omnidirectional, 0 dBi; noise figure 9 dB | TR 36.777 Table A.1-1 |

## Mobility evaluation parameters of TR 36.777 (Table A.2.1-1)

These are the values 3GPP agreed for its aerial mobility evaluations. They are evaluation assumptions, not normative values. They give a source to several items that were [H] before.

| Parameter (TR 36.777 name) | Agreed value | Use in the model |
|---|---|---|
| Cell layout and scenario | 19 macro sites, 3 sectors, ISD 500 m; UMa-AV is the baseline and RMa the second priority (note 1) | layout |
| TimeToTrigger | 160 ms | TTT |
| A3Offset | 2 dB | Off (with Hys = 0) |
| MeasurementInterval | 10 ms | L1 sample period |
| TMeasurement Period, Intra | 200 ms | X of the layer 3 filter |
| L3RRMCoefficient | 1 | k |
| Qin / Qout | −6 dB / −8 dB | SINR thresholds |
| TEvaluate Qout / Qin | L1 samples filtered linearly over a sliding window of 200 ms / 100 ms | RLF evaluation |
| T310 / N310 / N311 | 1 s / 1 / 1 | RLF |
| T311 | not used (RLF recovery not simulated) | re-establishment stays [H] |
| HOPreparationDelay | 50 ms | t_decision |
| HOExecutionDelay | 40 ms | interruption at a successful handover |
| RSRPError | standard deviation 1.22 dB | measurement error |
| MTS | 1 s, the minimum time of stay for the ping-pong metric | T_pp |
| UE height | 0, 50, 100, 300 m | altitude levels |
| UE speed | 3, 30, 60, 160 km/h | speed levels |

The carrier frequency of the TR 36.777 evaluations is 2 GHz for UMa-AV. Using its formulas at 3.5 GHz extrapolates the calibration frequency [H]; the formulas contain fc explicitly.

## Large-scale parameters and sector sharing (TR 38.901 V19.5.0)

The exact text does not contain a sentence saying "co-sectors share LOS and shadowing". The implementation rule is therefore explicit [H], while its 3GPP basis is:

- TR 38.901 §7.5 Step 4 generates large-scale parameters, including SF, for a BS–UT channel link.
- TR 38.901 §7.6.3.1 applies spatial consistency to cluster-specific variables, including cluster-specific shadowing, for UT locations and BS/UT links.
- TR 38.901 §7.6.3.2 describes spatially consistent BS/UT mobility and updates the channel for the same link as the UT moves.

For this model, a station is the BS link and its sectors are antenna patterns on that station. Therefore LOS and shadowing are sampled once per station–UE link and shared by co-located sectors; sector gain is still different. This avoids inventing independent large-scale channels for co-sector antennas. The V0 selftest asserts equal RSRP for co-located omni sectors.

## Load factor

TR 36.777 Table A.1-1 lists full-buffer traffic in the baseline scheduler assumptions. The compiler therefore has `radio.load_factor = 1.0` as the main [H] interpretation: every cell transmits interference on every resource. A load-factor sensitivity sweep remains required; it is not a 3GPP C2 requirement.
