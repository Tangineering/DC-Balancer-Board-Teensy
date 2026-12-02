# Drive Reference Feedforward — Prototype on fw v38

Status: prototype on branch `claude/drive-ff`, based on fw v38 (`b73983f`, PENDING FLASH).
The feature is compiled in and **disabled by default** (`USE_DRIVE_FEEDFORWARD 0`). The
default build is fw v38 bit-for-bit. A flashed build with the feature enabled is a control-law
change and requires its own `FW_VERSION`.

Note that Sections 1 to 7 record the prototype shaper. The prototype is a build option that is
never run on the vehicle (thesis D-612 Fw39 Shipped Law). The shipped feedforward is the
look-ahead design FFL-18 of the thesis modeling repository. Section 8 reconciles the firmware
with FFL-18 and gives every feedforward constant with its source.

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

Table 1 records the inputs of the simulation study in Sections 3 and 4. The firmware values are
generated into `drive_controller_coeffs.h` by `controller_design_MIMO/synthesize_drive_siso.py`
and are listed in Section 8, Table 9; the plant values there differ from Table 1 in `DRIVE_FF_K_F`
(0.75378925 N/A) and `DRIVE_FF_M_EFF` (3.54873559723 kg).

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
   delay is the same Td_est model that the firmware compensates. Closed by Section 9.
3. Generate the feedforward constants from `plant_mimo.py` into `drive_controller_coeffs.h` so
   that the model and the firmware cannot diverge.
4. Add a BLG field for the feedforward current before bench evaluation, or accept the offline
   reconstruction.
5. Run the HIL drive legs (`ems-drive-cycle`, `ems-y-b30-v1`, `drive-ripple-meas`,
   `drive-ripple-force`, `pi-silence`) with the feature enabled. Closed by Section 11 (WQ-003 Feedforward HIL Legs).

## 8. Reconciliation with the look-ahead feedforward FFL-18

### 8.1 Sources and scope

This section reconciles the feedforward of the firmware with the final feedforward design of the
thesis modeling repository, row FFL-18 (thesis D-515 Final Feedforward Design). The section
states the structure, every constant and every difference from the prototype of Sections 1 to 7,
each with its source. The firmware change itself is outside the scope of this section (WQ-008
Drive Feedforward Firmware). WQ-007 Feedforward Constant Generation generates the constants of
Section 8.3 into the coefficient header.

The modeling repository is `C:\Life Ops\School\Thesis\Thesis`. WQ-047 Feedforward Model
Reconciliation wrote this section at thesis commit `8ee1a96`. WQ-007 reconciled it to thesis
`main` at commit `1c026f5` (1c026f5bd2e8848cef2b69009a25aaaf818be646), under D-138 Feedforward
Matches Modeling. Every statement of this section refers to thesis commit `1c026f5`. Table 7
lists the sources, with the abbreviations that this section uses.

Table 7 — Thesis sources of the reconciliation (thesis commit `1c026f5`).

| Abbreviation | Path in the thesis repository | Content |
|---|---|---|
| FF | `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` | FFL-18 procedure: packet (§6.2), buffer, fallback and phase clock (§6.3), constants and shaper (§6.4, Table 4), expected values (§6.5), verification (§6.6) |
| R001 | `modeling/docs/R001_FIRMWARE_HANDOFF.md` | Drive-law re-synthesis on the as-built mass; §6 gives the feedforward constants |
| PLAN | `modeling/docs/FIRMWARE_HANDOFF_PLAN.md` | Work packages FW-0 to FW-9 and their order; §7 gives the process points of the bench repository |
| DEC | `modeling/docs/DECISIONS.md` | Rows D-533, D-550 and D-620 to D-625 (fallback, phase source, phase clock) |
| PARAMS | `modeling/src/params/drive_feedforward_params.m` | Model constants; the default design is `"ffl18"`; the phase-clock constants are `la.clock` |
| STEP | `modeling/src/lib/drive_ff_step.m` | Model shaper, look-ahead mode (local functions `lookahead_step`, `phase_step` and `interpolant`) |
| CURRENT | `modeling/src/lib/drive_ff_current.m` | Model feedforward current |
| DELAY | `modeling/src/lib/drive_ff_delay_ticks.m` | Model delay of the feedback reference |

The hand-off documents were written at thesis commit `bc4a299`. Between `bc4a299` and `8ee1a96`,
two commits change FF, R001 or PLAN:

- `5549cd2` sets the SAFE age of the Pi bridge to 250 ms (FF §7.3.2, thesis D-546 Bridge Held
  Command Rule). The change is on the Pi side only.
- `76f33be` puts the exact 2 ms drive tick into fw v39 (thesis D-613 Exact Tick In Fw39) in FF
  §6.4, R001 §7 and PLAN. R001 no longer waits for the loop-period measurement.

The command `git log --oneline 8ee1a96..1c026f5` on FF, R001 and PLAN lists eight commits, in
two groups:

- The commits of thesis WQ-145 Hand-Off Decision Follow-Through (`47c61a14`, `30e59765` and the
  merge `8499fb3d`) and the commit `252c0454` record thesis D-551, D-552, D-609 to D-612 and D-631
  Interim BLG In Fw39 in FF and PLAN.
- The commits of thesis WQ-143 Look-Ahead Phase Clock (`beac7942`, `843244b3`, `5b4fb9ae` and the
  merge `8ca880a6`) rewrite FF §6.3 to §6.6 with the phase clock of thesis D-620 to D-625. The
  thesis queue archives WQ-143 at `9f73bd7d`.

Only the WQ-143 commits change the structure of FFL-18 or add constants. Sections 8.2 and 8.3
carry these changes. Between `8ee1a96` and `1c026f5`, PARAMS adds the phase source and the
phase-clock constants only; CURRENT and DELAY do not change. No commit changes a plant constant.

Every firmware line number of FF and R001 refers to bench commit `68ca745`. Since `68ca745`, the
`.ino` has received the fw v38 revisions WQ-051 Drive Law Mass Resynthesis, WQ-055 Loop Period
Tracking and WQ-007. The line numbers of FF Table 3 and FF Table 4 therefore no longer hold. The
column "Present text" of each FF table identifies the line to edit. Since WQ-007 the constants of
FF Table 4 (rows 15273 to 15296 and the delay cap of row 15222) are not `.ino` literals: the
generator writes them into the coefficient header (Section 8.3).

### 8.2 Structural differences

Table 8 compares the prototype of Sections 1 to 7 with FFL-18. Rows 1 to 7 and row 11 change the
firmware; rows 8 to 10 stay as they are.

Table 8 — Structure of the prototype and of FFL-18.

