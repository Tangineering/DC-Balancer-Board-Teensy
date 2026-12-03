# PLAN_SUMMARY - fw39-bench subset, 2026-12-02 16:51 (flywheel phase offset)

## 1 Scope and rig change

This plan ran five steps of `fw39-bench` on the vehicle Teensy with PiEmulator 1.2.0 and the same fw v39 FF-on image as
`../plan_fw39-bench_20261202_134354/` (WQ-073 and WQ-080 on the image; `[BUILD] FW=39 BENCH_TEST=1 HIL_SIM=0
USE_ETHERNET=1 USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0`).

| Step | Run log | Law (`ff_bits`) | Baseline at 13:43 |
|---|---|---|---|
| 05 ripple-ff | RL0264 | FFL-18 (18 > 30 > 31) | RL0244 |
| 06 ripple-fb | RL0265 | fw v38 law (31 > 23 > 22) | RL0245 |
| 07 ftp75-ff | RL0266 | FFL-18 (22 > 30 > 31) | RL0246 (RL0247, FF-off RL0262) |
| 09 step-22 | RL0267 | fw v38 law (31 > 23 > 22) | RL0248 |
| 13 live-sdp-ftp75 | RL0268 | fw v38 law (22) | RL0260 |

Before this plan the operator mapped the high and low points of the two rear flywheels and turned them to 180 degrees
offset from each other; before, they were approximately in phase. Each flywheel has about 0.040 in (1.0 mm) of
eccentricity. The change targets the once-per-revolution (1x) load on the rig. Every Run log closed with reason
`disarm` and 0 dropped records. The battery sat at 8.12-8.21 V, against 8.02-8.20 V in the baseline.

## 2 Method

The 1x amplitude is a least-squares lock-in of `I_cmd` and `v_act` on the encoder angle (180 counts per revolution),
with an offset and a linear trend, over the last 6 s of each hold (`hil:drive-ripple-meas-ff` profile, holds at 1.0 /
1.5 / 2.2 / 2.7 m/s). The 2x and 3x amplitudes use the same fit at two and three times the angle. On the FTP-75 and
step logs the fit uses the residual from a 0.5 s moving average on samples with `v_act` > 0.8 m/s. The baseline was
re-run through the same scripts (scratchpad `r1702/ana.py`, `win.py`, `cyc.py`, derived from the A2 ripple scripts).

## 3 Results

### 3.1 Ripple profile holds

Table 1 gives the 1x amplitudes. The 1.0 m/s hold of RL0264 is excluded: the first Run after the boot sat at +12 A with
`v_act` 0 from 3.2 s to about 8.5 s (the known first-Run VESC boot stall), and the recovery reaches into the hold.

Table 1 - 1x `I_cmd` [A] and 1x `v_act` [m/s] at the holds.

| Hold | FF before (RL0244) | FF after (RL0264) | Change | fw v38 law before (RL0245) | fw v38 law after (RL0265) | Change |
|---|---|---|---|---|---|---|
| 1.0 m/s, I | 0.457 | excluded | - | 0.563 | 0.436 | -23 % |
| 1.5 m/s, I | 0.432 | 0.341 | -21 % | 0.426 | 0.272 | -36 % |
| 2.2 m/s, I | 0.450 | 0.353 | -22 % | 0.460 | 0.370 | -20 % |
| 2.7 m/s, I | 0.390 | 0.324 | -17 % | 0.387 | 0.325 | -16 % |
| 1.0 m/s, v | 0.0160 | excluded | - | 0.0198 | 0.0152 | -23 % |
| 1.5 m/s, v | 0.0157 | 0.0124 | -21 % | 0.0154 | 0.0099 | -36 % |
| 2.2 m/s, v | 0.0173 | 0.0135 | -22 % | 0.0177 | 0.0141 | -20 % |
| 2.7 m/s, v | 0.0155 | 0.0129 | -17 % | 0.0152 | 0.0131 | -14 % |

The 1x current fell by 16-36 % and the 1x speed by 14-36 %. The run-to-run spread before the change was at most 2.5 %
at 1.5-2.7 m/s (RL0244, RL0245 and the FF-off RL0261 agree to 0.426-0.460 A), so the reduction is a rig effect. The
transfer `I1x / v1x` (25-28 A per m/s) and the phase of current against speed (131-151 degrees) are unchanged, which is
consistent with the same drive law acting on a smaller 1x disturbance.

