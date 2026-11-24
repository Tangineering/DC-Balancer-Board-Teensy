# Drive Reference Feedforward — Prototype on fw v38

Status: prototype on branch `claude/drive-ff`, based on fw v38 (`b73983f`, PENDING FLASH).
The feature is compiled in and **disabled by default** (`USE_DRIVE_FEEDFORWARD 0`). The
default build is fw v38 bit-for-bit. A flashed build with the feature enabled is a control-law
change and requires its own `FW_VERSION`.

## 1. Purpose

The fw v37 and fw v38 drive laws lowered the velocity-loop crossover to 6.55 rad/s so that the
loop amplifies the once-per-revolution speed ripple less (rotation-band |C·S| 0.28–0.41 of
fw v35). The cost is reference tracking: the fw v37 HIL run measured 1.9 times the fw v28
Run-window RMS speed error on `ems-drive-cycle`, 12.6 % overshoot on a 1.2 m/s step, and a
0.32 m/s undershoot below a 0.4 m/s brake target.

This prototype adds a second degree of freedom: a reference shaper, a model-inverse
feedforward current, and a feedback error taken against a delayed reference. All three read
the reference only. Therefore the loop transfer P·C, the stability margins and the
rotation-band noise rejection of fw v38 do not change.

## 2. Structure

### 2.1 Control law

The command is

    i_cmd = clamp( C(z)·(v_traj(t − Td_est) − v_meas) + i_ff )

where C(z) is the unchanged fw v38 Youla-H law, `v_traj` is the shaped reference,
`Td_est` is the velocity-estimator delay, and

    i_ff = k_ff · ( m_eff·a_traj + F_c·sat(v_traj / V_EPS) + b_eff·v_traj ) / K_F

The tracking error with feedforward F is e = S·(1 − P·F)·r. A perfect plant inverse gives zero
reference-tracking error at any loop bandwidth; a model error leaves the residual (1 − P·F).

### 2.2 Reference shaper

The shaper runs inside the controller's 2 ms gate (`youlaController_DriveFF()`).

1. `v_setpoint` is rate-limited at `DRIVE_FF_A_MAX` = 2.0 m/s².
2. The rate-limited setpoint passes a first-order filter, `DRIVE_FF_TAU_REF_S` = 20 ms. The
   filter output is `v_traj`.
3. `a_traj` is the exact discrete slope of `v_traj`. The speed and the acceleration therefore
   describe one trajectory: when `v_traj` stops, `a_traj` is already zero.
4. After every `resetDriveControlState()` (zero cutoff, Idle→Run, manual-velocity entry,
   `haltMotorOutput()`, encoder direction flip), the shaper seeds `v_traj` and its history from
   `v_actual`. A coasting vehicle therefore receives no braking transient when the loop
   restarts.

The filter also smooths the Pi's 50 Hz setpoint staircase. Its cost is a 20 ms reference lag.
An earlier version of the prototype filtered only the acceleration (40 ms). At the end of a
deceleration ramp, that acceleration decayed for about 40 ms after the reference had stopped,
and the feedforward kept braking. The undershoot was about A_MAX·τ = 0.08 m/s (Section 4.1).

`DRIVE_FF_A_MAX` is above the ~1.7 m/s² that the 12 A rail allows at 2 m/s. The Hanus term
absorbs the part of the demand that the rail removes.

### 2.3 Delayed feedback reference

The velocity estimator publishes the average of the last `ENC_PERIOD_AVG_N` slot periods, so
`v_actual` lags the true speed by about

    Td_est(v) = (N + 1)·pitch / (2v)

(`plant_mimo.td_est()`; 4.0 ms at 2 m/s, 8.0 ms at 1 m/s). On a ramp at acceleration a, a
perfectly tracking vehicle still shows an error of a·Td_est, and the feedback answers it with
current that the feedforward already supplies. The feedback therefore compares `v_actual` with
`v_traj` delayed by `driveFfErrorDelayTicks(v_traj)` = round(Td_est(|v_traj|)/Ts). The delay is
capped at `DRIVE_FF_DELAY_MAX_TICKS` = 32 ticks (64 ms, the Td_est at 0.125 m/s). The delay
depends on the reference only.

### 2.4 Anti-windup

`driveControllerStepFF(e, uff)` adds `uff` before the clamp. The Hanus conditioning term is
L·(clamp(u_fb + uff) − (u_fb + uff)). If the clamp acted on the feedback part only, the
feedback states would wind up against headroom that the feedforward had already used. With
`uff` = 0 the function is bit-identical to the fw v18–v38 step.

### 2.5 Constants

