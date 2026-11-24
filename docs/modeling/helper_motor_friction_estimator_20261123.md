# Helper motor with a friction estimator for road-load similarity: design study

Date: 2026-11-23. Status: feasibility study. No firmware or hardware change has been made.
Helper candidate: Teknic ClearPath CPM-MCVC-2310P-RLN with a Mean Well 150 W, 48 V supply.
Sources: `references/Datasheets/Teknic/` (ClearPath User Manual Rev 3.30, cited as "CPM p.N";
`Teknic Info.png`; `23xx CPM Dimensional Drawing.pdf`), `references/Scale Car Teensy IO - IO -
2026-11-12.csv`, `docs/HIL_PLANT.md` §3, `teensy_controller/teensy_controller.ino` (fw v37),
`Thesis/modeling/figures/powertrain/scaled_parameters.md` (sibling Thesis repository).

## 1. Scope

This note evaluates a helper motor that cancels the excess friction of the flywheel test bench.
The helper presses a tire on the flywheel rim and is commanded by the Teensy as a force source.
An online friction estimator sets the helper command. The note covers the estimator design, its
simulated performance, the helper actuator, runaway protection, and firmware integration.

A virtual-vehicle approach, in which the helper imposes a modelled vehicle force, is outside the
scope of this note. That approach feeds the vehicle model into the measured result and makes the
bench comparison circular.

## 2. Problem

### 2.1 Damping mismatch

The bench friction is two orders of magnitude above the scaled road load. Equation (1) gives
the rig friction at the rim that the simulation uses. It matches the adopted law (`F_COULOMB`
2.00 N, `B_EFF` 0.534 N·s/m, `docs/HIL_PLANT.md` §3) at 2 m/s and keeps the concave shape of the
measured drag.

    F_fric(v, t) = θ(t)·(1.45 + 1.18·√v) + 0.10·sin(x / R)                         (1)

In equation (1), θ(t) is a thermal factor that falls from 1.095 cold to 0.90 warm, and x is the
rim position. The second term is a once-per-revolution ripple of ±0.10 N. Over 0.25–2.39 m/s,
F_fric is 2.0–3.6 N.

The target is the road-load term of the reconciled scaling (sl = 0.0942857, sE = 1.38779e-5,
sm = 3.5/2242). Equation (2) gives it.

    F_road(v) = k·v²,   k = (sm / sl)·(½·ρ·C_d·A)_full = 0.00864 N/(m/s)²            (2)

F_road is 49 mN at the FTP-75 peak of 2.38988 m/s. Its mean over moving time is 22.6 mN; the
wheel moves for 78 % of the cycle. The bench friction is therefore 50–100 times the target. On
the bench the traction motor returns no energy during braking, because friction absorbs all of
the decelerating kinetic energy. `TODO(verify: Thesis)` that the full-scale road load has no
rolling-resistance term that equation (2) omits.

### 2.2 Fidelity target

The working fidelity target is ±10 % of the mean road load, that is about ±5 mN at the rim. This
is 0.15–0.25 % of the force that the helper must cancel.

## 3. Concept

### 3.1 Command law

The flywheel stays the physical inertia. The helper supplies the estimated friction minus the
target road load, as equation (3) shows.

    F_h,cmd = g(v̂)·F̂_fric(v̂) − k·v̂²                                               (3)

In equation (3), v̂ is the corrected edge speed (§4.5) and g is a gate that ramps from 0 at
0.15 m/s to 1 at 0.25 m/s. The command depends only on v̂. It does not depend on a vehicle model.
The runaway envelope of §8 uses the setpoint, but it is inactive in every valid run (§8.6, §10).

### 3.2 Effective road load

The **effective road-load error** is ΔF = F_fric − F_h − k·v², where F_h is the force that the
helper actually delivers. A perfect helper gives ΔF = 0, and the flywheel then sees only k·v². All
residuals in this note are ΔF, averaged over v > 0.25 m/s, with the ripple term of equation (1)
excluded.

The **regen share** is the traction-motor energy returned during braking divided by the kinetic
energy lost while decelerating. With an exact road load and no friction, the regen share is
87.9 % on the FTP-75 cycle.

## 4. Friction estimator

### 4.1 Measurement equation

The estimator integrates the momentum balance over a window of duration T. Equation (4) gives the
measured mean friction.

    y = [ ∫(K_F·I_cmd + F_h,cmd) dt − M̂·(v̂_end − v̂_start) ] / T                    (4)

Equation (4) uses commanded forces only. It needs no acceleration estimate. A pure gain error of
the helper therefore multiplies both the command and the learned map, and it self-calibrates. A
constant offset in the traction current does not self-calibrate (§6.2).

### 4.2 Angle-synchronous windows

Each window starts and ends on the same encoder slot, after at least 2 s. The window therefore
spans whole flywheel revolutions. The once-per-revolution speed artefact of slot-geometry error
cancels between the start and end speeds. The position-dependent friction ripple also integrates
to zero.

A window based on time instead of angle carries a speed-lag bias of about M·C·a²/(2v²). This is
about 65 mN at 0.5 m/s.

A window is discarded when v̂ falls below 0.25 m/s or when the traction command is zero during the
window.

### 4.3 Friction basis

Three bases were evaluated:
- **[1, v]**: Coulomb plus linear term.
- **[1, v, μ]**: the linear basis plus a drive-line mesh-loss term proportional to |K_F·I_cmd|.
- **Hat map**: six piecewise-linear hat functions with knots at 0.25, 0.6, 1.0, 1.5, 2.0 and
  2.4 m/s.

The mesh-loss coefficient μ is not identifiable. With a true μ of +0.05, the estimates were
−0.03 to −0.08. The mesh term is therefore excluded. Its effect remains as a mean bias of about
5–7 mN.

### 4.4 Recursive least squares

The parameters are updated once per window by recursive least squares with exponential
forgetting. The forgetting factor is λ = exp(−T / T_mem), with T_mem = 60 s nominal. The
covariance trace is bounded to four times its initial value.

