# Flywheel rig changes and their effect on the drive ripple

## 1 Summary

Two mechanical changes were made to the flywheel test rig. Both changes reduced the
**once-per-revolution ripple**: the part of the motor current that repeats once per shaft revolution. Together, they
lowered this ripple by 57-75 % at constant speed and by 67-69 % on two drive cycles. The speed-tracking error on the
drive cycles fell by about 16 %.

- Turning the two rear flywheels to 180 degrees apart removed about one fifth of the ripple (16-36 %).
- Moving the speed encoder from the rear driveshaft to the front driveshaft removed a further 33-69 %.

The second result has two possible causes, which these tests cannot separate (section 5). The firmware was the same in
all tests.

## 2 Background

On the rig, the drive motor turns a rear and a front driveshaft, and each shaft carries flywheels. An optical encoder
on one shaft gives the measured speed. The speed controller in the firmware compares this measured speed with the
commanded speed and sets the motor current.

Each rear flywheel has about 0.040 in (1.0 mm) of eccentricity; the front flywheels have about 0.007 in (0.18 mm) of
runout. An eccentric flywheel makes the measured speed vary once per revolution. The speed controller responds to
this variation, so the motor current also varies once per revolution. At the test speeds of 1.0-2.7 m/s (flywheel
surface speed), the shaft turns at 2.1-5.6 revolutions per second.

Two speed controllers were tested:

- A **feedback-only** controller, which acts on the speed error alone;
- A **feedforward + feedback** controller, which adds a term computed from the upcoming speed command.

Table 1 defines the three rig states and gives the reduction of the once-per-revolution ripple against the previous
row. For comparison, the first row is the original feedback controller of firmware v18, measured on the rig in
August. The ranges cover both present controllers at the 1.5-2.7 m/s holds and the two drive cycles (section 4); the
comparison with the original controller uses the 1.0 and 1.5 m/s holds, the only matching speeds.

Table 1 - Configurations tested and ripple reduction against the previous row.

| Configuration | Drive controller | Rear flywheels | Encoder location | Ripple reduction, constant speed | Ripple reduction, drive cycles |
|---|---|---|---|---|---|
| Original | Firmware v18 feedback controller | (August rig) | Rear driveshaft | Reference | Not measured |
| A | Present controllers | Approximately in phase | Rear driveshaft | 54-82 % | Not measured (reference for B) |
| B | Present controllers | 180 degrees apart | Rear driveshaft | 16-36 % | 15-16 % |
| C | Present controllers | 180 degrees apart | Front driveshaft | 33-69 % (57-75 % against A; 92-94 % against the original at 1.5 m/s) | 60-64 % (67-69 % against A) |

The original-controller values come from four holds in two logs: 1.22-1.49 A at 1.0 m/s and 2.43 A at 1.5 m/s,
against 0.43-0.56 A in state A. The step from the original row to state A is not one change. It combines the new
controller with the rig changes made between August and December, including a new encoder disc; in August the
measured speed ripple at 1.5 m/s was about three times larger (0.051 m/s against 0.015 m/s). In addition, the August
sample is small (one 7 s hold at 1.5 m/s), and no drive cycle was run on the original controller.

## 3 Tests and method

Each rig state ran the same three tests:

- A constant-speed profile with 10 s holds at 1.0, 1.5, 2.2 and 2.7 m/s, once with each controller;
- The FTP-75 drive cycle (about 318 s), with the feedforward + feedback controller;
- A live run of the energy-management software over the FTP-75 cycle (about 313 s), with the feedback-only
  controller.

A short speed-step test also ran in each state, but it contains too few revolutions to measure the ripple.

The ripple amplitude is the amplitude of the sinusoid, at one cycle per shaft revolution, that best fits the motor
current (least squares, using the encoder angle). At each hold, the fit uses the last 6 s. On the drive cycles, the
fit uses the deviation of the current from its 0.5 s moving average, at speeds above 0.8 m/s. The speed-tracking
error is the RMS difference between the measured and the commanded speed.

In three runs the motor controller started with a delay of about 5 s, at full current with the wheel stationary. This
delay overlapped the 1.0 m/s hold, so those holds are excluded. The three state-A runs of the constant-speed test
(including one with a separate firmware build) agree within 0.43-0.46 A at 1.5-2.7 m/s. This repeatability is
small compared with the changes reported below.

## 4 Results

### 4.1 Flywheels turned to 180 degrees apart (state A to state B)

Figure 1 shows the once-per-revolution motor current at each hold speed, for both controllers and all three states.

![Figure 1](fig1_1x_vs_speed.png)

*Figure 1 - Once-per-revolution motor current at each constant-speed hold. Each point uses the last 6 s of a 10 s
hold in a run of about 64 s. Points at 1.0 m/s are absent where the motor-controller start-up delay overlapped the
hold.*

The flywheel offset lowered the ripple by 17-22 % with the feedforward + feedback controller and by 16-36 % with the
feedback-only controller (Table 2). About 80 % of the ripple remained. Two equal eccentricities at 180 degrees cancel
their once-per-revolution effect and add their twice-per-revolution effect. In agreement with this, the
twice-per-revolution current rose from 0.02-0.04 A to 0.04-0.06 A. The remaining once-per-revolution ripple
suggests that the two eccentricities are unequal or the offset is not exactly 180 degrees; this is not verified.

Table 2 - Once-per-revolution motor current [A] at the holds.