Table 1 lists the constants. The plant values are copied from
`controller_design_MIMO/plant_mimo.py`, the calibrated model on which the fw v37 and fw v38
laws were synthesized. Each plant value is marked `TODO(calibrate)` in the firmware.

Table 1 — Feedforward constants.

| Constant | Value | Source |
|---|---|---|
| `DRIVE_FF_K_F` | 0.7538 N/A | `force_per_amp()`: K_T·ETA_DT·PHI/R_TIRE; ETA_DT 0.85 is uncalibrated |
| `DRIVE_FF_M_EFF` | 3.5 kg | `M_EFF` |
| `DRIVE_FF_F_C` | 2.00 N | `F_COULOMB`, thermal spread 1.75–2.19 N |
| `DRIVE_FF_B_EFF` | 0.534 N·s/m | `B_EFF_NOM`, local slope at 2.0 m/s |
| `DRIVE_FF_GAIN` | 1.0 | design choice (Section 4.3) |
| `DRIVE_FF_A_MAX` | 2.0 m/s² | Section 4.2 sweep |
| `DRIVE_FF_TAU_REF_S` | 20 ms | Section 4.1 |
| `DRIVE_FF_V_EPS` | 0.10 m/s | Coulomb sign smoothing; static-asserted above `V_SP_ZERO_THRESH` |
| `DRIVE_FF_DELAY_MAX_TICKS` | 32 | delay cap, 64 ms |

## 3. Simulation method

`controller_design_MIMO/drive_ff_study.py` parses the fw v38 coefficients from
`teensy_controller/drive_controller_coeffs.h` and closes them, with the firmware's Hanus
conditioning, around a nonlinear plant:

- a 2 ms zero-order hold, the VESC transport delay (2 ms) and current lag (1 ms);
- m_eff·dv/dt = K_F·i_m − sgn(v)·(F_c + b_eff·|v|), with static friction at v = 0;
- the speed estimator as a transport delay Td_est(v), with the 0.053 m/s timeout floor;
- the `V_SP_ZERO_THRESH` zero cutoff (0 A and a controller reset).

The study's shaper, delay function and delay cap are the same as the firmware's. The model
does not include the estimator's period quantization, encoder defects, the concave drag curve
below 1.5 m/s (Section 4.3 brackets it with b ×0.5 and ×3), a direction-dependent driveline
efficiency (Section 4.4), or bus dynamics. The plant's measurement delay is exactly Td_est(v),
so the delayed reference is evaluated against a matched delay model.

Three configurations are compared: `v38` (the shipped 1-DOF law), `shape` (the law on the
shaped and delayed reference, no feedforward) and `ff` (shape plus feedforward). The full
output is `controller_design_MIMO/figures/drive_ff_study_output.txt`.

## 4. Results

### 4.1 Steps

Table 2 shows the response to raw Pi setpoint steps. Overshoot is in percent of the step;
settling uses a 2 % band; undershoot (us) is the distance below a lower target.

Table 2 — Step responses (simulation, nominal plant).

| Step (m/s) | v38 overshoot / settle | ff overshoot / settle |
|---|---|---|
| 0 → 2.0 | 8.9 % / 1.82 s | 1.0 % / 1.19 s |
| 1.0 → 1.5 | 19.9 % / 1.14 s | 0.5 % / 0.47 s |
| 1.5 → 2.2 | 17.5 % / 1.25 s | 0.9 % / 0.62 s |
| 2.2 → 2.7 | 19.0 % / 1.16 s | 0.6 % / 0.53 s |
| 2.0 → 1.2 | 21.7 % / 1.16 s, us 0.17 | 1.3 % / 0.41 s, us 0.01 |
| 2.0 → 0.4 | 22.5 % / 1.26 s, us 0.36 | 0.7 % / 0.80 s, us 0.01 |

The shaper alone (`shape`) changes the overshoot by less than 7 percentage points. The
improvement comes from the feedforward.

Table 3 shows how the shaper revision removed the deceleration overshoot. The first prototype
filtered only the acceleration (40 ms) and compared the measurement with the undelayed
reference.

Table 3 — Deceleration overshoot by shaper variant (2.0 → 1.2 / 2.0 → 0.4 m/s).

| Variant | Overshoot | UDDS 50 Hz RMS error (m/s) |
|---|---|---|
| Acceleration filter 40 ms, undelayed error (first prototype) | 11.7 % / 6.8 % | 0.0030 |
| Plant without estimator delay (diagnostic) | 9.8 % / 4.4 % | — |
| Acceleration filter 2 ms (diagnostic) | 3.1 % / 2.8 % | 0.0841 |
| Delayed error only | 10.3 % / 4.9 % | 0.0022 |
| Trajectory filter 20 ms (consistent pair) | 2.8 % / 2.6 % | 0.0025 |
| Trajectory filter 20 ms and delayed error (this design) | 1.3 % / 0.7 % | 0.0024 |
| Trajectory filter 40 ms and delayed error | 0.9 % / 0.4 % | 0.0039 |