The hat map tracks a slow thermal drift poorly from a cold start, because six parameters share
the information. The recommended structure is therefore a shape map learned slowly, plus one
fast global scale factor.

### 4.5 Speed input

The helper uses the edge-based speed, corrected by a slot-error table. The disc has 90 slots and
180 counts per revolution (`teensy_controller.ino`:2744), so the table has 90 entries. There is
no index pulse, so slot 0 is defined relative to boot. One missed or spurious count shifts the
table without detection. The table must therefore be relearned at each boot and must not be
persisted.

## 5. Simulation model

### 5.1 Plant and drive loop

The simulation integrates the rim-referred plant of equation (5) at 1 kHz.

    M·dv/dt = K_F·I_act − μ·|K_F·I_act| + F_h,act − F_fric(v, x, t)                  (5)

A PI controller with target-plant feedforward stands in for the fw v37 drive law. The timeline
is two FTP-75 cycles at 5–345 s and 355–695 s, a ramp to 2.39 m/s at 700–720 s, and a hold to
760 s. At 760 s the traction is released and the flywheel coasts to 1000 s. Results are quoted for
the second cycle (c2), which runs warm.

### 5.2 Error sources

Table 1 lists the error sources that the nominal simulation includes.

**Table 1.** Error sources in the nominal simulation.

| Source | Value |
|---|---|
| True mass vs estimator mass | 3.5573 kg vs 3.5 kg |
| K_F error | +3 % |
| Traction current offset | +0.03 A |
| Drive-line mesh loss μ | 0.05 |
| Helper gain error | +5 % |
| Helper lag | 5 ms first order |
| Encoder slot geometry error | 1.3 % of radius, once per revolution |
| Edge timing jitter | 2 µs |
| Position-dependent friction | ±0.10 N, once per revolution |
| Thermal drift | ×1.095 → ×0.90, τ = 300 s `TODO(calibrate)` |

The simulation encoder has 180 slots and a 0.076 m radius. The bench disc has 90 slots and a
0.0762 m radius. This changes the window boundaries and the slot-table size only. The effect on
the results is not expected to be material, but it is not verified.

## 6. Estimator performance

### 6.1 Results

Table 2 gives the c2 residual and regen share for each configuration. "Pre-warmed" means that
the thermal factor is already 0.90 at the start. "Warm init" means that the estimator starts
from a static fit at θ = 0.90.

**Table 2.** Estimator performance, second FTP-75 cycle, all errors of Table 1 active.

| Configuration | Mean ΔF (mN) | RMS ΔF (mN) | Regen share |
|---|---|---|---|
| No helper | +2646 | 2658 | 0 % |
| Static calibration, cold | −615 | 628 | 321 % |
| Static calibration, warm | −31 | 72 | 98 % |
| Adaptive [1, v], cold start | −25 | 39 | 89 % |
| Adaptive [1, v, μ], cold start | −45 | 58 | 96 % |
| Adaptive [1, v], pre-warmed | +6 | 31 | 82 % |
| Adaptive hat map, pre-warmed, warm init | +3 | 16 | 83 % |
| Adaptive hat map, cold start | −86 | 96 | — |

The reference regen share is 87.9 %. A regen share above 100 % means that the helper
over-cancels, so the traction motor recovers more energy than the target vehicle would.

The adaptive estimator reduces the mean residual by about two orders of magnitude. The pre-warmed
hat map meets the ±5 mN mean target. However, its RMS of 16 mN does not meet the target on a
per-tick basis.

### 6.2 Error sources

The residual has four main components:
- **Traction current offset.** The offset maps one to one into ΔF: 0.1 A gives +60 mN. A ±10 %
  fidelity needs the offset below about 7 mA. The 0.03 A offset of Table 1 hid about −20 mN of
  other bias; with the offset at zero, the pre-warmed hat map gives −19 mN mean and 24 mN RMS.
- **Thermal drift lag.** A cold start leaves −25 to −34 mN. A longer memory makes this worse:
  −62 mN at T_mem = 120 s, against −15 mN at T_mem = 20 s. A pre-warmed rig removes most of it.
- **Basis shape error.** The [1, v] basis leaves about 30 mN RMS against the concave friction. The
  hat map halves it.
- **Mesh loss.** About 5–7 mN of mean bias, which the estimator cannot separate (§4.3).

A K_F error of 10 % changes the mean by only 2–8 mN. After friction cancellation the traction
current carries only inertia and road load, and the inertial part averages out over a trip.

### 6.3 Non-circular validation by coast-down

A coast-down validates the result without the estimator. The procedure is as follows:
1. Release the traction VESC, so that its current is exactly zero.
2. Freeze the estimator.
3. Let the flywheel coast with the helper active.
4. Fit the deceleration a over 12-revolution segments, and compute ΔF = −M·a − k·v².

This measurement uses only the measured mass and the encoder. In simulation it reproduced the true
ΔF within 1–9 mN in every configuration. The segment standard deviation was 7–16 mN, which gives
a standard error of about 2 mN per 240 s coast. A 1 % mass error moved the result by less than
1.5 mN.

The coast-down cannot see the traction current offset, because the traction current is zero. Two
further coasts at a fixed small traction current, for example +0.5 A and −0.5 A, give the true
K_F from their difference and the offset from their sum. These coasts are also free of the
estimator.

### 6.4 Operating procedure

The rig and the helper are warmed up before data collection. The warm-up runs FTP-75 cycles with
the helper active, at the same duty as the test. A harder warm-up would leave the helper and the
tire cooling during data collection. The warm-up also serves as the learning cycle for the
static helper errors (§7.7).

The rig is warm when the estimated friction changes by less than about 2 mN per window over
several minutes `TODO(calibrate)`. The thermal time constants of the rig, the helper and the tire
are not known. At an assumed 300–600 s, three time constants are 15–30 min. A coast-down (§6.3)
then confirms the warm state.

## 7. Helper actuator: ClearPath CPM-MCVC-2310P-RLN

### 7.1 Identification

