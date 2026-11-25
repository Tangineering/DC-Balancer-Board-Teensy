# Flywheel bench friction characterization: SD-log test procedure

Date: 2026-11-23. Status: procedure, not yet executed.
Firmware: fw v37 rev 2, bench build (`BENCH_TEST` 1, `USE_ETHERNET` 0), State 98.
Related: `docs/modeling/helper_motor_friction_estimator_20261123.md` (cited as "the helper
study"), PLAN.md §9b (State-98 commands), §9f (`T` profile), §9g (SD logging).

## 1. Scope

This document specifies a set of bench tests that measure the friction of the flywheel test bench.
Each test produces a 1 kHz BLG v9 log on the Teensy micro-SD card. The tests separate the following
friction components:
- the Coulomb and speed-dependent parts of the friction curve F(v);
- the thermal drift of F(v) during warm-up and cool-down;
- the difference between ascending and descending speed holds (hysteresis);
- the once-per-revolution, position-dependent friction ripple;
- the load-dependent drive-line loss;
- the traction force constant K_F and the traction current offset.

These quantities are the open `TODO(calibrate)` items of the helper study (§2.1, §6.2, §6.4 and §11
of that note). The design of the helper motor and of the online estimator is outside the scope of
this document.

The bench configuration is the real battery pack plus a laboratory DC power supply on the fuel-cell
input. The fuel cell is not used. The Ag105 charger path and the regen path are not used.

## 2. Measurement principle

### 2.1 Logged signals

The BLG v9 record (116 B, PLAN.md §9g) contains every signal that the analysis needs. Table 1
lists them.

**Table 1.** BLG fields used by the friction analysis.

| Field | Use |
|---|---|
| `t_us` | sample time; loop stalls appear as gaps |
| `v_act` | measured rim speed (edge-period estimator) |
| `encoder_pos` | rim angle, for whole-revolution windows and ripple binning |
| `I_cmd` | commanded traction motor current after the clamp |
| `I_fc`, `I_batt`, `V_bus` | electrical input power on the bus |
| `V_rgn` | motor-node voltage during braking-current tests |
| `trap_phase` | phase of a `T` profile |

The record does not contain the VESC measured phase current. Every force figure derived from
`I_cmd` therefore includes the VESC current-tracking offset. Test F6 (§5.6) measures that offset.

### 2.2 Force balance

The rim-referred momentum balance is given by equation (1).

    M·dv/dt = K_F·I − F(v, x, t)                                                     (1)

In equation (1), M is the rim-referred mass of the flywheel, rotor and drive line, I is the traction
current, and x is the rim position. Three measurement forms follow from equation (1):
- **Coast-down** (I = 0): F = −M·dv/dt. This form needs no current figure and no controller.
- **Steady hold** (dv/dt = 0 over whole revolutions): F = K_F·I.
- **Constant-current acceleration**: F = K_F·I − M·dv/dt.

Coast-downs and holds alone determine only the ratio K_F/M. An absolute value of M or K_F needs the
added-inertia test of §6.1. Until that test is done, M is the assumed value of the helper study
(3.5–3.56 kg).

### 2.3 Windows

All averages and slope fits use whole flywheel revolutions. One revolution is 180 counts of
`encoder_pos` and about 0.479 m of rim travel (radius 0.0762 m). A whole-revolution window cancels
the once-per-revolution speed artefact of slot-geometry error, and it integrates the position ripple
to zero (helper study §4.2).

## 3. Safety constraints

The following constraints apply to every test in this document:
- The `J` charger tool is not used. The 2026-11-04 bench incident (`docs/boost-bringup-debug.md`)
  is not closed.
- `REGEN_ENABLE` stays LOW. The `AG105_VBATN_ISOLATED` gate holds it LOW on this board revision.
- A negative traction current brakes into the motor node. With REGEN LOW, only the braking chopper
  absorbs that energy. Negative currents are therefore limited to −0.5 A in this procedure.
- The rim speed stays at or below 2.4 m/s, the FTP-75 peak (2.39 m/s).
- `MOT_PWR_ENABLE` is closed only through the `G` staged bring-up. The hot-plug guard refuses a
  close onto a discharged motor node (`ERR_MOT_HOTPLUG`).

## 4. Setup

### 4.1 Supply settings

The DC supply replaces the fuel cell on the FC input. The fw v30 fuel-cell under-voltage logic
treats a supply that folds back into constant-current mode as a stack dip. The current limit of the
supply must therefore be above the firmware limit. Table 2 gives the settings.

**Table 2.** DC supply settings for the FC input.

| Setting | Value | Reason |
|---|---|---|
| Voltage | 12.0 V `TODO(calibrate)` | inside the H-20 operating range, above the 7.0 V UV_FC arm level |
| Current limit | 3.0 A | above `LIMIT_I_FC_MAX` (1.4 A bus-side, about 2 A source-side) |

### 4.2 Session start procedure

1. Make sure that the flashed build is fw v37 rev 2 with `BENCH_TEST` 1.
2. Make sure that a micro-SD card is installed in the Teensy.
3. Set the DC supply to the values in Table 2.
4. Connect the DC supply to the FC input.
5. Record the room temperature and the time since the rig last moved.
6. Enter State 98 with the USB Serial character `T`.
7. Send `G` and wait for the bring-up to complete.
8. Send `O 0.5` to set a fixed open-loop droop ratio.
9. Send `K` and make sure that the card status is good.

NOTE: The fixed droop ratio removes the share-loop dynamics from the bus power figures. The friction
does not depend on the share.

### 4.3 Manual log procedure

Tests that use `A` or `V` need a manual log. A `T` or `D` profile opens its own log.

1. Send `K 1` before you set the first current or speed.
2. Record the `MLnnnn.BLG` file number and the test identifier in the notebook.
3. When the test is complete and the wheel is stopped, send `K 0`.

CAUTION: DO NOT USE `X` TO RELEASE THE MOTOR DURING A MANUAL LOG. `X` CLOSES THE LOG, AND THE
COAST-DOWN IS NOT RECORDED. Use `A 0` to release the motor.

NOTE: A `T` profile started over a live manual log takes the logger over. The log then closes when
the profile completes.

## 5. Core tests

### 5.1 Test F1: standstill zero

Test F1 measures the ADC zero levels and the idle bus power of the VESC. The analysis subtracts
these values from every power figure.

1. With the wheel stopped, send `K 1`.
2. Send `A 0`.
3. Wait 30 s.
4. Send `K 0`.

### 5.2 Test F2: reference coast-down

Test F2 is the reference measurement. It uses only the encoder and M, and it is repeated
throughout the session as a drift check.

1. Start a manual log (§4.3).
2. Send `V 2.4`.
3. When the speed is stable, wait 10 s more.
4. Send `A 0`.
5. When the wheel is stopped, wait 5 s more.
6. Stop the manual log.

The first F2 of the day is the **cold reference**. Do it after the rig has been at rest for 2 h or
more.

Analysis: fit dv/dt over 12-revolution segments and compute F(v) = −M·dv/dt. Near the stop, use
2-revolution segments.

### 5.3 Test F3: warm-up drift series

Test F3 measures the thermal factor θ(t) and its time constant (helper study §2.1, §6.4).

1. Do the cold reference coast-down (F2).
2. Send `D` to start the drive cycle. As an alternative, hold `V 2.0`.
3. After 5 min, stop the drive cycle or the hold.
4. Do one F2 coast-down.
5. Do steps 2 to 4 again until two F2 results in a row agree within 2 %.

The series normally takes 40–60 min. The rig is **warm** at the end of F3. Tests F4 to F9 assume a
warm rig.

### 5.4 Test F4: speed staircase under the drive controller

Test F4 measures F(v) as K_F·I at steady speed. Table 3 gives the staircase.

**Table 3.** Speed staircase for tests F4 and F5.

| Step | Speed (m/s) | Hold (s) | Revolutions at the hold |
|---|---|---|---|
| 1 | 0.25 | 20 | 10 |
| 2 | 0.50 | 20 | 21 |
| 3 | 0.75 | 20 | 31 |
| 4 | 1.00 | 20 | 42 |
| 5 | 1.25 | 20 | 52 |
| 6 | 1.50 | 20 | 63 |
| 7 | 1.75 | 20 | 73 |
| 8 | 2.00 | 20 | 84 |
| 9 | 2.20 | 20 | 92 |
| 10 | 2.40 | 20 | 100 |

1. Start a manual log (§4.3).
2. Set each speed of Table 3 in ascending order with `V`, and hold each for 20 s.
3. Set each speed of Table 3 in descending order with `V`, and hold each for 20 s.
4. Do steps 2 and 3 one more time.
5. Send `A 0` and stop the manual log when the wheel is stopped.

Analysis: average `I_cmd` over the whole revolutions after the settling time of each hold. The
difference between ascending and descending holds at the same speed is the hysteresis candidate. A
difference that stays constant across the two up/down pairs is hysteresis. A difference that drifts
in one direction is thermal creep. This test closes the ML0135 8 % open item (helper study §11).

### 5.5 Test F5: constant-current staircase

Test F5 measures F(v) without the drive controller in the loop. The equilibrium speed at a constant
current gives F(v) = K_F·I directly.

1. From the F4 results, find the hold currents at 0.5, 1.0, 1.5 and 2.0 m/s.
2. Start a manual log (§4.3).
3. Set each current with `A`, in ascending order, and hold each for 40 s.
4. Send `A 0` and stop the manual log when the wheel is stopped.

NOTE: The settling time constant is about M/(dF/dv), approximately 7 s. A 40 s hold is about five
time constants.

Analysis: compare the F5 equilibrium points with the F4 curve. A difference shows a bias from the
drive controller.

### 5.6 Test F6: positive and negative current coasts

Test F6 measures K_F/M and the traction current offset (helper study §6.3). The offset maps one to
one into the friction residual.

1. Start a manual log (§4.3).
2. Send `V 2.4` and wait until the speed is stable.
3. Send `A 0.5`.
4. When the wheel is stopped, send `A 0`.
5. Send `V 2.4` and wait until the speed is stable.
6. Send `A -0.5`.
7. When the wheel is stopped, send `A 0`.
8. Stop the manual log.
9. Do one F2 coast-down.
10. Do steps 1 to 9 two more times.

CAUTION: DURING THE −0.5 A COAST, MONITOR `V_rgn` WITH `S`. IF `V_rgn` INCREASES CONTINUOUSLY,
SEND `A 0`. THE BRAKING CHOPPER IS THE ONLY ENERGY PATH.

Analysis: at the same speed, the difference between the +0.5 A and −0.5 A decelerations gives K_F/M.
The sum, referenced to the F2 deceleration, gives the current offset.

### 5.7 Test F7: breakaway and stop current

Test F7 measures the static friction (breakaway) and the current at which the wheel stops.

1. From the F4 results, find the hold current at 1.0 m/s. This is I_1.
2. With the wheel stopped, send `T <I_1> 0 0.05`.
3. When the profile completes, turn the wheel by hand about one quarter revolution.
4. Do steps 2 and 3 three more times.

NOTE: The `T` profile opens its own log. The ramp to I_1 and back takes 2·I_1/0.05 seconds.

Analysis: breakaway is the `I_cmd` at the first change of `encoder_pos` on the ramp up. The stop
current is the `I_cmd` at the last change on the ramp down. The four start angles show whether the
breakaway depends on the rim position.

### 5.8 Test F8: load-dependent drive-line loss

Test F8 measures a friction component that increases with the transmitted torque (the mesh-loss
term μ of the helper study §4.3). The online estimator cannot identify this term.

1. Use I_1 from test F7.
2. Choose a hold time t_h that keeps the speed below 2.4 m/s. Find t_h from a short first run.
3. With the wheel stopped, send `T <I_1> <t_h> 50`.
4. When the profile completes, send `A 0` and wait until the wheel stops.
5. Do steps 2 to 4 with the current 2·I_1.
6. Do steps 2 to 4 with the current 3·I_1.

NOTE: A higher current reaches 2.4 m/s sooner, so each current needs its own t_h.

Analysis: compute F(v) = K_F·I − M·dv/dt over the 0.5–2.0 m/s band of each run. If F at the same
speed increases with the current, the drive line has a load-dependent loss.

### 5.9 Test F9: position-dependent ripple

Test F9 measures the once-per-revolution friction ripple (assumed ±0.10 N in the helper study).

1. From the F5 results, find the current that holds about 0.4 m/s.
2. Start a manual log (§4.3).
3. Set that current with `A` and hold it for 120 s (about 100 revolutions).
4. Send `A 0` and stop the manual log when the wheel is stopped.

Analysis: bin dv/dt against `encoder_pos` modulo 180 counts. M times the binned deceleration is the
position-dependent force. Compare the result with the angle-binned F2 coast-downs. The fw v37 drive
law amplifies a once-per-revolution speed artefact, so this test uses constant current and not `V`.
A speed artefact from slot-geometry error stays fixed to `encoder_pos`, whereas the force ripple
must agree between the constant-current hold and coasts from different start angles.

### 5.10 Test F10: cool-down

Test F10 measures the cooling time constant, which can differ from the warm-up time constant.

1. At the end of the warm session, stop all motion.
2. After 10 min at rest, do one F2 coast-down.
3. After 20 min more at rest, do one F2 coast-down.
4. After 40 min more at rest, do one F2 coast-down.

## 6. Optional tests

### 6.1 Test F11: added inertia

Test F11 gives M, and therefore K_F, as absolute values. Tests F2 and F6 give only K_F/M.

1. Calculate the rim-referred mass m_add of a known disc or ring.
2. Attach the disc or ring to the flywheel.
3. Do test F2 two times.
4. Do test F6 one time.
5. Remove the disc or ring.

Analysis: with the same friction, the deceleration ratio between the two configurations gives M.

### 6.2 Test F12: flywheel-only friction

Test F12 is possible only if the traction motor can be disconnected from the flywheel. The encoder
is live from power-on, so a manual log records a hand-driven coast.

1. Disconnect the traction motor from the flywheel.
2. Start a manual log (§4.3).
3. Turn the flywheel by hand to the highest speed that is safe, and then release it.
4. When the flywheel is stopped, stop the manual log.
5. Connect the traction motor again.

Analysis: the difference between the F12 and F2 decelerations at the same speed is the friction of
the motor and the drive line.

### 6.3 Test F13: VESC drag at zero current

Test F13 shows whether the VESC adds drag at 0 A compared with a motor that has no power.

1. Start a manual log (§4.3).
2. Send `V 2.4` and wait until the speed is stable.
3. Send `A 0`.
4. Immediately send `3` to open `MOT_PWR_ENABLE`.
5. When the wheel is stopped, stop the manual log.
6. Send `G` to close `MOT_PWR_ENABLE` again through the staged bring-up.

WARNING: DO NOT CLOSE `MOT_PWR_ENABLE` WITH `3` AFTER THIS TEST. A CLOSE ONTO THE DISCHARGED MOTOR
NODE CAN DESTROY A BOOST CONVERTER. USE `G`.

## 7. Session order

Table 4 gives the recommended order for one session. A reference coast-down (F2) between the other
tests every 15–20 min tracks the residual thermal drift.

**Table 4.** Recommended session order.

| Order | Test | Approximate duration |
|---|---|---|
| 1 | F1 | 1 min |
| 2 | F2 (cold reference) | 2 min |
| 3 | F3 | 40–60 min |
| 4 | F4, F5, F6, F7, F8, F9, each followed by F2 | 60–90 min |
| 5 | F2 (end-of-session drift check) | 2 min |
| 6 | F10 | 75 min |

Tests F4 and F5 benefit most from repetition on a second day.

## 8. Run record

For each log, record the following items in the notebook:
- the file name (`MLnnnn.BLG` or the profile file name);
- the test identifier and repetition number;
- the start time and the time since the previous motion;
- the room temperature;
- each command sent, with its time.

## 9. Open items

- `TODO(calibrate)`: the DC supply voltage of Table 2.
- `TODO(calibrate)`: the 2 % agreement criterion of test F3.
- `TODO(verify)`: the analysis of this document assumes that `A 0` commands exactly zero VESC
  current. Test F6 measures any offset, and test F13 compares the result with a motor that has no
  power.
