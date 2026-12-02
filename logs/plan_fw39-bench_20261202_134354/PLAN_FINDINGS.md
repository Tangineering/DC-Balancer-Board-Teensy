# PLAN_FINDINGS - fw39-bench and fw39-ffoff, 2026-12-02 (13:43-15:01)

Ledger of the `pi-emulator-plan-analysis` round over two plan folders: `logs/plan_fw39-bench_20261202_134354/` (fw v39 FF-on build, 13 steps, 8 stopped attempts of step 11) and `logs/plan_fw39-ffoff_20261202_145223/` (fw 1039 FF-off build, 3 steps). Baseline for comparison: `logs/plan_fw39-bench_20261201_203437/` (image without WQ-073 and WQ-080). Summary: `PLAN_SUMMARY.md` in this folder.

## 0 Stage-0 scout

### 0.1 Plan scout (tools/pi_emulator_analysis/scout_plan.py)

```
Plan fw39-bench (fw v39 bench session (FF-on build)), status complete, build: [BUILD] FW=39 BENCH_TEST=1 HIL_SIM=0 USE_ETHERNET=1 USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0
step id                  la   end        blg     recs   drop pkt-mean p99   p999  max    out  cbrk tel   gap    states     runloop share drive faults Vb0>Vb1     ros ff_bits
1    idle-rates-nolog       off  complete   -       -      -    20.000   20.09 21.74 23.4   16   0    1501  43     -          -       -     -     0      8.16>8.15   -   -
2    idle-rates-log         off  complete   RL0242. 27525  0    20.103   21.47 43.12 110.3  64   0    1501  82     -          -       -     -     0      8.15>8.15   -   22
3    exact-tick-log         on   complete   RL0243. 22835  0    20.000   20.11 23.06 23.4   15   0    1278  54     1>2>3>1    1708    850   499.9 0      8.15>8.13   -   22>30>31
4    exact-tick-nolog       on   complete   -       -      -    20.000   20.11 22.41 22.8   15   0    1277  35     1>2>3>1    1697    849   500.0 0      8.13>8.13   -   -
5    ripple-ff              on   complete   RL0244. 57549  0    20.000   20.08 22.75 23.7   33   0    3229  76     1>2>3>1    1691    845   500.0 0      8.14>8.12   -   31
6    ripple-fb              off  complete   RL0245. 57574  0    20.000   20.12 22.33 26.0   32   0    3230  43     1>2>3>1    1691    846   500.0 0      8.12>8.11   -   31>23>22
7    ftp75-ff               on   complete   RL0246. 292359 0    20.102   20.15 42.12 375.4  280  0    16334 340    1>2>3>1    -       -     -     0      8.12>8.08   -   22>30>31
8    ftp75-drop10           on   complete   RL0247. 292781 0    22.225   40.00 40.11 62.4   1880 1717 16361 66     1>2>3>1    -       -     -     0      8.08>8.03   -   31
9    step-22                off  complete   RL0248. 19416  0    20.000   20.07 21.90 22.8   5    0    1074  63     1>2>3>1    -       -     -     0      8.04>8.04   -   31>23>22
10   la-fallback            mix  complete   RL0249. 24435  0    22.213   40.00 40.05 41.5   439  142  1360  73     1>2>3>1    -       -     -     0      8.04>8.04   -   22>30>31>23>31
-    live-simple-ftp75      off  STOPPED    RL0250. 9249   0    19.999   20.05 20.51 20.5   3    0    505   63     1>2>3>1    -       -     -     0      8.04>8.02   1   -
-    live-simple-ftp75      off  STOPPED    RL0251. 9264   0    21.708   65.15 280.58 280.6  86   0    505   314    1>2>3>1    -       -     -     0      8.02>8.03   1   -
-    live-simple-ftp75      off  STOPPED    RL0252. 9181   0    20.053   21.89 45.70 45.7   26   0    501   76     1>2>3>1    -       -     -     0      8.02>8.03   1   -
-    live-simple-ftp75      off  STOPPED    RL0253. 9193   0    20.250   20.12 138.19 138.2  10   0    502   134    1>2>3>1    -       -     -     0      8.02>8.02   1   -
-    live-simple-ftp75      off  STOPPED    RL0254. 9212   0    20.130   20.13 75.52 75.5   9    0    503   85     1>2>3>1    -       -     -     0      8.02>8.03   1   -
-    live-simple-ftp75      off  STOPPED    RL0255. 9217   0    19.999   20.07 20.16 20.2   1    0    503   64     1>2>3>1    -       -     -     0      8.04>8.04   1   -
-    live-simple-ftp75      off  STOPPED    RL0256. 9187   0    19.999   20.09 24.49 24.5   5    0    501   73     1>2>3>1    -       -     -     0      8.03>8.01   1   -
-    live-simple-ftp75      off  STOPPED    RL0257. 9202   0    20.063   20.10 50.53 50.5   6    0    502   74     1>2>3>1    -       -     -     0      8.02>8.02   1   22
11   live-simple-ftp75      off  complete   RL0258. 295384 0    20.000   20.06 21.64 37.7   87   0    16501 46     1>2>3>1    -       -     -     0      8.34>8.24   0   18>22
12   live-sweep             off  complete   RL0259. 102623 0    20.006   20.07 21.71 59.0   33   0    5771  79     1>2>3>1    -       -     -     0      8.23>8.21   0   22
13   live-sdp-ftp75         off  complete   RL0260. 295451 0    20.004   20.08 20.99 93.9   83   0    16501 91     1>2>3>1    -       -     -     0      8.23>8.16   0   22

Plan fw39-ffoff (fw v39 FF-off build (USE_DRIVE_FEEDFORWARD 0, fw 1039): WQ-064 references), status complete, build: [BUILD] FW=1039 BENCH_TEST=1 HIL_SIM=0 USE_ETHERNET=1 USE_DRIVE_FEEDFORWARD=0 FC_CHARGE_ALLOWED=0
step id                  la   end        blg     recs   drop pkt-mean p99   p999  max    out  cbrk tel   gap    states     runloop share drive faults Vb0>Vb1     ros ff_bits
1    ripple-ffoff           on   complete   RL0261. 57732  0    20.000   20.08 22.85 25.3   30   0    3231  63     1>2>3>1    1692    846   500.0 0      8.26>8.23   -   0>12
2    ftp75-ffoff            on   complete   RL0262. 292945 0    20.000   20.09 22.72 23.7   139  0    16361 34     1>2>3>1    -       -     -     0      8.24>8.21   -   12
3    step-22-ffoff          off  complete   RL0263. 19420  0    20.000   20.10 21.46 22.8   5    0    1074  64     1>2>3>1    -       -     -     0      8.21>8.21   -   12>4
```