The part number decodes as follows (CPM p.180):
- MCVC: Motion Controller with velocity, torque and two-position modes.
- 2310: NEMA 23 frame, one stack, winding 0.
- P: parallel-wye winding.
- R: 800 counts/rev positioning resolution.
- L: standard 3/8 in shaft.
- N: no shaft seal (IP53 front face, CPM p.176).

The specification card gives 0.8 N·m peak torque, 0.2 N·m continuous, and 4000 rpm maximum at
36 V and 48 V. The rotor inertia is 0.1 kg·cm², and the maximum radial load is 111 N.

### 7.2 Mechanical coupling

A direct-drive tire of 25 mm radius is selected. A reduction stage would add gear ripple,
backlash and drag that changes over time, and the torque margin does not need it. Table 3 gives
the sizing.

**Table 3.** Coupling sizing at r_t = 25 mm (50 mm OD hard urethane tread, 90–95A).

| Quantity | Value | Check |
|---|---|---|
| Design rim force, 1.25 × cold peak 3.54 N | 4.48 N → 0.112 N·m | 56 % of continuous, 14 % of peak |
| RMS over a cold FTP-75 cycle | 0.070 N·m | 35 % of continuous |
| Shaft speed at 2.39 m/s | 913 rpm | below 4000 rpm |
| Rim speed at 4000 rpm | 10.5 m/s | 4.4 × the cycle peak |
| MSP full-scale torque | 0.16 N·m (6.4 N at the rim) | hard cap in the drive |
| Normal preload (μ ≈ 0.6, safety factor 2.5) | 20–25 N | 20 % of the radial limit |
| Reflected mass J/r_t² (rotor plus tire) | 43 g | +1.2 % on 3.5 kg |

The tire adds about 0.2–0.45 N of rolling drag (assumed C_rr 0.01–0.02). The drag depends on speed
only, so the estimator absorbs it. However, urethane hysteresis changes with temperature, which
adds a second thermal transient. A tire left under preload at rest develops a flat spot. The
preload must therefore be retracted at rest, or a hard tread used.

Tire creep changes the helper angle but not the force passed through the contact. It does not
affect the rim force.

### 7.3 Command mode

The selected mode is Follow Digital Torque Command, unipolar PWM (CPM p.96–97):
- Input B carries the PWM. Duty 0–100 % maps linearly to 0 to the MSP full-scale torque.
- Input A sets the direction. It is hardwired to the friction-cancelling direction.
- A static 0 % or 100 % duty, or no PWM for 50 ms or more, commands zero torque.
- The accepted PWM frequency is 20 Hz to 30 kHz. The recommended frequency is 1–2 kHz.

F̂_fric exceeds k·v² by a factor of 40 or more over the operating range, so equation (3) never
needs negative torque above the gate. Below the gate the command is −k·v², at most 0.6 mN in magnitude, which the
unipolar mode clamps to zero. A hardwired direction makes reverse torque, and therefore regeneration into
the supply, physically impossible. Bipolar mode (CPM p.92) allows a sign change without a
direction line. However, it permits braking torque, which the supply cannot absorb (§7.5).

The optocoupler rise and fall times are not symmetric, so the asymmetry becomes a duty offset
proportional to frequency. A 2 µs asymmetry is 4 % duty at 20 kHz. This is the reason for the
low PWM frequency.

### 7.4 Electrical interface

The ClearPath inputs are opto-isolated, with a logic range of 4.0–28 V. They need 8 mA at 5 V
(CPM p.45–46, p.176), so a 3.3 V Teensy GPIO cannot drive them directly. The HLFB output is an
isolated switch that needs an external 5–24 V supply and 1–9 mA (CPM p.50–52).

The proposed interface uses sinking drivers (CPM p.49):
- A 12 V logic supply, separate from the 48 V bus (CPM p.9), feeds the input + pins.
- Logic-level N-MOSFETs (for example AO3400A) pull Enable− and Input B− low. Each gate has a 100 Ω
  series resistor and a 100 kΩ pull-down, so Enable stays off while the Teensy is in reset.
- Input A is hardwired.
- HLFB+ is pulled up to 5 V through 2.2 kΩ. A 74LVC1G14 inverter (3.3 V supply, 5.5 V-tolerant
  input) buffers the HLFB+ node to the Teensy.

The I/O isolation removes the ground problem on the signal side: board GND is pack V−. The Mean
Well V− must stay separate from board GND. The motor case is bonded to protective earth through
the mount, and I/O circuits are never grounded to the frame (CPM p.177). The isolation voltage
rating is not given `TODO(verify: Teknic)`.

Table 4 gives the proposed pin assignment.

**Table 4.** Proposed Teensy pins.

| Signal | Pin | Peripheral | Note |
|---|---|---|---|
| Input B (PWM) | 23 | FlexPWM4 SM1-A | alone on its submodule |
| Enable | 16 | GPIO | — |
| HLFB in | 8 | FlexPWM1 SM3-A capture | shares the module with pin 7 (undriven) and pin 25 (ADC only) |

Pins 16 and 23 are under the freed-pin rule FR-01 in the 2026-11-12 CSV, and pin 8 is not in the
CSV. The CSV must be amended and these pins exempted from FR-01. The inverter makes HLFB read LOW
while the ClearPath is disabled or unpowered, so the pin does not raise UNEXPECTED_LEAD at boot.
Pin 2 is avoided because it shares FlexPWM4 SM2 with pin 3 (`FC_REG_ENABLE`). Pin 10 is avoided
because the CSV forbids any peripheral on it.

### 7.5 Power

The assumed supply is the Mean Well LRS-150-48: 48 V, 3.3 A, 158 W. Its overload protection
enters hiccup mode at 110–140 %, and its over-voltage protection at 55.2–64.8 V latches off until
power is recycled. `TODO(verify)` the fitted Mean Well model.

The helper needs about 9.5 W mechanical, plus 4 W enabled idle (CPM p.176). The estimated bus
draw is 15–25 W. This is an estimate, because Teknic does not publish K_t or the winding
resistance. The supply is adequate only if MSP limits the full-scale torque. At 0.8 N·m and
1500 rpm the motor could draw about 130 W mechanical and trip the hiccup protection.

