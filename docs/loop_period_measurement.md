# Loop-Period and Drive-Tick Measurement on fw v39

**Work item:** WQ-049 Loop Period Measurement. **Decisions:** D-129 Loop Measurement On Fw39,
D-132 Exact Tick In Fw39. **Instrumentation:** WQ-055 Loop Period Tracking
(`docs/loop_period_tracking.md`), WQ-074 Share Loop Rate Counter. **Build measured:** fw v39,
`BENCH_TEST 1`, `HIL_SIM 0`, `USE_ETHERNET 1`, `USE_DRIVE_FEEDFORWARD 1`, `FC_CHARGE_ALLOWED 0`,
on the vehicle Teensy.

## 1. Scope

This document reports the main-loop period, the drive-tick period and the share-loop rate of
fw v39 on the bench build. It states whether the drive tick is 2000 us, as WQ-050 Exact Drive
Tick implements it, and it quantifies the effect of SD Run logging on the three rates.

The source data are the bench test plan `fw39-bench` of 2026-12-01, run by the laptop Pi
emulator (WQ-079 Bench Test Plans), in `logs/plan_fw39-bench_20261201_203437/`. The analysis
ledger of the whole plan is `PLAN_FINDINGS.md` in that folder (section 1.1 for this document).
The HIL build (`HIL_SIM 1`) is outside the scope of this document; its loop runs unpaced at
about 3 us per pass and is reported in the WQ-068 campaign records.

## 2. Method

Eleven Run logs in BLG v10 format were decoded with `tools/decode_benchlog.py`. Every log has
`fw_version` 39, 0 dropped records and close reason `disarm`. The quantities are as follows:

- **Loop period:** the mean is the sum of record intervals divided by the sum of `loop_seq`
  steps (modulo 256); the percentiles and the maximum come from `loop_period_last_us` and
  `loop_period_max_us` (`docs/loop_period_tracking.md` section 3).
- **Drive tick:** `drive_tick_last_us` on the records where `drive_tick_seq` stepped and
  `drive_tick_inherited` is 0. The Run window is the span from the first to the last
  `drive_tick_seq` step, because the drive law does not execute in Idle.
- **Share-loop rate with logging off and on:** the WQ-074 `#` rate lines in the USB console
  log of each step. The first `#` line of a step spans the time since the previous `#` and is
  not used as a rate; the windows in which the drive rate exceeds 400 Hz are the Run windows.

Steps 01 and 04 ran without a Run log. Steps 07 to 13 have no `#` lines.

## 3. Results

### 3.1 Drive tick

Table 1 gives the drive-tick statistics per Run log. The mean drive tick is 1999.93 to
1999.99 us in the six logs that are shorter than 228 s. The `#` drive rate is 499.8 to 500.2 Hz
in every Run window. The drive tick is therefore 2000 us, as WQ-050 implements it.

Table 1. Drive-tick interval in Run (`drive_tick_last_us`).

| Step | Run log | Run window (s) | Mean (us) | p1 (us) | p99 (us) | Max (us) |
|---|---|---|---|---|---|---|
| 03 exact-tick-log | RL0231 | 20.0 | 1999.96 | 1700 | 2552 | 2595 |
| 05 ripple-ff | RL0232 | 61.0 | 1999.99 | 1700 | 2552 | 2581 |
| 06 ripple-fb | RL0233 | 61.0 | 1999.98 | 1700 | 2547 | 2577 |
| 07 ftp75-ff | RL0234 | 336.0 | 2000.27 | 1699 | 2479 | 21930 |
| 08 ftp75-drop10 | RL0235 | 336.0 | 2000.30 | 1699 | 2474 | 21724 |
| 09 step-22 | RL0236 | 16.0 | 1999.93 | 1698 | 2551 | 2590 |
| 10 la-fallback | RL0237 | 22.0 | 1999.99 | 1700 | 2551 | 2581 |
| 11 live-simple-ftp75 | RL0239 | 342.0 | 2000.61 | 1699 | 2551 | 43286 |
| 12 live-sweep | RL0240 | 117.0 | 1999.99 | 1737 | 2347 | 2583 |
| 13 live-sdp-ftp75 | RL0241 | 341.9 | 2000.47 | 1699 | 2547 | 23884 |