| # | Element | Prototype (Sections 2.1 to 2.4) | FFL-18 | Source |
|---|---|---|---|---|
| 1 | Shaper input | Present setpoint `v_setpoint` only | Present setpoint and the setpoints of the next two 20 ms frames, sent by the Pi | FF §6.1, §6.2; thesis D-515, D-547 |
| 2 | Rate limit | Per controller tick, `DRIVE_FF_A_MAX`·Ts | Per frame, `DRIVE_FF_A_MAX`·t_sp = 0.04 m/s, before the interpolation ("limit_first"). The shaper keeps five limited frames, k − 2 to k + 2 (`driveFf_wPast2`, `driveFf_wPast`, `driveFf_w0`, `driveFf_wNext`). At each tick it limits the future frames k + 1 and k + 2 in turn from the present frame; at a new frame it limits the present frame from the frame k − 1. The tick rate limit stays in the code; it is inactive at a 2 ms tick, except after a seed or a restart of the frame buffer | FF §6.1, §6.3, §6.4; STEP `lookahead_step` |
| 3 | Reference | First-order filter, τ = 20 ms, on the rate-limited setpoint | Uniform cubic B-spline through four of the five limited frames, evaluated at each tick at the position x of the phase clock (row 11). With x in [0, 1) the control nodes are the frames k − 1 to k + 2; with x in [−1, 0) they are the frames k − 2 to k + 1; with x in [1, 2] they are the frames k to k + 2 and the chord continuation 2w(k + 2) − w(k + 1). No filter: `DRIVE_FF_TAU_REF_S` becomes one controller period, so the filter passes its input | FF §6.1, §6.3, §6.4, Table 1; thesis D-620 |
| 4 | Acceleration | Exact discrete slope of the filter output | Exact discrete slope of the tick samples of the B-spline (the same line of code) | FF §6.4 |
| 5 | Command packet | 22 bytes | 33 bytes: bytes 0 to 20 unchanged, then the look-ahead count N = 2, a 16-bit frame index, two `float32` setpoints and the XOR checksum. The 22-byte packet stays valid as a frame without look-ahead | FF §6.2, Table 2; thesis D-532 Look-Ahead Packet Layout |
| 6 | Fallback | None | No look-ahead: the future frames hold the present setpoint. Late frame: x runs past 1 and holds at x = 2 (`DRIVE_FF_X_HOLD`), where the B-spline equals the limited frame k + 2, the last announced frame. Repeated frame index (d = 0): the clock continues as for a late frame. Lost frames (index step d = 2 or 3): the frames shift by d from the announced limited frames, and x moves back by d. Larger gap or backward index: the frames restart at `driveFf_vRef`, x at the arrival phase x_arr and delta at 0 | FF §6.3; thesis D-533 as amended by D-621 Phase Clock Frame Rules |
| 7 | Seed after `resetDriveControlState()` | `v_traj` and its history at `v_actual` | The same, and the frames k − 2 to k start at the seed; the present frame moves at most 0.04 m/s towards the setpoint; x = min(x_arr, 2) and delta = 0 | FF §6.3, §6.4; thesis D-621 |
| 8 | Feedback reference | `v_ref` delayed by `driveFfErrorDelayTicks()` | Unchanged: the B-spline `v_ref` delayed by the same function (feedback variant "both") | FF §6.4; thesis D-510, D-515; DELAY |
| 9 | Feedforward current and anti-windup | `driveFeedforwardCurrent()`, `driveControllerStepFF()` with the clamp on the sum | Unchanged. The model formula of CURRENT is the firmware formula | FF §6.4; CURRENT; thesis D-472 |
| 10 | Zero cutoff | Keyed on the raw `v_setpoint` | Unchanged | FF §6.4 |
| 11 | Position x of the B-spline | None | Phase clock: x advances by `DRIVE_FF_X_INC`·(1 + delta) per tick, with `DRIVE_FF_X_INC` = Ts/t_sp. At each new frame x moves back by the index advance d, so that the read position does not move. The phase error e = x_arr − x (`driveFf_phErr`) then sets delta = clamp(`DRIVE_FF_CLK_GAIN`·e, −`DRIVE_FF_CLK_CAP`, `DRIVE_FF_CLK_CAP`) up to the next frame. x stays within [−1, `DRIVE_FF_X_HOLD`] | FF §6.3, §6.4; thesis D-550, D-620; STEP `phase_step` |

The position x of the B-spline comes from the phase clock of thesis D-620 Phase Clock Rule, which
implements D-550 Tick-Counter Phase Source, with the frame rules of D-621 Phase Clock Frame Rules.
Thesis WQ-143 Look-Ahead Phase Clock designed both and rewrote FF §6.3 to §6.6. The arrival time
`driveFfLa_micros` enters only through the phase error. The jitter of the frame arrivals
therefore reaches a_ref only through delta, by at most 5 % of a_ref (FF §6.3). A phase error
decays with a time constant of about 33 frames (0.67 s).

The model values of FF Tables 5 and 6 lock the phase to the tick: each frame starts exactly at a
tick, every 10 ticks (FF §6.5). The default phase source of the model stays "tick" (thesis D-622
Phase Source Model Option). With frames at their ticks, the phase clock gives the tick-locked
reference within 1.1e-14 m/s and every printed digit of FF Table 6 (FF §6.5; thesis D-622).

### 8.3 Constants

Table 9 gives every feedforward constant and every new shaper state of FFL-18. The column "Before
WQ-007" gives the value and the location of the constant in the firmware before WQ-007. The column
"FFL-18 firmware value" gives the value of the FFL-18 build. The column "P\* model value" gives the
value of the as-built plant of the model (PARAMS evaluated on `bench_identified_plant()`). The
column "Source and remark" states whether the generator of WQ-007 emits the constant. A constant
or state that the firmware does not have before WQ-007 is marked "new".

Table 9 — Feedforward constants and shaper states of FFL-18.