The manual states that switching supplies are "not generally the best choice" because of peak
current and regeneration (CPM p.34). Regeneration into the supply is prevented structurally by the
hardwired direction (§7.3). The following parts are still required:
- a 4 A slow-blow fuse in the + lead (maximum 10 A, CPM p.37);
- a series Schottky diode (100 V, ≥ 5 A) and a 4.7 mF, 100 V bulk capacitor at the motor
  (regeneration options, CPM p.80);
- an E-stop on the AC side of the supply. The manual requires AC-side switching (CPM p.37) and
  states that Enable is not designed for safety compliance (CPM p.48);
- optionally, a 58–60 V TVS on the motor side of the diode.

The flywheel stores about 5–10 J at 2.39 m/s. Absorbing 10 J between 48 V and 55 V needs about
28 mF. Reverse torque must therefore be impossible, not absorbed. The estimated back-EMF at
1500 rpm is about 9 V, below the bus, so passive back-driving does not pump the supply.

### 7.6 Drive configuration

The ClearPath is configured once with Teknic MSP over USB (CPM p.61–62). The required settings
are as follows:
- Mode: unipolar PWM torque.
- Full-scale torque: 0.16 N·m (CPM p.97). This is a hard cap held in the drive.
- Maximum speed with shutdown: about 1150 rpm, which is 3 m/s at the rim (CPM p.93, p.97).
- Disable and bus-loss action: Coast (CPM p.76). The default shown is Dynamic Brake.
- Bus current trip: about 3 A, below the supply overload point (CPM p.79).
- Bus under-voltage, over-temperature and input filter settings (CPM p.77, p.79).
- HLFB mode: Measured Torque at 482 Hz (CPM p.54–55).

The drive shuts down on RMS torque limit, excessive bus current, maximum bus voltage and
over-temperature (CPM p.159–160). Toggling Enable clears these shutdowns.

### 7.7 Helper error budget

Teknic publishes no figure for torque accuracy, offset, cogging, temperature drift or command
latency. A ±5 mN rim accuracy would need 0.125 mN·m at the shaft, which is 0.016 % of peak.
No servo of this class is expected to hold that.

The target remains reachable because equation (3) depends only on v̂. Every helper error that is
a fixed function of the command therefore becomes a function of v, and the estimator absorbs it.
Table 5 gives the budget at r_t = 25 mm. All magnitudes are assumptions.

**Table 5.** Helper error budget (assumed magnitudes, r_t = 25 mm).

| Source | Rim-force error | Absorbed by the estimator |
|---|---|---|
| Gain or K_t error | proportional | yes, exactly |
| Offset at nonzero command, 1–5 % FS | 64–320 mN | yes, after one learning cycle |
| Gain nonlinearity, 5 % FS | ≤ 320 mN | to about 10 % within two cycles |
| Command quantization, 8–12 bit | 1.6–25 mN | mean yes; adds q/√12 to RMS |
| K_t temperature drift, −0.12 %/K over 30 K | about 90 mN | tracked with lag; removed by warm-up |
| Cogging, 2–8 mN·m at 6–24 per revolution | ±80–320 mN instantaneous | averages out in windows; raises RMS |
| Tire runout, 0.05 mm | about 5 mN | averages out |
| Latency, up to 10 ms delay plus 10 ms lag | ≤ 0.6 mN | negligible |
| Reflected inertia, 43 g | ≤ 6 mN while accelerating | no; calibrate M̂ |
| Traction current offset, 0.03 A | 22.6 mN | no, one to one |

The helper angle is not locked to the flywheel angle: the radius ratio is 3.048, and creep breaks
any lock. Even with a lock, cogging has many periods per helper revolution, so the window residual
stays below 1 mN.

Two helper models were simulated on the pre-warmed hat-map case:
- **Nominal:** 12-bit command, 1 % FS offset, 1 % bow, 2 mN·m cogging at 24 per revolution, 0.2 %
  runout, 0.3 % creep, 2 ms delay plus 2 ms lag, 30 K heating with τ = 600 s.
- **Pessimistic:** 8-bit command, 5 % offset, 5 % bow, 8 mN·m cogging at 6 per revolution, 1 %
  runout, 10 ms plus 10 ms, 50 K heating with τ = 300 s.

Table 6 gives the results. The third column excludes the helper-angle ripple from the RMS.

**Table 6.** Second-cycle performance with the ClearPath helper model.

| Case | Mean ΔF (mN) | RMS ΔF (mN) | RMS without ripple (mN) | Regen share |
|---|---|---|---|---|
| Ideal helper (Table 2 reference) | +3.4 | 16 | 16 | 82.8 % |
| Nominal | +11.6 | 62 | 25 | 80.1 % |
| Nominal, helper pre-warmed | −0.8 | 61 | 24 | 83.2 % |
| Pessimistic | +3.7 | 233 | 51 | 73.9 % |
| Pessimistic, helper pre-warmed | −13.8 | 234 | 56 | 78.1 % |

With the helper pre-warmed, the nominal model meets the ±5 mN mean target. The dominant
remaining error is the helper K_t drift, which the warm-up of §6.4 removes. The per-tick RMS does
not meet the target in any case. Heavy cogging lowers the regen share by up to 8 percentage
points.

### 7.8 Contact dynamics

An assumed tangential tire stiffness of 2e4–1e5 N/m against the 43 g helper side gives a contact
resonance of about 110–240 Hz. This is more than 100 times the drive crossover of 6.55 rad/s,
and the flywheel encoder sees it attenuated to about 1.2 %. The slope of F̂_fric(v̂), about
+0.45 N/(m/s), acts as negative damping that cancels friction damping. Its loop gain is about
0.13 rad/s, which is 50 times below crossover, so a 10 ms helper lag has no measurable effect.

### 7.9 HLFB measured torque

