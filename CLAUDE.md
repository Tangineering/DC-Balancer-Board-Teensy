# CLAUDE.md — Scale Car DC Balancer Board Firmware Reconciliation

## Purpose of this task

`teensy_controller.ino` is **stale firmware** written against an earlier board concept. The
PCB has since been redesigned, manufactured, and is now at revision **20260622**. Your job is
to bring the firmware into agreement with the **current hardware** as defined by the design
files, without changing the parts of the control logic (motor PI, power-share PI, encoder,
UDP protocol) that are still valid.

**Authoritative sources, in priority order:**
1. `Scale_Car_Teensy_IO__IO.csv` — the definitive Teensy 4.1 pin map. If the code disagrees
   with this file, **the CSV wins.**
2. `Scale_Car_Design_PCB_BOM_20260622.csv` — the definitive parts list (which ICs actually
   exist on the board).
3. `Scale_Car_DC_Balancer_Board_Schematic_20260622.pdf` — net connectivity and how the
   control pins drive the hardware.
4. `references/Datasheets/Ag105_Table3_Charge_Voltage_Select.json`,
   `references/Datasheets/Ag105_Table4_Charge_Current_Select.json`,
   `references/Datasheets/Ag105_Table5_Status_Output.json`,
   `references/Datasheets/Ag105_Table6_I2C_Status_Byte.json`,
   `references/Datasheets/Ag105_Table7_I2C_Parameters.json` — authoritative Ag105 register
   map, voltage/current selection tables, STAT pin behaviour, and I2C status byte (extracted
   from Ag105 DS V1.1, Tables 3–7).
5. Component datasheets in the project for remaining register maps / electrical limits.

Do **not** invent pin numbers, register addresses, or scale factors. If a value is unknown,
leave a clearly-marked `// TODO(calibrate)` rather than guessing.

---

## The core problem: the code targets a board that no longer exists

The firmware models a simple "FC boost + BT boost + one battery charger" system. The real
board is a **bidirectional power-pathing balancer** with ideal-diode source switches, a
regen braking path, and a different charger IC. Two whole categories of hardware are missing
from the firmware:

1. **The power-path / sequencing switches** (RT1987 ideal-diode controllers). The firmware
   never drives them. The board cannot route power without them, and mis-sequencing them can
   destroy the converters (a disabled TPS61288 back-feeds through its body diode during
   regen).
2. **The correct charger.** The code talks to a **`BQ25690` over I2C with a `REG_ICHG`
   current register**. There is no BQ25690 on the board. The charger is the **Silvertel
   Ag105 MPPT module**, which has a completely different I2C interface and is controlled
   mainly through an **MPPT-disable GPIO**, not a charge-current register.

Everything below is the reconciliation work.

---

## 1. Fix the pin map (highest priority — do this first)

Rebuild the `#define` pin block at the top of the file directly from
`Scale_Car_Teensy_IO__IO.csv`. Use the `Code Name` column verbatim as the macro name so the
firmware and the hardware doc share one vocabulary. Current correct mapping:

| Pin | Code Name | Dir | Function |
|----|-----------|-----|----------|
| 0  | `RX` | UART | VESC RX |
| 1  | `TX` | UART | VESC TX |
| ~~2~~ | — | — | *Free — was `ENC_A` before the 2026-08-16 bodge* |
| 3  | `FC_REG_ENABLE` | OUT | Fuel-cell boost regulator enable |
| 4  | `BT_REG_ENABLE` | OUT | Battery boost regulator enable |
| 5  | `MPPT_DISABLE` | OUT | **Ag105 MPPT disable** (was `CHARGER_ENABLE`) |
| 6  | `CHARGER_STAT` | IN | Ag105 STAT (was `CHARGER_OK`) |
| ~~7~~ | ~~`ENC_ENABLE`~~ | — | *Deleted 2026-08-16 — optical sensors hardwired to power; pin undriven* |
| ~~8~~ | — | — | *Free — was `ENC_B` before the 2026-08-16 bodge* |
| 9  | `CBAL_DISABLE` | OUT | **Cell-balancer (BQ29200) disable** — new |
| 11 | `MOSI` | SPI | MDAC |
| 12 | `MISO` | SPI | MDAC |
| 13 | `SCK` | SPI | MDAC |
| 14 | `ENC_A` | IN (INT) | **Encoder A** — bodged from pin 2, 2026-08-16 |
| 15 | `ENC_B` | IN (INT) | **Encoder B** — bodged from pin 8, 2026-08-16 |
| 18 | `SDA` | I2C | Ag105 charger |
| 19 | `SCL` | I2C | Ag105 charger |
| 24 | `FC_VOLTAGE` | AIN | Fuel-cell voltage |
| 25 | `BT_VOLTAGE` | AIN | Battery voltage |
| 26 | `BUS_VOLTAGE` | AIN | VBUS voltage |
| 27 | `FC_BUS_ENABLE` | OUT | **FC → VBUS ideal-diode switch** — new |
| 28 | `BT_BUS_ENABLE` | OUT | **BT → VBUS ideal-diode switch** — new |
| 29 | `MOT_PWR_ENABLE` | OUT | **VBUS → VESC/motor switch** — new |
| 30 | `REGEN_ENABLE` | OUT | **Regen → battery charger switch** — new |
| 31 | `FC_CHARGE_ENABLE` | OUT | **VBUS(FC) → charger switch** — new |
| 32 | `BT_SEQUENCE_ENABLE` | OUT | **Battery pack sequencing switch** — new |
| 36 | `CS_MDAC_FC` | SPI CS | FC droop MDAC |
| 37 | `CS_MDAC_BT` | SPI CS | BT droop MDAC |
| 38 | `CHG_VOLTAGE` | AIN | Charger input voltage — new |
| 39 | `RGN_VOLTAGE` | AIN | Regen-node voltage (was `CHRG_CURRENT`) |
| 40 | `FC_CURRENT` | AIN | FC current (INA253) |
| 41 | `BT_CURRENT` | AIN | BT current (INA253) |

**Renames / removals to apply everywhere in the file:**
- `CHARGER_ENABLE` (pin 5) → `MPPT_DISABLE` (and invert its *meaning* — see §3).
- `CHARGER_OK` (pin 6) → `CHARGER_STAT`.
- `CHRG_CURRENT` (pin 39) is **gone**; pin 39 is now `RGN_VOLTAGE` (an *input voltage*, not a
  current). Remove `I_charge = analogRead(CHRG_CURRENT)*SCALE_I;`. There is no charge-current
  ADC channel. However, the Ag105 **does** expose measured charge current over I2C (register
  `0x06`, scale 0.011 A/count — confirmed in `Ag105_Table7_I2C_Parameters.json`). Keep the
  `I_charge` float variable and populate it by polling register `0x06` at 50 Hz; do not drop
  it from telemetry. See §3 for the I2C read protocol (status byte always prepended).
- Add the six new digital outputs (27–32), two new analog inputs (38, 39), and
  `CBAL_DISABLE` (9).

When you change the telemetry/command struct layout, bump a protocol version constant and
note it so the Raspberry Pi bridge can be updated in lockstep.

---

## 2. Add the power-path sequencing state machine (new, safety-critical)

The new enable pins drive RT1987 ideal-diode controllers and must be sequenced. Encode these
rules from the IO CSV `Notes` column and the project design notes — **do not deviate**:

- **`BT_SEQUENCE_ENABLE` (32):** must **initialize OFF**. Turn ON once the system is powered
  and stable. It does **not** need to be turned off again afterward.
- **`FC_CHARGE_ENABLE` (31)** routes VBUS (fuel cell) into the charger. **`BT_BUS_ENABLE`
  (28) and `REGEN_ENABLE` (30) MUST be OFF before `FC_CHARGE_ENABLE` is turned ON.** Enforce
  this in code with a guard, not just by convention — assert the two are low, drive them low
  if not, then enable.
- **`FC_BUS_ENABLE` (27) / `BT_BUS_ENABLE` (28):** gate each source's contribution to VBUS.
  These replace the implicit "both regulators always on" assumption.
- **`MOT_PWR_ENABLE` (29):** gates VBUS → V-MOT/VESC. **SUPERSEDED (Death 5, 2026-07-08, see
  `docs/boost-bringup-debug.md`):** the original rule "OFF in Init/Idle/Error, only ON in Run" is no
  longer followed. Closing this at full bus onto the discharged 470µF+VESC node hot-plugs and kills a
  boost, so the node is instead **pre-charged during the low-voltage bring-up and kept energized
  through Idle/Run** (torn down only in State 99). The motor is held stopped in Idle by
  `vesc.setCurrent(0)`, not by cutting `MOT_PWR`. Turning it ON is gated by `assertMotPwrEnable()` /
  `motPwrHotPlugUnsafe()` so a discharged-node full-bus hot-plug can never happen (it faults
  `ERR_MOT_HOTPLUG` instead). **Trade-off:** the VESC is powered in Idle (lost hardware motor
  isolation) — acceptable because the alternative destroys boosts.
- **`REGEN_ENABLE` (30):** gates regen energy to the charger. Mutually exclusive with
  `FC_CHARGE_ENABLE` (see above).

**Critical hazard to respect (from the design history):** a *disabled* TPS61288 boost has a
body-diode passthrough. A VESC regen event can back-feed through a disabled converter's
synchronous rectifier and destroy it. So enable/disable ordering of the boosts vs. the
bus/regen switches matters — when entering a state, bring switches up/down in an order that
never leaves a regen path pointed into a disabled boost. Add explicit comments at each
`digitalWrite` explaining the ordering rationale.

Define safe default pin states in `setup()`:
- All `*_BUS_ENABLE`, `MOT_PWR_ENABLE`, `REGEN_ENABLE`, `FC_CHARGE_ENABLE`,
  `BT_SEQUENCE_ENABLE` → **OFF (LOW)** at boot.
- `MPPT_DISABLE` and `CBAL_DISABLE` → choose the **fail-safe** level (see §3, §4).

Note: the hardware also adds 10 kΩ EN-to-GND bodge resistors so every switch defaults low if
the Teensy GPIO is high-Z during MCU reset/boot. Firmware should still drive deterministic
levels early in `setup()` and not rely on the resistors alone.

Fold these into the existing state machine:
- **State 0 (Init):** enable FC/BT boosts, bring up `BT_SEQUENCE_ENABLE`, init MDAC, init
  VESC. Leave motor/regen/charge paths OFF. **Ag105 charger config is NOT done here** — the
  charger is unpowered in Init (no charger power path is open), so it cannot ACK I2C. Config
  is deferred to `pollAg105()`, which lazily configures it once it is powered + settled (§3).
- **State 1 (Idle):** motor current 0, `MOT_PWR_ENABLE` OFF.
- **State 2 (Run):** `MOT_PWR_ENABLE` ON; run motor/power-balance/charging. Manage
  `REGEN_ENABLE` vs `FC_CHARGE_ENABLE` mutual exclusion here.
- **State 3 (Finish):** motor 0, disable charging/regen/motor paths, back to Idle.
- **State 99 (Error):** all path switches OFF in safe order; boosts may stay on or off per
  the back-feed rule. Stay latched.

---

## 3. Replace the BQ25690 charger code with Ag105 (Silvertel)

This is the biggest logic change. The firmware's entire `setChargerTargetCurrentA()` /
`REG_ICHG` / `CHARGER_ADDR 0x6A` path is for a part **not on the board**. Remove it.

The board uses the **Silvertel Ag105** MPPT battery-charger module. Reconcile against
`AG105_Silvertel.pdf` and the BOM (`CHG`). Key behavioral facts that change the firmware:

