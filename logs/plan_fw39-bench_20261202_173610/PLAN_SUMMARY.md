# PLAN_SUMMARY - fw39-bench subset, 2026-12-02 17:36 (encoder on the front driveshaft)

## 1 Scope and rig change

This plan ran the same five steps of `fw39-bench` as `../plan_fw39-bench_20261202_165139/`, on the vehicle Teensy with
PiEmulator 1.2.0 and the same fw v39 FF-on image (`[BUILD] FW=39 BENCH_TEST=1 HIL_SIM=0 USE_ETHERNET=1
USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0`).

| Step | Run log | Law (`ff_bits`) | 16:51 run | 13:43 run |
|---|---|---|---|---|
| 05 ripple-ff | RL0269 | FFL-18 (18 > 30 > 31) | RL0264 | RL0244 |
| 06 ripple-fb (stopped attempt) | RL0270 (not in the folder) | - | - | - |
| 06 ripple-fb | RL0271 | fw v38 law (18 > 22) | RL0265 | RL0245 |
| 07 ftp75-ff | RL0272 | FFL-18 (22 > 30 > 31) | RL0266 | RL0246 |
| 09 step-22 | RL0273 | fw v38 law (31 > 23 > 22) | RL0267 | RL0248 |
| 13 live-sdp-ftp75 | RL0274 | fw v38 law (22) | RL0268 | RL0260 |

The rear flywheels stayed at the 180-degree offset of the 16:51 run. In addition, the operator moved the encoder from
the rear driveshaft to the front driveshaft, whose flywheels have about 0.007 in (0.18 mm) of runout, against about
0.040 in (1.0 mm) on the rear. The encoder therefore measures a different shaft from the two earlier runs. Every
completed Run log closed with reason `disarm` and 0 dropped records; the battery sat at 8.03-8.18 V.

## 2 Method

The method is that of the 16:51 summary, section 2 (scratchpad `r1736/ana.py`, `cyc.py`, copied from `r1702`). In
addition, `r1736/fscan.py` fits a sinusoid at a free frequency between 0.85 and 1.15 times the rotation rate on the
time axis, and `r1736/spec.py` gives Welch band RMS values of `I_cmd` over each hold. These two measures do not use
the encoder angle, so they also detect a once-per-revolution component that is not phase-locked to the front shaft.

## 3 Results

### 3.1 Ripple profile holds

Table 1 gives the 1x amplitudes. The 1.0 m/s hold is excluded on both new logs: RL0269 and RL0271 each start with the
first-Run VESC boot stall (5.50 s and 4.95 s at +12 A with `v_act` 0), and the recovery reaches into the hold.

Table 1 - 1x `I_cmd` [A] and 1x `v_act` [m/s] at the holds; change of the 17:36 run against the 16:51 run and against the 13:43 run.

| Law, hold | 13:43 | 16:51 | 17:36 | Against 16:51 | Against 13:43 |
|---|---|---|---|---|---|
| FFL-18, 1.5 m/s, I | 0.432 | 0.341 | 0.140 | -59 % | -68 % |
| FFL-18, 2.2 m/s, I | 0.450 | 0.353 | 0.131 | -63 % | -71 % |
| FFL-18, 2.7 m/s, I | 0.390 | 0.324 | 0.151 | -53 % | -61 % |
| fw v38 law, 1.5 m/s, I | 0.426 | 0.272 | 0.183 | -33 % | -57 % |
| fw v38 law, 2.2 m/s, I | 0.460 | 0.370 | 0.116 | -69 % | -75 % |
| fw v38 law, 2.7 m/s, I | 0.387 | 0.325 | 0.147 | -55 % | -62 % |
| FFL-18, 1.5 / 2.2 / 2.7 m/s, v | 0.0157 / 0.0173 / 0.0155 | 0.0124 / 0.0135 / 0.0129 | 0.0050 / 0.0051 / 0.0061 | -53 to -62 % | -61 to -71 % |
| fw v38 law, 1.5 / 2.2 / 2.7 m/s, v | 0.0154 / 0.0177 / 0.0152 | 0.0099 / 0.0141 / 0.0131 | 0.0066 / 0.0045 / 0.0059 | -33 to -68 % | -57 to -75 % |

The 1x current fell to 0.12-0.18 A, which is 31-67 % of the 16:51 value and 25-43 % of the 13:43 value. The transfer
`I1x / v1x` (25-28 A per m/s) and the phase of current against speed (131-150 degrees) are unchanged, so the drive law
responds to the measured 1x speed as before. The free-frequency fit agrees with the angle lock-in to 0.02 A (for
example 0.131 against 0.140 A at FFL-18 1.5 m/s) and peaks at 0.98-1.02 times the rotation rate. Therefore no
once-per-revolution component that drifts against the front shaft remains hidden from the lock-in.

