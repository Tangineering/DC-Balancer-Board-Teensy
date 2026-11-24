# docs/WORK_QUEUE.md — outstanding work

The central planning document for this project. An **orchestration session**
schedules work rounds from it; **exploratory sessions** add to it; **execution
agents** receive one item at a time, with the item's text as their brief.
Finished items leave this file and land in `docs/WORK_COMPLETED.md` — this file
holds **only outstanding work**.

How to use it:

- Adding or editing an item → `.claude/skills/work-queue-add/SKILL.md`.
- Pulling a round, handing off, archiving → `.claude/skills/work-queue-run/SKILL.md`.
- The queue's canonical home is the default branch; a session that finds it
  only on a side branch merges that branch first.
- IDs are `WQ-NNN`, never reused. An item keeps its ID for life (queue →
  completed). Take a new ID from `python scripts/wq.py next`, which scans every
  branch, never from `next_id` below alone: side branches add items before they
  merge. `next_id` is kept one above the highest ID on any branch, and
  `wq.py check` fails when it is not.
- Order within the index is priority, then dependency order. It is not a
  promise of execution order — the orchestration session picks rounds.
- A `blocked:user` item names its question in `docs/OPEN_QUESTIONS.md` (`Q-nn`);
  the answer is logged in `docs/DECISIONS.md` (`D-nn`) and folded into the
  item. Ideas nobody has committed to live in `docs/IDEAS.md` (`I-nn`) until a
  decision promotes one into an item.
- Every item, decision, question and idea has a **name**: a 1–5 word noun
  phrase after its ID (`WQ-014 Fuel Cell Voltage`). Sessions write the ID
  and the name together whenever they refer to an item in text for the
  owner. Rules in `work-queue-add`, "Field rules".

```yaml
next_id: WQ-043
updated: 2026-11-23
```

## Index

| ID | Name | Title | Pri | Size | Status | Depends on | Track |
|----|------|-------|-----|------|--------|------------|-------|
| WQ-001 | H-20 Purge Characterisation | Measure the H-20 purge at 1 kHz and re-derive the UV_FC constants | P1 | M | blocked:owner-machine | — | bench |
| WQ-002 | Minority Share Bench Gates | Run the fw v28 share ladder and the CAL-6 dropout sweep on the bench | P1 | M | blocked:owner-machine | — | bench |
| WQ-003 | Feedforward HIL Legs | Run the HIL drive legs with the drive feedforward enabled | P1 | M | blocked:owner-machine | — | hil |
| WQ-004 | Delayed Reference Check | Verify the feedforward delayed reference against the real velocity estimator | P1 | M | queued | — | firmware |
| WQ-005 | BLG Version 10 | Define and ship one BLG v10 record for the feedforward and diagnostic fields | P1 | L | blocked:user | — | firmware |
| WQ-006 | Feedforward Bench Calibration | Calibrate the DRIVE_FF constants on the bench against fw v38 | P1 | M | blocked:owner-machine | WQ-005 | bench |
| WQ-007 | Feedforward Constant Generation | Generate the feedforward constants into drive_controller_coeffs.h | P1 | M | queued | WQ-006 | tooling |
| WQ-008 | Drive Feedforward Firmware | Ship the drive reference feedforward as fw v39 | P1 | L | blocked:user | WQ-003, WQ-004, WQ-006, WQ-007 | firmware |
| WQ-009 | Share Noise Bench Capture | Capture the 1 kHz share-noise BLG that settles the open noise questions | P2 | M | blocked:owner-machine | — | bench |
| WQ-010 | Share Noise Firmware Actions | Implement the fw v37 noise-review firmware actions F1, F3, F4 and F7 | P2 | L | queued | WQ-009 | firmware |
| WQ-011 | Telemetry Protocol V5 | Add fw_version, loop-rate and boxcar fields as telemetry protocol v5 | P2 | L | queued | — | firmware |
| WQ-012 | Deployed Pi Package | Commit the deployed Pi ROS 2 package and drive cycles to the repo | P2 | S | blocked:owner-machine | — | pi |
| WQ-013 | Pi Bridge And SDP | Request the Pi bridge battery-model, SAFE-fallback and SDP regen-demand changes | P2 | M | blocked:owner-machine | WQ-012 | pi |
| WQ-014 | Regen Node Diagnostics | Run the V_rgn node lab plan to locate the 0.85x sink | P2 | S | blocked:owner-machine | — | bench |
| WQ-015 | Droop Block Measurement | Measure the AD5443/OPA197 droop block with a DMM | P2 | S | blocked:owner-machine | — | bench |
| WQ-016 | Survivor Blanking Onset | Measure RT1987 conduction onset against the 30 ms survivor blanking | P3 | S | blocked:owner-machine | — | bench |
| WQ-017 | Share Cut Latency Bench | Measure the share-staircase FC cut latency from a bench log | P3 | S | blocked:owner-machine | — | bench |
| WQ-018 | Asymmetry Share Sweep | Run the open-loop share sweep above 0.60 A and re-test the +8.1 % residual | P3 | M | blocked:owner-machine | — | bench |
| WQ-019 | VESC Regen Ceiling | Characterize the VESC commanded-versus-delivered regen mapping | P3 | M | blocked:owner-machine | — | bench |
| WQ-020 | Dark-Node Decay Capture | Capture the bus and V-MOT dark-node decay on the bench | P3 | S | blocked:owner-machine | — | bench |
| WQ-021 | Bus Aux Load Capture | Measure the standstill bus load and the VESC behaviour below 5 V | P3 | S | blocked:owner-machine | — | bench |
| WQ-022 | Firmware Housekeeping Package | Ship the charger-independent items of the old fw v38 package | P3 | L | queued | — | firmware |
| WQ-023 | HIL Tooling Housekeeping | Fix the stale replay fw-version pin and the failing dp_results_db test | P3 | S | queued | — | tooling |
| WQ-024 | Benchlog Analyzer Executable | Rebuild BenchLogAnalyzer.exe from the current package | P3 | S | queued | — | tooling |
| WQ-025 | Wall-Clock Test Flakes | Pin the adaptive hi-fi substep in every tight-tolerance test | P3 | M | queued | — | tooling |
| WQ-026 | H-20 Design Note Corrections | Fold the phase-B corrections into the hydrogen-map documents | P3 | S | queued | — | docs |
| WQ-027 | HIL Doc Line Citations | Replace stale file:line citations in three HIL documents | P3 | M | queued | — | docs |
| WQ-042 | Stdlib Suite Repairs | Repair the pre-existing stdlib suite failures and collection errors | P3 | M | queued | — | tooling |
| WQ-029 | Share Span Tools Mirror | Mirror the fw v29 command-following share span in governor_model | P3 | M | blocked:user | — | tooling |
| WQ-030 | Walk Cut Fidelity | Find why the walk cuts about 75x more often than the board | P3 | M | blocked:user | WQ-029 | ems |
| WQ-031 | MPC Release Preview | Make the MPC single-source release preview and HOLD state source-aware | P3 | M | blocked:user | — | ems |
| WQ-032 | Compressed-Cycle Walk Release | Model the F1-disarm release and rev 6 inhibit in the walk | P3 | M | blocked:user | — | ems |
| WQ-033 | Selector-Aware Matched DP | Re-solve the ftp75c matched DP under the source selector | P3 | L | blocked:user | — | ems |
| WQ-034 | Campaign II Suite Corrections | Apply the campaign II suite re-pins, citation fixes and ledger notes | P3 | M | blocked:user | — | hil |
| WQ-035 | HIL Suite Review Nits | Close the fw v28 tooling review nits | P3 | S | blocked:user | — | hil |
| WQ-036 | Joint Leg MDAC Band | Tighten the fw26-clamp-joint MDAC tolerance from the campaign readings | P3 | S | blocked:user | — | hil |
| WQ-037 | MPC Single-Source Deferral | Model the board's deferred cut in the MPC single-source surrogate | P3 | M | blocked:user | — | ems |
| WQ-038 | MPC Candidate Cost | Settle the CANDIDATE_COST_MS_NOMINAL rule from campaign data | P3 | S | blocked:user | — | ems |
| WQ-039 | Replay Suite Low Batch | Apply the campaign-B A5 suite-LOW fixes to the replay half | P3 | S | blocked:user | — | hil |
| WQ-040 | Report Hydrogen Basis | Finish the report-stage hydrogen basis and pricing-lambda record | P3 | S | blocked:user | — | tooling |
| WQ-041 | HIL Plant Battery Floor | Align the HIL plant pack and ftp75c legs with the 7.4 V UV_BATT floor | P3 | M | blocked:user | — | hil |

Status values: `queued` · `claimed:<session or round>` · `blocked:<what>` ·
`blocked:user` (needs a decision only the owner can make — the item says which)
· `blocked:owner-machine` (needs data, hardware or a platform only the owner
has — the item says exactly what to run) · `blocked:owner-review` (the
agent-verifiable half has landed; the owner must approve the content before
the item is archived — cleared with the `owner-review` skill).

Mechanical edits (claim, un-claim, archive, invariant check) go through
`python scripts/wq.py …`; see `work-queue-run`.

Tracks: `firmware`, `bench`, `hil`, `ems`, `pi`, `tooling`, `docs` (shipping order). The items were migrated on
2026-11-23 from the legacy queue; `docs/WORK_QUEUE_CROSSWALK.md` maps every legacy anchor to its new ID.

---

## Items

### WQ-001 H-20 Purge Characterisation — Measure the H-20 purge at 1 kHz and re-derive the UV_FC constants

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0i-1)
- **Depends on:** — · **Blocks:** —

**Context.** fw v30 (`767be0d`, `docs/fw30_fc_purge_uv.md`) set the purge-tolerant UV_FC limits from working figures:
`teensy_controller/teensy_controller.ino:2171` `#define LIMIT_V_FC_MIN 4.5f` and `:2279`
`#define UV_FC_PURGE_LOCKOUT_MS 30000u`, plus `UV_FC_DWELL_LATCH_MS` 1000 ms and the bus rail's 0.05 leak (break-even
purge interval 4.2 s). These constants are on the flashed board (fw v37 rev 2 inherits them). Only 50 Hz Pi-bag data
exist: period 10.34 s, duration 100-140 ms (+/-20 ms per edge), floor approximately 1 V
(`docs/reviews/battery_isolation_2026-11-07/facts_prior.md:188-189`). Until the purge is measured, the operating rule
keeps the Pi share command strictly inside (0.15, 0.85) on the testbed. The 2026-11-08 purge-handling ruling (memory
`operator-ruling-fc-purge-handling.md`) relies on purge timing. The same capture supplies the purge script for WQ-041
HIL Plant Battery Floor, and the open fw v30 rulings are Q-06 FC Purge UV Rulings.

**Scope.**
- On the bench, log at 1 kHz with State 98 `'K'` and both sources live: purge duration and interval, the V_fc floor,
  the loaded knee (7.8 V at 2.6 A per the brochure, `TODO(verify: H-20 datasheet)`), the TPS61288 VIN-UVLO dropout and
  soft-start recovery, which path fires (`ERR_UV_FC` or the share loop's cut of `FC_BUS_ENABLE`), and V_bus and I_batt
  across one purge.
- Re-derive `LIMIT_V_FC_MIN`, `UV_FC_DWELL_LATCH_MS`, the leak (split out `UV_FC_DWELL_LEAK` if the interval is under
  4.2 s) and `UV_FC_PURGE_LOCKOUT_MS` in `docs/fw30_fc_purge_uv.md` section 7.
- Close the purge-timing TODO in `docs/HIL_PLANT.md` and the 2026-09-15 datapoint in `docs/boost-bringup-debug.md`.
- Out of scope: changing the constants in firmware (a follow-up firmware item cites the re-derivation); the fw v30
  rulings (Q-06 FC Purge UV Rulings).

**Acceptance.**
- Agent-verifiable: `docs/fw30_fc_purge_uv.md` gives each constant's measured basis and names the BLG files.
- Owner-verifiable: the logs were taken on the bench with the H-20 and are committed under `logs/`.

**Verification.** Run the `benchlog-agent-analysis` skill on the purge logs; record the BLG names and the re-derived
values in the completion entry.

---

### WQ-002 Minority Share Bench Gates — Run the fw v28 share ladder and the CAL-6 dropout sweep on the bench

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 3-b10, 0f-b6, 0d-b2; the bench requirement of 0c-13)
- **Depends on:** — · **Blocks:** —

