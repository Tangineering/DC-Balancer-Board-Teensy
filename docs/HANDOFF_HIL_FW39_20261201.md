# Handoff: fw v39 HIL campaign (WQ-062 Fw39 HIL Campaign, run 2026-11-30 to 2026-12-01)

This document records the results of the fw v39 hardware-in-the-loop (HIL) campaign for the thesis writing and
modeling work. The campaign ledgers under `HIL Results/` are not under version control, so this document is the
committed record of every number that the thesis cites. Each number names its report folder, leg, window and
source.

The campaign has three goals (D-141 HIL Campaign Goals Fw39): to show that simple EMS strategies run safely on the
firmware, to validate the firmware generally, and to supply HIL results for the thesis. The EMS strategies are not
evaluated against one another. The FC-charging legs wait for fw v40 (D-143 FC Charging In Fw40). The campaign runs
no replay entry (D-144 Replay Suite Deprecated).

## 1. Device, firmware and tooling

| Item | Value |
|---|---|
| Board | HIL Teensy 4.1 (the vehicle Teensy is outside the scope of this campaign) |
| Firmware | fw v39 with WQ-068 Feedforward Measurement Logging, built from main `c24e4ca`; FW_VERSION 39, BENCH_TEST 0, HIL_SIM 1, USE_ETHERNET 1, USE_DRIVE_FEEDFORWARD 1, FC_CHARGE_ALLOWED 0; hex sha256 `0f4939d9fbdb21b0...`; code 337112 B, RAM2 188576 B |
| Observation frame | 65 bytes (WQ-068; bytes 0-16 as the 18-byte frame, 47 bytes of loop timing, FFL-18 phase clock, look-ahead receive count and Run-log state appended) |
| Tooling | main `d18ed10` / `ec78147` (identical tools) for Block A, A-sdlog and Block C; main `0015aed` (WQ-069 Pack Floor HIL Legs and WQ-070 Look-Ahead Grid Sampling) for every later block |
| Simulator plant | M_EFF 3.54873559723 kg; constants_hash `4d17587457e0afb8...` (moved from `4749d0ab...` only by the WQ-067 FTP75S_* scenario constants) |
| Pi command stream | 22-byte packets on the 20 ms deadline grid (WQ-066, 50.00 packets/s); 33-byte look-ahead packets on the 20 ms grid, sampled at the grid times (WQ-070) |
| Board reboot | 2026-11-30 23:03, by a re-upload of the identical hex (section 3.1) |

## 2. Report folders

Table 1 lists every report folder of the campaign. The folders are under `HIL Results/` of this repository.

**Table 1.** Report folders.

| Block | Folder | Tooling | Legs and result |
|---|---|---|---|
| A (superseded partial) | `hil_report_20261130_200312` | `2b8d0b9` | Paused after soc-depletion; pre-WQ-066 cadence; superseded by the Block A re-run |
| A | `hil_report_20261130_223358` | `d18ed10` | 25 slots: 16 PASS, 4 FAIL, 5 SKIP. The legs from exact-tick onward ran after the first look-ahead traffic of the boot; the four look-ahead legs are superseded by A2b |
| A-sdlog | `hil_report_20261130_225118` | `ec78147` | steady with SD logging ON: PASS |
| C (defect record) | `hil_report_20261130_225210` | `ec78147` | 5 PASS, 5 FAIL; every leg ran FFL-18 because of the board defect of section 3.1. Not valid as fw v39 EMS evidence |
| C (clean) | `hil_report_20261130_230538` | `ec78147` | 8 PASS, 2 FAIL |
| A2a | `hil_report_20261130_231911` | `0015aed` | soc-depletion, handoff-sag, fw26-clamp-sweep: 3 PASS |
| C-ftp75 | `hil_report_20261130_232631` | `0015aed` | The four FTP-75 EMS legs: 3 PASS, 1 FAIL |
| D | `fw39_campaign/blockD/` | `0015aed`; thesis launcher at thesis main `67a146aa` (no change since `647526cc`) | Four power-share profiles, all completed, no latch |
| B FF-off | `hil_report_20261130_235401` | `0015aed` | ems-drive-cycle, drive-ripple-meas, drive-ripple-force, ems-ftp75-smooth: 4 PASS |
| A2b | `hil_report_20261201_000356` | `0015aed` | exact-tick, lookahead-fallback, share-step, purge-dip: 4 PASS |
| B FF-on and SD A/B pair | `hil_report_20261201_000559` | `0015aed` | drive-ripple-meas-ff, drive-ripple-force-ff, ems-drive-cycle-ff, sd-log-ab-meas-ff, ems-ftp75-smooth-ff: 4 PASS, 1 FAIL |