In Measured Torque mode the HLFB output is a 45 Hz or 482 Hz PWM: 5 % duty is full peak torque
in one direction, 50 % is zero, and 95 % is full peak in the other (CPM p.54–55, p.60). One
percent of duty is about 0.71 N at the rim.

The HLFB signal is the drive's own current-based estimate. It carries the same K_t and offset
errors as the command, and it cannot see the tire or contact losses. As a measure of delivered
force it is therefore circular. It is useful to detect a shutdown, slip or saturation, and to
measure the command latency. Its accuracy and its state while disabled are not published
`TODO(verify: Teknic)`.

### 7.10 Load-cell force feedback

#### 7.10.1 Concept

A load cell gives a measurement of the delivered helper force that does not depend on the
ClearPath. The ClearPath is mounted in a cradle on bearings coaxial with its shaft. A torque arm
of about 50 mm rests on the cell, so the cell reads the stator reaction torque. This torque
equals the shaft output torque T_tire + J_r·α, where J_r is the rotor inertia and α the rotor
angular acceleration. The cradle base carries the 20–25 N tire preload, so the cell does not
carry it. With r_t = 25 mm, 5 mN at the rim is 2.5 mN at the cell, and the full scale is about
2.3 N plus the static weight of the arm.

The cell reading includes the cogging torque but not the tire runout. The rolling moment of the
helper tire is inside the reading and is a real plant loss, so the estimator learns it
consistently. The J_r·α term requires M̂ to include J_r/r_t², the same requirement as in the
commanded scheme.

Two uses were evaluated:
- **Option A:** the measured helper force replaces the commanded force in the window integral of
  equation (4).
- **Option A+B:** option A, plus an integral trim on F_h,cmd that drives the measured force to the
  command.

#### 7.10.2 Structural effect

With option A alone, the map learns the true friction. Every static helper error (gain, offset,
bow, quantization) and the helper K_t drift are then delivered uncorrected. Any constant cell
offset is also delivered. Option A alone is therefore worse than the commanded scheme of §4.1,
which absorbs the static helper errors into the map.

With option A+B, the trim forces the measured force to equal the command. A cell error that is a
fixed function of F_h then appears equally in the estimator input and in the loop, and it
cancels. This applies to the cell gain, the arm length, the tire radius, a constant offset and a
nonlinearity. A slow cell drift is tracked with the T_mem lag, as the rig thermal drift is. The
trim also removes the helper K_t drift, which the commanded scheme cannot remove.

The cancellation is close but not exact. In simulation, a constant cell offset leaked about 4 %
into the c2 mean. A 3 % cell gain error moved the mean by +3.2 mN, and 14.7 mN of zero drift moved
it by +2.1 mN. The cell does not address the traction current offset, which still maps one to one
(§6.2). Cogging at several hundred hertz is far above any usable trim bandwidth, so the cogging
ripple is unchanged.

#### 7.10.3 Zero error from cogging detents

At standstill the tire is about 250–1000 times stiffer than the cogging stiffness. The rotor
therefore cannot settle into a detent, and the cell reads a detent torque of ±cog/r_t. This is
±80 mN at the rim for the nominal helper and ±320 mN for the pessimistic helper. A zero taken
with the tire engaged inherits this error at a random phase.

A zero taken at boot with a detent error only lengthens the first-cycle learning. However,
re-zeroing at every stop is harmful: over four detent phases, the c2 mean scattered from −13 to
+52 mN. Re-zeroing at stops with a clean zero gave +7.9 mN against +9.3 mN without re-zeroing, so
it gives no benefit. The cell is therefore zeroed once at boot, with the tire retracted or the
preload removed, and never at stops.

#### 7.10.4 Results

The nominal cell model is 80 samples/s, 12 ms latency, 1 mN noise, +1 % gain error, 4.9 mN zero
drift, 0.05 % FS creep and ±4 mN play at the rim. The pessimistic cell has three times the
drift, creep and noise, a 3 % gain error and ±20 mN play. The trim bandwidth is 1 Hz. A **clean
zero** is a boot zero without detent error. Table 7 gives the results on the warm hat-map
configuration. The helper is not pre-warmed unless stated.

**Table 7.** Performance with load-cell force feedback (mean / RMS / RMS without ripple, mN).

| Case | c1 | c2 | c2 regen share | c2 mean within ±5 mN |
|---|---|---|---|---|
| Commanded scheme, nominal helper | −60.6 / 104 / 87 | +11.6 / 61.9 / 24.9 | 80.1 % | no |
| Commanded scheme, nominal helper, pre-warmed | −68.6 / 109 / 93 | −0.8 / 61.4 / 23.6 | 83.2 % | yes |
| Commanded scheme, pessimistic helper | −197 / 351 / 267 | +3.8 / 232 / 50.4 | 74.0 % | yes |
| A, nominal helper, clean zero | −247 / 254 / 248 | −227 / 235 / 228 | 148.5 % | no |
| A, re-zero at stops | −225 / 235 / 228 | −234 / 242 / 235 | 148.9 % | no |
| A+B, nominal helper, clean zero | +15.3 / 62.5 / 26.3 | +9.3 / 58.2 / 13.3 | 81.3 % | no |
| A+B, nominal helper, pessimistic cell | +32.0 / 70.1 / 41.3 | +13.4 / 58.8 / 15.7 | 80.5 % | no |
| A+B, pessimistic helper, clean zero | +15.1 / 229 / 30.2 | +9.4 / 228 / 14.8 | 74.3 % | no |
| A+B, pessimistic helper and cell | +31.8 / 231 / 43.9 | +13.5 / 228 / 17.0 | 73.5 % | no |
| Cold rig, [1, v], commanded scheme | −57.3 / 100 / 83 | −20.3 / 67.0 / 35.8 | 87.7 % | no |
| Cold rig, [1, v], A+B, clean zero | −41.3 / 79.4 / 55.6 | −26.9 / 69.6 / 40.3 | 89.3 % | no |