**Context.** fw v28 lowered `SHARE_MINORITY_I_MIN_A` to 0.125 A (D = 0.25 V); the constants are still in the tip
(`teensy_controller/teensy_controller.ino:3225` `SHARE_MINORITY_I_MIN_A = 0.125f`, `:3308` `SHARE_HANDOFF_MIN_A = 0.10f`,
`:3322` `SHARE_HANDOFF_LIVE_A = 0.12f`). Whether a channel still conducts at a 0.125 A minority under the scheduled
droop is a bench hypothesis that the HIL plant cannot test (it has no light-load model). The fw v28 design record names
two bench gates (`docs/fw28_source_selector.md:607-610`): the fw v6 ladder at commanded shares 0.125 and 0.875 on one
profile (no source dropout at either band edge, bus minimum at or above 15.75 V), and the two-axis dropout-boundary
sweep CAL-6 per channel direction (`controller_design/bench_calibration_manual.md:176`, second pass CAL-6.6 at `:344`).
The share-sweep whitepaper's conclusions 11 and 15 ask for the same two-axis sweep (setpoint at fixed I_max, and I_max
at fixed setpoint), with WP0073 / WP0100 repeated on the 2S pack instead of the 1.0-1.35 ohm bench supply. Existing
brackets: FC-minority (0.245, 0.29] A at 1.6 A total; BT-minority (0.381, 0.399) A at 1.6-1.7 A. The 2026-09-03 Step 0
(legacy 0c-13, `0848c91`) added a requirement: hold |dr/dt| < 1 /s for the static boundary and repeat at the slew
ceiling for the dynamic boundary. The CAL-6.1 prerequisites (`bench_calibration_manual.md:194-216`) are stale: they
cite a 0.30/I_tot production floor and fw v19 handoff thresholds 0.15 / 0.20 A. Two constraints apply: the fw v30
operating rule keeps the Pi command strictly inside (0.15, 0.85) on the H-20 until WQ-001 H-20 Purge Characterisation
lands, and under fw v28 a command at or beyond 0.15 / 0.85 below the 0.25 A gate selects a single source. None of
these gates has run.

**Scope.**
- Agent (before the bench run): re-derive the CAL-6.1 prerequisites for the current constants (whether a
  lowered-floor `BENCH_TEST` build is still needed at 0.125 A, and its override value), reconcile the ladder's
  0.125 / 0.875 shares with the fw v28 band edges and the fw v30 operating rule (bench supplies in place of the H-20
  if needed), and append a dated revision note to the manual; do not rewrite other CAL sections.
- Owner, with State 98 `'K'` logging at 1 kHz: the ladder profile; CAL-6.2 to CAL-6.5 for both directions,
  BT-minority on PSU-B and on the pack; static (|dr/dt| < 1 /s) and dynamic (slew ceiling) passes; then CAL-6.6.
- Agent: analyse the logs with the `benchlog-agent-analysis` skill and score them against CAL-6.5.
- Out of scope: firmware changes beyond a `BENCH_TEST` override build; the AD5443/OPA197 measurement (WQ-015 Droop
  Block Measurement).

**Acceptance.**
- Agent-verifiable: `bench_calibration_manual.md` CAL-6.1 names the current constants; a results note gives the static
  and dynamic dropout boundary per channel direction and source, and the ladder's bus minimum.
- Owner-verifiable: the runs are done; the BLG logs and the bench-build commit are recorded in the CAL-6 run sheet
  (`bench_calibration_manual.md:403`).

**Verification.** Run the `test` skill on any override build; record the log names, the boundary table and the bus
minimum in the completion entry.

---

### WQ-003 Feedforward HIL Legs — Run the HIL drive legs with the drive feedforward enabled

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** hil · **Env:** hil-rig
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-1)
- **Depends on:** — · **Blocks:** WQ-008

**Context.** Commit `adc47c1` (merged in `68ca745`, 2026-11-23) added a 2-DOF drive reference feedforward on top of
fw v38 behind `USE_DRIVE_FEEDFORWARD`, default OFF (`teensy_controller/teensy_controller.ino:4390`), so the default
build is fw v38 bit for bit. The simulation on the nominal plant predicts a step overshoot of at most 1.3 % (fw v38
8.9-22.5 %), a UDDS 50 Hz RMS speed error of 0.0024 m/s (fw v38 0.0050) and a braking peak of -6.3 A (fw v38 -12 A).
Nothing was measured on the HIL rig or the bench (`docs/drive_ff_prototype.md` section 6, "Not done: HIL campaign,
bench run, flash"). Section 4.6 of that note predicts that the 1x ripple current is unchanged by the feedforward. These
drive legs are not part of the held EMS campaign program (Q-01 HIL Campaign Hold); the 2026-11-04 drive-ripple run
took place under the hold.

**Scope.**
- Build two HIL images (`HIL_SIM 1`, `USE_ETHERNET 1`): fw v38 with `USE_DRIVE_FEEDFORWARD 0` and with `1`.
- Run `ems-drive-cycle`, `ems-y-b30-v1`, `drive-ripple-meas`, `drive-ripple-force` and `pi-silence` on both images
  (`docs/HIL_USER_MANUAL.md` section 5, "Running a subset").
- Compare the drive-ripple 1x currents, the step overshoot and the Run-window RMS speed error (v_actual - cmd_v_sp,
  State 2, t >= 2 s, as in the CLAUDE.md addendum of 2026-11-04) between the two images.
- Record the result in `docs/drive_ff_prototype.md` section 6 and close its section 7 item 5.
- Out of scope: changing the feedforward default (WQ-008 Drive Feedforward Firmware); suite band re-pins for the step
  region (record the new figures only).

**Acceptance.**
- Agent-verifiable: `docs/drive_ff_prototype.md` states, per leg, both images' 1x currents, step overshoot and RMS
  speed error, with the report folder names.
- Owner-verifiable: the two HIL runs completed on the rig; the ripple-leg 1x currents of the two images agree within
  the suite's +/-15 % lock-in band; the step overshoot with the feature ON is below the fw v38 figure.

**Verification.** Run the `hil-agent-analysis` skill on the two report folders; cite the folder names in the completion
entry.

---

### WQ-004 Delayed Reference Check — Verify the feedforward delayed reference against the real velocity estimator

- **Status:** queued · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-4)
- **Depends on:** — · **Blocks:** WQ-008

**Context.** The feedforward compares the feedback error against a reference delayed by Td_est(v). The simulation's
measurement delay is the same Td_est model that the firmware compensates, so the simulated benefit is a best case
(`docs/drive_ff_prototype.md` section 7 item 2). The host-native encoder-defect harness
(`test/encoder_defect_harness.cpp`, target `run_tests_encoder`) drives edges through the real ISRs and closes the drive
loop on the firmware's own speed estimate (`docs/encoder_defect_harness.md`), so it can measure the estimator's real
delay without the bench.

**Scope.**
- Build the feature-ON configuration in the encoder harness and measure the lag between the true speed and the
  firmware estimate across 0.3-2.7 m/s and during ramps.
- Compare the measured lag with Td_est(v) as the feedforward uses it; report the error in the delayed reference.
- If the error is material, propose the correction as a new queue item; do not change the firmware here.
- Out of scope: the bench comparison (WQ-006 Feedforward Bench Calibration); the default flip (WQ-008 Drive
  Feedforward Firmware).

**Acceptance.** A table of measured estimator lag against Td_est(v) at five or more speeds is committed in
`docs/drive_ff_prototype.md`, with the harness command that reproduces it; `run_tests_encoder` passes.

**Verification.** Run the `test` skill for `run_tests_encoder`; cite the table in the completion entry.

---

### WQ-005 BLG Version 10 — Define and ship one BLG v10 record for the feedforward and diagnostic fields

- **Status:** blocked:user · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-2 and the BLG v10 part of 0k-3)
- **Depends on:** — · **Blocks:** WQ-006

**Context.** Two legacy entries planned a BLG bump, and one bump must carry both. The bench evaluation of the drive
feedforward (WQ-006 Feedforward Bench Calibration) needs `driveFf_iFF` and the delayed reference `driveFf_vErrRef` to
separate the feedforward contribution from the feedback contribution; `docs/drive_ff_prototype.md` section 7 item 4
leaves open whether a BLG field is needed or offline reconstruction suffices. The 2026-11-04 plan also listed a
"BLG v10" for diagnostics (`docs/fw37_planning_2026-11-04.md:390`: `switch_state`, `ag105_status_raw` and the charger
flag byte in the spare bytes) and, for an exact per-slot encoder pitch map, about 13 B of encoder fields
(`docs/fw37_planning_2026-11-04.md:315`: the last accepted A-rise `micros()`, `encPosAtLastEdge`, the last stored period
and `posMag`). The BLG is v9 since fw v28 rev 5 (`teensy_controller/teensy_controller.ino:5754`
`#define LOG_FORMAT_VERSION 9u`, 116 B records). The Ag105 field depends on Q-02 Ag105 Item Retirement.

**Owner decision needed.** Q-04 BLG Version 10 Content: which fields go into BLG v10 — (a) the two feedforward fields
(or rule that offline reconstruction suffices), (b) the diagnostics byte set without the Ag105 status, (c) the encoder
pitch-map fields. Ruling "none" closes this item with no code change and unblocks WQ-006.

**Scope.**
- Append the ruled fields to the BLG record as v10; keep v1-v9 decoding byte-identical; update
  `tools/decode_benchlog.py`, `tools/benchlog_analysis` and `make_test_blg`.
- Use the `orchestrated-feature` skill (firmware change, `self-review`, all four test targets).
- Out of scope: enabling the feedforward by default (WQ-008 Drive Feedforward Firmware); the analyzer executable
  rebuild (WQ-024 Benchlog Analyzer Executable, re-run after this item lands).

**Acceptance.**
- `run_tests`, `run_tests_bench`, `run_tests_hil` and `run_tests_encoder` pass with 0 warnings; a decoder test reads a
  v10 record and every v1-v9 fixture unchanged.
- Or: the ruling for no BLG change is recorded as a decision row and the item closes.

**Verification.** Run the `test` skill for the four targets and the decoder's own test suite; record the BLG version and
the record size in `docs/firmware-versions.md`.

---

### WQ-006 Feedforward Bench Calibration — Calibrate the DRIVE_FF constants on the bench against fw v38

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-3)
- **Depends on:** WQ-005 · **Blocks:** WQ-007, WQ-008

**Context.** Every plant constant of the feedforward is `TODO(calibrate)`, for example
`teensy_controller/teensy_controller.ino:15273` `constexpr float DRIVE_FF_K_F = 0.7538f; // N/A TODO(calibrate):
ETA_DT inside`. `docs/drive_ff_prototype.md` section 7 item 1 lists `DRIVE_FF_K_F` (ETA_DT), the braking-side force
per amp (section 4.4), `DRIVE_FF_F_C` (warm against cold), `DRIVE_FF_B_EFF`, `DRIVE_FF_M_EFF` and `DRIVE_FF_GAIN`. The
2026-11-04 bench (ML0226) measured F approximately 2.92 v^0.26 N, K_F 0.7538 N/A and m_eff 3.5 kg, with a warm-up of
approximately 0.17 A over 150-250 s (`docs/fw37_planning_2026-11-04.md` section 10.3). The friction test procedure
`docs/bench_friction_test_procedure_20261123.md` exists only in the operator's main checkout and is not committed
(2026-11-23); no line of it is cited here.