All eight stopped step-11 attempts died on the drive_cycle node (`ValueError: not enough values to unpack (expected 3, got 2)`). Only RL0257 of RL0250-RL0257 was collected into its folder.

### 0.2 Run-log scout (tools/benchlog_analysis/scout_batch.py --fix)

```
run  folder  ver  fw  profile  records  close  err  dropped  dur_s  dt_ms  rate_hz  Vbus_min  Icmd_max  vact_max  share_tail
RL0242  complete  10  39  0x10  27525  disarm  0  0  31.52  1.133  883  15.92  0.00  0.000  -
RL0243  complete  10  39  0x10  22835  disarm  0  0  26.54  1.140  877  15.72  12.00  1.671  -
RL0244  complete  10  39  0x10  57549  disarm  0  0  67.56  1.171  854  15.79  12.00  2.739  0.499+-0.020
RL0245  complete  10  39  0x10  57574  disarm  0  0  67.54  1.170  855  15.80  12.00  2.782  0.499+-0.023
RL0246  complete  10  39  0x10  292359  disarm  0  0  343.57  1.171  854  15.80  12.00  3.557  0.500+-0.024
RL0247  complete  10  39  0x10  292781  disarm  0  0  343.58  1.171  854  15.76  11.60  3.558  0.500+-0.025
RL0248  complete  10  39  0x10  19416  disarm  0  0  22.54  1.138  879  15.79  12.00  2.127  -
RL0249  complete  10  39  0x10  24435  disarm  0  0  28.56  1.167  857  15.69  11.92  1.535  0.501+-0.051
RL0257  complete  10  39  0x10  9202  disarm  0  0  10.53  1.133  883  15.93  0.00  0.000  -
RL0258  complete  10  39  0x10  295384  disarm  0  0  346.52  1.170  855  15.76  7.46  3.561  0.179+-0.056
RL0259  complete  10  39  0x10  102623  disarm  0  0  121.19  1.170  855  15.72  12.00  1.132  0.511+-0.072
RL0260  complete  10  39  0x10  295451  disarm  0  0  346.51  1.170  855  15.80  6.64  3.558  0.180+-0.056
RL0261  complete  10  1039  0x10  57732  disarm  0  0  67.55  1.170  855  15.72  12.00  2.787  0.500+-0.027
RL0262  complete  10  1039  0x10  292945  disarm  0  0  343.56  1.170  855  15.81  6.54  3.552  0.500+-0.026
RL0263  complete  10  1039  0x10  19420  disarm  0  0  22.54  1.138  879  15.77  12.00  2.120  -
```

### 0.3 Orchestrator checks

- WQ-073 is on both images: RL0245 (06 ripple-fb, after the 33-byte step 05) runs `ff_bits` 31 for 41 records, 23 for 2585 records, then 22; RL0248 (09 step-22) 31 > 23 > 22; RL0263 (FF-off step-22) 12 > 4.
- WQ-080 holds on the long logs: the largest `loop_period_max_us` during motion is 817-862 us on RL0247, RL0258, RL0260 and RL0262 (no stall past 228 s). Two logs show a new ~51 ms pass: RL0244 once at t+59.61 s, RL0246 seven passes over 1 ms, max 51060 us at t+116.11 s (section 1.1).

## 1 Agent findings