The acceleration-filter lag was the main cause. Removing the filter alone is not usable: the
50 Hz staircase then produces 9 A feedforward spikes. The 20 ms trajectory filter keeps the
staircase smoothing without the speed and acceleration disagreeing at the ramp end. A 40 ms
trajectory filter lowers the overshoot further, but its reference lag raises the UDDS error.
The cost of the revision is a longer settling time on acceleration steps: 0.31–0.50 s with the
first prototype, 0.47–0.62 s with this design.

### 4.2 Region staircase and A_MAX

A 1.0 / 1.5 / 2.2 / 2.7 / 1.5 / 1.0 m/s staircase with 4 s dwells reproduces the
`ems-y-b30-v1` shape. Measured against the raw setpoint, the RMS error is 0.1287 m/s for v38
and 0.1453 m/s for ff. Both are dominated by the acceleration-limited transient after each
step, which no controller can remove. Measured against the shaped reference, the ff error is
0.0111 m/s.

Table 4 shows the `DRIVE_FF_A_MAX` sweep on the same staircase.

Table 4 — A_MAX sweep (ff).

| A_MAX (m/s²) | RMS(v − v_sp) (m/s) | Max overshoot | Time on rail |
|---|---|---|---|
| 1.2 | 0.1812 | 1.0 % | 0.5 % |
| 1.6 | 0.1586 | 1.3 % | 0.9 % |
| 2.0 | 0.1453 | 1.3 % | 3.6 % |
| 3.0 | 0.1283 | 3.2 % | 2.3 % |
| 6.0 | 0.1228 | 5.0 % | 2.5 % |

2.0 m/s² keeps the overshoot at 1.3 % with a lower raw-setpoint error than the slower limits.
3.0 m/s² matches the v38 RMS error at 3.2 % overshoot and is the alternative if the
raw-setpoint RMS error is the metric that matters.

### 4.3 Drive cycle and model mismatch

On `UDDS_trimmed_3.5mps` with a 50 Hz interpolated setpoint, the RMS error falls from
0.0050 m/s (v38) to 0.0024 m/s (ff), and the maximum error from 0.089 m/s to 0.053 m/s. The RMS
motor current is 3.85 A for both; the ff peak current is 7.93 A (v38 6.44 A). With a 1 Hz
staircase setpoint, the RMS error falls from 0.0254 m/s to 0.0173 m/s; the ff peak current
reaches the 12 A rail on the steps (v38 peak 9.23 A).

Table 5 shows the UDDS 50 Hz result with the plant scaled and the feedforward left at the
nominal model.

Table 5 — RMS speed error (m/s) under plant mismatch.

| Plant corner | v38 | ff, k_ff 1.0 | ff, k_ff 0.8 |
|---|---|---|---|
| nominal | 0.0050 | 0.0024 | 0.0029 |
| K_F ×0.8 | 0.0062 | 0.0031 | 0.0041 |
| K_F ×1.2 | 0.0042 | 0.0023 | 0.0025 |
| F_c ×0.79 (warm) | 0.0045 | 0.0025 | 0.0027 |
| F_c ×1.1 (cold) | 0.0052 | 0.0024 | 0.0031 |
| b ×0.5 | 0.0050 | 0.0022 | 0.0027 |
| b ×3 | 0.0053 | 0.0036 | 0.0041 |
| K_F ×0.8, F_c ×1.1 | 0.0064 | 0.0034 | 0.0044 |

The feedforward improves on v38 at every corner at both gains. At k_ff 1.0 the error is lower
than at 0.8 at every corner, so `DRIVE_FF_GAIN` is 1.0.

### 4.4 Direction-dependent driveline efficiency

`DRIVE_FF_K_F` contains the driveline efficiency ETA_DT once. When the motor brakes, the
losses add to the braking force, so the braking-side force per amp is near K_F/η². A plant
with this asymmetry, and the symmetric first-prototype feedforward, gave a deceleration
overshoot of 11.7 % at η = 1.0, 12.4 % at 0.95, 13.6 % at 0.85 and 13.9 % at 0.75 on the
2.0 → 1.2 m/s step. The asymmetry is therefore not the cause of the deceleration overshoot.
However, at η = 0.85 it lengthened the deceleration settling from 0.69 s to 1.24 s
(2.0 → 1.2 m/s) and from 1.02 s to 1.49 s (2.0 → 0.4 m/s). The UDDS error did not change
(0.0030 m/s): in gentle decelerations the drag does most of the braking, and the feedforward
current on a 1 m/s² deceleration ramp is only about −1.0 A. A separate braking-side K_F is
not added until the bench measures it.