The A+B results with the nominal helper agree within 0.1 mN whether the helper is pre-warmed or
not. Option A+B therefore removes the need for the helper warm-up. It does not remove the need
for the rig warm-up: the cold-rig case is close to the −25 mN of Table 2.

Option A+B reduces the first-cycle transient from −61 to +15 mN and the c2 RMS without ripple from
25 to 13 mN. With the pessimistic helper, it reduces the RMS without ripple from 50 to 15 mN.
However, it moves the c2 mean by about +6 mN relative to the ideal-helper value of +3.4 mN, so the
mean does not meet ±5 mN. The c2 mean is set mainly by the traction current offset (+22 mN) and
the drive-line mesh and model bias (about −15 to −19 mN), which the cell does not see. With the
traction offset at zero, the c2 mean is −19.0 mN for the ideal helper, −10.7 mN for the commanded
scheme and −12.9 mN for A+B.

The trim bandwidth and the cell latency were varied. At 320 samples/s with 3 ms latency the
results equal those at 80 samples/s with 12 ms. The c2 RMS without ripple is 13.1, 13.3 and
14.5 mN at 0.1, 1 and 10 Hz. At 30 Hz the loop is unstable at 12 ms latency and gives 20.9 mN at
3 ms latency. The stability limit is about 15 Hz with 16 ms of total delay.

#### 7.10.5 Recommended configuration and sensor requirements

A load cell is justified only as option A+B. Its main value is protection against a
pessimistic-class helper and a shorter learning transient. It does not decide the mean fidelity,
which still needs the traction offset calibration (§6.3) and a warm rig. With a nominal helper and
a pre-warm, the commanded scheme already meets the mean target.

The recommended configuration is as follows:
- An integral trim on F_h,cmd at 0.3–3 Hz, with the feedforward kept and the reference delayed by
  the known cell latency.
- The trim frozen while the gate is below 1, at a stop, or while the helper command is clamped.
- The measured force in the window integral of equation (4).
- One zero at boot with the tire retracted or the preload removed, and no re-zero at stops.

Stability of the cell is more important than its absolute accuracy. Table 7 and the single-factor
runs give the following requirements, referred to the rim:
- gain error ≤ 3 %;
- constant offset ≤ about 50 mN, for a leak of ≤ 2 mN;
- zero drift ≤ about 15 mN over 10 min;
- play from cable drag and cradle stiction ≤ ±20 mN;
- noise ≤ 3 mN per sample;
- ≥ 80 samples/s with ≤ 12 ms latency, for a trim of ≤ 10 Hz.

A 500 g cell (for example SparkFun TAL221, SEN-14728) on a NAU7802 24-bit ADC meets the rate
requirement. The NAU7802 uses I2C, and the Teensy I2C bus on pins 18/19 carries the charger, so a
second I2C bus or an SPI ADC (for example ADS1220) is preferred. All cell error magnitudes are
assumptions `TODO(verify)`.

## 8. Runaway protection

### 8.1 Hazard

When the helper over-cancels (F̂_fric > F_fric) and the traction is released, the net force on
the flywheel is (F̂_fric − F_fric) − k·v². A release occurs at a State-99 teardown, at
`MOT_PWR_ENABLE` LOW, at the end of a coast test, or when the firmware hangs. A linear map also
grows faster than the concave true friction above about 2.4 m/s. The result is negative damping.
In simulation, released coasts with the setpoint held reached 29 m/s ([1, v, μ]), 40 m/s (static
warm) and 55 m/s (static cold). The [1, v] and pre-warmed hat-map configurations coasted down
normally.

### 8.2 Mechanisms

Five mechanisms were compared. The **speed envelope** is v_env(t) = max(v_sp over [t − T_lag, t])
+ Δ, where v_sp is the speed setpoint.
- **(a) Clamp:** evaluate F̂_fric at min(v̂, v_env).
- **(b) Taper:** multiply the friction term by a factor that falls linearly from 1 at v_env to
  0 at v_env + Δ₂.
- **(c) Hard cut:** set the friction term to zero above v_env.
- **(d) Force cap:** limit F_h to c·(1.45 + 1.18·√v), with c set from the warm minimum friction.
- **(e) Combinations.**

**Zero-off** sets the friction term to zero once v_sp has been zero. Table 8 compares the
mechanisms at T_lag = 2 s, Δ = 0.3 m/s and Δ₂ = 0.3 m/s. The released-coast columns give the worst
case over five estimator configurations.

**Table 8.** Runaway mechanisms compared.

| Mechanism | Setpoint held at release | Setpoint zero at release | Effect on c2 fidelity |
|---|---|---|---|
| None | runaway to 55 m/s | runaway to 55 m/s | reference |
| (a) Clamp | terminal 3.2–5.3 m/s | creeps at 0.4–1.3 m/s; cannot switch off | none |
| (b) Taper | creeps at 2.70–2.76 m/s | stops in 5–6 s with zero-off | none |
| (c) Hard cut | relay limit cycle at about 2.68 m/s | stops in 5–6 s with zero-off | none |
| (d) Cap, c = 0.85 | stops in 112–235 s | stops | +118 mN mean; regen share 58 % |
| (d) Cap, c = 0.90 / 0.95 | terminal 3.9 / 6.7 m/s | — | binds 46–98 % of the time |
| Absolute cap 2.87 m/s only | about 2.86 m/s | about 2.86 m/s | none |
| (b) + zero-off + absolute cap + detector | stops in 4–7 s | stops in 5 s | none |

The clamp terminal speed grows with the over-cancel error, and a clamp cannot remove the helper
force. The hard cut chatters; its amplitude was not quantified. A setpoint-independent force cap
is fail-safe only if c·g_h,max < θ_warm,min, which gives c < 0.857 for a 5 % helper gain error.
At c = 0.85 the true friction is only 5.6 % above the cap, so the cap binds about 98 % of the time.
The force cap becomes usable only if the minimum friction and the helper gain are each known to
about 1 %.

### 8.3 Bounds

