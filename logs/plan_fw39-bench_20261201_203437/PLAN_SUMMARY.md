# PLAN_SUMMARY - fw39-bench 2026-12-01

Plan `fw39-bench` (PiEmulator 1.2.0) on the vehicle Teensy, fw v39 bench build (`BENCH_TEST 1`, `USE_DRIVE_FEEDFORWARD 1`,
`FC_CHARGE_ALLOWED 0`), 13 steps plus one aborted attempt, 20:34-21:10. Detail and every number: `PLAN_FINDINGS.md`.
Analysis: skill `pi-emulator-plan-analysis`, six agents, load-bearing claims checked against the BLGs by the
orchestrator.

## 1 Step x criterion verdicts

| Step | Purpose (queue item) | Ran as | Criterion results | Classification of FAILs |
|---|---|---|---|---|
| 01 idle-rates-nolog | WQ-049 Idle, log off | Idle | loop 1751 Hz | - |
| 02 idle-rates-log | WQ-049 Idle, log on | Idle | loop 1746 Hz; log costs ~1.9 us per pass | - |
| 03 exact-tick-log | WQ-076 shakedown; WQ-049 Run, log on | FFL-18 (latch sets here) | ff_bits PASS; D-623 PASS (0.165 frame, 0 hold); drive tick 1999.96 us PASS | ~5 s motor stall at +12 A on the first MOT_PWR close (VESC boot, unconfirmed) |
| 04 exact-tick-nolog | WQ-049 Run, log off | FFL-18 | share 848 Hz, drive 500 Hz | - |
| 05 ripple-ff | WQ-064 ripple and ramp, FFL-18 | FFL-18 | D-623 PASS (0.416, 0 hold); launch pulse PASS; step 1.288 s / 0.91 % | - |
| 06 ripple-fb | WQ-064 in-build A/B, fw v38 law | **FFL-18 hold rule** | A/B invalid | test setup (look-ahead latch) |
| 07 ftp75-ff | WQ-064 D-623, ticks at hold | FFL-18 | phase \|e\| max 1.039 **FAIL**; 0 hold ticks PASS; launch pulse PASS; ramp error -6.8 mm/s FAIL | phase: SD Run-log stalls (instrument); ramp: yardstick on estimated speed |
| 08 ftp75-drop10 | WQ-064 lost frames | FFL-18 | phase max 1.019 FAIL; 8 hold ticks for 1365 lost PASS | SD Run-log stalls |
| 09 step-22 | WQ-064 step 29, fw v38 law | **FFL-18 hold rule** | hold-rule reference PASS (no pass below 1.2 m/s); fw v38 law NOT TESTABLE | test setup (latch) |
| 10 la-fallback | WQ-064 fall-back under faults | FFL-18 (path latched) | no path change, edges 0.03 A PASS; D-623 outside window PASS | one -5.13 A doublet at a dropped ramp-corner frame (also on HIL, unscored) |
| 11a live-simple | WQ-077 | aborted at cycle t=0 | FAIL | emulator tool defect (drive_cycle node 2-tuple) |
| 11 live-simple | WQ-077 | **FFL-18 hold rule** | acceptance PASS | drive results invalid (latch); EMS asked battery-only, clamp sent 0.16 |
| 12 live-sweep | WQ-077 | **FFL-18 hold rule** (constant 1.0 m/s, little effect) | acceptance PASS; stair tracking median error 0.000 | sweep clipped to 0.39-0.60 at 0.30 A load |
| 13 live-sdp | WQ-077 | **FFL-18 hold rule** | acceptance PASS | same constant 0.16 as step 11; 220 ms laptop stall, 80 ms from SAFE |

The emulator's `packet_rate_verdict` FAIL on 11 steps is laptop send-side jitter and is not a board result (section
1.6 of the findings).

## 2 Headline findings, ranked