**Scope.**
- Ask the operator to commit the friction procedure first; it is the operator's file.
- On the bench, run the friction procedure, then step and UDDS segments with fw v38 (feature OFF) as the A/B control
  and with the feature ON, logging 1 kHz BLG (`'K'`).
- Fit the six constants; write the fitted values and their fit residuals into `docs/drive_ff_prototype.md`.
- Out of scope: writing the constants into the firmware (WQ-007 Feedforward Constant Generation).

**Acceptance.**
- Agent-verifiable: the fit script and its output reproduce each constant from the committed BLG files.
- Owner-verifiable: the bench runs completed; the logs are committed under `logs/` with their names cited.

**Verification.** Run the `benchlog-agent-analysis` skill on the logs; record the BLG names and fitted values in the
completion entry.

---

### WQ-007 Feedforward Constant Generation — Generate the feedforward constants into drive_controller_coeffs.h

- **Status:** queued · **Priority:** P1 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-5)
- **Depends on:** WQ-006 · **Blocks:** WQ-008

**Context.** The feedforward constants are hand literals in the `.ino` (`teensy_controller/teensy_controller.ino:15273`
for `DRIVE_FF_K_F`). `drive_controller_coeffs.h` is generated by `controller_design_MIMO/synthesize_drive_siso.py` and
is never hand-edited. `docs/drive_ff_prototype.md` section 7 item 3 asks that the feedforward constants come from
`controller_design_MIMO/plant_mimo.py` through the same generator, so that the model and the firmware cannot diverge.

**Scope.**
- Extend the generator to emit the `DRIVE_FF_*` constants from `plant_mimo.py` into `drive_controller_coeffs.h`, with
  the values calibrated by WQ-006 Feedforward Bench Calibration.
- Replace the `.ino` literals with the generated symbols; keep the default build (feature OFF) byte-identical in
  behaviour.
- Regenerate the replay vectors only if the generator changes them, and state so.
- Out of scope: the default flip (WQ-008 Drive Feedforward Firmware).

**Acceptance.** Regenerating the header twice is idempotent; `validate_drive_siso` passes; the four test targets pass
with 0 warnings; with `USE_DRIVE_FEEDFORWARD 0` the drive replay vectors are unchanged.

**Verification.** Run the `test` skill and `controller_design_MIMO/validate_drive_siso.py`; record the header hash in the
completion entry.

---

### WQ-008 Drive Feedforward Firmware — Ship the drive reference feedforward as fw v39

- **Status:** blocked:user · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-6)
- **Depends on:** WQ-003, WQ-004, WQ-006, WQ-007 · **Blocks:** —

**Context.** The prototype (`adc47c1`) is compiled in but OFF (`teensy_controller/teensy_controller.ino:4390`
`#define USE_DRIVE_FEEDFORWARD 0`). fw v38 (`b73983f`, the C-04 drive law, `FW_VERSION 38` at
`teensy_controller.ino:4305`) is pending flash. The legacy entry names this item the fw v39 candidate, to follow the
HIL legs, the bench calibration, the delayed-reference check and the constant generation.

**Owner decision needed.** Q-03 Feedforward Enable Policy: enable the feedforward by default, or put it behind a
State-98 key, a Pi command toggle, or both (a Pi toggle is a command-protocol extension).

**Scope.**
- Through the `orchestrated-feature` skill: apply the ruled enable policy, bump `FW_VERSION`, write the ledger row in
  `docs/firmware-versions.md` and the `.ino` changelog, run `self-review`, all four test targets and a Teensy 4.1
  compile.
- If a Pi toggle is ruled in, use the `protocol-bump` skill and coordinate with WQ-011 Telemetry Protocol V5.
- Out of scope: the bench A/B after the flash (the owner-verifiable line).

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; the Teensy compile passes in the bench and HIL
  configurations; the ledger row is present and marked PENDING FLASH.
- Owner-verifiable: the build is flashed and the bench A/B against fw v38 is recorded.

**Verification.** Run the `test` and `self-review` skills; record the commit and the test counts in the completion
entry.

---

### WQ-009 Share Noise Bench Capture — Capture the 1 kHz share-noise BLG that settles the open noise questions

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-1)
- **Depends on:** — · **Blocks:** WQ-010

**Context.** The fw v37 noise review (`docs/reviews/noise_fw37_2026-11-05/README.md`, `2259226`) found four questions that
the 50 Hz Pi bags cannot answer (section 7): the origin of the 6-24 Hz share floor (approximately 0.012 rms), the
speed-locked 10 Hz lines, the in-situ share-loop S/T at I_tot 0.7 A, and whether the purge-class dip detector fires
inside the 80-120 ms purge. Section 7 specifies one measurement for all four. The F3 purge freeze in WQ-010 Share Noise
Firmware Actions must not be built before the detector timing is confirmed (section 6, row F3). No BLG after ML0227
exists in `logs/`.

**Scope.**
- Owner, on the flashed firmware: steady cruise at approximately 2.2 m/s, 1 kHz BLG (`'K'`), `power_share_cmd` 0.16
  then 0.49, 30 s or more each, purges included and flagged.
- Agent: analyse with the `benchlog-agent-analysis` skill and write the answers into section 7 of the noise review.
- Out of scope: firmware changes and the repeat with synchronous current reads (both in WQ-010 Share Noise Firmware
  Actions).

**Acceptance.**
- Agent-verifiable: section 7 of the noise review states an answer to each of the four questions and cites the BLG
  names.
- Owner-verifiable: the run is recorded on the bench and the BLGs are committed under `logs/`.

**Verification.** `benchlog-agent-analysis`; record the BLG names and the four answers in the completion entry.

---

### WQ-010 Share Noise Firmware Actions — Implement the fw v37 noise-review firmware actions F1, F3, F4 and F7

- **Status:** queued · **Priority:** P2 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-3)
- **Depends on:** WQ-009 · **Blocks:** —

**Context.** `docs/reviews/noise_fw37_2026-11-05/README.md` section 6 ranks the firmware actions. F1: telemetry runs at
47.62 Hz with one duplicate row in 21 because the schedule re-bases on `millis()`; the code is unchanged at
`teensy_controller/teensy_controller.ino:6856-6861` (`if (millis() - lastSend > 20)` ... `lastSend = millis();`). F3: a
purge-aware share freeze (ratio windup +0.17..+0.41, post-purge I_fc kick up to 3.6x). F4: synchronous I_fc / I_batt
reads (pins 40/41 on both ADC modules). F7: a gate tolerance for `youlaController_Power()` like
`DRIVE_CTRL_GATE_TOL_US`; the section 9.1 finding that the loop runs at approximately 875-884 Hz bears on F7. F5
(telemetry boxcar means) is protocol v5 and lives in WQ-011 Telemetry Protocol V5; F2 waits on Q-05 Share Noise
Metric; F6 is I-01 1x Drive Canceller. On 2026-11-08 the operator ruled that purges are handled by refusing FC charging
before and during a purge and by a preemptive share shift toward the battery (memory
`operator-ruling-fc-purge-handling.md`); F3 must be designed against that ruling. fw v38 (`b73983f`) changed only the
drive law, so none of these actions has landed. The dependency on WQ-009 Share Noise Bench Capture applies to F3 only.

**Scope.**
- Through `orchestrated-feature`: F1 (`lastSend += 20` with `>=`), F4 (synchronous read; keep the single-sample OC_FC
  semantics; add a sync-read stub to the ADC mock) and F7 (gate tolerance plus a cadence test); F3 only after WQ-009
  confirms that the detector fires inside the purge.
- Check every test and HIL tool that pins the 21 ms telemetry cadence (README section 6, row F1).
- Out of scope: F2 (Q-05 Share Noise Metric), F5 (WQ-011 Telemetry Protocol V5), F6 (I-01 1x Drive Canceller), Pi
  changes (WQ-013 Pi Bridge And SDP).

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; a test asserts a 50.0 Hz send cadence with no duplicate
  over 1000 ms; a cadence test covers F7; the ledger row and the `.ino` changelog name F1, F4 and F7 (and F3 if built).
- Owner-verifiable: after the flash, the WQ-009 capture is repeated with the synchronous reads, and the I_fc - r*I_tot
  PSD of the two runs is compared for the F4 verdict.

**Verification.** Run the `test` and `self-review` skills; the HIL fast set on the rig is an owner-verifiable
follow-up.

---

### WQ-011 Telemetry Protocol V5 — Add fw_version, loop-rate and boxcar fields as telemetry protocol v5

- **Status:** queued · **Priority:** P2 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0j-1 and 0l-3 F5)
- **Depends on:** — · **Blocks:** —

**Context.** The v4 telemetry (58 B, checksum over bytes 1-56, PLAN.md section 6b) carries no firmware version, and the
Pi talks to the Teensy only over UDP, so no rosbag records which firmware produced it (the 22 imported bags have no
firmware version, `logs/rosbags/README`). The operator approved v5 (D-113 Telemetry V5 Approval). The proposal is
`docs/fw37_planning_2026-11-04.md` section 4 (lines 166-210): append `fw_version` (u16), `loop_hz_avg10` (u16) and
`loop_dt_max_us` (u16) before the checksum, approximately 73 B, with the v4 offsets kept so that a bridge tells v4 from
v5 by length. The noise review adds F5: 20 ms boxcar means of the analog channels with a snapshot or extremum for fault
visibility. Section 9.1 of the noise review measured the loop at approximately 875-884 Hz, which `loop_hz_avg10` would
record in every bag. fw v38 kept v4 (`docs/firmware-versions.md` row 38). The `charger_status` byte at offset 51 (Ag105
Table 6 status) may change meaning with the charger replacement (Q-02 Ag105 Item Retirement); decide in the round
whether v5 re-defines it.

**Scope.**
- Use the `protocol-bump` skill: field list, byte count, checksum span, `PROTOCOL_VERSION`, PLAN.md section 6b, tests,
  and a lockstep bridge change request for the Pi (D-102 Pi Files Reference-Only).
- Implement through `orchestrated-feature` (telemetry packing, the loop-period ring, the boxcar accumulators).
- Out of scope: the F1 send-cadence fix (WQ-010 Share Noise Firmware Actions); command-packet changes.

**Acceptance.** The four test targets pass with 0 warnings; a test checks the v5 length, every offset and the checksum
span; PLAN.md section 6b and the protocol memory note are updated; the bridge change request names every new offset.

**Verification.** The `protocol-bump` checklist and the `test` skill; record the byte count and the version in the ledger
row.

---

### WQ-012 Deployed Pi Package — Commit the deployed Pi ROS 2 package and drive cycles to the repo

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** S · **Track:** pi · **Env:** pi
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0j-2)
- **Depends on:** — · **Blocks:** WQ-013

**Context.** `references/EMS/Pi_2026-11-03/` holds the student's node sources (several dated versions of each node) and
cost-to-go `.mat` tables, but no `package.xml` or `setup.py` (checked 2026-11-23). The entry points that map
`teensy_bridge`, the EMS executables and `drive_cycle_node` to specific dated files are therefore unknown. Also missing:
`~/ros2_ws/src/fchev_ems/resource/` as deployed and `~/fchev/drive_cycles/`.

**Scope.**
- Ask the student (or the operator on the Pi) to copy `~/ros2_ws/src/fchev_ems/` and `~/fchev/drive_cycles/` as deployed
  into `references/EMS/` under a dated folder, unmodified.
- Record in `references/EMS/README.md` which dated file each entry point runs.
- Out of scope: changes to the node sources (WQ-013 Pi Bridge And SDP).

**Acceptance.**
- Agent-verifiable: the committed folder contains `package.xml`, `setup.py` and `resource/`; the README maps each entry
  point to a file.
- Owner-verifiable: the copy was taken from the running Pi.

**Verification.** List the folder; cross-check one entry point against a bag's node name.

---