Each folder holds `HIL_FINDINGS.md` (the per-run analysis) and, after the report-analysis pass, one subfolder per
run (`scenario_<leg>_hifi/`) with the CSV, sidecar, events file and figures. Block B is split across two folders
(FF-off and FF-on); the thesis compares FF off against FF on per leg, so the split does not affect that comparison.
Every leg of every folder after the reboot ran with the intended feedforward path: ff_bits bit0 is 0 on every
State-2 row of every 22-byte leg, and 1 on every State-2 row of every look-ahead leg.

No leg in the campaign had a host stall: the worst tick gap is 20.9 ms (the MPC solve on ems-ftp75-mpc), against
the 250 ms tripwire.

## 3. Board defect and classified FAILs

### 3.1 Board defect: the FFL-18 look-ahead latch survives the HIL warm reset

`driveFfLa_seen` and `driveFfLa_laSeen` are set and latched when a valid 33-byte frame arrives (`.ino` 8771, 8780)
and are cleared only in `checkPiWatchdog()` (`.ino` 8626-8627), which runs only in State 2 and 3.
`hilWarmReset()` resets no `driveFf*` state. After the first look-ahead leg of a boot, every later 22-byte leg
therefore runs FFL-18 with the FINDING A hold rule (`.ino` 14541-14552) in place of the fw v38 feedback law. On a
setpoint ramp without look-ahead, a_ref then alternates at 50 Hz and holds the motor current at the 12 A rail for
about 2 ms at each frame edge.

In `hil_report_20261130_225210`, every State-2 row of all ten legs carries ff_bits 0x1F. On ems-y-b30-v3 the first
region-4 frame edge (about 16.00 s) put I_fc to 1.4108 A at 16.021562 s and 1.4609 A at 16.022028 s, above the
single-sample LIMIT_I_FC_MAX 1.4 A, and OC_FC latched at 16.023457 s. The same leg in the clean re-run
(`hil_report_20261130_230538`, ff_bits 0x16) passes with no fault.

The trigger is specific to the HIL warm reset. The pulse mechanism itself is reachable on the vehicle if the Pi
falls back to 22-byte packets during a cruise. The firmware fix (clear the three `driveFfLa_*` fields in
`hilWarmReset()`, with a host test) and the vehicle question (should FFL-18 un-latch after a number of consecutive
22-byte packets?) are with the owner. The campaign worked around the defect: the board was rebooted, all 22-byte
legs ran before any look-ahead leg, and the suite now carries the check `ff_path_clean` (WQ-070), which fails a
22-byte leg if ff_bits bit0 is set in any State-2 frame.

### 3.2 Classified FAIL list

Table 2 classifies every FAIL of the valid folders. None is a board defect.

**Table 2.** Classified FAILs.