- **Control is via the `MPPT_DISABLE` GPIO (pin 5), not a current register.** Strategy:
  assert `MPPT_DISABLE` **active during active braking/regen** (so the slow MPPT loop
  doesn't fight the fast regen transient) and **release it during
  cruise/coast** so the Ag105 harvests. Implement this in `chargingControl()`. **Confirmed
  from PCB schematic: `MPPT_DISABLE` is active-LOW — pulling LOW inhibits the MPPT
  loop; pulling HIGH releases it.** **MECHANISM CORRECTED (2026-08-31, datasheet
  p.10): the Ag105's MPPT is an INPUT-VOLTAGE-THRESHOLD regulator, not perturb-and-observe
  (earlier "P&O" wording here and in two .ino comments was unsourced lore) — charging
  commences only when the input exceeds a threshold set by an MPPTS resistor or I2C reg
  0x02 (11-33 V, ~0.088 V/count; DEFAULT 18 V with MPPTS open). **R1 CLOSED AS MOOT
  (2026-09-01):** Table 7 encodes reg 0x02 values 0-250 as register mode and ≥251 as the
  MPPTS resistor, so a firmware write overrides any fitted resistor and the MPPTSEL header's
  population is documentation, not a design dependency. **fw v24 writes reg 0x02
  dynamically:** target = V_chg (pin 38) windowed minimum − 3.0 V, quantized DOWN, clamped to
  counts [15 = 12.320 V, 27 = 13.376 V], applied through a monotone-lower session ratchet
  (≤ 2 lowerings per session, 30 s apart, deadband 3 counts, ≤ 8 physical writes per boot).
  The two stale P&O .ino comments were corrected in fw v24. Ag105 EPROM write endurance is
  not in the datasheet — `TODO(verify: Silvertel)`; the structural lifetime bound is ~236
  writes.** **FC-path bootstrap:** in cruise with
  `charge_goal > 0`, `chargingControl()` opens `FC_CHARGE_ENABLE` on *intent* (not on
  readiness) to power and boot the charger — gating the path on `ag105IsReady()` would
  deadlock, since the charger can't become ready until it is powered. Only the MPPT *release*
  (`MPPT_DISABLE` HIGH) is gated on `ag105IsReady()`.
- **The Ag105 is slow.** It is the *secondary* harvester. The TL431/BSP170P braking chopper
  is the *primary* fast clamp and is **not** under firmware control. Do not write code that
  assumes the charger absorbs regen spikes.
- **I2C config is power-gated and lazy — NOT done in State 0.** When no external resistors
  are fitted the Ag105 defaults to **4.2 V / 1000 mA** (external-resistor-mode register value
  0x00 with no RVS/RCS resistors — confirmed in `Ag105_Table3_Charge_Voltage_Select.json` and
  `Ag105_Table4_Charge_Current_Select.json`), so firmware must write **reg 0x01 = 0x08**
  (2S / 8.4 V) and **reg 0x00 = 0x01** (2500 mA) or the pack is undercharged. **Critical
  hardware constraint:** the Ag105 only receives input power when a charger power path is
  routed to it — `FC_CHARGE_ENABLE` HIGH, or `REGEN_ENABLE`+`MOT_PWR_ENABLE` both HIGH
  (`chargerHasPower()`). In Init/Idle all are LOW, so the charger is **unpowered and cannot
  ACK I2C** — configuring it in State 0 can never succeed and must never fault. Instead,
  `pollAg105()` configures it **lazily**: the first time `chargerHasPower()` is true and the
  `AG105_SETTLE_MS` bring-up window has elapsed and the charger ACKs, it writes the two
  registers and sets `ag105Configured`. The flag re-arms on power loss; EPROM persistence
  makes the re-write idempotent. I2C address is `0x30`. The Ag105 is self-powered at 3.3 V
  internally and is logic-compatible with the Teensy.
- **Charge-current strategy:** the dominant harvest lever is running the Ag105 up to its
  **2.5 A max** rather than the default (0x00 = external resistor mode). This IS configurable:
  write `0x01` to register `0x00` at init to select the 2.5 A profile. Charge current is also
  **readable** at any time from register `0x06` (scale: 0.011 A/count), so `I_charge` can be
  kept in telemetry by polling this register at 50 Hz rather than being dropped entirely.
- **`CHARGER_STAT` (pin 6)** replaces `CHARGER_OK`. Polarity is confirmed from
  `Ag105_Table5_Status_Output.json`: steady **HIGH = Charging**, steady **LOW = Input Voltage
  Removed**, 50% duty 2 s period = Fully Charged, pulse trains = error states. A single
  `digitalRead()` cannot distinguish charging from an error-state pulse-high, so use the
  I2C GENSTAT field (Table 6) as the primary `chargerReady` source. CHARGER_STAT steady-LOW
  is useful as a fast "no input power" hardware guard.

Replace `maxChargeCurrentA`, `REG_ICHG`, `CHARGER_ADDR`, and `setChargerTargetCurrentA()`
with Ag105 equivalents. Keep `charge_goal` from the Pi as the high-level intent, but map it
onto the Ag105's actual capabilities (enable/disable + configured current ceiling), not a
fictional per-mA register.

---

## 4. Add cell-balancer (BQ29200) handling

New pin `CBAL_DISABLE` (9) controls the **BQ29200** cell OVP/balancer. Per the design:
- The BQ29200 is used for **OVP-only**; `CB_EN` is hardwired to GND in hardware.
- `CBAL_DISABLE` is a **real Teensy-driven control** (it is *not* grounded and does *not*
  conflict with the hardwired `CB_EN`).
- **Confirmed polarity (PCB schematic):** LOW = balancer/OVP active; HIGH = disabled.
  No external pull resistor on the CB-DISABLE net — wire goes directly to Teensy GPIO.
  Enable `INPUT_PULLUP` before switching to `OUTPUT` so the pin defaults HIGH (balancer
  disabled = safe) during any MCU reset/high-Z window; then drive LOW in `setup()`.
- There is no balancer current register to program — this is a single digital control line.

The balancer's `BAL-NOK` fault output is **intentionally unused** (terminates at an orphan
label). Do **not** add code expecting a BAL-NOK input — there is no pin for it.

---

## 5. Fix the analog scaling and current sense

- **Current sense is the INA253A1IPWR** (BOM line 14). The board was intended to use the A3
  variant (400 mV/A = 0.4 V/A), but the A1 was ordered by mistake (100 mV/A = 0.1 V/A). The
  board is already manufactured, so **`K_sns = 0.1 V/A`** is the correct value for the fitted
  parts. If the board is re-spun with INA253A3IPWR, update `K_sns` to `0.4 V/A`. Source:
  INA253A1IPWR.pdf Device Comparison Table. **These INA253s run in unipolar,
  0-referenced mode** (REF1 and REF2 both tied to GND), so zero current ≈ 0 V output and the
  existing `amps = adc_volts / gain` form is correct. They sense **only the forward
  current of each boost regulator** (FC and BT); regen and charging currents flow through a
  **separate power path** and are never seen by these sensors, so there is no negative
  current to account for here. Their purpose is twofold: they set the droop for each boost
  regulator in hardware, and their analog output is read by the Teensy so firmware knows each
  regulator's current draw and can adjust the droop gains to hit the commanded FC/BT current
  share.
- **Teensy 4.1 ADC is not 10-bit by default.** The code uses `ADC_MAX = 1023.0`. Decide the
  `analogReadResolution()` explicitly (e.g. 12-bit → 4095) and make `ADC_MAX` match. Don't
  leave the resolution implicit.
- `SCALE_V_FC` / `SCALE_V_BATT` / `SCALE_V_BUS` are placeholder dividers. Recompute each from
  the actual divider resistors on the schematic (`Vmax = Vref*(R1+R2)/R2`). Mark any you
  can't resolve as `// TODO(calibrate)`.
- Add scaling for the two new analog inputs: `CHG_VOLTAGE` (38) and `RGN_VOLTAGE` (39), again
  from their schematic dividers.

---

## 6. Update faults, telemetry, and commands

- **Faults:** the regen/back-feed and sequencing hazards are now the dangerous failure
  modes. Keep existing OC/UV/OV checks but re-derive limits against the board: VBUS nominal
  is **16.0 V** (`V_BUS_NOMINAL = 16.0f`; measured no-load regulation 15.9 V — the RD1 = 215k
  FB retune, 2026-07-11; the pre-retune 17.5 V figure is STALE); `LIMIT_V_BUS_MAX` derives as
  `V_BUS_NOMINAL + 1.5f` = 17.5 V (TPS61288 HW OVP triggers at 19V — confirmed).
  Battery is **2S**; verify
  `LIMIT_V_BATT_MIN`. **fw v30 limits (2026-09-16):** `LIMIT_V_BATT_MIN` 7.4 V (the 2026-07-10
  pack floor) and `LIMIT_V_BATT_MAX` 8.5 V (inside the 8.646 V ADC ceiling; a 9 V bench supply on
  BT now latches OV_BATT), both UV faults on the ARMED LEAKY-DWELL shape; `LIMIT_V_FC_MIN` 4.5 V
  with a 1000 ms dwell latch because the H-20 purges to ~1 V (duration discriminates, not
  threshold) — every figure `TODO(calibrate)` against the cell, `docs/fw30_fc_purge_uv.md` §7.
  Consider adding a fault for an illegal switch combination (e.g.
  `FC_CHARGE_ENABLE` high while `REGEN_ENABLE`/`BT_BUS_ENABLE` high).
- **Telemetry struct:** it currently sends `I_charge` (no longer measured) and omits the new
  rails (`CHG_VOLTAGE`, `RGN_VOLTAGE`) and the new switch states. Decide what the Pi needs,
  update the packet accordingly, **recompute the byte count and checksum span**, and
  bump the protocol version. Don't silently change the layout — the Pi bridge parses fixed
  offsets. *(Implemented: protocol **v4**, **58 bytes**, checksum over bytes 1–56. The packet
  carries `charger_status` (raw Ag105 Table 6 status byte at offset 51 — Pi decodes
  off/CC/CV/fault), `switch_state`, a 16-bit `fault_flags`, and the latched `error_code`/
  `error_source_state`. Full layout in PLAN.md §6b.)*
- **Commands:** the 22-byte command packet still works, but `droop_enable` is parsed and
  discarded. Either wire it up or note explicitly that it's reserved. If the Pi needs to
  command the new power paths/modes, that's a protocol extension — flag it rather than
  hand-wave it.

---

## 7. MDAC / droop — mostly keep, verify the part

The dual-MDAC droop output (SPI, `CS_MDAC_FC` / `CS_MDAC_BT`) is still valid. The part is the
**AD5443** (12-bit multiplying DAC). Verify against its datasheet:
- SPI mode, bit order, and word width (the code uses `SPI_MODE0`, MSB-first, `transfer16`).
- That `MDAC_res = 4095` (12-bit) is correct for the AD5443.
- The op-amp on the MDAC output is the **OPA197** (now powered from the 5 V rail per the
  hardware bodge — this doesn't change firmware, but the output ceiling is set by 5 V, so the
  droop-code mapping must not assume a 3.3 V output swing).

Leave the droop math (`k_eq`, `A_v`, `K_sns` chain in `powerBalance()`) structurally intact.
`K_sns = 0.1 V/A` is the correct value for the INA253A1 parts fitted on this board (see §5
for the variant mixup). If the board is re-spun with INA253A3, update `K_sns` to `0.4 V/A`.

---

## 8. Testing State (State 98)

Add a hardware exerciser state reachable from State 1 via USB Serial character `T`. Key
requirements:

- **Pi watchdog suspended:** reset `lastPiMsg = millis()` at entry and exit of `doState98()`
  so the watchdog timeout never fires while in test mode.
- **`detectFaults()` still runs** every main-loop tick; a fault trips State 99 as normal.
- **Individual control:** USB Serial commands toggle `FC_REG_ENABLE`, `BT_REG_ENABLE`, and
  each of the 6 RT1987 ideal-diode switches. `FC_CHARGE_ENABLE` **must** go through
  `assertFcChargeEnable()` — the safety guard is never bypassed, even in test mode.