| Constant or state | Before WQ-007 | FFL-18 firmware value | P\* model value | Source and remark |
|---|---|---|---|---|
| `DRIVE_FF_K_F` | 0.7538 N/A (INO literal; L15273 at `68ca745`) | 0.75378925 N/A (float32 of 0.7537892727) | 0.7537892727 N/A | R001 §6. Generated from `force_per_amp()` = K_T·ETA_DT·PHI/R_TIRE of `plant_mimo.py`. ETA_DT 0.85 stays `TODO(calibrate)` |
| `DRIVE_FF_M_EFF` | 3.54873559723 kg (INO literal since WQ-051; 3.5 kg at `68ca745`, L15274) | 3.54873559723 kg (float32 3.5487356) | 3.54873559723 kg | R001 §2.1, §3 step 7, §6; thesis D-466 Full-Precision Bench Mass. Flywheel 3.5 kg plus the reflected rotor term 0.048736 kg (thesis VD-20, D-414); the rotor inertia is a stand-in, not a measurement. Generated from `plant_mimo.M_EFF` |
| `DRIVE_FF_F_C` | 2.00 N (INO literal; L15275 at `68ca745`) | 2.00 N, unchanged | 2.00 N | R001 §6; PARAMS `bench_study_params().friction.F_c`. Thermal spread 1.75 to 2.19 N (Table 1). Generated from `plant_mimo.F_COULOMB` |
| `DRIVE_FF_B_EFF` | 0.534 N·s/m (INO literal; L15276 at `68ca745`) | 0.534 N·s/m, unchanged | 0.534 N·s/m | R001 §6; PARAMS `b.b_eff`. Generated from `plant_mimo.B_EFF_NOM` |
| `DRIVE_FF_GAIN` | 1.0 (INO literal; L15280 at `68ca745`) | 1.0, unchanged | 1.0 | PARAMS `gain`. Generated |
| `DRIVE_FF_V_EPS` | 0.10 m/s (INO literal; L15296 at `68ca745`) | 0.10 m/s, unchanged | 0.10 m/s | PARAMS `v_eps`. Generated |
| `DRIVE_FF_A_MAX` | 2.0 m/s² (INO literal; L15292 at `68ca745`) | 2.0 m/s², unchanged | 2.0 m/s² | FF §6.1; PARAMS `a_max`. FFL-18 applies it per frame (Table 8, row 2). Generated |
| `DRIVE_FF_TAU_REF_S` | 0.020 s (INO literal; L15293 at `68ca745`) | `DRIVE_CTRL_TS_US * 1e-6f` (one controller period, 2 ms) | Ts = 0.002 s | FF §6.4, Table 4 row 15293; FF Table 1 `tau_ref`. The ratio `TS_S / DRIVE_FF_TAU_REF_S` is 1.0f, so the filter passes its input. Generated at 0.020 s, the value of the present shaper; WQ-008 sets one controller period with the shaper change (see below) |
| `DRIVE_FF_DELAY_MAX_TICKS` | 32 (INO literal; L15222 at `68ca745`) | 32, unchanged | 32 | FF §6.1; PARAMS `delay_max_ticks` (64 ms). Generated |
| `DRIVE_FF_T_SP_S` | new | 0.020 s | t_sp = 0.020 s | FF Table 4; PARAMS `t_sp`. Setpoint frame period of the 50 Hz Pi stream (thesis D-545 Fifty Hertz Drive Cycle). Generated |
| `DRIVE_FF_X_INC` | new | `DRIVE_CTRL_TS_US * 1e-6f / DRIVE_FF_T_SP_S` (0.10000001 frame per tick) | Ts/t_sp = 0.1 | FF Table 4; thesis D-620. Generated as the constant expression of FF Table 4 |
| `DRIVE_FF_CLK_GAIN` | new | 0.03 | `la.clock.gain` = 0.03 | FF Table 4; PARAMS; thesis D-620. Part of the phase error corrected per frame. Generated |
| `DRIVE_FF_CLK_CAP` | new | 0.05 | `la.clock.cap` = 0.05 | FF Table 4; PARAMS; thesis D-620. Largest rate correction delta. Generated |
| `DRIVE_FF_X_HOLD` | new | 2.0 frames | `la.clock.hold` = 2 | FF Table 4; PARAMS; thesis D-621. Largest x, where the B-spline equals the last announced frame. Generated |
| `DRIVE_FF_LA_N` | new | 2 | `la.N` = 2 | FF Table 3; FF Table 1 `lookahead`. A `static_assert` pins it at 2, because the B-spline reads the frames k − 2 to k + 2 (FF Table 4). Not generated: a packet constant of WQ-052 Look-Ahead Command Packet |
| `PI_CMD_SIZE` | new | 22 | — | FF Table 3. The present command length. WQ-052 |
| `PI_CMD_LA_SIZE` | new | 33 (22 + 1 + 2 + 4·`DRIVE_FF_LA_N`) | — | FF Table 3; thesis D-532. A `static_assert` keeps it different from `HIL_INJECT_SIZE` (40). WQ-052 |
| `DVF` (local) | new | `DRIVE_FF_A_MAX * DRIVE_FF_T_SP_S` = 0.04 m/s | `dvf` = 0.04 m/s | FF Table 4 row "after 15338"; STEP `lookahead_step` |
| Ts (`TS_S`, local) | `DRIVE_CTRL_TS_US * 1e-6f` | Unchanged, 2 ms | 0.002 s | FF §6.4. Correct only at an exact 2 ms drive tick (Section 8.4) |
| `ENC_PERIOD_AVG_N` | 2 (L2811 at `68ca745`) | Unchanged | `N_est` = 2 | DELAY; read by `driveFfErrorDelayTicks()` |
| `ENC_SLOT_PITCH_M` | 2π·0.0762/90 m (L2805 at `68ca745`) | Unchanged | `pitch` = 0.00531976356 m | DELAY; read by `driveFfErrorDelayTicks()` |
| `driveFf_wPast2`, `driveFf_wPast`, `driveFf_w0`, `driveFf_wNext[DRIVE_FF_LA_N]` | new | `float` states: the limited frames k − 2, k − 1, k and k + 1 to k + 2 [m/s] | STEP state `w` | FF §6.3, Table 4 rows "after 15224"; thesis D-620. WQ-008 |
| `driveFf_frame` | new | `uint16_t` state: the frame index of `driveFf_w0` | STEP state `frame` | FF §6.3, Table 4. WQ-008 |
| `driveFf_x` | new | `float` state: the B-spline position [frames], −1 to `DRIVE_FF_X_HOLD` | STEP state `x` | FF §6.3, Table 4; thesis D-620. Logged before the increment for the bench criterion (FF §6.6 step 13). WQ-008 |
| `driveFf_xInc` | new | `float` state: the increment of x per tick [frames], `DRIVE_FF_X_INC`·(1 + delta) | STEP state `inc` | FF §6.3, Table 4; thesis D-620. WQ-008 |
| `driveFf_phErr` | new | `float` state: the phase error e of the last new frame [frames] | STEP state `e` | FF §6.3, Table 4; thesis D-620, D-623. Logged for the bench criterion (FF §6.6 step 13). WQ-008 |

WQ-007 generates every constant of Table 9 that is marked "Generated" into
`teensy_controller/drive_controller_coeffs.h` and into its study copy
`controller_design_MIMO/drive_siso_coeffs.h`, through `controller_design_MIMO/synthesize_drive_siso.py`
(D-119 Feedforward Enable Policy; PLAN §7). The four plant constants come from `plant_mimo.py`
(`force_per_amp()`, `M_EFF`, `F_COULOMB` and `B_EFF_NOM`). The shaper and phase-clock constants are
generator inputs (`FF_SHAPER` and `FF_DELAY_MAX_TICKS`) that hold the FFL-18 values of PARAMS. A
change of the mass in `plant_mimo.py` therefore reaches `DRIVE_FF_M_EFF` at the next regeneration,
with no separate edit. `validate_drive_siso.py` check 7 compares the emitted values with
`plant_mimo.py` and with the FFL-18 values.

The generator emits each value as the shortest decimal that rounds to the intended float32.
`DRIVE_FF_K_F` is therefore the P\* value 0.7537892727 N/A rounded to float32 (0.75378925), not
the earlier hand literal 0.7538. The feedforward current changes by −1.4e-5 relative, and
`driveFeedforwardCurrent()` equals the column `i_ff` (P\*) of FF Table 6 to its printed digits
(host test `test_drive_ff_generated_constants`). FF Table 6 shows the earlier difference: at
1.0 m/s and zero acceleration the column `i_ff` (P\*) reads 3.361682 A and the column `i_ff_fw`
(firmware literals) reads 3.361634 A. The larger difference between the two columns on the ramps
(8.075866 A against 8.011205 A at tick 50) comes from the mass literal 3.5 kg of that column,
which WQ-051 replaced. With the mass of P\*, the inertial term m_eff·a_ref/K_F is 4.708 A at
1 m/s² in place of 4.643 A (FF §6.5, note after Table 6). Every plant constant of Table 9 stays
`TODO(calibrate)` in the firmware, as Table 1 states for the prototype.

`DRIVE_FF_TAU_REF_S` stays at 0.020 s in the generator. The present firmware shaper is the
prototype, and the prototype without its filter is a shaper that no model has run. WQ-008 sets the
filter to one controller period with the shaper change (FF Table 4, row 15293).
`DRIVE_FF_X_INC` is emitted as the constant expression of FF Table 4. In float32 the expression
gives 0.10000001, one unit in the last place above `0.1f`.

### 8.4 Conditions of the model values

The model values of FF Tables 5 and 6 hold under the conditions below. Each condition is a
firmware or Pi property that the model assumes:

- The drive tick is exactly 2 ms. At bench commit `68ca745` the drive gate passes about every
  2.272 ms on hardware. WQ-050 Exact Drive Tick implemented the exact tick as a deadline grid (mean
  exactly 2000 us; intervals 1136 / 2272 us at the measured loop; no timer interrupt). Thesis D-549 Exact Drive Tick and D-613 Exact Tick In Fw39 make it exactly
  2 ms in fw v39 (FF §6.4; PLAN FW-0a; WQ-050 Exact Drive Tick). With that tick, the tick rate
  limit, the slope and the delay count need no change.
- The Pi sends one command packet per 20 ms frame (thesis D-545 Fifty Hertz Drive Cycle; FF
  §7.3.2 and §7.3.3).
- The frames arrive at their ticks (Section 8.2). The firmware does not need this condition: under
  the loop quantization and a Pi jitter of up to 2 ms (assumed values; no measurement exists), the
  phase clock keeps both ripple values of the revised ripple constraint below those of fw v38
  (thesis D-624 Phase Source Results). The model
  values of FF Tables 5 and 6 still assume it.
- The zero cutoff of the model values of FF Table 5 is 0.05 m/s; `V_SP_ZERO_THRESH` is 0.07 m/s.
  Thesis WQ-153 Firmware Cutoff Default has landed on thesis `main`: the P\* tables of the thesis
  run at the firmware cutoff 0.07 m/s (thesis D-608 Firmware Cutoff Default, D-634 Cutoff Default
  Reach). FF Table 5 still gives the values at 0.05 m/s, except the row "cutoff 0.07 m/s"
  (FFL-18 50 Hz cycle RMS error 1.052 mm/s, against 1.571 mm/s at 0.05 m/s). Thesis WQ-172 FF
  Table 5 Cutoff Refresh (queued) refreshes the table. The other expected values of FF Table 5 are
  therefore not quoted here.

The host reference of FF Table 6 (seed 1.0 m/s, a 1 m/s² ramp to 1.4 m/s, a step to 1.0 m/s)
compares `driveFf_vRef`, `driveFf_aRef` and `driveFf_vErrRef` only, so the mass literal does not
affect it. Its acceptance bounds are 1e-5 m/s for v_ref and r_err and 0.005 m/s² for a_ref (FF
§6.6, step 9; thesis D-533, kept by D-625 Phase Clock Transcription). These bounds include, with a
margin, the float32 differences of the phase-clock transcription: 3.9e-6 m/s and 0.0019 m/s² with
the frames at their ticks, and 3.1e-6 m/s and 0.0015 m/s² with the arrivals of FF §6.4 (thesis
D-625).

### 8.5 Open points

1. **Phase source (FF §6.4).** Closed. Thesis WQ-143 Look-Ahead Phase Clock has landed on thesis
   `main`. Thesis D-620 to D-623 give the phase clock, the frame rules, the model option and the
   bench criterion; Sections 8.2 and 8.3 carry them. The bench criterion of thesis D-623 Phase
   Clock Bench Criterion replaces the frame-spacing criterion of 20 ± 0.2 ms: every logged phase
   error is within ±0.5 frame, `driveFf_x` stays below `DRIVE_FF_X_HOLD`, and on the
   dropped-frame replay the ticks at the hold are fewer than the lost frames (FF §6.6, steps 13
   to 26).
2. **Expected values (FF §6.5).** FF Table 5 gives the model values at the cutoff 0.05 m/s
   (Section 8.4). Thesis WQ-172 FF Table 5 Cutoff Refresh refreshes them to 0.07 m/s. Read FF §6.5
   and §6.6 again when it lands.
3. **Braking-side force per amp.** FFL-18 uses one `DRIVE_FF_K_F` for driving and braking, as the
   prototype does (Section 4.4). The bench measurement of the braking side stays open (Section 7,
   item 1).
4. **Calibration.** `DRIVE_FF_K_F` (ETA_DT), `DRIVE_FF_F_C` and the rotor term of
   `DRIVE_FF_M_EFF` are model values. The bench criteria of FF §6.6 test the shaped reference, the
   phase clock and the ripple metrics; they do not identify these constants.

### 8.6 Effect on the prototype sections

The prototype sections stay as the record of the build option of fw v38. Thesis D-612 Fw39
Shipped Law makes fw v39 the shipped drive law: the re-synthesized law of R001 with FFL-18, with
the feedforward on by default (D-119 Feedforward Enable Policy). The prototype feedforward is
never run and appears in no result. The following parts of Sections 1 to 7 do not apply to
FFL-18:

- Section 2.2 (the 20 ms reference filter) and its tuning results in Sections 4.1 and 4.2;
- Table 1, rows `DRIVE_FF_M_EFF` (3.5 kg) and `DRIVE_FF_TAU_REF_S` (20 ms);
- Section 7, item 3: WQ-007 generates the constants (Section 8.3);
- Section 7, item 4: thesis D-609 Feedforward BLG Fields adds `driveFf_vRef`, `driveFf_aRef`,
  `driveFfLa_micros` and `driveFfLa_frame` to BLG v10 (WQ-005 BLG Version 10). FF §6.6 step 13
  also logs `driveFf_x` (before the increment) and `driveFf_phErr` at 500 Hz for the bench
  criterion of thesis D-623. Thesis D-609 does not list these two fields.

## 9. Delayed reference against the real velocity estimator

### 9.1 Purpose and method

This section closes Section 7, item 2 (WQ-004 Delayed Reference Check). The simulation of
Section 3 delays its measurement by exactly Td_est(v), so it cannot show an error in the delay
model. The host-native encoder-defect harness (`test/encoder_defect_harness.cpp`,
`docs/encoder_defect_harness.md`) sends quadrature edges through the real ISRs and
`updateWheelSpeed()`, and closes the drive loop on the firmware's own `v_actual`. Its report-only
mode `--ff-lag` runs this loop with the feature on, through `youlaController_DriveFF()`, and
measures the estimator lag.

The mode takes every sample on a drive-controller tick, that is, at the instant on which the
delayed reference is used. It uses two independent measures of the lag L:

- the **inverse lag**: the time L for which v_true(t − L) = v_actual(t), interpolated in the
  1 ms history of the true speed. This is the delay that the feedforward needs, because on a
  tracked trajectory v_actual(t) = v_traj(t − L). It is defined only where the true speed changes
  monotonically, so it is taken on ramps;
- the **centroid lag**: the age of the time centre of the firmware's own averaging window
  (the last `ENC_PERIOD_AVG_N` A-rising periods), computed from the ISR time stamps. It is
  also defined at a constant speed.

The error of the delayed reference is given in time, as nd·Ts − L, where nd is
`driveFfErrorDelayTicks(driveFf_vRef)` on that tick. It is also given in speed, as
dr = `driveFf_vErrRef`(t) − v_traj(t − L), with v_traj interpolated in the controller-tick
history of `driveFf_vRef`. dr is the standing error that a delay mismatch gives to the feedback.

The runs are 5 s holds at nine speeds from 0.3 to 2.7 m/s (the last 2 s are scored) and three
ramp runs from 0.2 to 2.9 m/s and back, at 0.5, 1.0 and 2.0 m/s². The first 0.3 s of each ramp
is the shaper and loop transient and is not scored. Each speed bin is ±0.05 m/s on `v_actual`.
The measurement assumed the drive-law cadence of commit `e90f8c4`: `motorControlGated()` at
`MOTOR_CTRL_PERIOD_US` = 2000 µs and the `youlaController_DriveFF()` gate at `DRIVE_CTRL_TS_US`
= 2000 µs, so Ts = 2 ms, on the harness's 1 ms edge and plant tick. The shaper is the prototype
shaper of Section 2.2. The delay function is the same in FFL-18 (Table 8, row 8), and L is a
property of the estimator only. The harness plant has no encoder defects; Section 9.3 states the
other limits.