| Folder | Leg | Check | Class | Basis |
|---|---|---|---|---|
| 223358 | comm-loss | fault_allow_only | Simulator artefact | The standing pre-charged-node SOFT-start after the warm reset; link latch 5.252766 s, OC_FC latch 7.513049 s, equal to the earlier campaigns within the 1 ms tick phase |
| 223358 | handoff-sag | fault_allow_only (UV_BATT) | Stale expectation | First run on fw v30 or later: the soc0 0.70 pack under the 1.5 A step settles 43 mV under LIMIT_V_BATT_MIN 7.4 V and latches after 999 ms. Fixed by WQ-069 (soc0 0.90); passes in A2a |
| 223358 | fw26-clamp-sweep | signal_sweep_r02_mdac_bt_clamped_hi | Stale expectation | The 2.5 s window inset opens on the fw v39 drive law's post-rail recovery (mdac_bt 5868 at 16.500 s, under the 5804 pin by 16.575 s); the clamp holds on 3500 of 3500 ticks. Fixed by WQ-069 (inset 4.0 s); passes in A2a |
| 223358 | lookahead-fallback | la_faulted_ramp_smooth | Simulator artefact | The look-ahead stimulus was sampled at the jittered send time, and FFL-18 turned the frame disagreement into one-tick pulses of about 1 A. Fixed by WQ-070; 0.0375 A in A2b |
| 223358 | lookahead-fallback | fw39_ff_phase_error | Scoring defect | All 180 violations were in the declared 22-byte fallback window. Fixed by WQ-070; 0.4835 in A2b |
| 230538 | ems-dp-replay | signal_dp_fc_current_railed | Stale expectation | Peak I_fc 0.8820 A, identical to campaign II; the 0.95 A floor belongs to the retired DP table (the H-20 table commands a 0.625 rail) |
| 230538 | ems-mpc | signal_mpc_share_prediction | Simulator artefact | The known planner HOLD gap (I-18 MPC Release Preview): an in-band command under a standing FC-only arm; the firmware holds FC-only by design, and the planner predicts a two-source split. Peak 0.3740 (campaign II 0.3743) |
| 232631 | ems-ftp75-mpc | signal_mpc_share_prediction | Simulator artefact | The same HOLD gap on FC-selected arms; peak 0.4903 (campaign II 0.4905); the largest unarmed error is 0.29927, identical to campaign II |
| 000559 | drive-ripple-force-ff | ripple_step_settle | Scoring defect | FFL-18 settles at a first band entry of 1.251 s (prediction 1.235 s); the 1x force ripple crest lifts the 1.65 % hump to 2.35 % and briefly leaves the 2 % band, so the last-exit settle reads 1.601 s. The prediction starts the ripple at phase 0 |

In addition, soc-depletion in `hil_report_20261130_223358` passed only on its SoC arm, because the pack started at
7.4 V, under the 7.8 V UV_BATT arm threshold. WQ-069 fixed it; A2a gives the UV_BATT reading.

## 4. Results for the thesis writing requirements

The items below follow section 4.5 of `docs/hil_campaign_plan_fw39.md`.

### 4.1 W1: drive ripple (09R `tab:hil-fw37-ripple`)

Legs drive-ripple-meas (0.020 m/s) and drive-ripple-force (1.0 N), FF off in `hil_report_20261130_235401` and FF on
in `hil_report_20261201_000559`; holds 1.0 / 1.5 / 2.2 / 2.7 m/s, 1x current lock-in from the suite's ripple scan.
Both paths identify the repo law at 4 of 4 holds (law sha256 prefix `bd68a3b258b34410`).

**Table 3.** Current 1x lock-in (A); prediction from `tools/drive_ripple.py` on the repo law.

| Hold (m/s) | meas FF off | meas FF on | meas prediction | force FF off | force FF on | force prediction |
|---|---|---|---|---|---|---|
| 1.0 | 0.6535 | 0.6561 | 0.6543 | 0.7035 | 0.7047 | 0.7027 |
| 1.5 | 0.6362 | 0.6384 | 0.6371 | 0.4568 | 0.4571 | 0.4560 |
| 2.2 | 0.5976 | 0.6005 | 0.5991 | 0.2929 | 0.2924 | 0.2923 |
| 2.7 | 0.5652 | 0.5669 | 0.5663 | 0.2256 | 0.2252 | 0.2252 |