**Correction (operator, 2026-12-02): the Ag105 was removed from the board for every run of both plans, and the new
charger is not yet fitted.** The Ag105 pads on the MB connect to nothing. Pins 18 and 19 see only the MB pull-ups
RSDA/RSCL (10 kOhm to the Teensy 3V3, `docs/charger_bq25798_wiring_design_2026-11-05.md`) and the open Ag105 traces.

- Each poll addresses an absent device. The normal outcome is a fast NACK: the telemetry-slot passes carry only about
  200 us extra.
- The rare 51 ms passes are therefore not the charger holding SCL. The master most likely saw the bus busy, or lost
  arbitration, after a glitch on the lightly loaded lines, then waited out the 50 ms Wire timeout. Noise pickup on the
  open stub is a plausible source; this is unverified.
- The "charger unpowered" wording in sections 1.1 and 1.3 means "charger absent".
- The defect class (a blocking Wire call with a 50 ms timeout inside the main loop) is independent of the charger part.
  It carries into the BQ25798 round (WQ-043), whose design already requires one non-blocking I2C engine with a
  transaction cap (FR-07, `docs/charger_bq25798_wiring_design_2026-11-05.md` r1-12). The firmware sets no Wire timeout today.

### 1.1 WQ-049 loop, share and drive-tick rates; WQ-080 (all Run logs; Sonnet agent A1)

Scripts and `fig_stalls.png` are in scratchpad `a1_rates/`.

**WQ-080 (SD mechanism) holds.**
- RL0247, RL0258, RL0260 and RL0262 ran past 228 s (2.5 times the old preallocation) with no stall.
- Their `loop_period_max_us` is 817-862 us, and their mean drive tick is 1999.997-1999.998 us. Both meet the WQ-080 owner line.
- Close reason 9 `prealloc_full` is NOT TESTABLE: it needs a Run over 457 s.
- The 64 MiB preallocation lengthened the Idle Run-log open from 81 ms mean (12-01) to 111 ms (104-144 ms, n = 21). That is allowed in Idle.

**The WQ-080 owner line FAILs on RL0246 (and RL0244) for a different reason.**
- There are 12 single-pass stalls of 51.020-51.060 ms: RL0244 1 (59.608 s), RL0246 11 (7.97, 13.40, 16.01, 18.62, 50.78, 75.91, 79.93, 83.95, 116.11, 235.50, 269.07 s).
- Each stall loses about 25 drive ticks. RL0246's mean tick is 2003.311 us (about 275 ticks lost); RL0244's is 2001.633 us.
- **Independent derivation, agreeing with A3 (section 1.3):**
  - Each stall starts on the telemetry-gate pass, 21.6 ms after the previous stamp, and the telemetry timestamps jump by exactly 72 ms.
  - The normal telemetry-slot passes run 774-862 us.
  - The Teensy Wire library (core 1.62.0 on this PC) times out at `timeout > 50` ms.
- The stalls are not tied to the file offset (not on 4 MiB boundaries), and the laptop sent at 20.0 ms around every one of them.
- They are clustered: none in the other 1850 s of logged time. A logging-off 350 s Run would exclude any SD role; these data cannot.

**Mean-tick bound on short logs (test-design gap).** RL0248 (1999.944) and RL0257 (1999.873) miss +-0.05 us only through endpoint quantisation: their summed deviation is -0.22 / -0.19 tick over 8000 / 3000 ticks. A bound of < 1 tick on the summed deviation is the correct form.

**WQ-049 rates.**
- Every rate is unchanged from 2026-12-01 within 0.05 %.

| Quantity | 2026-12-01 | 2026-12-02 |
|---|---|---|
| Idle loop, log off / on (Hz) | 1751.44 / 1745.67 | 1752.16 / 1746.50 |
| Run loop, step 03 log on (Hz) | 1692.4, 1689.7 | 1693.07, 1690.38 |
| Run loop, step 04 log off (Hz) | 1697.7, 1695.1, 1695.2 | 1698.23, 1696.06, 1695.97 |
| Share, step 03 (Hz) | 846.2, 844.8 | 846.44, 845.19 |
| Loaded Run loop, 05 / 06 / FF-off 01 (Hz) | - | 1690.4-1690.8 / 1691.3-1691.9 / 1691.5-1691.9 |

- Share/loop is 0.5000 in every full window. At Run standstill the loop is 1745 Hz (share 872.5).
- The logging cost is the same as on 12-01: Idle -0.32 % (+1.85 us per pass), Run -0.25 %.
- Drive-tick intervals: 50-54 % are 3 passes (1.70-1.78 ms), 6-9 % fall at 1.90-2.10 ms, and 38-42 % are 4 passes (2.27-2.35 ms).
- `loop_period_last_us` percentiles depend on the sampler phase (p50 reads 565 or 600 us). Use the `loop_seq` mean: Idle 572.6 us, loaded Run 589-591 us.
- The FF build costs at most 0.4 % of loop rate: +0.40 us per pass by `#`, +2.0 us by BLG; the discrepancy is unresolved. FFL-18 execution itself costs nothing measurable (RL0244 = RL0245).

### 1.2 WQ-064 ripple A/B/C (05 ripple-ff RL0244, 06 ripple-fb RL0245, FF-off 01 RL0261; Opus agent A2)