### WQ-013 Pi Bridge And SDP — Request the Pi bridge battery-model, SAFE-fallback and SDP regen-demand changes

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** M · **Track:** pi · **Env:** pi
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-4 and 0k-4)
- **Depends on:** WQ-012 · **Blocks:** —

**Context.** This item collects the Pi-side actions of two reviews. From `docs/reviews/noise_fw37_2026-11-05/README.md`
(section 5.3 and the Pi list of section 6): set the bridge `pack_r_int_ohm` to approximately 0.025 ohm (still 0.050 at
`references/EMS/Pi_2026-11-03/EMS/ROS2/teensy_bridge_node_2026-10-31A.py:361`, "TODO measure") and `r_meas` to
approximately 1e-4 V^2, pending a pack-terminal step test; measure the H-20 purge flow so that `purge_g_s` is not zero.
From `docs/reviews/fw36_regen_2026-11-04/README.md`: add friction to the SDP `P_demand` regen arm; add a bridge SAFE
fallback within 250 ms; re-run RegenTest_v2 (decelerations steeper than coast-down) with a 1 kHz `'K'` BLG alongside.
Regen charging is disabled on this board revision (fw v37 rev 2, `AG105_VBATN_ISOLATED 0`), so the RegenTest_v2 re-run
waits for the replacement charger. Pi files in the repo are reference copies: changes go to a change request for the
PhD student (D-102 Pi Files Reference-Only). The stale-link fault-word overwrite is Q-09 Pi Bridge Change Request.

**Scope.**
- Write a dated `.md` change request for the student against the deployed package committed by WQ-012 Deployed Pi
  Package, naming each parameter, the friction term and the fallback timer with file and symbol.
- Owner: hand the request to the student; after deployment, record a bag with a stopped telemetry stream.
- Out of scope: the SDP share-command dwell (an EMS ruling; see Notes); firmware telemetry changes (WQ-011 Telemetry
  Protocol V5); edits to the reference copies.

**Acceptance.**
- Agent-verifiable: the change request exists and names every change with its target file and symbol.
- Owner-verifiable: the changes are deployed on the Pi; a bag shows the SAFE fallback within 250 ms of a stopped
  telemetry stream; RegenTest_v2 is re-run once a charger path is enabled.

**Verification.** Run the `rosbag-agent-analysis` skill on the post-change bags.

**Notes.** An SDP share-command dwell or hysteresis gives the largest single reduction of raw share variance, but it
changes the EMS economics and needs an EMS ruling (noise README section 6, Pi list).

---

### WQ-014 Regen Node Diagnostics — Run the V_rgn node lab plan to locate the 0.85x sink

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-1, the V-MOT against pin 39 half)
- **Depends on:** — · **Blocks:** —

**Context.** Legacy bench gate B1 asked for an Ag105 commissioning check and two DMM checks. The Ag105 half is proposed
for closure under Q-02 Ag105 Item Retirement: the `J` commissioning session ran on 2026-11-04 and ended in the ML0227
incident (`aa0f3df`), the Ag105 is being replaced by a BQ25798 charger path
(`docs/charger_replacement_evaluation_2026-11-05.md`; r8 PCBs ordered in `d16745d`, 2026-11-17), and the D-BT-SQ
disposition is ruled in that document. The V-MOT against pin 39 check stays live:
`docs/vrgn_measurement_error_2026-11-05.md` shows that V_rgn reads approximately 0.85x true through a knee-type sink on
the RGN-V node, most likely in the TL431 REF path (open cathode joint or open R-G) or a damaged pin-39 pad. The chopper
may then trip at approximately 30 V or never, and logged regen peaks were probably at least 24-26 V true. Section 7.6
(line 360 on) is the ordered lab plan, cheapest decisive step first.

**Scope.**
- Owner: run the section 7.6 steps in order on the bench (powered DMM of the node at R2-SNT, U-SNT pin 1 and the VG side
  of R-G, the VESC-disconnected check, the 8-18 V V-MOT sweep), stopping at the first decisive result.
- Agent: record each reading and the verdict in `docs/vrgn_measurement_error_2026-11-05.md` section 7, following the
  `bench-incident` skill conventions.
- Out of scope: any rework or firmware change (a new item follows the verdict).

**Acceptance.**
- Agent-verifiable: the document records each measured value with its condition and a ranked-site verdict.
- Owner-verifiable: the measurements were taken on the board.

**Verification.** Compare the recorded node voltages with the knee model of section 7.1.

---

### WQ-015 Droop Block Measurement — Measure the AD5443/OPA197 droop block with a DMM

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0c-14, 0h-ruling-9 (DMM half), 0e-18 and 0e-22 (intercept residual), 0f-b6, 0d-b2)
- **Depends on:** — · **Blocks:** —

**Context.** A desk analysis on 2026-09-03 (`docs/modeling/droop_authority_gap_20260903.md`, `0848c91`) localized the 4x
droop-authority loss. The 39 per-channel single-source slope fits in `asymmetry_fit_20260901/fit_summary.json` give
R/g = 0.455 +/- 0.006 against the designed 2.0136, a 4.0-4.7x deficit on both channels. Their no-load intercepts
(15.912-15.934 V) match the designed V_0 of 15.907 V, which confirms R_D1, R_D2, R_inj and the injection ratio. The
deficit therefore sits in the AD5443 to OPA197 block: the realized K_sns*A_v is 0.113-0.133 V/A against 0.502 V/A
designed. The INA253 A1/A3 hypothesis is refuted. Two mechanisms remain: M-A, the op-amp stage gain is not 5.02
(`ROP2-FC` 40.2 k / `ROP1-FC` 10 k; a unity buffer gives 0.401 ohm, a 4.02 k-for-40.2 k slip on ROP2 gives 0.562 ohm);
M-B, the ladder tap is short by about 3.8 (the AD5443 runs in voltage-switching mode at 3-62 mV, where the datasheet
characterizes nothing). Consequences: `RE_MAX` 2.014 and `K_DROOP` 0.30 are design intent that the board realizes at
0.45-0.54 and 0.068-0.080; the scheduled-k_d lever is about 4x smaller than designed. The `--droop measured` fit
(`c11a464`) also prefers a negative series intercept (-0.020 ohm against the modelled +0.033 ohm), which this reading
settles. `docs/respin_noise_notes_2026-11-05.md` section 2.5 asks for the same recheck before any re-spin, and
`docs/charger_bq25798_wiring_design_2026-11-05.md:919-920` keeps the OP-FC / MDAC-FC area clear because the measurement
is open.

**Scope.**
- Owner, following `docs/modeling/droop_authority_gap_20260903.md:241-271`: State 98, one source only, droop code
  g = 0.500, steady 1.000 A on that channel; with a 6.5-digit meter, measure per channel `FC-CURR` / `BT-CURR` (INA253
  output), net `N$7` (`MDAC.VREF` = `OP.+IN`) and `VDROOP` (`OP.OUT`). Design values: 0.1000 / 0.0500 / 0.2510 V.
  Repeat at 1.400 A if the meter is unreliable at tens of millivolts. With the board unpowered, measure `ROP1` and
  `ROP2` on both channels.
- Agent: compare the readings with the signature table at `droop_authority_gap_20260903.md:258-265` (unity buffer gives
  0.0500 V at VDROOP; the ROP2 slip gives 0.0701 V; a short ladder tap gives 0.0132 / 0.0663 V) and record which
  mechanism holds in a new dated measured section of that note; log a wrong part value with the `bench-incident` skill.
- Out of scope: any change to `K_DROOP`, `RE_MAX` or `share_controller_coeffs.h` (a follow-up item through the
  `regen-coeffs` skill); any resistor rework (an operator decision after the reading).

**Acceptance.**
- Agent-verifiable: the design note has a measured section with all six voltages, the four resistances and a stated
  mechanism (M-A, M-B or neither), plus the implied series intercept.
- Owner-verifiable: the readings were taken on the board.

**Verification.** Compare each reading with the three signature sets; record which set matches within 10 %, and the
date, firmware version and board state in the completion entry.

---

### WQ-016 Survivor Blanking Onset — Measure RT1987 conduction onset against the 30 ms survivor blanking

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 3-b5)
- **Depends on:** — · **Blocks:** —

**Context.** `SHARE_CUT_SURVIVOR_BLANK_MS = 30u` (`teensy_controller/teensy_controller.ino:4910`) is derived from the RT1987
datasheet: t_D_ON of approximately 8 ms plus a 19.8 ms CSS soft-start at 16 V, rounded up (`:4895-4909`). The HIL rig
validated the logic only against the modelled turn-on. The comment marks the constant `TODO(calibrate)` with an
asymmetric failure direction: a value that is too short reproduces the `hil_report_20260901_080905` bus collapse in
miniature, and a value that is too long is safe. The rule is not to shorten it on the model alone.

**Scope.**
- Owner: scope V_bus and both channel currents (INA253 outputs) against the `FC_BUS_ENABLE` and `BT_BUS_ENABLE` rising
  edges, closing each switch onto an already-energized bus, with five or more edges per channel.
- Agent: compute the conduction-onset distribution, compare it with 30 ms, and recommend keeping the value or a new
  value with margin.
- Out of scope: changing the constant (a firmware round with the operator's ruling).

**Acceptance.**
- Agent-verifiable: a note in `docs/boost-bringup-debug.md` (through the `bench-incident` skill) gives the onset figures.
- Owner-verifiable: the scope captures exist in the repo.

**Verification.** Record the maximum onset per channel and the margin against 30 ms in the completion entry.

---

### WQ-017 Share Cut Latency Bench — Measure the share-staircase FC cut latency from a bench log

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0h-ruling-9, latency half)
- **Depends on:** — · **Blocks:** —

**Context.** The share-staircase FC cut latency read 2.5 / 8.4 / 11.2 ms across HIL campaigns H / I / II, which is
host jitter; only a bench log pins the board's own figure. The item was on the bench list (`OVERNIGHT_LOG.md:2133`) and
has no record since. The AD5443/OPA197 measurement of the same legacy entry is WQ-015 Droop Block Measurement.

**Scope.**
- Owner: run a share staircase on the bench with a 1 kHz BLG (`'K'`).
- Agent: measure the FC cut latency per step with the `benchlog-agent-analysis` skill.
- Out of scope: suite re-pins that use the latency (they wait on Q-01 HIL Campaign Hold).

**Acceptance.**
- Agent-verifiable: the latency distribution is recorded in `docs/boost-bringup-debug.md` or the governor note, with the
  BLG names.
- Owner-verifiable: the bench run was taken.

**Verification.** `benchlog-agent-analysis` on the staircase log; record the figures in the completion entry.

---

### WQ-018 Asymmetry Share Sweep — Run the open-loop share sweep above 0.60 A and re-test the +8.1 % residual

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 1-6, 3-b9)
- **Depends on:** — · **Blocks:** —

**Context.** The converter-asymmetry pair (dV0, rho) was adopted default-on on 2026-09-01 (`88e11f0`). Two residues stay
open. First, the shared regime's droop slope reads 0.0800 V/A against a measured 0.0740 V/A (+8.1 %), and converter
asymmetry does not explain it (`docs/modeling/converter_asymmetry_20260901.md:333-365`, `docs/HIL_PLANT.md:1479`).
Second, the fit has no bench data above 0.60 A total in open loop. The State-98 `'O'` key still exists
(`teensy_controller/teensy_controller.ino:8947-8950`, "Enter droop ratio 0.15-0.85 (open-loop, direct MDAC)"). The
reading of the residual may change with WQ-015 Droop Block Measurement.

**Scope.**
- Owner: with both sources live, step the `'O'` ratio across 0.15-0.85 at three or more totals above 0.60 A (for example
  0.8, 1.1 and 1.4 A, at or below `LIMIT_I_FC_MAX` 1.4 A on the FC channel), holding each point for 2 s or more with
  `'K'` SD logging on.
