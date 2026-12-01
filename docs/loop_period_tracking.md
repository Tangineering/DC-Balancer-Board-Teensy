# Loop-Period and Telemetry-Interval Tracking

**Work item:** WQ-055 Loop Period Tracking. **Decision:** D-130 Loop Period Tracking.
**Firmware:** fw v38 revision (`FW_VERSION` 38; ledger row 38). **Consumers:** WQ-005 BLG
Version 10 (record placement), WQ-011 Telemetry Protocol V5 (packet placement), WQ-049 Loop
Period Measurement (the measurement on fw v39).

## 1. Scope

This document defines three firmware measurements: the main-loop period, the drive-tick
interval, and the average interval between telemetry sends. It states the global variables
that hold them, the field definitions that BLG v10 and telemetry v5 carry, and the rules for
detecting a dropped loop from consecutive BLG records.

The BLG record layout, the decoder, the telemetry packet layout and the protocol version bump
are outside the scope of this document. WQ-005 BLG Version 10 and WQ-011 Telemetry Protocol V5
place the fields defined here. No gate period, control output, telemetry byte or BLG byte
changes with this revision.

## 2. Measurement design

### 2.1 Common rules

Every measurement uses `micros()` and unsigned 32-bit subtraction, so a `micros()` wrap
(every 71.6 min) does not corrupt an interval. Every reported period is a `u16` in
microseconds that **saturates** at 65535 us. A saturated value therefore means "at least
65.535 ms", never a short period. Each update is O(1) and contains no blocking call, no Serial
output and no SD-card I/O.

Each update function takes the timestamp as a parameter. The firmware passes `micros()`; the
host-native tests pass scripted values. The helper `resetLoopPeriodStats()` returns every field
to its boot value. The firmware relies on static initialisation and does not call this helper;
it is the reset seam for the test fixture.

### 2.2 Loop period

`loopStatsOnLoopStart(micros())` is the first statement of `loop()`. The **loop period** is the
interval between two successive loop starts, so it spans one whole iteration: sensor update,
fault detection, the state machine, the SD drain, the EEPROM commit tick, the HIL stream, the
telemetry gate, and the core's `yield()` between two `loop()` calls. The call at the start of iteration *k* publishes the period of iteration *k* − 1.

Table 1 lists the loop-period variables.

| Variable | Type | Meaning |
|----------|------|---------|
| `loopPeriodLast_us` | `u16` | Period of the last completed iteration; 0 until the second loop start |
| `loopPeriodMaxSinceRecord_us` | `u16` | Maximum completed period since the last take |
| `loopSeq` | `u8` | Incremented at every loop start; wraps from 255 to 0 |
| `loopStartPrev_us` | `u32` | `micros()` at the previous loop start (internal) |
| `loopStartHavePrev` | `bool` | False until the first loop start (internal) |

The first loop start after boot has no predecessor. It records no period, so the interval from
reset through `setup()` never appears as a loop period. It does increment `loopSeq`.

`loopStatsTakeMaxForRecord()` returns `loopPeriodMaxSinceRecord_us` and resets it to 0. Since
WQ-005 BLG Version 10, `logSampleTick()` calls it once per record that it stores in the ring,
after the ring-full drop check. A sample dropped on a full ring therefore leaves the window open,
and the next stored record covers it. In addition, `logOpenForProfile()` calls it once at log
open and discards the result, after the blocking calls of the open (directory scan,
preallocation and header write). Record 1 therefore carries neither the boot maximum nor the
maximum left from a previous log. However, the take at log open does not exclude the period of
the loop iteration that contains the open: that iteration is still in progress at the take, and
its period is published at the next loop start and enters the first stored record after it
(record 1 or record 2). That period is a real control-loop stall and stays in the log. Any other
reader, such as the State-98 `S` dump, reads the variable directly and does not consume the
window.

### 2.3 Drive tick

The **drive tick** is the interval between two successive drive-law executions. A drive-law
execution is one pass of the `motorControlGated()` gate into `motorControl()`; that gate is the
only caller of `motorControl()`. It serves State 2, the `D` and `Y` profiles, and the `V`
manual velocity mode through `applyManualMotor()`, which the `R` power-share profile branch also
calls. A drive-law execution includes the zero-cutoff branch of `motorControl()`, which commands
0 A when the setpoint is below `V_SP_ZERO_THRESH`. The constant-current writers that share `rl_motor_last` (the State-1 0 A flush,
the `A` manual current mode, and the `T` and `W` profiles) do not run the drive law and are not
counted.