Every value is within 0.3 % of its prediction (FF off and FF on). The fw v39 values read 0.5 to 2.0 % above fw v37
(0.6407 / 0.6244 / 0.5871 / 0.5548 A and 0.7002 / 0.4524 / 0.2900 / 0.2234 A) because the drive law was
re-synthesized at the new mass (WQ-051).

### 4.2 W2: step 0 to 2.0 m/s (09R step)

The step is inside the ripple legs (t = 55 s). Settling is the last exit from the 2 % band of v_true.

**Table 4.** Step settling and overshoot.

| Leg | FF off: settle / overshoot | FF on: settle / overshoot | FF on prediction |
|---|---|---|---|
| drive-ripple-meas | 1.845 s / 8.55 % | 1.229 s / 1.62 % | 1.225 s / 1.67 % |
| drive-ripple-force | 1.800 s / 9.02 % | 1.601 s / 2.35 % (first band entry 1.251 s; one-revolution average 1.256 s / 1.65 %) | 1.235 s / 1.57 % |

The FF-off predictions are 1.820 s / 8.67 % (meas) and 1.835 s / 9.09 % (force); fw v37 measured 1.82 s and
8.59 / 9.18 %. With FF on, the force-leg settle depends on the ripple phase at the overshoot (section 3.2); the
one-revolution average is the comparable figure. With FF on the motor current is at the 12 A rail for 0.820 s
(meas) and 0.812 s (force), against a prediction of 0.824 s.

### 4.3 W3 and W4: the 58 s cycle

Leg ems-drive-cycle (share 0.5). Run-window RMS speed error: v_actual - cmd_v_sp over State 2 at t >= 2 s,
52 000 ticks.

- FF off (`hil_report_20261130_235401`): **0.010568 m/s** (fw v37 0.0106). Peak |I| 5.248 A. Minima V_bus 15.601 V,
  V_batt 7.783 V, V_fc 12.745 V. Run exit to Idle at 55.002 s; post-grace fault union none.
- FF on (`hil_report_20261201_000559`): **0.005165 m/s (-51.1 %)**. Cruise-entry overshoot +1.44 % -> +0.03 % at
  1.5 m/s and +1.31 % -> +0.003 % at 2.0 m/s. Peak |I| 10.825 A, which is the FFL-18 launch pulse (section 4.9).
- The ems-drive-cycle profile contains no 0 to 1.2 m/s step (it ramps 0 -> 1.5 -> 2.0 -> 0 m/s). The plan's 12.6 %
  overshoot came from pi-silence. On fw v39, FF off, pi-silence (`hil_report_20261130_223358`, ff_bits 0x16) peaks at
  1.35061 m/s at 3.907 s against the 1.2 m/s setpoint: **+12.55 %**.

W4 asks for W1 to W3 with FF on: the FF-on columns of Tables 3 and 4 and the FF-on bullet above. The stimuli are
the bench stimuli (the ripple scenarios were not re-tuned).

### 4.4 W5: power-share profiles (09R `tab:hil-power-share`; modeling M3)

Folder `HIL Results/fw39_campaign/blockD/`, run 2026-11-30 23:51:10 to 23:53:13, 20 s between runs, following
thesis `modeling/docs/HIL_POWER_SHARE_PROCEDURE.md` sections 2 to 5. The dry run printed the timeline, battery Rs
0.0300 Ohm / R1 0.0000 Ohm (profile), simulator M_EFF 3.54873559723 kg and `--lookahead off --csv`. Every
`.meta.json` has status completed and `pi_lookahead` false; every `.firmware.json` has fw_version 39, bench_test 0,
battery rs_ohm 0.03 / r1_ohm 0 / origin profile, simulator m_eff_kg 3.54873559723 / lookahead off. No run latched
(no 0x8000 after 2 s); ff_bits 0x16 in Run; worst overrun 1.2 to 3.1 ms.