A sweep covered T_lag ∈ {0.5, 1, 2, 3} s, Δ ∈ {0.05, 0.1, 0.2, 0.3, 0.5} m/s and
Δ₂ ∈ {0.1, 0.3, 0.6} m/s. It used five estimator configurations and two drive loops on two FTP-75
cycles (610 runs). A step sequence (0 → 2.39 m/s, a brake to 0.4 m/s, then to 0) supplied the
binding case. The detuned drive loop gives 13.0 % overshoot, 1.62 s settling and a 0.27 m/s
undershoot below a brake target. This approximates the fw v37 step response.

The sweep gives the following results:
- On FTP-75 the taper fires only at Δ = 0.05 m/s, on 0.23–0.44 % of moving time and 0 % of braking
  energy. At Δ ≥ 0.1 m/s it never fires, and ΔF and the regen share are identical to the
  no-envelope case for every T_lag.
- The largest FTP-75 excursions of v̂ above v_sp occur at launch from standstill, from breakaway
  friction and the helper gate. They reach 0.06–0.15 m/s depending on the drive loop.
- In the step sequence, T_lag = 0.5 s always fires after the 2.39 → 0.4 m/s step. With
  T_lag ≥ 1.0 s, the smallest margin that never fires is Δ = 0.3 m/s for the fw-v37-like loop and
  Δ = 0.4 m/s for the stock and slower loops.
- The required margin is set by overshoot times step size (13 % × 2.39 m/s ≈ 0.31 m/s). It is not
  set by the deceleration lag. The undershoot below a brake target is in the safe direction.

The selected bounds are T_lag = 1.5 s, Δ = 0.4 m/s and Δ₂ = 0.3 m/s. Profiles without setpoint
steps above about 2 m/s can use Δ = 0.3 m/s. FTP-75 alone needs only Δ = 0.1 m/s.

### 8.4 Creep equilibrium

With the setpoint held and the traction released, the taper reaches an equilibrium where the net
force is zero. Equation (6) gives the creep speed.

    v* = v_env + Δ₂·(δ − g_h·k·v²) / (g_h·F̂_fric),   δ = g_h·F̂_fric − F_fric at v_env      (6)

In equation (6), g_h is the helper gain. The equilibrium lies 1.2–23 % of the way into the taper
band, which is 2.69–2.76 m/s for Δ₂ = 0.3 m/s. The simulation matches equation (6) within
0.01 m/s. The equilibrium is stable, and the flywheel does not stop while the setpoint is held.
The taper therefore bounds the speed but does not stop the flywheel. Stopping needs the state
gating and the detector of §8.5.

### 8.5 Interlock stack

The interlocks, in priority order, are as follows:
1. **State gating.** The friction term goes to zero on every traction release that the firmware
   knows: fault teardown, `MOT_PWR_ENABLE` LOW, State 99, and the end of a coast test.
2. **Released-coast acceleration detector.** While the traction is released, a speed slope above
   0.02 m/s² over 5 revolutions latches the helper off. In simulation it had zero false trips and
   caught over-cancelling maps within 0.1–2.5 s of release. Its input is the encoder only.
3. **Taper envelope with zero-off** (§8.2, §8.3). It bounds a release that the firmware does not
   detect, such as a VESC dropout, to about v_env + 0.07 m/s.
4. **Absolute speed cap** at 2.87 m/s (1.2 × 2.39 m/s), friction term off above it.
5. **Drive-side limits:** the MSP speed shutdown at about 1150 rpm and the MSP torque cap.
6. **Hardware Enable timeout** (§8.7).

An acceleration detector that also acts while the traction is engaged false-trips on every step
overshoot. A detector based on the sign of the traction current needs a dwell of about 1 s to
stay quiet on FTP-75, and it carries no information while the traction is released. Neither is
used.

### 8.6 Acceptance rule

The firmware logs the envelope-active flag, the detector latch and the absolute-cap flag. A run
is valid only if none of these fires while v > 0.05 m/s before the release. A run with a flag is
discarded, not trimmed. The estimator is frozen while the taper is active.

### 8.7 Firmware hang

If the firmware hangs, the hardware PWM keeps its last duty. The ClearPath rule "no PWM for 50 ms
commands zero torque" therefore does not apply, and no firmware envelope can act. The board has
no MCU watchdog: `WDOG1_B` on pin 20 is reserved for future work. A retriggerable one-shot (for
example 74LVC1G123) in series with Enable closes this gap. The firmware toggles a heartbeat pin
each tick, and the one-shot drops Enable when the heartbeat stops. The ClearPath then disables
within 10 ms (CPM p.92) and coasts. The MSP speed shutdown is the backstop. `TODO(verify)` the
one-shot timeout against the 1 kHz tick jitter.

## 9. Firmware integration

### 9.1 Scope and structure

The helper is State-98-only in the first version, behind a `HELPER_MOTOR` flag that defaults to
0. A `#error` refuses the flag unless `BENCH_TEST` is 1 and `HIL_SIM` is 0. Pi watchdog suspension
and BLG logging already exist in State 98 only (`logSampleTick()`, `.ino`:9434). Every State-98
letter key is taken, so the entry point is a line prompt in the style of `J`.

The call order in `loop()` (`.ino`:6768–6820) becomes:
1. `updateSensors()`.
2. `detectFaults()`, including a new `helperFaultCheck()`.
3. `updateEncoderDirectionSense()`.
4. The state machine: `doState98()` runs the profile, `motorControlGated()`, then a new
   `helperControlGated()`.
5. `logDrainTick()`.
6. A new `helperEstimatorTick()`, which runs the RLS update once a window has closed.

`commandHelperForce()` is the only writer of the PWM pin. This mirrors the single
`vesc.setCurrent()` funnel (`.ino`:13078–13106).

### 9.2 Estimator without changes to the encoder ISRs

The encoder ISRs are on the protected list in `CLAUDE.md`. The estimator does not need them
changed. The loop detects a window boundary when `encPosAtLastEdge` crosses a multiple of 180
counts, and it uses `encLastEdgeUs` (`.ino`:3926) as the boundary time. The force command
changes only at loop rate, so integrating ∫F dt at loop rate loses nothing. A boundary can be
detected up to one slot late, so the integral uses the actual count difference.