The 2x current is 0.041-0.054 A, the same as at 16:51 (0.032-0.055 A). It is now 30-40 % of the 1x current. The Welch
RMS of `I_cmd` in the 0.5-8 Hz band fell by 27-51 % (FFL-18 1.5 m/s 0.264 to 0.132 A, 2.7 m/s 0.231 to 0.114 A; fw v38
law 0.201 to 0.146 A and 0.232 to 0.113 A). The 8-40 Hz band (0.039-0.055 A) and the 40-250 Hz band (0.004-0.012 A)
are unchanged. A peak at 7.3 Hz (0.050 A) remains on the FFL-18 1.5 m/s hold; its source is not identified.

The mean hold current changed by -4 % to +2 % and the step response is unchanged within 0.5 percentage points (FFL-18
overshoot 1.19 % against 1.09 %, settle 1.260 s against 1.276 s; fw v38 law 7.43 % against 7.01 %, settle 1.865 s
against 1.862 s).

### 3.2 FTP-75, live EMS and step-22

Table 2 gives the cycle metrics (Run window, t >= 2 s; 1x on the residual from a 0.5 s moving average with `v_act` >
0.8 m/s).

Table 2 - Cycle-level 1x amplitude and RMS speed error over the three runs.

| Step | Logs (13:43 / 16:51 / 17:36) | 1x `I_cmd` [A] | 1x `v_act` [m/s] | RMS(`v_act` - `v_sp`) [m/s] |
|---|---|---|---|---|
| 07 ftp75-ff | RL0246 / RL0266 / RL0272 | 0.354 / 0.296 / 0.117 | 0.0152 / 0.0125 / 0.0050 | 0.01570 / 0.01427 / 0.01318 |
| 13 live-sdp | RL0260 / RL0268 / RL0274 | 0.351 / 0.299 / 0.108 | 0.0150 / 0.0126 / 0.0048 | 0.01630 / 0.01493 / 0.01376 |

Against the 16:51 run, the 1x current fell by 60 % on FTP-75 and by 64 % on the live SDP step, and the RMS speed
error fell by 7.6 % and 7.8 %. Against the 13:43 run the RMS speed error is 16.1 % and 15.6 % lower. Step 09 (about
12 s of motion) shows a 1x current of 0.020 A against 0.243 A, but too few revolutions are in the fit to quantify it.

### 3.3 Other observations

- The first step-06 attempt (17:37) stopped 8.7 s after Run entry with `S-02/S-26 telemetry lost > 450 ms`: the laptop
  lost COM8 (`WinError 995`) while the motor sat in the VESC boot stall (`v_actual` 0, `I_batt` about 4 A). The board
  `millis` count runs on through the retry, so the Teensy did not reset. RL0270 is not in the folder.
- The retry RL0271 again started with the VESC boot stall although it was not the first Run after the Teensy boot. The
  logs do not show whether the VESC lost power during the stopped attempt.
- No log has a loop pass above 1 ms after the first second; the WQ-085 Ag105 Poll Stall did not occur in this plan.

## 4 Interpretation and open points

With the encoder on the front driveshaft, the once-per-revolution motor-current ripple at the holds is 0.12-0.18 A,
about 60 % below the 16:51 run and about 68 % below the 13:43 run; on FTP-75 and the live SDP step the fall is 60-64 %
and 67-69 %. The 2x content and the content above 8 Hz did not change, so the 2x is now a larger share of the
remainder.

The change combines two effects that the logs cannot separate. A smaller measurement artefact (the rear shaft or its
eccentric flywheels modulating the encoder reading) lowers the measured 1x speed directly. A real speed ripple on the
rear shaft that the front shaft does not follow also disappears from the measurement. In both cases the drive loop
receives a smaller 1x error, so the 1x motor current is lower; that current reduction is a real effect. However, the
bench has no true-speed reference, so the logs cannot show how much true vehicle speed ripple remains at the rear
flywheels. The front runout is 18 % of the rear runout, while the 1x current fell to 31-67 % of the 16:51 value, so
the remaining 1x is not proportional to the runout alone.

A run with the encoder back on the rear shaft and the front flywheels at the same settings would show whether the
reduction comes from the encoder location. A repeat of steps 05 and 06 without the VESC boot stall would give the
1.0 m/s holds.