Files are in the scratchpad `a2_ripple/` folder:
- `a2_overview.png`: includes the 1.5 -> 2.2 m/s ramp with the 2026-12-01 06 run for comparison.
- `a2_rl0244_stall.png`
- `results.json`

**06 ran the fw v38 law for the whole of Run, and the hold-rule vibration is gone.**
- Bit 3 cleared at 0.047 s, after the third 22-byte packet (`PI_LA_FALLBACK_PACKETS` 3, `teensy_controller.ino:9081`).
- Bit 0 dropped at the Idle->Run `resetDriveControlState()` (3.007 s). No FFL-18 output reached the motor.
- High-passed (25 Hz) I_cmd over the motion window: 1.110 A on RL0233 (2026-12-01) and 0.060 A on RL0245, recomputed like-for-like.
- Per-tick jumps over 4 A: 8.50 /s, now 0.017 /s; the one left is the legitimate 48.0 s zero cutoff.
- Spectral peak of the high-passed current on the ramps: 50 Hz before, now broadband at 28-29 Hz, the same as FF-off.
- D-149 a_ref hold: PASS, but the case is trivial here. The 23 window lies wholly in Idle, so the hold with the loop running is not exercised.

**06 against FF-off: equivalent, which is expected for the same law.**
- The first 8 launch ticks at 55 s are identical to 4 decimals (0.4319, 1.8571, 4.2353, 7.2626, 10.7006, then 12, 12, 12 A).
- Step 0->2 m/s: 1.828 s / 7.00 % (06) against 1.857 s / 7.40 % (FF-off). The HIL FF-off figure is 1.845 s / 8.55 %.
- RMS(v_act - v_T) over 12-47.9 s: 0.0231 against 0.0236 m/s.

**FFL-18 (05) against the fw v38 law (06 / FF-off).**

| Metric | 05 FFL-18 | 06 / FF-off fw v38 law |
|---|---|---|
| Ramp mean error v_act - v_T | -0.4 to -4.3 mm/s | -37 to -55 mm/s |
| Ramp lag max | 49-78 mm/s | 87-121 mm/s |
| Post-ramp overshoot (one-rev average) | 0.29-0.47 % | 9.0-9.9 % |
| RMS(v_act - v_T), 12-47.9 s | 0.0156 m/s | 0.0231 / 0.0236 m/s |
| Step 0->2 m/s settle / overshoot | 1.276 s / 0.93 % (HIL 1.229 s / 1.62 %) | 1.828-1.857 s / 7.0-7.4 % |
| Launch | 9.5247 A in one tick (HIL 9.5247 A) | 0.015 A first tick, 8.1 A peak, no rail time |
| High-passed I_cmd at holds | 0.0136-0.0213 A | 0.0113-0.0206 A (within run-to-run spread) |
| High-passed I_cmd within +-60 ms of ramp corners | 0.051-0.081 A (peaks 0.17-0.28 A) | 0.011-0.019 A |
| Stop pulses | -3.37 / -4.18 A, about 12 records | straight to 0 A |

- The 1x transfer |I1x/v1x| equals the repo |C(f_rot)| to within 1.9 % on all three logs (HIL bound +-15 %). The FF/v38 transfer ratio is 1.002 / 1.004 (the model gives 1).
- Raw 1x current follows each run's flywheel ripple: v1x 12.8-19.8 mm/s at 1 m/s from run to run.
- 05 reproduces the 2026-12-01 05 run: the step, launch, transfer ratios and high-passed current agree to within 1 %.
- The FFL-18 ripple excess sits at the unsmoothed ramp corners, as the model predicts.

**D-623 on 05: FAIL, from one stall only.**
- At 59.608 s a single 51.033 ms loop pass occurred, with the same signature as the I2C stalls of section 1.3.
- About 25 drive ticks were lost, and the `#` line over that interval reads drive 494.87 Hz.
- `ff_la_frame` jumped from 2977 to 2980.
- |e| reached 2.388, then decayed at `DRIVE_FF_CLK_GAIN` 0.03/frame (`drive_controller_coeffs.h:201`): below 0.5 after 27 frames.
- Outside the stall the maximum |e| is 0.21, and 0 ticks were at the hold.
- No other criterion is touched: v_act dipped 30 mm/s, inside the 2 % band.

**FF-off 01: the first-Run VESC stall again.** This was the first Run after the FF-off flash. I_cmd sat at +12 A with v_act 0 from 3.14 to 8.25 s. Score the FF-off 1.0 m/s hold on 12-15 s only (on that window the transfer is -0.3 % from |C|).

### 1.3 WQ-064 D-623 phase criterion and FF against FF-off on FTP-75 (07 RL0246, 08 RL0247, FF-off 02 RL0262; Opus agent A3)

Scripts and figures (scratchpad `a3_ftp75/`): `fig1_rl0246_phase_stalls.png`, `fig2_rl0246_stall_zoom.png`,
`fig3_rl0246_sendgap_hold.png`.