- Agent: run `tools/benchlog_analysis/asymmetry_fit.py` on the new logs together with the 2026-09-01 fit set; report
  whether dV0 and rho move and whether the +8.1 % shared/single residual persists.
- Out of scope: changing `ASYM_*` constants in the tools (a separate ruling); the DMM measurement (WQ-015 Droop Block
  Measurement).

**Acceptance.**
- Agent-verifiable: a fit report under `docs/modeling/` states dV0, rho and the shared/single residual with and without
  the new logs.
- Owner-verifiable: the BLG files of the sweep exist under `logs/`, with the totals and ratios in the run notes.

**Verification.** Record the log names, the fit outputs and whether the residual closed in the completion entry.

---

### WQ-019 VESC Regen Ceiling — Characterize the VESC commanded-versus-delivered regen mapping

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 3-b4)
- **Depends on:** — · **Blocks:** —

**Context.** The HIL plant's regen path rests on two unmeasured constants: `VESC_REGEN_I_MAX_A = 1.5` (the bench
"Battery Regen Max" setting applied directly to the motor-referred command) and `ETA_REGEN = 0.80`
(`tools/hil_plant_sim.py:355-366`, both `TODO(verify)`). `docs/HIL_PLANT.md:239` records that logs 153-162 measured
-12 A commanded against approximately 6 % delivered and approximately 0.7 A battery-side current, while the model
predicts approximately 0.17 A: the mapping is wrong in both directions. The operator ruled on 2026-11-05 that regen
harvesting is a hard requirement (`docs/charger_replacement_evaluation_2026-11-05.md` section 0.1). On the current board
revision the `AG105_VBATN_ISOLATED` gate holds `REGEN_ENABLE` LOW (`teensy_controller.ino:5121-5123`), so braking energy
reaches only the braking chopper; the mapping can still be measured at V-MOT.

**Scope.**
- Owner: with `REGEN_ENABLE` LOW, command a series of negative motor currents from State 98 at two or more flywheel
  speeds; log V-MOT (pin 39 `RGN_VOLTAGE`, which reads approximately 0.85x true, see WQ-014 Regen Node Diagnostics), the
  commanded current and the speed decay at 1 kHz; record the VESC "Battery Regen Max" setting.
- Agent: derive the commanded-to-delivered current map and an electrical regen efficiency; propose replacements for
  `VESC_REGEN_I_MAX_A` / `ETA_REGEN`, citing the measurement.
- Out of scope: the firmware regen policy for the replacement charger; changing the HIL constants without a ruling.

**Acceptance.**
- Agent-verifiable: an analysis note under `docs/modeling/` gives the map and the proposed constants.
- Owner-verifiable: the BLG logs and the VESC configuration value are recorded.

**Verification.** Record the logs, the fitted map and the proposed constant values in the completion entry.

---

### WQ-020 Dark-Node Decay Capture — Capture the bus and V-MOT dark-node decay on the bench

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0c-8, 0-6, 0d-b2)
- **Depends on:** — · **Blocks:** —

**Context.** The HIL plant's node bleed resistances are assumed values: `tools/hil_electrical.py:495-496` sets
`R_NODE_BLEED_BUS = 30e3` and `R_NODE_BLEED_OTHER = 60e3`, both `TODO(calibrate)` since the 2026-09-03 bleed era. They
set the comm-loss re-close current and the soc-depletion latch instant, so every HIL anchor that touches a dark node
moves when they are measured. Physics review run 002 (`docs/reviews/hil-plant/run-002-2026-09-03.md:40`) found that the
bleed-era "measurements" (92 % V-MOT retention, clamp dwell, warm re-close) are circular plant outputs
(tau = 60 kohm x 470 uF = 28.2 s); its fix order (`:250`) ends with the physical dark-node decay capture and forbids
promoting 30/60 kohm beyond `TODO(calibrate)` before it. The other run-002 fixes shipped (`7b1f602`, `fe92a50`,
`26ae346`). The capture calibrates the plant for whenever the campaign program resumes (Q-01 HIL Campaign Hold).

**Scope.**
- Owner: from a settled bus with `MOT_PWR_ENABLE` closed, open every source switch (State 99 teardown or State-98 keys)
  and record V_bus and V-MOT (V_rgn as a proxy if V-MOT is not on an ADC) with the 1 kHz SD log or a scope for 60 s or
  more, until each node is below 10 % of its start voltage.
- Agent: fit an exponential to each node; report tau and the implied bleed resistance with the node capacitance
  (C_VBUS 35 uF; V-MOT 470 uF plus the VESC); write the result into `docs/HIL_PLANT.md` section 4.8 and the run-002
  ledger row.
- Out of scope: changing `R_NODE_BLEED_*` in `tools/hil_electrical.py` (a tooling follow-up that moves HIL anchors and
  opens a new plant era).

**Acceptance.**
- Agent-verifiable: `docs/HIL_PLANT.md` and `docs/reviews/hil-plant/ledger.md` carry the measured tau values and the
  derived resistances, with the log file named and the log-linear fit R^2 above 0.98.
- Owner-verifiable: the capture was taken on the board and saved in the repo.

**Verification.** Record the fit, the log file name and the firmware version in the completion entry.

---

### WQ-021 Bus Aux Load Capture — Measure the standstill bus load and the VESC behaviour below 5 V

- **Status:** blocked:owner-machine · **Priority:** P3 · **Size:** S · **Track:** bench · **Env:** bench
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0f-b6; residuals of 0d-6 and 0d-F1)
- **Depends on:** — · **Blocks:** —

**Context.** The HIL plant bills a fixed housekeeping bus load `I_AUX_A = 0.09` A (`tools/hil_plant_sim.py:516`; D-107 Bus
Housekeeping Load). Its VESC term (about 1.2 W, 0.075 A at 15.9 V, `:520`) is an estimate, and the 2026-09-03 ruling
asked for a bench standstill capture with the VESC powered to replace it. Separately, the fw v27 F1 analysis
(campaign G) raised a hardware question: what the VESC does when the bus falls below the simulator's 5 V aux floor. The
value of both figures depends on whether the campaign program resumes (Q-01 HIL Campaign Hold).

**Scope.**
- Owner: at standstill with `MOT_PWR_ENABLE` HIGH and the VESC powered, log I_fc + I_batt and V_bus for 10 s (State 98
  `'K'`); then, on a current-limited supply, lower the bus slowly from 8 V to 3 V and note the VESC dropout and restart
  voltages.
- Agent: report the measured standstill bus load and the VESC dropout voltage; propose (do not apply) the `I_AUX_A` and
  aux-floor changes, which take effect only at an era boundary (D-107 Bus Housekeeping Load).
- Out of scope: plant constant changes and anchor re-pins.

**Acceptance.**
- Agent-verifiable: a measured standstill bus current with its spread, and a VESC dropout voltage.
- Owner-verifiable: the runs are done and logged.

**Verification.** Record the log names and both figures in the completion entry.

---

### WQ-022 Firmware Housekeeping Package — Ship the charger-independent items of the old fw v38 package

- **Status:** queued · **Priority:** P3 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-3)
- **Depends on:** — · **Blocks:** —

**Context.** The 2026-11-04 plan deferred a package to "fw v38" (`docs/fw37_planning_2026-11-04.md` section 9.3, lines
492-498). The version number was then used for the C-04 drive law only (`b73983f`, `docs/firmware-versions.md` row 38).
The Ag105 items of that package (the regen interlock of section 3.3, V_rgn calibration and `LIMIT_V_RGN_MAX`, backoff
precedence, "charger proven" fault gating, the regen exerciser key) are proposed for closure under Q-02 Ag105 Item
Retirement; the firmware consequences of the BQ25798 charger path are in `hardware/charger_evm_r8/README.md` sections
4-7. The BLG v10 part is WQ-005 BLG Version 10, and the 1x drive notch is I-01 1x Drive Canceller. Still open and
charger-independent: OC_FC persistence, the selector-disarm gate on `FC_CHARGE_ALLOWED`, charge-window housekeeping,
serial counters, the `'D'` REGEN cleanup, and the test-suite items: `FC_CHARGE_ALLOWED` is a plain
`#define FC_CHARGE_ALLOWED 0` (`teensy_controller/teensy_controller.ino:2639`, no `#ifndef`), and `test/Makefile` has no
`run_tests_fcchg` target. The re-pin of the stale FC-charge checks (`166cfa3`) and the window-timer reset
(`test/test_main.cpp:163-165`) are done. The planning record also asks to persist the last BLG file index in EEPROM
(section 10.3).

**Scope.**
- Before the round, confirm with the operator which listed items are still wanted; some may fold into the charger
  firmware.
- Through `orchestrated-feature`: the confirmed items; wrap `FC_CHARGE_ALLOWED` in `#ifndef` and add a
  `run_tests_fcchg` target that builds with `FC_CHARGE_ALLOWED 1`.
- Out of scope: charger-specific regen and FC-charge logic for the BQ25798 path; BLG changes (WQ-005 BLG Version 10);
  the 1x canceller (I-01 1x Drive Canceller).

**Acceptance.** The four test targets plus `run_tests_fcchg` pass with 0 warnings; the ledger row and the changelog list
each item.

**Verification.** Run the `test` and `self-review` skills; record the test counts in the completion entry.

---

### WQ-023 HIL Tooling Housekeeping — Fix the stale replay fw-version pin and the failing dp_results_db test

- **Status:** queued · **Priority:** P3 · **Size:** S · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-3c)
- **Depends on:** — · **Blocks:** —

**Context.** `tools/hil_replay_suite.py:477` sets `TARGET_FW_VERSION = 28` and `tools/test_hil_replay_suite.py:3009` pins
it, while the tree is fw v38. The legacy entry reports that
`test_dp_results_db.py::test_every_stored_record_is_still_reachable_by_its_own_key` fails since before 2026-11-04 (75
against 101 records). The fast-set bands were set on fw v28; only a 9-leg subset ran on fw v37 (`ddc4f66`,
`hil_report_20261104_125053`, 8/9 PASS, comm-loss the standing simulator artefact). Both defects affect the Python
suites today, whatever Q-01 HIL Campaign Hold decides.

**Scope.**
- Bump `TARGET_FW_VERSION` deliberately to the version the replay suite is next run against, with the reason in a
  comment, and update the test pin.
- Reproduce the dp_results_db failure, find whether the records or the key function drifted, and fix the cause; do not
  delete records to make the count match.
- Out of scope: re-pinning fast-set bands (needs a rig run; recorded as owner-verifiable).

**Acceptance.**
- Agent-verifiable: the stdlib and numpy suites pass with the named test green; the bump has a stated reason.
- Owner-verifiable: the fast set is re-run on the rig at the current firmware.

**Verification.** Run both Python suites per the `build-toolchain` memory note; cite the counts in the completion entry.

---

### WQ-024 Benchlog Analyzer Executable — Rebuild BenchLogAnalyzer.exe from the current package

- **Status:** queued · **Priority:** P3 · **Size:** S · **Track:** tooling · **Env:** windows
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 6-b3 and the exe part of 0f-b5)
- **Depends on:** — · **Blocks:** —

**Context.** `tools/benchlog_analysis/dist/BenchLogAnalyzer.exe` (gitignored by `tools/benchlog_analysis/.gitignore:3`) is
dated 2026-09-03 00:01. The decoder has since gained BLG v8 (`153562f`, live k_d) and v9 (`c11a464`, selector bits,
encoder sign and flip count; `tools/decode_benchlog.py:447`). The firmware writes v9
(`teensy_controller/teensy_controller.ino:5754`). The project memory records the rule to rebuild the executable after
package changes, so the executable cannot open logs from fw v27 onward unless it was rebuilt outside this record. If
WQ-005 BLG Version 10 lands first, build after it.

**Scope.**
- Confirm the newest BLG version the firmware writes and that `tools/decode_benchlog.py` decodes it.
- Run `tools/benchlog_analysis/build_exe.ps1` from Windows PowerShell 5.1 in the `.venv_benchlog` environment; do not
  overwrite the user configuration (memory `benchlog-analysis-toolkit`).