The following commands, run from `test/` with the MSYS2 UCRT64 g++, reproduce the result:

    PATH="/c/msys64/ucrt64/bin:$PATH" g++ -std=c++17 -Wall -Wextra -I. -I../teensy_controller \
      -I../controller_design -I../controller_design_MIMO -DBENCH_TEST=0 -DHIL_SIM=0 \
      -DNO_ETH_WARNING -DUSE_DRIVE_FEEDFORWARD=1 encoder_defect_harness.cpp -o run_tests_encoder_ff
    ./run_tests_encoder_ff --ff-lag

The mode prints one table for the holds and one table per ramp acceleration. It also runs four
checks: the build has the feature on, every hold produces samples, the 0.5 m/s² ramp fills every
speed bin in both directions, and the two lag measures agree within 0.1 ms in every bin. All
four pass. The largest difference between the two measures is 0.022 ms.

### 9.2 Results

Table 10 gives the measured lag against Td_est(v) at nine speeds. The hold columns are at a
constant speed. The ramp columns give the range over the six ramp runs (three accelerations, up
and down) of the bin means. "|dr| max" is the largest single sample.

Table 10 — Measured estimator lag against Td_est(v) (fw v38 with `USE_DRIVE_FEEDFORWARD` 1,
encoder harness, Ts = 2 ms).

| v (m/s) | Td_est(v) (ms) | nd·Ts at v (ms) | L, hold (ms) | L, ramps (ms) | nd·Ts − L, ramps (ms) | Largest bin-mean \|dr\| (m/s) | \|dr\| max (m/s) |
|---|---|---|---|---|---|---|---|
| 0.3 | 26.60 | 26 | 26.60 | 23.76 to 27.65 | −1.06 to +3.60 | 0.0072 | 0.0242 |
| 0.5 | 15.96 | 16 | 15.96 | 15.84 to 16.73 | −0.84 to +0.79 | 0.0016 | 0.0126 |
| 0.7 | 11.40 | 12 | 11.40 | 11.22 to 11.90 | −1.26 to +0.23 | 0.0025 | 0.0087 |
| 1.0 | 7.98 | 8 | 7.98 | 7.91 to 8.06 | −0.07 to +0.10 | 0.0001 | 0.0058 |
| 1.3 | 6.14 | 6 | 6.14 | 5.98 to 6.47 | −0.47 to +0.02 | 0.0009 | 0.0043 |
| 1.6 | 4.99 | 4 | 4.98 | 4.91 to 5.20 | −0.92 to +0.03 | 0.0018 | 0.0052 |
| 2.0 | 3.99 | 4 | 4.00 | 3.95 to 4.06 | −0.06 to +0.04 | 0.0001 | 0.0028 |
| 2.3 | 3.47 | 4 | 3.47 | 3.41 to 3.48 | +0.50 to +0.60 | 0.0012 | 0.0037 |
| 2.7 | 2.96 | 2 | 2.96 | 2.87 to 3.14 | −0.91 to −0.76 | 0.0008 | 0.0022 |

Table 10 shows four results.

1. The model Td_est(v) is exact in the mean. At a constant speed the measured lag agrees with
   Td_est(v) within 0.012 ms at every speed. The estimator publishes the mean speed over two
   pitches and holds it for one pitch, so the lag of one reading goes from pitch/v to 2·pitch/v.
   The mean of this sawtooth is 1.5·pitch/v = Td_est(v) with N = 2. The harness measures the
   sawtooth as 0.667·Td_est to 1.333·Td_est at every hold speed.
2. The main error of the delayed reference is the rounding of the delay to whole controller
   ticks. `driveFfErrorDelayTicks()` rounds Td_est/Ts to an integer, so nd·Ts − Td_est is
   between −1 ms and +1 ms (±Ts/2). The largest rounding errors are −0.98 ms at 1.6 m/s,
   −0.95 ms at 2.7 m/s and +0.60 ms at 0.7 m/s. At 2.7 m/s the rounding is 32 % of Td_est.
3. On a ramp, the delay is calculated from v_traj(t), but the lag is set by the speed at
   t − L. On a deceleration at low speed, v_traj(t) is lower than the measured speed, and nd is
   therefore too large. The effect is +3.60 ms at 0.3 m/s and 2.0 m/s², and +0.79 ms at 0.5 m/s.
   On an acceleration the sign is opposite: −1.06 ms at 0.3 m/s and 0.5 m/s², and −1.26 ms at
   0.7 m/s and 2.0 m/s², where the rounding error of item 2 is +0.60 ms.
4. The speed error that these mismatches give to the feedback is small. In every bin from 0.5 to
   2.7 m/s the bin mean of |dr| is at most 0.0025 m/s. Without a delay the error would be
   a·Td_est, for example 0.032 m/s at 0.5 m/s and 2 m/s². The largest single samples (up to
   0.0126 m/s from 0.5 m/s upwards) come mainly from the estimator sawtooth, which a delay of the
   reference cannot follow: at 1.0 m/s the mean error is 0.0001 m/s and the largest sample is
   0.0058 m/s. In the 0.3 m/s bin the largest bin mean is 0.0072 m/s, on the 2.0 m/s²
   deceleration.

### 9.3 Assessment and limits

The error of the delayed reference is not material for FFL-18 or for the prototype. In the
validated range of the drive loop (0.5 m/s and above) the mean speed error is at most
0.0025 m/s. The integrator of the drive law (`DRIVE_CTRL_KI` = 51.1 A/(m/s·s)) turns
0.0025 m/s over a 1.35 s ramp into approximately 0.17 A. This is 2 % of the 9.4 A of
acceleration current that the feedforward supplies at 2 m/s². The larger error at 0.3 m/s is
outside the validated range. Therefore no correction is proposed.

Two corrections are possible if a later bench result needs them. A fractional delay
(interpolation between two history slots) removes the rounding error of item 2. A delay
calculated from the delayed reference speed instead of v_traj(t) removes most of the effect of
item 3. Each correction changes the firmware and is outside the scope of this section.

The result has these limits:

- The harness wheel has no defects and no once-per-revolution ripple. Defects change the
  estimator (`docs/encoder_defect_harness.md` section 5), and their effect on the lag is not
  measured here.
- The harness plant has no VESC transport delay or current lag. These do not change the
  estimator lag; they change only the tracking error, which dr excludes by definition.
- The measurement assumes Ts = 2 ms. If WQ-050 Exact Drive Tick changes the drive-law cadence,
  the rounding errors of item 2 change and the commands of Section 9.1 must be run again.
  Item 1 does not depend on Ts.

## 10. FFL-18 in fw v39 (WQ-008 Drive Feedforward Firmware)

### 10.1 Scope and sources