The individual intervals are three or four loop passes. In RL0232, 60.1 % of the intervals are
near 1774 us and 39.9 % are near 2341 us; this mix gives the 2000 us mean that the deadline
grid requires. Smaller modes at 1950, 1980, 2272 and 2550 us contain one of the longer passes
of section 3.2. The expectation in WQ-049 and WQ-050 of intervals of one or two passes
(1136 / 2272 us) assumed a loop period of 1136 us, which section 3.2 corrects.

The four logs longer than 228 s have a mean above 2000 us. In these logs single loop passes of
4 to 43 ms recur, and the deadline grid re-anchors after each one, so drive ticks are lost
(about 22 in RL0234). Section 3.4 gives the cause.

### 3.2 Loop period

Table 2 gives the loop period per step. The mean loop period is 573 us in Idle (1746 Hz) and
584 to 592 us in Run (1690 to 1712 Hz). In Idle the period has modes at 564 to 568 us and
773 to 776 us (about 1.4 % of passes). In Run the modes are 565, 570, 600 and 605 us, and
809 us on about 1.4 % of passes.

Table 2. Loop period and execution rates.

| Step | State | Run log | `#` loop (Hz) | BLG loop period mean / p99 / max (us) | `#` share (Hz) | `#` drive (Hz) |
|---|---|---|---|---|---|---|
| 01 idle-rates-nolog | Idle | off | 1751.44 | - | 0 | 0 |
| 02 idle-rates-log | Idle | on (RL0230) | 1745.67 | 572.9 / 774 / 823 | 0 | 0 |
| 03 exact-tick-log | Run | on (RL0231) | 1692.4, 1689.7 | 584.2 / 809 / 818 | 846.2, 844.8 | 500.1, 499.9 |
| 04 exact-tick-nolog | Run | off | 1697.7, 1695.1, 1695.2 | - | 848.8, 847.6, 847.6 | 499.9 to 500.1 |
| 05 ripple-ff | Run | on (RL0232) | 1689 to 1744 | 588.4 / 809 / 818 | 845 to 872 | 499.8 to 500.2 |
| 06 ripple-fb | Run | on (RL0233) | 1690 to 1744 | 588.1 / 809 / 864 | 845 to 872 | 500.0 |

The loop pass is about 17 us longer while a motor current is commanded than at standstill in
the same Run (RL0232: 1744 to 1746 Hz at standstill, 1690 Hz loaded). The code path of this
increase is not identified.

The loop period of about 1136 us that earlier documents use (`docs/reviews/noise_fw37_2026-11-05/README.md`
section 9.1, WQ-049, WQ-050 and the comment block near `teensy_controller/teensy_controller.ino:4176`)
is the record spacing of the Run log, not the loop period. `logSampleTick()`
(`teensy_controller.ino:7415`) gates on `rateLimitDue(rl_log_last, POWER_BAL_PERIOD_US)`, and
`rateLimitDue()` (`teensy_controller.ino:3991`) fires on the first pass at or after 1000 us.
At a pass of 565 to 600 us that is every second pass, so the records are 1130 to 1200 us apart
and `loop_seq` steps by 2 between all records outside the stalls of section 3.4. The fw v37
log ML0226 has no `loop_seq` field, so the same reading of its 1131 us spacing is an inference
from the matching numbers; nothing indicates a change of the loop between fw v37 and fw v39.

### 3.3 Share-loop rate and the effect of SD logging