**Table 5.** Share 0.75 window (10.5 to 11.0 s, means) and the battery minimum (3.5 to 12.5 s).

| Profile | I_fc (A) | I_batt (A) | Total (A) | Delivered share | V_bus (V) | V_batt minimum |
|---|---|---|---|---|---|---|
| Low | 0.1758 | 0.1250 | 0.3008 | 0.5844 | 15.8184 | 7.8419 V at 6.304 s |
| Typical | 0.7079 | 0.2359 | 0.9438 | 0.7500 | 15.7917 | 7.8091 V at 8.836 s |
| Intermediate | 1.2500 | 0.7508 | 2.0008 | 0.6248 | 15.7092 | 7.7519 V at 9.396 s |
| Max | 1.2500 | 2.7008 | 3.9508 | 0.3164 | 15.5450 | 7.6637 V at 12.385 s |

The totals match the M3 plateaus (0.300 / 0.943 / 2.000 / 3.950 A). On Low the battery stays at the 0.125 A
conduction floor; on Intermediate and Max the fw v26 FC current ceiling holds I_fc at 1.25 A. The comparison with
the governed model (procedure section 6 and the section 7 bands) is not done here; it belongs to the modeling
session. The files are not yet in the thesis folder `modeling/data/hil-logs/power-share/`; procedure section 5
covers that step.

### 4.5 W6: MPC governor-model error

Leg ems-mpc in `hil_report_20261130_230538` (FFL-18 off). Per-decision error between the planner's predicted and
the delivered stage share: at most 0.0018 from 8 to 40 s, and 0.088 to 0.165 on the low-load 0.85 stages from 41.5
to 53.6 s. After the FC-only re-arm at 54.3464 s and the in-band step to 0.7625 at 54.6403 s, the residual is
0.3736 / 0.3740 / 0.3578 on three consecutive decisions (peak 0.3740 at the 56.680 s decision; campaign II 0.3743).
The plan quotes an open-loop maximum of 0.219; this run's residual of 0.374 does not support that figure, which
needs a recheck before use. The closed-loop median of the plan (1e-5) was not recomputed.

### 4.6 W7: full-plan suite and the three readings

- The fw v39 plan has 57 slots; this campaign executed every fw39-class leg across the folders of Table 1. Folder
  tallies are in Table 1; Table 2 classifies every FAIL; there is no board defect among the valid folders, and one
  board defect in the firmware state handling (section 3.1).
- **Drained-pack UV_BATT** (`hil_report_20261130_231911`, soc-depletion, soc0 0.82, 300 s): first UV_BATT bit
  238.339411 s, latch 0x8002 / State 99 at **239.33909 s** (the WQ-069 offline prediction was 239.34 s).
- **FC cut count on ems-ftp75-sdp** (`hil_report_20261130_232631`): **0 FC_BUS falls in t = [205, 295] s**. Over the
  whole run there are 2 FC_BUS falls, both selector arms (3.004207 s at 0.0576 A; 125.104248 s at 0.0997 A), and no
  r-based cut. Campaign II counted 69 in the window and 78 over the run. This is the first board validation of the
  fw v29 share-span fix: on every 0.15-commanded tick of the window the applied MDAC ratio sits on the DROOP_R_MIN
  rail, and the delivered FC share is 0.1741 (median).
- **Injected purge dip** (`hil_report_20261201_000356`, purge-dip): sensed V_fc 1.0 V for 10.005 to 10.195 s on a rail
  armed at 12.86 V; the transient UV_FC bit is set on 199 ticks (10.002 to 10.200 s; required 180 to 220); zero ticks
  in 10.4 to 12.5 s; no latch.
- W7 has no fw v39 replay counts (D-144): the campaign runs no replay entry.