**Metadata.**
- RL0246 `ff_bits` sequence: 22 -> 30 at 0.029 s -> 31 at Run entry. WQ-073 had cleared the latch after step 06.
- RL0247 `ff_bits` 31 throughout; RL0262 `ff_bits` 12 throughout.
- All three logs sit inside the 64 MiB preallocation (at most 292945 of 390166 records). None shows the 4 MiB-period SD stall.

| Criterion | 07 RL0246 | 08 RL0247 | FF-off RL0262 | Verdict / class |
|---|---|---|---|---|
| D-623 \|ff_ph_err\| <= 0.5 at each new frame | max 2.477 at 235.500 s (223 Run frames > 0.5) | max 1.070 at 267.375 s (3 frames) | n/a | 07 FAIL: board I2C stall + laptop gaps; 08 FAIL as worded: one 62.4 ms laptop gap |
| Same, excluding 4 s after each stall or send gap (diagnostic) | 0.298 | 0.421 | - | PASS |
| 0 drive ticks with `ff_x_read` >= 2.0 | 26 (51.32-51.38 s: 10; 324.30-324.33 s: 16) | - | - | 07 FAIL: both bursts follow laptop send gaps (66.6, 73.6 ms) |
| Hold ticks < lost frames (FF 6.6 step 25) | - | 14 for 1365 lost (model 14 / 1364) | - | PASS |
| WQ-080 mean drive tick 2000 +- 0.05 us | 2003.31 (278 ticks lost in 11 stalls) | 1999.997 | 1999.995 | 07 FAIL (I2C, not SD); 08 and FF-off PASS |
| WQ-080 `loop_period_max_us` < 1 ms in Run | 51060 (11 passes in Run, 7 in motion) | 862 | 818 | 07 FAIL (I2C, not SD); 08 and FF-off PASS |
| Launch pulse (model 27.0 / 25.4 mA) | 28.12 / 27.70 mA | 28.24 / 28.15 mA | 0.90 / 0.96 mA | PASS |
| Ramp error 165-167 s within 1 mm/s (v_T = `ff_v_ref`) | -2.62 mm/s | -1.87 mm/s | -6.25 (vs v_sp) | FAIL: criterion not applicable (the yardstick is estimated speed) |
| 25 Hz high-pass ripple below FF-off | 0.0174 A | 0.0155 A | 0.0161 A | inconclusive: the 07/08 run-to-run spread (11 %) exceeds the effect |

**New board-side stall: I2C timeout in `pollAg105()` (board defect; mechanism medium-high confidence).**
- Eleven loop passes of 51.02-51.06 ms appear in RL0246, and one of 51.03 ms in RL0244 at 59.61 s. None appear in RL0247, RL0262 or any other log.
- Every stall starts 21.6 ms after the previous telemetry packet, on the pass where the `millis() - lastSend > 20` gate fires (`teensy_controller.ino:8322`). The next packet is stamped at the stall's end; the Teensy-side interval is 72 ms with `pkt_counter` +1.
- On that pass `pollAg105()` (`:8323`, `:18333`) runs `Wire.endTransmission(false)` + `Wire.requestFrom(0x30, 2)` (`:18436-18439`) whether or not the charger is powered. V_chg reads 0 V at every stall, so the charger is unpowered.
- WireIMXRT (Teensyduino 1.62.0 on the orchestration PC) aborts after `timeout > 50` ms. That matches the 51 ms passes.
- A NACK from an absent device returns in microseconds, so the bus was apparently held, for example by SCL stretched low. The cause is unverified.
- The 11 polls that stalled are out of about 16,360 on 07. Two clusters are periodic, at 2.613 s and 4.020 s spacing.
- Each in-motion stall:
  - loses about 25 drive ticks;
  - clamps `ff_x_read` at -1;
  - raises the phase error to 2.17-2.48 frame, which falls below 0.5 within about 0.5 s;
  - gives a one-tick I_cmd doublet of 1.0-6.2 A (the largest +6.15 A to 11.24 A at 50.781 s).
- No fault latched, but `detectFaults()` is blocked for 51 ms.
- `telemAvgOnSend()` is stamped after the poll (`:8324-8326`), so the telemetry-interval tracking does not show these stalls; only `loop_period_max_us` does.
- The Teensy core version on Ricky's laptop (the bench build) is unverified.

**Laptop side.**
- The 375 ms gap is in Idle, 1.8 s before Run (one of 14 startup gaps of 47-375 ms; the whole process stalled). It has no D-623 effect.
- The sender does not catch up after a stall. RL0246 ran 79 packets behind wall time for the rest of the run.
- The two in-motion send gaps (66.6 and 73.6 ms) give doublets of +7.92 A to the 12 A rail (51.342 s) and -9.40 A (324.334 s).

**FF against FF-off** (estimated speed; Run window from 2 s after entry):

| Metric | 07 FF | 08 FF+drop | FF-off |
|---|---|---|---|
| RMS v_act - v_sp (m/s) | 0.01545 | 0.01540 | 0.01573 |
| RMS acceleration error, 100 ms smoothing (m/s^2) | 0.169 | 0.167 | 0.162 |
| I_cmd RMS / peak (A) | 4.524 / 12.0 | 4.342 / 11.60 | 4.256 / 6.54 |
| Launch | one-tick 0 -> 9.525 A, peak 11.5 A | same | no step, peak 5.5-5.8 A |
| Bus energy (J), mean power | 3250.6, 9.73 W | 3117.5, 9.33 W | 2949.9, 8.83 W |