`driveTickOnExecute(micros())` runs when the gate fires and before `motorControl()`. The
argument is a separate `micros()` read, the actual execution time. The argument must always be
the actual execution time and never a scheduled deadline. Since WQ-050 Exact Drive Tick,
`rl_motor_last` is a deadline-grid anchor that advances by exactly 2000 us per fire, so an
interval taken from it would always read 2000 us and hide the execution jitter.
`driveTickLast_us` (`u16`) holds the
last interval; it is 0 until the second execution. A pause in the drive law, for example Idle
between two runs, is not treated as a special case: the first execution after the pause reports
the pause, saturated at 65535 us.

Since WQ-050 Exact Drive Tick, the gate is the deadline grid `deadlineDue()`. No interrupt timer
is used: the gate runs in `loop()`. The gate fires in the first iteration that reaches the next
grid point, and each fire advances the anchor `rl_motor_last` by exactly `MOTOR_CTRL_PERIOD_US`
(2000 us). A late fire therefore does not shift the schedule, and the mean drive-tick period is
exactly 2000 us while every fire is less than two periods late. Each interval is still an integer
number of loop periods: with a loop period of about 1136 us, the realized intervals are 1136 us
and 2272 us, in a ratio of about 3.2 : 1. A fire two or more periods late re-anchors the grid and
skips the missed ticks. This measurement verifies the mean on hardware (WQ-049 Loop Period
Measurement).

Before WQ-050, the gate was `rateLimitDue()`, which re-armed from the fire time. With a loop period
of about 1136 us, the drive tick was normally two loop periods, about 2272 us, not 2000 us.

### 2.4 Telemetry interval

`telemAvgOnSend(micros())` runs inside the telemetry gate of `loop()`, after `pollAg105()` and
immediately before `sendTelemetry()`. The variable I2C time of `pollAg105()` therefore does not
enter the stamp. The stamp is taken whenever the gate fires, including when `sendTelemetry()`
returns early because `networkUp` is false (bench builds). The field therefore measures the gate
cadence, which equals the send cadence when the network is up.

The **telemetry interval** `telemSendAvg_us` (`u16`) is a boxcar mean over the last
`TELEM_AVG_WINDOW` = 50 intervals. The firmware keeps a ring `telemSendTs_us[51]` of the last 51
send timestamps and computes the mean as (newest − oldest) / (stored − 1), rounded to the nearest
microsecond. This form is exact, O(1) and free of running-sum drift. Before the ring fills, the
mean is over the sends so far; before the second send, the value is 0.

The gate is `millis() - lastSend > 20` at the end of `loop()`, and it re-bases `lastSend` on
`millis()` after the send. Because `lastSend` holds a truncated `millis()` value, the gate can
fire just over 20 ms after the previous stamp. The interval between stamps is therefore about
20 ms plus the `sendTelemetry()` time, plus up to 1 ms of `millis()` truncation, plus up to one
loop period, because the gate is evaluated once per iteration. A 50-interval window spans about
1.05 s. This window was chosen because it reduces the per-send quantisation of one loop period
(about 5 % of an interval) to about 0.1 % of the mean, and because 1.05 s is short enough for the Pi to see a sustained loop slowdown
within one telemetry second. However, a single long interval is diluted by a factor of 50; the
BLG loop-period maximum (Section 3) is the instrument for isolated stalls.

## 3. BLG v10 field definitions

Table 2 lists the fields that BLG v10 carries in every record, with the record offsets that
WQ-005 BLG Version 10 assigned (BLG v10, 172 B records; `PLAN.md` block "9g-WQ-005"). The four
fields of this section total 7 bytes. WQ-005 also added `drive_tick_seq` (1 byte), so the
loop-timing fields total 8 bytes.

| Offset | Field | Source | Type | Unit | Saturation | Reset / window |
|--------|-------|--------|------|------|------------|----------------|
| 160 | `loop_period_last_us` | `loopPeriodLast_us` | `u16` | us | 65535 | Never reset; 0 until the second loop start |
| 162 | `loop_period_max_us` | `loopStatsTakeMaxForRecord()` | `u16` | us | 65535 | Reset by the take at each stored record, and once at log open |
| 164 | `drive_tick_last_us` | `driveTickLast_us` | `u16` | us | 65535 | Never reset; 0 until the second execution |
| 166 | `loop_seq` | `loopSeq` | `u8` | count | Wraps 255 to 0 | Never reset |
| 167 | `drive_tick_seq` | `driveTickSeq` (low byte) | `u8` | count | Wraps 255 to 0 | Never reset |