- Open one v9 log from `logs/` (for example a recent `ML02xx.BLG`) in the rebuilt executable.
- Out of scope: decoder or GUI changes.

**Acceptance.** The executable's timestamp is newer than `c11a464`, and a v9 log opens without a version error.

**Verification.** Record the build output tail, the package commit and the log opened in the completion entry.

---

### WQ-025 Wall-Clock Test Flakes — Pin the adaptive hi-fi substep in every tight-tolerance test

- **Status:** queued · **Priority:** P3 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 7-b10)
- **Depends on:** — · **Blocks:** —

**Context.** `ElectricalSim.step()` re-derives its substep count from a wall-clock EWMA unless `substep_pin` is set
(`tools/hil_electrical.py:2123-2135`). Tests that assert energies or voltages to tight tolerances therefore fail under
concurrent load and pass alone. Three named tests were pinned (`test_regen_harvest_is_not_sourced_from_the_bus`,
`tools/test_hil_plant_sim.py:11096`, `c8b50ff`; `test_eta_chg_is_inert_on_a_charge_free_trace`, `:10999-11027`;
`test_asymmetry_off_is_byte_identical_to_a_symmetric_baseline`, `tools/test_hil_electrical.py:2119-2133`). The
suite-wide sweep was not done. Known clock-sensitive tests in `tools/test_mpc_ems.py` (`test_transition_roll_slices_and_completes`
at `:512`, `test_the_search_width_reads_no_clock` at `:2595`, `test_the_committed_plan_is_insensitive_to_the_projection`
at `:2743`) depend on the MPC wall-clock budget, a different mechanism. The flakes affect every suite run, whatever
Q-01 HIL Campaign Hold decides.

**Scope.**
- Inventory every test that builds an `ElectricalSim` (directly or through `hil_plant_sim.Plant`) and asserts a
  tolerance tighter than the substep-induced variation; pin each with `substep_pin=8` (the engine's own starting count).
- For the three MPC tests, document the wall-clock dependency in each test or make the budget deterministic in the test.
- Out of scope: changing the adaptive algorithm in `hil_electrical.py`.

**Acceptance.** The numpy suite (`tools/test_hil_plant_sim.py`, `tools/test_hil_electrical.py`, `tools/test_mpc_ems.py`)
passes three consecutive times while a second copy of the suite runs concurrently.

**Verification.** Record the pinned tests and the concurrent-run results in the completion entry.

---

### WQ-026 H-20 Design Note Corrections — Fold the phase-B corrections into the hydrogen-map documents

- **Status:** queued · **Priority:** P3 · **Size:** S · **Track:** docs · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0f-14)
- **Depends on:** — · **Blocks:** —

**Context.** The H-20 hydrogen-map design note still carries figures that phase B and campaign II corrected.
`docs/modeling/h20_hydrogen_map_20260908.md:426` states that 1010 of 2525 SDP cells are refused; that census is the SPLIT
arm (bins 20-24), and on the charge arm the P_MAX ceiling adds zero refusals beyond `charge_forbidden_bins` (12-24).
Lines 235-236 still use the 3.2 W design operating point (A0 63 % of the rate). The handoff
`docs/HANDOFF_H2_MAP_20260909.md:60-70` recorded a correction, but with numbers that were themselves superseded the same
day: 13.3654 W (corrected to 14.6440 W in `8aeafb4`), lambda 0.423 (shipped PROVISIONAL at 0.4673; board cal-charge
lever 0.4799, campaign II), and "sdp_policy_v7 ships and is the frontier SDP" (reversed by overnight decision D-9 of `OVERNIGHT_LOG.md` in `d753237`: v6 is the
frontier, v7 does not certify). Campaign II measured the board levers L_share 0.5656 / L_chg 0.3845 SoC/g, ratio 0.680,
and the charge leg's stack median 14.635 W (CLAUDE.md addendum 2026-09-09, phase B). This is a documentation fix and
does not depend on Q-01 HIL Campaign Hold.

**Scope.**
- Edit `docs/modeling/h20_hydrogen_map_20260908.md` sections 6 and 9.1: state the 1010-cell census as the split arm, the
  operating point as 14.644 W (A0 about 26 % of the rate), and cite campaign II's levers.
- Add a dated correction notice at the top of `docs/HANDOFF_H2_MAP_20260909.md` that supersedes its 13.3654 W, 0.423
  and v7-frontier statements, without deleting them.
- Follow the document style rules of the global CLAUDE.md (formal register, no references to chat history).
- Out of scope: any code, band or constant change; the alpha-basis question (Q-14 SDP Alpha Basis).

**Acceptance.**
- Agent-verifiable: `grep -n "1010" docs/modeling/h20_hydrogen_map_20260908.md` shows the split-arm statement only; no
  unqualified 3.2 W operating-point claim remains in sections 6 and 9; the handoff header names overnight decision D-9 and 14.644 W.
- Owner-verifiable: Ricky reviews the corrected text.

**Verification.** The grep above and a diff review; record the changed line ranges in the completion entry.

---

### WQ-027 HIL Doc Line Citations — Replace stale file:line citations in three HIL documents

- **Status:** queued · **Priority:** P3 · **Size:** M · **Track:** docs · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0a-b22 and the citation part of 0f-b5)
- **Depends on:** — · **Blocks:** —

**Context.** The 2026-09-02 docs fix round (`7026e3b`) replaced the stale `.ino:` / `.py:` line references in
`docs/HIL_PLANT.md` with symbol and pinning-test provenance, but left the other HIL documents un-audited (the fix round
counted 56 citations). A grep on 2026-11-23 for `\.(ino|py):[0-9]+` finds 46 matches in `docs/HIL_USER_MANUAL.md`, 16 in
`docs/HIL_REPLAY_LOGS.md` and 14 in `docs/modeling/mpc_design_20260901.md` (76 in total). The firmware has grown from
fw v25 to fw v38 since, so most of these line numbers no longer point at the cited code.

**Scope.**
- For each `file:line` citation in the three documents, find the cited symbol in the current file and replace the line
  number with the symbol name (function, constant or test name), the form `docs/HIL_PLANT.md` uses.
- Where the cited code no longer exists, state that in place (for example "removed in fw vNN") instead of deleting the
  sentence.
- Out of scope: `docs/HIL_PLANT.md` (already converted); any change to code or test files.

**Acceptance.**
- `grep -cE '\.(ino|py):[0-9]+'` returns 0 for each of the three documents, or every remaining match is a dated
  historical quotation marked as such.
- No sentence that carried a citation is deleted without a replacement statement.

**Verification.** Run the grep before and after; record the counts and the number of citations whose target no longer
exists in the completion entry.

---

### WQ-042 Stdlib Suite Repairs — Repair the pre-existing stdlib suite failures and collection errors

- **Status:** queued · **Priority:** P3 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by orchestration session (follow-up of WQ-028 HIL Tooling Hygiene, round-20261123-1)
- **Depends on:** — · **Blocks:** —

**Context.** The WQ-028 pilot round ran the stdlib suite (`.venv_hil/Scripts/python.exe -m pytest tools/
--ignore=tools/test_figures.py`). It aborts at collection, because `tools/pcb/corridor_route/smd_ban_test.py` and
`tools/rail_spectral/test_rail_spectral.py` import numpy. With `--continue-on-collection-errors` it gives "5 failed, 2654
passed, 97 skipped, 1 xfailed, 2 errors". The orchestrator confirmed four of the failures on commit `e8861a2`, before
any WQ-028 change: `test_drive_ripple.py::test_drive_ripple_imports_nothing_outside_the_stdlib` and
`::test_hil_plant_sim_imports_drive_ripple_as_a_module_not_by_name` (an `open()` without `encoding=` decodes UTF-8 source
as cp1252), `test_governor_fw28_equivalence.py::test_the_closed_loop_trajectory_matches_at_the_greedy_operating_point`
("cut duty fw=0 port=2652" against the tree-tip firmware), and the `test_dp_results_db.py` key-reachability failure,
which WQ-023 HIL Tooling Housekeeping owns. The fifth, `test_hil_ems_comparison` regret figure, needs numpy. In addition,
`tools/sdp_ems_solver.py:2905` has the late overwrite refusal that WQ-028 moved ahead of the solve in
`tools/gen_dp_ems_table.py`.

**Scope.**
- Add `encoding="utf-8"` to the `open()` calls in `tools/test_drive_ripple.py` (the agent cited lines 614 and 637;
  verify).
- Make the two numpy-only test modules skip cleanly under the stdlib interpreter (`pytest.importorskip("numpy")`), so
  the stdlib command in `.claude/skills/orchestrated-feature/PROJECT.md` collects without errors.
- Triage the fw28 greedy-point equivalence failure: decide whether the firmware moved (fw v29-v38 changed the share
  span and the selector) or the port is stale, and fix the side that is wrong. Do not loosen the tolerance. If the
  firmware moved by design, update `tools/governor_model.py` only within what WQ-029 Share Span Tools Mirror does not
  own, and record the overlap.
- Move the overwrite refusal in `tools/sdp_ems_solver.py` ahead of the solve, mirroring `tools/gen_dp_ems_table.py`
  `main()` (WQ-028), with a tripwire test.
- Out of scope: the `test_dp_results_db` failure (WQ-023 HIL Tooling Housekeeping); the numpy-figure test.

**Acceptance.**
- The stdlib command collects with zero errors.
- `tools/test_drive_ripple.py` and `tools/test_governor_fw28_equivalence.py` pass, or a failing case is recorded with
  its cause and a follow-up item.
- A refused `sdp_ems_solver.py` overwrite never starts the solve (test).

**Verification.** Run the stdlib suite and the numpy suites named in `orchestrated-feature/PROJECT.md`; quote the counts.

---

### WQ-029 Share Span Tools Mirror — Mirror the fw v29 command-following share span in governor_model

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0h-ruling-2)
- **Depends on:** — · **Blocks:** WQ-030

**Context.** fw v29 (`a5d4cec`, 2026-09-16) made the Youla share controller's output span follow the command: an in-band
command bounds the output to [DROOP_R_MIN, DROOP_R_MAX] with back-calculation anti-windup at the rail; a deferred cut
keeps [0, 1]. It closed the FC minority chatter (71-78 r-based `FC_BUS` falls per 90 s on `ems-ftp75-sdp`, campaigns I
and II). The board has run the change since fw v35. Not done: the tools mirror (`tools/governor_model.py` `_youla_step`
has no span bounds, grep 2026-11-23) and the board validation (`ems-ftp75-sdp`, expected 0 r-based `FC_BUS` falls). Both
were queued behind the campaign hold.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume the EMS HIL program (this item runs as written), keep it held
(the item stays blocked), or drop it (the item closes as wontdo).

**Scope.**
- Add the fw v29 span rule to `_youla_step` and to the fw v28 equivalence harness (`test/gov_fw27_harness.cpp`
  lineage); add a case at a sustained 0.15 command.
- Out of scope: suite band re-pins (WQ-034 Campaign II Suite Corrections); the walk re-close path (WQ-030 Walk Cut
  Fidelity).

**Acceptance.**
- Agent-verifiable: the governor equivalence test passes with a maximum code delta of 0, including the new case.
- Owner-verifiable: `ems-ftp75-sdp` on the rig shows 0 r-based `FC_BUS` falls.

**Verification.** Run the numpy suite; run `hil-agent-analysis` for the rig leg.

---

### WQ-030 Walk Cut Fidelity — Find why the walk cuts about 75x more often than the board

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** ems · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0f-15; residual of 0f-1)
- **Depends on:** WQ-029 · **Blocks:** —