### 4.7 W8: UV_BUS dwell trace (09R `fig:hil-uvtrace`)

Leg v-bus-sense-offset in `hil_report_20261130_223358` (12 s, 1 ms frames).

- Probe 1 (8 ms excursion, must not latch): the bare 0x0100 bit holds from 5.001032 to 5.009074 s (8.042 ms), then
  clears; no latch. Window 4.990 to 5.030 s.
- Probe 2: first 0x0100 bit at 8.001311 s; latch 0x8100 / State 99 / error_code 9 at 8.021062 s; first-bit-to-latch
  **19.751 ms**. Window 7.990 to 8.040 s.
- The thesis figure of 19.61 ms (campaign II) uses the same first-bit-to-latch definition. The sag leg of the same
  folder reads 19.412 ms. The run-to-run spread is one 1 ms tick of phase.

### 4.8 W9, W10 and W11

- **W9 (run verdict):** across the valid folders every FAIL is classified in Table 2, and none is a board defect.
  The campaign found one board defect in the firmware state handling (section 3.1), which a reboot and the leg
  order worked around.
- **W10 (host tick rate):** achieved rate 999.8 to 999.9 Hz on every analyzed leg (0.01 to 0.02 % below 1 kHz). The
  HIL main loop is unpaced: about 2.95 to 2.97 us per pass in Run (WQ-072 Loop Counter Unwrap; ems-drive-cycle
  2.948 us FF off and 2.949 us FF on, drive-ripple-meas 2.971 us FF off and 2.973 us FF on). The realized main-loop
  period of fw v39 comes from hardware, not from HIL. The earlier frame loop means of 8 to 22 us were aliases of the
  u8 loop_seq, which wraps after about 0.77 ms at this rate.
- **W11 (host tests at the flashed commit `c24e4ca`):** run_tests 6290, run_tests_bench 732, run_tests_hil 6556,
  run_tests_encoder 51, all 0 failed; Python stdlib 2842 and numpy 3636 passed.

### 4.9 Feedforward (FF section 7.3) and the launch pulse

- ems-ftp75-smooth (WQ-067, first board run): RMS speed error FF off **0.005925 m/s** (`hil_report_20261130_235401`)
  and FF on **0.003595 m/s (-39.3 %)** (`hil_report_20261201_000559`). FF-off peak |I| 5.306 A at 282.65 s. The FF-on
  global peak 10.792 A at 25.42 s is a launch pulse; the FF-on cycle-body peak was not isolated.