The 2x components grew: 2x `I_cmd` rose from 0.016-0.043 A to 0.032-0.055 A and 2x `v_act` from 0.0005-0.0016 to
0.0017-0.0023 m/s. A 180-degree offset cancels the odd harmonics of two equal eccentricities and adds their even
harmonics, so this growth is expected. The 2x current remains 10-20 % of the 1x current.

The 1x amplitude is steady within each hold: on 2-revolution windows its phase varies by 11-21 degrees, as in the
baseline, so the two flywheels do not drift against the encoder. However, after the change the two builds differ more
at 1.5 m/s (0.341 against 0.272 A, 25 %) than before (1.4 %). A residual made of two partly cancelling components is
more sensitive to small differences between runs; this explanation is unverified.

The mean hold current changed by -3.0 % to +0.6 % (FF 4.53-5.91 A before, 4.39-5.83 A after), so the average rig
resistance is unchanged within the battery and session drift. The 25 Hz high-passed `I_cmd` (0.012-0.030 A at the
holds) and the step response (FF overshoot 0.93 % against 1.09 %, settle 1.276 s on both; fw v38 law 7.00 % against
7.01 %) are unchanged; the 1x band (2-6 Hz) lies below that filter.

### 3.2 FTP-75, live EMS and step-22

Table 2 gives the cycle metrics. The yardstick is the estimated speed `v_act`.

Table 2 - Cycle-level 1x amplitude and RMS speed error (Run window, t >= 2 s).

| Step | Before | After | 1x `I_cmd` [A] | 1x `v_act` [m/s] | RMS(`v_act` - `v_sp`) [m/s] |
|---|---|---|---|---|---|
| 07 ftp75-ff | RL0246 | RL0266 | 0.354 -> 0.296 (-16 %) | 0.0152 -> 0.0125 (-18 %) | 0.01570 -> 0.01427 (-9.1 %) |
| 13 live-sdp | RL0260 | RL0268 | 0.351 -> 0.299 (-15 %) | 0.0150 -> 0.0126 (-16 %) | 0.01630 -> 0.01493 (-8.4 %) |

On FTP-75 the three baseline logs (RL0246 and RL0247 FF-on, RL0262 FF-off) agree to 0.346-0.354 A, so the 16 % drop
is again outside the run-to-run spread. The 9 % cut in RMS speed error is five times the 1.8 % that FFL-18 gave over
the FF-off build on the same cycle (`../plan_fw39-bench_20261202_134354/PLAN_SUMMARY.md` item 4).

Step 09 holds only about 12 s of motion: its 1x `I_cmd` fell from 0.480 to 0.243 A and its RMS speed error from 0.172
to 0.152 m/s, but too few revolutions are in the fit to quantify the change. The step-22 undershoot from the VESC brake
cut-out is outside the scope of this summary.

### 3.3 Other observations

- RL0264 carries one 51.03 ms loop pass at 38.22 s, the WQ-085 Ag105 Poll Stall signature; it falls in the 2.2 -> 2.7
  m/s ramp, outside every hold window. The other four logs have no pass above 1 ms after the first second.
- RL0264 repeats the first-Run VESC boot stall (about 5.3 s at +12 A with `v_act` 0).
- The live SDP step again ran at a share of 0.180 +- 0.056; the laptop send interval reached 128.4 ms once.

## 4 Interpretation and open points

The 180-degree flywheel offset removes about one fifth of the once-per-revolution ripple: 16-22 % at 1.5-2.7 m/s and on
FTP-75 with FFL-18, 16-36 % on the fw v38 law. About 80 % of the 1x content remains. The logs cannot separate the
remainder into its candidate causes, which include unequal flywheel eccentricities or an imperfect 180-degree setting,
drive-wheel runout, and an encoder-disc measurement artefact. The bench has no true-speed reference, so the drive loop's
response to a real force and to a measurement artefact cannot be told apart here (the HIL `drive-ripple-meas` and
`drive-ripple-force` legs separate them only in simulation).

A repeat of step 05 or 06 on the next boot would confirm the 1.5 m/s value and the FF 1.0 m/s hold. A run with one
flywheel removed, or turned in steps of 45 degrees, would measure each flywheel's 1x contribution.