**Context.** After the real Youla share controller was ported into `tools/governor_model.py` (`849ff13`, `_youla_step`),
the walk still cuts far more often than the board on low-rail legs: about 61 Hz against about 0.8 Hz on the greedy
alpha leg, and 6871-6873 walked `FC_BUS` falls against 71 measured on `ems-ftp75-sdp` (campaign I). The ems-sdp in-band
gap moved from +30 % to -14.6 %. Until this gap closes, every hydrogen band is provisional (overnight decision D-6, `OVERNIGHT_LOG.md`
2026-09-09). First hypothesis: the firmware reseeds the share controller on the OPEN to CLOSED edge
(`resetShareControllerCore(droopSlew_prev)` at `teensy_controller/teensy_controller.ino:14373`), so each re-close
restarts the integrator near the delivered ratio, while the walk's re-close path has no reseed (`tools/governor_model.py`
contains no reseed logic). Second hypothesis: the survivor-blanking and `SHARE_CUTOFF_HYST` re-entry conditions of the
walk's re-close path. A third factor applies: fw v29 bounds the controller output for in-band commands, which removes the
r-based cut path the board chattered on; this item builds on WQ-029 Share Span Tools Mirror. Validation data: campaign
I's greedy CSV (codes pinned 8148/4814 for 26 s, FC off 0.41 %).

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Compare the firmware's re-close sequence (`teensy_controller.ino:14366-14376` and the setpoint-latch release) with the
  walk's.
- Add the reseed (and, if needed, the blanking and hysteresis conditions) to the walk's re-close path; extend the fw v28
  equivalence harness case set so that the re-close is covered tick for tick.
- Out of scope: band restatement beyond recording the new walked census; the in-band 0.85-rail ems-sdp plant gap.

**Acceptance.** The walked `FC_BUS` falls on `ems-ftp75-sdp` are within a stated factor of the board's 71 (record the
factor); the equivalence harness gives a maximum MDAC code delta of 0 on all cases; both Python suites pass.

**Verification.** Run the equivalence harness (through its pytest wrapper) and both Python suites; record the walked cut
census per leg against campaigns I and II.

---

### WQ-031 MPC Release Preview — Make the MPC single-source release preview and HOLD state source-aware

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** ems · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0f-2 and 0h-12)
- **Depends on:** — · **Blocks:** —

**Context.** The MPC planner's `Planner.delivery_table()` mispredicts the delivered share whenever the fw v28 source
selector holds a single source. On campaign I (`hil_report_20260908_200836`) this was 100 % of the MPC prediction
residual on ems-ftp75-mpc, ems-ftp75c-mpc and ems-mpc, and 60.75 s of unbilled battery-only time on ems-ftp75-mpc. A
first fix (a persistent armed-HOLD state seeded by `re_arm_ok`) was implemented and measured in `f6c52a6` (2026-09-09)
and not shipped: `re_arm_ok` is true at zero decisions on five of six MPC legs, and the in-band extension made
ems-ftp75c-mpc's Gate-1 mean worse (2.972e-01 to 3.107e-01). The re-diagnosis (`d753237`, overnight decision D-8, lens 2) is that the arm is
released at stage 0 of every mask because the single-source demand preview (`pre_bt_release` / `pre_fc_release`)
forecasts a two-source-class total for a cut channel: on ems-ftp75-mpc 188 of 188 masks, preview 0.2426-0.3157 A against
the 0.2500 A gate, while the shadow's measured filtered total is 0.0908 A. Campaign II (`hil_report_20260909_095715`)
moved the residual onto FC-selected arms (four FAILs), so the fix must cover both selections. Also open: the 171.4 s
post-window residual on ftp75c-mpc (347 ms, 17 ms outside `exclude_hold_ms`). `exclude_hold_ms` 330 ms shipped;
`pred_err_max` 0.30 was not widened.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Read `tools/mpc_ems.py:2224` (the release-preview helper with `pre_bt_release`, `pre_fc_release` and `selector_fc`) and
  `tools/mpc_ems.py:2356` (`delivery_table`).
- Make the single-source demand preview forecast the survivor's own total for a cut channel, for both selections
  (BT-only and FC-only), so that the modelled gate crossing matches the shadow's filtered total.
- Replace `tools/test_mpc_ems.py:4569`
  (`test_the_armed_hold_is_unreachable_because_the_release_preview_leads_it`), which pins the current defect, with a
  test that the hold is reachable and released on the modelled gate.
- Re-run the MPC walks of the six registered MPC legs and record the share-prediction residual before and after,
  including the ftp75c-mpc post-window residual.
- Out of scope: any band or `pred_err_max` change; the ladder endpoints (Q-10 MPC Ladder Endpoints); firmware.

**Acceptance.**
- Agent-verifiable: the numpy and stdlib suites pass; the new test fails on the old preview and passes on the new one;
  the walked share-prediction residual on ems-ftp75-mpc falls with both selections exercised; no tolerance is widened.
- Owner-verifiable: a later HIL campaign's MPC legs show the hold residual removed.

**Verification.** Run both Python suites (memory `build-toolchain`); record the before/after residual table per leg in
the completion entry.

---

### WQ-032 Compressed-Cycle Walk Release — Model the F1-disarm release and rev 6 inhibit in the walk

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** ems · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0f-3 and 0g-4)
- **Depends on:** — · **Blocks:** —

**Context.** On the compressed FTP-75 cycle (`ems-ftp75c-*` legs) the filtered total never reaches the 0.25 A gate
(campaign I filtered peak 0.157-0.179 A), so on the board the selector's arm is released by the F1 charge-window disarm,
not by the gate. The walk's re-walk rows for this family are about 39 % low, and the rev 6 re-arm inhibit moved
ftp75c-sdp by -9.5 %. The 23-leg corrected-loop re-walk is done (`f6c52a6`, third column in `tools/run_hil_suite.py` near
line 1291), but its own note leaves open the F1-disarm release, the rev 6 inhibit and the entry prose that asserts a
gate release; the `ems-ftp75c-*` hydrogen bands were not restated on the H-20 axis. `tools/governor_model.py` already
carries the mechanisms (`:42`, the F1 gate mapped to `charge_window_admits()`; `:530-547`, `selector_re_arm_inhibit`),
so the gap is most likely that `tools/ems_walk.py` does not drive the charge-window intent that fires them; confirm this
first. fw v31 and later set `FC_CHARGE_ALLOWED 0` (`teensy_controller/teensy_controller.ino:2639`), so the FC charge
window modelled here exists only in the fw v28-v30 firmware line; which line the suite targets is part of Q-01.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo); a resume names the firmware line the suite targets.

**Scope.**
- Trace how `tools/ems_walk.py` (`walk()` at `:521`) feeds charge intent into `GovernorModel.step()`
  (`tools/governor_model.py:1690`); make the F1 disarm and the inhibit fire on the ftp75c legs as on the board.
- Re-walk the five `ems-ftp75c-*` legs, add their rows to the re-walk table, and correct the entry prose that asserts a
  gate release on this family.
- Restate the ftp75c hydrogen bands from the new walk only if the agreement with campaigns I and II is within the overnight D-6
  provisional rule; otherwise record the gap.
- Out of scope: firmware; the MPC preview (WQ-031 MPC Release Preview); the low-rail cut-rate gap (WQ-030 Walk Cut
  Fidelity); the matched DP (WQ-033 Selector-Aware Matched DP).

**Acceptance.** The walk's ftp75c legs show the arm released at the F1 disarm instant (campaign I: the 67.219-67.228 s
family) and the inhibit keeping ftp75c-sdp two-source; the equivalence harness passes with a disarm case; both Python
suites pass; no band is widened.

**Verification.** Run both Python suites; record per-leg walked against board (campaigns I and II) hydrogen and release
instants in the completion entry.

---

### WQ-033 Selector-Aware Matched DP — Re-solve the ftp75c matched DP under the source selector

- **Status:** blocked:user · **Priority:** P3 · **Size:** L · **Track:** ems · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0h-15)
- **Depends on:** — · **Blocks:** —

**Context.** The ftp75c frontier's bound arm read 0.9693 on campaign II: the in-band DP never leaves the battery-only arm
while the SDP rides FC-only, because the DP solve has no selector. The fresh H-20 matched-DP records were solved in
`ecebe17` (2026-09-09, 27 records in `tools/dp_db`); the selector-aware solve was not.

**Owner decision needed.** Q-15 Compressed-Cycle Bound Arm: re-solve under the selector (this item runs), or declare the
bound arm structurally uninformative (this item closes as wontdo). Q-01 HIL Campaign Hold must also be resumed.

**Scope.**
- Add the selector state to the DP solve, re-solve the ftp75c rows, and commit the records to `tools/dp_db`.
- Out of scope: other cycles' records.

**Acceptance.** The new records are keyed with the selector flag; `test_dp_results_db.py` passes; the ftp75c vs_bound
reading is restated.

**Verification.** Run the numpy suite; record the solve commands and the wall time in the completion entry.

---

### WQ-034 Campaign II Suite Corrections — Apply the campaign II suite re-pins, citation fixes and ledger notes

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** hil · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0h-13, 0h-14, 0h-16, 0h-17, 0h-18, 0h-19, 0h-20)
- **Depends on:** — · **Blocks:** —

**Context.** Campaign II (`hil_report_20260909_095715`, fw v28 rev 6, the first H-20 campaign) left a batch of suite and
ledger items, none applied since (no `tools/run_hil_suite.py` commit after `7afe6f7` other than the drive-ripple round
`05a41fb`..`23af11c`). The items, by legacy number:
- (13) ems-dp-replay: `signal_dp_fc_current_railed` floor 0.95 to approximately 0.85 A from the H-20 table's 0.625 rail
  times the window total; `signal_dp_early_fc_rail` window [12, 20] to [5, 11] s, floor 0.80; the citation's retired
  trajectory and "charge_goal is 0 for the ENTIRE run" (a 2.5 s window opens at 51.53 s); the one-sided h2 floor.
- (14) ems-ftp75-dp / ftp75c citations off the retired trajectories (fc_carried 0.7677 / table max 0.8375; the 5050 table
  cites 0.0020697 g); the A0 share in every provisional note (66-88 % on low-demand legs); register `charge_edges_safe`
  on ems-ftp75c-socband; REPORT.md's stale "ftp75-dp bound PENDING" note.
- (16) Plumbing-only hydrogen floors (ems-soc-band 1e-3 g and similar) score nothing; `h2_saturated_peak_w` prints bus
  watts under a stack label; add a stack-referred saturation margin metric (ems-sdp 93.0 % of P_MAX; clamp-sweep
  24.08 W).
- (17) The ems-sdp policy citation names v3 (v6 was played); `signal_alpha_share_degenerate` quotes alpha 0.073936 (the
  played index 2 is 0.065498); the `mpc_share_prediction` label against its prefix mask.
- (18) `bt_bus_restored`: record the trigger class and score the two b00 shapes separately (b00-v3 7.99 ms against
  1.0 ms).
- (19) The sdp-v6 window-pinned checks carry 1-3 s of cross-campaign phase (sdp-cross flip 42.3 / 37.3 / 35.3 / 36.3 s).
- (20) The local ledgers under `HIL Results/`: retire campaign I's ems-mpc-cross "frontier entry VOID" line, the b30-v3
  fc_ceil "trend" and the exact-0.0 commit census baseline.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Apply items (13) to (19) in `tools/run_hil_suite.py` and its tests, each re-derived from the named mechanism, never
  widened.
- Out of scope: lambda (Q-11 EMS Lambda Construction); the selector-aware DP (WQ-033 Selector-Aware Matched DP).

**Acceptance.**
- Agent-verifiable: the stdlib and numpy suites pass; each changed check cites campaign II's measured figure; a dry
  re-score of `hil_report_20260909_095715` shows no new FAIL outside the pre-classified set.
- Owner-verifiable: item (20) is applied to the local-only ledgers under `HIL Results/`.

**Verification.** Run both Python suites and the dry re-score; list each item with its commit in the completion entry.

---

### WQ-035 HIL Suite Review Nits — Close the fw v28 tooling review nits

