# PLAN_SUMMARY - fw39-bench and fw39-ffoff, 2026-12-02

This summary covers two plans run on the vehicle Teensy with PiEmulator 1.2.0:

| Plan | Build | Steps | Time |
|---|---|---|---|
| `fw39-bench` (this folder) | fw v39 FF-on bench build (`BENCH_TEST 1`, `USE_DRIVE_FEEDFORWARD 1`, `FC_CHARGE_ALLOWED 0`) | 13, plus 8 stopped attempts of step 11 | 13:43-14:43 |
| `fw39-ffoff` (`../plan_fw39-ffoff_20261202_145223/`) | fw 1039 FF-off build | 3 | 14:52-15:01 |

The image carries WQ-073 Look-Ahead Fallback Unlatch and WQ-080 Run Log Preallocation; `FW_VERSION` stays 39.

The baseline is `../plan_fw39-bench_20261201_203437/`, run on the image without those fixes. Every number below is in `PLAN_FINDINGS.md`, sections 1.1-1.6. The analysis used the skill `pi-emulator-plan-analysis` with six agents. Two of them derived the I2C stall mechanism independently. The orchestrator verified the `ff_bits` sequences, the stall times and the `pollAg105()` code path.

## 1 Step x criterion verdicts

| Step | Purpose (queue item) | Ran as | Criterion results | Classification of FAILs |
|---|---|---|---|---|
| 01 idle-rates-nolog | WQ-049 Idle, log off | Idle | loop 1752.16 Hz | - |
| 02 idle-rates-log | WQ-049 Idle, log on | Idle | loop 1746.50 Hz; log open 104-144 ms (was 81 ms) | WQ-082 grid FAIL: a 110 ms laptop stall (tool) |
| 03 exact-tick-log | WQ-076 shakedown; WQ-049 Run, log on | FFL-18 | `ff_bits` PASS; D-623 PASS (0.103 frame, 0 hold); drive tick 1999.92-1999.98 us | first-Run VESC boot stall 5.287 s at +12 A, identical to 12-01 (rig / test design) |
| 04 exact-tick-nolog | WQ-049 Run, log off | FFL-18 | loop 1696-1698 Hz, share 848-849 Hz, drive 500.0 Hz | - |
| 05 ripple-ff | WQ-064 ripple and ramp, FFL-18 | FFL-18 | step 1.276 s / 0.93 %; launch 9.5247 A; 1x transfer = \|C\| within 0.6 %; D-623 **FAIL** (2.388 at 59.608 s), 0.21 elsewhere | one 51 ms I2C stall (board) |
| 06 ripple-fb | WQ-064 in-build A/B, fw v38 law | **fw v38 law** (31 > 23 > 22) | WQ-073 acceptance PASS; equal to FF-off; hold-rule vibration gone (HP I_cmd 1.110 -> 0.060 A) | - |
| 07 ftp75-ff | WQ-064 D-623, ticks at hold | FFL-18 | D-623 **FAIL** (2.477; 26 hold ticks); WQ-080 owner line **FAIL** (51 ms passes, mean tick 2003.31 us); launch PASS | 11 I2C stalls (board); 2 laptop send gaps (tool) |
| 08 ftp75-drop10 | WQ-064 lost frames | FFL-18 | 14 hold ticks for 1365 lost (model 14 / 1364) PASS; WQ-080 owner line PASS (862 us, 1999.997 us); D-623 1.070 once | one 62.4 ms laptop gap (tool) |
| 09 step-22 | WQ-064 step 29, fw v38 law | **fw v38 law** | WQ-073 PASS; equal to FF-off; step-29 wording NOT TESTABLE | undershoot 0.64 m/s from a VESC brake cut-out (rig) |
| 10 la-fallback | WQ-064 fall-back under faults | FFL-18 | D-146 / D-149 PASS on every point (clear +40.7 ms, a_ref 0 to cutoff, edges 0.055 A); D-623 outside window 0.407 | corner doublet -3.86 / +2.67 A remains (33-byte path, report-only) |
| 11a-h live-simple | WQ-077 | aborted at cycle t = 0 (8 of 8) | FAIL | emulator defect (node 2-tuple + 15.6 ms clock); fix in 1.2.1, not in the exe |
| 11 live-simple (RL0258) | WQ-077 | **fw v38 law** (fresh boot) | acceptance PASS; HP I_cmd 2.346 -> 0.260 A | patched node (SHA mismatch); EMS asked battery-only, the clamp sent 0.16 |
| 12 live-sweep | WQ-077 | fw v38 law | acceptance PASS; tracking 0.017 | sweep clipped to about 0.41-0.60 at 0.28 A load (test design) |
| 13 live-sdp | WQ-077 | fw v38 law | acceptance PASS; laptop stall max 93.9 ms (margin 206 ms to SAFE) | same 0.16 as step 11 (test design) |
| FF-off 01 ripple | WQ-064 reference | fw v38 law (12) | equal to 06; 1x = \|C\| within 1.9 % | first-Run VESC stall 3.14-8.25 s (rig) |
| FF-off 02 FTP-75 | WQ-064 reference | fw v38 law | 818 us, 1999.995 us; RMS error 0.01573 m/s | - |
| FF-off 03 step-22 | WQ-064 reference | fw v38 law (12 > 4) | WQ-073 clear on the FF-off image too | same VESC brake cut-out |