- FFL-18 improves the RMS speed error by 1.8 % on the bench, against 39 % on HIL.
- FFL-18 adds the D-138 standstill launch step.
- The energy falls in run order: session drift and a power cycle confound it. It is not attributable to FF.
- Battery: 07 8.120 -> 8.076 V (raw minimum 8.000); 08 8.080 -> 8.036 V (raw minimum 7.962); FF-off 8.243 -> 8.205 V. Share 0.50 at a 9.93 V bench FC.

**08 lost frames.** 14 hold ticks:
- 4 single ticks, each a scheduled drop followed by a late packet.
- 10 ticks after a 62.4 ms laptop gap that adjoined a scheduled drop.
- |e| on a d=2 frame is at most 0.179 (model 0.141).

**Open.**
- The cause of the I2C hold and of its periodicity. A Wire return-code and duration counter, or a logic analyser on pins 18/19, would settle it.
- A firmware fix needs a ruling: skip the poll while `chargerHasPower()` is false, and/or set a short Wire timeout.
- The corner-free ripple metric needs the D-513 corner list mapped to the compressed profile.
- The 2026-12-01 ramp error of -6.77 mm/s could not be reproduced with this method.

### 1.4 WQ-073 clear, step response and look-ahead faults (03 RL0243, 09 step-22 RL0248, 10 la-fallback RL0249, FF-off 03 RL0263; Opus agent A4)

Scripts and figures are in scratchpad `a4_fallback/`:
- `step22_2p0_1p2.png`
- `step22_accel_source.png`
- `step22_rampup.png`
- `lafallback_corner_stop.png`
- `exacttick_first_run.png`

**WQ-073 owner acceptance: PASS.** RL0248's `ff_bits` read 31 x42, then 23 at 0.0482 s, then 22 from Run entry at 3.0084 s to the end. Bit 3 clears at the third 22-byte packet in Idle, on both RL0248 and RL0263 (12 -> 4; the FF-off image carries WQ-073 too). The fw v38 law runs from Run entry: `ff_v_ref` / `ff_i_ff` / `ff_a_ref` are 0, and the launch command is 0.017 A, not 9.525 A.

**09 against FF-off against 2026-12-01 (hold rule) against the HIL-plant model:**

| Metric | RL0248 09 | RL0263 FF-off | RL0236 12-01 | model FEEDBACK | model FFL-18 |
|---|---|---|---|---|---|
| Ramp 0->2 m/s: max lag | 0.300 | 0.320 | 0.529 | 0.197 | 0.080 |
| Ramp: 50 Hz I_cmd line | 0.010 A | 0.011 A | 4.93 A | - | - |
| Overshoot after ramp; settle | 6.33 %; 0.72 s | 5.99 %; 0.68 s | 4.93 %; 1.04 s | 5.18 %; 0.65 s | 0.03 %; 0 s |
| Step 2.0->1.2: undershoot | 0.637 m/s | 0.536 m/s | 0.183 m/s | 0.162 m/s | 0.001 m/s |
| Step: time on -12 A rail | 1.099 s | 0.846 s | 0.094 s | 0.120 s | 0 |

- 09 matches the FF-off build, which is expected: both run the same law.
- The FF 6.6 step-29 wording ("reference lags about one frame") is NOT TESTABLE. It assumes the hold rule, and under D-146 a 22-byte-only link runs no shaper (test-design gap).

**VESC brake cut-out sets the step undershoot (new; rig condition).** Confidence is high that the motor coasts and medium on the cause.
- After the 2.0 -> 1.2 m/s step, -12 A is commanded, but from +0.10 to +0.50 s the deceleration is -0.99 m/s^2. That equals pure drag (I_hold x `DRIVE_FF_K_F` / `M_EFF`), so the motor delivers no brake torque.
- `V_rgn` rises above 15 V twice (peak 18.25-18.34 V raw).
- Source current is 0 from +0.02 to +1.17 s.
- The pattern fits a VESC over-voltage cut-out (`l_max_vin`, see `docs/charger_bq25798_wiring_design_2026-11-05.md` FR-50) with a fault hold of about 0.5 s. The VESC configuration is unverified.
- The same pattern appears on RL0263 and on RL0236. The HIL plant has no cut-out, so bench and model cannot agree on this step.