- **Simulated drive cycle** (`D` command): pre-programmed `v_setpoint` profile (standstill →
  ramp-up → cruise → coast-down → regen hold → standstill). `motorControl()`,
  `powerBalance()`, and `chargingControl()` execute unmodified; the drive cycle only supplies
  `v_setpoint`. Requires `MOT_PWR_ENABLE` to be HIGH before starting.
- **Combined drive-cycle + power-share profile** (`Y [Vmax] [b]`, 2026-08-10): a 16-region, 40 s
  table that sweeps `v_setpoint` (normalised × an operator `Vmax`) and `power_share_setpoint`
  (absolute, clipped to `[b, 1−b]` *after* interpolation) together, so the two loops' cross-coupling
  is exercised in one run; same prerequisites and control-call set as `D`, logged to `YPnnnn.BLG`
  with the region index in both phase bytes (PLAN.md §9h).
- **Combined current + power-share profile** (`W [Imax] [b]`, 2026-08-10): the same 16-region table
  with the motor axis reinterpreted as commanded current (both profiles share one
  `advanceComboRegion()` walk, so their shapes cannot diverge), using `T`'s motor conventions — no
  velocity-chain calibration, `MOT_PWR_ENABLE` warn-only — so the share loop can be exercised on an
  encoder-less bench; logged to `WPnnnn.BLG` (PLAN.md §9i). **The VESC watch moved from `W` to `U`.**
- **Status dump** (`S` command): print all pin states and ADC readings to USB Serial.
- **SD-card bench logging:** `R`/`T`/`D`/`Y`/`W` runs are auto-logged at 1 kHz to the built-in micro-SD;
  the `K` command prints logging status. Logging is observability-only — it never faults the
  board, and the sampling path does no card I/O. Card I/O is confined to logDrainTick() in
  loop(), which skips a tick when the card reports busy and writes at most one 512 B chunk;
  SdFat's write()/truncate()/close() are themselves synchronous, so the close is held off until
  State 99 has reached its latched phase (state99Phase == 3) and can never lengthen a teardown
  dwell.
- **MPPT threshold** (`N` command, fw v24): prints the Ag105 reg-0x02 threshold status (current
  count, tracked V_chg window minimum, ratchet and write budgets), forces a threshold write, or
  restores the default.
- **Exit** (`Q` command): → State 1; `MOT_PWR_ENABLE` forced LOW on exit.

See PLAN.md §9 for the full command set and drive cycle phase table.

---

## 9. Unit tests

A host-native test suite lives in `test/` and can be compiled and run with `make` on any
machine with `g++` — no Teensy or Arduino IDE required.

- **Mock layer:** `mock_arduino.h`, `mock_wire.h`, `mock_spi.h`, `mock_vesc.h`, `mock_sd.h`
  stub out all Teensy-specific APIs. Wire mock includes an injectable byte queue for scripted
  I2C responses; SPI mock captures written words for assertion; the SD mock captures each
  file's written bytes in memory and can inject open/write failures and busy-tick stalls.
- **Coverage inventory:** see PLAN.md §§9–14 and the per-file headers in `test/`.
- Run before every flash: build and run all three targets from `test/`. Every target needs
  `-I../controller_design_MIMO` on the include path (the drive-controller replay vectors live
  there).
  - `run_tests` — production build, compiled with `-DBENCH_TEST=0 -DHIL_SIM=0` (3842 checks).
  - `run_tests_bench` — bench build, `-DBENCH_TEST=1 -DHIL_SIM=0` (175 checks).
  - `run_tests_hil` — HIL build, `-DHIL_SIM=1 -DUSE_ETHERNET=1` (4324 checks).

See PLAN.md §10 for the full directory layout and test category table.

**HIL build flag.** `HIL_SIM` (the repo carries the flags AS FLASHED on the testbench since 2026-09-16 - currently BENCH_TEST 0 / HIL_SIM 1 - so a flag change is a deliberate commit naming the mode being pushed; the pre-2026-09-16 convention of committing repo defaults 1 / 0 and flipping locally is retired) compiles the signal-level
hardware-in-the-loop path, in which a UDP **40-byte injection frame** overrides
`updateSensors()` and an **18-byte observation frame** streams switch/state/command mirrors
back at 1 kHz. It requires `USE_ETHERNET=1`. A bench flash requires committing `HIL_SIM` 0 / `BENCH_TEST` 1 first; a `HIL_SIM=1` build sits visibly in
the State-0 wait loop until a simulator streams to it. See `docs/HIL_MODE.md` for the frame
tables and test plan, and `docs/HIL_USER_MANUAL.md` for the operator procedure.

---

## What NOT to change

- The motor PI controller, power-share PI controller, and their `sampleTime` gating. *(Two
  behaviour-preserving exceptions were made in the review round, PLAN.md §11: the integrator
  state was hoisted to file scope for test resettability, and a clamp-based anti-windup bound
  was added to the motor PI. Two more user-approved exceptions in the audit round, PLAN.md §14:
  the power-share PI gained the same anti-windup clamp, and both PIs now always return a live
  output — the `sampleTime` gate applies to the integrator update only (the old 0.0f sentinel
  chopped the motor command / slammed the droop split on sub-sampleTime ticks). The gains are
  unchanged.)*
- The quadrature encoder ISRs and `updateWheelSpeed()`. *(A guarded buffer-reset hook was added
  to `updateWheelSpeed()` in §11; the velocity math is unchanged.)*
- The UDP framing approach (sync byte + XOR checksum), except for the struct-layout/length
  updates forced by the telemetry changes.
- The high-level 5-state machine *structure* (just add the new hardware sequencing inside it).

---

## Working method

1. Start with the pin map (§1) — it touches every other section.
2. Add the power-path switches and sequencing guards (§2) before charger work, since the
   sequencing rules constrain the charger path.
3. Replace the charger (§3), add the balancer (§4).
4. Fix analog/current (§5).
5. Reconcile faults/telemetry/commands (§6) and verify the MDAC part (§7).
6. For every register address, scale factor, or electrical limit, cite the datasheet/CSV you
   pulled it from in a comment. Where you cannot find a value, insert `// TODO(calibrate)` or
   `// TODO(verify: <file>)` rather than guessing.
7. Compile-check mentally for the renames — `CHARGER_ENABLE`, `CHARGER_OK`, `CHRG_CURRENT`,
   `REG_ICHG`, `CHARGER_ADDR`, `maxChargeCurrentA`, and `setChargerTargetCurrentA` all
   disappear or change; make sure no stale reference remains.

When done, produce a short changelog at the top of the `.ino` summarizing what moved from the
old board model to the 20260622 board, so the next reader sees the hardware delta at a glance.

---

## Planning: the work queue (work-queue kit, since 2026-11-23)

**Outstanding work lives in `docs/WORK_QUEUE.md`**: one self-contained `WQ-NNN` item per unit of
work, written so an execution agent can act on the item text alone. Finished work lives in
`docs/WORK_COMPLETED.md`. Add items with the `work-queue-add` skill; run rounds with
`work-queue-run`; size-L code items run through `orchestrated-feature` (repo specifics in its
`PROJECT.md`); models per `.claude/skills/work-queue-run/MODELS.md`. Never mark an item done in
the queue — `work-queue-run` archives it. Queue edits are their own `queue:` commits.

- **Registers.** `docs/DECISIONS.md` (`D-`), `docs/OPEN_QUESTIONS.md` (`Q-`), `docs/IDEAS.md`
  (`I-`), `docs/ADJUDICATIONS.md`. The `D-` numbering is shared with
  `hardware/charger_evm_r8/LAYOUT_DECISIONS.md` (operator ruling 2026-11-23). A `blocked:user`
  item names its `Q-`; an answer becomes a `D-` row; an idea becomes work only through a decision.
  Execution agents log their own choices as `Claude (proposed)` rows.
- **Numbers and names.** Take every `WQ-`/`D-`/`Q-`/`I-` number from
  `.venv_hil/Scripts/python.exe scripts/wq.py next` (it scans every branch; bare `python` is the
  Windows Store stub); run `wq.py check` before every `queue:` commit. Every item has a 1–5 word
  Title-Case name; in chat and reports always write ID and name together ("Q-15 Fuel Cell Voltage").
- **Owner.** "The operator" and the kit's "owner" are Ricky. Content he must approve waits at
  `blocked:owner-review` and is settled with `owner-review`. A marginal judgment inside delegated
  authority may be settled with `adjudication` (it replaced the overnight decision pairs,
  2026-11-23); the result is a `Claude (adjudicated)` row he ratifies later.
- **Env.** Items carry `Env: any | bench | hil-rig | pi` — the vehicle Teensy/H-20/scope, the HIL
  Teensy + simulator host, and the Raspberry Pi are owner-machine environments.
- **Ownership.** The `.ino` and `test/` are one integration unit. Firmware items may be implemented
  in parallel worktrees when they touch disjoint state (not merely disjoint functions: two items that
  both touch the selector, the share setpoint or the charge path are coupled). Integration is serial:
  one merge, one `FW_VERSION` bump, one ledger row, all four test targets and one self-review on the
  combined diff before any flash. Parallel branches do not bump `FW_VERSION` themselves. Agent-editable hub files (append-only, one block per item):
  `README.md`, `PLAN.md`, `docs/firmware-versions.md`, `OVERNIGHT_LOG.md`, the registers.
  `CLAUDE.md` is not one: the orchestration session edits it (D-137 CLAUDE.md Edit Authority, which superseded
  D-100); execution agents propose its text in their report.
- **Legacy queue.** The pre-2026-11-23 queue is frozen at
  `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`; a citation like "WORK_QUEUE 0f-15" refers to it,
  and `docs/WORK_QUEUE_CROSSWALK.md` maps each legacy anchor to its new ID.

---

## Standard practice: post-implementation self-review

**After completing any feature or change to the firmware, perform a self-review before
considering the work done — do not wait to be asked.** Treat this as a required final step of
every implementation task, the same way the test suite is.