This section records the firmware implementation of the look-ahead shaper FFL-18 in fw v39
(WQ-008 Drive Feedforward Firmware; D-131 Firmware Version Plan; thesis D-612 Fw39 Shipped Law).
The source is thesis `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` sections 6.1 to 6.6, read at
thesis `main` `1fdeaa81` (the file was last changed at `5b4fb9ae`). Section 6.2 was implemented
earlier by WQ-052 Look-Ahead Command Packet. Sections 6.3 and 6.4 are implemented here. The bench
steps of FF section 6.6 (steps 10 to 32) and the BLG v10 fields (WQ-005 BLG Version 10) are
outside the scope of this section. BLG v10 (WQ-005) logs `driveFf_iFF`, `driveFf_vErrRef`,
`driveFf_vRef`, `driveFf_aRef`, `driveFf_x - driveFf_xInc` (the read position), `driveFf_phErr`,
`driveFfLa_micros`, `driveFfLa_frame`, `driveFf_frame` and the path bits of `ff_bits`
(`driveFfPathLast`, `driveFfEnable`, `driveFfLa_seen`, `driveFfLa_laSeen`) at offsets 116-170
(`PLAN.md` block "9g-WQ-005").

### 10.2 Implementation

`youlaController_DriveFF()` implements the look-ahead block "0b" of FF Table 4 between the seed
and the tick rate limit. The block keeps the five limited frames k − 2 to k + 2 of Table 9
(Section 8.3), reads the uniform cubic B-spline at the phase-clock position `driveFf_x`, and
passes the result `vIn` to the tick rate limit in place of the raw setpoint. The frame rules,
the seed and the phase clock are those of FF section 6.3 (thesis D-533 as amended by D-550,
D-620 and D-621). The rate limit, the slope, the history, the delayed feedback reference, the
feedforward current and the conditioned feedback step are unchanged (FF section 6.4). The time
of the drive tick (`now` of FF section 6.4) is `driveCtrl_lastMicros`, which
`driveCtrlTickDue()` stamps with `micros()` on the same call.

`DRIVE_FF_TAU_REF_S` is one controller period. The generator emits it as the constant expression
`DRIVE_CTRL_TS_US * 1e-6f`, which is the expression of the firmware constant `TS_S`. A
`static_assert` in the firmware pins `TS_S / DRIVE_FF_TAU_REF_S == 1.0f`, so the filter passes
its input to within one float32 unit in the last place (FF Table 4, row 15293). The generator
emits the 20 ms filter of the prototype as `DRIVE_FF_PROTO_TAU_REF_S`. The generated headers
`teensy_controller/drive_controller_coeffs.h` and `controller_design_MIMO/drive_siso_coeffs.h`
are the only generated files that change; the metrics file and the replay vectors are
byte-identical. `validate_drive_siso.py` passes 21 of 21 checks; check 7 now pins the expression
of `DRIVE_FF_TAU_REF_S` and the value of `DRIVE_FF_PROTO_TAU_REF_S`.

`USE_DRIVE_FEEDFORWARD` defaults to 1 (D-119 Feedforward Enable Policy). No State-98 key and no
Pi field switch it. The prototype shaper of Sections 2 to 7 stays a compile-time build option that
is never run (`DRIVE_FF_PROTOTYPE` 1; thesis D-612). With `USE_DRIVE_FEEDFORWARD` 0 the controller
path is the fw v38 feedback-only path bit for bit: the drive replay-vector tests pass in that
build. With `USE_DRIVE_FEEDFORWARD` 1, `motorControl()` takes the FFL-18 path only for the Pi
frame stream (Section 10.4, item 3) and the fw v38 feedback-only path otherwise.

### 10.3 Phase-clock step

The phase clock advances by the fixed increment `driveFf_xInc` per drive tick, not by the
measured elapsed time. The tick rate limit (`DRIVE_FF_A_MAX` · Ts), the slope a_ref = dv / Ts
and the delay-tick count treat a tick as exactly Ts = 2 ms, and so does the Tustin drive law.
Under WQ-050 Exact Drive Tick the mean drive tick is exactly 2000 µs, but the individual
intervals are 1136 µs and 2272 µs at the measured loop. An x advanced by the measured interval
would move the B-spline by 0.568 or 1.136 of a nominal tick while a_ref still divides by 2 ms,
so a_ref and the feedforward current would vary by about ±43 % from tick to tick. With the fixed
increment the reference is a smooth function of the tick count. The wall-clock phase error is at
most about 0.06 frame and does not accumulate, because the mean tick is exact. This error is
within the bound of 0.5 frame of thesis D-623, and the phase-clock correction removes any
residual drift. No rate limit of the shaper is scaled by the measured interval. This choice
matches the model, in which every tick is Ts.

### 10.4 Firmware extensions

The firmware build needs five extensions of the model (D-138 Feedforward Matches Modeling):

1. **First-frame flag.** `driveFfLa_seen` is false at boot and after a Pi timeout. While it is
   false, the next command packet is always a new frame and stamps `driveFfLa_micros`. Without the
   flag, a first 33-byte packet with frame index 65535 (the boot value of `driveFfLa_frame`)
   reads as a repeated frame with the arrival stamp 0.
2. **Receive-state reset.** `resetDriveControlState()` does not clear the `driveFfLa_*` fields,
   because the seed reads `driveFfLa_frame` and `driveFfLa_micros`. `checkPiWatchdog()` sets
   `driveFfLa_count` to 0 and `driveFfLa_seen` and `driveFfLa_laSeen` to false when it latches
   `ERR_PI_TIMEOUT`, so a
   stale look-ahead is never read after a link loss. The same path serves a `HIL_SIM` build.
3. **Path selection.** The shaper advances only on frames, and it shapes a ramp smoothly only
   when the frames carry the look-ahead (Section 10.5). `motorControl()` therefore selects the
   FFL-18 path only when `driveFfEnable && driveFfLa_seen && driveFfLa_laSeen && mainState != 98`
   (`driveFfPathSelected()`), and otherwise runs the fw v38 feedback-only law
   (`youlaController_Drive()`), as a build with `USE_DRIVE_FEEDFORWARD` 0 does. The
   feedback-only cases are the State-98 writers `V`, `D` and `Y` (excluded even with a Pi stream,
   because they set the setpoint locally), a session with no Pi packet since boot or since a Pi
   timeout, and a Pi link that has sent no valid 33-byte look-ahead packet (`driveFfLa_laSeen`
   false; for example a bridge with `lookahead` False). The latch `driveFfLa_laSeen` is set by
   the first valid look-ahead packet and cleared only by a Pi timeout, so a mixed stream keeps
   FFL-18. A local frame clock for the frame-less sources was rejected, because of the effect of
   Section 10.5.
4. **Deferred path switch.** Both laws step the same Hanus state (`driveControllerStep(e)` is
   `driveControllerStepFF(e, 0)`), but their outputs differ by the feedforward current. A switch
   of a running loop therefore steps the command by about i_ff (3.4 A at 1 m/s), and a reset of a
   running loop drops its integrator. The path in use (`driveFfPathLast`) changes only where the
   drive loop is at rest or reset in any case. `resetDriveControlState()` adopts the selected
   path; its callers are the Idle-to-Run transition, `haltMotorOutput()` (the stop and State-98
   exit paths), the entry edge of the zero cutoff, the State-98 `A` and `V` entry, and the encoder
   direction-sense flip. Inside the zero cutoff the controller is held reset, and `motorControl()`
   adopts the selection on every tick. A change from the feedback-only law to FFL-18 while the
   loop runs is deferred to the next of these points: on a drive cycle, the next stop below
   `V_SP_ZERO_THRESH`. It is reachable when a 22-byte stream drives State 2 and the first valid
   33-byte packet arrives, or when a bench build runs the loop before the first Pi packet. A change
   from FFL-18 to the feedback-only law is applied at once through `resetDriveControlState()`,
   because it is reachable only with the loop at rest: a Pi timeout latches `ERR_PI_TIMEOUT` in the
   same call (State 99 commands 0 A and does not run `motorControl()`), and State 98 is entered
   from Idle at 0 A. Consequence for the Pi sender: a run that enters State 2 on a 22-byte packet
   and never returns below `V_SP_ZERO_THRESH` stays on the feedback-only law for the whole run,
   so the sender sends a valid 33-byte frame before the packet that requests Run, or starts the
   cycle at standstill.