The emulator's strict `packet_rate_verdict` reads FAIL on every non-fault step; it measures laptop send-time jitter. Under the WQ-082 grid rule, 17 of 24 folders PASS, 3 WARN and 4 FAIL, all on laptop stalls (section 1.6). No packet-rate FAIL is a board result.

## 2 Headline findings, ranked

1. **Firmware defect (new): `pollAg105()` blocks the loop for 51 ms when an I2C transaction times out.**
   - The telemetry gate runs a Wire read of the Ag105 every ~21 ms, even while the charger is unpowered (`teensy_controller.ino:8322-8323`, `:18436-18439`).
   - Occasionally the transaction hits the Teensy Wire library's 50 ms timeout instead of a microsecond NACK: 12 times in 2190 s of logs, 11 of them in RL0246.
   - Each event blocks `detectFaults()` for 51 ms and loses about 25 drive ticks.
   - On FFL-18 each event resets the phase clock (|e| 2.2-2.5 frame) and gives a one-tick I_cmd doublet of up to +6.15 A.
   - This is the only reason D-623 and the WQ-080 owner line fail on steps 05 and 07.
   - **Correction:** the Ag105 was removed for these runs, and nothing is attached to the bus apart from the MB 10 kOhm pull-ups. Every poll addresses an absent device. A normal poll NACKs fast; the rare 51 ms passes are bus-busy or arbitration timeouts on the open lines (noise pickup plausible, unverified).
   - The blocking-Wire defect class carries into WQ-043 (FR-07 already requires a non-blocking I2C engine).
   - The mechanism has medium-high confidence: two agents derived the timing independently, and the duration matches the library constant. What holds the bus is unverified.
2. **WQ-073 works on hardware, and the vibration is gone.**
   - Every 22-byte step after a 33-byte step cleared the latch at the third packet (in Idle, or 40.7 ms into the step-10 window).
   - Each such step ran the fw v38 law from Run entry and is equivalent to the FF-off build: launch currents agree to 4 decimals.
   - The 12-01 hold-rule vibration is gone: high-passed I_cmd 1.11 -> 0.06 A on the ripple profile and 2.35 -> 0.26 A on live FTP-75.
   - WQ-073's owner acceptance is met.
3. **WQ-080 works for the SD mechanism.**
   - Four logs of about 345 s show no stall past 228 s, with maximum passes of 817-862 us and a mean drive tick of 1999.997-1999.998 us.
   - Cost: the Idle log open grew from 81 to 111 ms.
   - Close reason `prealloc_full` is untested (it needs a Run over 457 s).