**10 la-fallback: PASS on every D-146 / D-149 point.**
- Bit 3 clears 40.7 ms into the 22-byte window, at the third packet (HIL bound 80 ms), and stays clear for the window.
- Bit 0 holds until the zero cutoff at 22.030 s.
- The latch is re-earned by the first 33-byte frame at 16.0099 s.
- `ff_a_ref` is 0 from the clear to the cutoff.
- The largest current step at the edges is 0.055 A, against the 0.25 A bound.
- D-623 outside the window: max 0.407 frame. One hold tick against about 90 lost frames.
- The a_ref hold is visible only at the stop. On 2026-12-01 an early look-ahead gave a_ref -2.0 and I_cmd -4.45 A in the last 22 ms. Here I_cmd stays at +4.66 A to the cutoff.
- The bench windows sit at constant setpoint, so a hold during a ramp is covered only by the HIL WQ-083 leg.
- The ramp-corner doublet at a dropped frame (6.01 s) is still present: -3.86 / +2.67 A, one tick each (12-01: -5.00 / +3.70 A). It belongs to the 33-byte path; WQ-073 neither causes nor touches it.

**03 first-Run stall: reproducible to the millisecond (rig condition and test-design gap).**
- MOT_PWR first closes at 3.0074 s (`switch_state` 35 -> 38 -> 39).
- I_cmd sits at +12 A from 3.153 s with v_act 0.
- Source current returns at 8.2942 s, 5.287 s after the close (12-01: also 5.287 s). Motion follows at 8.4031 s, with 11.4 % overshoot off the rail.
- This is very likely the VESC cold-boot time.
- The firmware has no VESC-ready gate, and the plan's first motion step meets a booting VESC.
- D-623 on 03: 0.103 frame, 0 hold ticks.
- Drive tick 1999.92 us; loop max 815-816 us on all four logs.

### 1.5 WQ-077 live EMS (step 11: 8 stopped attempts RL0250-RL0257 and the completed RL0258; 12 RL0259; 13 RL0260; Opus agent A5)

Scripts and figures are in scratchpad `a5_live/`:
- `fig1_icmd_simple_0239_vs_0258.png`: I_cmd, 12-01 against 12-02.
- `fig2_sweep_staircase.png`
- `fig3_soc.png`

**Law and vibration.**
- All three completed live steps ran the fw v38 law: `ff_bits` 22 on every Run record. RL0258 is a fresh boot and goes 18 -> 22.
- The 2026-12-01 hold-rule vibration is gone.

| Log | Law | I_cmd max/min (A) | HP RMS (A) | Jumps > 1 A /s | RMS(v_act - v_sp) in accel (m/s) |
|---|---|---|---|---|---|
| RL0239 (12-01 simple) | hold rule (31) | 12.00 / -8.78 | 2.346 | 47.58 | 0.4255 |
| RL0241 (12-01 SDP) | hold rule (31) | 12.00 / -8.93 | 2.312 | 45.93 | 0.4006 |
| RL0258 (simple) | fw v38 (22) | 7.46 / 0.00 | 0.260 | 0.01 | 0.0220 |
| RL0260 (SDP) | fw v38 (22) | 6.64 / 0.00 | 0.266 | 0.01 | 0.0216 |
| RL0262 (FF-off, profile FTP-75) | fw v38 (12) | 6.54 / 0.00 | 0.249 | 0.01 | 0.0205 |
| RL0246 (FFL-18, profile FTP-75) | FFL-18 (31) | 12.00 / -4.77 | 0.293 | 0.08 | 0.0181 |

The remaining high-pass content is the once-per-revolution ripple of about 0.5 A at about 5 Hz. RL0246's 12 A peaks are the known FFL-18 standstill launch step (`drive_ff_prototype.md` section 2 item 4).

**WQ-077 owner acceptance: PASS on 11, 12 and 13.**
- Every Run ended 2->3->1 with 0 faults and 0 dropped records.
- The BLG `start_millis` equals `index.csv` `teensy_ms_log_open`.
- The rosbags read clean.
- Drive tracking on 11: RMS error 0.0167 m/s.
- Mean drive tick 1999.997-1999.999 us; no loop pass over 1 ms.

**Eight aborts.**
- The node died 3.002-3.014 s after it reported ready. That is the first tick after the 3.0 s `start_delay`, where `elapsed == 0.0` reaches the `t <= 0` 2-tuple return (`tools/pi_ros_nodes/drive_cycle_node_newbuild.py:145-146`, unpacked at `:225`).
- 3.0 s is exactly 192 steps of a 15.625 ms clock, and the add is exact at this uptime, so the crash is nearly certain: 8 of 8 here, 9 of 10 over both days. WQ-081 assumed about 30 %.
- No board effect: v_sp 0, v_act 0, no fault, SAFE then 2->3->1 within 12-25 ms, Run log closed with 0 dropped.
- WQ-081 owner acceptance is NOT TESTABLE on the 1.2.0 exe. The fix is commit bd96b15 (1.2.1), and that zip is not rebuilt.

**Provenance.** Steps 11 and 13 ran a laptop-patched `drive_cycle_node_newbuild.py`:
- Patched SHA-256 `4cb5d8aa...c7db9a`; the pinned SHA in `SOURCES.json` is `3cfce89e...821ca`.
- The patched file is not in the repo.
- Its behaviour fits the change request (`docs/pi_drive_cycle_change_request_20261202.md`).