1. **Re-read the diff** you just wrote, looking specifically for:
   - **Correctness bugs** — off-by-one, inverted polarity, wrong register/scale, missing
     `vesc.setCurrent(0)` flushes, stale references after a rename.
   - **Architectural issues** — asymmetric paths (e.g. a stop path that cleans up state but a
     natural-completion path that doesn't), state that isn't reset on exit/fault, switch-sequencing
     or back-feed hazards (§2), blocking calls that stall `detectFaults()`.
   - **Safety** — any new code path that could leave the motor running, a boost back-fed, a switch
     combination illegal, or the bus hot-plugged (see the bench-bring-up addenda).
2. **Report findings** to the user grouped by severity (correctness/safety first, then
   architecture, then doc/polish), each with a concrete recommended fix — even the minor ones.
3. **Apply the fixes** (with the user's go-ahead), and for every behavioural fix add or extend a
   host-native test that would have caught it.
4. **Re-run both builds** (`-DBENCH_TEST=0` and `=1`) and confirm all tests pass before closing out.

This was added after a feature round where the review caught a real asymmetry (a profile's natural
completion left the motor running while its stop path zeroed it) plus several minor issues — none
of which the happy-path tests flagged. The review is cheap and catches exactly this class of bug.

---

## Archived session history (2026-06-23 through 2026-09-01, fw v2–v25 bring-up and flash era)

The superseded status addenda from that period were moved verbatim to
`docs/claude-md-archive.md` to keep this file under the memory-size limit. Twelve ranges are
archived. The twelfth (rotated 2026-11-30) holds the 2026-09-04 campaign G/G2/H addendum (fw v27 rev 2), the 2026-09-08 fw v28 source-selector addendum (revs 1-6), the 2026-09-08/09 campaign I addendum and the 2026-09-09 H-20 map phase-A addendum, superseded by the phase-B / campaign II addendum and fw v29-v37; their load-bearing facts survive in `docs/firmware-versions.md` rows 27-28, `docs/fw28_source_selector.md`, `docs/HIL_PLANT.md`, `docs/modeling/h20_hydrogen_map_20260908.md` and `docs/HANDOFF_H2_MAP_20260909.md`. The eleventh (rotated 2026-09-09, evening) holds the 2026-09-03b and 2026-09-03c daytime addenda (physics review run 002, the governor split law, sdp_policy_v5; then sdp_policy_v6, N8, Step 0, the 4x droop loss, the I_AUX_A 0.09 A era, fw v27 rev 2), superseded by the 2026-09-04 and 2026-09-08 addenda; their load-bearing facts survive in `docs/modeling/governor_split_law_20260903.md`, `docs/modeling/sdp_alpha_resolve_20260903.md`, `docs/firmware-versions.md` row 27, `docs/HIL_PLANT.md` and WORK_QUEUE.md. The tenth (rotated 2026-09-09) holds the 2026-09-03 overnight addendum (fw v26 on the board: campaigns D, E and F, the bleed-era baseline, the loss-map bound, the MPC 0/1 enumeration, the clamp's step-transient limit), superseded by the 2026-09-03b/c and 2026-09-04 addenda; its load-bearing facts survive in `docs/HIL_PLANT.md`, `docs/fw26_current_ceiling_governor.md`, `docs/modeling/` and the campaign ledgers. The ninth (rotated 2026-09-08) holds the 2026-09-02b fw v26 current-ceiling governor addendum, superseded by the 2026-09-03 addendum's board calibration; its load-bearing facts survive in `docs/fw26_current_ceiling_governor.md` and `docs/firmware-versions.md` row 26. The eighth (rotated 2026-09-04) holds the 2026-09-02c DP-bound addendum (per-node bleed, loss map, droop-mode bus law, ftp75c + regen term, grid widening, mpc-sto default), superseded by the 2026-09-03 addenda; its load-bearing facts survive in `docs/HIL_PLANT.md`, `docs/modeling/` and WORK_QUEUE.md. The seventh (rotated 2026-09-03) holds the 2026-09-02 overnight addendum (Ag105 eta 0.88 in
both engines, the eta-era DP/SDP and sdp_policy_v4, the governor-aware MPC, campaigns B and C, the
HIL_PLANT.md adversarial review run 001), superseded by the 2026-09-03 addendum; its load-bearing
facts survive in `docs/HIL_PLANT.md` section 4.6, `docs/reviews/hil-plant/`, `docs/modeling/`,
`WORK_QUEUE.md` and the campaign ledgers. The sixth (rotated 2026-09-02c) holds the 2026-08-16c and 2026-08-25 addenda (fw v14 K_F force-axis correction; fw v18 90-slot wheel and general-Hanus anti-windup), superseded by fw v25 and preserved in `docs/firmware-versions.md`. The fifth (rotated 2026-09-02b) holds the 2026-09-01e–f addenda: the
EMS test-program round (campaign 151156 as the first fw v25 campaign; tools/governor_model.py and
tools/ems_walk.py; the ΔSoC-matched DP post-pass and tools/dp_db/; the α-sweep; the converter-
asymmetry fit and its plant injection; FTP-75 preload removal; the Pi-bridge v4 audit) and the
power-balance figure / refined α-sweep round. Their load-bearing facts survive in
`docs/HIL_USER_MANUAL.md` §3.2.5, `docs/modeling/`, `docs/PI_BRIDGE_V4_AUDIT_20260901.md`,
`WORK_QUEUE.md` and the 151156 ledger. The fourth (rotated 2026-09-02) holds the 2026-09-01a–d addenda, that is the fw v24
dynamic Ag105 MPPT-threshold round, the overnight campaigns 1–4 that produced sdp_policy_v3 and
the charge-economics finding, the fw v24 flash with campaign 080905 and the `applyShareRatio()`
guard gap, and the fw v25 round that closed it (share-cut load guard and survivor blanking, the
18 B observation frame, the regen-fidelity plant model, the DP, droop and figure extensions).
Its load-bearing facts survive in `docs/firmware-versions.md`, `docs/HIL_PLANT.md`,
`WORK_QUEUE.md` and the campaign ledgers under `HIL Results/`. Read it before revisiting fw v24
or fw v25 design intent, the guard-gap incident, or the origin of the regen model. The third
range (rotated 2026-09-01e) holds the 2026-08-31b–i addenda: overnight campaigns
1–4, Rounds A/B/C, the TPM toolchain, sdp-v1, campaign 191509 and its suite evaluation, and the
sdp_policy_v2 fix round; their load-bearing facts survive in WORK_QUEUE.md, docs/HIL_*.md and
the campaign ledgers. The first (2026-06-23 through fw v7, 2026-08-13) covers early bring-up, the
boost-death investigations, the share-controller design round, and fw v2–v7. The second
(rotated 2026-09-01) covers the encoder/BLG era and the HIL tooling bring-up: fw v8–v17 and
fw v20 (encoder pin move, `'K'` manual logging, the Youla-H drive controller, BLG v5–v7, the
edge-period estimator, the K_F force-axis correction, the dpos/fractional-pitch ledger, the
log rounds ML0146–ML0180), and the HIL rounds fw v21–v23 with their tooling follow-ups
(2026-08-27 through 2026-08-31). Every load-bearing fact from the first two ranges survives in
`docs/firmware-versions.md`, PLAN.md, the HIL docs (`docs/HIL_MODE.md`,
`docs/HIL_PLANT.md`, `docs/HIL_USER_MANUAL.md`, `docs/HIL_REPLAY_LOGS.md`), or a retained
hardware bodge record below. Read the archive before revisiting bring-up failures, pre-v18
encoder/velocity history, or the origin of an HIL tool.

The three hardware bodge records below are **never rotated** — the board does not match the
2026-06-22 schematic, and any rework must preserve or knowingly revert each one.

### Hardware bodge record (2026-07-10): BT compensator R_C 27.4k → 61.2k

`RC-BT` (TPS61288 COMP network, battery boost) was changed post-manufacturing from the
schematic's 27.4 kΩ to **61.2 kΩ to match the FC channel** — the schematic (2026-06-22) still
shows 27.4 k. Effect: both boost voltage loops now cross at ~4–19 kHz (symmetric lags, the
assumption behind the shared τ_r in the share-loop plant; analysis in
`controller_design/system_model.md` §6e, from TPS61288 DS §9.2.2.5). Margins (with the
2026-07-10 system decision to keep the battery at **7.4–8.4 V**): the DS f_c ≤ f_RHPZ/5
guideline holds for BT per-channel currents up to 4.0 A at worst-case cap derating (5.3 A
counting the bodge caps) — ≥ 30 % margin over the vehicle's ≤ ~3 A/channel; the deep-discharge
caution is retired by the operating floor (confirmation ringing check: bench manual CAL-3
step 5 at 7.4 V). Enforce the floor eventually via LIMIT_V_BATT_MIN. Any future BT boost
rework must keep this resistor value (or revert knowingly).


### Hardware bodge record (2026-08-16): encoder rerouted to pins 14/15, ENC_ENABLE deleted

Post-manufacturing rework, recorded here alongside the RC-BT compensator bodge because it is the
same class of change — the board no longer matches the 2026-06-22 schematic and any future rework
must preserve it or revert it knowingly.

- `ENC_A` moved from Teensy **pin 2 → pin 14**; `ENC_B` from **pin 8 → pin 15**.
- The two OPB829DZ optical sensors are **hardwired to power**. The `ENC_ENABLE` net (pin 7) no
  longer exists; pin 7 is left **undriven** by firmware. Consequence: the encoder is live from
  power-on, not from State 0.
- `references/Scale Car Teensy IO - IO.csv` was amended in lockstep (rows moved to 14/15; the pin 7
  row is kept and marked "No longer in use"). **The CSV remains authoritative** — this bodge does
  not create a firmware/CSV divergence, unlike a bodge left unrecorded.
- Firmware tests pin `ENC_A == 14` / `ENC_B == 15` literally and assert `ENC_ENABLE` is undefined.
  That assertion is load-bearing: the rest of the suite drives the ISRs through the same macros, so
  a wrong pin number is self-consistent everywhere else and no other test would fail.
- Any board re-spin that restores the original routing must revert firmware, CSV, and those tests
  together.

---

### Hardware bodge record (2026-08-16): encoder pull-ups 4.7 kΩ → 2.2 kΩ

The two OPB829DZ phototransistor pull-ups (BOM line 73, 4.7 kΩ as designed) were changed to
**2.2 kΩ** in a bodge round. Recorded alongside the pins-14/15 reroute because any future
encoder-front-end analysis or rework must use the fitted value. Consequence: the RC rising
edge is ~2× faster than the design value, but the front end remains a bare phototransistor
with no hysteresis — the ML0140–145 edge-corruption findings (missed AND spurious A-edges;
see the fw v12 analysis) were taken WITH the 2.2 kΩ fitted, so the faster pull-up is already
known to be insufficient on its own. A Schmitt buffer/comparator remains the root fix; the
stronger pull-up mainly shifts suspicion toward the phototransistor's own slow fall time and
threshold-region noise rather than the RC rise.

### Hardware record (confirmed by the operator 2026-11-04): 74HC14 Schmitt buffer IS fitted

The 74HC14 Schmitt-trigger buffer on the OPB829DZ encoder outputs, described above and throughout
the fw v12-v17 `.ino` comments as "planned" / "pending" / "the root fix", **is fitted**. The fit date
is not recorded; `test/CLAUDE.md` (2026-08-25, fw v18 round) already credits "Schmitt + 90-slot
wheel" with the >1000x cut in spurious drops, so it was in place by then. The `.ino` comments
from fw v12-v17 that call it pending are historical and were not rewritten. Consequence for
encoder analysis: edge chatter is no longer the leading suspect; the once-per-rev speed ripple
in the 2026-09/10 Pi bags is a different mechanism (`docs/fw37_planning_2026-11-04.md` section 6).

---

**Campaign records:** the per-campaign HIL ledgers (`HIL_FINDINGS.md`, `HIL_SUMMARY.md`,
report folders) live under the gitignored `HIL Results/` directory and are local-only. The
campaign addenda below are therefore the **only committed record** of what each campaign
found — do not delete one on the assumption that the report folder still holds it.

---

## Status & session addendum (2026-09-09, phase B of the H-20 hydrogen map: levers, alpha, the walk's real share controller, the suite on Run-window hydrogen; campaign II = the first H-20 campaign and the first board measurement of the H-20 levers)

Continuation of the 2026-09-08/09 overnight session on the trigger from the H2 session (phase A, `cecfc20`, main
fast-forwarded). Commits `354da3d` (A: levers / alpha / v7 / charge admission - REJECTED in part on review), `65978bf`
(C: the 0f-1 mechanism corrected), `849ff13` (E: the real Youla share controller in the walk), `e42577b` (D: the
campaign-I suite items), `b77d4b9` / `f6c52a6` / `9ff4a9e` (C-prime: the joint-walk re-pins, the MPC HOLD mechanism
refuted, the 23-leg re-walk), `8aeafb4` (A-prime: the lens-1 fixes, bands on Run-window deltas, the saturation
refusal), `d753237` (D-8: the lens-2 items + D-9), `db9b146` (close). A host REBOOT at 03:18 killed one agent pair
(five hours lost; resumed at 08:25). Decisions D-3..D-9 in OVERNIGHT_LOG.md with reversal paths. Campaign II
`hil_report_20260909_095715` from `DC-Balancer-II` at `db9b146` (69/75, 1012 checks, wall 1:42:29).

- **The operating point and the levers.** The rig's Run-window median stack power is **14.644 W** (`p_fc_w` /
  ETA_BOOST on campaign I's ems-sdp; campaign II's charge leg measures 14.635 W, -0.06 %), NOT the 3.2 W design
  estimate and NOT agent A's 13.37 W (a map inversion of a rate column recorded under the retired law - 36 % of
  its ticks sit below A0; rejected). `H2_BASIS_REF_P_STACK_W` / `ALPHA_MISMATCH_REF_P_STACK_W` 14.6440; A0 is
  26 % of the rate there (not 63 %). **THE BOARD'S H-20 LEVERS (campaign II, Run-window): L_share 0.5656 / L_chg
  0.3845 SoC/g**, the corrected walk within +0.3 % / +2.7 %; **ratio 0.680, not the charger round trip 0.801** -
  under a convex map the two levers are no longer related by eta, so every alpha construction that used the eta
  identity is on the retired axis. `EMS_EQ_H2_LAMBDA_SOC_PER_G` shipped PROVISIONAL at 0.4673 (the walked
  cal-charge lever) with the frontier's lambda band [0.39, 0.59]; the board's cal-charge lever gives 0.4799
  (+2.7 %, in band; the share construction 0.706 is out of band). The handoff's "roughly 0.57" was the walked
  cal-greedy pair; agent A's "0.423" rested on the wrong operating point AND on a substituted cal leg (the ems-sdp
  v6 walk in the cal row) - both caught by review. L_share carries +/-2 % from the 1e-5 SoC quantization.