The share loop executes once every second pass. `powerBalanceGated()` uses the same
`rateLimitDue()` gate with `POWER_BAL_PERIOD_US` 1000 (`teensy_controller.ino:3976`), and the
`#` counts give a share-to-loop ratio of 0.5000 (step 03: 4364 of 8728). The share-loop rate is
845 to 850 Hz in Run and 0 Hz in Idle, because `powerBalanceGated()` runs only in State 2 and
State 98. This rate is 15 % below the 1 kHz at which the share controller is discretized
(`teensy_controller/share_controller_coeffs.h`, `SHARE_CTRL_TS_US` 1000).

SD logging lengthens the loop pass by 1 to 2 us. In Idle the loop rate is 1751.44 Hz without the
Run log and 1745.67 Hz with it (+1.9 us per pass, -0.33 %). In Run the clean pair is step 03
against step 04: 1692.4 / 1689.7 Hz with logging against 1695.1 / 1695.2 Hz without (+1.0 us
per pass, -0.2 %). The share-loop rate follows the loop rate (846.2 / 844.8 Hz against
847.6 / 847.6 Hz). The drive rate does not change (499.9 to 500.1 Hz in both). The no-log Run
windows are shorter than 25 s, so they cannot show the stalls of section 3.4.

### 3.4 Loop stalls past the Run-log preallocation

In the four Run logs longer than 228 s, single loop passes of 4 to 43 ms recur. In RL0234 they
occur at 228.48 s (4.4 ms), 257.13 s (21.4 ms), 285.99 s (12.0 ms), 314.86 s (9.1 ms) and
343.38 s (15.8 ms), each large stall followed 0.23 s later by one of 4 to 7 ms; RL0239 reaches
42.1 ms. The stalls start at the file offset of `LOG_PREALLOC_BYTES` (32 MiB,
`teensy_controller.ino:6517`) and recur at every further 4 MiB, at the same offsets in RL0234
and RL0235. At 172 B per record and 854 records/s the preallocation lasts 228 s; the comment
at `teensy_controller.ino:6517` assumes one record per 1136 us loop and gives about 3.7 min.

The stalls are therefore consistent with the SD file extension once a Run log outgrows its
preallocation. The 4 MiB extension step is inferred from the offsets and is not traced in
SdFat. Each stall blocks `detectFaults()` for its duration and drops about 10 drive ticks; the
Run-log ring absorbs it (0 dropped records). Logs shorter than 228 s show no pass longer than
864 us.

## 4. Conclusion

This document has reported the loop and drive-tick periods of fw v39 on the bench build. The
mean drive tick is 2000 us (1999.93 to 1999.99 us in the logs without stalls), as WQ-050
implements it, so the question does not return to the owner under thesis D-613. The
individual drive-tick intervals are three or four loop passes, because the loop period is 565
to 600 us and not 1136 us. The share loop runs every second pass at 845 to 850 Hz in Run,
which is 15 % below its 1 kHz design rate. SD logging lowers the loop and share rates by 0.2
to 0.3 % and does not change the drive rate. However, a Run log longer than 228 s outgrows its
32 MiB preallocation, and the resulting loop stalls of up to 43 ms drop drive ticks and raise
the mean tick to 2000.27 to 2000.61 us.

## 5. Open points

- The sample-time mismatch of the share controller (1.0 ms design, about 1.17 ms realized) is
  Q-32 Share Loop Sample Time.
- The preallocation stalls are WQ-080 Run Log Preallocation.
- The extra 17 us per loaded Run pass and the periodic 773 / 809 us passes are not traced to a
  code path.
- A no-log Run longer than 228 s has not been recorded, so the absence of the stalls without
  logging is not measured.

## 6. WQ-080 Run Log Preallocation (firmware change, 2026-12-01)

This section records the firmware change that removes the stalls of section 3.4. The change is
a fw v39 revision (`docs/firmware-versions.md` row 39, WQ-080 block; decision D-150 Log
Preallocation End). It is not measured on hardware yet.

