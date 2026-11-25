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

## 8. Reconciliation with the look-ahead feedforward FFL-18

### 8.1 Sources and scope

This section reconciles the feedforward of the firmware with the final feedforward design of the
thesis modeling repository, row FFL-18 (thesis D-515 Final Feedforward Design). The section
states the structure, every constant and every difference from the prototype of Sections 1 to 7,
each with its source. The firmware change itself is outside the scope of this section (WQ-008
Drive Feedforward Firmware), and so is the generation of the constants into the coefficient
header (WQ-007 Feedforward Constant Generation).

The modeling repository is `C:\Life Ops\School\Thesis\Thesis`. The sources were read at thesis
commit `8ee1a96` (8ee1a96b8a29559e05a46b019efd11ca8857087a). Table 7 lists them, with the
abbreviations that this section uses.

Table 7 — Thesis sources of the reconciliation (thesis commit `8ee1a96`).

| Abbreviation | Path in the thesis repository | Content |
|---|---|---|
| FF | `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` | FFL-18 procedure: packet (§6.2), buffer and fallback (§6.3), constants and shaper (§6.4, Table 4), expected values (§6.5), verification (§6.6) |
| R001 | `modeling/docs/R001_FIRMWARE_HANDOFF.md` | Drive-law re-synthesis on the as-built mass; §6 gives the feedforward constants |
| PLAN | `modeling/docs/FIRMWARE_HANDOFF_PLAN.md` | Work packages FW-0 to FW-9 and their order |
| PARAMS | `modeling/src/params/drive_feedforward_params.m` | Model constants; the default design is `"ffl18"` |
| STEP | `modeling/src/lib/drive_ff_step.m` | Model shaper, look-ahead mode (frames, rate limit per frame, B-spline) |
| CURRENT | `modeling/src/lib/drive_ff_current.m` | Model feedforward current |
| DELAY | `modeling/src/lib/drive_ff_delay_ticks.m` | Model delay of the feedback reference |

The hand-off documents were written at thesis commit `bc4a299`. The command
`git log --oneline bc4a299..8ee1a96 -- modeling/docs/` lists two commits that change FF, R001
or PLAN:

- `5549cd2` sets the SAFE age of the Pi bridge to 250 ms (FF §7.3.2, thesis D-546 Bridge Held
  Command Rule). The change is on the Pi side only.
- `76f33be` puts the exact 2 ms drive tick into fw v39 (thesis D-613 Exact Tick In Fw39) in FF
  §6.4, R001 §7 and PLAN. R001 no longer waits for the loop-period measurement.

Neither commit changes a feedforward constant or the structure of FFL-18.

Every firmware line number of FF and R001 refers to bench commit `68ca745`. Between `68ca745`
and the commit of this section, `teensy_controller/teensy_controller.ino` changed in three lines
only (`8ce0e98`, the build flags), with no change of the line count. The line numbers of FF
Table 3 and FF Table 4 therefore hold. This was verified at the constants (L15273 to L15296), the
delay cap (L15222), `youlaController_DriveFF()` (L15333), `processPiCommandPacket()` (L7527) and
the length check of `receiveCommands()` (L7655).

### 8.2 Structural differences

Table 8 compares the prototype of Sections 1 to 7 with FFL-18. Rows 1 to 7 change the firmware;
rows 8 to 10 stay as they are.

Table 8 — Structure of the prototype and of FFL-18.