### 9.3 Permit and teardown

The helper friction term is permitted only when all of the following hold:
- State 98 with a helper profile active;
- `MOT_PWR_ENABLE` HIGH;
- `motorControl()` ran within the last two periods;
- `encVelHaveValid` is true;
- v̂ is above the gate speed;
- no encoder direction flip occurred in the current window;
- the estimator has converged.

In State 99 phase 0 the helper is switched off first: PWM to a static level, then Enable LOW. Only
then does the firmware call `commandMotorCurrent(0)`. The same helper-off call is on every stop
path: Idle entry, `Q`, profile stop, and natural profile completion. At boot, `setup()` drives
Enable LOW and the PWM pin to a static LOW early.

### 9.4 Faults

All 16 bits of `fault_flags` are allocated (`.ino`:2038–2066). The new causes are appended to
`ErrorCode_t` (`.ino`:2440–2460) and reuse an existing bit by alias, as `FAULT_HIL_LINK` does.
Table 9 lists the proposed codes.

**Table 9.** Proposed helper fault codes.

| Code | Trigger |
|---|---|
| `ERR_HELPER_RUNAWAY` | released-coast acceleration detector (§8.5 item 2) |
| `ERR_HELPER_OVERSPEED` | v̂ above the absolute cap (§8.5 item 4) |
| `ERR_HELPER_FEEDBACK` | HLFB silent for more than 5 periods, or measured torque differs from the command beyond a tolerance for a dwell |
| `ERR_HELPER_INTERLOCK` | helper armed while `MOT_PWR_ENABLE` is LOW or the traction is not live |

### 9.5 Telemetry and logging

The UDP protocol does not change. `error_code` keeps its offset, and the Pi bridge needs only new
name strings. The BLG record has one spare byte (`.ino`:5965), so the new fields require BLG v10.
The new fields are the helper force command, the HLFB torque, the estimator parameters, the window
residual and a helper status byte. The record grows from 116 B to about 136 B, and the drain chunk
falls from 4 to 3 records per 512 B block. `tools/decode_benchlog.py` needs the v10 layout.

### 9.6 Cost and effort

The per-window RLS update costs under 2 µs every 2 s or more. Window accumulators must be double
precision, because single precision loses resolution over windows of 2 s or more. The estimated
size is 700–900 firmware lines and 150–250 new test checks. The host-native mock needs an
`analogWrite` capture and a FreqMeasureMulti stub. `test/encoder_defect_harness.cpp` is the best
place for a closed-loop estimator test, because it already drives the real ISRs from the
mechanical law.

The helper is compiled out of the HIL build: `updateWheelSpeed()` does not run under `HIL_SIM`,
and the 18 B observation frame has no spare byte. The firmware version number collides with fw
v38, which is assigned to the regen interlock.

## 10. Circularity assessment

The helper command of equation (3) depends on the encoder speed and the learned map only. The
setpoint does not enter it during a valid run, because the envelope never fires (§8.3). The
setpoint enters only through the binary validity flag of §8.6.

The learned map depends on the commanded traction current through equation (4). A K_F error enters
weakly (§6.2). The traction current offset enters one to one and is the dominant coupling. The
coast-down of §6.3 and the ±I coasts measure both without the estimator, from the mass and the
encoder only. The HLFB measured torque is not an independent measurement (§7.9). The load cell
of §7.10 is independent of the helper, but option A+B makes the helper force follow the cell, so
the delivered force inherits any cell error that does not cancel (§7.10.2).

## 11. Open items

The following values are assumptions or are not published:
- `TODO(verify: Teknic)`: PWM duty resolution, command latency, and whether the input filter
  (default 20 ms, CPM p.77) applies to the PWM measurement.
- `TODO(verify: Teknic)`: K_t, K_e, winding resistance, torque accuracy, offset, cogging and the
  K_t temperature coefficient.
- `TODO(verify: Teknic)`: HLFB accuracy and its state while disabled; whether a 0 % reverse torque
  limit is allowed; whether Auto-Tune is needed in torque mode; the opto isolation rating.
- `TODO(verify)`: the fitted Mean Well model.
- `TODO(calibrate)`: the thermal time constants of the rig, the helper and the tire; the warm
  minimum friction; the tire C_rr, μ and stiffness.
- `TODO(calibrate)`: the friction shape of equation (1). The ascending and descending hold data
  in ML0135 differ by 8 %. If this is hysteresis rather than thermal creep, it is about 0.24 N,
  which a speed-only map cannot represent. This must be checked on the bench before the helper
  is built.
- `TODO(verify)`: that the fw v37 drive law tracks ramps like the PI stand-in. The HIL check is to
  log v̂ − max(v_sp over T_lag) at 1 kHz with the envelope disabled, over FTP-75, the `Y`/`W`
  region profiles and step tests, and to compare the maximum and the 99.9th percentile with Δ.
- `TODO(verify)`: the load-cell error magnitudes of §7.10.4; the detent torque amplitude, which
  the model sets equal to the cogging amplitude; and the cradle-bearing stiction, which the model
  represents as play. The helper-tire rolling moment in the cell reading is argued in §7.10.1 but
  not simulated.

## 12. Reproduction

The simulation scripts are in `tools/helper_motor_study/`. Its `README.md` gives the
requirements, the run order and the run times. The scripts are grouped as follows:
- `estimator/`: the closed-loop plant, drive loop and estimator of §4–6, the coast-down
  validation of §6.3, and the variant sweeps of Table 2.
- `clearpath/`: the helper model and cases of §7.1–7.9 (Tables 3 and 6).
- `loadcell/`: the load-cell model and cases of §7.10 (Table 7).
- `envelope/`: the runaway study of §8 (Table 8, §8.3 and §8.4).

The helper and envelope models reproduce the estimator model exactly when their additions are
disabled. The load-cell model reproduces the helper model exactly when the cell is disabled. Each group keeps the text outputs that this note quotes in a `results/` folder.