4. **FFL-18 against the fw v38 law on the bench (WQ-064, now with the FF-off reference).**
   - On the ripple profile FFL-18 cuts ramp error from 37-55 to 0.4-4.3 mm/s, post-ramp overshoot from 9-10 % to 0.3-0.5 %, and step overshoot from 7.0-7.4 % to 0.93 % (HIL: 1.62 %).
   - On FTP-75 the RMS speed error improves by only 1.8 % (0.01545 against 0.01573 m/s). HIL showed 39 %.
   - FFL-18 adds the D-138 standstill launch step (0 -> 9.525 A in one tick, peak 11.5 A) and ripple at the unsmoothed ramp corners. At constant setpoint it adds nothing.
   - The 25 Hz ripple criterion is not discriminating on this rig: the run-to-run spread is 11 %.
   - Session drift confounds the energy figures.
5. **Rig findings.**
   - A VESC brake cut-out: under -12 A from 2 m/s the motor coasts for about 0.5 s while `V_rgn` peaks, likely the VESC `l_max_vin` cut. This sets a 0.54-0.64 m/s undershoot on step-22, against 0.16 m/s in the HIL model.
   - The first Run after every boot sits for 5.29 s at +12 A while the VESC boots (03 and FF-off 01). The firmware has no VESC-ready gate.
   - After a fresh boot MOT_PWR is open in Idle (`switch_state` 35) and closes at Run entry.
6. **Emulator.**
   - The drive_cycle node crash is deterministic, not ~30 %: 3.0 s is exactly 192 steps of the 15.625 ms clock. It hit 8 of 8 attempts.
   - The fix (bd96b15, 1.2.1) is not in the exe yet; steps 11 and 13 ran a laptop-patched node.
   - Laptop whole-process stalls of up to 375 ms occur, mostly at step start in Idle. In Run the worst is 93.9 ms on a completed step and 280 ms on an aborted one.
   - The sender still does not catch up after a stall.
7. **Live EMS comparison.** Simple and SDP were again the same experiment: at SoC 0.97-0.91 both asked for battery-only or 0.16, and the clamp sent 0.16 to both. The EKF SoC drop is 0.9-2.0 times the coulomb drop.

## 3 Not settled by this plan

- What holds the I2C bus. Settle it with a Wire return-code and duration counter in `pollAg105()`, or a logic analyser on pins 18/19 during a 350 s FTP-75. A logging-off long Run would exclude SD.
- A D-623 close on a full FTP-75 with no board stall. Step 08 shows a stall-free log is possible on this image.
- The D-149 a_ref hold while the loop runs on a ramp. Only the HIL WQ-083 leg covers it; every bench clear happened in Idle or at constant setpoint.
- WQ-080 `prealloc_full`: needs a Run over 457 s.
- WQ-081 owner acceptance: needs a rebuilt 1.2.1 exe.
- Distinguishing simple from SDP: needs SoC below about 0.75 or `--share-override`. The sweep needs a higher hold speed.

## 4 Routing (proposed)

| Item | Route |
|---|---|
| `pollAg105()` I2C stall | firmware orchestration: on fw v39 skip the Ag105 poll while it cannot answer (absent / no power path) and bound the Wire timeout; make the WQ-043 non-blocking I2C engine (FR-07) the permanent fix and add a Wire error counter |
| WQ-073, WQ-080 owner halves | owner acceptance met for WQ-073; WQ-080 met on the SD mechanism, with RL0246 failing on the I2C stall (firmware orchestration to rule and archive) |
| WQ-049 | figures unchanged within 0.05 %; add the 2026-12-02 rows and the 64 MiB open cost to `docs/loop_period_measurement.md` |
| WQ-064 | FF against FF-off results to `docs/drive_ff_prototype.md` and the thesis modeling session; D-138 launch step; ramp and ripple criteria on estimated speed |
| VESC brake cut-out, first-Run boot stall | `bench-incident` or an operator ruling; VESC configuration check (`l_max_vin`, fault stop time) |
| WQ-081 | rebuild 1.2.1; correct the "about 30 %" in the item (deterministic) |
| WQ-082 | rule text: anchor choice, WARN/FAIL mapping, designed gaps; mean-tick bound as a summed deviation < 1 tick |