1. **Firmware: the FFL-18 look-ahead latch survives Idle on the bench build.** `checkPiWatchdog()` clears it only in
   States 2/3, so after the first 33-byte step every 22-byte step of the boot ran FFL-18 under the 22-byte hold rule
   (steps 06, 09, 11-13). On sub-a_max ramps this path drives I_cmd between +12 A and -7 A at the frame rate (50 Hz on
   the profiles, 20 Hz on live EMS) and slows the motor during a commanded acceleration (up to 0.31 m/s on step 06;
   acceleration RMS error 0.41-0.43 m/s on the live FTP-75 runs against 0.017 m/s with look-ahead). This is the first
   bench measurement of the `drive_ff_prototype.md` section 10.5 hazard, and it is larger than predicted. WQ-073
   (D-146) is the fix in the queue; until then 22-byte steps need a fresh boot.
2. **Firmware: Run logs longer than ~228 s stall the loop for 4-43 ms every 4 MiB.** The 32 MiB
   `LOG_PREALLOC_BYTES` lasts 228 s at the real 854 records/s (the `.ino` comment assumes ~880 Hz / 3.7 min). Past
   it, SdFat file extension stalls block `detectFaults()`, drop ~10 drive ticks per stall and cause every D-623
   phase-bound violation of steps 07 and 08.
3. **Measurement: the loop runs at ~1700-1750 Hz (565-600 us), not ~880 Hz.** The ~1136 us figure is the Run-log
   record spacing (one record every second pass). The mean drive tick is 2000 us as implemented (1999.93-1999.99 us),
   in intervals of 3-4 passes (~1774 / ~2341 us). The share loop runs every second pass, 845-850 Hz in Run, 15 %
   below its 1 kHz design rate; SD logging lowers it by 0.2-0.3 %.
4. **FFL-18 on hardware with a clean link:** D-623 holds outside the stall windows (max 0.21-0.42 frame, 0 hold
   ticks; 8 hold ticks for 1365 lost frames against the model's 14 for 1364); launch pulses 28.0-28.8 mA against the
   model's 27.0 / 25.4 mA; the drive law's hold response matches |C(f_rot)| within 0.9 %.
5. **Emulator defects:** the drive_cycle node's 2-tuple returns crash ~30 % of live starts under Python 3.12's 15.6 ms
   Windows clock; the sender does not catch up after a stall; the strict packet verdict is unachievable from Windows
   (a replacement rule is proposed); live steps cannot exercise an EMS that asks for battery-only above SoC ~0.75
   because of the 0.16 share clamp; there is no stall instrumentation.
6. **Bench state:** the battery fell from 8.11 to 7.84 V at rest and reached 7.68 V under load in step 13. Recharge it
   before further live FTP-75 steps. The FC channel is a ~10 V bench supply; no H-20 result is in this plan.

## 3 Not settled by this plan

- Every FF 6.6 comparison against the FF-off build (fw 1039): run plan `fw39-ffoff`.
- A fw v38-law baseline on 22-byte frames: a fresh power cycle before any 33-byte frame, or WQ-073.
- A D-623 close on a full FTP-75: a Run log that stays inside its preallocation (larger `LOG_PREALLOC_BYTES`, or a
  cycle under 228 s), or Ricky's ruling that stall-induced excursions do not count.
- Simple vs SDP strategy behaviour: needs a SoC at which the policies use the FC, or `--share-override`.

## 4 Routing (proposed, not yet done)

| Item | Route |
|---|---|
| WQ-049 figures | `docs/loop_period_measurement.md` (verdict paragraph in findings 1.1); WQ-049 / WQ-050 wording "one or two passes" is stale |
| Latch survives Idle | raise WQ-073 Look-Ahead Fallback Unlatch; plan order or reboot in `test_plans.json` meanwhile |
| Run-log preallocation stalls | new firmware item (prealloc size vs log length; stall budget during Run) |
| WQ-064 results | `docs/drive_ff_prototype.md`, thesis modeling session; FF 6.6 step 17 ruling on stall-induced excursions |
| drive_cycle node, sender catch-up, verdict rule, stall logging, clamp limit | emulator items (WQ-076 / WQ-077 follow-ups) |
| Step 03 first-Run motor stall | `bench-incident` if Ricky confirms a VESC boot latency |
| Ramp-corner doublet (step 10, HIL unscored) | HIL `la_faulted_ramp_smooth` window past 6.0 s |