5. **Build identity.** FF section 6.6 step 20 gives the reference build without the feedforward
   its own version. The FF-off build (`-DUSE_DRIVE_FEEDFORWARD=0`) records `FW_VERSION_LOGGED` =
   `FW_VERSION` + `FW_VARIANT_FF_OFF` = 1039 in the BLG header (offset 18), in the boot banner and
   in the State-98 `S` dump. The shipped build records 39. The wire packets are unchanged.
   `tools/decode_benchlog.py` prints such a log as
   `fw_version=1039 (v39, USE_DRIVE_FEEDFORWARD 0 variant)` and returns `fw_base_version` 39 and
   `fw_variant` "USE_DRIVE_FEEDFORWARD 0" on its `DecodeResult`.

### 10.5 Fallback without look-ahead on a ramp

The rule "no look-ahead: the future frames hold the present setpoint" (FF section 6.3) keeps the
reference smooth for a step of the setpoint, because the limited frames then form a ramp at
a_max. For a ramp of the setpoint below a_max, the held future frames are not consistent with the
frames of the next packet. At each new frame the B-spline value then changes from the present
frame value to that value plus 5/6 of the frame increment, and the tick rate limit spreads this
change over several ticks. On a ramp the shaped reference therefore advances in rate-limited
steps once per frame, and a_ref alternates between about a_max and about zero at 50 Hz. This
analysis is derived from the B-spline weights; it is not measured on the bench. The WQ-004
`--ff-lag` harness shows the effect: with frames without look-ahead, the inverse lag and the
centroid lag of its ramps differ by up to 0.76 ms; with the look-ahead stream they agree to
0.025 ms. The 22-byte packet is the fallback of thesis D-533, and fw v39 keeps its hold rule
unchanged to match the model. A stream of 22-byte packets alone (the deployed Pi bridge before
its parameter `lookahead` is True) runs the feedback-only law through the latch of Section 10.4,
item 3. A 22-byte packet inside a 33-byte stream (the live command path of thesis D-551) still
takes the hold rule, so a ramp in such packets gives these a_ref pulses. fw v39 is to be
flashed only after the Pi sends the 33-byte stream (WQ-008 owner-verifiable line; WQ-053
Look-Ahead Signal Table). The no-look-ahead run of FF section 6.6 step 29 is a step, so FF
Table 5 does not contain this effect.

### 10.6 Host tests

The four firmware test targets pass after the change. The existing prototype-shaper tests are
re-pinned to FFL-18 (`DRIVE_FF_TAU_REF_S` is one period; the tests supply 33-byte frames through
the helper `test_ff_la_frame()`). Two checks cover the feedback-only fallback (no Pi packet;
State 98 with a Pi stream). The fixture of the inverted-wiring flip test plays 33-byte frames on
the feedforward path and uses a cruise of 1.2 m/s there, so that the shaped ramp still runs when
the first detection window ends. The
WQ-004 `--ff-lag` harness plays the 33-byte look-ahead stream from its profile. The host test of
FF section 6.6 steps 5 to 9 (`test_drive_ff_lookahead_shaper`) is written separately.

## 11. HIL drive legs with FFL-18 off and on (WQ-003 Feedforward HIL Legs)

### 11.1 Method

The legs ran on the HIL rig with one fw v39 image (`HIL_SIM 1`, `USE_ETHERNET 1`, `USE_DRIVE_FEEDFORWARD 1`). The
FF-off runs send the 22-byte command stream, on which fw v39 runs the fw v38 feedback law (Section 10.5); the FF-on
runs send the 33-byte look-ahead stream (`--lookahead on`). The State-2 `ff_bits` value confirms the path in every run:
22 (0x16, feedback law) for FF off and 31 (0x1F, FFL-18) for FF on, on every State-2 tick. The RMS speed error is
v_actual - cmd_v_sp over State 2 at t >= 2 s. The overshoot is the peak v_actual against the setpoint of the step.
Hand-off `docs/HANDOFF_HIL_FW39_20261201.md` sections 4.1 to 4.3 hold the ripple and step detail.

### 11.2 Results

Table 11.1 gives the drive-ripple 1x current lock-in (A) at the four holds (meas leg 0.020 m/s artefact, force leg
1.0 N), from `HIL Results/hil_report_20261130_235401` (FF off) and `hil_report_20261201_000559` (FF on).

**Table 11.1.** Current 1x lock-in (A).

| Hold (m/s) | meas FF off | meas FF on | force FF off | force FF on |
|---|---|---|---|---|
| 1.0 | 0.6535 | 0.6561 | 0.7035 | 0.7047 |
| 1.5 | 0.6362 | 0.6384 | 0.4568 | 0.4571 |
| 2.2 | 0.5976 | 0.6005 | 0.2929 | 0.2924 |
| 2.7 | 0.5652 | 0.5669 | 0.2256 | 0.2252 |

The two paths agree within 0.5 % at every hold, inside the suite's +/-15 % lock-in band, and every value is within
0.3 % of the `tools/drive_ripple.py` prediction on the repository law. The feedforward does not change the 1x
response because the ripple is outside its reference path (Section 4.6).

Table 11.2 gives the step and RMS figures per leg.

**Table 11.2.** Step overshoot and Run-window RMS speed error.

| Leg | Quantity | FF off | FF on | Folders (FF off / FF on) |
|---|---|---|---|---|
| drive-ripple-meas | 0 to 2.0 m/s step: settle / overshoot | 1.845 s / 8.55 % | 1.229 s / 1.62 % | 235401 / 000559 |
| drive-ripple-force | 0 to 2.0 m/s step: settle / overshoot | 1.800 s / 9.02 % | 1.256 s / 1.65 % (one-revolution average) | 235401 / 000559 |
| ems-drive-cycle | RMS speed error | 0.010568 m/s | 0.005165 m/s | 235401 / 000559 |
| ems-y-b30-v1 | RMS speed error | 0.043317 m/s | 0.036778 m/s | 20261130_230538 / 20261201_093332 |
| pi-silence | 0 to 1.2 m/s step: peak / overshoot | 1.35061 m/s / 12.55 % | 1.21462 m/s / 1.22 % | 20261130_223358 / 20261201_093332 |

The folder names abbreviate `HIL Results/hil_report_20261130_*` (235401) and `hil_report_20261201_*` (000559). With
FFL-18 the step overshoot falls from 8.55 to 9.02 % to 1.22 to 1.65 %, below the fw v38 figure on every step leg.
The RMS speed error falls by 51.1 % on ems-drive-cycle and by 15.1 % on ems-y-b30-v1. The
pi-silence RMS (0.2528 m/s FF off, 0.2545 m/s FF on) is dominated by the stop after the Pi falls silent and is not a
tracking figure. The FF-on launch from standstill steps the motor current to 9.52 A in one tick (10.825 A peak on
ems-drive-cycle); thesis modeling D-710 keeps the launch seed at the measured speed (proposed, pending review).