| # | Element | Prototype (Sections 2.1 to 2.4) | FFL-18 | Source |
|---|---|---|---|---|
| 1 | Shaper input | Present setpoint `v_setpoint` only | Present setpoint and the setpoints of the next two 20 ms frames, sent by the Pi | FF §6.1, §6.2; thesis D-515, D-547 |
| 2 | Rate limit | Per controller tick, `DRIVE_FF_A_MAX`·Ts | Per frame, `DRIVE_FF_A_MAX`·t_sp = 0.04 m/s, on the four frames k − 1 to k + 2 before the interpolation ("limit_first"). The tick rate limit stays in the code; it is inactive at a 2 ms tick, except after a seed or a restart of the frame buffer | FF §6.1, §6.4; STEP L239 to L271 |
| 3 | Reference | First-order filter, τ = 20 ms, on the rate-limited setpoint | Uniform cubic B-spline through the four limited frames, evaluated at each tick. No filter: `DRIVE_FF_TAU_REF_S` becomes one controller period, so the filter passes its input | FF §6.1, §6.4, Table 1 |
| 4 | Acceleration | Exact discrete slope of the filter output | Exact discrete slope of the tick samples of the B-spline (the same line of code) | FF §6.4 |
| 5 | Command packet | 22 bytes | 33 bytes: bytes 0 to 20 unchanged, then the look-ahead count N = 2, a 16-bit frame index, two `float32` setpoints and the XOR checksum. The 22-byte packet stays valid as a frame without look-ahead | FF §6.2, Table 2; thesis D-532 Look-Ahead Packet Layout |
| 6 | Fallback | None | No look-ahead: the future frames hold the present setpoint. Late frame: the B-spline position holds at 1. Lost frames (index step 2 or 3): start from the announced limited frame. Larger gap or backward index: restart at `driveFf_vRef` | FF §6.3; thesis D-533 Look-Ahead Firmware Fallback |
| 7 | Seed after `resetDriveControlState()` | `v_traj` and its history at `v_actual` | The same, and the past and present frames start at the seed; the present frame moves at most 0.04 m/s towards the setpoint | FF §6.3, §6.4; STEP L241 to L248 |
| 8 | Feedback reference | `v_ref` delayed by `driveFfErrorDelayTicks()` | Unchanged: the B-spline `v_ref` delayed by the same function (feedback variant "both") | FF §6.4; thesis D-510, D-515; DELAY |
| 9 | Feedforward current and anti-windup | `driveFeedforwardCurrent()`, `driveControllerStepFF()` with the clamp on the sum | Unchanged. The model formula of CURRENT is the firmware formula | FF §6.4; CURRENT; thesis D-472 |
| 10 | Zero cutoff | Keyed on the raw `v_setpoint` | Unchanged | FF §6.4 |

The phase of the B-spline is the one open element of FFL-18. FF §6.4, as written, computes the
position x from the arrival time of the frame (`driveFfLa_micros`). Thesis D-550 Tick-Counter
Phase Source replaces it by a tick counter that re-synchronizes slowly to the frame arrivals.
Thesis WQ-143 Look-Ahead Phase Clock designs that rule and rewrites FF §6.3, §6.4 and the
frame-spacing criterion of FF §6.6. At thesis commit `8ee1a96`, WQ-143 is claimed
(`claimed:round-20261125c`) and has not landed. Section 8.5 records this open point.

The model locks the phase to the tick: each frame starts exactly at a tick, every 10 ticks
(FF §6.5). Every model value of FF Tables 5 and 6 rests on this assumption.

### 8.3 Constants

Table 9 gives every feedforward constant of FFL-18. The column "P\* model value" gives the value
of the as-built plant of the model (PARAMS evaluated on `bench_identified_plant()` at thesis
commit `8ee1a96`). The column "FFL-18 firmware value" gives the literal that the FFL-18 build
uses. A constant that the firmware does not have at present is marked "new".

Table 9 — Feedforward constants of FFL-18.