- **Alpha and the SDP.** alpha re-derived at the 14.644 W marginal (`--alpha-mode lever-h20`, D16): 0.134110 ->
  0.142475. **The re-solved `sdp_policy_v7` does NOT certify** (alpha 6.7 % above the walked admission window
  [0.0882, 0.1335]; under a convex map the D12 window is necessary but no longer sufficient; 140 charge cells over
  47 SoC rows, bins 0-2, all below target) and `hil_plant_sim` refuses to bind it - **D-9: the frontier SDP is
  `sdp_policy_v6`** (certified, binds, 0 charge cells; campaign II played it, sidecar sha a7fd8893). v7 registered
  frontier-ineligible as the record; the alpha-basis ruling is WORK_QUEUE 0g-1. On the h20 walks v7 beats v6 by
  9-16 % eq-H2 on ems-sdp, loop-mode insensitive. The h20 alpha sweep `sweep_20260909_h20`, picks greedy 2 / cal
  6 / charge 14. The "1010 SDP cells refuse charge" premise was the SPLIT arm; on the charge arm P_MAX adds zero
  refusals (the refusal is physical: single-source windows).
- **The walk (tools/governor_model.py, tools/ems_walk.py).** The "ems_walk delivers 0 at a 0.15 floor" defect
  was MIS-DIAGNOSED in campaign I: the 0.15 reference is INFEASIBLE under the asymmetric split law (minimum
  deliverable 0.1715 at 1.41 A; the board delivers 0.1727 = the law to 0.6 %), the real Youla share controller
  parks at the floor with a +0.024 standing error and cuts on 0.4 % of ticks, the walk's one-tick surrogate cut on
  100 %. `_youla_step()` now ports share_controller.h (three DF2T biquads, integrator, back-calculation anti-
  windup, the prefilter; coefficients read from the generated header; `closed_loop="controller"` default,
  surrogate kept) - harness-equivalent (27 cases code delta 0 + a closed-loop case tick-for-tick) - BUT the walk
  still cuts ~75x more often than the board on low-rail legs (greedy ~61 Hz vs 0.8 Hz) and the ems-sdp in-band
  gap moved +30 % -> -14.6 %: **every hydrogen band is PROVISIONAL (D-6) and campaign II is the calibration
  source** (board vs corrected walk: ems-sdp -3.2 %, dp-replay -5.1 %, soc-band -4.4 %, cal +1 %). Hypothesis
  for the 75x (WORK_QUEUE 0f-15): the firmware reseeds the controller on the re-close edge. The MPC HOLD fix
  was REFUTED by measurement (re_arm_ok fires 0 of 188; an in-band hold made ftp75c-mpc worse): the release
  preview's own stage-0 total (0.24-0.32 A) exceeds the gate while the plant's is 0.09 A - a TOOLING gap in the
  single-source demand preview (0f-2 re-pointed). The walk's hydrogen is blind to cuts by construction.
- **The suite (tools/run_hil_suite.py).** Every hydrogen band is a RUN-WINDOW DELTA (`delta_min/max` +
  `sample_state_in (2,)`; the plant bills A0 from State 0 so whole-run and Run-window differ by A0 x t_entry);
  the frontier scores `h2_run_g`; `h2_saturated_ticks` + a refusal on hydrogen-scored legs (P_MAX 23.416 W
  stack; charge-cruise's 1.40 A latch sits at 92.8 % of P_MAX because the bus sags - saturation is on stack
  power, not the 1.247 A bus equivalence); `max_tick_overrun_ms` with a 250 ms tripwire (a host stall = SIM
  ARTEFACT by definition); `charge_edges_safe` scores F1's conduction gate (fails campaign H's fw v27 socband,
  passes every fw v28 window); `bt_bus_restored` event-shaped (both b00 shapes pass on the board); the joint
  bound re-keyed to the 1.3345 A structural bound with `joint_peak_held_down` on the settled span only (the
  three readings 1.3243 / 1.2699 / 1.2835 A); sdp-cross windows (5, 33) / (34, 190); the interior check retired;
  per-scenario and replay cut censuses (preceding-row / own-row labelled); `exclude_hold_ms` 330 ms on the MPC
  prediction; the walk pins 1.3185 / 1.3237 A. Suites at close: stdlib 2476 / 96 / 1 xfail; numpy 3245 / 18 / 2
  xfail. Campaign-II findings queued: the dp-replay floor is the retired table's rail (the H-20 table commands
  0.625 in the drain and opens a 2.5 s charge window); plumbing-only hydrogen floors score nothing; the
  saturation peak prints bus watts under a stack label; ems-sdp's stack peak is 93 % of P_MAX.
- **Campaign II (H-20, fw v28 rev 6, v6 frontier):** suite 69/75 (48 scenario legs
  + `drive` SKIP; replays 27/27), wall 1:42:29, **zero board defects**, no host stall under the two-agent cap
  (worst tick gap 20.5 ms). (1) **THE BOARD'S H-20 LEVERS** L_share 0.5656 / L_chg 0.3845 SoC/g, ratio 0.680 (the eta identity
  retired); lambda 0.4799 in band; the charge leg's stack median 14.635 W = the reference. (2) **EVERY PLAN INVERTED POLARITY
  under the convex map** - the MPC on all three cycles (ems-ftp75-mpc 0.85 modal, FC coulombs +86 %; ftp75c-mpc no 0.15 rung;
  ems-mpc / -det / -single floors 0.325 / 0.4125; ems-mpc-cross 0.15 -> 0.85 held 119 s with NO arm standing) AND the
  regenerated DP tables (ems-ftp75-dp floor 0.5375 / modal 0.85 / zero charge stages) - the map's economics, not an MPC
  defect; the delivery-table HOLD gap is now on FC-selected arms (four FAILs, all pre-classified; the fix must be source-
  aware). The FIRST FC-only arms at Run entry (mpc-det / -single), FC-only re-arms on all three 61 s legs at the same instants
  campaign I re-armed battery-only, the FIRST exact-1.0 commits (4 FC-only latch cuts 0.115-0.428 A). The eq-H2 tie BROKEN:
  det 0.014790 < single 0.014807 < mpc 0.014962 (1.16 %; I 0.13 %). (3) **F1 clean a second campaign on every trigger, zero
  UV_BUS**: charge-to-full (window +39.6 ms = two periods, V_bus min 15.7342 V bit-identical), the compressed-cycle releases
  from both arm states (battery-only: re-close 0.95-1.0 ms; FC-selected on ftp75c-sdp / -mpc x2: REGEN drops and FC_CHARGE
  opens on the SAME tick, 0 source-less ticks). (4) **The chatter confirmed**: ems-ftp75-sdp 78 FC_BUS falls IDENTICAL to
  campaign I, same class on every axis - the firmware ruling stands; its DP control case lost its stimulus. (5) Calibration:
  board 1-5 % under the corrected walk on the cruise / FTP-75 legs and 17-21 % under on the 61 s MPC family (admitted by the
  -25 % arm); A0 is 33-88 % of the Run-window hydrogen (66 % ftp75-sdp, 74-88 % ftp75c) - the bands discriminate on the
  remainder; stack medians 14.6 W (cruise charge) / 8-10 W (61 s MPC) / 2-5 W (FTP-75) / 1-2 W (ftp75c): a per-leg H2 basis
  is the design question. (6) Frontiers: ftp75c reads 0.9693 vs BOUND (the in-band DP has no selector - re-solve the matched
  DP under the selector first); cycle61-mpc / ftp75-mpc / ftp75c-mpc UNVERIFIED (the HOLD gap). (7) Anchors: the joint bound's
  FOURTH reading 1.2772 A (population 1.2887 +/- 5.4 %); clamp-sweep the first leg above the H-20 knee (63 saturated ticks,
  unscored); ems-mpc-cross complete for the first time; the Gfc bridge reproduces campaign I to 10-600 ppm on every
  unchanged-plan leg (the plant unchanged); the sdp-v6 legs' SoC-threshold events carry 1-3 s of cross-campaign phase.
  Replay half 27/27 substantive, census identical to H and I - and campaign I's "five MDAC-saturated entries FELL as the crossover predicts" was a METRIC MISMATCH (FC-only fractions against H's total tag; like-for-like 3-10 pp on four entries, nothing on YP0152): corrected here. The selector still has zero replay coverage. Tool pass: 74 runs, 0 errors; the H-20 matched-DP re-solve done for all 26 EMS rows (MPC legs +0.2..1.2 % above their bounds, the SDP v6 / socband legs +2.4..7.5 %, dp-replay legs +0.2..0.8 % = the plant vs the stage cost); the report-stage eq-H2 at lambda 0.4673 spreads the 61 s strategies 15 % (mpc-single 0.9466 .. sdp-v6 1.0949 vs soc-band; I within 0.47 %) - the convex map discriminates strategies, and the v6 SDP's FC-only clamp is the expensive one at this lambda. Ledgers local under `HIL Results/`. Budget 2 of 5.

## Status & session addendum (2026-09-16, daytime: fw v29 - the FC minority chatter fix, built for the REAL TESTBENCH; git tree consolidated to a single main)