| Controller, hold speed | State A | State B | Change A to B | State C | Change B to C | Change A to C |
|---|---|---|---|---|---|---|
| Feedforward + feedback, 1.5 m/s | 0.43 | 0.34 | -21 % | 0.14 | -59 % | -68 % |
| Feedforward + feedback, 2.2 m/s | 0.45 | 0.35 | -22 % | 0.13 | -63 % | -71 % |
| Feedforward + feedback, 2.7 m/s | 0.39 | 0.32 | -17 % | 0.15 | -53 % | -61 % |
| Feedback only, 1.5 m/s | 0.43 | 0.27 | -36 % | 0.18 | -33 % | -57 % |
| Feedback only, 2.2 m/s | 0.46 | 0.37 | -20 % | 0.12 | -69 % | -75 % |
| Feedback only, 2.7 m/s | 0.39 | 0.33 | -16 % | 0.15 | -55 % | -62 % |

### 4.2 Encoder moved to the front driveshaft (state B to state C)

Moving the encoder lowered the ripple by a further 53-63 % with the feedforward + feedback controller and 33-69 %
with the feedback-only controller (Table 2). The remaining ripple is 0.12-0.18 A, or 25-43 % of the state-A value.
The ratio of current ripple to measured speed ripple (25-28 A per m/s) is the same in all states. Therefore the
controller behaves as before; only the speed variation that it measures became smaller.

Figure 2 shows the frequency content of the motor current at the 1.5 m/s hold.

![Figure 2](fig2_spectrum_1p5.png)

*Figure 2 - Spectrum of the motor current from 0.5 Hz to 15 Hz (Welch method, 0.33 Hz resolution). Window: the last
6 s of the 1.5 m/s hold in a run of about 64 s. The dashed and dotted lines mark one and two cycles per revolution.*

Only the once-per-revolution peak changes between the states. The twice-per-revolution peak and the content above
8 Hz are the same in states B and C. As a result, the twice-per-revolution component is now 25-40 % of the
once-per-revolution component. A peak at 7.3 Hz appears with the feedforward + feedback controller in all three
states; its source is not identified.

Figure 3 shows the motor current over three shaft revolutions at the 2.2 m/s hold.

![Figure 3](fig3_icmd_vs_angle.png)

*Figure 3 - Motor current minus its mean against shaft revolutions, feedforward + feedback controller. Window: the
first three revolutions (about 0.65 s) of the last 6 s of the 2.2 m/s hold, in a run of about 64 s. In state C the
encoder is on a different shaft, so the angle origin of the state-C trace differs from the other two.*

In states A and B the current follows one large swing per revolution. In state C this swing is about one third as
large, and the smaller twice-per-revolution content becomes visible.

Figure 4 shows the speed, the tracking error and the motor current command over 1 s of the 2.2 m/s hold.

![Figure 4](fig5_trace_constant_speed.png)

*Figure 4 - Top: speed reference and measured speed. Middle: tracking error (measured minus reference speed).
Bottom: motor current command. Feedforward + feedback controller. Window: 30-31 s from the start of motion (about
4.6 revolutions inside the last 6 s of the 2.2 m/s hold), in a run of about 64 s.*

The motor current command shows the effect of the rig changes most clearly: its once-per-revolution swing is about
1 A peak to peak in state A, smaller in state B and smallest in state C. Apart from brief dips, the tracking error
stays within about +/-30 mm/s in all three states, and much of it is at frequencies above the once-per-revolution
rate. The brief
dips of 40-75 mm/s once per revolution in states A and B last only a few milliseconds, which is too short for a real
change of flywheel speed. They are an encoder measurement effect, which is outside the scope of this briefing.

### 4.3 Drive cycles

Figure 5 shows the ripple and the speed-tracking error on the two drive cycles.

![Figure 5](fig4_cycles.png)

*Figure 5 - Left: once-per-revolution motor current. Right: RMS speed-tracking error. Window: from 2 s after the
start of motion to the end of the speed command (311-316 s of a 313-318 s cycle); the ripple fit uses the samples
above 0.8 m/s (about 81 % of the window).*

The drive cycles confirm the constant-speed results. On the FTP-75 cycle the ripple fell from 0.35 A to 0.30 A with
the flywheel offset and to 0.12 A with the encoder move; on the energy-management run it fell from 0.35 A to 0.30 A
and to 0.11 A. The speed-tracking error fell from 15.7 mm/s to 14.3 mm/s and to 13.2 mm/s on the FTP-75 cycle, and
from 16.3 mm/s to 14.9 mm/s and to 13.8 mm/s on the energy-management run. The total reduction is 16 % on both
cycles.

Figure 6 shows the same three signals over 2 s of the FTP-75 cycle.

![Figure 6](fig6_trace_ftp75.png)

*Figure 6 - Top: speed reference and measured speed. Middle: tracking error. Bottom: motor current command.
Feedforward + feedback controller. Window: 167-169 s from the start of motion, around a speed minimum and
the start of an acceleration at 1.07-1.14 m/s, in a cycle of about 318 s.*

All three states follow the reference within about 35 mm/s. In state A the tracking error and the current command
swing once per revolution; in state C this swing is much smaller, and the current command follows the slow change of
the reference more closely.

## 5 Limits of the interpretation

The rig has no independent measurement of the true shaft speed. The controller sees only the encoder speed, so a
measurement error and a real speed variation have the same effect on the motor current. The fall in ripple from the
encoder move therefore has two possible causes, which these tests cannot separate:

- The encoder measures a smaller error on the front shaft, which has less runout;
- The rear shaft has a real once-per-revolution speed variation that the front shaft does not have.

In both cases the motor current ripple is really smaller. However, the tests do not show how much speed variation
remains at the rear flywheels. The front runout is 18 % of the rear eccentricity, but the ripple fell only to
31-67 % of its state-B value, so the remaining ripple does not scale with runout alone. A run with the encoder back
on the rear shaft, and with the front flywheels unchanged, would show how much of the reduction comes from the
encoder location.