**EMS comparison: uninformative again (test-design gap).**
- Simple asked for share 0.0 on all messages, because SoC 0.97 is above `SOC_HIGH` 0.78.
- SDP asked for 0.16, and `charge_goal` 1 on 77.3 % of messages.
- Both were sent 0.16 with `charge_goal` 0.
- Delivered median share was 0.200 / 0.222, and the FC coulomb fraction 0.197 / 0.203.
- On SDP, FC_BUS was open from Run entry until motion started (3.09-29.54 s), as on 2026-12-01.

**Sweep (12).**
- The staircase is 7 levels up and down per 20 s, so each segment lasts 1.67 s.
- With I_tot median 0.28 A, `clip_feasible` limited the sent share to about 0.41-0.60. In practice only three levels were exercised (about 0.44 / 0.50 / 0.55).
- Tracking median |delivered - sent| was 0.017, with 0 FC_BUS falls. Exercising the full range needs a higher hold speed.

**SoC EKF.** The EKF drop against the coulomb drop was 2.02 (simple, the first run after the recharge), 1.32 (sweep) and 0.90 (SDP). The absolute SoC is not trustworthy: R0 is a 0.05 ohm placeholder, and OCV and surface-charge effects near full charge are unseparated.

**Laptop stalls.**
- The maximum send gap was 37.7 / 59.0 / 93.9 ms, all whole-process stalls.
- That leaves margins of 262 / 241 / 206 ms to the 300 ms SAFE; on 2026-12-01 the margin was 80 ms.

**Open (unverified).**
- RL0258 started from the fresh boot with `switch_state` 35 in Idle (MOT_PWR open). MOT_PWR closed at Run entry through the State-2 guard path, with no fault. Why the State-0 bring-up left MOT_PWR open is not known (`teensy_controller.ino:9704-9710`).
- RL0258's first launch peak was 7.46 A against 6.6 A on the other fw v38 logs.

### 1.6 Link, health and bookkeeping audit (all 24 run folders; Sonnet agent A6)

Scripts and figure: scratchpad `a6_health/` (`a6_session.png`: V_batt per step and laptop send gaps over 30 ms).

**Bookkeeping.**
- Every Run log closed with dropped 0, abandoned 0, close reason `disarm` and error 0. The usb.log close count equals the decoded records and the trailer `records_written`.
- RL0242-RL0263 run contiguously. RL0250-RL0256 (step-11 attempts a-g) exist only on the card and in `index.csv`; each ran about 9.6 s with `switch_state` 38 only and v_actual 0.
- `index.csv` `teensy_ms_log_open` matches the BLG `start_millis` within 1 ms.

**WQ-082 grid rule on send times.**
- The rule uses a per-segment re-anchored 20 ms grid. FAIL means a gap over 100 ms; WARN means a soft threshold was exceeded.
- PASS: 01, 03-06, 09, 11a, 11f, 11g, 11i, 12, 13 and ffoff 01-03. Step 13's maximum gap of 93.9 ms is the closest to the cap.
- FAIL: 02 (110 ms, Idle), 07 (seven gaps over 100 ms, max 375 ms, all in Idle before Run entry at about 3.1 s), 11b (280 ms inside Run, during the node failure) and 11d (138 ms).
- WARN: 11c, 11e and 11h.
- 08 and 10 are not scored by design; they show no unexplained gap over 62 ms.
- The rule text needs three additions: the anchor choice, the WARN/FAIL mapping, and the treatment of designed gaps.
- Every laptop stall was a whole-process stall (the receive side stalled too, 340 ms on 07 and 314 ms on 11b). The Teensy kept its 21 ms telemetry cadence throughout, with 0 faults and no watchdog trip (the longest gap in Run was 280 ms against the 500 ms watchdog).
- Classification: emulator/host defect, cause not instrumented (WQ-081). No packet-rate FAIL is a board result.

**Board-side stalls (new).**
- Loop passes of 51.0-51.6 ms occur only in RL0244 (1, at +59.56 s) and RL0246 (11: four of 51.60 ms at +7.9 to +18.5 s and seven of 51.07 ms from +50.7 to +269.0 s). They are absent in the other 13 logs.
- Each stall costs the board 1-2 look-ahead frames: they were sent but never appear in `ff_la_frame` (RL0244 2, RL0246 21).
- The cause is open; an SD-busy mechanism is unverified.

**End-of-step telemetry gap.** Every step with a Run log shows one telemetry gap of 31-85 ms at the Run-log close in Idle. The 2026-12-01 hand-off recorded `rlog_close_ms` 33.

**Telemetry integrity.** `pkt_counter` has 0 breaks and 0 duplicates in all 24 files. `fault_flags`, `error_code`, `charger_status` and `I_charge` are 0 throughout. `switch_state` takes only 35, 38 and 39.

**Battery and bus.**
- The session minimum was 7.966 V raw in step 08, a 0.37 V margin to the 7.6 V stop.
- The pack was recharged and the board power-cycled between step 11h (8.02 V rest, 14:10) and 11i (8.34 V, 14:29).
- The FF-off flash followed step 13; the 0.07 V rise over 9 min is relaxation.
- V_bus 15.75-15.97 V. V_fc 9.65-10.25 V from a bench supply; I_fc at most 0.93 A. No FC charging.