| Constant | Present literal (INO line) | FFL-18 firmware value | P\* model value | Source and remark |
|---|---|---|---|---|
| `DRIVE_FF_K_F` | 0.7538 N/A (L15273) | 0.7538 N/A, unchanged | 0.7537892727 N/A | R001 §6: agrees with P\*. The literal is 1.4e-5 relative above P\*. K_T·ETA_DT·PHI/R_TIRE of `plant_mimo.py`; ETA_DT 0.85 stays `TODO(calibrate)` |
| `DRIVE_FF_M_EFF` | 3.5 kg (L15274) | 3.54873559723 kg | 3.54873559723 kg | R001 §2.1, §3 step 7, §6; thesis D-466 Full-Precision Bench Mass. Flywheel 3.5 kg plus the reflected rotor term 0.048736 kg (thesis VD-20, D-414). The rotor inertia is a stand-in, not a measurement. WQ-051 Drive Law Mass Resynthesis edits the literal |
| `DRIVE_FF_F_C` | 2.00 N (L15275) | 2.00 N, unchanged | 2.00 N | R001 §6; PARAMS `bench_study_params().friction.F_c`. Thermal spread 1.75 to 2.19 N (Table 1) |
| `DRIVE_FF_B_EFF` | 0.534 N·s/m (L15276) | 0.534 N·s/m, unchanged | 0.534 N·s/m | R001 §6; PARAMS `b.b_eff` |
| `DRIVE_FF_GAIN` | 1.0 (L15280) | 1.0, unchanged | 1.0 | PARAMS `gain` |
| `DRIVE_FF_V_EPS` | 0.10 m/s (L15296) | 0.10 m/s, unchanged | 0.10 m/s | PARAMS `v_eps` |
| `DRIVE_FF_A_MAX` | 2.0 m/s² (L15292) | 2.0 m/s², unchanged | 2.0 m/s² | FF §6.1; PARAMS `a_max`. FFL-18 applies it per frame (Table 8, row 2) |
| `DRIVE_FF_TAU_REF_S` | 0.020 s (L15293) | `DRIVE_CTRL_TS_US * 1e-6f` (one controller period, 2 ms) | Ts = 0.002 s | FF §6.4, Table 4 row 15293; FF Table 1 `tau_ref`. The ratio `TS_S / DRIVE_FF_TAU_REF_S` is 1.0f, so the filter passes its input |
| `DRIVE_FF_DELAY_MAX_TICKS` | 32 (L15222) | 32, unchanged | 32 | FF §6.1; PARAMS `delay_max_ticks` (64 ms) |
| `DRIVE_FF_T_SP_S` | new | 0.020 s | t_sp = 0.020 s | FF Table 4 row "after 15293"; PARAMS `t_sp`. Setpoint frame period of the 50 Hz Pi stream (thesis D-545 Fifty Hertz Drive Cycle) |
| `DRIVE_FF_LA_N` | new | 2 | `la.N` = 2 | FF Table 3; FF Table 1 `lookahead`. A `static_assert` pins it at 2, because the B-spline reads the frames k − 1 to k + 2 |
| `PI_CMD_SIZE` | new | 22 | — | FF Table 3. The present command length |
| `PI_CMD_LA_SIZE` | new | 33 (22 + 1 + 2 + 4·`DRIVE_FF_LA_N`) | — | FF Table 3; thesis D-532. A `static_assert` keeps it different from `HIL_INJECT_SIZE` (40) |
| `DVF` (local) | new | `DRIVE_FF_A_MAX * DRIVE_FF_T_SP_S` = 0.04 m/s | `dvf` = 0.04 m/s | FF Table 4 row "after 15338"; STEP L239 |
| Ts (`TS_S`, local) | `DRIVE_CTRL_TS_US * 1e-6f` | Unchanged, 2 ms | 0.002 s | FF §6.4. Correct only at an exact 2 ms drive tick (Section 8.4) |
| `ENC_PERIOD_AVG_N` | 2 (L2811) | Unchanged | `N_est` = 2 | DELAY; read by `driveFfErrorDelayTicks()` |
| `ENC_SLOT_PITCH_M` | 2π·0.0762/90 m (L2805) | Unchanged | `pitch` = 0.00531976356 m | DELAY; read by `driveFfErrorDelayTicks()` |

The firmware literals of `DRIVE_FF_K_F`, `DRIVE_FF_F_C` and `DRIVE_FF_B_EFF` stay as they are.
Only the mass literal moves to P\*. The inertial term m_eff·a_ref/K_F then scales by
3.54874/3.5 = 1.0139; at 1 m/s² it is 4.708 A in place of 4.643 A (FF §6.5, note after Table 6).
The friction and damping terms do not change. Every plant constant of Table 9 stays
`TODO(calibrate)` in the firmware, as Table 1 states for the prototype.

The model value `K_F` = 0.7537892727 N/A and the firmware literal 0.7538 N/A give feedforward
currents that differ by 1.4e-5 relative. FF Table 6 shows the effect: at 1.0 m/s and zero
acceleration the column `i_ff` (P\*) reads 3.361682 A and the column `i_ff_fw` (firmware
literals) reads 3.361634 A. The larger difference between the two columns on the ramps
(8.075866 A against 8.011205 A at tick 50) comes from the mass literal 3.5 kg of that table,
which WQ-051 replaces.

WQ-007 Feedforward Constant Generation generates the `DRIVE_FF_*` plant constants from
`controller_design_MIMO/plant_mimo.py` into the coefficient header (D-119 Feedforward Enable
Policy). The values of Table 9 are then the generator inputs: `M_EFF` of `plant_mimo.py` becomes
3.54873559723 kg (R001 §2.1), and `force_per_amp()`, `F_COULOMB` and `B_EFF_NOM` give the other
three plant constants.