- FFL-18 health on the FF-on legs: fw39_ff_phase_error maximum 0.0863 to 0.0994 frame on the short legs and 0.4510
  on ems-ftp75-smooth-ff (at the leg's worst host gap of 8.873 ms), 0 frames at the hold; look-ahead receive rate
  49.98 to 50.00 Hz; drive-tick mean 2000.0 us.
- **Launch pulse.** Every exit from the zero cutoff at standstill under FFL-18 steps the motor current from 0 to
  9.5247 A in one tick and peaks at 10.8 A for about 40 ms. 9.5247 A x K_F 0.75379 = 7.180 N = DRIVE_FF_M_EFF x
  DRIVE_FF_A_MAX (7.097 N) + the Coulomb sign ramp (0.08 N): the shaper seeds from v_actual = 0 while the setpoint is
  already about 0.07 m/s (V_SP_ZERO_THRESH), so the reference is rate-limited at 2 m/s^2 for about 35 ms. The
  behaviour is described in `docs/drive_ff_prototype.md` section 2 item 4. It doubles the peak current on the cycle
  and FTP-75 legs. Whether to seed the shaper at the cutoff threshold is a modeling decision (D-138).

### 4.10 Other readings

- **Drive tick (WQ-050), first board score:** exact-tick, 6001 ticks, 1999.8 us on the board clock, driveTickLast_us
  mean 2000.0 us, no pause or gap (`hil_report_20261201_000356`).
- **Look-ahead fallback:** with FFL-18 the fallback to 22-byte packets and the return produce motor-current steps of
  0.0008 A and 0.0011 A (bound 0.10 A); the faulted ramp's largest one-tick change is 0.0375 A (bound 0.50 A)
  (`hil_report_20261201_000356`).
- **Share step at 2.7 m/s:** share 0.5 -> 0.7 at 13.4 s; I_fc rises by 0.1579 A over 12.4 to 15.4 s; the speed stays
  at 2.7000 m/s minimum through 13.4 to 18.3 s (`hil_report_20261201_000356`).
- **SD logging (WQ-068):** rlog_open_ms 32 and rlog_close_ms 33 on sd-log-ab-meas-ff (HL0002.BLG, 63 780 records, 0
  dropped); rlog_open_ms 35 on A-sdlog (HL0001.BLG; the 10 s leg ended before the close was reported). The blocking
  open is a 35 ms main-loop stall in Idle (board_us step of 35 083 us), which `loop_period_max_us` does not show.
  Logging changes no control behaviour: drive tick 2000.0 vs 2000.0 us, lock-ins within 0.32 %, step settle
  1.2292 vs 1.2293 s; the loop mean rises from 2.973 to 3.308 us per pass (+0.335 us, +11 %), the loop maximum
  from 97 to 99 us (WQ-072 Loop Counter Unwrap; the earlier 12.5 vs 21.6 us were aliases of the u8 loop_seq).
- **EMS strategies run safely (goal 1):** in the clean Block C (`hil_report_20261130_230538`) and C-ftp75, no leg has
  a fault in Run; peak I_fc is at most 1.1993 A (ems-sdp, under the 1.25 A ceiling); the hydrogen totals repeat
  campaign II within 0.06 % on the SDP, Y, FTP-75 5050 / sdp / dp legs (1 % on ems-y-b00-v1).

## 5. Results for the thesis modeling requirements

- **M1 (= W1 to W4):** sections 4.1 to 4.3 and 4.9. Both paths ran: FF off on 22-byte packets
  (`hil_report_20261130_235401`) and FF on with 33-byte packets (`hil_report_20261201_000559`). The 1 kHz CSVs carry
  `current` (i_cmd), v_actual, v_true, cmd_v_sp and the WQ-068 frame fields. The BLG v10 loop period from hardware is
  outside the scope of HIL.
- **M2 (= W6 to W8):** sections 4.5 to 4.7.
- **M3 (= W5):** section 4.4; the CSV, `.meta.json` and `.firmware.json` of each profile are in
  `HIL Results/fw39_campaign/blockD/`.

## 6. Open items

1. Firmware: clear `driveFfLa_count`, `driveFfLa_seen` and `driveFfLa_laSeen` in `hilWarmReset()`, with a host
   test (section 3.1). Owner question: should FFL-18 un-latch on the vehicle after consecutive 22-byte packets?
2. Suite: make `predict_step()` phase-aware or score the settle on a one-revolution average (drive-ripple-force-ff).
3. Suite: re-derive the ems-dp-replay 0.95 A floor from the H-20 table (about 0.85 A), as queued since campaign II.
4. Tools: I-18 MPC Release Preview (a source-aware planner HOLD state) closes the ems-mpc and ems-ftp75-mpc FAILs.
5. Suite: on lookahead-fallback the phase-error bound has a margin of 0.017 frame at 8 ms late.
6. Firmware observability: `loop_period_max_us` does not show the SD-open stall; loop_seq is u8 and wraps after
   about 0.77 ms on the HIL loop (the scorer unwraps it since WQ-072, using `loop_period_max_us` as a bound).
7. Plan: the W3 row cites a 0 to 1.2 m/s step that ems-drive-cycle does not contain (section 4.3); W6's 0.219 figure
   needs a recheck (section 4.5).
8. Modeling: the FFL-18 launch pulse (section 4.9).
