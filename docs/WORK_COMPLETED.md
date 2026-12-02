# docs/WORK_COMPLETED.md — archive of finished queue items

Items rotate here from `docs/WORK_QUEUE.md` when they are done (or deliberately
closed). Newest first. Each entry keeps its `WQ-NNN` ID and name and records **what
was done, why, and any deviation** from the item as written — the deviation
field is the important one: it is where the next session learns that the
plan met reality.

Entry template (copy verbatim; keep every heading even when the answer is
"none"):

```markdown
### WQ-NNN <Name> — <title as it stood in the queue>

- **Closed:** YYYY-MM-DD · **Outcome:** done | done-with-deviations | closed-wontdo | superseded-by WQ-MMM
- **Executed by:** <role> on <model>, plus <reviewer role / model, …> when any · **Round:** <orchestration round id, if any>
- **Commits / PR:** <hashes or PR link on the branch>

**What was done.** Two to six sentences. Name files and functions touched.

**Why.** The context the item carried, in one or two sentences, plus anything
learned during execution that changes the reasoning.

**Deviations.** What differs from the item's scope or acceptance text, and
why. "None" if none. A dropped sub-scope goes here AND becomes a new queue
item if it is still wanted.

**Verification.** What was run and its result (test counts, regression-check results,
manual checks). Say "not verified" plainly where that is the truth.

**Follow-ups.** New `WQ-` IDs raised from this work, or "none".
```

---

## Entries

### WQ-084 No-Run Leg Scoring — Stop two fw39 checks failing legs that never enter Run or Idle by design

- **Closed:** 2026-12-02 · **Outcome:** done-with-deviations
- **Executed by:** implementer on Opus, orchestrator final review on Opus · **Round:** round-20261202-1
- **Commits / PR:** 39d1e3e, merged in cac7580

**What was done.** `tools/hil_plant_sim.py` gained `scenario_requests_run(meta)`. It is True for an `ems` strategy or for a non-MODE_SAFE `mode_cmd` in the `pi_timeline`. It also gained `scenario_reaches_idle(meta)`, which reads a new scenario key `reaches_idle`, set to False on `scp-inrush` only. `resolve_sd_log()` no longer arms such a leg under `--sd-log on`. `tools/run_hil_suite.py` moves the two checks into `leg_log_and_path_checks()`:
- `ff_path_clean` is scored only on legs that request Run, and a Run leg with no State-2 frame still FAILs.
- `sd_log_opened` is skipped on legs that never reach Idle.
- Each skipped check leaves an INFORMATIONAL note.

Tests are in `tools/test_wq084.py` (24 tests).

**Why.** The campaign `HIL Results/hil_report_20261202_072837_fw39r2` (fw39 plan, `--sd-log on`) failed seven legs on `ff_path_clean`, because those legs never request Run, and failed `scp-inrush` on `sd_log_opened`, because it latches State 99 before Idle. None of these was a board finding.

**Deviations.** The idle-reach rule needed a new scenario key (`reaches_idle`), because no existing field records that `scp-inrush` latches before State 1. The run-request rule uses existing keys only, and a test pins the 8 no-Run scenarios. HIL docs were not updated: the implementer did not own them.