### 8.4 Conditions of the model values

The model values of FF Tables 5 and 6 hold under the conditions below. Each condition is a
firmware or Pi property that the model assumes:

- The drive tick is exactly 2 ms. At bench commit `68ca745` the drive gate passes about every
  2.272 ms on hardware. Thesis D-549 Exact Drive Tick and D-613 Exact Tick In Fw39 make it exactly
  2 ms in fw v39 (FF §6.4; PLAN FW-0a; WQ-050 Exact Drive Tick). With that tick, the tick rate
  limit, the slope and the delay count need no change.
- The Pi sends one command packet per 20 ms frame (thesis D-545 Fifty Hertz Drive Cycle; FF
  §7.3.2 and §7.3.3).
- The frame phase is locked to the tick (Section 8.2).
- The zero cutoff of the model is 0.05 m/s; `V_SP_ZERO_THRESH` is 0.07 m/s (INO L3703). Thesis
  D-608 Firmware Cutoff Default moves the model to 0.07 m/s. PLAN Table 3, item 11, gives the
  FFL-18 50 Hz cycle RMS error as 1.052 mm/s after the change, against 1.571 mm/s before. FF §6.5
  and §6.6 follow through thesis WQ-153 Firmware Cutoff Default, which had not landed at thesis
  commit `8ee1a96`. The expected values of FF Table 5 are therefore not quoted here.

The host reference of FF Table 6 (seed 1.0 m/s, a 1 m/s² ramp to 1.4 m/s, a step to 1.0 m/s)
compares `driveFf_vRef`, `driveFf_aRef` and `driveFf_vErrRef` only, so the mass literal does not
affect it. Its acceptance bounds are 1e-5 m/s for v_ref and r_err and 0.005 m/s² for a_ref (FF
§6.6, step 9; thesis D-533 as amended by D-550). These bounds include the float32 differences of
4.1e-6 m/s and 0.0019 m/s² of FF §6.4 with a margin.

### 8.5 Open points

1. **Phase source (FF §6.4).** Thesis WQ-143 Look-Ahead Phase Clock has not landed at thesis
   commit `8ee1a96`. FF §6.4 still gives the arrival-time position x, which thesis D-550 replaces.
   When WQ-143 lands, read FF §6.3, §6.4 and §6.6 again, and update Table 8 rows 3 and 6, the
   phase paragraph of Section 8.2 and the frame-spacing criterion. WQ-008 Drive Feedforward
   Firmware cannot implement the shaper before then (PLAN FW-3).
2. **Expected values (FF §6.5).** Thesis WQ-153 Firmware Cutoff Default changes the FFL-18 model
   values (Section 8.4). Read FF §6.5 and §6.6 again when it lands.
3. **Braking-side force per amp.** FFL-18 uses one `DRIVE_FF_K_F` for driving and braking, as the
   prototype does (Section 4.4). The bench measurement of the braking side stays open (Section 7,
   item 1).
4. **Calibration.** `DRIVE_FF_K_F` (ETA_DT), `DRIVE_FF_F_C` and the rotor term of
   `DRIVE_FF_M_EFF` are model values. The bench criteria of FF §6.6 test the shaped reference and
   the ripple metrics; they do not identify these constants.

### 8.6 Effect on the prototype sections

The prototype sections stay as the record of the build option of fw v38. Thesis D-612 Fw39
Shipped Law makes fw v39 the shipped drive law: the re-synthesized law of R001 with FFL-18, with
the feedforward on by default (D-119 Feedforward Enable Policy). The prototype feedforward is
never run and appears in no result. The following parts of Sections 1 to 7 do not apply to
FFL-18:

- Section 2.2 (the 20 ms reference filter) and its tuning results in Sections 4.1 and 4.2;
- Table 1, rows `DRIVE_FF_M_EFF` (3.5 kg) and `DRIVE_FF_TAU_REF_S` (20 ms);
- Section 7, item 4: thesis D-609 Feedforward BLG Fields adds `driveFf_vRef`, `driveFf_aRef`,
  `driveFfLa_micros` and `driveFfLa_frame` to BLG v10 (WQ-005 BLG Version 10).