- **Status:** blocked:user · **Priority:** P3 · **Size:** S · **Track:** hil · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0e-22)
- **Depends on:** — · **Blocks:** —

**Context.** The fw v28 tools review (2026-09-08) left nits that no later commit touched (no commit to
`tools/run_hil_suite.py`, `tools/governor_model.py` or `tools/hil_plant_sim.py` between 2026-09-09 and the 2026-11-04
drive-ripple round). Verified open: `_selector_commands_a_rail()` (`tools/run_hil_suite.py:8249`) returns silently when
the tag names no scenario instead of raising. The joint-leg MDAC band is WQ-036 Joint Leg MDAC Band, and the
`--droop measured` intercept is WQ-015 Droop Block Measurement.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Make `_selector_commands_a_rail()` raise on an unknown tag; add a test.
- State the en_low margin as a rule derived from the handoff thresholds instead of a literal in the suite.
- Add the raw-current-escape fidelity note to `governor_model`'s boundaries list.
- Check that every FW28-era expectation that depends on `SHARE_SELECTOR_DWELL_MS` names it (the constant is at
  `tools/governor_model.py:344`).
- Explain or remove the port's one-tick `refused_blank` lead after about 460 blank refusals.
- Out of scope: the joint-leg MDAC band (WQ-036 Joint Leg MDAC Band); the `--droop measured` intercept (WQ-015 Droop
  Block Measurement).

**Acceptance.** Each nit is closed or recorded with a reason; both Python suites pass; no band is widened.

**Verification.** Run both Python suites; list each nit with its fix commit in the completion entry.

---

### WQ-036 Joint Leg MDAC Band — Tighten the fw26-clamp-joint MDAC tolerance from the campaign readings

- **Status:** blocked:user · **Priority:** P3 · **Size:** S · **Track:** hil · **Env:** hil-rig
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0c-10 and the joint-band part of 0d-b2)
- **Depends on:** — · **Blocks:** —

**Context.** The 2026-09-03 rulings round (`88f8e2d`) built the `fw26-clamp-joint` leg with an 8 % MDAC-code band and
recorded the follow-up to tighten it to the sweep's 2 % after its first campaign. The leg has since run on campaigns G,
H, I and II (joint peaks 1.3243 / 1.2699 / 1.2835 / 1.2772 A, CLAUDE.md addenda). The band is unchanged:
`tools/run_hil_suite.py:9598` reads `_FW26_JOINT_MDAC_TOL = 0.08`, with pins `((4865, 7040), (4823, 7875))` at `:9599`,
while the cruise and sweep legs use `_FW26_SWEEP_MDAC_TOL` 0.02 (`tools/run_hil_suite.py:8512`). The ledgers are in the
local-only `HIL Results/` folder, so the item needs the rig host.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Read the joint leg's settled MDAC codes (present and absent arms) from the campaign G, H, I and II report folders
  under `HIL Results/`.
- If every settled reading lies within 2 % of the pins, set `_FW26_JOINT_MDAC_TOL` to 0.02 (or to the measured spread
  plus margin, with the reasoning in the comment block above `:9598`); otherwise record why the leg needs the wider band.
- Update the matching test in `tools/test_run_hil_suite.py`.
- Out of scope: the current bounds and the 1.3345 A structural bound of the leg.

**Acceptance.** `_FW26_JOINT_MDAC_TOL` is set from the measured readings, which the comment quotes; the stdlib and numpy
suites pass.

**Verification.** Run both Python suite sets (memory `build-toolchain`); quote the four campaign readings in the
completion entry.

---

### WQ-037 MPC Single-Source Deferral — Model the board's deferred cut in the MPC single-source surrogate

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** ems · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 7b-b9 finding F2)
- **Depends on:** — · **Blocks:** —

**Context.** Campaign F (2026-09-03) finding F2: the MPC single-source surrogate credits a 0/1 stage at its command
instant, but the board defers the cut by 24-45 ms on loaded commits (the cut fires at 0.44-0.50 A). Campaign I (fw v28)
measured the same class: `ems-mpc-single`'s 18 exact-0.0 commits executed as fw v25 setpoint-latch cuts at 0.11-0.49 A
with 9-39 ms deferral (CLAUDE.md addendum 2026-09-08/09). No commit models the deferral; `tools/mpc_ems.py` carries only
the refusal tag `SS_REFUSE_DEFERRED = "deferred_cut"` (`:477`) and the `deferred()` predicate (`:3327`). Until it is
modelled, the leg's hydrogen band stays informational.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- In the single-source block-0 column of `tools/mpc_ems.py` (and the matching path in `tools/ems_walk.py`), delay the
  delivered 0/1 stage until the governor's load guard admits the cut, using the `GovernorModel` deferral already used
  for admissibility.
- Add a test that a loaded 0.0 commit delivers the two-source split until the guard admits.
- Out of scope: the MPC release preview (WQ-031 MPC Release Preview); the eq-H2 lambda (Q-11 EMS Lambda Construction).

**Acceptance.** A walk of `ems-mpc-single` shows the delivered share lagging the command on loaded commits by an amount
within the board's 9-45 ms range; `tools/test_mpc_ems.py` and `tools/test_ems_walk.py` pass.

**Verification.** Run the numpy suites; quote the walked deferral distribution beside the campaign I figures in the
completion entry.

---

### WQ-038 MPC Candidate Cost — Settle the CANDIDATE_COST_MS_NOMINAL rule from campaign data

- **Status:** blocked:user · **Priority:** P3 · **Size:** S · **Track:** ems · **Env:** hil-rig
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 7b-b4 and 7b-b9 finding F5)
- **Depends on:** — · **Blocks:** —

**Context.** `CANDIDATE_COST_MS_NOMINAL` shipped as the two-campaign mean 0.0360 (`d941170`, 2026-09-03;
`tools/mpc_ems.py:824`); the maximum plus 15 % would be 0.0427 and would coarsen the ladder harder. The rule was to read
`mpc_budget_hit` and `candidate_cost_over_nominal` on the next campaign before settling the value. Campaign F (finding
F5) saw 0.0268-0.0380 on two legs and proposed either a per-leg cost or no further re-tuning. Campaigns G, H, I and II
have run since; the constant is unchanged. The sidecars are in the local-only `HIL Results/` folder.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Tabulate `mpc_budget_hit` and `candidate_cost_over_nominal` per MPC leg over campaigns D to II from the report
  sidecars.
- Choose one rule (fixed constant, per-leg constant, or no further re-tuning) and write it in the comment above
  `tools/mpc_ems.py:824`; change the value only if the data supports it.
- Out of scope: the per-scenario MPC budget in milliseconds.

**Acceptance.** The comment states the rule and quotes the per-campaign figures; the numpy suites pass.

**Verification.** Run the numpy suites; put the table of readings in the completion entry.

---

### WQ-039 Replay Suite Low Batch — Apply the campaign-B A5 suite-LOW fixes to the replay half

- **Status:** blocked:user · **Priority:** P3 · **Size:** S · **Track:** hil · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0a-b25)
- **Depends on:** — · **Blocks:** —

**Context.** The campaign-B adversarial replay audit A5 (`HIL Results/hil_report_20260902_011926/HIL_FINDINGS.md`, section
"A5", local-only) queued a SUITE-LOW batch: the `uv_bus_latched` wording, two non-existent check-name references in the
TP0178 / TP0201 details, an `oc_margin` pin on YP0166 at 82.3 %, and a `no_fault` margin note on SY0001 at 3.6 %. The
rest of the same legacy calibration batch shipped in `6c28dd2` (2026-09-02): the `regen-harvest-true` chopper floors
(`tools/run_hil_suite.py:1920-1980`), the charge-regen approximately 0.48 J baseline (`:1771`), the charge-fault
14.9-30.2 ms spread (`:2097`), the 0.5093 A FC_CHARGE `i_cut` ledger note (`:7100`), and the stale MPC section 2.5 claim
(`docs/modeling/mpc_design_20260901.md:252-255`, `7026e3b`). The A5 items did not ship: the YP0166 entry
(`tools/hil_replay_suite.py:1387`) has no `oc_margin` check.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- In `tools/hil_replay_suite.py`: add the YP0166 `oc_margin` pin from the measured margin; correct the `uv_bus_latched`
  wording (`:1522`, `:1555`); correct the TP0178 (`:1212`) and TP0201 (`:1464`) detail text that names non-existent
  checks; record the SY0001 (`:664`) `no_fault` margin.
- Re-derive the YP0166 margin from the latest replay campaign that ran the entry, not from the 82.3 % figure alone, and
  state the campaign in the comment.
- Out of scope: any scenario-half (`tools/run_hil_suite.py`) band; the replay selector-coverage gap (I-12 Replay
  Share-Guard Coverage).

**Acceptance.** `tools/test_hil_replay_suite.py` passes under `.venv_hil`; the YP0166 entry carries an `oc_margin` check
with a cited campaign; no check name in a detail string is absent from the suite's check list.

**Verification.** Run `.venv_hil\Scripts\python.exe -m pytest tools/test_hil_replay_suite.py`; record the pin value and
its source campaign in the completion entry.

---

### WQ-040 Report Hydrogen Basis — Finish the report-stage hydrogen basis and pricing-lambda record

- **Status:** blocked:user · **Priority:** P3 · **Size:** S · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0h-11)
- **Depends on:** — · **Blocks:** —

**Context.** The report stage prices whole-run `h2_cum_g` while the suite scores Run-window `h2_run_g` (the plant bills
A0 from State 0, so the two differ by A0 x t_entry). `7afe6f7` (2026-09-09) restated Table N.1's caption and added the
lambda-free Figure N.3 in `tools/hil_ems_comparison.py`. Remaining: the ANALYSIS_SUMMARY matched-DP note (it still says
"dynamic Gfc integrator vs Gfc DC gain"), the record of the pricing lambda beside the suite's, and the statement of the
whole-run against Run-window basis.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Edit the report stage so that it records the pricing lambda and states its basis; restate the matched-DP note on the
  H-20 map.
- Out of scope: changing lambda (Q-11 EMS Lambda Construction).

**Acceptance.** The `hil_ems_comparison` tests pass with a new test for the recorded lambda and basis.

**Verification.** Run the numpy suite; record the test count in the completion entry.

---

### WQ-041 HIL Plant Battery Floor — Align the HIL plant pack and ftp75c legs with the 7.4 V UV_BATT floor

- **Status:** blocked:user · **Priority:** P3 · **Size:** M · **Track:** hil · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0i-3)
- **Depends on:** — · **Blocks:** —

**Context.** fw v30 raised `LIMIT_V_BATT_MIN` from 6.2 V to 7.4 V on an armed leaky dwell, so a drained simulated pack now
latches `ERR_UV_BATT`; campaign I's ftp75c legs drained the pack. `tools/hil_plant_sim.py:461` still documents the old
limits ("LIMIT_V_BATT_MIN 6.2f ... LIMIT_V_FC_MIN 6.0f"). A scripted V_fc purge dip in the plant would also exercise the
fw v30 purge logic; WQ-001 H-20 Purge Characterisation supplies its period, duration and floor when available.

**Owner decision needed.** Q-01 HIL Campaign Hold: resume (the item runs as written), hold (it stays blocked), or drop
(it closes as wontdo).

**Scope.**
- Re-read the plant's battery OCV floor and the ftp75c stimulus against 7.4 V; propose re-sizing the plant pack or
  re-specifying the legs, with the walk evidence.
- Add a scripted purge dip to the plant.
- Out of scope: firmware limits.

**Acceptance.** `test_hil_plant_sim.py` passes with new tests for the floor and the purge script; the plant comment cites
the current firmware limits; `constants_hash` changes are stated.

**Verification.** Run the stdlib and numpy Python suites; record the `constants_hash` change in the completion entry.

---

## Parking lot

Ideas noted but not yet turned into items (an exploratory session may
promote one with `work-queue-add`):

- _(none)_