### 4.5 Braking current

The feedforward reduces the peak braking (regeneration) current. On the 2.0 → 1.2, 2.0 → 0.4
and 2.7 → 1.0 m/s steps, v38 reaches the −12 A rail for 61, 223 and 226 controller ticks. The
ff peak is −5.9 to −6.3 A with no ticks on the rail. A +1.0 → −1.0 m/s reversal reaches −12 A
on both paths.

### 4.6 Measurement-ripple invariance

A 0.020 m/s once-per-revolution artefact was injected into the measured speed at 1.0 and
2.0 m/s holds. The 1x motor-current amplitude is 0.6880 A for both v38 and ff at 1.0 m/s, and
0.6184 A (v38) against 0.6183 A (ff) at 2.0 m/s (ratio 1.0000). The host test
`test_drive_ff_measurement_response_unchanged` asserts the same property on the firmware
itself to 1e-4 A.

## 5. Firmware integration

### 5.1 Code

- `drive_controller.h`: `driveControllerStepFF(e, uff)`; `driveControllerStep(e)` now calls it
  with `uff` = 0.
- `teensy_controller.ino`: the macro `USE_DRIVE_FEEDFORWARD` (default 0) initializes the runtime
  flag `driveFfEnable`. `motorControl()` selects `youlaController_DriveFF()` when the flag is
  set. `driveFfErrorDelayTicks()` computes the error delay. `resetDriveControlState()` resets
  the shaper; the next step refills the history with the seed.
- The zero cutoff stays keyed on the raw `v_setpoint`. A stop command still coasts at 0 A.
- Every `motorControl()` caller uses the feedforward when it is enabled: State 2 (Pi commands),
  State-98 `V`, `D` and `Y`. The current-commanded modes (`T`, `W`, `J`) do not use it.

### 5.2 Interactions

- **Encoder direction-sense detector (fw v28 rev 2).** With the feedforward on, an inverted
  encoder is still detected on the 500th qualifying tick (tick 517, the same as v38), with
  exactly one flip. After the flip the shaper re-seeds at the corrected speed, and the command
  falls monotonically from the cruise feedforward (+2.9 A on the flip tick). The v38 path
  instead steps directly to braking (−0.13 A). Both paths are tested.
- **Bench log.** The BLG field `u_unsat` now logs the pre-clamp sum, feedback plus feedforward.
  The integrator state `drive_x0` no longer carries the cruise current, because the feedforward
  supplies it. The BLG record has no field for `driveFf_iFF`, `driveFf_vRef` or
  `driveFf_vErrRef`. Separating the two current contributions from a log requires recomputing
  the shaper offline from the logged setpoint.
- **HIL drive-ripple scenarios.** The scored 1x current lock-in is unchanged (Section 4.6). The
  step-response figures that `tools/drive_ripple.py` reports for the step region will change.

## 6. Verification

- Host tests: 5300 production, 210 bench, 5597 HIL, 51 encoder; all pass with 0 warnings. A
  production build with `-DUSE_DRIVE_FEEDFORWARD=1` also passes 5300 of 5300. The feedforward
  tests cover:
  - bit-identity at `uff` = 0;
  - the current formula and the clamp conditioning on the sum;
  - the measurement-response invariance;
  - the shaper rate limit, monotonicity and exact slope, and no residual braking at a ramp end;
  - the delay function (values, cap, NaN) and the delayed reference;
  - bumpless seeding, zero-cutoff reset and the Ts gate;
  - the motor-current clamp on a 5 m/s step;
  - the inverted-encoder flip on both paths.
- Teensy 4.1 compile: passes with the feature off and on (arduino-cli, teensy:avr 1.62.0).
- Not done: HIL campaign, bench run, flash.

## 7. Open items

1. Calibrate `DRIVE_FF_K_F` (ETA_DT), `DRIVE_FF_F_C` (thermal) and `DRIVE_FF_GAIN` on the
   bench, with fw v38 as the A/B control. Measure the braking-side force per amp (Section 4.4).
2. Verify the delayed reference against the real estimator: the simulation's measurement
   delay is the same Td_est model that the firmware compensates.
3. Generate the feedforward constants from `plant_mimo.py` into `drive_controller_coeffs.h` so
   that the model and the firmware cannot diverge.
4. Add a BLG field for the feedforward current before bench evaluation, or accept the offline
   reconstruction.
5. Run the HIL drive legs (`ems-drive-cycle`, `ems-y-b30-v1`, `drive-ripple-meas`,
   `drive-ripple-force`, `pi-silence`) with the feature enabled.