### 6.1 Mechanism of the stalls

The SdFat source of the Teensy 1.62 core shows where a write past the preallocation blocks.
`FatFile::write()` and `ExFatFile::write()` call `addCluster()` when a write starts a cluster
beyond the last allocated one. On exFAT, the first such call also converts the contiguous file
to a FAT chain, one FAT entry per earlier cluster (`ExFatFile::addCluster()`). On FAT32 with
32 KiB clusters, one 512 B FAT sector maps 128 clusters, that is 4 MiB of file, so a new FAT
sector is flushed and read every 4 MiB. This last reading matches the 4 MiB period of section
3.4, but the card format is not recorded, so it is an inference.

### 6.2 Change

- `LOG_PREALLOC_BYTES` is 64 MiB. `LOG_PREALLOC_MAX_RECORDS` = (67108864 - 32 - 172) / 172 =
  390166 records, which is 456.9 s at 854 records/s (vehicle) and 390.2 s at 1000 records/s
  (HIL). The sizing target is a 350 s FTP-75 Run log with lead-in and finish.
- `logSampleTick()` stores no record past the cap. It requests the close with trailer reason 9
  (`LOG_CLOSE_PREALLOC_FULL`), and the existing finish rules apply: a Run log finishes at the
  first pass outside States 2 and 3. No write therefore extends the file in any state.
- A failed `preAllocate()` refuses the log instead of logging into a file that grows cluster by
  cluster.
- The firmware comments now give the measured record rate of section 3.2 (one record every
  second pass, about 854 records/s).

### 6.3 Open-time cost

The larger reservation can lengthen the Run-log open in Idle and the `truncate()` at close.
On FAT32, `FatPartition::allocContiguous()` writes one FAT entry per cluster, which is twice
the 32 MiB work. On exFAT, `ExFatFile::preAllocate()` sets one bitmap bit per cluster. The
free-space scan of both depends on how the card is filled and cannot be bounded from source.
The open stays in Idle and the finish of a Run log stays outside Run, so the added time does not
reach a Run. The open time with 64 MiB is `TODO(measure)`: read `openMs` from the `K` status
line or `rlog_open_ms` from the HIL frame on the first Run log after the flash.

### 6.4 Owner verification

A bench Run log of an FTP-75 replay (about 345 s) must show `loop_period_max_us` below 1 ms
after the first second of Run and a mean drive tick of 2000 us +- 0.05 us
(`tools/benchlog_analysis/scout_batch.py`, then the `pi-emulator-plan-analysis` skill). The
decoder must know close reason 9 before a capped log is decoded (`tools/decode_benchlog.py`
`CLOSE_REASONS`).

### 6.5 Review changes

The review of the change added the following rules.

- Only the Run logs and the manual `K 1` log reserve 64 MiB. The State-98 profile logs keep
  32 MiB (cap 195082 records, 228 s at 854 records/s), because the `R` profile start opens the
  file with a live motor command and the longest profile lasts 40 s.
- A Run log armed in Idle for longer than its cap (456.9 s at 854 records/s) ends in Idle, and
  the Run that follows is not logged. The firmware reports this condition: `rlog_err` 5
  (`RUNLOG_ERR_FULL`) in the HIL observation frame, `err=5 (preallocation full ...)` on the `K`
  line and one warning at the next Run entry. The next `L` in Idle acknowledges the cap and does
  not arm a new log.
- The close deadline of a Run log restarts at Run exit, so the finish after a long Run waits for
  a non-busy card like any other finish in Idle.
- A fault after the cap replaces trailer reason 9 with 5. A drain write failure after the cap
  replaces it with 6.
- A failed `preAllocate()` refuses a log that ran with stalls before this change. Log to a freshly
  formatted card that has contiguous free space.
- The HIL cap is 390.2 s at 1000 records/s, 40 s above the 350 s FTP-75 legs.