Operator-present round before a trip. Git: one `main` locally and on origin, one worktree, the PSCAD models and the operator's
papers now committed, the `.ino` committed AS FLASHED (BENCH_TEST 0 / HIL_SIM 0 from this commit - a real-testbench build; the
HIL_SIM 1 line of the campaign era is gone from the tree). EMS rework and the HIL suite are HELD until the operator returns; no
campaign III. **fw v29 (`teensy_controller.ino`, ledger row 29, PENDING FLASH):** the Youla share controller's AUTHORITY SPAN
FOLLOWS THE COMMAND - an in-band command (inclusive rails) bounds the output to `[DROOP_R_MIN, DROOP_R_MAX]` with the existing
back-calculation anti-windup at the rail; a deferred cut keeps `[0, 1]` bit-identically. Closes WORK_QUEUE 0h-2 / 0f-9: a sustained
0.15 command against the split law's ~0.17 minimum wound the output below the band under the fw v3-v28 `[0, 1]` span and
`applyShareRatio()`'s r-based branch cut FC at ~0.8 Hz (71-78 falls / 90 s on campaigns I and II). The r-based cut is now reachable
from the controller path only through an out-of-band command, which the latch owns and freezes first; the fw v25 refused-cut slew
clamp and the fw v26 LOW-3 regime become backstops (the clamped regime parks ON the rail with zero refusals - re-adjudicated in the
tests). No layout, frame or constant change; controller equations untouched; signature `youlaController_Power(sp, alpha, rmin,
rmax)`. Tests 4517 / 175 / 4824, harness 51, 0 firmware warnings. Board validation = the next campaign's `ems-ftp75-sdp` (expect 0
r-based FC_BUS falls); the tools mirror of the span (governor_model) is queued behind the hold. Still open for the operator: the
FC-only re-arm persisting to Run exit; hold vs return-to-battery on re-entry; the two-period F1 window-open note (0h-21).
**fw v30 (same day, supersedes v29 before any flash; ledger row 30, `docs/fw30_fc_purge_uv.md`, WORK_QUEUE 0i):** the H-20 ran
on the bench for the first time on 2026-09-15 and purges to ~1 V; the fw v6 UV_FC tuning (20 ms / 6.0 V, set on bench-supply
collapses) latches on one purge. DESIGN RULE: duration discriminates, not threshold. On the brief's WORKING FIGURES (all
`TODO(calibrate)` against the bench 'K' log = the gate, 0i-1): `LIMIT_V_FC_MIN` 4.5 V, `UV_FC_DWELL_LATCH_MS` 1000 ms, the bus
rail's 0.05 leak and 5 ms cap reused (break-even purge interval 4.2 s; a faster measured interval splits the leak out), arm 7.0 V
(C1 margin a static_assert). RULINGS RECORDED: a SHARE-LOOP cut HOLDS the dwell so a depleted stack ratchets to ERR_UV_FC across
cut/re-entry cycles (no second detector; every other disarm dumps); an FC-ONLY LOCKOUT 30 s after a purge-class dip refuses an
FC selection (plus a V_fc escape beside the raw-current escape); until measured the Pi keeps the command inside (0.15, 0.85).
Battery: `LIMIT_V_BATT_MAX` 8.5 V (OV_BATT was dead at 10.0 V; a 9 V bench supply now latches), `LIMIT_V_BATT_MIN` 7.4 V on the
armed dwell shape (arm 7.8 V) - a drained HIL pack now latches UV_BATT (0i-3 before campaign III). Tests 4563 / 210 / 4870 / 51.

## Status & session addendum (2026-11-04: the PhD student's fw v31-v36 line, Pi software and rosbags imported into main)

Imported from `phd/siddhesh-2026-11-03` (`64fb553`, left untouched) into the repo's own layout; path map in
`docs/phd_handoff_2026-11-03.md`. **The tree tip `.ino` is the student's fw v36 = NOT FLASHED; the board runs fw v35**
(student README) - an exception to the "committed AS FLASHED" rule, recorded here. One commit per version on
`teensy_controller/teensy_controller.ino`, authored by the student (v30 student build, v31 revs a/b/c, v35, v36;
v32-v34 were never committed separately - folded into v35); ledger rows 31-36. All six use `FC_CHARGE_ALLOWED 0`
(the FC never charges the pack). **The test suite was NOT updated by the student:** v35/v36 fail 10 checks in
`run_tests` and `run_tests_hil` (9 FC-charge-path tests + the `FW_VERSION == 30` pin), bench/encoder targets pass;
v31 rev c additionally fails a real hot-plug-guard check (fixed in v35). No tests cover the v32a/v33b charge-window
limits or v36's regen arming with charge_goal 0. Wire protocol unchanged (v4 / 58 B). New locations:
`references/EMS/Pi_2026-11-03/` (Pi ROS 2 nodes; bridge 2026-10-31A = EKF SoC), `tools/rosbag_analysis/` (the
student's bag scripts; need `mcap_ros2`), `logs/rosbags/` (22 Pi bags 2026-09-07..10-30 - **fw version not in the
telemetry**, see its README), `firmware_archive/` (pre-board sketches, fw v19), `docs/operations/`, new drive cycles in
`references/drive_cycles/`. Student open items: regen returns no charge current; the FC was not delivering power on
2026-11-03 (undiagnosed); SoC R0/OCV uncalibrated.

## Status & session addendum (2026-11-04, later: fw v36 review, rosbag analysis, fw v37 built - PENDING FLASH)

Records: `docs/reviews/fw36_regen_2026-11-04/README.md` (six-agent review of fw v36 + all 22 Pi bags; ranked regen
causes), `docs/fw37_planning_2026-11-04.md` (rulings R1-R4, the regen interlock design for v38, telemetry v5 and log
pairing, the encoder/current-noise analysis, the v37 scope), WORK_QUEUE 0j / 0k. New skill `rosbag-agent-analysis`
(+ `tools/rosbag_analysis/scout_bags.py`); `tools/rail_spectral/` merged.

- **Regen returns no charge current** because several independent links fail: the UDDS decels never brake (gentler than
  coast-down); where real regen exists (RegenTest_v2) fw <= v35 kept REGEN closed (charge_goal gate); REGEN never stays up
  the 500 ms Ag105 settle (20-200 ms flickers, no hysteresis); V-MOT sits at bus level with MOT_PWR closed, so a closed
  REGEN feeds the charger FROM THE BUS. Suspected hardware: Ag105 VBat- tied to GND (datasheet forbids), D-BT-SQ
  orientation; V_rgn reads 0.85 x true (the "18.1 V clamp" is ~21.4 V). **R3 (operator): the bus must never feed the
  charger in Run** - fw v36 (regen un-gated) is NOT flashed and is excluded; the v38 design is a 3-layer interlock
  (planning section 3.3). The Ag105 has NO charge-enable register or pin.
- **Current noise** = the drive loop amplifying a smooth once-per-flywheel-rev v_actual ripple (coherence 0.97-1.00;
  crossover 2.76 Hz sits in the 2-6 Hz rotation band). The Aug fw v18/v19 bad tooth (178 counts/rev, 0.5x dips, +8 A
  pulses) is real in the BLGs but ABSENT from the Pi-era bags - ask whether the disc changed between 08-25 and 09-07.
- **fw v37 (PENDING FLASH, ledger row 37)** = fw v35 + ONE control change + one bench tool, so the noise reduction is
  measured in isolation. (1) Drive law re-synthesised at Wp corner 12 rad/s (was 60): crossover 6.55 rad/s, PM 58.1 deg,
  worst-corner ||S|| 1.48, rotation-band |C*S| 0.41/0.33/0.29/0.28 of v35 at 2.1/3.1/4.6/5.6 Hz (worst-corner bound
  0.503 at 2.1 Hz); cost 0->2 m/s settle 1.62 s / 11.6 % overshoot. Every Run-path function is code-identical to v35.
  (2) State-98 `J` line prompt: `1` start (charger fed from the bus through MOT_PWR + REGEN, bench-attended; refuses
  unless MOT_PWR on, bus charged, cell OVP active, motor/share idle), `1 2` start-and-fix (writes 2S/2.5 A as soon as
  the as-found 0x00/0x01 latch), `0` stop, `2`/`2 1`, `3 <count>`, `4` MPPT toggle; auto-config inhibited; as-found
  latch + restore warning; stops on 3S reg 0x01, V_bus low 20 ms, cap 120 s, X/Q/fault, any pin dropped. MPPTD-LOW
  semantics during charging are `TODO(verify: Silvertel)`. The GENSTAT 5/6/7 latch (BENCH_TEST 0) may fault an
  as-found errored charger before `J 2 1`; a BENCH_TEST 1 build compiles it out. Tests 5027 / 210 / 5337 / 51.
- **Bench next:** flash v37; `J` (B1: does 0x30 ACK, as-found regs, does it charge); the SD capture of planning 6.3 on
  v35 before the flash and v37 after (open-loop holds as control); hand-turn 10 revs for the 1800/1780 count check.
- **HIL drive-ripple scenarios (tooling round, same day):** `drive-ripple-meas` (0.020 m/s once-per-rev artefact on the
  injected speed) and `drive-ripple-force` (1.0 N once-per-rev force), 67 s each: holds at 1.0/1.5/2.2/2.7 m/s + a
  0->2 m/s step. Scored: the motor-current 1x lock-in within +/-15 % of the prediction from the REPO
  `drive_controller_coeffs.h` closed around the HIL plant (`tools/drive_ripple.py`; predictor = tick-exact simulation to
  0.02 %; budget ~4.3 %); v37 expects 0.642/0.624/0.587/0.555 A (meas) and 0.698/0.453/0.290/0.224 A (force), v35
  1.51-1.85 / 0.73-1.65 A; the law verdict (`law: repo OK / v35-like / NEITHER`) on the summary row. Hooks off =
  byte-identical streams, `constants_hash` unchanged. The scored artefact/real discriminator needs the plant's true
  speed - NOT a bench method. Docs: HIL_SCENARIOS.md section 6a, HIL_PLANT.md 3.7, HIL_USER_MANUAL.md section 5
  "Running a subset". Pre-existing (not this round): `test_dp_results_db.py::test_every_stored_record_is_still_reachable_by_its_own_key`
  fails (75 vs 101); `hil_replay_suite.TARGET_FW_VERSION` still 28.
- **First HIL run of fw v37 (`hil_report_20261104_125053`, 9 legs, HIL Teensy only - the vehicle stays on v35):** 8/9 PASS,
  comm-loss = the standing sim artefact (= campaign II to sample phase), zero board defects. Ripple legs `law: repo OK`:
  current 1x meas 0.6407/0.6244/0.5871/0.5548 A, force 0.7002/0.4524/0.2900/0.2234 A (<= 0.22 % off prediction); step
  0->2 m/s settle 1.82 s, overshoot 8.6/9.2 %. v37 costs measured: Run-window RMS speed error (v_actual - cmd_v_sp, State 2, t >= 2 s)
  ems-drive-cycle 0.0106 m/s (fw v28 0.0055, 1.9x), ems-y-b30-v1 0.0431 (0.0365, 1.18x - 98 % of it at the region steps;
  0.0062 vs 0.0021 = 3x between them), 12.6 % overshoot on pi-silence's 1.2 m/s step, a 0.32 m/s undershoot below a 0.4 m/s brake target (operator item); regen dwell 1326 >= 800 ticks.
  fw v29's span clamp still not exercised on the board (needs ems-ftp75-sdp). Row 37 of docs/firmware-versions.md.
- **fw v37 FLASHED on the bench (2026-11-04 afternoon, BENCH_TEST 1 / USE_ETHERNET 0 - a USE_ETHERNET 1
  build hangs in `setup()` at `Ethernet.begin()` with no link).** ML0226: the bad tooth is gone (180.00
  counts/rev), the new law is on the board and the 1x current fell to 0.30-0.40x at 1.0-2.0 m/s (planning
  section 10.3). **First `J` `1` session (ML0227) = a bench INCIDENT** (`docs/boost-bringup-debug.md`,
  2026-11-04 entry): a 1 s ramp to ~11 A of source current the Ag105 did not report, the bench supply
  dropped out, BT boost 16.5 A, bus 6.84 V, FC channel at 0 A afterwards. Leading candidate (UNCONFIRMED):
  the forbidden Ag105 VBat- to GND tie. **No charger-path engagement** until that entry is closed.
  **Operator-confirmed the same day: VBat- is tied to GND BY DESIGN** (pack V- = PCB ground) - a re-spin /
  Silvertel question. **fw v37 rev 2 (FLASHED on the bench 2026-11-04, ledger row 37)** hardens `J`: G1 bus-side I_fc+I_batt
  > 1.0 A / 5 ms, G2 unaccounted bus power > 3 W / 20 ms, G3 GENSTAT 5/6/7, a reboot-only trip latch, and the
  `AG105_VBATN_ISOLATED` gate (default 0 on real boards, 1 under HIL_SIM) that also holds REGEN LOW in the Run /
  `D` regen branch - **no regen charging on this board revision**. Tests 5238 / 210 / 5549 / 51. The bench PC now
  has MSYS2 UCRT64 g++ (set TMP/TEMP; g++ cannot write to C:\WINDOWS).

## Status & session addendum (2026-11-30: fw v39 PENDING FLASH; owner-review rulings D-133 to D-143; round-20261130-1 to round-20261130-5)