The first record of a log inherits `drive_tick_last_us` from before the log opened: it is the
last interval measured before the open, or the pause before the first execution in the log. A
decoder must treat this value as inherited and must not count it as an in-log drive tick.
`drive_tick_seq` advances by 1 at each drive-law execution. The first execution after record 1
measures an interval that starts at an execution at or before record 1, so it is not a clean
in-log tick either. `tools/decode_benchlog.py` counts the executions since record 1 as the
running sum of the `drive_tick_seq` steps modulo 256 and emits the derived 0/1 column
`drive_tick_inherited`: 1 while that count is 0 or 1, and 0 once it reaches 2. A
`drive_tick_last_us` of 0 (no interval measured since boot) is also flagged 1, so the column
alone selects the clean drive-tick samples. In addition, `drive_tick_seq` tells two equal
consecutive `drive_tick_last_us` values apart from "no new drive-law execution", because the drive
law runs on about every second loop.

The take at log open runs after the blocking calls of the open (directory scan, preallocation and
header write), so record 1 carries neither the boot maximum nor a maximum from a previous log.
However, the loop iteration that runs the open is still in progress at the take, and its period,
which contains the open, enters the first stored record after the next loop start. That period is
a real control-loop stall and stays in the log.

The sampler runs inside iteration *k*, so a record carries `loop_seq` of iteration *k* and
`loop_period_last_us` of iteration *k* − 1. The sampler gate (`rl_log_last`, 1000 us) fires at
most once per iteration, so two consecutive records always differ in `loop_seq`.

### 3.1 Dropped-loop detection

Let Δ = (`loop_seq`[*j*] − `loop_seq`[*j* − 1]) mod 256 for consecutive records *j* − 1 and *j*.

- When Δ = 1, no iteration passed without a record. The `loop_period_last_us` column then
  recovers the period of every loop.
- When Δ > 1, Δ − 1 iterations passed without a record. Their individual periods are not in the
  log. However, `loop_period_max_us` of record *j* bounds every period since record *j* − 1,
  and the difference of the two record timestamps (`t_us`) approximates their sum.
- Δ is ambiguous when 256 or more iterations pass between two records (about 290 ms at 1136 us
  per loop). The difference of the record timestamps resolves this case.

At the measured loop rate of about 880 Hz the loop period exceeds the 1000 us sampler period,
so every iteration normally produces a record and Δ = 1. Note that a record fires on the first
loop start at least 1000 us after the previous record, so records follow the loop, not a 1 kHz
grid.

## 4. Telemetry v5 field definition

Table 3 lists the field that telemetry v5 carries. WQ-011 Telemetry Protocol V5 assigns its
offset, recomputes the byte count and checksum span, and bumps the protocol version.

| Field | Source | Type | Unit | Saturation | Window |
|-------|--------|------|------|------------|--------|
| `telem_send_avg_us` | `telemSendAvg_us` | `u16` | us | 65535 | Boxcar over the last 50 send intervals; partial mean before 50; 0 before two sends |

The value in packet *n* includes the interval that ends at send *n*, because `telemAvgOnSend()`
runs before `sendTelemetry()`.

## 5. Observability

The State-98 `S` status dump prints a "Loop timing" section: `loopLast`, `loopMax`, `loopSeq`,
`driveTickLast` with the nominal `MOTOR_CTRL_PERIOD_US`, and `telemAvg` with the number of
intervals in the current window. The dump does not consume the BLG maximum window. Until BLG v10
takes the window, nothing resets it, so `loopMax` is the boot maximum. The dump is itself a long
blocking print, so its own print time enters the next loop period and `loopMax`.

## 6. Test seam

The host-native tests reset the fields with `resetLoopPeriodStats()` and drive the statistics
through `loopStatsOnLoopStart()`, `driveTickOnExecute()` and `telemAvgOnSend()` with scripted
timestamps. The scripted cases are a steady 1136 us period, a jittered sequence and one long
loop, for the loop statistics, the sequence counter and the telemetry mean.