### 11.3 Scope

The comparison uses one image with the two command streams, not the two `USE_DRIVE_FEEDFORWARD` images of the
original item text: on fw v39 the 22-byte stream selects the fw v38 law (Section 10.5), so the FF-off runs exercise
the same law as a `USE_DRIVE_FEEDFORWARD 0` build. The drive stimuli are those of fw v37 and the bench; the suite
bands were not re-pinned.

## 12. Look-ahead fall-back unlatch (WQ-073 Look-Ahead Fallback Unlatch)

### 12.1 Rule

This section records the fw v39 revision of WQ-073 Look-Ahead Fallback Unlatch under D-146
Look-Ahead Fallback Latch and D-149 Fallback A_ref Hold. Before the revision, the look-ahead latch
`driveFfLa_laSeen` of Section 10.4, item 3, was cleared only by the State-2/3 Pi watchdog. A Pi
that fell back to 22-byte packets therefore kept FFL-18 selected, and every 22-byte frame took the
hold rule of Section 10.5. The watchdog is armed in States 2 and 3 only, so the latch also
survived every Idle rest. The fw39-bench plan of 2026-12-01 shows the consequence: every 22-byte
step after a 33-byte step of the same boot logged `ff_bits` 31, and on 0.5 to 0.7 m/s^2 ramps the
motor command swung between +12 A and -7.1 A at 50 Hz (RL0233, RL0236, RL0239 to RL0241).

`processPiCommandPacket()` now counts the consecutive accepted 22-byte packets in
`piLaFallbackRun`. Every accepted 22-byte packet starts a new setpoint frame, so every one
counts. A valid 33-byte packet (N = 2, both future setpoints finite) resets the count and sets the
latch. A 33-byte packet with a rejected look-ahead and a packet that fails the sync or checksum
test leave the count unchanged. At `PI_LA_FALLBACK_PACKETS` = 3 (60 ms on the 20 ms frame grid)
the latch clears and `driveFfLaFallbackHold` is set. The D-551 mixed stream sends at most one
20 Hz 22-byte packet between two 50 Hz 33-byte frames, so it never reaches the threshold.

The clear does not change the frame rule. The shaper still holds the present setpoint on every
22-byte frame (`driveFfLa_count` 0), so the shaped reference still advances once per frame. The
clear removes only the inertial a_ref pulse of that rule. The first two fall-back frames still
carry the pulse; from the third frame on, the hold of Section 12.2 sets a_ref to 0 until the next
reset, and the fw v38 law runs after that reset.

Two residuals remain under D-146 Look-Ahead Fallback Latch. First, every fall-back episode runs
two frames with the a_ref pulse before the clear. Second, a link that alternates 22, 22 and
33-byte packets never reaches the count of 3, so two of every three frames take the pulse
indefinitely. A leaky count would close the second residual, but it changes the D-146 rule; it is
an open option for the owner.

The 3-packet clear does not call `clearPiLookAheadLink()`, the helper of the Pi watchdog and the
HIL warm reset. That helper also clears `driveFfLa_seen`, which marks the end of a link. At the
fall-back the link is live, and the packet that clears the latch is itself a frame. The clear
therefore changes only the latch and the count. `clearPiLookAheadLink()` now also sets
`piLaFallbackRun` to 0, because the count is link state.

### 12.2 Deferred path change and the a_ref hold

With the 3-packet clear, a change from FFL-18 to the feedback-only law becomes reachable with the
loop running. Section 10.4, item 4, applies such a change at once through
`resetDriveControlState()`, which drops the integrator and steps the command by about i_ff. The
change is therefore deferred to the next drive-loop reset or zero-cutoff tick, as the opposite
change already is. `motorControl()` skips the immediate reset while `driveFfFallbackDeferred()` is
true: the hold is set, the FFL-18 loop has stepped since its last reset (`driveFf_seeded`), the
feedforward is enabled, the link is seen, and the state is not 98. The change stays immediate in
four cases, in each of which no running loop is affected: the Pi watchdog link clear (State 99
follows in the same call), State 98 (entered from Idle at 0 A), a clear before the first FFL-18
step since the last reset, and `driveFfEnable` false (no runtime writer in the firmware).

Until that reset, the FFL-18 path holds `driveFf_aRef` at 0, so the inertial feedforward
M_EFF a_ref / K_F is 0. Only a_ref is held. The shaped reference v_traj keeps its trajectory
through the B-spline and the tick rate limit, so it changes by at most `DRIVE_FF_A_MAX` Ts per
tick and stays continuous. The Coulomb and viscous feedforward terms and the delayed feedback
reference keep following v_traj. Two other choices were rejected. A held v_traj would freeze the
feedback reference while the setpoint moves. A switch of the B-spline input to the raw setpoint
would give the same frame staircase as the hold rule. With a_ref held, v_traj is no longer the
integral of a_ref; the BLG field `ff_a_ref` reads 0 in this interval. Until a valid 33-byte
packet re-earns the latch, the BLG record and the HIL observation frame show the interval as
`ff_bits` bit0 set (FFL-18 in use) with bit3 clear (no latch); before WQ-073 that combination did
not occur in State 2. After a re-earn, bit0 and bit3 are both set, as in normal FFL-18; the only
trace of the hold is then `ff_a_ref` exactly 0 on a ramp.

`resetDriveControlState()` and every zero-cutoff tick clear the hold. At that point the existing
path rule adopts `driveFfPathSelected()`, which is false until a valid 33-byte packet re-earns the
latch, and the fw v38 law runs. A latch re-earned while the hold is set keeps the hold until that
reset or zero-cutoff tick, after which FFL-18 runs with its full feedforward. On a long cruise
without a stop, FFL-18 therefore runs without inertial feedforward for the whole time between the
re-earn and the next stop. A Pi that sends 22-byte packets in Idle
clears the latch there, so a Run requested on 22-byte packets runs the fw v38 law from Run entry.

### 12.3 Host tests

`test/test_wq073.h` holds eight test groups, which run in the production, bench and HIL builds.
The ramp test closes the loop around the feedforward model (M_EFF dv/dt = K_F i - F_C sgn(v) -
B_EFF v) on a 0.6 m/s^2 ramp: 33-byte frames 0 to 49, then 22-byte frames. Table 12.1 gives the
largest per-tick change of the motor command from the clear to the next zero cutoff.

**Table 12.1.** Largest per-tick command change, frames 52 to 99 of the host ramp.

| Run | Largest per-tick change (A) |
|---|---|
| FFL-18 with the a_ref hold (this revision) | 0.189 |
| fw v38 law from the clear (immediate reset) | 1.556 |
| fw v38 law on a 22-byte-only stream, steady on the ramp | 0.007 |
| FFL-18 hold rule, frames 50 and 51 | 8.170 |

The held run changes smoothly while the feedback takes over the acceleration current and recovers
from the two hold-rule frames. Its largest change is 2.3 % of the hold-rule step and 12 % of the
step of an immediate reset. After the zero cutoff, the command is bit-identical to the
22-byte-only run. The other groups cover the D-551 mixed stream, the re-earned latch, the count
reset by a valid 33-byte packet, the Idle fall-back before a Run on 22-byte packets, a clear before
the first FFL-18 step, a clear inside the zero cutoff, and the three non-hold terms of `driveFfFallbackDeferred()` (State 98, the link clear, the feedforward disabled). These results come from the host model;
the HIL and bench confirmations are listed in WQ-073.