The board runs fw v37 rev 2. fw v38 (ledger row 38) is not flashed on its own: under D-131 Firmware Version Plan its
revisions ship inside fw v39 (ledger row 39, built by WQ-008 Drive Feedforward Firmware, PENDING FLASH), and the charger
round (WQ-043 BQ25798 Charger Firmware) takes fw v40, which also enables FC charging (D-143 FC Charging In Fw40). Live work is in `docs/WORK_QUEUE.md`; finished work in
`docs/WORK_COMPLETED.md`.

- **fw v38 revisions (round-20261125-1, tests 5415 / 325 / 5712 / 51, 0 warnings):**
  - WQ-051 Drive Law Mass Resynthesis: the C-04 drive law re-synthesized at the as-built mass `M_EFF` =
    3.54873559723 kg (`controller_design_MIMO/plant_mimo.py`, `tools/hil_plant_sim.py`); `DRIVE_CTRL_KI =
    5.109508027e+01f`; `DRIVE_FF_M_EFF` 3.54873559723f (feedforward still OFF). Simulator commit `f898813` is the last
    `hil_plant_sim.py` at 3.5 kg; a re-run of a 3.5 kg study pins it.
  - WQ-055 Loop Period Tracking (D-130): per-loop period, drive-tick and telemetry-interval tracking; the State-98 `S`
    dump prints "Loop timing". The BLG v10 and telemetry v5 fields are defined in `docs/loop_period_tracking.md` and are
    laid out by WQ-005 BLG Version 10 and WQ-011 Telemetry Protocol V5.
- **fw v38 revisions (round-20261130-1, tests 5652 / 438 / 5913 / 51, 0 warnings):**
  - WQ-052 Look-Ahead Command Packet: `receiveCommands()` dispatches by length 22 / 33 / 40 (HIL); the 33-byte packet
    (bytes 0-20 as the 22-byte one; 21 N = 2, 22 u16 frame index, 24 / 28 f32 setpoints j+1 / j+2, 32 XOR of 1-31) fills
    `driveFfLa_*`, which no control path reads yet. Command side protocol 2; telemetry stays v4 / 58 B.
  - WQ-007 Feedforward Constant Generation: every `DRIVE_FF_*` constant is generated into `drive_controller_coeffs.h` by
    `controller_design_MIMO/synthesize_drive_siso.py` (never hand-edit); `DRIVE_FF_K_F` 0.75378925; the FFL-18
    phase-clock constants are emitted but unused until WQ-008.
  - WQ-050 Exact Drive Tick (Ricky: "Use the deadline-locked loop"): every motor writer gates on `deadlineDue()` (anchor
    + 2000 us per fire, 800 us minimum gap, re-anchor only at two or more periods late); the drive wrappers step once per
    `driveTickSeq` change. Mean drive tick exactly 2000 us, intervals 1136 / 2272 us at the measured loop; no timer
    interrupt. WQ-049 Loop Period Measurement checks it on hardware.
- **Feedforward (D-138 Feedforward Matches Modeling):** the firmware feedforward matches the thesis modeling repository's
  current `main` (FFL-18 with the phase clock of thesis D-620 to D-625), with only the extensions a firmware build needs;
  each extension relevant to the modeling is reported back to the thesis modeling session. `docs/drive_ff_prototype.md`
  section 8 is reconciled to thesis `main` `1c026f5`; section 9 (WQ-004) shows Td_est(v) matches the real estimator lag.