**Verification.** Re-judging the campaign offline (the implementer's `rejudge.py`) moved it from 51/60 to 57/60 PASS. The seven `ff_path_clean` FAILs and the `scp-inrush` `sd_log_opened` FAIL cleared, and no other verdict changed (the remaining FAILs are the standing `comm-loss` OC_FC, `ems-dp-replay` and `drive-ripple-force-ff`). On merged main the stdlib suite gave 3036 passed / 101 skipped / 2 xfailed. Under numpy, test_wq084 + test_hil_fw39 + test_run_hil_suite gave 878 passed / 1 xfailed. No rig run of the fixed judge yet.

**Follow-ups.** Parking lot: Scenario Docs Reaches Idle (document `reaches_idle` and the two rules in `docs/HIL_SCENARIOS.md` / `docs/HIL_USER_MANUAL.md`).

---

### WQ-083 Lookahead Fallback Ramp Leg — Add a HIL leg that drops to 22-byte packets mid-ramp and scores the WQ-073 clear

- **Closed:** 2026-12-02 · **Outcome:** done-with-deviations
- **Executed by:** implementer on Opus, correctness-lens reviewer on Sonnet, orchestrator rig run and final review on Opus · **Round:** round-20261202-1
- **Commits / PR:** 74069f9, 56d1100 (review fixes), merged in 3c90c27; b5b200e (orchestrator: constants_hash exclusion)

**What was done.** `tools/hil_plant_sim.py` gained the scenario `lookahead-fallback-ramp`: FF on, hold-5050, a 0 -> 2.0 m/s ramp at 0.5 m/s^2 from 3 s, a 22-byte window 5-9 s (it starts at 1.0 m/s), 33-byte frames again from 9 s, a zero setpoint at 14 s and Run exit at 17 s. The constants are `LA_FALLBACK_RAMP_*`. `tools/run_hil_suite.py` registers the leg in the fw39 plan. Its checks are `la_fallback_latch_clears`, `la_fallback_latch_stays_clear` and `la_fallback_ffl18_kept` (`judge_la_fallback_bits()`), plus the PROVISIONAL no_step bound `la_fallback_ramp_no_step` (5.10-9.5 s, 0.25 A). `tools/drive_ripple.simulate_profile(la_fallback_clear=3)` models the WQ-073 clear and the a_ref hold; the default None leaves every existing caller unchanged. `tools/hil_sd_log.py aref-hold` scores `ff_a_ref == 0` offline from the HL card log. Tests are in `tools/test_wq083.py` (50 tests). Docs: blocks in `docs/HIL_SCENARIOS.md` 12.12 and `docs/hil_campaign_plan_fw39.md` section 8.

**Why.** WQ-073 Look-Ahead Fallback Unlatch needed a HIL leg that drops to 22-byte packets mid-ramp. The existing `lookahead-fallback` window sits on a constant hold, where a_ref is 0 with or without the fix.

**Deviations.** (1) The no_step span starts 100 ms after the window start. The first two 22-byte frames still take the hold-rule pulse with WQ-073 (D-146 counts 3 packets), so the pulse is reported in the clear check's detail and is not scored. (2) The `ff_a_ref == 0` score is the offline `hil_sd_log.py aref-hold` command, because the observation frame carries no a_ref and the suite cannot read the card. (3) Review M1 widened the new clear bound from 60 to 80 ms (3 frames plus one frame of host phase); this is a new bound, not an existing tolerance. (4) The leg's scalar stimulus constants moved `constants_hash` (pinned by `test_wq068.py`), so the orchestrator excluded the `LA_FALLBACK_RAMP_` prefix (b5b200e). (5) The optional run against a pre-WQ-073 image (c24e4ca) was not done.

**Verification.** The HIL Teensy was flashed with main `acebc17`, and the leg ran with `--sd-log on` (`HIL Results/hil_report_20261202_wq083_ramp`): 1/1 PASS, no fault.
- bit3 cleared at 5.041 s, against the 5.00 s window start and the +80 ms bound.
- bit3 stayed clear on 3917 of 3917 frames, and bit0 stayed set on 8899 of 8899 frames to 14.00 s.
- The largest current step from 5.1 to 9.5 s was 0.0377 A, against a model value of 0.039 A and a bound of 0.25 A.
- The two pre-clear frames stepped the current by 8.589 A with no fault.

On merged main the stdlib suite gave 3036 passed / 101 skipped / 2 xfailed, and the numpy suite 3809 passed / 1 skipped / 3 xfailed (before WQ-084: test_wq084 is not in that run). The offline `aref-hold` card score is not verified, because it needs the HIL card pulled.

**Follow-ups.** Parking lot: Fallback Ramp Bound Calibration (replace the provisional 0.25 A / 80 ms / 100 ms values with measured ones and drop the provisional_note).

---

### WQ-075 MPC Release Preview — Make the MPC single-source release preview and HOLD state source-aware

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus (two passes); orchestrator review and HIL re-runs on Opus · **Round:** round-20261201-1
- **Commits / PR:** d026b9d, merged in 9562b48; 778d23b, merged in 38115d9

**What was done.** `tools/mpc_ems.py`: `MpcStrategy.decide()` stages the gate previews (`pre_bt_release` / `pre_fc_release`) as the survivor's deterministic total, without the TPM stochastic scale, and passes the scaled FC-only demand separately as billing (`pre_fc` on `Planner.solve()` / `delivery_table()`); the gate previews are also staged on `re_arm_ok` decisions. `ShadowGovernor.tick_to()` gained `charge_intent` (the fw v28 F1 disarm, which still runs on fw v39) and `window_ok`. Second pass: `MpcStrategy.__call__()` re-arms the shadow's battery-only start on the board's State 1 -> 2 edge. `tools/test_mpc_ems.py`: the defect-pinning test is replaced by five `test_wq075*` tests.

**Why.** D-147 MPC Release Preview Unparked: the thesis cites the MPC governor-model error, and on fw v39 the planner's single-source HOLD gap dominated it (ems-mpc 0.374, ems-ftp75-mpc 0.490). The cause was the stochastic scale on the release preview (stage-0 total 0.2840 A against the 0.25 A gate at a 0.0908 A standstill), not the bus law.

**Deviations.** (1) The ShadowGovernor change is beyond the two anchored functions; without it the hold kept a stale arm on ems-ftp75c-mpc. (2) The second pass fixed a pre-existing shadow gap the first pass exposed: the shadow disarmed on a State-1 power-up transient at 0.6 s and was never re-armed at Run entry, which the walk cannot see (it starts in State 2); the first HIL re-run (`HIL Results/hil_report_20261201_101903`) showed ems-mpc at 0.5158 from it. (3) ems-ftp75c-mpc was not re-run on HIL (not in the fw v39 campaign). (4) The campaign-I ftp75c post-window residual is not addressed.

**Verification.** Offline walks (agent): ems-ftp75-mpc max/mean 0.5038/0.1311 -> 0.2974/0.0292; ems-mpc 0.4255/0.0598 -> 0.1581/0.0280; ems-mpc-cross 0.3962/0.0662 -> 0.1454/0.0635; det and single unchanged. The 0.29927 unarmed ems-ftp75-mpc error is the same mechanism (a straddling FC-selected armed stage). Orchestrator: `tools/test_mpc_ems.py` 179 passed, 1 xfailed; agent stdlib 2870 / numpy 3648 passed. HIL (fw v39 + WQ-071/074/078 image, `HIL Results/hil_report_20261201_105557`): all five MPC legs PASS; `signal_mpc_share_prediction` peaks ems-mpc 0.1580, ems-ftp75-mpc 0.1901, ems-mpc-cross 0.1394, ems-mpc-det 0.0418, ems-mpc-single 0.0328 (bound 0.30; fw v39 campaign before: 0.3740 and 0.4903 FAIL).

**Follow-ups.** Parking lot: Walk F1 Intent, Fw39 Charge Window Model, Re-Arm Onset Prediction, Shadow State-1 Ticking.

---

---

### WQ-078 Build Line Key — Print the firmware version and build flags on demand in Idle

- **Closed:** 2026-12-01 · **Outcome:** done
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261201-1
- **Commits / PR:** c02df21, merged in 720fd49

**What was done.** `teensy_controller/teensy_controller.ino`: `printBuildLine()` prints `[BUILD] fw=<FW_VERSION_LOGGED> BENCH_TEST=<0|1> HIL_SIM=<0|1> USE_ETHERNET=<0|1> USE_DRIVE_FEEDFORWARD=<0|1> FC_CHARGE_ALLOWED=<0|1>` as the first line of the State-1 `?` reply and after the State-98 `S` dump header. `test/test_wq078.h` (3 groups, 14 checks per target), registered in `test_main.cpp` and the Makefile DEPS. Revision blocks in ledger row 39 and the `.ino` changelog; `FW_VERSION` stays 39; the boot banner is unchanged.

**Why.** WQ-076 Laptop Pi Emulator review finding B1: the boot banner prints only in `setup()`, before a host opens the USB port, so the emulator could not confirm the flashed build before a run.

**Deviations.** None.

**Verification.** Agent and orchestrator (on main after the merge): run_tests 6356, run_tests_bench 798, run_tests_hil 6638, run_tests_encoder 51, all 0 failed, 0 warnings. Teensy 4.1 (agent): HIL flags code 338088, RAM1 variables 69796, 0 warnings; HIL_SIM 0 / USE_ETHERNET 1 / BENCH_TEST 1 code 334184, RAM1 variables 67620, 0 warnings. Host-captured reply: "[BUILD] fw=39 BENCH_TEST=0 HIL_SIM=0 USE_ETHERNET=1 USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0" then "Idle keys: ...". Not seen over a real USB port yet.

**Follow-ups.** None; WQ-076 parses the line.

---

---

### WQ-003 Feedforward HIL Legs — Run the HIL drive legs with the drive feedforward enabled

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** orchestration session on Opus (HIL runs and record); block B of WQ-062 by the HIL campaign session on Opus · **Round:** round-20261201-1
- **Commits / PR:** a54a556

**What was done.** The five drive legs ran on fw v39 with FFL-18 off (22-byte stream) and on (33-byte look-ahead): ems-drive-cycle, drive-ripple-meas and drive-ripple-force in WQ-062 block B (`HIL Results/hil_report_20261130_235401` / `hil_report_20261201_000559`), ems-y-b30-v1 off in `hil_report_20261130_230538`, pi-silence off in `hil_report_20261130_223358`, and both on in `hil_report_20261201_093332` (board image main `0103b6f`, flashed 2026-12-01). The figures are recorded in `docs/drive_ff_prototype.md` section 11, and section 7 item 5 is closed.

**Why.** The FFL-18 feedforward had no HIL measurement against the fw v38 law; the thesis W1-W4 rows need the comparison.

**Deviations.** One image with two command streams instead of two `USE_DRIVE_FEEDFORWARD` images: on fw v39 the 22-byte stream selects the fw v38 law, so the FF-off runs exercise the same law (recorded in the item's 2026-11-30 Updated line and in section 11.3). The hil-agent-analysis skill was not re-run on the two new folders; the figures come from the suite report and a direct CSV computation.

**Verification.** State-2 `ff_bits` 22 on every FF-off tick and 31 on every FF-on tick of the two new legs. 1x lock-in within 0.5 % between paths (band +/-15 %). Step overshoot FF on 1.62 % / 1.65 % / 1.22 % against FF off 8.55 % / 9.02 % / 12.55 % (meas / force / pi-silence), below the fw v38 figure on every step leg. RMS speed error ems-drive-cycle 0.010568 -> 0.005165 m/s; ems-y-b30-v1 0.043317 -> 0.036778 m/s. Both new legs PASS; pi-silence latches PI_TIMEOUT by design.

**Follow-ups.** None.

---

---

### WQ-074 Share Loop Rate Counter — Count share-loop and main-loop executions so their rate is measurable without SD logging

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261201-1
- **Commits / PR:** be4cc44, merged in 0103b6f

**What was done.** `teensy_controller/teensy_controller.ino`: u32 `loopPassCount` (+1 in `loopStatsOnLoopStart()`) and `shareExecCount` (+1 when `powerBalanceGated()`'s `rateLimitDue()` fires, that is per `powerBalance()` run); the drive count is the existing u32 `driveTickSeq`. USB key `#` in States 1, 2 and 3: `execRateKeyPoll()` peeks it in `loop()` before the state machine, and `execRateLineTick()` prints one line at the end of the pass when `Serial.availableForWrite() >= 192`: counts and the micros() window since the previous `#`, and the loop, share and drive rates in Hz. The State-98 `S` "Loop timing" section prints the totals and the same line on its own snapshot. `test/test_wq074.h` (7 groups), the mock's `Serial.peek()`, the Makefile DEPS line; revision blocks in ledger row 39 and the `.ino` changelog; `FW_VERSION` stays 39.

**Why.** Ricky asked to measure whether the about 880 Hz share-loop rate (1000 us `rateLimitDue()` gate on a 1136 us vehicle loop pass) changes with and without SD logging; the BLG only measures it with logging on.

**Deviations.** (1) Key `#`, not a letter: every letter is taken in State 98, and State 2 has no USB dispatch. (2) In States 2/3 a byte other than `#` at the head of the USB queue holds `#` back until Idle reads it (Run still leaves other bytes queued, as before). (3) The line prints at the end of a pass, so it adds its print time (at most 141 B) to that one loop period. (4) The agent also edited `test/mock_arduino.h` and `test/Makefile`. Orchestrator: the row-39 and changelog conflicts with WQ-071 were resolved by keeping both blocks.

**Verification.** Agent: 6342 / 784 / 6608 / 51 on its branch; a 300-pass Run with six `#` presses is identical pass for pass to the same Run without them. Orchestrator on main after merging with WQ-071: run_tests 6342, run_tests_bench 784, run_tests_hil 6624, run_tests_encoder 51, all 0 failed; Teensy 4.1 HIL compile code 337960, RAM1 variables 69796, 0 warnings; bench compile code 321576, RAM1 variables 64768, 0 warnings. Not flashed (no approval asked; the measurement runs on the bench Teensy from Ricky's laptop, WQ-049). Host sample line (scripted 1136 us pass, not a hardware figure): "rate: dt=681600us loops=600 share=600 drive=341 | loop=880.28Hz share=880.28Hz drive=500.29Hz".

**Follow-ups.** Loop Doc Rate Counters (parking lot). WQ-049 Loop Period Measurement no longer waits on this item.

---

---

### WQ-071 HIL Warm Reset Look-Ahead — Clear the look-ahead latch in hilWarmReset() so a 22-byte leg never runs FFL-18

- **Closed:** 2026-12-01 · **Outcome:** done
- **Executed by:** execution agent on Opus; orchestrator review, flash and HIL verification on Opus · **Round:** round-20261201-1
- **Commits / PR:** e36145f, merged in ee602a2

**What was done.** `teensy_controller/teensy_controller.ino`: the new helper `clearPiLookAheadLink()` holds the three stores `checkPiWatchdog()` made inline (`driveFfLa_count` 0, `driveFfLa_seen` / `driveFfLa_laSeen` false); the watchdog calls it unchanged, and `hilWarmReset()` (HIL_SIM only) calls it just before `haltMotorOutput()`, whose `resetDriveControlState()` then resets the FFL-18 phase clock and shaper and adopts FEEDBACK (`driveFfPathLast` false, `ff_bits` bit0 clear from State 0 on). `test/test_main.cpp`: HIL group `test_wq71_warm_reset_clears_lookahead_link` (16 checks). Revision blocks in ledger row 39 and the `.ino` changelog; `FW_VERSION` stays 39.

**Why.** WQ-062 Fw39 HIL Campaign Block C: every 22-byte leg after a look-ahead leg on the same boot ran FFL-18 on the FINDING A hold rule, which railed the motor at each 20 ms frame edge and latched OC_FC on `ems-y-b30-v3` (`HIL Results/hil_report_20261130_225210`); the campaign rebooted the board between leg groups to avoid it.

**Deviations.** None. Agent note: four older `.ino` comments still name only `checkPiWatchdog()` as the look-ahead clear site (none says "only"); left for a comment sweep.

**Verification.** Agent: run_tests 6290, run_tests_bench 732, run_tests_hil 6572 (+16), run_tests_encoder 51, all 0 failed and 0 warnings; mutation (call removed) gives 9 failures, all WQ-071 checks. Orchestrator on main after the merge: the same four counts from fresh scratch binaries; Teensy 4.1 HIL compile code 337176, data 112096, RAM1 variables 69732, RAM2 188576, 0 warnings (bench configuration per agent: code 320728, 0 warnings). Flashed on the HIL Teensy 2026-12-01 with Ricky's approval ("You can flash it"); the board booted to the State-0 HIL wait. Mixed-order run on one boot: `drive-ripple-meas-ff` (33-byte, `hil_report_20261201_091154`) PASS, then `ems-y-b30-v3` and `drive-ripple-meas` (22-byte, `hil_report_20261201_091303`): `ff_path_clean` 0 of 40702 and 0 of 58148 State-2 frames with `ff_bits` bit0; `ems-y-b30-v3` PASS with no faults (it latched OC_FC before the fix). `drive-ripple-meas` FAILed only `substep_resolution` (host ODE coarse on 0.142 % of ticks, threshold 0.1 %, while a firmware build ran on the same PC): a simulator-host artefact; its ripple 1x [0.654/0.637/0.599/0.566] A and `law: repo OK`.

**Follow-ups.** Look-Ahead Clear Comment Sweep (parking lot). WQ-073 Look-Ahead Fallback Unlatch no longer waits on this item.

---

---

### WQ-068 Feedforward Measurement Logging — Log and observe the fw v39 feedforward in Run, on the bench and on HIL

- **Closed:** 2026-12-01 · **Outcome:** done
- **Executed by:** orchestrated-feature round (implementer on Opus, test writer on Sonnet, integrity reviewer on Opus, correctness reviewer on Sonnet, orchestrator final review on Opus); owner half by Ricky (HIL rig, card pull) and the orchestration session on Opus · **Round:** round-20261130-5
- **Commits / PR:** d8e1005, 5e678cd, f6936ea, 2ba50b9, 2efc2e0, c429371, merged in c24e4ca; card logs committed under `logs/` with this archive

**What was done.** fw v39 revision (D-145): a Run-state BLG v10 log armed in Idle (bench State-1 key `L` -> `RLnnnn.BLG`; HIL 8-byte control frame 0xB7 -> `HLnnnn.BLG` with the run tag in header bytes 28-31), with open and finish held out of States 2/3; a 65-byte HIL observation frame (bytes 0-16 unchanged) that scores `fw39_drive_tick_wq055`, `fw39_ff_phase_error` and `fw39_lookahead_rx_rate`; per-leg `--sd-log` in `tools/hil_plant_sim.py` / `tools/run_hil_suite.py`, the A/B pair `drive-ripple-meas-ff` / `sd-log-ab-meas-ff`, and `tools/hil_sd_log.py` to correlate card files with report legs. The owner half: the A/B pair ran in WQ-062 Fw39 HIL Campaign, and the pulled HIL card (HL0001.BLG, HL0002.BLG) was decoded and correlated both ways.

**Why.** WQ-065 Fw39 Pending Check Wiring found that fw v39 could not log or observe its own feedforward in Run, so the three fw39 HIL checks stayed PENDING and the D-623 bench criterion of WQ-064 could not pass.

**Deviations.** None in the firmware or the tools. Card correlation note: `tools/hil_sd_log.py card --results "HIL Results"` reports NO MATCH for both files, because the sidecars sit three levels deep after `hil_report_analysis` moves each CSV into `scenario_<leg>_hifi/`; pointing `--results` at each report folder matches both. Recorded in the parking-lot entry Partner CSV Subfolder Lookup.

**Verification.** Agent half: firmware 6290 / 732 / 6556 / 51, stdlib 2842, numpy 3636, Teensy HIL compile 0 warnings (code 337112); flashed on the HIL Teensy 2026-11-30 with Ricky's approval. A/B (WQ-062, scored with the WQ-072 unwrap): drive tick 2000.0 us in both legs; loop mean 2.973 -> 3.308 us per pass (+0.335 us); loop max 97 -> 99 us; rlog open 32-35 ms, close 33 ms. Card (2026-12-01, `tools/decode_benchlog.py`): HL0001.BLG, fw 39, BLG v10, tag 0x3B47B3DA -> `hil_report_20261130_225118` leg `steady` (sidecar blg_name HL0001.BLG), 9340 records, dropped 0, close_reason disarm; HL0002.BLG, tag 0x228B902E -> `hil_report_20261201_000559` leg `sd-log-ab-meas-ff` (sidecar blg_name HL0002.BLG, records 63780 = card 63780), dropped 0, close_reason disarm. Both files carry the HIL_SIM flag bit. The 1000 us logger gate (the same `rateLimitDue()` gate as the share loop) realized a mean record interval of 1000.99 us (HL0001) and 1001.19 us (HL0002), that is 999.0 / 998.8 Hz.

**Follow-ups.** The `card` search depth joins the parking-lot entry Partner CSV Subfolder Lookup. WQ-064 Feedforward Bench Verification and WQ-003 Feedforward HIL Legs no longer wait on this item.

---

---

### WQ-070 Look-Ahead Grid Sampling — Sample the HIL look-ahead profile on the 20 ms grid and scope the phase-error check

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** f580bfa, merged in bcd26f5 via int-r5b, fast-forwarded to main at 0015aed

**What was done.** `tools/hil_plant_sim.py`: in look-ahead mode `PiCommander.tick()` samples each 33-byte frame at its deadline-grid time (`_la_due()`), covering EMS profile frames, the timeline walk, the +20/+40 ms peeks (rounded to 1 ns) and the fallback-window decision; the 22-byte look-ahead-off stream is byte-identical. `tools/run_hil_suite.py`: `fw39_ff_phase_error` excludes the declared 22-byte fallback windows (`_fw39_phase_scope()`), scores `x < X_HOLD` away from d >= 2 arrivals, and uses late_ms / 20 + 0.1 (never below 0.5) on delayed-frame legs; a new `ff_path_clean` check FAILs a 22-byte leg whose State-2 frames show `ff_bits` bit0 on a 65-byte board. One D-136 re-pin (`CAPTURED_STREAMS[("share-step", True)]`); docs in `docs/HIL_USER_MANUAL.md` section 8 and `docs/HIL_SCENARIOS.md` 12.11.

**Why.** WQ-062 Block A: `lookahead-fallback` FAILed `la_faulted_ramp_smooth` (1.1099 A, the jittered look-ahead sampling turned into one-tick FFL-18 pulses) and `fw39_ff_phase_error` (1.0975, all violations inside the 22-byte fallback window).

**Deviations.** (1) Added scope from the orchestrator: `ff_path_clean`, after the campaign found the FFL-18 look-ahead latch surviving `hilWarmReset()` (WQ-071). (2) ff_bits has no fallback bit, so the exclusion uses the sidecar's declared windows. (3) The late-frame bound applies to every frame of a delayed-frame leg. (4) The timeline peek rounding also fixed a pre-existing share-step mismatch (98 frames). (5) The optional `share_step_drive_held` floor was not done.

**Verification.** Agent: offline jittered-clock frame check 0 mismatches on exact-tick, lookahead-fallback and purge-dip; 22-byte streams byte-identical on 6 scenarios; targeted tests 166 + 92 passed. Orchestrator on the combined branch: 984 passed. Board (WQ-062 A2b, `HIL Results/hil_report_20261201_000356`, firmware c24e4ca, tooling 0015aed): exact-tick, lookahead-fallback, share-step and purge-dip all PASS; `la_faulted_ramp_smooth` 0.0375 A (bound 0.50 A); `fw39_ff_phase_error` 0.4835 on lookahead-fallback; `ff_path_clean` PASS on every 22-byte leg run after the reboot.

**Follow-ups.** The lookahead-fallback phase-error margin is 0.017 frame at 8 ms late (hand-off section 6 item 5).

---

---

### WQ-072 Loop Counter Unwrap — Unwrap the u8 loop_seq over long frame intervals in the HIL loop-mean scoring

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** 3c9abef, merged in 8a7205f

**What was done.** `tools/run_hil_suite.py`: `_unwrap_one()` and `_unwrap_loop_intervals()` unwrap each u8 `loop_seq` delta as dseq + 256k, keeping only candidates that satisfy the hard bound (n + 1) x `loop_period_max_us` >= d_us and taking the one nearest d_us / m0; an interval whose two nearest feasible candidates lie within 25 % of each other is skipped. m0 is seeded from the mean `loop_period_last_us` of the scored frames and refined on the short intervals; without that column the seed is the short-interval mean, and without any seed the old mod-256 sum is kept and marked PROVISIONAL. `_scan_obs_tail()` reports the census (`m0_us`, `n_unwrapped`, `n_bound`, `n_ambiguous`, `provisional`); `_judge_sd_log_ab()` prints it. Ten new test cases in `tools/test_wq068.py` fail on the previous code.

**Why.** The fw v39 HIL campaign (WQ-062) reported the SD-logging A/B loop means as provisional because `loop_seq` is u8.

**Deviations.** (1) The m0 seed is the mean `loop_period_last_us`, not the item's short-interval mean: the HIL loop runs at about 3 us per pass, so even 1 ms intervals wrap and a short-interval seed is itself aliased (it gave 12.44 us as "exact", which the loop-max bound proves impossible on 3,000-8,700 intervals per leg). (2) The feasibility bound was added. (3) The item's Context figures (8-22 us per pass) were themselves aliases. Orchestrator: the hand-off `docs/HANDOFF_HIL_FW39_20261201.md` (sections 4.8 W10, 4.10, 6 item 6) and the CLAUDE.md addendum were corrected to the unwrapped figures.

**Verification.** Agent: `tools/test_wq068.py` 88 passed; the 10 new cases fail against the old `run_hil_suite.py`. Orchestrator on main after the merge: `test_wq068.py`, `test_run_hil_suite.py`, `test_hil_fw39.py`, `test_hil_lookahead.py` 994 passed, 1 skipped. Re-scored campaign CSVs (read-only): sd-log-ab-meas-ff 21.619 -> 3.308 us (54617 of 54617 unwrapped, exact); drive-ripple-meas-ff 12.453 -> 2.973 us (2 of 53817 ambiguous); ems-drive-cycle-ff 12.079 -> 2.949 us; FF-off drive-ripple-meas 12.419 -> 2.971 us; ems-drive-cycle 12.229 -> 2.948 us. The SD-logging cost is +0.335 us per pass (+11 %), not +9.2 us; the drive tick is 2000.0 us in both legs.

**Follow-ups.** `_partner_csv()` looks for the A/B partner in the same directory, but `hil_report_analysis` moves each CSV into a `scenario_<leg>_hifi/` subfolder, so re-scoring an analysed report folder reports the A/B as not measured (parking lot: Partner CSV Subfolder Lookup).

---

---

### WQ-062 Fw39 HIL Campaign — Run the partial fw v39 HIL campaign and hand the results to the thesis

- **Closed:** 2026-12-01 · **Outcome:** done-with-deviations
- **Executed by:** HIL campaign manager session "HIL Campaign Fw39" (Opus; live analysis with `hil-agent-analysis`, Opus analysis agents); orchestration session on Opus (flash, tooling fixes, adjudication) · **Round:** round-20261130-5
- **Commits / PR:** hand-off `docs/HANDOFF_HIL_FW39_20261201.md` and the CLAUDE.md addendum (this archive commit); firmware flashed from `c24e4ca`; tooling `d18ed10` / `ec78147` / `0015aed`

**What was done.** The HIL Teensy was flashed with fw v39 + WQ-068 (`c24e4ca`, HIL configuration) with Ricky's approval, and the campaign of `docs/hil_campaign_plan_fw39.md` ran overnight 2026-11-30/12-01: Block A, A-sdlog, Block C, A2a, C-ftp75, Block D (the thesis power-share replay), Block B FF-off, A2b and Block B FF-on with the SD-logging A/B pair, eleven report folders listed in Table 1 of the hand-off. Every FAIL of the valid folders is classified (Table 2): simulator artefacts (comm-loss; ems-mpc and ems-ftp75-mpc, the planner HOLD gap of I-18 MPC Release Preview; the pre-WQ-070 look-ahead ramp), stale expectations (handoff-sag, fw26-clamp-sweep and soc-depletion, fixed by WQ-069; ems-dp-replay's retired 0.95 A floor) and scoring defects (the phase-error scope, fixed by WQ-070; drive-ripple-force-ff's phase-blind settle prediction). Headlines: the fw v29 share-span fix validated on the board (ems-ftp75-sdp 0 FC_BUS falls in [205, 295] s against 69 in campaign II); FFL-18 halves the ems-drive-cycle RMS speed error (0.010568 -> 0.005165 m/s) and cuts the 0 -> 2 m/s step overshoot from 8.55 % to 1.62 %; the drained-pack UV_BATT latch at 239.339 s; SD logging opens in 32-35 ms and closes in 33 ms with no drive-tick change. The hand-off carries per-requirement notes W1-W11 and M1-M3 with folder, leg, window and value.

**Why.** D-141 HIL Campaign Goals Fw39: simple EMS strategies shown to run safely, general firmware validation, and HIL results for the thesis.

**Deviations.** (1) A BOARD DEFECT was found: the FFL-18 look-ahead latch (`driveFfLa_seen` / `driveFfLa_laSeen`) survives `hilWarmReset()`, so 22-byte legs after a look-ahead leg ran FFL-18 (Block C, `hil_report_20261130_225210`, kept as the defect record; ems-y-b30-v3 latched OC_FC). The campaign rebooted the board (re-upload of the same approved image) and ran every 22-byte leg before any look-ahead leg; the fix is WQ-071 HIL Warm Reset Look-Ahead and the vehicle question Q-31 Look-Ahead Fallback Latch. (2) The campaign paused after Block A's first partial (`hil_report_20261130_200312`) for WQ-068 (D-145) and re-ran Block A whole. (3) Tooling changed between blocks: WQ-069 Pack Floor HIL Legs and WQ-070 Look-Ahead Grid Sampling, with three Block A legs re-run as A2a and four look-ahead legs as A2b. (4) Block B is split across an FF-off and an FF-on folder. (5) The four W7 FTP-75 EMS legs (C-ftp75) and an SD-logged steady leg (A-sdlog) were added. (6) The SD-logging A/B loop mean is provisional (u8 `loop_seq` wrap; WQ-072 Loop Counter Unwrap).

**Verification.** Report folders (all under `HIL Results/`): 223358, 225118, 225210 (defect record), 230538, 231911, 232631, `fw39_campaign/blockD/`, 235401, 000356, 000559 (dates 20261130 / 20261201); `HIL_FINDINGS.md` in each, `HIL Results/fw39_campaign/CAMPAIGN_NOTES.md` and `HIL_SUMMARY.md`. No host stall in any leg (worst tick gap 20.9 ms, an MPC solve). Host tests at the flashed commit: 6290 / 732 / 6556 / 51, stdlib 2842, numpy 3636. Not done here: the modeling comparison of the power-share replay (thesis procedure sections 5-6), the decode of the HIL card's BLG files (card pull, WQ-068).

**Follow-ups.** WQ-071 HIL Warm Reset Look-Ahead (firmware, needs a flash approval); Q-31 Look-Ahead Fallback Latch (owner); WQ-072 Loop Counter Unwrap (running); proposals for the owner: un-park I-18 MPC Release Preview; re-derive the ems-dp-replay floor from the H-20 table; a phase-aware `predict_step()` or a one-revolution settle; the FTP75S_ prefix in `CONSTANTS_EXCLUDE_PREFIXES`; `loop_period_max_us` not showing the SD-open stall; the FFL-18 standstill launch pulse (D-138, to the modeling session). WQ-003 Feedforward HIL Legs stays open for its `docs/drive_ff_prototype.md` record and the two legs not run with FF on (ems-y-b30-v1, pi-silence).

---

---

### WQ-069 Pack Floor HIL Legs — Make soc-depletion arm UV_BATT and keep handoff-sag above the pack floor

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** c394c18 (suite, tests, docs), 0015aed (plant-sim comments, orchestrator); merged in 97eb823 via int-r5b, fast-forwarded to main at 0015aed

**What was done.** `tools/run_hil_suite.py`: suite-side `SOC_DEPLETION_SOC0` "0.82", `SOC_DEPLETION_DURATION_S` 300.0 and `HANDOFF_SAG_SOC0` "0.90", each with its derivation. `FAULT_EXPECTATIONS["soc-depletion"]` now requires UV_BATT (`not_before_s` 13.0), with the SoC fall >= 0.05 as a second required signal (the any_of is gone, the threshold unchanged). handoff-sag appends `--soc0 0.90`; its `fault_allow_only` is unchanged. `_FW26_SWEEP_SETTLE_S` re-pinned 2.5 -> 4.0 s (D-136) from a measured recovery. Predictions came from replaying the Block A board's actuator words through the plant (bit-identical to the board at the old soc0) with the firmware's armed leaky dwell emulated. `tools/test_run_hil_suite.py` re-pinned and extended; `docs/HIL_SCENARIOS.md` entries for the three legs; stale `tools/hil_plant_sim.py` comments corrected by the orchestrator.

**Why.** The first fw v39 HIL Block A (`HIL Results/hil_report_20261130_223358`) found three stale expectations from the fw v30 battery limits and the fw v37-v39 drive law: soc-depletion started below the 7.8 V arm threshold and never latched; handoff-sag settled 43 mV under 7.4 V and latched UV_BATT; fw26-clamp-sweep's region-2 window opened on the drive law's post-rail recovery (5868 > 5804).

**Deviations.** (1) Added scope from the orchestrator: the fw26-clamp-sweep settle re-pin. (2) The inset is 4.0 s, not the campaign's suggested 3.5 s: the measured +/-2-code recovery ends at t0 + 3.69 s. (3) soc-depletion's latch is enforced through `require` + `not_before_s`, not a two-sided time window (the import-time bound assert uses the 120 s standalone duration).

**Verification.** Agent: `test_run_hil_suite.py` 818 passed, 1 skipped; `constants_hash` unchanged. Orchestrator on the combined int-r5b branch: `test_run_hil_suite.py`, `test_wq068.py`, `test_hil_lookahead.py`, `test_hil_fw39.py` 984 passed, 1 skipped. Board (owner-verifiable, WQ-062 Block A2a, `HIL Results/hil_report_20261130_231911`, firmware c24e4ca, tooling 0015aed): soc-depletion PASS with the UV_BATT latch at 239.33909 s (predicted 239.34 s) and the dwell start at 238.339 s (predicted crossing 238.34 s); handoff-sag PASS with the lowest V_batt 7.6552 V at 23.998 s (predicted 7.655 V), no fault; fw26-clamp-sweep PASS, 66 of 66 checks.

**Follow-ups.** None.

---

---

### WQ-067 Fw39 FTP-75 Drive Leg — Add the smoothed 50 Hz FTP-75 drive leg of the fw v39 campaign plan

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Sonnet; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** 9364a69, merged in 6be545f (integration branch int-r5, fast-forwarded to main at 8f071da)

**What was done.** `references/drive_cycles/FTP75_smoothed_50Hz_3.5mps.csv` (16651 rows at 0.02 s, 0-333 s, peak 3.5 m/s, sha256 `f8e34bd3...`), generated by the new `tools/gen_ftp75_smooth_profile.py` (`--check`), a stdlib port of the thesis `drive_cycle_profile(.., 0.02, "ma_centered")` from the committed `ftpcol.txt`; it meets the thesis step-3 criteria (end 333 s; max difference to `UDDS_trimmed_3.5mps.csv` 0.025463 m/s against 0.026). Source: thesis `7e55521a`, `FF_RIPPLE_FIRMWARE_HANDOFF.md` section 7.3.1. Legs `ems-ftp75-smooth` (22-byte, FF off) and `ems-ftp75-smooth-ff` (`pi_lookahead`, FF on), `hold-5050`, 343 s, opt-in `--with-ftp75`, class fw39, provisional expectations. `docs/HIL_SCENARIOS.md` section 12.9; plan section 4.2 row. New `tools/test_hil_ftp75_smooth.py` (18 tests).

**Why.** `docs/hil_campaign_plan_fw39.md` section 4.2 lists the smoothed FTP-75 leg for thesis 10R; WQ-061 had not added it.

**Deviations.** (1) `piecewise()` in `tools/hil_plant_sim.py` gained a bisect path for an `IndexedProfile` (outside "registry and profile data"): a linear scan of 16651 points at 1 kHz risked host stalls; plain lists keep the old path; equality tested. (2) D-136 re-pins of the `FTP75_SCENARIOS` size (5 -> 7), the plan counts and the scenario pins. (3) The profile is held at 0.0108 m/s after 333 s (the thesis centred average), below the 0.07 m/s cutoff. (4) Orchestrator: the agent's section 12.8 collided with WQ-065's and became 12.9; the orchestrator fixed the stale plan counts (section 7), the prerequisite statuses and the Block C soc-band rows, and added the provenance row.

**Verification.** Orchestrator on main at 8f071da: stdlib tools suite (`.venv_hil`, `pytest tools/ --ignore=tools/test_figures.py`) 2770 passed, 98 skipped, 2 xfailed (2748 before the round; +22 = the round's new tests); numpy suite (miniforge, `pytest` in tools/) 3564 passed, 1 skipped, 3 xfailed. No firmware changed: firmware targets and the Teensy compile not re-run. Not run: the HIL rig. Agent: offline runs of both legs (16841 22-byte packets; 17150 33-byte frames, next1/next2 equal to the profile at +20/+40 ms); 1675 + 480 + 217 targeted stdlib tests passed.

**Follow-ups.** Smooth-leg calibration (measured bands for v_actual peak, RMS speed error, current ripple, and the FF-on versus FF-off comparison) belongs to the WQ-062 Fw39 HIL Campaign analysis.

---

---

### WQ-066 Pi Command Cadence Grid — Put the 22-byte HIL Pi command stream on the 20 ms grid

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** bab2273, merged in 96d129a (integration branch int-r5, fast-forwarded to main at 8f071da)

**What was done.** `PiCommander.tick()` in `tools/hil_plant_sim.py` advances the next send by one period for both streams and re-anchors only after a whole missed period. Offline `ems-drive-cycle` with the look-ahead off: 2900 packets over 57.98 s = 50.000 /s (48.6-48.7 before). The timing of 42 registered scenarios changes (every `pi_timeline` / `ems` leg without `pi_lookahead`), and the thesis launcher `run_power_share_hil.py` (thesis HEAD `7e55521a`) uses the same path. Re-pins under D-136: the `DEFAULT_OFF_STREAM` digest (499 -> 500 packets) in `tools/test_hil_lookahead.py`; the cadence assertion in `tools/test_hil_fw39.py` tightened to 1000 +/- 1 over 20 s, plus `test_22_byte_cadence_reanchors_after_a_gap`. `docs/HIL_USER_MANUAL.md` section 8.5.

**Why.** WQ-061 found the 22-byte stream re-armed from the wall-clock host tick (48.6 frames/s) while the 33-byte stream ran on the 20 ms grid.

**Deviations.** (1) The section 8.1 "byte-identical" sentence and the section 8.2 cadence sentence of `docs/HIL_USER_MANUAL.md` were left as they were (append-only rule); section 8.5 states that it supersedes them. (2) Orchestrator: the merge was held until the campaign paused; the partial Block A folder `hil_report_20261130_200312` (main 2b8d0b9) is the only campaign data at the old cadence.

**Verification.** Orchestrator on main at 8f071da: stdlib tools suite (`.venv_hil`, `pytest tools/ --ignore=tools/test_figures.py`) 2770 passed, 98 skipped, 2 xfailed (2748 before the round; +22 = the round's new tests); numpy suite (miniforge, `pytest` in tools/) 3564 passed, 1 skipped, 3 xfailed. No firmware changed: firmware targets and the Teensy compile not re-run. Not run: the HIL rig. Agent: `test_hil_lookahead.py`, `test_hil_fw39.py`, `test_hil_plant_sim.py` 891 passed (stdlib), 925 passed (numpy).

**Follow-ups.** The two stale sentences of `docs/HIL_USER_MANUAL.md` sections 8.1 and 8.2 are rewritten when the section is next edited (WQ-068 owns the file this round). The thesis modeling session is told that power-share replays now run at 50.00 Hz (with the WQ-062 hand-off).

---

---

### WQ-065 Fw39 Pending Check Wiring — Score the three PENDING fw v39 HIL checks from BLG v10 data

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator review on Opus · **Round:** round-20261130-5
- **Commits / PR:** 3169f76, merged in 58999c7 (integration branch int-r5, fast-forwarded to main at 8f071da)

**What was done.** Route (b): a BLG v10 log cannot carry an FFL-18 Run on fw v39. `logSampleTick()` has one call site, inside `doState98()`; `K 1` exists only in State 98; `driveFfPathSelected()` requires `mainState != 98`; `tools/run_hil_suite.py` has no card fetch. The three records (`fw39_drive_tick_wq055`, `fw39_ff_phase_error`, `fw39_lookahead_rx_rate`) stay PENDING and their `needs` text carries the finding (`_FW39_PENDING_ROUTE`). `tools/test_hil_fw39.py` gains three tests that fail if a firmware change opens a logging path outside State 98, pointing back here. Docs: `docs/HIL_SCENARIOS.md` section 12.8, a WQ-065 block in `docs/HIL_USER_MANUAL.md`.

**Why.** WQ-061 Fw39 HIL Suite Readiness could only record the three checks PENDING; WQ-005 BLG Version 10 logs the fields, but no route reached them.

**Deviations.** (1) The agent could not edit the queue, so the item it proposed was raised by the orchestrator as WQ-068 Feedforward Measurement Logging (D-145 Feedforward Measurement Revision). (2) The finding also blocks the D-623 criterion of WQ-064 Feedforward Bench Verification on the bench (orchestrator reading, verified in the `.ino`); WQ-064 now depends on WQ-068.

**Verification.** Orchestrator on main at 8f071da: stdlib tools suite (`.venv_hil`, `pytest tools/ --ignore=tools/test_figures.py`) 2770 passed, 98 skipped, 2 xfailed (2748 before the round; +22 = the round's new tests); numpy suite (miniforge, `pytest` in tools/) 3564 passed, 1 skipped, 3 xfailed. No firmware changed: firmware targets and the Teensy compile not re-run. Not run: the HIL rig. Agent: `test_hil_fw39.py` 35 passed (both interpreters), `test_run_hil_suite.py` 814 passed.

**Follow-ups.** WQ-068 Feedforward Measurement Logging (scores the three checks from an extended HIL observation frame; re-pins the three WQ-065 tests under D-136).

---

---

### WQ-059 Latched Fault Telemetry — Send only latched faults to the Pi; keep transient bits on the SD log

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** orchestrated-feature round: implementer on Opus, test writer on Sonnet, integrity lens on Opus, correctness lens on Sonnet, orchestrator final review on Opus · **Round:** round-20261130-4
- **Commits / PR:** d11f1ae (firmware, tests, docs, signal table 2026-11-30B), merged in 7c628e2; bd57721 (rosbag skill note)

**What was done.** `teensy_controller/teensy_controller.ino`: a new `faultFlagsLatched` is set only in `triggerFault()`'s first-cause branch to `fault_bit | FAULT_ERROR` and cleared in `hilWarmReset()` beside `error_code`; `telemetryFaultFlags()` returns it with `FAULT_ERROR` forced in State 99; `sendTelemetry()` packs it at offset 53. The live `fault_flags`, every control and fault reader, the BLG record and the HIL observation frame keep the full live word. The State-99 line and the `S` dump print the live word and "(telemetry 0x..)". Layout, 58 B, checksum span and `TELEMETRY_VERSION` 4 unchanged. Signal table `references/FCHEV_Signal_Table_2026-11-30B.xlsx` (copied from 30A; 7 cells: four revision headers, Signal Table N22, Packet Format H22 with the latched-only meaning, Safety & Timeouts G13 stating S-11 unchanged), change log `docs/signal_table_changes_2026-11-30B.md`. Docs: PLAN.md section 6b row 53 and block 6b-WQ-059, ledger row 39 (WQ-059 block), the `.ino` changelog, `docs/HIL_USER_MANUAL.md` caveat (the frame word is the live word), comment notes in `tools/hil_plant_sim.py` and four `tools/rosbag_analysis/` scripts, the `rosbag-agent-analysis` skill's bag conventions, the `telemetry-protocol-v4` memory note. Tests: `test_wq59_purge_dip_not_in_telemetry`, `test_wq59_latched_cause_only`, `test_wq59_state99_force_and_prints`, `test_wq59_warm_reset_clears`, `test_wq59_hil_link_loss_latch`, `test_wq59_second_cause_same_pass`; `test_telemetry_v4_layout` re-pinned (D-136) through `triggerFault()` with a post-latch transient in the live word.

**Why.** D-142 Latched Fault Telemetry (answers Q-29 Pi Fault Bit Rule): the Pi's S-11 enters SAFE on any `fault_flags` bit, and since fw v30 the UV_FC bit is set as a transient on every H-20 purge dip, so a real Pi would stop a run at every purge.

**Deviations.** (1) The item's "row-38 rev line" was stale: the revision block is in ledger row 39 (fw v39 not flashed). (2) The telemetry word carries only the latching cause, not transient bits present in `fault_flags` at the latch tick nor later causes. (3) The signal-table revision is 2026-11-30B (a same-day second revision); its four header labels say 30B and fw v39, and the workbook was built by editing the copied zip (an openpyxl save drops the two charts). (4) The helper `telemetryFaultFlags()` feeds the packet and both serial prints. (5) Comment corrections outside the listed sections (two `.ino` comments that said transients reach telemetry).

**Verification.** Orchestrator on main at 7c628e2 (scratch binaries, Makefile flags, 0 warnings): `run_tests` 6013 passed, 0 failed; `run_tests_bench` 455 passed; `run_tests_hil` 6236 passed; `run_tests_encoder` 51 passed. Teensy 4.1: committed HIL configuration code 334296, RAM2 188576, 0 warnings; bench configuration code 318872, 0 warnings. Stdlib tools suite 2748 passed, 98 skipped, 2 xfailed; numpy `test_pi_bridge_v4`, `test_hil_plant_sim`, `test_mpc_ems` 1044 passed, 1 xfailed. Correctness lens: ten mutations (live word packed, latch outside the first-cause branch, latch copying `fault_flags`, missing clear, missing State-99 force, force in every state, `FAULT_ERROR` dropped, a `(uint8_t)` cast, BLG or HIL frame packing the latched word) all caught. Integrity lens: every State-99 entry goes through `triggerFault()` with a nonzero cause bit; no latch-like condition that reached the Pi before is lost; the Pi nodes under `references/EMS/` that gate SAFE on 0x8000 keep their behaviour, the older ones that SAFE on any bit now stop only on a real latch; 30B differs from 30A in exactly the listed cells. No HIGH or MED findings; the LOWs were applied. Not run: the Pi (it follows signal table 30B, D-140), the HIL rig, the bench.

**Follow-ups.** None new. WQ-062 Fw39 HIL Campaign no longer waits on this item.

---

---

### WQ-061 Fw39 HIL Suite Readiness — Prepare the HIL suite expectations and new legs for the fw v39 campaign

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; orchestrator merge and verification on Opus · **Round:** round-20261130-3
- **Commits / PR:** 8b7ec2d, merged in c71e426

**What was done.** `tools/run_hil_suite.py`: `FW39_LEG_CLASS` classifies all 57 scenarios as fw39, fw40 or dropped (an import-time assert covers the registry); `--plan fw39` turns fw40 and dropped legs into SKIP records with their reason and runs no replay entry (D-144); a `fw39` expectation key adds the drive-tick proxy (mean period from `current` changes, 2000 us +/- 2 %), the host look-ahead rate (50 Hz +/- 1 %) and no-step bounds, plus PENDING records `fw39_drive_tick_wq055`, `fw39_ff_phase_error` (D-623) and `fw39_lookahead_rx_rate`; the drive-ripple step is scored by settling and overshoot. `tools/drive_ripple.py`: a port of the FFL-18 shaper (`Ffl18Shaper`), `simulate_profile()` and `predict_step()`; calibrated on fw v37 (1.810 s / 8.81 % against the measured 1.82 s / 8.59 %); fw v39 predictions feedback 1.820 s / 8.67 % (meas), FFL-18 1.225 s / 1.67 %; ripple 1x currents unchanged by the feedforward. `tools/hil_plant_sim.py`: FF-on twins `drive-ripple-meas-ff`, `drive-ripple-force-ff`, `ems-drive-cycle-ff` (identical stimuli, W4) and new legs `exact-tick`, `lookahead-fallback`, `share-step` (0.5 to 0.7 at 2.7 m/s) and `purge-dip` (a sensed-only V_fc override, 1.0 V for 200 ms). The replay suite is marked deprecated in its headers and docs (D-144); nothing deleted. Docs: `docs/HIL_SCENARIOS.md` section 12, `docs/HIL_USER_MANUAL.md` sections 5 and 8, `docs/hil_campaign_plan_fw39.md` section 7 (classification) and the W7 statement. New `tools/test_hil_fw39.py`.

**Why.** D-141 HIL Campaign Goals Fw39 and D-143 FC Charging In Fw40: the partial fw v39 campaign (WQ-062) needs a fw v39 leg set, fw v39 expectations and the new legs before it can run.

**Deviations.** (1) Profile-end / SAFE rule aligned with the Pi bridge (thesis D-546 / D-547): the future slots are 0.0 in SAFE and outside an `ems_v_profile`; the present setpoint is unchanged (HIL_USER_MANUAL section 8.2). (2) The 33-byte look-ahead stream was 2.7 % slow (48.6-48.7 frames/s, re-armed from the host tick; on the model a phase error near 0.9 frame, past the D-623 bound); it now runs on a 20 ms deadline grid (50.00 frames/s). The 22-byte stream is byte-identical. (3) Classification: `ems-soc-band`, `ems-ftp75-socband` and `ems-ftp75c-socband` are fw40 (each needs FC-charge current), although plan block C listed `ems-soc-band`; `charge-regen`, `regen-harvest-true` and the regen-only ftp75c legs stay fw39 (under `HIL_SIM` `AG105_VBATN_ISOLATED` is 1 and regen is not FC charging); `mppt-tracking`, `drive` and the three alpha legs are dropped. (4) The WQ-055 drive-tick fields, the D-623 phase error and the board-side receive rate are PENDING (no HIL-visible channel until WQ-005 or WQ-011). (5) The `share-step` and `lookahead-fallback` bounds are provisional (model arithmetic). (6) The FTP-75 smoothed-file drive leg of plan section 4.2 was not added (not in the item's list). (7) WQ-060 tests re-pinned for the grid and the SAFE rule (D-136). (8) The model shows that a dropped frame followed by a late frame exceeds the two-frame horizon (48 ms against 40 ms; `DRIVE_FF_X_HOLD`, a 2.36 A dip); `lookahead-fallback` avoids that pattern.

**Verification.** Agent: stdlib suite 2739 passed, 99 skipped, 2 xfailed (baseline 2705); numpy 3500 passed, 18 skipped, 3 xfailed; `tools/test_hil_fw39.py` 32 checks; offline host-plant runs of all seven new or twin legs completed full length, `fw39_lookahead_rate` 50.00 frames/s on every leg; `--plan fw39 --list` 57 slots, 36 legs execute, about 36 min. Orchestrator on main at c71e426: stdlib 2748 passed, 98 skipped, 2 xfailed; numpy 3525 passed, 1 skipped, 3 xfailed. Not run: any rig or board run (owner, WQ-062).

**Follow-ups.** WQ-065 Fw39 Pending Check Wiring; WQ-066 Pi Command Cadence Grid (the 22-byte stream at about 48.7 Hz); WQ-067 Fw39 FTP-75 Drive Leg. Report to the thesis modeling session (D-138): the drop-then-late horizon limit and the phase error after a faulted fallback. The campaign plan's block C now has two EMS legs on fw v39 (`hold-5050`, `sdp-v6`); `soc-band` moves to fw v40.

---

---

### WQ-005 BLG Version 10 — Define and ship the interim BLG v10 record in fw v39

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** orchestrated-feature round: implementer on Opus, test writer on Sonnet, integrity lens on Opus, correctness lens on Sonnet, orchestrator final review on Opus · **Round:** round-20261130-3
- **Commits / PR:** 33fbc9e (BLG v10, decoder, tests, docs), merged in 4e38947

**What was done.** `LOG_FORMAT_VERSION` 10u, `LOG_REC_SIZE` 172u (`teensy_controller/teensy_controller.ino`): every v1-v9 field keeps its offset and `spare` (115) stays 0; the tail (116-171) carries `ff_i_ff`, `ff_v_err_ref`, `ff_v_ref`, `ff_a_ref`, `ff_x_read` (= `driveFf_x - driveFf_xInc`, the position the B-spline read, for D-623), `ff_ph_err`, `ff_la_micros`, the encoder pitch-map fields `enc_last_edge_us`, `enc_pos_at_last_edge`, `enc_period_last_us`, `enc_last_pitches` (one `noInterrupts()` snapshot, ISRs unchanged), `ff_la_frame`, `ff_frame`, the WQ-055 fields `loop_period_last_us`, `loop_period_max_us`, `drive_tick_last_us`, `loop_seq`, a new u8 `drive_tick_seq`, `switch_state` (`readSwitchState()`), `ff_bits` (path in use, runtime enable, the two look-ahead latches, two build bits) and `spare10`; 21 `offsetof` asserts. `loopStatsTakeMaxForRecord()` runs once per stored record after the ring-full drop check and once at log open (result discarded). Ring 176128 B in DMAMEM (512 x 344). The drain chunk is 3 records (516 B), reduced by one record by `logDrainChunkBytes()` when a write would program two SD sectors, so every drain write programs at most one sector; mean drain/fill 2.98x at the 1136 us loop. `tools/decode_benchlog.py` decodes v10 (64-column CSV, the v10 columns appended after `share_gov_ceiling`, `ff_bits` raw plus six named columns, `drive_tick_inherited`); `tools/benchlog_analysis/make_test_blg.py --v10`, `common.py` `CSV_COLUMNS_V10`. Docs: ledger row 39 (WQ-005 block), PLAN.md 9g-WQ-005, `docs/loop_period_tracking.md` sections 2.2 and 3, `docs/drive_ff_prototype.md` section 10.1, the `.ino` changelog; `.claude/skills/orchestrated-feature/PROJECT.md` gained two failure-mode rows.

**Why.** D-118 BLG Version 10 Content, D-128 BLG V10 Feedforward Fields, D-130 Loop Period Tracking and D-134 Interim BLG In Fw39: the feedforward bench runs (WQ-064) and the loop-period measurement (WQ-049) need these fields in a fw v39 log before the charger round.

**Deviations.** (1) Drain chunk 516 B (3 records) instead of 512 B floored to 2 records (2.0x); the review then found that a 516 B write at file offset 508 mod 512 programs two sectors, and only the first is covered by the `isBusy()` guard, so the chunk drops a record in that case (integrity MED-1). (2) `encLastPitches` (nearest whole pitch, u8) is logged for "posMag"; the raw value is recoverable offline from consecutive `enc_pos_at_last_edge` values, so the encoder ISR is unchanged. (3) `drive_tick_inherited` is 1 until two drive-law executions have happened since record 1 (counted from `drive_tick_seq` steps mod 256), and whenever `drive_tick_last_us` is 0; stricter than D-130's "first record" wording (correctness MED-1, integrity LOW-2). (4) The log-open take excludes the boot maximum and any earlier log's maximum but not the period of the loop iteration that contains the open; that real stall lands in record 1 or 2 (documented). (5) The Ag105 charger fields are not added (D-134); WQ-043 bumps the BLG again. (6) `test/mock_arduino.h` gained two interrupt-mask counters for a balance test.

**Verification.** Orchestrator on main at 4e38947 (scratch binaries, Makefile flags, 0 warnings): `run_tests` 5991 passed, 0 failed; `run_tests_bench` 438 passed; `run_tests_hil` 6206 passed; `run_tests_encoder` 51 passed (WQ-063 included). Teensy 4.1 at c71e426: committed HIL configuration code 334104, data 111072, RAM1 variables 68644, RAM2 variables 188576 (+57344 B ring), malloc free 335712; bench configuration code 318808, RAM1 variables 63680. `tools/test_decode_benchlog.py` 346/346 passed (2 skipped) on main; stdlib tools suite 2748 passed, 98 skipped, 2 xfailed; numpy suite 3525 passed, 1 skipped, 3 xfailed. Agents: `-DUSE_DRIVE_FEEDFORWARD=0` 5950/0, `-DDRIVE_FF_PROTOTYPE=1` 5782/0; mutations (take at open removed, take before the drop check) caught; v1-v9 decode byte-identical against hashes captured from the HEAD decoder; every tools BLG reader audited (reads v10 by name or by `hdr[5]`, or refuses loudly). Reviews: integrity MED-1 and LOW-1..4, correctness MED-1 and LOW-2..3 accepted and fixed; nothing rejected. Not run: the bench (owner, WQ-049 and WQ-064).

**Follow-ups.** WQ-049 Loop Period Measurement and WQ-064 Feedforward Bench Verification are unblocked (bench). The first bench log should also time the drain writes (`LOG_CHUNK_MAX` TODO(measure)). WQ-024 Benchlog Analyzer Executable re-runs on the v10 decoder. WQ-065 Fw39 Pending Check Wiring scores the WQ-061 PENDING checks from the v10 fields.

---

---

### WQ-063 Runaway Detector FF Delay — Keep the encoder runaway detector prompt with FFL-18 in use

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** implementer and test writer on Opus (one agent), independent safety and invariants reviewer on Opus, orchestrator merge and verification on Opus · **Round:** round-20261130-3
- **Commits / PR:** 2ee0a9f (dip-tolerant second window), 6b305e7 (review fixes), merged in aa39a84; design-record note 5ee8aa6 on main

**What was done.** `updateEncoderDirectionSense()` in `teensy_controller/teensy_controller.ino` runs a second, dip-tolerant runaway window beside the unchanged fw v28 rev 2 strict window. A tick that fails only the 6 A current gate neither counts nor resets the dip-tolerant window, up to `ENC_DIR_RUNAWAY_DIP_MAX` = 4 per window; the window still needs 500 counted ticks and the 0.10 m/s growth; a below-gate tick never opens a window. The flip moved into `encDirTakeFlip(vMag, dipWindow)` (strict window first; a flip clears both windows); `encDirDipWindowClear()` runs at every strict-window clear site ('Z', State-98 'Q' exit, HIL_SIM) and in the test reset helpers. The flip line ends with " (dip-tolerant)" when that window fired, and the 'S' dump prints `dipWindow=<counted>+<absorbed>`. Tests: `test_wq8_runaway_with_ffl18_at_1p0` re-pinned (D-136) to a flip within 600 ticks and at most 8 ticks after the fw v38 law; new `test_wq63_dip_allowance_seam`, `test_wq63_strict_window_still_flips`, `test_wq63_lockout_cap_and_braking`, `test_wq63_no_false_flip_closed_loop` (forward, reverse and sign-reversal drives on both laws), `test_wq63_q_exit_clears_windows`. Ledger row 39 and the `.ino` changelog carry a WQ-063 revision block; `docs/fw28_source_selector.md` gained section 12.3.1. `FW_VERSION` stays 39.

**Why.** WQ-008 Drive Feedforward Firmware found that with FFL-18 an inverted encoder at a 1.0 m/s command was caught at tick 1003 instead of 517, because the inertial feedforward drops out at the end of the shaped ramp and |I| dips under the 6 A gate for 2 ticks, which restarted the window; a miswired encoder then ran a window longer, to about 2.6 m/s, before it was caught.

**Deviations.** (1) Two windows instead of one lenient window: the strict window kept as it was guarantees no inversion is caught later than before. (2) Widened bound: a correctly wired vehicle pushed externally against the drive can accumulate a window through up to 4 below-gate ticks per 0.5 s (the drive must still oppose the motion on every tick and the speed must still grow); `test_fw28r2_short_push_never_flips` re-pinned accordingly (5 below-gate ticks between the two pushes). (3) One-line edits outside the runaway block: `reset_test_state()` in `test/test_main.cpp` and `harness_reset()` in `test/encoder_defect_harness.cpp` clear the new window; `printTestStatus()` gained the `dipWindow=` field (review LOW-5).

**Verification.** Flip ticks before -> after: fw v38 law 1.0 m/s 517 -> 517; fw v38 law 1.2 m/s 517 -> 517; FFL-18 1.0 m/s 1003 (true speed 2.606 m/s) -> 519 (1.638 m/s); FFL-18 1.2 m/s 517 -> 517; inverted-wiring fixtures 517, encoder-defect phase scan 957, unchanged. 13 new or re-pinned checks fail against the old detector. Closed-loop no-false-flip runs: worst window 22 of 500. Safety review: no HIGH or MED; five LOW (coverage of the 'Z' / 'Q' / HIL clears, an exact C1 pin, reverse and sign-reversal drives, a stale header sentence, the flip-line tag) all applied in 6b305e7. Orchestrator on main after the merge (scratch binaries, Makefile flags): `run_tests` 5830 passed, 0 failed; `run_tests_bench` 438 passed; `run_tests_hil` 6045 passed; `run_tests_encoder` 51 passed. Agent: Teensy 4.1 compile rc 0, 0 warnings, committed HIL configuration code 333656, bench configuration code 318296. Not run: hardware, the HIL rig (under HIL_SIM the detector only clears its state).

**Follow-ups.** None new. The bench check of the detector belongs to WQ-064 Feedforward Bench Verification.

---

---

### WQ-008 Drive Feedforward Firmware — Ship the FFL-18 look-ahead feedforward as fw v39

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** orchestrated-feature round: implementer on Opus, test writer on Sonnet, safety lens on Opus, correctness lens on Sonnet, orchestrator final review on Opus · **Round:** round-20261130-2
- **Commits / PR:** 035c77a (FFL-18, fw v39, tests, generator, docs), merged in a0b924b

**What was done.** `youlaController_DriveFF()` implements FFL-18 as thesis `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` sections 6.3-6.4 state (read at thesis `main` `1fdeaa81`): the five limited frames, the D-533 / D-550 / D-620 / D-621 frame rules, the seed of Table 4, the B-spline with the chord continuation, and the phase clock advanced by the fixed `DRIVE_FF_X_INC` per drive tick. `FW_VERSION` 39, `USE_DRIVE_FEEDFORWARD` defaults to 1, the adc47c1 prototype is the never-run `DRIVE_FF_PROTOTYPE` option. The generator emits `DRIVE_FF_TAU_REF_S` as `DRIVE_CTRL_TS_US * 1e-6f` (a `static_assert` pins `TS_S / DRIVE_FF_TAU_REF_S == 1.0f`) and `DRIVE_FF_PROTO_TAU_REF_S` 0.020; header SHA-256 `d3d3874d...0c44e`. Firmware extensions (D-138, to report to the thesis modeling session): `driveFfLa_seen` (the first packet after boot or a Pi timeout is a new frame); `driveFfLa_laSeen` (FFL-18 only on a link that has sent a valid 33-byte look-ahead packet); `checkPiWatchdog()` clears both and `driveFfLa_count`; `motorControl()` selects FFL-18 only when `driveFfEnable && driveFfLa_seen && driveFfLa_laSeen && mainState != 98`, otherwise the fw v38 feedback-only law; the path in use (`driveFfPathLast`) changes only in `resetDriveControlState()` or inside the zero cutoff, so a feedback -> FFL-18 change never happens mid-motion; the FF-off build logs `FW_VERSION_LOGGED` 1039 (`tools/decode_benchlog.py` names the variant). Ledger row 39 (PENDING FLASH; fw v38 revisions WQ-051, WQ-055, WQ-052, WQ-007, WQ-050 ship inside it), `docs/drive_ff_prototype.md` section 10, the PLAN.md WQ-008 block, the `.ino` changelog; `.claude/skills/orchestrated-feature/PROJECT.md` gained the Teensy compile route, a mechanism entry and four failure-mode rows.

**Why.** D-119 Feedforward Enable Policy, D-127 Feedforward Handoff Go-Ahead, D-131 Firmware Version Plan (fw v39 is the R-001 law with FFL-18) and D-138 Feedforward Matches Modeling.

**Deviations.** (1) Ricky's measured-dt phase clock was not adopted: the shaper's slope, tick rate limit and delay count and the Tustin law all treat a tick as 2 ms, so a dt-scaled x would jitter a_ref by about +/-43 % per tick under the WQ-050 1136 / 2272 us ticks; the fixed increment gives a non-accumulating phase error of 0.057 frame (measured in the grid test). (2) Finding A (implementer): under the model's no-look-ahead hold rule a setpoint RAMP steps the reference by 5/6 of the frame increment once per frame (a_ref alternating about a_max / 0 at 50 Hz, about 9 A of inertial feedforward). The implementer's local 50 Hz frame clock for frame-less sources would have put that on every State-98 profile; the orchestrator rejected it for the feedback-only law. The safety lens's MED-1 then enforced the flash condition in firmware (the `laSeen` latch), which made a mid-motion path switch reachable; the deferred adoption closes it. (3) `controller_design_MIMO/validate_drive_siso.py` (outside the file list) edited so check 7 accepts the TAU expression; 21/21. (4) State 98 `V`/`D`/`Y` now run the fw v38 law; FFL-18 runs only in State 2 on a Pi 33-byte stream. (5) FFL-18 delays the encoder runaway detector at 1.0 m/s: an inverted encoder flips at tick 1003 instead of 517 (|I| dips under the 6 A gate for 2 ticks at the end of the shaped ramp and restarts the 500-tick window; true speed about 2.6 m/s at the flip); pinned by `test_wq8_runaway_with_ffl18_at_1p0`; WQ-063 Runaway Detector FF Delay. (6) Logs: `driveFf_x` holds the next tick's position; WQ-005 must log `driveFf_x - driveFf_xInc` for the D-623 criterion.

**Verification.** Orchestrator on main at a0b924b (MSYS2 g++, Makefile flags, fresh scratch binaries, 0 warnings): `run_tests` 5789 passed, 0 failed; `run_tests_bench` 438 passed; `run_tests_hil` 6044 passed; `run_tests_encoder` 51 passed; on the worktree: `--ff-lag` 4 passed (worst 0.0247 ms), `validate_drive_siso.py` "SUMMARY: 21/21 checks passed, 0 failed", generator re-run byte-identical (safety lens). Teensy 4.1 (arduino-cli, first Teensy compile in a round): committed HIL configuration rc 0, 0 warnings, FLASH code 333464 / data 111072, RAM1 variables 68644; bench configuration (`build.flags.defs` with HIL_SIM 0, USE_ETHERNET 0, BENCH_TEST 1) rc 0, 0 warnings, code 317528. Agents: `-DUSE_DRIVE_FEEDFORWARD=0` `run_tests` 5789/0 (the 120-command byte-identity literal equals the fw v38 tree's output); `-DDRIVE_FF_PROTOTYPE=1` 5659/0. Tests: FF Table 6, all 14 rows through the real 33-byte parse (v_ref and r_err within 1e-5 m/s, a_ref within 0.005 m/s^2); frame rules d = 0..4, backward index, wrap; the phase clock against an independent B-spline on all three segments; the WQ-050 grid with a 1136 us loop: 599 frames, max |phErr| 0.0568 frame, 0 hold ticks, and with every 10th frame dropped the same; seed, link latches, path selection and the deferral (mutation `cut_adopt_off` now caught); 34 mutations run by the correctness lens. Tools on main: `test_decode_benchlog`, `test_pi_bridge_v4`, `test_drive_ripple`, `test_hil_replay_suite`, `test_hil_lookahead`, `test_dp_results_db` 491 passed. Not run: the bench A/B and the flash (owner-verifiable; the flash follows the Pi's 33-byte stream, WQ-053 revision), the HIL rig.

**Follow-ups.** WQ-063 Runaway Detector FF Delay. WQ-005 BLG Version 10 logs the pre-increment x. Report to the thesis modeling session (D-138): the extensions above, Finding A (Look-Ahead Ramp Fallback), the measured-dt decision, `DRIVE_FF_K_F` 0.75378925 and `M_EFF` 3.5487356 (FF Table 6 `i_ff_fw` and `p.fw` stale), float32 `X_INC` 0.10000001, D-609 omitting `driveFf_x` / `driveFf_phErr`; and the Pi sender rule: send a valid 33-byte frame before the packet that requests Run, or start the cycle at standstill. The owner-verifiable half (flash after the Pi chain, the FF 7.3.3 packet-rate check, the FF 6.6 bench A/B from BLG v10 logs) is WQ-064 Feedforward Bench Verification.

---

---

### WQ-058 Tools Test Triage — Triage the pre-existing tools pytest failures to a clean or documented baseline

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-2
- **Commits / PR:** bb3cccc (tools test triage), merged in the round's wq-058 merge commit

**What was done.** Each pre-existing failure was traced to its cause and introducing commit and fixed or marked: `tools/pcb/conftest.py` (`collect_ignore_glob = ["*"]`; nothing under `tools/pcb/` is a test, and `corridor_route/smd_ban_test.py` is a routing script that matched `*_test.py`); `tools/rail_spectral/test_rail_spectral.py` loads its module by file path (the package `__init__.py` shadowed it, 9bc4c41), skips cleanly without numpy/scipy, and asserts on a failed check under pytest (the counter alone was vacuous); `tools/test_drive_ripple.py` opens files with `encoding="utf-8"` (5d2eb7b); `tools/test_sdp_alpha_sweep.py`'s header parser drops the ripple-only `v_true` / `fly_theta` pair and asserts its `plant.ripple_cfg` guard (a test defect from 05a41fb; `HIL_CSV_COLUMNS` unchanged); `tools/test_hil_ems_comparison.py` regret-figure test gets `@needs_plot` (7afe6f7); `tools/test_governor_fw28_equivalence.py` greedy-point closed-loop case is `xfail(strict=True)`: fw v29 (a5d4cec) bounded the in-band share span while `governor_model._youla_step()` keeps the fw v28 span, measured by building the harness at a5d4cec^ (fw_cut 2652 = port 2652) and at a5d4cec (fw_cut 0, port 2652).

**Why.** A red tools baseline hid new regressions: every round had to diff failure sets by hand (WQ-056 EMS Tooling Mass Resolve follow-up).

**Deviations.** (1) The `test_dp_results_db` reachability failure was left to WQ-023 HIL Tooling Housekeeping, which fixed it in the same round (era drift from `ecebe17`). (2) The fw28 greedy-point case is a strict xfail, not a fix: the fix is the parked I-16 Share Span Tools Mirror (D-115 era), which must remove the mark. (3) The two named wall-clock flakes were left as they are (WQ-025 Wall-Clock Test Flakes owns them); a third, `test_the_census_and_trajectory_are_wall_clock_free`, and `test_the_roll_slice_overshoot_is_one_chunk_not_one_item` also fired under load in the orchestrator's run.

**Verification.** Agent baseline at `acd67a6` (`--continue-on-collection-errors`): numpy "8 failed, 3413 passed, 18 skipped, 2 xfailed, 1 error", stdlib "5 failed, 2656 passed, 97 skipped, 1 xfailed, 2 errors"; after, collection clean, each suite twice (concurrent and alone): stdlib "1 failed, 2658 passed, 99 skipped, 2 xfailed", numpy "1 failed, 3419 passed, 18 skipped, 3 xfailed", the one failure WQ-023's. Orchestrator run on main with WQ-023, WQ-060 and WQ-058 merged (`PYTHONUTF8=1`, `--ignore=tools/test_figures.py`, no collection flags): stdlib "2705 passed, 98 skipped, 2 xfailed"; numpy "3 failed, 3479 passed, 1 skipped, 3 xfailed" under load from three concurrent agents, the three failures all wall-clock tests in `tools/test_mpc_ems.py`; that file alone: "175 passed, 1 xfailed". The direct `tools/rail_spectral/test_rail_spectral.py` run gives "80 passed, 0 failed" (agent).

**Follow-ups.** WQ-042 Stdlib Suite Repairs narrowed to its remaining `sdp_ems_solver.py` overwrite-refusal item. I-16 Share Span Tools Mirror removes the strict xfail when it is unparked. WQ-025 Wall-Clock Test Flakes: add `test_the_census_and_trajectory_are_wall_clock_free` and `test_the_roll_slice_overshoot_is_one_chunk_not_one_item` to its list. `.claude/skills/orchestrated-feature/PROJECT.md` may drop any `--continue-on-collection-errors` guidance.

---

---

### WQ-060 HIL Look-Ahead Frame Send — Make the HIL PiCommander send the 33-byte look-ahead command frame

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-2
- **Commits / PR:** bdc24be (the 33-byte frame send, fault hooks, suite plumbing, tests, docs), merged in the round's wq-060 merge commit

**What was done.** `tools/hil_plant_sim.py` gained `pack_pi_command_la()` (bytes 0-20 as the 22-byte packet, 21 N = 2, 22 u16 frame index, 24 / 28 f32 setpoints j+1 / j+2, 32 XOR of bytes 1-31) and `PiCommander(lookahead=False, v_profile=None, la_faults=None)`: with the option on, each 50 Hz tick is one frame; the frame index counts frames modulo 65536, apart from the datagram counter; the two future setpoints come from the timeline or the scenario's `ems_v_profile`, else hold the present setpoint. Fault hooks for the WQ-061 `lookahead-fallback` leg: a 22-byte fallback window, `drop_every`, `late_every` / `late_ms` (late frames released by `release_late()`). Command line `--lookahead on|off`, `--la-fallback-at`, `--la-drop-every`, `--la-late-every`, `--la-late-ms`; scenario keys `pi_lookahead`, `pi_lookahead_faults`; the run sidecar records the mode, its source, the faults and the frame counts. `tools/run_hil_suite.py --lookahead scenario|on|off` (default adds nothing; the replay half never gets it). Tests in `tools/test_hil_lookahead.py`; docs `docs/HIL_USER_MANUAL.md` section 8, `docs/HIL_SCENARIOS.md` section 11.

**Why.** No HIL run exercised the FFL-18 look-ahead: the commander sent only the 22-byte packet (thesis FW-6; WQ-003 and the D-141 fw v39 campaign need feedforward-on legs).

**Deviations.** (1) Tests in a new file rather than `tools/test_hil_plant_sim.py`. (2) Past the profile end and in SAFE the simulator holds the present setpoint; the Pi bridge sends 0.0 there (thesis D-546 / D-547). Recorded in `docs/HIL_USER_MANUAL.md` section 8.2; WQ-061 Fw39 HIL Suite Readiness settles it before its legs are scored. (3) No scenario turns the look-ahead on (WQ-061 owns the legs). (4) During a comm-loss window the commander is not ticked, so the frame index pauses; a late frame due inside the window is dropped. (5) `--lookahead on` is refused with `--pi-live` and needs `--replay-commands` in `--replay` mode.

**Verification.** Agent: `tools/test_hil_lookahead.py` 45 passed (byte layout field by field, frame index LE, checksum span, bytes 0-20 equal to the 22-byte packet, the firmware's layout comment rows, default-off stream pinned to a digest of the pre-change code over 499 packets, frame-index wrap, the fault hooks and refusals); full stdlib "5 failed, 2701 passed, 97 skipped, 1 xfailed, 2 errors" and numpy "8 failed, 3475 passed, 18 skipped, 2 xfailed, 1 error", every failure on WQ-058 / WQ-023's lists and the simulator-adjacent ones identical with the two tool files restored to `acd67a6`; a local-UDP smoke run with `--lookahead on --la-drop-every 10 --la-fallback-at 4:5` received 308 x 33 B + 43 x 22 B packets. Orchestrator re-run on main after the merge (.venv_hil, `PYTHONUTF8=1`): `tools/test_hil_lookahead.py tools/test_run_hil_suite.py tools/test_hil_plant_sim.py` "1670 passed, 35 skipped"; the packer's struct `<IHfffBBBHff` plus sync and XOR gives 33 bytes at the signal-table offsets. Not run: a rig or board run.

**Follow-ups.** Thesis modeling session (thesis WQ-144 HIL PiCommander Frame Send): the commander's packet matches FF Table 2 / D-532 byte for byte; the two differences from the bridge (hold-present past the profile end and in SAFE; the frame index pausing during comm-loss) are in `docs/HIL_USER_MANUAL.md` section 8.2. WQ-061 settles the profile-end / SAFE rule.

---

---

### WQ-023 HIL Tooling Housekeeping — Fix the stale replay fw-version pin and the failing dp_results_db test

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-2
- **Commits / PR:** 8f61adb (replay `TARGET_FW_VERSION` 28 -> 39; the dp_db reachability test covers both eras), merged in the round's wq-023 merge commit

**What was done.** `tools/hil_replay_suite.py` sets `TARGET_FW_VERSION = 39` in a WQ-023 block with its reason: the replay suite's next run is against fw v39 (D-141 HIL Campaign Goals Fw39, WQ-062 Fw39 HIL Campaign), and no replay run took place on fw v29-v38; `tools/test_hil_replay_suite.py` pins 39 (`test_target_fw_version_is_39`). `tools/test_dp_results_db.py::test_every_stored_record_is_still_reachable_by_its_own_key` checks both eras: pre-`h2_map` records must raise `KeyError`, `h2_map`-era records must reach their key, the two counts must sum to the total, and each must be at least 1. No record was deleted; `tools/dp_db/` is unchanged.

**Why.** The replay pin still read fw v28 while the tree is fw v38/v39, and the reachability test had failed (75 against 101) since before 2026-11-04, keeping the tools baseline red.

**Deviations.** (1) Cause found: neither the records nor `make_key()` drifted; commit `ecebe17` (2026-09-09, campaign II's H-20 matched-DP re-solve) added 26 `h2_map` = h20-brochure-v1 records, and the test's last assertion assumed every record predated 2026-09-08. WQ-056's optional `m_eff_kg` key is on no record yet. (2) `COMPARABLE_FW_MIN` stays 18 on purpose: its comment ("share the current control law AND wheel") stopped being true at fw v37 / v38 / v39, but raising it re-classifies every replay entry, which is an owner ruling (Q-30 Replay Comparable Fw Floor); the gap is recorded in the WQ-023 block. (3) The owner-verifiable fast-set re-run on the rig moves to WQ-062 Fw39 HIL Campaign, which runs the replay half on fw v39. (4) The full stdlib command stops at collection on `tools/rail_spectral` (numpy import; WQ-058 Tools Test Triage); the agent ran with `--ignore=tools/rail_spectral`. No docs changed.

**Verification.** Agent: dp_results_db + replay tests (.venv_hil) 297 passed, 22 skipped; full stdlib (`--ignore=tools/test_figures.py --ignore=tools/pcb --ignore=tools/rail_spectral`) 4 failed, 2657 passed, 97 skipped, 1 xfailed, all four on WQ-058's list (two `test_drive_ripple`, `test_governor_fw28_equivalence` greedy trajectory, `test_hil_ems_comparison` regret figure); numpy set 1 failed (WQ-058's `test_sdp_alpha_sweep` header), 2011 passed, 17 skipped. Orchestrator re-run on main after the merge (.venv_hil, `PYTHONUTF8=1`): `tools/test_dp_results_db.py tools/test_hil_replay_suite.py` "297 passed, 22 skipped". Not run: the rig fast set (moved to WQ-062).

**Follow-ups.** Q-30 Replay Comparable Fw Floor (owner ruling). WQ-058 Tools Test Triage records that the dp_results_db failure closed here. The rig fast-set re-run is in WQ-062.

---

---

### WQ-056 EMS Tooling Mass Resolve — Re-solve the EMS tables and HIL hydrogen bands at the as-built mass

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-1
- **Commits / PR:** 29a0dcd (retire EMS_DEMAND_M_EFF_KG; the EMS demand reads M_EFF), d820915 (regenerate the DP tables at 3.54873559723 kg; re-pin the mass-era tests), c167deb (re-derive the suite hydrogen bands), merged in 9477d39; the `tools/drive_ripple.py` / `tools/run_hil_suite.py` WQ-050 rationale comments in the archive commit

**What was done.** `EMS_DEMAND_M_EFF_KG` is retired: `hil_plant_sim.derive_regen_windows()`, `gen_dp_ems_table.build_demand()` and the `mpc_ems` stage demand read `M_EFF` (3.54873559723 kg), and the `K_AIR_MATCHED` comment says 0.0135156. The mass era is fingerprinted like the H-20 era: a `# m_eff_kg:` header line in every DP table, a refusal in `DpReplayStrategy.bind_scenario()` for a table without it or with another mass, and an optional `m_eff_kg` key field in `dp_results_db` (absent means the 3.5 kg era). The three tables in `tools/dp_tables/` were regenerated from their own header commands. All 23 EMS legs were re-walked and the bands in `tools/run_hil_suite.py` re-derived (a mass-era column block separates the corrected-loop, HEAD 3.5 kg and 3.5487 kg walks); `docs/HIL_PLANT.md` section 12 records the era.

**Why.** D-135 EMS Mass Era (Ricky, 2026-11-30): "Use the reconciled effective mass everywhere"; WQ-051 had moved the plant to the as-built mass while the EMS demand stayed pinned to 3.5 kg.

**Deviations.** (1) The SDP policies were not re-solved into new files: `sdp_ems_solver.py` takes no mass input, and re-solving the v6 command line at the new mass gives a policy identical in every leaf, so `sdp_policy_v6.json` is unchanged. (2) The walked H-20 lever constants (D16) are held: they re-walk to L_share 0.5671181 (-60 ppm) and L_chg(0.88) 0.3810448 (+8 ppm), inside their +/- 2 % spread; `EMS_EQ_H2_LAMBDA_SOC_PER_G` stays 0.4673; the measured-era charge lever was not re-walked (parking lot). (3) The six MPC `walk_h2` values and the `ems-ftp75-sdp` band moved by more than the mass explains: their recorded walks predated the `8aeafb4` terminal price and the D-9 rebind to sdp-v6 (a re-walk at `f6c52a6` reproduces the recorded `ems-mpc` 0.0118067 exactly); the column block separates the two effects. (4) The tools baseline has more than the item's "three pre-existing" failures (listed under Verification); none is EMS-related; triage is WQ-058 Tools Test Triage.

**Verification.** The mass moves each walked hydrogen total by at most 0.134 % and each DP-predicted total by under 0.002 % (`h2_g_physical` 0.0129102623 -> 0.0129101988, 0.0484692184 -> 0.0484689339, 0.0144910627 -> 0.0144912384). Table sha256: ems-dp-replay 25c833cd -> f53e76c4, ems-ftp75-dp f8556228 -> 0bea54c1, ems-ftp75c-dp d2bc1adc -> 14c3882c. Re-pins from measurement (D-136): ftp75c regen credit 1.1729 -> 1.1873 C; ftp75c demand p_dem max 4.276 -> 4.292 W, i_total max 0.271 -> 0.272 A; the lambda backward-pass and MPC coarsening pins; the MPC `walk_h2` bands (for example `ems-mpc` 0.0118067 -> 0.0099245, `ems-ftp75-mpc` 0.0522491 -> 0.0476619) and the sdpftp band (2.61e-2, 4.36e-2) -> (2.62e-2, 4.37e-2). Agent: miniforge baseline at 33af39d "8 failed, 3411 passed, 18 skipped, 2 xfailed, 1 error", after "9 failed, 3412 passed" (the extra failure is the known wall-clock flake `test_transition_roll_slices_and_completes`, which passes alone); stdlib baseline "5 failed, 2654 passed", after "5 failed, 2656 passed", same failure set. Orchestrator re-run on main at 9477d39 (miniforge, `PYTHONUTF8=1`): test_gen_dp_ems_table, test_run_hil_suite, test_ems_walk, test_mpc_ems, test_dp_results_db "1267 passed, 1 deselected, 2 xfailed" (deselected: the pre-existing `test_every_stored_record_is_still_reachable_by_its_own_key`). Not run: a HIL campaign (D-115 HIL Campaign Hold Rule).

**Follow-ups.** WQ-058 Tools Test Triage (the stale baseline failures). Parking lot: D16 Lever Mass Rewalk. Proposed CLAUDE.md line folded into the 2026-11-30 addendum.

---

---

### WQ-050 Exact Drive Tick — Make the drive-law and shaper tick exactly 2 ms on hardware

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** `orchestrated-feature` (plan-approval) in the orchestration session: implementer on Opus, test writer on Sonnet, safety/sequencing reviewer on Opus, correctness/test-fidelity reviewer on Sonnet; fixes routed back to the implementer and the test writer; final review by the orchestrator · **Round:** round-20261130-1
- **Commits / PR:** efc3d38 (deadline-grid drive tick and once-per-tick inner gate), c1ca103 (tests), 70e730f (review fixes: two-period re-anchor, deadline-grid docs), 5288099 (tests for the review fixes), the PROJECT.md commit; merged in 170f3a5

**What was done.** Ricky chose the design at the plan gate: "Use the deadline-locked loop" (chat 2026-11-30); no timer interrupt. `deadlineDue(anchor, lastFire, period, minGap)` beside `rateLimitDue()` in `teensy_controller/teensy_controller.ino`: the anchor advances by exactly `MOTOR_CTRL_PERIOD_US` (2000 us) per fire, a fire waits `MOTOR_CTRL_MIN_GAP_US` (800 us, the ~781 us VescUart frame) after the previous one, a fire one to two periods late is followed by catch-up fires at >= 800 us spacing, and a fire two or more periods late re-anchors (skips, never bursts). All five `rl_motor_last` writers use it (`motorControlGated()`, the State-1 0 A flush, `applyManualMotor()`, the trapezoid and `W` writers). The drive wrappers' 1800 us clock gate (`DRIVE_CTRL_GATE_TOL_US`, retired) became a once-per-tick token (`driveTickSeq`, advanced only in `motorControlGated()`; `driveCtrlTickDue()`); `driveCtrl_lastMicros` is observability. `static_assert(MOTOR_CTRL_PERIOD_US == DRIVE_CTRL_TS_US)`. Ledger row "38 rev (WQ-050)" PENDING FLASH, `.ino` changelog block; `docs/loop_period_tracking.md`, `docs/HIL_PLANT.md`, `docs/HIL_SCENARIOS.md` and `docs/drive_ff_prototype.md` describe the grid. `FW_VERSION` stays 38 (D-131).

**Why.** Thesis D-549 Exact Drive Tick and D-132 Exact Tick In Fw39: the 2 ms coefficients of the drive law, the shaper constant and FF Tables 5 and 6 assume Ts = 2 ms, while `rateLimitDue()` re-armed from each fire and ran the law every 2272 us at the measured ~1136 us loop.

**Deviations.** (1) The item named "a timer interrupt or a shorter loop"; Ricky chose the deadline-locked loop at the plan gate. The mean period is exact; individual intervals are 1136 / 2272 us at the measured loop (about 3.2 : 1). (2) The NVIC-priority and run-time-bound line applies only to a timer interrupt: none is used, so the drive law adds no interrupt latency and stays preemptible by WQ-043's pin-34 ISR and FR-45 timer (FR-07). (3) WQ-010 F7 (the share-loop gate) is not subsumed; `deadlineDue()` is reusable for it. (4) Rejected review item: stamping the min-gap time inside `commandMotorCurrent()` so ungated stop frames also count (pre-existing, absorbed by the Serial1 TX buffer, would delay every profile's first frame). (5) The combined self-review of the three fw v38 revisions of this round: WQ-050's two reviewers read the code with WQ-052 and WQ-007 already merged (branch cut at 1921e12); WQ-008 runs the full fw v39 self-review before any flash.

**Verification.** Review: safety lens MED (re-anchor at one period late dropped a tick on any pass over ~2 ms: mean 2002-2049 us at 1 % long passes) fixed to two periods; correctness lens MEDs (three writers untested on the grid; the 1-2 period regime untested) covered; LOWs (stale comments, flip test at one grid phase, explicit resets) applied. Tests: cadence on a 1136 us loop (5000 +/- 1 fires in 10 s, intervals 1136 / 2272 only, mean 2000 +/- 0.5 us, no drift over 100 s, across a `micros()` wrap), long passes 2100 / 3000 / 3900 us keep the mean at 2000 +/- 0.5 us, re-anchor edge pinned at exactly 4000 us late, stall without burst, min gap, one controller step per tick, every grid writer, replay-vector identity, the flip test at both grid phases; mutation checks (old gate, one-period threshold, `>` for `>=`, each writer reverted) all fail the suite. Orchestrator re-run on main at 170f3a5: `run_tests` 5652 passed, 0 failed; `run_tests_bench` 438 passed; `run_tests_hil` 5913 passed; `run_tests_encoder` 51 passed; no compiler output. Agent: `-DUSE_DRIVE_FEEDFORWARD=1` production 5652 passed; WQ-004 `--ff-lag` 4 passed. Not run: a Teensy compile; hardware.

**Follow-ups.** The owner-verifiable line (a mean drive-tick period of 2000 us on hardware) is WQ-049 Loop Period Measurement on fw v39, as the item's scope assigned. WQ-008 Drive Feedforward Firmware: consider the dt-scaled phase clock (Updated line). `tools/drive_ripple.py` and `tools/run_hil_suite.py` still justify `DRIVE_TS_EFF_BAND_S` with the old `rateLimitDue()` wording (the band stays valid); fix after WQ-056 merges.

---

---

### WQ-053 Look-Ahead Signal Table — Revise the signal table for the 50 Hz look-ahead chain and the 33-byte packet

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-1
- **Commits / PR:** 93c2269 (WQ-053: signal table revision 2026-11-30A for the 33-byte look-ahead packet and the 50 Hz chain), merged in the archive's parent merge commit

**What was done.** `references/FCHEV_Signal_Table_2026-11-30A.xlsx`, copied from the 2026-08-17A revision (five sheets, column widths and merges kept; the Fuel Cell Efficiency chart parts copied back byte-for-byte after the openpyxl save). Packet Format: Packet C, the 33-byte look-ahead command (rows 41-56: offsets 0, 1, 5, 7, 11, 15, 19, 20 as Packet B; 21 `lookahead_count`; 22 `frame_index`; 24 / 28 `v_setpoint_next1/2`; 32 XOR of bytes 1-31), and row 57 on dispatch by length (22 / 33 / 40 B, no version byte). Signal Table: `v_setpoint` and `v_ref` at 50 Hz, four new Pi-to-Teensy rows, two Pi-internal rows (the smoothed cycle file of FF section 7.3.1, the held EMS fields), 250 ms SAFE fallbacks, `pkt_counter_Pi` corrected (the Teensy watchdog is time-based). Safety & Timeouts: S-05, S-06, S-22 at the fw v30 values; S-01, S-11, S-15, S-16, S-17, S-20, S-24 reconciled to the code; new S-26 (bridge SAFE age 250 ms), S-27 (D-551 live-command path), S-28 (watchdog keyed on the newest stream). Interface Config: 50 Hz / 33 B command rate, the `lookahead` bridge parameter, checksum spans. `docs/signal_table_changes_2026-11-30.md`: one line per changed or added cell (283) with its source.

**Why.** The FFL-18 feedforward needs the Pi to send the look-ahead packet at 50 Hz (`FF_RIPPLE_FIRMWARE_HANDOFF.md` section 7.3.2); under D-140 Signal Table Pi Hand-Off the interface reaches the Pi as a signal-table revision.

**Deviations.** (1) Signal Table cells beyond the listed fields were edited where they contradicted the reconciled rows (A2, N6, J30 mode fallback to 4 SAFE, K28, N29); Interface Config A1 drops the stale "W5500". (2) Packet A keeps "~50 Hz" and adds the actual gate (`millis() - lastSend > 20`). (3) S-11 (SAFE on any `fault_flags` bit) is left unchanged as an owner decision, with the transient bits documented: raised as Q-29 Pi Fault Bit Rule. (4) Packet Format H35 / Signal Table N29 record that no charge path opens for any `charge_goal` on the vehicle board (`FC_CHARGE_ALLOWED` 0, `AG105_VBATN_ISOLATED` 0). (5) Thesis files read at `1c026f5b`, not `bc4a299`; FF section 6.2 already contains D-551. The sheet tells the Pi author to keep `lookahead` False until fw v38 or later is flashed (the vehicle runs fw v37 rev 2, which drops 33-byte packets).

**Verification.** Agent: a stdlib reader re-read both workbooks (sheet order, widths, merges, row heights, fills and chart parts preserved); cell diff 283 = 51 changed + 232 added + 0 removed, each matched to one change-log record with a source; Packet C offsets equal the FF section 7.3.2 struct, `build_la_cmd_packet()` and the `.ino` layout comment; older revisions byte-identical. Orchestrator: re-read Packet C on main with the stdlib reader and checked the offsets against PLAN.md block 6b-WQ-052. No firmware change. Not done: a visual check in Excel; Ricky may open the workbook once (Packet Format rows 41-57, the Fuel Cell Efficiency charts).

**Follow-ups.** Q-29 Pi Fault Bit Rule (owner question). WQ-011 Telemetry Protocol V5 revises the table next and also updates the stale telemetry and command rates (Updated line).

---

---

### WQ-004 Delayed Reference Check — Verify the feedforward delayed reference against the real velocity estimator

- **Closed:** 2026-11-30 · **Outcome:** done
- **Executed by:** execution agent on Opus · **Round:** round-20261130-1
- **Commits / PR:** 7f897e3 (WQ-004: measure the real estimator lag against Td_est(v) (encoder harness --ff-lag)), merged in dd4523f; harness "How to run" line and the section 7 item 2 pointer in the archive commit

**What was done.** `test/encoder_defect_harness.cpp` gained a report-only `--ff-lag` mode (section 9b: `lag_hold_case()`, `lag_ramp_case()`, `run_ff_lag()`, and two `run_case()` hooks that are empty in every existing run). A `-DUSE_DRIVE_FEEDFORWARD=1` build closes the drive loop through `youlaController_DriveFF()` on the real ISRs and `updateWheelSpeed()` and measures the estimator lag two independent ways (inverse interpolation of the true-speed history; the averaging-window centroid from the ISR time stamps), which agree within 0.022 ms. `docs/drive_ff_prototype.md` section 9, Table 10: nine speeds 0.3-2.7 m/s, holds and ramps at 0.5 / 1 / 2 m/s^2 in both directions, at Ts = 2 ms (`MOTOR_CTRL_PERIOD_US` = `DRIVE_CTRL_TS_US` = 2000 us at `e90f8c4`). A `.gitignore` block for the `run_tests_encoder_ff` binary.

**Why.** `docs/drive_ff_prototype.md` section 7 item 2: the simulation's measurement delay is the same Td_est model the firmware compensates, so the simulated benefit was a best case.

**Deviations.** None against the item. The four `--ff-lag` checks are measurement sanity checks that run only in that mode, so the default `run_tests_encoder` count stays 51; the `.gitignore` append is a hub-file block headed by the item id.

**Verification.** Result: at constant speed the measured mean lag is within 0.012 ms of Td_est(v) at every speed; the main error is the whole-tick rounding of `driveFfErrorDelayTicks()` (up to about +/-1 ms; worst -0.98 ms at 1.6 m/s), and on ramps the delay computed from v_traj(t) is +3.60 ms long at 0.3 m/s and 2 m/s^2 decelerating, -1.06 to -1.26 ms short accelerating. From 0.5 m/s up the mean reference error is at most 0.0025 m/s per bin (about 2 % of the feedforward current at 2 m/s^2 through `DRIVE_CTRL_KI`): not material, so no correction item; the fractional-delay and delayed-speed corrections are recorded in section 9.3. Orchestrator re-run on main at dd4523f: default `run_tests_encoder` 51 passed, 0 failed; feature-ON build `--ff-lag` 4 passed, 0 failed. Agent: `run_tests` 5498, `run_tests_bench` 325, `run_tests_hil` 5796, all 0 failed, 0 warnings. Limits: the harness wheel has no defects or once-per-rev ripple and the plant has no VESC delay (section 9.3).

**Follow-ups.** Re-run Table 10 if WQ-050 Exact Drive Tick changes the realized drive-tick intervals (`./run_tests_encoder_ff --ff-lag`).

---

---

### WQ-007 Feedforward Constant Generation — Generate the feedforward constants into drive_controller_coeffs.h

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-1
- **Commits / PR:** fd23adb (WQ-007: generate the DRIVE_FF_* constants into drive_controller_coeffs.h), merged in b6b8130 (both changelog and ledger blocks kept beside WQ-052's); Table 1 note in `docs/drive_ff_prototype.md` section 2.5 in the archive commit

**What was done.** `controller_design_MIMO/synthesize_drive_siso.py` gained the inputs `FF_PLANT`, `FF_SHAPER` and `FF_DELAY_MAX_TICKS`, three gates and `_emit_ff_block()`, and now writes every `DRIVE_FF_*` constant into `teensy_controller/drive_controller_coeffs.h` and `controller_design_MIMO/drive_siso_coeffs.h`: the plant constants from `plant_mimo.py` (`force_per_amp()`, `M_EFF`, `F_COULOMB`, `B_EFF_NOM`) and the FFL-18 shaper and phase-clock constants (`T_SP_S` 0.020, `X_INC` as the FF Table 4 expression `DRIVE_CTRL_TS_US * 1e-6f / DRIVE_FF_T_SP_S`, `CLK_GAIN` 0.03, `CLK_CAP` 0.05, `X_HOLD` 2.0) as generator inputs, each emitted as the shortest decimal that round-trips to its float32. The `.ino` literals were removed. `validate_drive_siso.py` check 7 compares the header with `plant_mimo.py` and FFL-18. `docs/drive_ff_prototype.md` section 8 is reconciled to thesis `main` `1c026f5` (Table 8 rows 2, 3, 6, 7 and new row 11; Table 9 phase-clock constants and states; open point 1 closed on D-620 to D-623, open point 2 on thesis WQ-172). Test group `test_drive_ff_generated_constants` (20 checks, including FF Table 6 `i_ff` at five ticks).

**Why.** `docs/drive_ff_prototype.md` section 7 item 3: the feedforward constants come from the plant model through the generator so model and firmware cannot diverge; D-119 Feedforward Enable Policy; D-138 Feedforward Matches Modeling.

**Deviations.** (1) `DRIVE_FF_TAU_REF_S` stays generated at the prototype 0.020 s, not FFL-18's one controller period: the firmware still runs the prototype shaper, and WQ-008 Drive Feedforward Firmware changes `FF_SHAPER["TAU_REF_S"]` with the shaper (WQ-008 Updated line). (2) `DRIVE_FF_LA_N` is not generated; it is WQ-052's packet constant. (3) Replay vectors not regenerated: byte-identical. (4) Only value change: `DRIVE_FF_K_F` 0.7538 to 0.75378925 (the unrounded `force_per_amp()`, -1.4e-5 relative). Section 2.5 Table 1 kept as the study inputs; the orchestrator added a note pointing to Table 9.

**Verification.** Generator run twice: identical SHA-256 on all six artifacts, ALL GATES PASSED. Orchestrator re-run on main at b6b8130: `validate_drive_siso.py` "SUMMARY: 20/20 checks passed, 0 failed"; header SHA-256 `eb012982e0bfd824191a166338e4bea84b249db4c45f6defcd2e3c918b390772`; `run_tests` 5498 passed, 0 failed; `run_tests_bench` 325 passed; `run_tests_hil` 5796 passed; `run_tests_encoder` 51 passed; no compiler output. Agent: production build with `-DUSE_DRIVE_FEEDFORWARD=1` 5435/5435 at its base; `tools/test_drive_ripple.py` 67 passed with `PYTHONUTF8=1` (2 cp1252 decode failures without it, pre-existing). Not run: a Teensy compile.

**Follow-ups.** WQ-008: the `TAU_REF_S` generator input and generator ownership; report to the thesis modeling session under D-138: the firmware `DRIVE_FF_K_F` is float32(`force_per_amp()`) = 0.75378925 (FF Table 6 column `i_ff_fw` and `drive_feedforward_params.m` `p.fw`, K_F 0.7538 / m_eff 3.5, no longer describe the firmware), `DRIVE_FF_X_INC` in float32 is 0.10000001 (D-625 transcription should confirm the same expression), and D-609 omits `driveFf_x` / `driveFf_phErr`, which FF section 6.6 step 13 logs (also a WQ-005 BLG Version 10 point, Updated line). `tools/test_drive_ripple.py` reads sources with the cp1252 default (open with `encoding="utf-8"`).

---

---

### WQ-052 Look-Ahead Command Packet — Parse the 33-byte look-ahead command packet beside the 22-byte packet

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus · **Round:** round-20261130-1
- **Commits / PR:** 6a47913 (WQ-052: parse the 33-byte look-ahead command packet beside the 22-byte packet), merged in 655f041

**What was done.** `receiveCommands()` now dispatches by datagram length: 22 B command, 33 B look-ahead command (`PI_CMD_LA_SIZE`), 40 B HIL injection; every other length is dropped unread. `processPiCommandPacket(int len)` parses the 33-byte layout of thesis D-532 (bytes 0-20 as the 22-byte packet; offset 21 `uint8` N = 2; 22 `uint16` frame index; 24 and 28 `float32` setpoints of frames j + 1 and j + 2; 32 XOR of bytes 1-31) into `driveFfLa_next[2]`, `driveFfLa_count`, `driveFfLa_frame` and `driveFfLa_micros`; no control path reads them yet. A 22-byte packet sets the count to 0 and advances the frame index. `PI_CMD_PROTOCOL_VERSION` 2 (command side only; telemetry stays v4 / 58 B). PLAN.md block "6b-WQ-052", ledger row "38 rev (WQ-052)", `.ino` changelog block, seven `test_la_cmd_*` groups in `test/test_main.cpp`.

**Why.** The FFL-18 look-ahead feedforward (WQ-008 Drive Feedforward Firmware) needs the setpoints of the next two 20 ms frames (thesis D-532 Look-Ahead Packet Layout, `FF_RIPPLE_FIRMWARE_HANDOFF.md` section 6.2).

**Deviations.** (1) The 22-byte checksum loop `for (int i = 1; i < 21; i++)` is kept verbatim in a length branch instead of the hand-off's general `i < len - 1`, because `tools/test_pi_bridge_v4.py::test_firmware_anchors_still_hold` pins that text; behaviour is identical. (2) `PI_CMD_PROTOCOL_VERSION` 2 is a compile-time constant only; the D-532 layout has no version byte, and length is the only wire discriminator. (3) The parse follows the hand-off exactly, including the boot value `driveFfLa_frame = 0xFFFF`, so a first 33-byte packet carrying frame 65535 reads as a repeat with arrival time 0; nothing resets the `driveFfLa_*` globals outside the host tests. Both are handed to WQ-008 Drive Feedforward Firmware (Updated line). (4) The protocol memory note was proposed as text; the orchestrator wrote it.

**Verification.** Orchestrator re-run on main at 655f041 (MSYS2 UCRT64 g++, Makefile flags, fresh binaries, no compiler output): `run_tests` 5478 passed, 0 failed (was 5415); `run_tests_bench` 325 passed, 0 failed; `run_tests_hil` 5776 passed, 0 failed (was 5712); `run_tests_encoder` 51 passed, 0 failed. Agent ran the `.ino`-reading tools suites: test_pi_bridge_v4 24 passed, test_hil_plant_sim 809 passed / 34 skipped, test_hil_replay_suite 219 passed, test_governor_model 97 passed / 1 skipped; `test_governor_fw28_equivalence::test_the_closed_loop_trajectory_matches_at_the_greedy_operating_point` fails identically with the change stashed (pre-existing). Not run: a Teensy compile, the HIL rig, the Pi.

**Follow-ups.** The look-ahead first-frame seed and reset rule: WQ-008 scope (Updated line). The 33-byte layout reaches the Pi through WQ-053 Look-Ahead Signal Table (D-140 Signal Table Pi Hand-Off). `tools/test_pi_bridge_v4.py` mirrors only the 22-byte anchors, and `docs/HIL_MODE.md` still says "22-byte command" only: both are small notes for the next edit of those files.

---

---

### WQ-047 Feedforward Model Reconciliation — Reconcile the feedforward with the thesis modeling repository

- **Closed:** 2026-11-30 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus (round-20261125-1); owner review in Review 1/2 (local_5f90c651-9422-4110-aad5-cbaf464752ee) · **Round:** round-20261125-1, owner-review round 2026-11-30
- **Commits / PR:** 6c9ef13 (section 8 FFL-18 Reconciliation in `docs/drive_ff_prototype.md`, read at thesis `8ee1a96`); register intake in the archive commit

**What was done.** `docs/drive_ff_prototype.md` section 8 states the FFL-18 structure and every feedforward constant with its source in the thesis modeling repository (Table 8 structure, Table 9 constants, open points in section 8.5). Only `DRIVE_FF_M_EFF` changes value (WQ-051 Drive Law Mass Resynthesis); the new shaper constants are listed in Table 9.

**Why.** D-119 Feedforward Enable Policy and D-127 Feedforward Handoff Go-Ahead: the firmware feedforward follows the modeling repository's FFL-18 design.

**Deviations.** Section 8 was read before thesis WQ-143 Look-Ahead Phase Clock landed (modeling `525608d5`, D-620 to D-625), so it is stale in three places (Table 9 lacks the phase-clock constants and states; Table 8 row 6 and rows 2-3). Ricky approved with a change rather than line by line: "Implement the feedforward so that it matches what was used in the modeling repo, with any extensions necessary for firmware implementation. If any extensions are relevant to modeling, pass a message back" (Review 1/2, chat 2026-11-30; D-138 Feedforward Matches Modeling). The re-read to current thesis `main` moved into WQ-007 Feedforward Constant Generation as its first scope step, with the three stale points listed there; this reading (archive, re-read inside the implementation) is the review session's, recorded in D-138.

**Verification.** Section 8 cites thesis `8ee1a96` and the hand-off documents `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md`, `modeling/docs/R001_FIRMWARE_HANDOFF.md` and `modeling/docs/FIRMWARE_HANDOFF_PLAN.md`. Owner approval: Review 1/2, 2026-11-30.

**Follow-ups.** The section 8 re-read and the phase-clock constants: WQ-007 scope. Open point 2 waits on thesis WQ-172 FF Table 5 Cutoff Refresh; open points 3-4 stay as tracking in section 8.5. Extensions relevant to the modeling are reported back from WQ-008 Drive Feedforward Firmware (D-138).

---

---

### WQ-051 Drive Law Mass Resynthesis — Apply the R-001 drive-law re-synthesis at the as-built mass

- **Closed:** 2026-11-25 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; integration, adjudication and final checks by the orchestration session on Opus · **Round:** round-20261125-1
- **Commits / PR:** db449ef (re-synthesize the C-04 drive law at the as-built mass), d010a36 (pin the EMS demand-force mass to the 3.5 kg table era), merge e3c7f31

**What was done.** `M_EFF` moved to 3.54873559723 kg in `controller_design_MIMO/plant_mimo.py` and `tools/hil_plant_sim.py`; `synthesize_drive_siso.py` divides `Wu` by `S_U = 1.029510814`. The synthesis regenerated `teensy_controller/drive_controller_coeffs.h`, `drive_siso_coeffs.h`, `drive_siso_metrics.txt` and the step/replay CSVs; `tools/gen_drive_replay_header.py` regenerated `drive_replay_vectors.h`. `DRIVE_FF_M_EFF` is `3.54873559723f` (feedforward still off); the encoder harness mass mirror and `docs/encoder_defect_harness.md` follow. The three D-610 scripts ran and their logs are committed under `controller_design_MIMO/figures/`. Ledger row 38 carries the revision, the header hashes and the simulator pin `f898813` (the last `hil_plant_sim.py` at 3.5 kg).

**Why.** The thesis model runs the law re-synthesized at the as-built mass (R-001, thesis `bc4a299`); Ricky folded it into fw v38 before its first flash (thesis D-552) and asked for the D-610 reruns.

**Deviations.** (1) The item's question to Ricky (has the thesis HIL procedure run?) could not be asked by the agent; the simulator pin `f898813` was recorded unconditionally and the question is Q-28 Thesis HIL Procedure Pin. (2) The new plant mass broke eight EMS/DP tests (the archived tables' byte-for-byte regeneration and pinned demand figures). The orchestrator ruled the conservative fix: `EMS_DEMAND_M_EFF_KG = 3.5` in `tools/hil_plant_sim.py` drives the EMS demand force (`derive_regen_windows()`, `gen_dp_ems_table.build_demand()`, `mpc_ems`), so the tables and the HIL hydrogen bands stay on the 3.5 kg era while `Plant.step()` runs at the new mass; three test reference models were pointed at the era constant with unchanged expectations. The `scaled-air-matched` `K_AIR_MATCHED` still follows the plant mass (0.0133300 to 0.0135156). Re-solving is WQ-056 EMS Tooling Mass Resolve, waiting on Q-27 EMS Mass Era. (3) `synthesize_mimo_controller.py` aborts at both masses, so the MIMO artifacts did not change (WQ-057 MIMO Synthesis Gamma Abort). (4) `validate_mimo_model.py` reports the same two FAILs at both masses. (5) Two `tools/test_hil_plant_sim.py` tests were re-pinned: the drag constants at the new mass (R-001 Table 4: 4.4250 / 0.0135156), and the 53.6 s endpoint test now asserts the firmware regen threshold instead of zero (the force there reads -0.0013 N, -0.0018 A). (6) `HinfBisectionTest` (thesis D-592) is not in this repository; its re-pin is thesis-side.

**Verification.** Agent: `synthesize_drive_siso.py` "ALL GATES PASSED" (42/42), gamma_opt 0.8147 / gamma used 0.8555, 3 + 1 states, kI 51.095080, R(0) 139.42, Dd 0.2159368 (= R-001 Table 7 row 1), worst-corner ||S|| 1.4967. Orchestrator: `validate_drive_siso.py` "SUMMARY: 17/17 checks passed, 0 failed" on the merged tree; header `DRIVE_CTRL_KI = 5.109508027e+01f`; combined tree with WQ-055: `run_tests` 5415, `run_tests_bench` 325, `run_tests_hil` 5712, `run_tests_encoder` 51, all 0 failed, 0 warnings. Full tools pytest on the merged tree: "6 failed, 3430 passed, 1 skipped, 2 xfailed" (miniforge, `--ignore=tools/test_figures.py --ignore=tools/pcb`); the failures are the three that also fail before this round (`test_dp_results_db` reachability, `test_governor_fw28_equivalence` greedy trajectory, `test_sdp_alpha_sweep` header) and `tools/rail_spectral` (AttributeError on module attributes such as `VOLT_CH`; that package is untouched by this round), none in a file this item touched. Not run: the R-001 section 5.2 C(z) gate (thesis WQ-107 Rotor Law Mirror), a Teensy compile, the HIL rig, the bench.

**Follow-ups.** WQ-056 EMS Tooling Mass Resolve (blocked on Q-27 EMS Mass Era); WQ-057 MIMO Synthesis Gamma Abort; Q-28 Thesis HIL Procedure Pin; parking lot "Charger Sim Mass Literal" (`hardware/charger_evm_r8/sim/regen_nocut/run.py` keeps 3.5 kg); thesis-side `HinfBisectionTest` re-pin (thesis D-592) relayed to the thesis session. Owner review suggested for the 53.6 s test re-statement (`tools/test_hil_plant_sim.py`, `test_the_endpoint_only_rule_would_have_opened_a_window_at_53_6_s`).

---

### WQ-055 Loop Period Tracking — Track the loop period for BLG v10 and the telemetry-update period for telemetry v5

- **Closed:** 2026-11-25 · **Outcome:** done
- **Executed by:** `orchestrated-feature` round: implementer on Opus, independent test writer on Sonnet, safety/sequencing reviewer on Opus, correctness/test-fidelity reviewer on Sonnet; adjudication and final review by the orchestration session on Opus · **Round:** round-20261125-1
- **Commits / PR:** 1c306f6 (WQ-055: loop-period, drive-tick and telemetry-interval tracking), merge b02af63

**What was done.** `teensy_controller/teensy_controller.ino` gained the block "Loop-period and drive-tick tracking": `loopStatsOnLoopStart(micros())` is the first statement of `loop()` (`loopPeriodLast_us` u16 saturating, `loopPeriodMaxSinceRecord_us` with `loopStatsTakeMaxForRecord()`, `loopSeq` u8); `motorControlGated()` calls `driveTickOnExecute(micros())` when its gate fires (`driveTickLast_us`); `telemAvgOnSend(micros())` in the 20 ms telemetry gate keeps a 51-timestamp ring and publishes `telemSendAvg_us`, the rounded 50-interval mean. The State-98 `S` dump prints a "Loop timing" section (peek only); a top-of-file changelog entry, ledger row "38 rev (WQ-055)" and a PLAN.md block were added. `docs/loop_period_tracking.md` defines the BLG v10 fields (7 B) and the telemetry v5 field. `test/test_main.cpp` adds eleven `test_wq055_*` tests and calls `resetLoopPeriodStats()` from `reset_test_state()`.

**Why.** No loop-period instrumentation existed; the thesis drive-tick analysis rested on an inferred 875-884 Hz loop. Ricky ruled per-loop periods into BLG v10 and the average telemetry-update period into the Pi protocol (D-130 Loop Period Tracking); WQ-049 Loop Period Measurement now uses them to verify the fw v39 exact tick (D-132, D-134).

**Deviations.** None against the item. Review findings accepted and fixed: the drive tick is stamped with its own `micros()` read instead of `rl_motor_last` (a deadline-scheduled exact tick would otherwise always read 2000 us); the design note requires WQ-005 to take and discard the max window at log open and marks record 1's drive tick as inherited; the `S` label says the max is the boot maximum until BLG v10 takes the window; the telemetry timing text was corrected (gate at the end of `loop()`, truncated `millis()`, stamped also when `sendTelemetry()` returns early without a network); a `static_assert` guards the u8 ring indices; tests de-vacuated (n >= 2 rounding case near 2^32, exact 65536 case, all `S` fields). Rejected: a 32-bit rewrite of the once-per-21-ms 64-bit divide (negligible cost). A drive-tick sequence counter was flagged as a scope extension and handed to WQ-005. `FW_VERSION` stays 38 (D-131).

**Verification.** Orchestrator rebuild in a scratch folder with the Makefile flags: `run_tests` 5415 passed 0 failed, `run_tests_bench` 325/0, `run_tests_hil` 5712/0, `run_tests_encoder` 51/0, 0 warnings in all four (baseline before the round 5300 / 210 / 5597 / 51). No telemetry, BLG, HIL frame or gate byte changes (no new global is read by those paths; existing layout tests pass). Teensy compile and bench run not done (no hardware in this session).

**Follow-ups.** WQ-005 BLG Version 10 and WQ-011 Telemetry Protocol V5 now cite `docs/loop_period_tracking.md` sections 3.1 and 4; WQ-005 carries the take-at-open rule and the drive-tick sequence-counter decision. Not tested: the `A`/`T`/`W` writers of `rl_motor_last` leaving the drive tick alone (code inspection only). Proposed CLAUDE.md status text for Ricky: "fw v38 rev (WQ-055, PENDING FLASH): loop-period, drive-tick and telemetry-interval tracking (D-130); State-98 S dump 'Loop timing'; fields for BLG v10 / telemetry v5 in docs/loop_period_tracking.md; tests 5415 / 325 / 5712 / 51."

---

### WQ-048 D-BT-SQ Bridge Records — Update the charger records for D-BT-SQ removed and bridged with a fused link

- **Closed:** 2026-11-25 · **Outcome:** done-with-deviations
- **Executed by:** execution agent on Opus; acceptance checked by the orchestration session on Opus · **Round:** round-20261125-1
- **Commits / PR:** c21e40f (WQ-048: D-BT-SQ bridged and fused in the charger records), the renumbering commit D-132 to D-133 on branch wq-048, merge ca0e904; orchestrator follow-through in the archive commit (status note in `docs/charger_ic_search_2026-11-10.md`, Q-26, WQ-043 Updated line)

**What was done.** `docs/charger_bq25798_wiring_design_2026-11-05.md` revision r9-31 makes the bridged, fused link the baseline (B.5, PM8, PM1/PM4, F.2/F.3 rows and the loop proof, T-B-09, T-F-01, T-A-06c, FR-12, FR-51, H.11, L.5/L.6/L.8) and retires FR-48, T-D-15 and J.2 item 40 with the old text kept as history. `docs/charger_bq25798_custom_board_2026-11-10.md` revision r6 updates the D6 re-check, D7, EM25, section 1.3.2, Table 1.12, Table 2.8 (new rows for the normal pack-on-VCHG state and an open bridge fuse), FR-48/T-D-15 (retired), FR-51 and T-K-04, and adds dated superseded notes to the review rows that recorded "FR-48 stays". `docs/charger_replacement_evaluation_2026-11-05.md` carries a top-level D-125 note and marks condition 4 ruled. `hardware/charger_evm_r8/README.md` (lines 76, 148) and `LAYOUT_DECISIONS.md` (441-443) follow. A `Claude (proposed)` row D-133 Bridge-Open Check replaces FR-48: an Idle ACK probe of 0x6B against V_batt and the FR-51 open-path criteria in Run.

**Why.** Ricky ruled D-BT-SQ removed and bridged with an inline fuse and no keep-alive (D-125 D-BT-SQ Bridged); several records still described a fitted or conditionally bridged diode, and FR-48 would latch on the normal state.

**Deviations.** (1) The agent took D-132 from `wq.py next` before the orchestrator committed D-132 Exact Tick In Fw39 on main; the branch renumbered its row to D-133 before the merge (work-queue-add "Numbering across branches"). (2) README line 76 (the D-BT-SQ block-table row) was edited although the scope did not name it; without it the acceptance grep still showed a fitted diode. (3) The verification glob also matches `docs/charger_ic_search_2026-11-10.md`, which no item owned; the orchestrator added a dated D-125 status note at its head instead of tagging its 23 mentions. (4) The fuse rating stays `TODO(verify: fuse datasheet)`; the ATM 5 A recommendation is recorded as not a ruling and raised as Q-26 Bridge Fuse Part. D6 verdict: the ship-FET omission survives on other grounds (reverse path BAT to BATFET to an unloaded SYS, reaching VBUS only in OTG/backup modes that the G.1 never-write rules exclude; D-BC-FC and D-BC-RG block reverse flow into the MB; the link fuse covers a VCHG-net short; parked drain 0.41-0.58 mAh/day); the cost is that firmware can no longer disconnect the pack from the charger.

**Verification.** `grep -n "D-BT-SQ" docs/charger_*.md hardware/charger_evm_r8/README.md`: 117 hits; 49 without a D-125 / r9-31 / r6 / retired / superseded tag, of which 23 are in `charger_ic_search_2026-11-10.md` (now covered by its head note), 12 in the evaluation document's round-2 panel and bench record (covered by its top-level D-125 note), and 14 in the wiring design (a revision-log row, MB keep-out geometry history, and continuation lines of paragraphs that open with an r9-31 note); README 0 untagged. The orchestrator spot-read the D-133 row and the D6 row (custom-board line 1265). Docs-only: no build or test applies. Owner review pending outside this archive: D-133 Bridge-Open Check (proposed), the D6 re-check, Table 2.8 new rows (about lines 1848-1854), WD B.5 r9-31 paragraph (about line 2073) and WD T-B-09 (about line 3633).

**Follow-ups.** Q-26 Bridge Fuse Part (raised). WQ-043 BQ25798 Charger Firmware gained an Updated line: D-133 needs a ruling first, and pin 32 `BT_SEQUENCE_ENABLE` now drives no part. Draft never-rotated CLAUDE.md bodge record for Ricky (D-100 CLAUDE.md Edit Authority), to add once the rework is done: "Hardware bodge record (date): D-BT-SQ removed, fused VBT-VCHG bridge fitted. D-BT-SQ (RT1987 between VCHG and VBT) was removed from the MB and a fused link fitted from C-D12 pad 1 (VBT) to C-D11 pad 1 (VCHG), per D-125 D-BT-SQ Bridged and WD B.5 / PM8 (r9-31). The battery is always connected to the charger; there is no keep-alive; the fuse is the only protection of the pack-fed VCHG net. Fuse: [part, rating], TODO(verify: fuse datasheet). BT_SEQUENCE_ENABLE (pin 32) drives an EN trace with no part. FR-48 and T-D-15 are retired (replacement D-133 Bridge-Open Check). A rework that refits D-BT-SQ must revert the link, the design records and the charger firmware assumptions together."

---

### WQ-054 Charger Handoff Refresh — Bring the charger firmware hand-off up to revision r9-30

- **Closed:** 2026-11-25 · **Outcome:** done
- **Executed by:** the "EVM design updates" session (local_5715d977) at Ricky's request; acceptance checked by the orchestration session on Opus · **Round:** round-20261125-1
- **Commits / PR:** a311fd8 (charger r8 README: bring section 7 firmware hand-off up to r9-30 and D-125)

**What was done.** `hardware/charger_evm_r8/README.md` section 7 was amended to design revision r9-30: a 7.1 amendment note; the 7.2 key correction (fw v37 key `'4'` toggles `REGEN_ENABLE`; pin 5 is `J` sub-command 4) and the D-121 purge-gate line; Table 7.2 gained an FR-46 row marked safety-carrying, the FR-47(a) OVN removal, an "FR-48 under D-125" row and the FR-20 content/layout split; Table 7.3 gained seven r9-30 rows (FR-07 raise budget and I2C engine, FR-14(a) window thresholds, FR-41(iii), FR-41(vii), REG05 regen image, T-D-12 re-raise); section 7.5 lists both pending IO CSV edits (rows 19 and 22).

**Why.** WQ-043 BQ25798 Charger Firmware implements README section 7, which stopped at r9-26 and omitted the r9-30 rulings of 2026-11-16 (D-96), the FR-46 safety status and one of the two pending CSV edits.

**Deviations.** The edit was made by another session before the item was dispatched, not by an execution agent of this round. It also carries the D-125 FR-48 status row, which is WQ-048 D-BT-SQ Bridge Records territory; that row only points at D-125 and does not rewrite FR-48, so WQ-048 keeps the FR-48 text.

**Verification.** `grep -n "r9-30\|FR-46\|FR-20" hardware/charger_evm_r8/README.md` returns lines 37, 231, 373, 400, 402, 433, 460, 463, 464, 469, 475-479, 493-499, 502, 522, 831, 838; the FR-46 row is line 463, the FR-20 split line 469, the CSV edits lines 519-523. `git show --stat a311fd8` touches only the README. The r9-30 G.2 line citations were not re-read against the design document in this check.

**Follow-ups.** none

---

### WQ-006 Feedforward Bench Calibration — Calibrate the DRIVE_FF constants on the bench against fw v38

- **Closed:** 2026-11-24 · **Outcome:** superseded-by WQ-047
- **Executed by:** orchestration session on opus (owner-review intake, Review 2/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item is superseded by WQ-047 Feedforward Model Reconciliation.

**Why.** Every feedforward plant constant was `TODO(calibrate)`, and this item would have fitted them on the bench.
Ricky ruled that the effective mass and the feedforward constants are resolved by reconciliation with the thesis
modeling repository's adjusted feedforward model instead (D-119 Feedforward Enable Policy, chat 2026-11-24: "WQ-006
can be superseded by the modeling repo reconciliation").

**Deviations.** None. A bench A/B after the flash remains the owner-verifiable line of WQ-008 Drive Feedforward
Firmware.

**Verification.** Not verified (no work done).

**Follow-ups.** WQ-047 Feedforward Model Reconciliation.

---

### WQ-029 Share Span Tools Mirror — Mirror the fw v29 command-following share span in governor_model

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-16 Share Span Tools Mirror in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-16 Share Span Tools Mirror.

---

### WQ-030 Walk Cut Fidelity — Find why the walk cuts about 75x more often than the board

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-17 Walk Cut Fidelity in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-17 Walk Cut Fidelity.

---

### WQ-031 MPC Release Preview — Make the MPC single-source release preview and HOLD state source-aware

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-18 MPC Release Preview in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-18 MPC Release Preview.

---

### WQ-032 Compressed-Cycle Walk Release — Model the F1-disarm release and rev 6 inhibit in the walk

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-19 Compressed-Cycle Walk Release in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-19 Compressed-Cycle Walk Release.

---

### WQ-033 Selector-Aware Matched DP — Re-solve the ftp75c matched DP under the source selector

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-20 Selector-Aware Matched DP in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-20 Selector-Aware Matched DP.

---

### WQ-034 Campaign II Suite Corrections — Apply the campaign II suite re-pins, citation fixes and ledger notes

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-21 Campaign II Suite Corrections in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-21 Campaign II Suite Corrections.

---

### WQ-035 HIL Suite Review Nits — Close the fw v28 tooling review nits

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-22 HIL Suite Review Nits in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-22 HIL Suite Review Nits.

---

### WQ-036 Joint Leg MDAC Band — Tighten the fw26-clamp-joint MDAC tolerance from the campaign readings

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-23 Joint Leg MDAC Band in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-23 Joint Leg MDAC Band.

---

### WQ-037 MPC Single-Source Deferral — Model the board's deferred cut in the MPC single-source surrogate

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-24 MPC Single-Source Deferral in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-24 MPC Single-Source Deferral.

---

### WQ-038 MPC Candidate Cost — Settle the CANDIDATE_COST_MS_NOMINAL rule from campaign data

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-25 MPC Candidate Cost in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-25 MPC Candidate Cost.

---

### WQ-039 Replay Suite Low Batch — Apply the campaign-B A5 suite-LOW fixes to the replay half

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-26 Replay Suite Low Batch in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-26 Replay Suite Low Batch.

---

### WQ-040 Report Hydrogen Basis — Finish the report-stage hydrogen basis and pricing-lambda record

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-27 Report Hydrogen Basis in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-27 Report Hydrogen Basis.

---

### WQ-041 HIL Plant Battery Floor — Align the HIL plant pack and ftp75c legs with the 7.4 V UV_BATT floor

- **Closed:** 2026-11-24 · **Outcome:** closed-wontdo
- **Executed by:** orchestration session on opus (owner-review intake, Review 1/8) · **Round:** —
- **Commits / PR:** — (not executed)

**What was done.** Nothing was executed. The item was parked as I-28 HIL Plant Battery Floor in `docs/IDEAS.md`.

**Why.** Ricky kept the HIL campaign program held until he sets new goals and ruled that the held tooling items park as ideas (D-115 HIL Campaign Hold Rule, Q-01 HIL Campaign Hold, chat 2026-11-24).

**Deviations.** The outcome is a park, not a refusal: the relevant ideas are unparked into new queue items when the new goals exist. The item text as queued is preserved at commit `457afc2` (`docs/WORK_QUEUE.md`).

**Verification.** Not verified (no work done).

**Follow-ups.** I-28 HIL Plant Battery Floor.

---

### WQ-028 HIL Tooling Hygiene — Fix the stale drain-mirror banner and the campaign D-F documentation residue

- **Closed:** 2026-11-23 · **Outcome:** done
- **Executed by:** execution agent on opus; orchestrator verification on opus · **Round:** round-20261123-1 (work-queue-kit pilot round)
- **Commits / PR:** `f898813` (branch `wq-028`, merged into `wq-kit-migration`)

**What was done.** The banner above `SOC_BAND_DRAIN_SCENARIO_NAMES` in `tools/hil_plant_sim.py` now states that both
offline mirrors derive from the tuple (`gen_dp_ems_table.SOC_BAND_DRAIN_SCENARIOS`, `ems_walk._sim_drain_scenarios()`).
`docs/modeling/ftp75c_regen_cycle_design_20260902.md` sections 4.5 and 10.4 state the measured realizable fraction 0.63
with its basis (campaign `hil_report_20260902_220604`); the modelled 70.7 % is kept and marked superseded.
`docs/HIL_SCENARIOS.md` records the `ems-mpc-single` end-of-Run topology on campaigns F, I and II. In
`tools/gen_dp_ems_table.py` `main()`, the overwrite refusal runs before `prepare_problem()` and the summary print
(`--dry-run` exempt; the late check stays as a backstop); two tests in `tools/test_gen_dp_ems_table.py` pin this.

**Why.** Four leftovers of campaigns D, E and F (legacy WORK_QUEUE 7b-b5, 7b-b7, 7b-b9 finding F6) left a banner naming
a symbol that no longer exists, a superseded 70.7 % figure, an undocumented single-source Run end, and a refused DP run
that solved and printed a full report first. The F6 check found the end topology flips with the plan polarity: battery
only (`switch` 0x26) on campaign I, fuel cell only (0x25) on campaign II.

**Deviations.** Campaign I data are cited beside campaign II, because the end topology depends on the plan polarity.
The documentation records the behaviour only; whether a single-source arm is released at Run exit stays with Q-08
FC-Only Re-Arm Persistence.

**Verification.** `grep -rn _SIM_SOC_BAND_DRAIN_SCENARIOS tools/` returns nothing. Agent: numpy set (miniforge;
test_gen_dp_ems_table, test_hil_plant_sim, test_ems_walk, test_mpc_ems) "1197 passed, 1 xfailed"; stdlib
(`--continue-on-collection-errors`) "5 failed, 2654 passed, 97 skipped, 1 xfailed, 2 errors". Orchestrator: re-ran
`tools/test_gen_dp_ems_table.py` after the merge, "103 passed"; ran the four reported stdlib failures on the pre-merge
commit `e8861a2` and all four fail there (pre-existing; the fifth needs numpy). The two collection errors are numpy-only
modules under the stdlib interpreter. Firmware targets not run (no firmware change).

**Follow-ups.** WQ-042 Stdlib Suite Repairs (the four pre-existing failures' causes, the collection guard, and the late
overwrite refusal in `tools/sdp_ems_solver.py`). Q-08 FC-Only Re-Arm Persistence gains the end-topology evidence.

---

Legacy work closed before 2026-11-23 is recorded in `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`,
`docs/firmware-versions.md` and `docs/WORK_QUEUE_CROSSWALK.md`. No legacy entry is back-filled here; the
crosswalk lists each legacy closure as a proposal that awaits Ricky's ruling (D-99 Legacy Triage Depth).