- **fw v39 (round-20261130-2, WQ-008, tests 5789 / 438 / 6044 / 51, 0 warnings; Teensy 4.1 compile 0 warnings):**
  FFL-18 (thesis `FF_RIPPLE_FIRMWARE_HANDOFF.md` 6.3-6.4 at `1fdeaa81`) on by default (`USE_DRIVE_FEEDFORWARD` 1; the
  adc47c1 prototype is the never-run `DRIVE_FF_PROTOTYPE`). The phase clock steps by the fixed `DRIVE_FF_X_INC` per drive
  tick (Ricky's measured-dt idea was declined: a_ref would jitter about +/-43 % on the 1136 / 2272 us ticks).
  `DRIVE_FF_TAU_REF_S` is one period (generated). FFL-18 runs only when `driveFfEnable && driveFfLa_seen &&
  driveFfLa_laSeen && mainState != 98`: a Pi link that has sent a valid 33-byte look-ahead frame, outside State 98;
  otherwise the fw v38 law (State 98 `V`/`D`/`Y` and a 22-byte-only Pi stream run the fw v38 law). The path in use
  (`driveFfPathLast`) changes only at a controller reset or inside the zero cutoff, never mid-motion. Reason: without
  look-ahead the model's hold rule turns a setpoint ramp into 50 Hz a_ref pulses (about 9 A). The Pi must send a 33-byte
  frame before the Run request or start at standstill. The FF-off build logs fw 1039. Record:
  `docs/drive_ff_prototype.md` section 10.
- **fw v39 revisions (round-20261130-3, tests 5991 / 438 / 6206 / 51, 0 warnings; Teensy code 334104, RAM2 188576):**
  - WQ-063 Runaway Detector FF Delay: a dip-tolerant second runaway window beside the unchanged strict one skips up to
    `ENC_DIR_RUNAWAY_DIP_MAX` = 4 ticks per window that fail only the 6 A gate; FFL-18 inverted at 1.0 m/s now flips at
    tick 519 (was 1003); `docs/fw28_source_selector.md` section 12.3.1.
  - WQ-005 BLG Version 10: BLG v10, 172 B records (v1-v9 offsets unchanged): the FFL-18 fields (`ff_x_read` =
    `driveFf_x - driveFf_xInc`, `ff_ph_err`), the loop-period fields plus a u8 `drive_tick_seq`, `switch_state`, the
    encoder pitch-map fields and `ff_bits`; the decoder's `drive_tick_inherited` marks intervals that start before the
    log. Drain chunks are 3 records, reduced so one SD write never programs two sectors. Layout: PLAN.md 9g-WQ-005. The
    BQ25798 fields go into BLG v11 (WQ-043). Next on the bench: WQ-064 Feedforward Bench Verification, WQ-049 Loop
    Period Measurement.
- **Teensy compile on this machine:** the Arduino IDE's `arduino-cli.exe` builds `teensy:avr:teensy41`; other
  configurations take defines through `build.flags.defs` (the recipe ignores `compiler.cpp.extra_flags`). The committed
  `.ino` flags are the HIL configuration (HIL_SIM 1, USE_ETHERNET 1, BENCH_TEST 0). `test/*.exe` binaries are tracked.
- **EMS mass (D-135 EMS Mass Era):** since WQ-056 the EMS demand reads `M_EFF` 3.54873559723 kg (`EMS_DEMAND_M_EFF_KG`
  is retired); the DP tables carry a `# m_eff_kg:` header and `DpReplayStrategy.bind_scenario()` refuses a table without
  it; `sdp_policy_v6` is unchanged.
- **HIL campaign (D-141 HIL Campaign Goals Fw39, superseding D-115's hold):** goals are simple EMS strategies shown to work
  (not evaluated), general firmware validation for bench stability, and HIL results for the thesis. The fw v39 campaign is
  partial: the FC-charging legs wait for fw v40. Plan `docs/hil_campaign_plan_fw39.md`; items WQ-059 Latched Fault
  Telemetry, WQ-061 Fw39 HIL Suite Readiness, WQ-062 Fw39 HIL Campaign (WQ-003 as its block B). Since round-20261130-2 the
  HIL `PiCommander` sends the 33-byte frame with `--lookahead on` (WQ-060; on a 20 ms grid since WQ-061), and both tools
  suites collect clean with 0 failures apart from wall-clock flakes under load (WQ-058). Since round-20261130-3
  (WQ-061) `run_hil_suite.py --plan fw39` runs the fw v39 leg set (36 legs; fw v40 and dropped legs SKIP with a reason;
  `soc-band` legs need FC charging and wait for fw v40), with FF-on twins and the legs `exact-tick`,
  `lookahead-fallback`, `share-step` and `purge-dip`. D-144 Replay Suite Deprecated (answers Q-30): the recorded-log
  replay suite is kept as a record but no longer run or maintained; a future replay analysis uses new logs.
- **Pi interface (D-140 Signal Table Pi Hand-Off):** the Pi copies under `references/EMS/` are stale references; an
  interface change reaches the Pi as a new dated signal-table revision copied from the newest one (now
  `references/FCHEV_Signal_Table_2026-11-30A.xlsx`, change log `docs/signal_table_changes_2026-11-30.md`), and the Pi is
  assumed to follow it. D-142 Latched Fault Telemetry (answers Q-29), built by WQ-059 (fw v39 revision,
  round-20261130-4, tests 6013 / 455 / 6236 / 51): the telemetry `fault_flags` (offset 53) is `faultFlagsLatched`, 0 until
  a fault latches, then the latching cause bit | 0x8000 until the clear (`hilWarmReset()`; production: reboot); the live
  word with the transient bits stays on the BLG and the HIL observation frame. Newest signal table:
  `references/FCHEV_Signal_Table_2026-11-30B.xlsx` (S-11 unchanged).
- **fw v39 revision WQ-068 Feedforward Measurement Logging (round-20261130-5, D-145; FLASHED on the HIL Teensy
  2026-11-30 from `c24e4ca`, tests 6290 / 732 / 6556 / 51):** a Run log samples BLG v10 through Idle, Run and Finish
  (bench: State-1 key `L` -> `RLnnnn.BLG`; HIL: 8-byte control frame 0xB7 from the locked host -> `HLnnnn.BLG`, run
  tag in header bytes 28-31). It opens only in Idle; its finish is held off in States 2/3; under `HIL_SIM` the link age is
  frozen across Run-log card I/O in States 0/1. The HIL observation frame is 65 B (bytes 0-16 unchanged, checksum at
  64), so `fw39_drive_tick_wq055`, `fw39_ff_phase_error` and `fw39_lookahead_rx_rate` score inside each leg. HIL suite:
  `--sd-log`, the A/B pair `drive-ripple-meas-ff` / `sd-log-ab-meas-ff` (fixed roles), `tools/hil_sd_log.py` maps card
  files to report legs by tag. `LOG_FORMAT_VERSION` stays 10. The open stall is unmeasured on hardware. The USB
  Teensy on the orchestration PC is always the HIL Teensy; the bench Teensy is flashed from Ricky's laptop. Also this
  round: WQ-065 (the BLG route finding), WQ-066 (the 22-byte HIL command stream on the 20 ms grid, 50.00 pkt/s),
  WQ-067 (the smoothed 50 Hz FTP-75 legs `ems-ftp75-smooth` / `-ff`).
- **D-BT-SQ bridge (D-125, D-133, D-139):** the bridge rework is NOT done. The fuse is the unbranded 5 A ATM mini blade
  of the MuHize 16 AWG MINI in-line holder, bridged with 18 AWG bodge wire; its interrupting rating is
  `TODO(verify: fuse datasheet / T-A-05c)`. The approved bodge record (WQ-048 follow-up, with the D-139 fuse sentence)
  goes into this file when the rework is done. D-133 Bridge-Open Check: the battery-link fault and the FR-51
  `bat_path_fault` clear only on a later 0x6B ACK under the Idle-probe conditions; regen charging stays refused.
- **Standing rules:** D-136 Test Re-pin Rule (a test re-pin forced by a parameter change needs no owner ruling; never
  widen a tolerance to hide a change); D-137 CLAUDE.md Edit Authority.

## Status & session addendum (2026-12-01: fw v39 HIL campaign, WQ-062; fw v39 + WQ-068 on the HIL Teensy)

The HIL Teensy runs fw v39 with WQ-068 Feedforward Measurement Logging (main `c24e4ca`, 65-byte observation frame);
the vehicle Teensy still runs fw v37 rev 2. Hand-off with every cited number: `docs/HANDOFF_HIL_FW39_20261201.md`;
ledgers under `HIL Results/hil_report_20261130_*` / `_20261201_*` and `HIL Results/fw39_campaign/`.

- **Board defect FIXED (WQ-071, flashed on the HIL Teensy 2026-12-01, merge `ee602a2`): the FFL-18 look-ahead latch
  survived `hilWarmReset()`.** A 22-byte leg after a look-ahead leg on the same boot ran FFL-18 on the FINDING A hold
  rule and railed the motor at each 20 ms frame edge (ems-y-b30-v3 OC_FC, `hil_report_20261130_225210`, the defect
  record, not EMS evidence). `hilWarmReset()` now calls `clearPiLookAheadLink()` (shared with `checkPiWatchdog()`)
  before `haltMotorOutput()`; the mixed-order board run (`hil_report_20261201_091154` then `_091303`) shows
  `ff_path_clean` 0 frames on both 22-byte legs and ems-y-b30-v3 with no faults, so leg order no longer matters. The
  vehicle fall-back is D-146 Look-Ahead Fallback Latch (answers Q-31), built by WQ-073 Look-Ahead Fallback Unlatch.
- **WQ-074 Share Loop Rate Counter (fw v39 revision, merged, NOT FLASHED):** USB key `#` in States 1/2/3 prints
  loop / share / drive execution counts and rates since the previous `#`; the State-98 `S` Loop timing section shows
  the same on its own snapshot; `shareExecCount` counts `powerBalance()` fires, not gate calls. The share gate is
  `rateLimitDue()` (fires on the first pass after 1000 us), so on the vehicle's ~1136 us pass it runs once per pass
  (~880 Hz); on HIL (~3 us pass) the HL card logs give 999.0 / 998.8 Hz. The logging-off vehicle rate is WQ-049.
- **Campaign finished 2026-12-01 (HIL Teensy on main `720fd49`+: WQ-071/074/078).** WQ-003: FFL-18 on ems-y-b30-v1
  RMS 0.043317 -> 0.036778 m/s, pi-silence step overshoot 12.55 -> 1.22 % (`hil_report_20261201_093332`;
  `docs/drive_ff_prototype.md` section 11). WQ-075 MPC Release Preview (D-147): all five MPC legs PASS
  (`hil_report_20261201_105557`), `signal_mpc_share_prediction` peaks ems-mpc 0.1580, ems-ftp75-mpc 0.1901, -cross
  0.1394, -det 0.0418, -single 0.0328 (were 0.3740 / 0.4903 FAIL); the walk predicts ems-mpc 0.1581. The MPC shadow
  re-arms its battery-only start on the board's State 1 -> 2 edge (it disarmed on a State-1 power-up transient).
- **Laptop Pi emulator (WQ-076, agent half merged; owner half open):** `tools/pi_command.py` is the one Pi command
  encoder (PiCommander and the 22/33-byte packers), imported by `tools/hil_plant_sim.py` and `tools/pi_emulator/`; never
  re-copy it. Bench runs without the Pi: `docs/LAPTOP_PI_EMULATOR.md`; build with `tools/pi_emulator/build_exe.ps1`;
  regenerate `tools/pi_emulator/data/hil_profiles.json` with `export_hil_profiles.py` when a hold-5050 or share-step HIL
  leg changes (a test fails until you do). The emulator checks the flashed build through the WQ-078 `[BUILD]` line,
  printed first in the State-1 `?` reply.
- **Laptop live EMS (WQ-077, agent half merged; D-148 proposed):** PiEmulator 1.1 runs the Pi's own node files
  (`tools/pi_ros_nodes/`, byte copies of `references/EMS` with SHA-256 in `SOURCES.json`) under
  `tools/pi_emulator/rosshim.py`, behind the WQ-076 sender and stop path; a silent bridge (0.3 s) or EMS stops the run
  with SAFE; live runs write a rosbag2 MCAP into the run folder that `tools/rosbag_analysis` reads unchanged (unterminated
  bags are repaired at startup); `charge_goal` is sent as 0 and the share is clamped to 0.16..0.84; the committed build is
  `tools/pi_emulator/release/PiEmulator_1.1.0.zip` (numpy + scipy; recipe in `docs/LAPTOP_PI_EMULATOR.md` 7.5).
- **Bench test plans (WQ-079, agent half merged):** PiEmulator 1.2 runs a whole plan from the `[T]` menu or
  `PiEmulator.exe plan run <id>`: `tools/pi_emulator/data/test_plans.json` holds `fw39-bench` (13 steps: WQ-049 Idle
  and Run rates with and without the Run log, WQ-064 ripple / FTP-75 / drop_every 10 / 22-byte step / fall-back,
  WQ-077 live simple / sweep / sdp) and `fw39-ffoff` (3 steps on the fw 1039 build); each step is one run folder
  inside `runs\plan_<id>_<stamp>\` with `plan.json`; `plan-collect --card` copies each step's RLnnnn.BLG into
  its folder (plan runs are not seen by `correlate`). Release 1.2.0 then; since round-20261203-1 the release is `PiEmulator_1.3.0.zip` (WQ-082 reordered `fw39-bench` and added `fw39-bench-wq073`, 14 steps each, and a 4-step `fw39-ffoff`).
- **fw39-bench fixes (round-20261201-2, fw v39 revisions, merged, NOT FLASHED; tests 6490 / 932 / 6773 / 51):**
  WQ-073 Look-Ahead Fallback Unlatch: 3 consecutive 22-byte packets with no valid 33-byte packet clear
  `driveFfLa_laSeen` (also in Idle, so a 22-byte step after a 33-byte step on one boot runs the fw v38 law from Run
  entry); a running FFL-18 loop is not reset but holds `driveFf_aRef` at 0 until the next reset or zero cutoff (D-149).
  WQ-080 Run Log Preallocation: Run and 'K 1' logs reserve 64 MiB (390166 records, 457 s at 854/s), State-98 profile
  logs keep 32 MiB; at the cap sampling stops with trailer close reason 9 `prealloc_full` and `rlog_err` 5, so no
  write ever extends a file (D-150); a failed preAllocate() refuses the log (use a freshly formatted card).
  `FW_VERSION` and the `[BUILD]` line stay 39, so an image with these fixes is not distinguishable by version.
- **fw v29 share-span fix validated on the board:** ems-ftp75-sdp 0 FC_BUS falls in [205, 295] s (campaign II 69,
  78 whole-run); the controller parks on DROOP_R_MIN (delivered FC share 0.1741). This closes the fw v29 "board
  validation = the next campaign's ems-ftp75-sdp" note and is thesis W7's FC cut count.
- **FFL-18 on the HIL plant:** ems-drive-cycle RMS speed error 0.010568 -> 0.005165 m/s, ems-ftp75-smooth 0.005925 ->
  0.003595 m/s, step 0 -> 2 m/s 1.845 s / 8.55 % -> 1.229 s / 1.62 %; ripple 1x within 0.3 % of the repo-law
  prediction on both paths. A standstill launch steps the current 0 -> 9.5247 A in one tick (10.8 A peak, about
  40 ms; drive_ff_prototype.md section 2 item 4), a D-138 question.
- **SD logging (WQ-068) on hardware:** rlog_open_ms 32-35, rlog_close_ms 33; the blocking open stalls the loop about
  35 ms in Idle (allowed outside Run; not visible in loop_period_max_us); the drive tick and the control behaviour are
  unchanged with logging on. The HIL loop runs about 2.97 us per pass in Run, 3.31 us with logging on (+0.34 us;
  WQ-072 Loop Counter Unwrap; the u8 loop_seq wraps after about 0.77 ms, so the 12.5 / 21.6 us read during the
  campaign were aliases).
- **Tooling fixed during the campaign:** WQ-066 (22-byte stream on the 20 ms grid), WQ-069 (soc-depletion now
  latches UV_BATT at 239.34 s as required; handoff-sag soc0 0.90; fw26-clamp-sweep window inset 4.0 s for the fw v39
  law's post-rail recovery), WQ-070 (look-ahead sampled on the 20 ms grid, removing about 1 A one-tick pulses;
  fw39_ff_phase_error scoped to the 33-byte path; `ff_path_clean`).
- **Standing classified FAILs:** comm-loss (simulator artefact); ems-mpc / ems-ftp75-mpc (planner HOLD gap, I-18);
  ems-dp-replay (stale 0.95 A floor of the retired table); drive-ripple-force-ff ripple_step_settle (phase-blind
  prediction; scoring defect). No board defect outside the FFL-18 warm-reset latch; no host stall.

## Status & session addendum (2026-12-03: round-20261203-1, fw v39 revisions WQ-085 and WQ-086 PENDING FLASH; PiEmulator 1.3.0)

The HIL Teensy still runs main `acebc17` (WQ-073 + WQ-080); the bench Teensy runs a laptop build of the same. Main
`7ed96fb`+ carries two more fw v39 revisions, NOT FLASHED (`FW_VERSION` and `[BUILD]` stay 39). Tests 6626 / 1068 /
6849 / 51; Teensy 0 warnings (HIL code 339048 B, bench 323432 B).

- **WQ-086 Encoder Loss Guard (D-151, proposed):** `encLossGuardTick()`, last in `detectFaults()` and outside the
  `!BENCH_TEST` blocks, latches `ERR_ENC_LOSS` 0x11 (fault word 0x8000 alone) when the speed loop is closed on the
  encoder (State 2; State-98 `D`/`Y`; `V`, and `R` in `V` mode; never `A`/`T`/`W`) and |current| >= 6.0 A, |v_actual| <
  0.10 m/s and bus-side P_fc + P_batt > 2.0 W hold for 300 ms (>= 50 ticks, up to 4 dip ticks absorbed). Compiled out
  under HIL_SIM. All bounds `TODO(calibrate)`; the power bound assumes no charger draw on VBUS (`TODO(fw40)`, revisit in
  WQ-043). A locked wheel at the rail also latches. Signal table `references/FCHEV_Signal_Table_2026-12-03A.xlsx`
  (0x11, rule S-29). The direction detector has the same `A`-during-`D`/`Y` gap: WQ-087 Direction Detector Mode Gate.
- **WQ-085 Ag105 Poll Stall:** the Teensy 4 Wire library has NO timeout setter (bus-busy wait 16 ms + transfer 50 ms,
  about 67 ms per call, `WireIMXRT.cpp` 1.62.0). `pollAg105()` issues no Wire transaction while `chargerHasPower()` is
  false and skips the 0x06 read after a failed pointer write; the State-98 `S` dump ends with `Ag105 I2C: wireFail=
  pollMax= slow(>=5000us)=` then `encLossGuard:`. The permanent fix is the FR-07 non-blocking engine (WQ-043).
- **PiEmulator 1.3.0** (`tools/pi_emulator/release/`): WQ-082 Bench Plan Validity (D-152, proposed) - `fw39-bench` runs
  its 22-byte steps before the first 33-byte step, `fw39-bench-wq073` keeps the old order, every plan's first Run is an
  unscored `vesc-warmup` (the first-Run VESC boot stall), the operator answers whether the image has the WQ-073 unlatch,
  and the packet-rate verdict replays the sender's re-anchor rule (FAIL: counter breaks, a gap > 250 ms = half of
  `PI_TIMEOUT_MS`, or lost slots > max(0.1 %, 3)). WQ-081 Emulator Node Clock (D-153, proposed): `stalls.csv` in every
  run folder; the 3.12 exe's `monotonic()` is 15.625 ms and the nodes see `perf_counter()`.
- **Owner bench checks** (all four items wait at `blocked:owner-machine`): flash a bench image from main; a Run with the
  encoder unplugged must latch 0x11 before about 1 m/s; then `fw39-bench` on PiEmulator 1.3.0 with no 0x11 trip, no Run
  loop pass above 1 ms after the first second, no ff_bits bit0 on the 22-byte steps, and three live-simple starts past
  cycle time 0. WQ-073 and WQ-080 wait only for the ratification of D-149 and D-150.
