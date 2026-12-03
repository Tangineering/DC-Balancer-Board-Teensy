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
next_id: WQ-088
updated: 2026-12-03
```

## Index

| ID | Name | Title | Pri | Size | Status | Depends on | Track |
|----|------|-------|-----|------|--------|------------|-------|
| WQ-001 | H-20 Purge Characterisation | Measure the H-20 purge at 1 kHz and re-derive the UV_FC constants | P1 | M | blocked:owner-machine | — | bench |
| WQ-002 | Minority Share Bench Gates | Run the fw v28 share ladder and the CAL-6 dropout sweep on the bench | P1 | M | blocked:owner-machine | — | bench |
| WQ-044 | Purge Prediction Scheme | Predict H-20 purges and move the share and charge requests off them | P1 | L | queued | — | firmware |
| WQ-046 | Idle Share Default | Default Idle to a 50/50 split with both sources on the bus | P1 | M | queued | — | firmware |
| WQ-076 | Laptop Pi Emulator | Let the bench laptop stand in for the Pi with fixed profiles, one launcher and the exact Pi wire behaviour | P1 | L | blocked:owner-machine | — | tooling |
| WQ-077 | Laptop Live EMS | Run the Pi's EMS and ROS 2 nodes live on the bench laptop | P1 | L | blocked:owner-machine | WQ-076 | tooling |
| WQ-079 | Bench Test Plans | Run a whole bench test plan from the laptop emulator, one step after another | P1 | M | blocked:owner-machine | — | tooling |
| WQ-064 | Feedforward Bench Verification | Flash fw v39 and run the FF section 6.6 bench checks | P1 | M | blocked:owner-machine | — | bench |
| WQ-043 | BQ25798 Charger Firmware | Replace the Ag105 charger firmware with the BQ25798 charger path | P1 | L | queued | — | firmware |
| WQ-085 | Ag105 Poll Stall | Stop pollAg105() from stalling the loop 51 ms on an I2C timeout | P1 | M | blocked:owner-machine | — | firmware |
| WQ-086 | Encoder Loss Guard | Fault the drive when speed reads zero while the motor delivers power | P1 | M | blocked:owner-machine | — | firmware |
| WQ-087 | Direction Detector Mode Gate | Keep the encoder direction detector armed while a speed loop runs | P1 | S | queued | — | firmware |
| WQ-080 | Run Log Preallocation | Stop Run-log file growth from stalling the loop past the 32 MiB preallocation | P1 | M | blocked:owner-machine | — | firmware |
| WQ-073 | Look-Ahead Fallback Unlatch | Clear the FFL-18 look-ahead latch after a sustained 22-byte fall-back | P1 | M | blocked:owner-machine | — | firmware |
| WQ-081 | Emulator Node Clock | Give the live-EMS nodes a fine clock and record emulator process stalls | P1 | S | blocked:owner-machine | — | tooling |
| WQ-082 | Bench Plan Validity | Make bench plans run each step on the intended drive law and score timing correctly | P1 | M | blocked:owner-machine | — | tooling |
| WQ-049 | Loop Period Measurement | Measure the loop and drive-tick periods on fw v39 from BLG v10 logs | P1 | S | blocked:owner-machine | — | bench |
| WQ-009 | Share Noise Bench Capture | Capture the 1 kHz share-noise BLG that settles the open noise questions | P2 | M | blocked:owner-machine | — | bench |
| WQ-010 | Share Noise Firmware Actions | Implement the fw v37 noise-review firmware actions F1, F3, F4 and F7 | P2 | L | queued | WQ-009 | firmware |
| WQ-011 | Telemetry Protocol V5 | Add fw_version, loop-rate and boxcar fields as telemetry protocol v5 | P2 | L | queued | — | firmware |
| WQ-012 | Deployed Pi Package | Commit the deployed Pi ROS 2 package and drive cycles to the repo | P2 | S | blocked:owner-machine | — | pi |
| WQ-013 | Pi Bridge And SDP | Request the Pi bridge battery-model, SAFE-fallback and SDP regen-demand changes | P2 | M | blocked:owner-machine | WQ-012 | pi |
| WQ-014 | Regen Node Diagnostics | Run the V_rgn node lab plan to locate the 0.85x sink | P2 | S | blocked:owner-machine | — | bench |
| WQ-015 | Droop Block Measurement | Measure the AD5443/OPA197 droop block with a DMM | P2 | S | blocked:owner-machine | — | bench |
| WQ-045 | HIL Purge Scenarios | Add HIL scenarios that cover purge behaviour combinations | P2 | M | queued | WQ-044 | hil |
| WQ-016 | Survivor Blanking Onset | Measure RT1987 conduction onset against the 30 ms survivor blanking | P3 | S | blocked:owner-machine | — | bench |
| WQ-017 | Share Cut Latency Bench | Measure the share-staircase FC cut latency from a bench log | P3 | S | blocked:owner-machine | — | bench |
| WQ-018 | Asymmetry Share Sweep | Run the open-loop share sweep above 0.60 A and re-test the +8.1 % residual | P3 | M | blocked:owner-machine | — | bench |
| WQ-019 | VESC Regen Ceiling | Characterize the VESC commanded-versus-delivered regen mapping | P3 | M | blocked:owner-machine | — | bench |
| WQ-020 | Dark-Node Decay Capture | Capture the bus and V-MOT dark-node decay on the bench | P3 | S | blocked:owner-machine | — | bench |
| WQ-021 | Bus Aux Load Capture | Measure the standstill bus load and the VESC behaviour below 5 V | P3 | S | blocked:owner-machine | — | bench |
| WQ-022 | Firmware Housekeeping Package | Ship the charger-independent items of the old fw v38 package | P3 | L | queued | — | firmware |
| WQ-024 | Benchlog Analyzer Executable | Rebuild BenchLogAnalyzer.exe from the current package | P3 | S | queued | — | tooling |
| WQ-025 | Wall-Clock Test Flakes | Pin the adaptive hi-fi substep in every tight-tolerance test | P3 | M | queued | — | tooling |
| WQ-026 | H-20 Design Note Corrections | Fold the phase-B corrections into the hydrogen-map documents | P3 | S | queued | — | docs |
| WQ-027 | HIL Doc Line Citations | Replace stale file:line citations in three HIL documents | P3 | M | queued | — | docs |
| WQ-042 | Stdlib Suite Repairs | Repair the pre-existing stdlib suite failures and collection errors | P3 | M | queued | — | tooling |
| WQ-057 | MIMO Synthesis Gamma Abort | Make synthesize_mimo_controller.py complete again | P3 | M | queued | — | tooling |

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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0i-1) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8: D-121) · **Updated:** 2026-11-24 by orchestration session (LIMIT_I_FC_MAX residual of legacy 0i-2)
- **Depends on:** — · **Blocks:** —

**Context.** fw v30 (`767be0d`, `docs/fw30_fc_purge_uv.md`) set the purge-tolerant UV_FC limits from working figures:
`teensy_controller/teensy_controller.ino:2171` `#define LIMIT_V_FC_MIN 4.5f` and `:2279`
`#define UV_FC_PURGE_LOCKOUT_MS 30000u`, plus `UV_FC_DWELL_LATCH_MS` 1000 ms and the bus rail's 0.05 leak (break-even
purge interval 4.2 s). These constants are on the flashed board (fw v37 rev 2 inherits them). Only 50 Hz Pi-bag data
exist: period 10.34 s, duration 100-140 ms (+/-20 ms per edge), floor approximately 1 V
(`docs/reviews/battery_isolation_2026-11-07/facts_prior.md:188-189`). Until the purge is measured, the operating rule
keeps the Pi share command strictly inside (0.15, 0.85) on the testbed. The 2026-11-08 purge-handling ruling (memory
`operator-ruling-fc-purge-handling.md`) relies on purge timing. The same capture supplies the purge script for I-28
HIL Plant Battery Floor, and the fw v30 rulings are settled in D-121 FC Purge Handling Goal; the purge scheme is WQ-044 Purge
Prediction Scheme, which does not wait for this capture.

**Scope.**
- On the bench, log at 1 kHz with State 98 `'K'` and both sources live: purge duration and interval, the V_fc floor,
  the loaded knee (7.8 V at 2.6 A per the brochure, `TODO(verify: H-20 datasheet)`), the TPS61288 VIN-UVLO dropout and
  soft-start recovery, which path fires (`ERR_UV_FC` or the share loop's cut of `FC_BUS_ENABLE`), and V_bus and I_batt
  across one purge.
- Re-derive `LIMIT_V_FC_MIN`, `UV_FC_DWELL_LATCH_MS`, the leak (split out `UV_FC_DWELL_LEAK` if the interval is under
  4.2 s) and `UV_FC_PURGE_LOCKOUT_MS` in `docs/fw30_fc_purge_uv.md` section 7.
- Close the purge-timing TODO in `docs/HIL_PLANT.md` and the 2026-09-15 datapoint in `docs/boost-bringup-debug.md`.
- In the same session, verify `LIMIT_I_FC_MAX` 1.4 A against the cell (`teensy_controller/teensy_controller.ino:2110-2114`,
  `TODO(verify)`; residual of legacy 0i-2).
- Out of scope: changing the constants in firmware (a follow-up firmware item cites the re-derivation); the purge scheme
  (WQ-044 Purge Prediction Scheme).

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

### WQ-044 Purge Prediction Scheme — Predict H-20 purges and move the share and charge requests off them

- **Status:** queued · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8; D-121 FC Purge Handling Goal)
- **Depends on:** — · **Blocks:** WQ-045

**Context.** The H-20 purges to approximately 1 V. fw v30 handles it with a dwell latch (`LIMIT_V_FC_MIN` 4.5 V,
`UV_FC_DWELL_LATCH_MS` 1000 ms) and a 30 s FC-only lockout after a purge-class dip
(`teensy_controller/teensy_controller.ino:2279` `UV_FC_PURGE_LOCKOUT_MS`; `docs/fw30_fc_purge_uv.md` sections 4-5).
Ricky replaced the lockout with a prediction goal (D-121 FC Purge Handling Goal): the first purge must not trip UV_FC
and seeds the prediction; each later predicted purge shifts the share off the FC before it, with a margin set by the
measured interval consistency; and the prediction ends charge requests early enough for the battery to take the bus.
The simplest scheme that meets these criteria is wanted, built now, before further testing. The only purge data are
50 Hz Pi-bag figures: period 10.34 s, duration 100-140 ms, floor approximately 1 V
(`docs/reviews/battery_isolation_2026-11-07/facts_prior.md:188-189`); the 1 kHz capture is WQ-001 H-20 Purge
Characterisation. The 2026-11-08 purge ruling (memory `operator-ruling-fc-purge-handling.md`) is consistent with the
goal. The confirmed parts of the fw v30 rulings stay: the share-loop cut holds the UV_FC dwell, and the battery arm
margin is 0.4 V.

**Scope.**
- Through `orchestrated-feature` (plan-approval gate, since it changes fault and share semantics): design the simplest
  scheme meeting the three D-121 criteria, with the purge period, duration and floor as `TODO(calibrate)` working
  figures from the Pi-bag data.
- Write a design note `docs/purge_prediction.md` with the scheme, its states, the margin rule and its interaction
  with the selector (D-108 Share Source Selector), the fw v30 dwell and the charge path.
- Add host-native tests with simulated purge trains: a first purge that does not latch, regular and jittered
  intervals, a missed or early purge, a charge request ending before a predicted purge, and a real FC collapse that
  still latches `ERR_UV_FC`.
- Version (D-131 Firmware Version Plan): if this item lands before fw v39, keep `FW_VERSION` 38 and record it as a
  revision in ledger row 38 (fw v38 is unflashed and ships inside fw v39); if after, bump `FW_VERSION` once.
- Out of scope: the HIL scenarios (WQ-045 HIL Purge Scenarios); the bench capture (WQ-001 H-20 Purge
  Characterisation); noise action F3 of WQ-010 Share Noise Firmware Actions, unless the scheme subsumes it (say so in
  the report).

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; each D-121 criterion has a named test; a real FC
  depletion still latches `ERR_UV_FC`; the ledger row is present and marked PENDING FLASH.
- Owner-verifiable: Ricky approves the design note before the flash.

**Verification.** Run the `test` and `self-review` skills; record the commit and test counts.

---

### WQ-046 Idle Share Default — Default Idle to a 50/50 split with both sources on the bus

- **Status:** queued · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any
- **Added:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8; D-122 Idle Share Default)
- **Depends on:** — · **Blocks:** —

**Context.** Campaigns F, I and II showed `ems-mpc-single` ending Run single-source and staying so through Idle
(`docs/HIL_SCENARIOS.md`, recorded by WQ-028 HIL Tooling Hygiene). `doState1()` (`teensy_controller/teensy_controller.ino:7871`)
does not touch the bus switches or the selector, so an FC-only bus persisting into Idle sits outside the fw v30 purge
handling. Ricky ruled that Idle defaults to a 50/50 split (D-122 Idle Share Default).

**Scope.**
- Through `orchestrated-feature`: on Run exit or Idle entry, release the selector arm and bring both sources onto the
  bus at a 0.5 split through the existing guarded paths (make-before-break, hot-plug and purge guards; D-108 Share
  Source Selector).
- Add tests: Idle entry from an FC-only arm, from a battery-only arm and from a two-source Run; each ends with both bus
  switches HIGH and a 0.5 setpoint, with no source-less tick.
- Version (D-131 Firmware Version Plan): if this item lands before fw v39, keep `FW_VERSION` 38 and record it as a
  revision in ledger row 38 (fw v38 is unflashed and ships inside fw v39); if after, bump `FW_VERSION` once.
- Out of scope: the purge scheme (WQ-044 Purge Prediction Scheme); Run-state selector behaviour.

**Acceptance.** The four test targets pass with 0 warnings; the new tests pass; the ledger row is present and marked
PENDING FLASH.

**Verification.** Run the `test` and `self-review` skills; record the commit and test counts.

---

### WQ-049 Loop Period Measurement — Measure the loop and drive-tick periods on fw v39 from BLG v10 logs

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** S · **Track:** bench · **Env:** bench, hil-rig
- **Added:** 2026-11-25 by orchestration session (thesis hand-off intake, D-127 Feedforward Handoff Go-Ahead; thesis FW-0) · **Updated:** 2026-11-25 by orchestration session (D-129 Loop Measurement On Fw39: the measurement runs on fw v39 from the WQ-055 Loop Period Tracking BLG fields; the State-98 readout is dropped; title changed from "Measure the loop and drive-tick periods on bench and HIL builds") · **Updated:** 2026-11-25 by orchestration session (D-132 Exact Tick In Fw39: verifies the fw v39 tick; depends on WQ-050; Q-25 Tick Verification Build open) · **Updated:** 2026-11-30 by orchestration session (WQ-050 Exact Drive Tick archived: the drive tick is a deadline grid in the main loop (`deadlineDue()`, no timer interrupt); expect a mean drive-tick period of exactly 2000 us with individual intervals of one or two loop passes (1136 / 2272 us at the measured loop); this item carries WQ-050's owner-verifiable line) · **Updated:** 2026-12-01 by orchestration session (Ricky asked to measure whether the about 880 Hz share-loop rate changes with and without SD logging: add, per bench run, the share-loop rate (`powerBalance()` executions per second) with logging on (BLG record intervals) and with logging off (the WQ-074 Share Loop Rate Counter print); depends on WQ-074) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (bench half measured on plan `logs/plan_fw39-bench_20261201_203437` (RL0230-RL0241, `#` lines of steps 01-06); agent half written: `docs/loop_period_measurement.md`. Mean drive tick 1999.93-1999.99 us = 2000 us as implemented; loop 565-600 us (not 1136 us: that is the Run-log record spacing, one record per two passes); intervals 3-4 passes (~1774 / ~2341 us); share loop 845-850 Hz in Run (every second pass, 0 Hz in Idle); SD logging -0.2 to -0.3 % on loop and share, drive unchanged; Run logs over 228 s stall the loop 4-43 ms (WQ-080 Run Log Preallocation); share-loop sample-time mismatch is Q-32 Share Loop Sample Time. The BLGs are committed in the plan folder. Still open: the HIL build measurement, and the stale "one or two passes" wording in this item and WQ-050's record)
- **Depends on:** — (WQ-074 archived: press `#` in Idle and in Run for the logging-off rates) · **Blocks:** —

**Context.** The thesis hand-off plan (`C:\Life Ops\School\Thesis\Thesis\modeling\docs\FIRMWARE_HANDOFF_PLAN.md`
section 2, thesis `bc4a299`) infers that the drive gate runs every approximately 2272 us on hardware, while every drive
coefficient and the FFL-18 shaper constant `TS_S` assume 2000 us. The figure is not measured: the loop period of
approximately 1136 us comes from the noise review (`docs/reviews/noise_fw37_2026-11-05/README.md` section 9.1, loop
at approximately 875-884 Hz), and the `.ino` states that "no loop-period instrumentation exists yet"
(`teensy_controller/teensy_controller.ino:3765-3768`). Ricky chose an exact 2 ms drive tick after this measurement
(thesis D-549 Exact Drive Tick; WQ-050 Exact Drive Tick), and ruled that the measurement runs on fw v39 once it is
complete (D-129 Loop Measurement On Fw39), using the per-loop period that WQ-055 Loop Period Tracking logs in BLG v10
(WQ-005 BLG Version 10). Under `HIL_SIM` the loop skips the I2C work and runs unpaced, so the HIL build is measured
separately.

**Scope.**
- Owner, on fw v39 with BLG v10: a bench build (`BENCH_TEST 1`, real I2C) at standstill and in a `D` drive cycle, and
  the HIL build (`HIL_SIM 1`) during a drive scenario, each logged with `'K'`.
- Agent: decode the logs with `tools/decode_benchlog.py` and report the loop period and the drive-tick period
  (min / mean / percentiles / max) per run in `docs/loop_period_measurement.md`; state whether the drive tick is
  2000 us as WQ-050 Exact Drive Tick implements it in fw v39 (D-132 Exact Tick In Fw39); a tick other than 2 ms returns
  the question to Ricky (thesis D-613).
- Open: BLG v10 waits for the charger round (D-118, WQ-005 depends on WQ-043), which runs after fw v39 (D-131); Q-25
  Tick Verification Build decides whether this measurement runs on fw v39 or on the first build with BLG v10.
- Out of scope: implementing the tick (WQ-050 Exact Drive Tick); the instrumentation (WQ-055).

**Acceptance.**
- Agent-verifiable: `docs/loop_period_measurement.md` gives the figures per run with the BLG names.
- Owner-verifiable: the runs are recorded and the BLGs are committed under `logs/`.

**Verification.** `benchlog-agent-analysis` or a direct decode; record the BLG names and the figures.

---

### WQ-043 BQ25798 Charger Firmware — Replace the Ag105 charger firmware with the BQ25798 charger path

- **Status:** queued · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8; D-118 BLG Version 10 Content, D-116 Ag105 Item Retirement) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 1/1: D-125) · **Updated:** 2026-11-25 by orchestration session (charger hand-off review and thesis hand-off intake: r9-30 via WQ-054, FR-20 split, CSV rows 19 and 22, couplings with WQ-044 / WQ-046 / WQ-049 / WQ-050) · **Updated:** 2026-11-25 by orchestration session (D-131 Firmware Version Plan: runs after the drive-control updates, depends on WQ-008, fw v40 or later) · **Updated:** 2026-11-25 by orchestration session (WQ-048 D-BT-SQ Bridge Records archived: FR-48 and T-D-15 are retired; their replacement is the proposed D-133 Bridge-Open Check (Idle ACK probe of 0x6B against V_batt, and the FR-51 open-path criteria in Run), which needs Ricky's ruling before this round implements it; `BT_SEQUENCE_ENABLE` (pin 32) now drives an EN trace with no part on it, so state its role in the firmware and in the IO CSV Notes column; the bridge fuse part is Q-26 Bridge Fuse Part) · **Updated:** 2026-11-25 by orchestration session (D-134 Interim BLG In Fw39: no longer blocks WQ-005; this round bumps the BLG version past the interim v10 for the BQ25798 fields that replace `ag105_status_raw` and the Ag105 charger flag byte, keeping every earlier version decodable) · **Updated:** 2026-11-30 by orchestration session (owner-review intake, Review 2/2: D-133 Bridge-Open Check accepted with changes and active: implement it; the battery-link fault and the FR-51 `bat_path_fault` clear only on a later 0x6B ACK under the Idle-probe conditions, not at a power cycle or Idle entry; the regen refusal stays. D-139 Bridge Fuse Part: the fuse rating stays TODO(verify: fuse datasheet / T-A-05c)) · **Updated:** 2026-11-30 by orchestration session (D-143 FC Charging In Fw40: this round also enables FC charging, `FC_CHARGE_ALLOWED` 1, for every build of fw v40, with tests of the FC charge path through the BQ25798; the fw v35 FC-charge-path tests that `FC_CHARGE_ALLOWED` 0 disabled are restored or re-pinned (D-136). The FC-charging HIL legs then run (parking lot: Fw40 FC Charging HIL Legs)) · **Updated:** 2026-11-30 by orchestration session (WQ-005 archived: BLG v10 is the interim fw v39 record; the BQ25798 fields go into v11)
- **Depends on:** — (WQ-008 archived) · **Blocks:** —

**Context.** The Ag105 is replaced by a BQ25798 charger path (`docs/charger_replacement_evaluation_2026-11-05.md`; r8
PCBs ordered in `d16745d`, 2026-11-17), and Ricky retired the Ag105 items (D-116 Ag105 Item Retirement). The `.ino` has
no BQ25798 code yet. `hardware/charger_evm_r8/README.md` section 7 lists the firmware requirements the charger hardware
creates, and states that they belong to "the future BQ25798 firmware round", together with the R5 watchdog firmware;
design-document section G.2 governs where they differ. Ricky first placed this round next after the work-queue migration;
on 2026-11-25 he moved it after the drive-control updates (D-131 Firmware Version Plan: after WQ-051, WQ-007, WQ-052 and
WQ-008, so it takes fw v40 or later). He
ruled that it defines the charger fields of BLG v10 (D-118 BLG Version 10 Content) and of telemetry v5 (D-116).

**Scope.**
- Through `orchestrated-feature`: implement the requirements of `hardware/charger_evm_r8/README.md` sections 7.2-7.5
  (preconditions for charging, pin map, principal requirements, IO CSV amendments) and the R5 watchdog firmware.
- Remove or retire the Ag105 code paths (`pollAg105()`, the `J` exerciser, `AG105_*` constants) that the new path
  replaces; keep the D-114 Charger Adverse Behaviour Requirement.
- Define the BQ25798 status fields for the next BLG version (v11: the interim BLG v10 shipped in fw v39 by WQ-005 BLG
  Version 10, D-134; append after offset 171) and for the `charger_status` byte of telemetry v5 (WQ-011 Telemetry
  Protocol V5), and write them into the design note.
- Design for D-BT-SQ bridged (D-125 D-BT-SQ Bridged): the battery is always connected to the charger. Re-specify or
  retire FR-48 "D-BT-SQ shorted" detection (`docs/charger_bq25798_custom_board_2026-11-10.md:1848-1849`), which
  latches on what is now the normal state, and its test T-D-15 (`:3977`); the WQ-048 D-BT-SQ Bridge Records item
  updates the design documents first.
- Use the `pinmap-audit` skill after the pin changes; amend the IO CSV only as section 7.5 states (after WQ-054
  Charger Handoff Refresh: rows 19 and 22).
- Implement the r9-30 criteria that WQ-054 adds to section 7, in particular the FR-07 raise budget: interrupt-driven
  LPI2C at 100 kHz with SETHOLD >= 4.75 us (the Wire default 3.42 us is too short), pin-34 NVIC priority at or above
  the FR-45 timer; a blocking or `loop()`-driven raise does not fit the 3.5 ms budget.
- FR-20: define the `charger_status` content only; the telemetry layout and the v5 bump stay in WQ-011.
- Timing couplings with the drive tick (thesis D-549 Exact Drive Tick): state the interrupt priority order of the
  pin-34 ISR, the FR-45 timer and, if WQ-050 Exact Drive Tick uses one, the drive-tick timer, so that the FR-07 budget
  holds with the drive tick running; keep WQ-050's cadence tests passing; and re-run the WQ-049 Loop Period
  Measurement procedure on the new build, because removing `pollAg105()` and adding the LPI2C engine change the loop
  period.
- State couplings: under D-121 FC Purge Handling Goal a purge veto applies to FC-window opening (WQ-044 Purge
  Prediction Scheme); under D-122 Idle Share Default the Idle BT_BUS raise must come after FC_CHARGE drops or the I-9
  setter refusal blocks it (WQ-046 Idle Share Default). Whichever of these items lands second integrates with the
  first; name the order in the report.
- Out of scope: the BLG layout change (WQ-005 BLG Version 10); the telemetry layout change (WQ-011 Telemetry Protocol
  V5); FC charging policy beyond D-104 FC-Charge OC_FC Intent.

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; tests cover each section 7.2 precondition and the
  watchdog; `pinmap-audit` reports no disagreement with the IO CSV; the ledger row is present and marked PENDING FLASH.
- Owner-verifiable: the build is flashed on a board with the r8 charger and charges a 2S pack within the section 7
  limits.

**Verification.** Run the `test`, `self-review` and `pinmap-audit` skills; record the commit and test counts.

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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-3) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8: D-120)
- **Depends on:** WQ-009 · **Blocks:** —

**Context.** `docs/reviews/noise_fw37_2026-11-05/README.md` section 6 ranks the firmware actions. F1: telemetry runs at
47.62 Hz with one duplicate row in 21 because the schedule re-bases on `millis()`; the code is unchanged at
`teensy_controller/teensy_controller.ino:6856-6861` (`if (millis() - lastSend > 20)` ... `lastSend = millis();`). F3: a
purge-aware share freeze (ratio windup +0.17..+0.41, post-purge I_fc kick up to 3.6x). F4: synchronous I_fc / I_batt
reads (pins 40/41 on both ADC modules). F7: a gate tolerance for `youlaController_Power()` like
`DRIVE_CTRL_GATE_TOL_US`; the section 9.1 finding that the loop runs at approximately 875-884 Hz bears on F7. F5
(telemetry boxcar means) is protocol v5 and lives in WQ-011 Telemetry Protocol V5; F2 is ruled option (b), a clean share ratio (D-120 Share Noise
Metric); F6 is I-01 1x Drive Canceller. On 2026-11-08 the operator ruled that purges are handled by refusing FC charging
before and during a purge and by a preemptive share shift toward the battery (memory
`operator-ruling-fc-purge-handling.md`); F3 must be designed against that ruling. fw v38 (`b73983f`) changed only the
drive law, so none of these actions has landed. The dependency on WQ-009 Share Noise Bench Capture applies to F3 only.

**Scope.**
- Through `orchestrated-feature`: F1 (`lastSend += 20` with `>=`), F4 (synchronous read; keep the single-sample OC_FC
  semantics; add a sync-read stub to the ADC mock) and F7 (gate tolerance plus a cadence test); F3 only after WQ-009
  confirms that the detector fires inside the purge, and coordinated with WQ-044 Purge Prediction Scheme.
- F2 option (b) (D-120 Share Noise Metric): a separate slow filter of the total, 100-300 ms, feeds the floor `lo`;
  choose the constant within that range from the noise review section 6 row F2 and state the choice in the report.
- Check every test and HIL tool that pins the 21 ms telemetry cadence (README section 6, row F1).
- Out of scope: F5 (WQ-011 Telemetry Protocol V5), F6 (I-01 1x Drive Canceller), Pi
  changes (WQ-013 Pi Bridge And SDP).

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; a test asserts a 50.0 Hz send cadence with no duplicate
  over 1000 ms; a cadence test covers F7; the ledger row and the `.ino` changelog name F1, F2, F4 and F7 (and F3 if built); a test
  shows that the floor `lo` does not follow a 50 Hz total ripple.
- Owner-verifiable: after the flash, the WQ-009 capture is repeated with the synchronous reads, and the I_fc - r*I_tot
  PSD of the two runs is compared for the F4 verdict.

**Verification.** Run the `test` and `self-review` skills; the HIL fast set on the rig is an owner-verifiable
follow-up.

---

### WQ-011 Telemetry Protocol V5 — Add fw_version, loop-rate and boxcar fields as telemetry protocol v5

- **Status:** queued · **Priority:** P2 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0j-1 and 0l-3 F5) · **Updated:** 2026-11-24 by orchestration session (owner-review intake: D-116 Ag105 Item Retirement) · **Updated:** 2026-11-25 by orchestration session (D-130 Loop Period Tracking: telemetry-update period field; charger content from WQ-043 per FR-20) · **Updated:** 2026-11-30 by orchestration session (D-140 Signal Table Pi Hand-Off: the Pi lockstep is a new signal-table revision, not a bridge change request) · **Updated:** 2026-11-30 by orchestration session (WQ-053 Look-Ahead Signal Table archived: the newest signal table is `references/FCHEV_Signal_Table_2026-11-30A.xlsx`; copy the next revision from it. In that revision also bring the Signal Table telemetry rates (still 50 Hz; the send gate is `millis() - lastSend > 20`) and the stale command rates (`charge_goal`, `mode_cmd`, droop at 10 Hz, predating the 20 Hz EMS) up to date)
- **Depends on:** — · **Blocks:** —

**Context.** The v4 telemetry (58 B, checksum over bytes 1-56, PLAN.md section 6b) carries no firmware version, and the
Pi talks to the Teensy only over UDP, so no rosbag records which firmware produced it (the 22 imported bags have no
firmware version, `logs/rosbags/README`). The operator approved v5 (D-113 Telemetry V5 Approval). The proposal is
`docs/fw37_planning_2026-11-04.md` section 4 (lines 166-210): append `fw_version` (u16), `loop_hz_avg10` (u16) and
`loop_dt_max_us` (u16) before the checksum, approximately 73 B, with the v4 offsets kept so that a bridge tells v4 from
v5 by length. The noise review adds F5: 20 ms boxcar means of the analog channels with a snapshot or extremum for fault
visibility. Section 9.1 of the noise review measured the loop at approximately 875-884 Hz, which `loop_hz_avg10` would
record in every bag. Ricky ruled that the average period between telemetry updates is added to the protocol (D-130
Loop Period Tracking); WQ-055 Loop Period Tracking defines and computes it. WQ-043 BQ25798 Charger Firmware defines the
charger field content (FR-20); this item owns the layout and the bump. fw v38 kept v4 (`docs/firmware-versions.md` row 38). The `charger_status` byte at offset 51 (Ag105
Table 6 status) is redefined in v5 for the BQ25798 charger design (D-116 Ag105 Item Retirement).

**Scope.**
- Use the `protocol-bump` skill: field list, byte count, checksum span, `PROTOCOL_VERSION`, PLAN.md section 6b, tests,
  and a new dated revision of the signal table `references/FCHEV_Signal_Table_<YYYY-MM-DD>A.xlsx` copied from the
  newest one, with a `docs/signal_table_changes_<YYYY-MM-DD>.md` change log (D-140 Signal Table Pi Hand-Off).
- Include the average telemetry-update period field defined by WQ-055 Loop Period Tracking
  (`docs/loop_period_tracking.md` section 4: `telem_send_avg_us` u16, `telemSendAvg_us`, a 50-interval boxcar
  stamped whenever the telemetry gate fires), and the BQ25798 `charger_status` content defined by WQ-043.
- Implement through `orchestrated-feature` (telemetry packing, the loop-period ring, the boxcar accumulators).
- Out of scope: the F1 send-cadence fix (WQ-010 Share Noise Firmware Actions); command-packet changes.

**Acceptance.** The four test targets pass with 0 warnings; a test checks the v5 length, every offset and the checksum
span; PLAN.md section 6b and the protocol memory note are updated; the signal-table revision names every new offset.

**Verification.** The `protocol-bump` checklist and the `test` skill; record the byte count and the version in the ledger
row.

---

### WQ-012 Deployed Pi Package — Commit the deployed Pi ROS 2 package and drive cycles to the repo

- **Status:** blocked:owner-machine · **Priority:** P2 · **Size:** S · **Track:** pi · **Env:** pi
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0j-2) · **Updated:** 2026-11-30 by orchestration session (D-140 Signal Table Pi Hand-Off: no longer blocks WQ-053 Look-Ahead Signal Table; interface changes reach the Pi through the signal table)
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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-4 and 0k-4) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 1/1: D-126) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (added the drive-cycle node early-return fix and the measured pack resistance)
- **Depends on:** WQ-012 · **Blocks:** —

**Context.** This item collects the Pi-side actions of two reviews. From `docs/reviews/noise_fw37_2026-11-05/README.md`
(section 5.3 and the Pi list of section 6): set the bridge `pack_r_int_ohm` to approximately 0.025 ohm (still 0.050 at
`references/EMS/Pi_2026-11-03/EMS/ROS2/teensy_bridge_node_2026-10-31A.py:361`, "TODO measure") and `r_meas` to
approximately 1e-4 V^2, pending a pack-terminal step test; measure the H-20 purge flow so that `purge_g_s` is not zero.
From `docs/reviews/fw36_regen_2026-11-04/README.md`: add friction to the SDP `P_demand` regen arm; add a bridge SAFE
fallback within 250 ms; re-run RegenTest_v2 (decelerations steeper than coast-down) with a 1 kHz `'K'` BLG alongside.
Regen charging is disabled on this board revision (fw v37 rev 2, `AG105_VBATN_ISOLATED 0`), so the RegenTest_v2 re-run
waits for the replacement charger. Pi files in the repo are reference copies: changes go to a change request for the
PhD student (D-102 Pi Files Reference-Only). The stale-link fault-word overwrite is re-issued here (D-126 Pi Fault-Word Re-Issue).

**Scope.**
- Write a dated `.md` change request for the student against the deployed package committed by WQ-012 Deployed Pi
  Package, naming each parameter, the friction term and the fallback timer with file and symbol.
- Include the drive-cycle node fix: `_get_current()` returns 2-tuples at `t <= 0` and `t >= times[-1]`
  (`tools/pi_ros_nodes/drive_cycle_node_newbuild.py:146`, `:148`, byte copy of the Pi file) while `_publish()` unpacks
  three values (`:225`). It raises `ValueError` whenever `elapsed` is exactly 0.0, which the loop-mode wrap sets
  (`:215`) and a coarse clock hits on the first tick after the start delay (fw39-bench attempt 11a, 2026-12-01). Return
  `0.0, 0.0, 0.0` in both branches.
- State the measured pack sag beside the `pack_r_int_ohm` request: 0.081-0.083 ohm effective at 2.7-3.0 A on the
  fw39-bench live steps (bus side, includes wiring and the boost; `logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` section 1.6).
- Include the stale-link fault-word fix of `docs/pi_bridge_change_request_20260901.md` section 3.4, re-stated against
  `teensy_bridge_node_2026-10-31A.py:624-630` (OR `FAULT_COMMS_STALE` into `fault_flags`; D-126 Pi Fault-Word Re-Issue).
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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-1, the V-MOT against pin 39 half) · **Updated:** 2026-11-24 by orchestration session (owner-review intake: D-116 Ag105 Item Retirement) · **Updated:** 2026-11-24 by orchestration session (D-123 Legacy Closure Acceptance: D-BT-SQ citation; V_rgn calibration kept) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 1/1: D-125)
- **Depends on:** — · **Blocks:** —

**Context.** Legacy bench gate B1 asked for an Ag105 commissioning check and two DMM checks. The Ag105 half is retired
(D-116 Ag105 Item Retirement): the `J` commissioning session ran on 2026-11-04 and ended in the ML0227
incident (`aa0f3df`), the Ag105 is being replaced by a BQ25798 charger path
(`docs/charger_replacement_evaluation_2026-11-05.md`; r8 PCBs ordered in `d16745d`, 2026-11-17), and the D-BT-SQ
disposition is ruled: removed and bridged with a fused link (D-125 D-BT-SQ Bridged). The V-MOT against pin 39 check stays live:
`docs/vrgn_measurement_error_2026-11-05.md` shows that V_rgn reads approximately 0.85x true through a knee-type sink on
the RGN-V node, most likely in the TL431 REF path (open cathode joint or open R-G) or a damaged pin-39 pad. The chopper
may then trip at approximately 30 V or never, and logged regen peaks were probably at least 24-26 V true. Section 7.6
(line 360 on) is the ordered lab plan, cheapest decisive step first.

**Scope.**
- The V_rgn calibration and `LIMIT_V_RGN_MAX` of legacy 0k-3 belong here: the 0.85x error is charger-independent, so
  they were not retired with the Ag105 items. Once the sink is located, record the calibration that the firmware needs.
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

### WQ-045 HIL Purge Scenarios — Add HIL scenarios that cover purge behaviour combinations

- **Status:** queued · **Priority:** P2 · **Size:** M · **Track:** hil · **Env:** any
- **Added:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8; D-121 FC Purge Handling Goal) · **Updated:** 2026-11-30 by orchestration session (D-141 HIL Campaign Goals Fw39 lifts the hold; D-121 asks for the purge scenarios in the next campaign, but they need WQ-044 Purge Prediction Scheme, which is not in fw v39 under D-131; the fw v39 campaign carries only an injected purge-dip leg (WQ-061))
- **Depends on:** WQ-044 · **Blocks:** —

**Context.** Ricky wants the purge scheme validated in HIL scenarios that cover purge behaviour combinations, and wants
them in the next HIL campaign (D-121 FC Purge Handling Goal). The campaign program itself stays held until new goals
are set (D-115 HIL Campaign Hold Rule); this item prepares the scenarios, it does not run a campaign. The HIL plant has
a purge model to extend (`docs/HIL_PLANT.md`, the purge-timing TODO).

**Scope.**
- Add scenarios to `tools/run_hil_suite.py` covering: a first purge, a regular purge train, jittered intervals, a
  purge during a charge request, a purge at the minority rail, and a real FC collapse; score each against the
  WQ-044 Purge Prediction Scheme design note.
- Document them in `docs/HIL_SCENARIOS.md`.
- Out of scope: running a campaign; changing the firmware (WQ-044 Purge Prediction Scheme).

**Acceptance.** The stdlib and numpy suites pass; each new scenario runs end to end in the host plant without a board
(the suite's offline mode), and its checks are listed in `docs/HIL_SCENARIOS.md`.

**Verification.** Run both Python suite sets; record the counts.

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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-3) · **Updated:** 2026-11-24 by orchestration session (owner-review intake: D-116 Ag105 Item Retirement)
- **Depends on:** — · **Blocks:** —

**Context.** The 2026-11-04 plan deferred a package to "fw v38" (`docs/fw37_planning_2026-11-04.md` section 9.3, lines
492-498). The version number was then used for the C-04 drive law only (`b73983f`, `docs/firmware-versions.md` row 38).
The Ag105 items of that package (the regen interlock of section 3.3, V_rgn calibration and `LIMIT_V_RGN_MAX`, backoff
precedence, "charger proven" fault gating, the regen exerciser key) are retired (D-116 Ag105 Item
Retirement); the firmware consequences of the BQ25798 charger path are in `hardware/charger_evm_r8/README.md` sections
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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 7-b10) · **Updated:** 2026-11-30 by orchestration session (round-20261130-2: `tools/test_mpc_ems.py::test_the_census_and_trajectory_are_wall_clock_free` and `::test_the_roll_slice_overshoot_is_one_chunk_not_one_item` also failed under load from concurrent agents and pass alone; add them to this item)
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
- **Added:** 2026-11-23 by orchestration session (follow-up of WQ-028 HIL Tooling Hygiene, round-20261123-1) · **Updated:** 2026-11-30 by orchestration session (WQ-058 Tools Test Triage archived (bb3cccc): the encoding fix, the numpy skip and the fw28 triage of this item are done there; the remaining scope is the `sdp_ems_solver.py` overwrite-refusal item; the stdlib suite now collects clean with 0 failures)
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
  firmware moved by design, update `tools/governor_model.py` only within what I-16 Share Span Tools Mirror does not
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

### WQ-057 MIMO Synthesis Gamma Abort — Make synthesize_mimo_controller.py complete again

- **Status:** queued · **Priority:** P3 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-25 by orchestration session (round-20261125-1, WQ-051 Drive Law Mass Resynthesis follow-up)
- **Depends on:** — · **Blocks:** —

**Context.** Thesis D-610 Bench Script Mass Rerun asked for `controller_design_MIMO/synthesize_mimo_controller.py` to
run at the as-built mass. It aborts at both masses before it writes any output, so `mimo_controller_coeffs.h` and the
MIMO metrics are stale: at 3.5 kg `siso_gamma()` finds no feasible gamma for the drive channel; at 3.54873559723 kg
the share channel fails the DGKF a-posteriori gate (`hinf_mimo.py:516`, "central controller failed the a-posteriori
gate — formula/conditioning issue", from `synthesize_mimo_controller.py:300` via `synth_refined()` `:268`). The log
is `controller_design_MIMO/figures/synthesize_mimo_controller_output.txt`. The WQ-051 agent reports the abort dates
from the thesis D-350 `hinf_mimo` patch. The MIMO controller is not flashed; its role is the decentralization verdict
(memory note "MIMO controller sub-project").

**Scope.**
- Find which change made `siso_gamma()` / `hinfsyn_dgkf()` fail (bisect `controller_design_MIMO/hinf_mimo.py` and the
  script across commits) and fix the conditioning or the bisection bracket so the script completes at the as-built mass.
- Re-run the script and commit its outputs; state whether the decentralization verdict still holds.
- Out of scope: the drive SISO law (`synthesize_drive_siso.py`, WQ-051 archived); any firmware header.

**Acceptance.** `synthesize_mimo_controller.py` completes at `M_EFF` 3.54873559723 kg with its gates printed; the
outputs are committed; the cause is stated with the commit that introduced it.

**Verification.** Record the gate lines, gamma values and the bisect result.

---

### WQ-073 Look-Ahead Fallback Unlatch — Clear the FFL-18 look-ahead latch after a sustained 22-byte fall-back

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any
- **Added:** 2026-12-01 by orchestration session (D-146 Look-Ahead Fallback Latch, answering Q-31) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (P2 -> P1: the latch is not a rare mid-run case on the bench; it survives Idle, so every 22-byte step after a 33-byte step of the same boot ran the hold rule; bench evidence and an Idle test case added) · **Updated:** 2026-12-01 by orchestration session, round-20261201-2 (agent-verifiable half landed, PENDING FLASH, fw v39 revision, `FW_VERSION` stays 39: b6dc484 + review fixes 09e3404, merged in 8ba4666; tool comments 51bf76c. Opus implementer; Opus safety lens and Sonnet correctness lens, no HIGH; accepted: three deferral-term tests, two comment corrections, the residuals written into D-149 Fallback A_ref Hold and `docs/drive_ff_prototype.md` section 12; rejected: a leaky count (changes the D-146 rule) and a new `ff_bits` bit (BLG bit semantics, deferred). Combined main after both round items: run_tests 6490 / run_tests_bench 932 / run_tests_hil 6773 / encoder 51, 0 failed, 0 warnings; Teensy 4.1 0 warnings, HIL flags code 338792 B, bench flags code 322344 B. Owner still runs: (1) flash the HIL Teensy and run WQ-083 Lookahead Fallback Ramp Leg (the mid-ramp HIL leg of this item's Acceptance; tooling first); (2) on the bench Teensy, a `fw39-bench` plan with a 22-byte step after a 33-byte step on one boot: the 22-byte step logs `ff_bits` without bit0 (`tools/pi_emulator_analysis/scout_plan.py`) · **Updated:** 2026-12-02 by orchestration session, round-20261202-1 (HIL half verified: the HIL Teensy was flashed with main acebc17 under Ricky's approval; WQ-083's `lookahead-fallback-ramp` PASSed, bit3 clear at 5.041 s = the third 22-byte packet, largest current step after the clear 0.0377 A, no fault; in campaign `hil_report_20261202_072837_fw39r2` `ff_path_clean` PASSed on all 27 Run legs with a 22-byte stream. Still open: the bench `fw39-bench` check (`ff_bits` without bit0 on a 22-byte step after a 33-byte step) · **Updated:** 2026-12-02 by orchestration session (bench half: the fw39-bench plan of 2026-12-02 meets the owner line; every 22-byte step after a 33-byte step read ff_bits 31 > 23 > 22, the clear at the third packet in Idle and bit0 off from Run entry; step 10 clear +40.7 ms, a_ref 0 to the zero cutoff; FF-off image 12 > 4. `logs/plan_fw39-bench_20261202_134354/PLAN_FINDINGS.md`. The D-149 hold on a running ramp is covered by HIL WQ-083 only. Ready to archive once D-149 is ratified)
- **Depends on:** — (WQ-071 archived) · **Blocks:** —

**Context.** In fw v39 a Pi link that has sent one valid 33-byte look-ahead packet keeps FFL-18 selected
(`driveFfLa_laSeen`, set latched at `teensy_controller/teensy_controller.ino:8771`) until a State-2/3 Pi-watchdog timeout
(`checkPiWatchdog()`, near 8616). If the Pi falls back to 22-byte packets mid-run, every frame takes the FINDING A hold
rule (comment block near 14541): on a ramp a_ref alternates between about a_max and 0 at 50 Hz, an inertial feedforward
swing of up to about 9 A. On the HIL rig the same mechanism railed the motor at 12 A at each frame edge and latched OC_FC
on `ems-y-b30-v3` (`HIL Results/hil_report_20261130_225210`; WQ-062 Fw39 HIL Campaign, WQ-071 HIL Warm Reset Look-Ahead).
D-146 Look-Ahead Fallback Latch rules how the vehicle firmware leaves that state.

Bench evidence (fw39-bench plan, 2026-12-01, `logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` sections 1.2, 1.4, 1.5): the latch was set by the
first 33-byte step (RL0231 `ff_bits` 22 -> 30 -> 31) and stayed set through every 20 s Idle rest, because
`checkPiWatchdog()` returns early outside States 2/3 (`teensy_controller.ino:8785`). Every later 22-byte step logged
`ff_bits` 31 and ran the hold rule: the in-build A/B control (RL0233), the 22-byte step (RL0236) and all three live EMS
runs (RL0239-RL0241). On 0.5-0.7 m/s^2 ramps the motor command swung between +12 A and -7.1 A at 50 Hz and the speed
fell by up to 0.31 m/s while the setpoint rose (RL0233, 2.2 -> 2.7 m/s ramp: 2.196 -> 1.881 m/s); the live FTP-75 runs
show the same at 20 Hz (845 episodes at +12 A, acceleration RMS speed error 0.43 m/s against 0.017 m/s with
look-ahead). The operator saw the vibration on these runs. D-146's 3-packet clear also clears the latch in Idle, because
the bench sends 22-byte frames there.

**Scope.**
- Count consecutive 22-byte packets that each start a new setpoint frame (the frame rule of `processPiCommandPacket()`)
  with no valid 33-byte packet between them; at 3, clear `driveFfLa_laSeen`. A valid 33-byte packet resets the count and
  re-earns the latch. The D-551 mixed stream (22-byte packets between 33-byte frames) must never reach 3.
- From the clear until the drive loop next resets (`resetDriveControlState()` callers and the zero cutoff in
  `motorControl()`, near 14590), the FFL-18 path holds a_ref at 0 (no inertial feedforward). Work out with
  `docs/drive_ff_prototype.md` sections 8-10 which FFL-18 quantity to hold so the reference stays continuous, and record
  the choice. At that reset the existing path rule adopts `driveFfPathSelected()` (now false) and the fw v38 law runs.
- Update the FFL-18 path-selection comment block (near 14525-14569): an FFL-18 -> FEEDBACK change becomes reachable with
  the loop running, and is deferred to the next reset as described above.
- Host tests: (1) a 33-byte ramp, then three frame-starting 22-byte packets, gives `driveFfLa_laSeen` false, a_ref 0 on
  every following drive tick, no command step above the fw v38 law's own response, and the fw v38 law after the next zero
  cutoff; (2) a D-551 mixed stream never clears the latch; (3) a 33-byte packet after the clear re-enables FFL-18 at the
  next reset; (4) two frame-starting 22-byte packets followed by a 33-byte packet keep the latch; (5) a 33-byte run,
  then Idle with a 22-byte stream, then a Run request on 22-byte packets, runs the fw v38 law from Run entry
  (`ff_path_ffl18` 0).
- Revision block in the ledger row of the build that carries it (`docs/firmware-versions.md`) and the `.ino` changelog;
  do not change `FW_VERSION` unless the orchestrator says so.
- Out of scope: the HIL warm reset (WQ-071 HIL Warm Reset Look-Ahead); the Pi bridge; the telemetry and command
  layouts (unchanged).

**Acceptance.** All four firmware targets pass with the new tests; Teensy 4.1 compiles with 0 warnings in both
configurations; the 22-byte-only and 33-byte-only streams of the existing tests are bit-identical. Owner-verifiable: a HIL
leg that drops to 22-byte packets mid-ramp (a new `lookahead-fallback` variant) shows no OC fault and no a_ref swing; a
bench plan with a 22-byte step after a 33-byte step on one boot logs `ff_bits` without bit0 on the 22-byte step.

**Verification.** Test counts, compile sizes; the HIL leg's `ff_bits` and motor-current trace.

---

### WQ-076 Laptop Pi Emulator — Let the bench laptop stand in for the Pi with fixed profiles, one launcher and the exact Pi wire behaviour

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** L · **Track:** tooling · **Env:** any (build), owner-machine (laptop validation)
- **Added:** 2026-12-01 by orchestration session (Ricky, side chat 2026-12-01: "We should set up capability to allow my laptop to emulate the Pi as exactly as possible ... take into account my workflow on the laptop, how I will set it up and trigger actions. Make it as easy as possible for me"; then "Let's build the fixed profiles first so I can start testing, and then once I have the executables start developing the live EMS and ROS 2 functionality immediately. The laptop has Python, but I'm not sure what version." Relayed to the orchestration session as items A and B; A starts as soon as the round allows.) · **Updated:** 2026-12-01 by orchestration session (agent-verifiable half landed: e606dcf + review fixes d75517c, merged in the WQ-076 merge on main; tools/pi_command.py shared encoder, tools/pi_emulator/, docs/LAPTOP_PI_EMULATOR.md; independent Opus review, all findings fixed; emulator tests 47 + exe tests 3, Python 3.8.20 48 passed; stdlib 2915, numpy 3675 + 1 known wall-clock flake; exe self-test PASS with no Python on PATH; real window close sends SAFE in 55 ms; bench compile HIL_SIM 0 / USE_ETHERNET 1 / BENCH_TEST 1 0 warnings. Build: `tools/pi_emulator/dist/PiEmulator_1.0.0.zip` (gitignored; rebuild with `tools/pi_emulator/build_exe.ps1 -Python .venv_benchlog\Scripts\python.exe`). Owner still runs: laptop_setup.ps1 as administrator (PASS on every step), one bench Run in State 2 with ff_bits bit0, the packet-rate check, the space-bar stop, and `PiEmulator.exe correlate --card <card>`; the bench image needs WQ-078's [BUILD] line, so flash current main in the bench configuration)
- **Depends on:** — · **Blocks:** WQ-077

**Context.** fw v39 runs FFL-18 only on a Pi link that has sent a valid 33-byte look-ahead packet, and never in State 98
(`driveFfPathSelected()`, `teensy_controller/teensy_controller.ino:14744`; `docs/drive_ff_prototype.md` sections 10.4-10.5).
Run (State 2) is entered only by a Pi command. Without the Pi the bench cannot reach Run or FFL-18, so WQ-064 Feedforward
Bench Verification and the Run half of WQ-049 Loop Period Measurement cannot run. The only 33-byte sender is `PiCommander`
in `tools/hil_plant_sim.py` (class at line 3681; 20 ms grid since WQ-066 and WQ-070). The Teensy sends telemetry v4 (58 B)
to a fixed 192.168.1.100:5000 (`pi_ip`, `pi_port`, `.ino:4947-4948`), listens on 192.168.1.50:5001 (`local_port` 4949,
`Ethernet.begin()` near 8025), and has a 500 ms Pi watchdog (`PI_TIMEOUT_MS`, `.ino:5450`). The 33-byte layout is PLAN.md
section 6b-WQ-052 (line 604). Ricky's bench laptop runs Windows, flashes the bench Teensy with the Arduino IDE, has MSYS2
g++, and has Python of an unknown version.

**Scope.**
- Wire behaviour, emulated exactly:
  - send the 22-byte and 33-byte command packets and receive telemetry v4;
  - reuse the HIL encoder: factor `PiCommander` into a shared module that `hil_plant_sim.py` and the emulator both import,
    never a second copy; a test pins byte-identity for the same profile;
  - match the deployed Pi bridge's 20 ms send cadence, its `mode_cmd` sequence for Idle -> Run -> Finish -> stop, and its
    safety reactions: S-11 (SAFE on any `fault_flags` bit, latched-only since D-142) and the telemetry-loss reaction;
  - read those behaviours from `references/FCHEV_Signal_Table_2026-11-30B.xlsx` and the Pi packages under
    `references/EMS/` (`Pi_2026-11-03/`, and `Pi_2026-11-05/` for the newest bridge node; read-only, D-102); the signal
    table wins where the two disagree (D-140); mark anything unpinned `TODO(verify: Pi bridge)`;
  - send a valid 33-byte frame before the Run request (WQ-008).
- Fixed profiles only:
  - the drive cycles in `references/drive_cycles/` and the HIL leg profiles, with a share-setpoint profile and
    `charge_goal` 0;
  - look-ahead on or off;
  - the WQ-064 variants: `drop_every` N, delayed frames, and the 22-byte 2.0 -> 1.2 m/s step;
  - the share command clamped inside (0.15, 0.85) unless an explicit bench override is passed (fw v30 operating rule).
- Packaging (the laptop's Python version is unknown):
  - primary: a self-contained Windows executable built with PyInstaller (precedent: `tools/benchlog_analysis/build_exe.ps1`);
  - fallback: the same code runs as a stdlib-only script on Python 3.8 or newer, tested on 3.8 and on the current version;
  - the executable and the setup script go in one folder that Ricky copies to the laptop, or a release zip.
- One-time laptop setup: one script, run once as administrator, that sets the Ethernet adapter to the static address
  192.168.1.100/24, adds a Windows Firewall rule for UDP 5000 inbound, reports the laptop's Python version if present,
  self-tests the executable, and prints PASS or FAIL for each step. A one-page STE checklist in
  `docs/LAPTOP_PI_EMULATOR.md`, including "Connect the Ethernet cable before you power the board" (a `USE_ETHERNET 1` build
  hangs at `Ethernet.begin()` with no link).
- Per-session workflow:
  - one desktop launcher opens a preflight screen that checks the Ethernet link, telemetry arriving at 50 Hz, the firmware
    version and build flags from the Teensy USB banner (so a wrong flash shows before any run), and V_batt against a 7.6 V
    stop margin (the pack does not charge on this bench);
  - pick a run from a numbered menu (cycle, look-ahead mode, share profile), then press one key to start;
  - the space bar or Esc stops the run at any time: it sends the stop command and `v_sp` 0; exit always leaves the board in
    Idle at 0 A;
  - a live line shows speed, motor current, share, state, faults, and the packet rate against 20 +/- 0.2 ms (FF section
    7.3.3).
- Logging and correlation:
  - each run writes one folder: the sent command stream, the received telemetry, and a sidecar with the run tag, profile,
    firmware banner and laptop clock;
  - with the Teensy USB port connected, the emulator arms the Run log (`L` in Idle) and records the `RLnnnn.BLG` name, so the
    folder and the card file correlate both ways (as `tools/hil_sd_log.py` does);
  - an option sends the WQ-074 `#` key during the run and records its rate lines.
- Out of scope: live EMS and ROS 2 (WQ-077 Laptop Live EMS); firmware changes (the bench `USE_ETHERNET 1` build is a flags
  commit per the flags-as-flashed rule); Pi-side software.

**Acceptance.**
- Agent-verifiable: byte-identity of the emulator stream against `PiCommander` on three profiles, plus the checksum and
  length; run-entry ordering (a 33-byte frame before the Run request); stop on Esc, on exit and on a latched
  `fault_flags`; a loopback run against a fake Teensy on localhost; the fallback script passes its tests on Python 3.8; the
  executable runs its self-test on a Windows account with no Python; the `HIL_SIM 0` + `USE_ETHERNET 1` + `BENCH_TEST 1`
  Teensy compile has 0 warnings; the existing HIL tools suites still pass with the shared module.
- Owner-verifiable: the setup script reports PASS on every step on the laptop; one bench Run reaches State 2 with `ff_bits`
  bit0 set, passes the packet-rate check, and stops on the space bar; the run folder and its BLG correlate.

**Verification.** Test counts, the self-test output, the build and zip paths; then the owner's first run folder and BLG name.

---

### WQ-077 Laptop Live EMS — Run the Pi's EMS and ROS 2 nodes live on the bench laptop

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** L · **Track:** tooling · **Env:** any (build), owner-machine (laptop validation)
- **Added:** 2026-12-01 by orchestration session (Ricky, side chat 2026-12-01: "We should set up capability to allow my laptop to emulate the Pi as exactly as possible ... take into account my workflow on the laptop, how I will set it up and trigger actions. Make it as easy as possible for me"; then "Let's build the fixed profiles first so I can start testing, and then once I have the executables start developing the live EMS and ROS 2 functionality immediately. The laptop has Python, but I'm not sure what version." B starts as soon as WQ-076's executable is archived, without a separate go-ahead.) · **Updated:** 2026-12-01 by orchestration session (agent-verifiable half landed: eb2be7f, review fixes 68c7b90, release 38377b9, merged in 9e01cf6; D-148 Laptop Live EMS Route (Claude proposed): the Pi's own node files run unmodified under tools/pi_emulator/rosshim.py behind the WQ-076 sender and stop path; independent Opus review, all findings fixed (hung bridge or EMS now stops the run with SAFE within 0.3-0.6 s); tests 75 (miniforge), 72 + 3 skipped (.venv_hil), Python 3.8 23 + 3 skipped, stdlib 2942; release `tools/pi_emulator/release/PiEmulator_1.1.0.zip` (49.9 MB, includes live:sdp), self-test PASS. Owner still runs: one bench Run under live:simple (or sweep / sdp), stopped cleanly, with its run folder (rosbag, ros_nodes.log, sidecar.json) and RLnnnn.BLG correlated by `PiEmulator.exe correlate --card <card>`) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (owner-verifiable run done in plan `fw39-bench` steps 11-13: live simple, sweep and SDP each ran, stopped cleanly 2->3->1 with no fault, BLG and bag correlated by `start_millis` (bench RL headers carry no run tag); `logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` section 1.5. The first simple attempt died on the drive-cycle node's 2-tuple return (WQ-013, WQ-081 Emulator Node Clock). The live runs ran the FFL-18 hold rule, not the fw v38 law (WQ-073); at SoC ~0.78 the 0.16 share clamp made simple and SDP the same experiment)
- **Depends on:** WQ-076 · **Blocks:** —

**Context.** WQ-076 Laptop Pi Emulator replaces the Pi's wire behaviour with fixed profiles. The deployed Pi also runs ROS 2
nodes: the bridge with EKF SoC (2026-10-31A), the EMS strategies, and rosbag recording (`references/EMS/Pi_2026-11-03/`,
newest bridge node in `references/EMS/Pi_2026-11-05/`; bags in `logs/rosbags/`). Ricky wants the laptop to run these live,
so bench sessions exercise the real EMS loop without the Pi.

**Scope.**
- Choose the route first and record it as a `Claude (proposed)` decision row (number from `wq.py next`). Candidates: ROS 2
  on Windows (native or WSL2); a Docker image of the Pi package; a ROS-free port of the bridge and the EMS nodes onto
  WQ-076's wire layer. Criteria: fidelity to the Pi software (same node code where possible), how easy it is for Ricky to
  set up and launch, and whether rosbag-compatible logs are possible so `tools/rosbag_analysis/` reads laptop runs
  unchanged.
- Run the Pi package from `references/EMS/` (a working copy; the reference copy stays untouched, D-102) against the bench
  Teensy, through WQ-076's network setup, launcher, preflight, stop path and correlation.
- Add the live EMS strategies as menu entries beside WQ-076's fixed profiles.
- Out of scope: changes to the Pi's own software; firmware changes.

**Acceptance.**
- Agent-verifiable: the chosen route runs the bridge and one EMS strategy against the WQ-076 fake Teensy; the logs open in
  `tools/rosbag_analysis/`.
- Owner-verifiable: one bench Run on the laptop under a live EMS strategy, stopped cleanly, with its log and BLG correlated.

**Verification.** The route decision row, the test counts, and the owner's first live-EMS run folder.

---

### WQ-064 Feedforward Bench Verification — Flash fw v39 and run the FF section 6.6 bench checks

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** bench · **Env:** bench
- **Added:** 2026-11-30 by orchestration session (round-20261130-2, WQ-008 Drive Feedforward Firmware follow-up) · **Updated:** 2026-11-30 by orchestration session (depends on WQ-068 Feedforward Measurement Logging, D-145) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (first bench run, plan `fw39-bench`, `logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` sections 1.2-1.4. Passed: D-623 on the ripple, exact-tick and la-fallback steps (max 0.42 frame, 0 hold ticks); 8 hold ticks for 1365 lost frames on drop_every 10 (model 14 for 1364); launch pulses 28.0-28.8 mA (model 27.0 / 25.4). Failed or not testable: the D-623 phase bound on both FTP-75 replays only after Run-log loop stalls (max 1.04 frame; WQ-080 Run Log Preallocation, Q-33 Bench Phase Criterion Scope); the ramp error -6.8 mm/s (yardstick, Q-33); the step-29 fall-back law and the in-build A/B, because the look-ahead latch survived Idle and the 22-byte steps ran the hold rule (WQ-073, WQ-082 Bench Plan Validity); every FF-off comparison (plan `fw39-ffoff` not run). Still to run: `fw39-ffoff`; the 22-byte steps on a fresh boot or after WQ-073; the FTP-75 replays after WQ-080)
- **Depends on:** — (WQ-068 archived) · **Blocks:** —

**Context.** WQ-008 Drive Feedforward Firmware shipped FFL-18 as fw v39 (PENDING FLASH); its owner-verifiable half moves
here. FFL-18 runs only on a Pi link that has sent a valid 33-byte look-ahead frame (`driveFfLa_laSeen`) and outside State
98; otherwise the fw v38 law runs (`docs/drive_ff_prototype.md` section 10). Thesis
`modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` section 6.6 steps 10-32 and section 7.3.3 are the procedure; the bench
criteria use BLG v10 logs (WQ-005 BLG Version 10, which logs `driveFf_x - driveFf_xInc`, the position the B-spline read,
and `driveFf_phErr`).

**Scope.**
- The Pi bridge sends the 33-byte look-ahead stream per the newest signal-table revision (D-140 Signal Table Pi
  Hand-Off); run the FF section 7.3.3 packet-rate check (20 +/- 0.2 ms frames). The sender sends a valid 33-byte frame
  before the packet that requests Run, or starts the cycle at standstill; otherwise the run stays on the fw v38 law.
- Flash fw v39 (with WQ-005 and WQ-063 merged) on the vehicle Teensy in the bench configuration.
- Run FF section 6.6 steps 10-32: the 50 Hz cycle with look-ahead (phase error within +/- 0.5 frame at every new frame,
  `driveFf_x` below the hold), the `USE_DRIVE_FEEDFORWARD 0` build (it logs fw 1039), the `drop_every` 10 replay, and the
  22-byte 2.0 to 1.2 m/s step (on fw v39 a 22-byte-only link runs the fw v38 law: record that this step tests the
  fallback law, not the hold rule).
- Record the results in `docs/drive_ff_prototype.md` and send them to the thesis modeling session.
- Out of scope: firmware changes.

**Acceptance.** Owner-verifiable: the packet-rate check passes; the D-623 phase criterion and the ticks-at-hold criterion
hold; the ripple and ramp criteria of section 6.6 are recorded against the FF-off build.

**Verification.** The `benchlog-agent-analysis` skill on the BLG v10 logs; cite the log names.

---

### WQ-079 Bench Test Plans — Run a whole bench test plan from the laptop emulator, one step after another

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-12-01 by orchestration session (Ricky: "include in my laptop Pi emulator interface a way to run an entire test plan sequentially, collecting rosbags and SD cards for each component of the plan. Determine what the set of tests should be, and then add it as queue-able from my laptop interface") · **Updated:** 2026-12-01 by orchestration session (agent-verifiable half landed: d8bb749, review fixes 0e8fde1, merged in ff1aab2; independent Opus review, no HIGH, M1/M2 and L1-L8 fixed (a step refuses without the USB console; `--force` overrides only the build check; a step whose Run log did not open or an Idle-rates step without two `#` lines ends stopped); tests miniforge 91 passed + 2 skipped, .venv_hil 70 + 5 skipped and plan 18, Python 3.8 plan 18 and self-test PASS; release `tools/pi_emulator/release/PiEmulator_1.2.0.zip` (52.4 MB, live:sdp and the plans bundled), exe self-test PASS. Owner still runs: `fw39-bench` from the `[T]` menu on the bench laptop, then `PiEmulator.exe plan-collect --card <card>`, and confirms each RLnnnn.BLG lands in its step folder (next to the rosbag for steps 11-13)) · **Updated:** 2026-12-01 by fw39-bench plan analysis session (owner-verifiable run done: `logs/plan_fw39-bench_20261201_203437`, 13 steps complete, each RLnnnn.BLG in its step folder and next to its rosbag on steps 11-13, records and dropped counts match the USB close lines; the aborted first attempt's RL0238 stays on the card by design. Analysis skill `pi-emulator-plan-analysis`. Follow-ups: WQ-082 Bench Plan Validity, WQ-081 Emulator Node Clock)
- **Depends on:** — (WQ-076 and WQ-077 agent halves are merged) · **Blocks:** —

**Context.** The laptop Pi emulator (`tools/pi_emulator/`, WQ-076 Laptop Pi Emulator, WQ-077 Laptop Live EMS, D-148
Laptop Live EMS Route) runs one profile or one live EMS run at a time from its menu (`app.py` `menu()`,
`live_menu()`); each run writes one run folder (`runner.py` `RunFolder`: `commands.csv`, `telemetry.csv`, `usb.log`,
`sidecar.json`; a live run adds its rosbag folder), arms one Run log with the State-1 `L` key (`RunSession._arm_run_log()`,
`RLnnnn.BLG` on the Teensy card), can send the WQ-074 `#` rate key every N s (`rate_every_s`), and appends one row to
`runs/index.csv`. `correlate.py` joins run folders to the card's BLG files by name and header `start_millis`. Ricky is
about to run the fw v39 bench session that the open owner items need (WQ-076 / WQ-077 owner halves, WQ-049 Loop Period
Measurement, WQ-064 Feedforward Bench Verification) and wants to queue the whole session once and let it run step by
step, with each step's rosbag and Run log kept with that step.

**Scope.**
- **Plan definitions** in a new data file `tools/pi_emulator/data/test_plans.json` (bundled into the exe like
  `hil_profiles.json`; `build_exe.ps1` and the PyInstaller spec must include it). A plan has an id, a title, the
  required build (`[BUILD]` fields, for example `use_drive_feedforward`), a rest gap between steps, and ordered steps.
  A step has an id, a purpose line naming the queue item it serves, a kind (`profile`, `live`, `idle-rates`) and the
  options of that kind (look-ahead, share spec, variant faults, Run log on/off, `rate_every`; for live: EMS, cycle,
  EMS params, duration; for idle-rates: dwell seconds, Run log on/off). Validate the file at load with clear errors
  naming the plan and step; a step that names an unknown profile or cycle is refused at load, not mid-plan.
- **Ship two plans** (the set Ricky asked for; order is shortest-risk first, live EMS last):
  - `fw39-bench` (requires fw 39, `USE_DRIVE_FEEDFORWARD=1`, `BENCH_TEST=1`), steps:
    1. `idle-rates-nolog`: Idle 30 s, no Run log, `#` at start and end (WQ-049, logging off in Idle).
    2. `idle-rates-log`: Idle 30 s with the Run log armed (`L`), `#` at start and end, then close (WQ-049, logging
       on in Idle).
    3. `exact-tick-log`: `hil:exact-tick`, look-ahead on, Run log on, `#` every 5 s (WQ-076 shakedown with FFL-18
       ff_bits bit0, FF 7.3.3 packet rate, WQ-049 Run rates with logging on).
    4. `exact-tick-nolog`: the same with the Run log off (WQ-049 Run rates with logging off).
    5. `ripple-ff`: `hil:drive-ripple-meas-ff`, look-ahead on, `#` every 5 s (WQ-064 ripple and ramp, FFL-18).
    6. `ripple-fb`: the same with look-ahead off (the fw v38 law on the same build: in-build A/B).
    7. `ftp75-ff`: `cycle:FTP75_smoothed_50Hz_3.5mps`, look-ahead on (WQ-064 phase criterion D-623, ticks at hold).
    8. `ftp75-drop10`: the same with `drop_every` 10 (WQ-064, FF 6.6 steps 24-27).
    9. `step-22`: `step:2p0-1p2` (WQ-064 step 29, the 22-byte fallback law).
    10. `la-fallback`: `hil:lookahead-fallback` (FFL-18 fall-back under drop / late / 22-byte faults).
    11. `live-simple-ftp75`: `live simple` on `FTP75_smoothed_50Hz_3.5mps`, rosbag on (WQ-077).
    12. `live-sweep`: `live sweep`, staircase, `period_s` 20.0, `v_hold` 1.0, 120 s, rosbag on (WQ-077).
    13. `live-sdp-ftp75`: `live sdp` on `FTP75_smoothed_50Hz_3.5mps`, rosbag on (WQ-077; needs SOC above 0.30).
  - `fw39-ffoff` (requires `USE_DRIVE_FEEDFORWARD=0`, fw 1039; run after flashing the FF-off build): `ripple-ffoff`
    (`hil:drive-ripple-meas-ff`, look-ahead on), `ftp75-ffoff` (FTP-75 smoothed, look-ahead on), `step-22-ffoff`
    (WQ-064: "the ripple and ramp criteria of section 6.6 are recorded against the FF-off build").
  - Every plan step uses the existing profiles, live entries and safety path unchanged; nothing new reaches the wire.
- **Plan runner** (new module, for example `tools/pi_emulator/plan.py`): runs the selected steps in order through the
  existing `do_run()` / `start_live()` path (or their session classes) so every step keeps the preflight, the Idle
  check, the SAFE stop path, S-11 / S-02 / V_batt stops, the share clamp and `charge_goal` 0. Before the first step it
  checks the `[BUILD]` line against the plan's required build and refuses a mismatch (with `--force` as the only
  override, as for preflight).
  - **Plan folder** `runs\plan_<plan id>_<stamp>\` holds one run folder per step, named with the step number and id
    (for example `03_exact-tick-log_<stamp>`), and `plan.json`: plan id, steps selected, and per step its status
    (`pending`, `done`, `stopped`, `refused`, `skipped`), end reason, run folder, `RLnnnn.BLG` name and Teensy ms at
    log open, rosbag path, packet-rate verdict, and the `#` rate lines. Write `plan.json` atomically after every step
    (temp + `os.replace`), so a crash or a closed window keeps the plan's record.
  - **Between steps:** wait for the board to report Idle, then the rest gap with a countdown on the live line; the
    space bar or Esc during the gap pauses the plan.
  - **When a step does not complete** (any end reason other than `complete`: an operator stop, S-11 fault, telemetry
    loss, V_batt stop, refusal): stop advancing and ask `[R] retry  [S] skip  [A] abort plan`. Say when the board is
    in State 99 that it needs a reboot and the State-98 `G` bring-up before a retry. A retry runs the preflight again.
  - **Resume:** a plan that stopped (abort, crash, closed window) can be resumed from its first step that is not
    `done` or `skipped`, from the menu (offer the newest incomplete plan) and from the command line.
  - **Idle-rates step:** in Idle, optionally arm the Run log, send `#`, dwell N s while showing the live line, send `#`,
    close the Run log, record the rate lines in the run folder and `plan.json`. It sends the Pi's Idle frames on the
    50 Hz grid as the rest of the emulator does, and it never requests Run.
- **Collect** (`PiEmulator.exe plan-collect --card <card folder> [--plan <plan folder>]`, default the newest plan):
  match each step's Run log on the card with `correlate.py`'s matching (name plus `start_millis` window), copy the
  matched `RLnnnn.BLG` into that step's run folder (never move or delete card files), and write `summary.txt` and
  `summary.csv` in the plan folder: step, purpose, end reason, BLG name (or "no Run log" / "not found on card"),
  rosbag folder, packet-rate verdict, and the first and last `#` rate line. Print BLG files on the card that match no
  step.
- **Launcher and command line:** a `[T] test plans` key in the menu prompt: list the plans with their steps, purposes
  and estimated duration (sum of step durations plus gaps); let the operator toggle steps on or off by number and set
  the first step; show the plan summary; start with S. Command line: `PiEmulator.exe plan list`,
  `PiEmulator.exe plan run <id> [--steps 1,3-5] [--yes]`, `PiEmulator.exe plan resume [<plan folder>]`.
- Bump `tools/pi_emulator/__init__.py` `__version__` to `1.2.0`. Extend `selftest.py` with a short loopback plan
  against `fake_teensy.py` (extend the fake for anything the idle-rates step needs, modelling fw v39 behaviour only).
- **Docs:** add a section "Test plans" to `docs/LAPTOP_PI_EMULATOR.md` (STE procedure style, as sections 3 and 7):
  the plans and their steps, the before-plan steps (battery charged, SOC above 0.30 for the SDP step), the operator
  actions on a failed step, the resume, and the card collection. Update its section 6 reference rows if needed.
- Out of scope: firmware and `test/` (no `.ino` change); `tools/pi_command.py` behaviour; `references/EMS/` (D-102)
  and the node copies in `tools/pi_ros_nodes/`; any change to how a single run behaves; the release zip (the
  orchestrator builds and commits it); the analysis of the logs (WQ-049, WQ-064 agent halves).

**Acceptance.**
- `PiEmulator.exe plan list` (script form) lists `fw39-bench` (13 steps) and `fw39-ffoff` (3 steps) with estimated
  durations; a malformed `test_plans.json` fails at load naming the plan and step.
- A loopback plan run against `fake_teensy.py` in the tests completes every step, writes one run folder per step and
  a `plan.json` whose statuses, BLG names and rate lines match the run folders' sidecars.
- A step that ends `stopped` (fault injected in the fake) pauses the plan; retry, skip and abort each produce the
  `plan.json` states they promise; resume starts at the first step not `done` or `skipped`.
- A `[BUILD]` mismatch (FF-off fake against `fw39-bench`) refuses the plan before the first frame.
- `plan-collect` against a temporary card folder with synthetic BLG headers copies each matched BLG into its step
  folder, leaves the card unchanged, and writes `summary.txt` / `summary.csv`; an unmatched card file is reported.
- Single-run behaviour is unchanged: the existing emulator and live tests pass unchanged.
- `self-test` passes, including the loopback plan.
- *Owner-verifiable:* on the bench laptop, `fw39-bench` runs from the `[T]` menu, and `plan-collect` puts each
  `RLnnnn.BLG` next to its step's run folder (and rosbag for live steps).

**Verification.** Run `tools/test_pi_emulator.py` and `tools/test_pi_live.py` with `.venv_hil` and with miniforge
(counts verbatim), the new plan tests, and `python -m tools.pi_emulator self-test`. Record the counts, the plan list
output, and the loopback `plan.json` in the completion entry.

---

### WQ-080 Run Log Preallocation — Stop Run-log file growth from stalling the loop past the 32 MiB preallocation

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any (build and tests), bench (verification)
- **Added:** 2026-12-01 by fw39-bench plan analysis session · **Updated:** 2026-12-01 by orchestration session, round-20261201-2 (agent-verifiable half landed, PENDING FLASH, fw v39 revision: 7531155 + review fixes b883f33, merged in 77d3856; decoder close reason 9 f7c8ed5; HIL error name in the round close commit. Opus implementer; Opus safety lens and Sonnet correctness lens, no HIGH; accepted fixes: 64 MiB for Run and 'K 1' logs only, 32 MiB kept for the State-98 profile logs (the 'R' start opens with a live motor command); busy-gated finish after Run exit; 'L' acknowledges a cap instead of arming a stray log; a fault replaces close reason 9; `rlog_err` 5 RUNLOG_ERR_FULL plus a 'K' note and a Run-entry warning when the cap came in Idle. D-150 Log Preallocation End (Claude (proposed)). A failed preAllocate() now refuses the log: use a freshly formatted card. Test counts as in WQ-073's Updated line. Owner still runs: after the bench flash, a logged FTP-75 replay (about 345 s, `fw39-bench` step `ftp75-ff`): `loop_period_max_us` below 1 ms after the first second of Run and a mean drive tick of 2000 us +- 0.05 us; read the 64 MiB open time from the 'K' `openMs` (still `TODO(measure)`) · **Updated:** 2026-12-02 by orchestration session, round-20261202-1 (HIL evidence: campaign `hil_report_20261202_072837_fw39r2` with `--sd-log on` opened 41 HL logs, 64 MiB reservation open 53-99 ms, longest 345417 records on `ems-ftp75-sdp` below the 390166 cap, `rlog_err` 0, 0 dropped. Still open: the bench `ftp75-ff` step's loop_period_max_us and drive tick at 854 records/s, and the bench card's openMs) · **Updated:** 2026-12-02 by orchestration session (bench half: RL0247 / RL0258 / RL0260 / RL0262, about 345 s each, max pass 817-862 us after 228 s and mean tick 1999.997-1999.998 us, so the owner line PASSes there; RL0246 fails it only through the pollAg105 I2C stall, now WQ-085 Ag105 Poll Stall; Idle log open 81 -> 111 ms mean; prealloc_full untested on the bench (needs a Run over 457 s))
- **Depends on:** — · **Blocks:** —

**Context.** On the fw39-bench plan of 2026-12-01 (`logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` sections
1.1 and 1.3; `docs/loop_period_measurement.md` section 3.4) every Run log longer than 228 s shows single loop passes of
4-43 ms: RL0234 at 228.48 s (4.4 ms), 257.13 s (21.4 ms), 285.99 s (12.0 ms), 314.86 s (9.1 ms), 343.38 s (15.8 ms);
RL0239 up to 42.1 ms. They start at the file offset of `LOG_PREALLOC_BYTES` (32 MiB,
`teensy_controller/teensy_controller.ino:6517`) and recur at every further 4 MiB, at the same offsets in RL0234 and
RL0235. The Run log writes 172 B per record at ~854 records/s (one record every second loop pass), so the
preallocation lasts 228 s; the comment at `:6517` assumes one record per 1136 us and gives ~3.7 min. Each stall blocks
`detectFaults()`, drops ~10 drive ticks (the deadline grid re-anchors) and drives the FFL-18 phase error to 1.04 frame,
which alone fails the D-623 bound on the FTP-75 replays (WQ-064). A logged FTP-75 run (343-346 s) needs about 51 MB.
The open path already preallocates (`logFile.preAllocate(LOG_PREALLOC_BYTES)`, `:7291`) and truncates on close
(`:7371`).

**Scope.**
- Size the preallocation so that the longest planned Run log (FTP-75 plus lead-in and finish, about 350 s; state the
  figure used) never extends the file: for example 64 MiB (about 7.6 min at 172 B x 854/s). Measure or bound the
  extra open time (the Idle open is 32-79 ms today with 32 MiB; `TODO(measure)` at `:7287`) and keep it in Idle.
- Decide what happens when a Run log still reaches the end of its preallocation (a Run longer than the bound):
  stop logging with a recorded close reason, or keep extending; choose the option that never stalls the loop in
  State 2, and record the choice in a `Claude (proposed)` D- row (number from `scripts/wq.py next`).
- Correct the record-rate comments (`:6517` and the block near `:4176`): the loop runs at 565-600 us per pass and the
  Run log samples every second pass (`docs/loop_period_measurement.md` section 3.2).
- Apply the same rule to the State-98 bench logs that share the open path, or state why they need none.
- Host tests with the SD mock: a log that reaches the preallocation end takes the chosen path, and no write call in
  State 2 extends the file.
- Revision block in the ledger row of the build that carries it (`docs/firmware-versions.md`) and the `.ino`
  changelog; do not change `FW_VERSION` unless the orchestrator says so.
- Out of scope: the BLG layout (unchanged); the logging rate; WQ-073 Look-Ahead Fallback Unlatch.

**Acceptance.**
- Agent-verifiable: all four firmware targets pass with the new tests; Teensy 4.1 compiles with 0 warnings in the bench
  and HIL configurations; the comments state the measured record rate.
- Owner-verifiable: a bench Run log of an FTP-75 replay (about 345 s) shows `loop_period_max_us` below 1 ms after the
  first second of Run and a mean drive tick of 2000 us +- 0.05 us.

**Verification.** Test counts, compile sizes; the bench log's `loop_period_max_us` maximum in Run and its drive-tick
mean (`tools/benchlog_analysis/scout_batch.py`, then the `pi-emulator-plan-analysis` skill).

---

### WQ-085 Ag105 Poll Stall — Stop pollAg105() from stalling the loop 51 ms on an I2C timeout

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any (build, tests), owner-machine (bench check)
- **Added:** 2026-12-02 by orchestration session, from the fw39-bench plan analysis of 2026-12-02 (commit ab7875d) · **Updated:** 2026-12-02 by orchestration session (Ag105 was absent during the runs; mechanism reread as an open-bus Wire timeout; FR-07 engine named as the permanent fix in WQ-043) · **Updated:** 2026-12-03 by orchestration session, round-20261203-1 (agent-verifiable half landed as a fw v39 revision, PENDING FLASH: 9c4a4aa, merged in be2e1bf; Sonnet review, LOW only. The Teensy 4 Wire library has no timeout setter (one call can block about 67 ms), so `pollAg105()` issues no Wire transaction while `chargerHasPower()` is false and skips the 0x06 read after a failed pointer write; the S dump gains `Ag105 I2C: wireFail= pollMax= slow(>=5000us)=`. Owner still runs: a `fw39-bench` plan on the new bench image showing no Run loop pass above 1 ms after the first second, and the S dump line)
- **Depends on:** — · **Blocks:** —

**Context.** The fw39-bench and fw39-ffoff plans of 2026-12-02 (`logs/plan_fw39-bench_20261202_134354/PLAN_FINDINGS.md`
sections 1.1-1.6, `PLAN_SUMMARY.md`) found single loop passes of 51.02-51.06 ms. Each starts 21.6 ms after the
previous telemetry stamp, and the telemetry interval around it is 72 ms with `pkt_counter` +1. There were 12 events in
2190 s of Run logs (RL0246 11, RL0244 1, none elsewhere). Each event blocks `detectFaults()` for 51 ms and loses about
25 drive ticks; on FFL-18 it resets the phase clock (|e| 2.2-2.5 frame) and gives a one-tick I_cmd doublet of up to
+6.15 A. No fault latched. It is also the only reason RL0246 fails the WQ-080 owner line (mean drive tick 2003.31 us).
Two analysis agents derived the mechanism independently (confidence medium-high): `loop()` calls `pollAg105()` on every
telemetry-gate pass (`teensy_controller/teensy_controller.ino:8322-8323`), and `pollAg105()` (`:18333`) issues the
0x06 read (`:18436-18439`, `Wire.endTransmission(false)` then `Wire.requestFrom(AG105_ADDR, 2)`) whether or not
`chargerHasPower()` is true. During these runs the Ag105 was REMOVED from the board and the BQ25798 charger was not yet
fitted (Ricky, relayed by the analysis session, f4c5edb): nothing answers at 0x30, and pins 18/19 see only the MB
RSDA/RSCL 10 kOhm pull-ups and the open Ag105 traces. A normal poll NACKs fast (the telemetry-slot passes carry about
200 us extra). The rare 51 ms passes are therefore not a device holding SCL: most likely the master saw the bus busy or
lost arbitration after a glitch on the open lines (noise pickup on the open stub is plausible, UNVERIFIED) and waited
out the Teensy 4 Wire timeout (about 50 ms). The defect is the blocking Wire call with a 50 ms timeout inside `loop()`,
whatever starts it. The BQ25798 sits on the same bus and pull-ups, so its permanent fix is the FR-07 non-blocking I2C
engine with a transaction cap (`docs/charger_bq25798_wiring_design_2026-11-05.md` r1-12), built in WQ-043 BQ25798
Charger Firmware; this item is the fw v39 interim. The firmware never calls a
Wire timeout setter (`Wire.begin()` at `:18561` only). `telemAvgOnSend()` is stamped after the poll (`:8326`), so the
WQ-055 telemetry tracking hides these stalls; only `loop_period_max_us` shows them.

**Scope.**
- Skip the I2C transaction in `pollAg105()` whenever the charger cannot answer: while `chargerHasPower()` is false (this already covers an absent charger on every bench state, since no charger power path opens). Keep the unpowered block's clears
  (`ag105Configured`, `ag105DataValid`, `I_charge`, `ag105MeasUnavailable`, `ag105MpptResetSession()`) unchanged.
- Bound the worst-case duration of every Ag105 Wire transaction on the polled path (`pollAg105()` and the lazy config
  writes it calls, `:17842`, `:17868`, `:17900`), either with the Teensy 4 Wire library's timeout control if it has
  one (cite the library source) or by a documented alternative. State the bound in a comment.
- Add a counter of Ag105 transactions that ended in a timeout or non-zero `endTransmission()` return, and the longest
  `pollAg105()` duration in us since boot; print both in the State-98 `S` dump. Do not change the telemetry or BLG
  layout (that would be a protocol or log-format bump; flag it in the report if it seems needed).
- The State-98 `J` path and the HIL_SIM branch at the top of `pollAg105()` keep their behaviour; say in the report if a
  change there is needed.
- Tests in `test/`: an unpowered charger issues no Wire transaction from `pollAg105()`; a powered, settled charger still
  polls 0x06 and still faults per the existing rules; the counter increments on a scripted NACK.
- Out of scope: the `J` bench tool, telemetry v5 (WQ-011 Telemetry Protocol V5), BLG v11 and the FR-07 non-blocking
  I2C engine (both WQ-043), the hardware question of what glitches the open bus.

**Acceptance.**
- Agent-verifiable: all four firmware test targets pass with the new tests; Teensy 4.1 compiles with 0 warnings in the
  bench and HIL configurations; a `self-review` of the diff is recorded.
- Owner-verifiable: a bench `fw39-bench` plan run on the new image shows no loop pass above 1 ms in Run after the first
  second (none of the 51 ms class), and the State-98 `S` dump's timeout counter.

**Verification.** Test counts and compile sizes in the completion entry; the bench plan analysed with the
`pi-emulator-plan-analysis` skill, reporting `loop_period_max_us` per step and the counter value.

---

### WQ-086 Encoder Loss Guard — Fault the drive when speed reads zero while the motor delivers power

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** firmware · **Env:** any (build, tests), owner-machine (bench check)
- **Added:** 2026-12-02 by fw39-bench plan analysis session (Ricky, chat 2026-12-02: "Yes, queue it", after the 17:37 speed runaway) · **Updated:** 2026-12-03 by orchestration session, round-20261203-1 (agent-verifiable half landed as a fw v39 revision, PENDING FLASH: 53fe6ab, review fixes 8781157, merged in 8560b5c; Opus invariants review and Sonnet correctness review, no HIGH; fixed: the arming predicate (an `A` typed during `D`/`Y` disabled the guard), dip tolerance `ENC_LOSS_DIP_MAX` 4, bring-up exclusion, +-6.0 A and millis() wrap tests, S-29 row. D-151 Encoder Loss Bounds proposed; signal table 2026-12-03A. Tests on merged main 6626 / 1068 / 6849 / 51, Teensy 0 warnings (HIL code 339048 B, bench 323432 B). Replay over 33 Run logs: longest working-encoder span 0.145 s, runaway latch 0.68 s after Run entry. Owner still runs, on a bench image built from main with BENCH_TEST 1 / HIL_SIM 0 / USE_ETHERNET 0: a Run with the encoder unplugged (wheel free, a hand on the battery disconnect) that latches error 0x11 before about 1 m/s, then a `fw39-bench` plan with no 0x11 trip)
- **Depends on:** — · **Blocks:** —

**Context.** On 2026-12-02 at about 17:37 the vehicle rig ran away in speed during the stopped step-06 attempt of
`logs/plan_fw39-bench_20261202_173610/` (fw v39 FF-on bench image, `BENCH_TEST 1`), and Ricky pulled the battery. The
emulator telemetry (`06_ripple-fb_20261202_173740/telemetry.csv`) shows `v_actual` at -0.0 on every packet from Run
entry to the last packet (t = 8.87 s) while source power (V_batt x I_batt + V_fc x I_fc) rose from 0.2 W to 45.3 W in
5.6 s; `fault_flags` and `error_code` stayed 0. Record: `docs/boost-bringup-debug.md`, 2026-12-02 entry "Speed runaway
with `v_actual` reading 0". The encoder had just been moved to the front driveshaft; why it read zero is unknown
(`RL0270.BLG` is on the card, not pulled). With `v_actual` at 0 against a positive setpoint the drive law rails at
`MOTOR_I_CMD_MAX` (12 A, `teensy_controller/teensy_controller.ino:3911`). No existing check catches it:
- the encoder direction detector `updateEncoderDirectionSense()` (`:19080`; conditions at `:18945-18960`) needs a
  published |v_actual| of at least `ENC_DIR_RUNAWAY_V_MIN` 0.30 m/s (`:3243`) opposing the current, so a reading of
  exactly 0 never enters its window (and D-109 Encoder Direction Auto-Flip makes that detector a correction, not a fault);
- under `BENCH_TEST` `detectFaults()` (`:8621`) runs only the overvoltage checks (`:8632-8635`), and no check in any
  build compares motor current or source power with measured speed.

The guard must not trip on the first-Run VESC boot stall (parking lot "First Run VESC Boot"): RL0264, RL0269 and
RL0271 of the same plans sit at +12 A with `v_act` 0 for about 5 s, but draw 0.00-0.01 A of I_batt (source power
about 0.1 W or less), because the VESC is not yet driving the motor. In the runaway the source power passed 4.7 W
0.5 s after Run entry and 10 W after 1 s. A working encoder reports speed within about 0.1 s of current onset: in
RL0271's +12 A launch (`06_ripple-fb_20261202_175050`) the power was 4.0 W at 0.11 m/s and 9.0 W at 0.90 m/s, so
source power alone cannot be the trigger at the instant of launch; a duration is needed.

**Scope.**
- Add an encoder-loss check that runs in every build configuration that closes the velocity loop on the measured
  encoder, including `BENCH_TEST 1` (outside the `#if !BENCH_TEST` blocks of `detectFaults()`), in State 2 and in the
  State-98 velocity profiles (`V`, `D`, `Y`). Exclude every manual-current mode (`manualMotorMode ==
  MOTOR_TEST_CURRENT`, and the manual `A`, `T`, `W` writers named at `:187`), as the direction detector's condition 0 does. Decide whether it
  runs under `HIL_SIM` (the direction detector is compiled out there) and state why in a comment.
- Trigger on all of, sustained for a dwell: |commanded current| at or above a fraction of `MOTOR_I_CMD_MAX` (reuse
  `ENC_DIR_RUNAWAY_I_FRAC` or justify a new constant); |v_actual| below a small speed bound (no valid speed estimate);
  bus-side source power (`P_fc_actual + P_batt_actual`, computed at `:8575-8576`) above a power bound. Derive the
  power bound, the speed bound and the dwell from the logs named in Context, place them between the boot-stall level
  and the runaway, mark each `TODO(calibrate)`, and record the choice as a `Claude (proposed)` row in
  `docs/DECISIONS.md`. Consider also a mechanically locked wheel at 12 A (I^2 R power only) and say in the report
  whether the bound separates it.
- On trigger: stop the motor (`vesc.setCurrent(0)` path used by the other faults) and latch through `triggerFault()`
  (`:8580`) with a new `ErrorCode_t` value appended after `ERR_HIL_STALE` 0x10 (`:2706`; the enum is append-only).
  `fault_flags` has no free bit (`:5087-5088`): use `FAULT_ERROR` (0x8000) alone or share an existing bit, and record
  the choice in the same decision row. A new `error_code` value is a Pi interface change: add a new dated signal-table
  revision copied from the newest one (D-140 Signal Table Pi Hand-Off) and a change-log entry.
- Print the guard's state (armed, dwell count, trip count) in the State-98 `S` dump. No telemetry or BLG layout change.
- Tests in `test/`: the runaway profile (speed 0, current at the rail, power rising as in the telemetry above) latches
  the new error within the dwell; the boot-stall profile (speed 0, current at the rail, power below 0.1 W for 6 s)
  never trips; a normal launch (power rising with speed following within 0.1 s) never trips; manual-current modes never
  trip; the direction detector's inverted-encoder cases still flip without the new fault firing first.
- Out of scope: holding the command at 0 until the VESC boots (parking lot "First Run VESC Boot"), changes to the
  direction detector or to D-109, the encoder hardware and its mount.

**Acceptance.**
- Agent-verifiable: all four firmware test targets pass with the new tests; Teensy 4.1 compiles with 0 warnings in the
  bench and HIL configurations; the decision row and the signal-table revision exist; a `self-review` of the diff is
  recorded.
- Owner-verifiable: on the bench, a Run with the encoder unplugged (wheel free to turn, a hand on the battery
  disconnect) latches the new error before the rig passes about 1 m/s; a following `fw39-bench` plan (first Run after a
  boot included) completes with no trip of the new error.

**Verification.** Test counts and compile sizes in the completion entry; the bench runs analysed with the
`pi-emulator-plan-analysis` skill, reporting the time from Run entry to the trip and the source power at the trip.

---

### WQ-087 Direction Detector Mode Gate — Keep the encoder direction detector armed while a speed loop runs

- **Status:** queued · **Priority:** P1 · **Size:** S · **Track:** firmware · **Env:** any
- **Added:** 2026-12-03 by orchestration session, round-20261203-1 (follow-up of WQ-086 Encoder Loss Guard)
- **Depends on:** — · **Blocks:** —

**Context.** The WQ-086 Opus review found that `encLossLoopClosed()` returned false for `manualMotorMode ==
MOTOR_TEST_CURRENT` before checking State 2 and the State-98 `D`/`Y` profiles. Typing `A` during a running `D` or `Y`
(which keeps calling `motorControlGated()`) therefore blinded the guard while the speed loop stayed closed. WQ-086 fixed
its own predicate (merged in 8560b5c). `updateEncoderDirectionSense()` (`teensy_controller/teensy_controller.ino`,
condition 0: the shared `base` term and the strict `qualifies` term, near the two `manualMotorMode != MOTOR_TEST_CURRENT`
checks at lines 19437 and 19484 at 7ed96fb) has the same gap: an `A` typed during `D`/`Y`, or a stale CURRENT
mode in State 2, disables the inverted-encoder detector (D-109 Encoder Direction Auto-Flip) while the loop runs on the
encoder.

**Scope.**
- Give `updateEncoderDirectionSense()` the same closed-loop predicate as `encLossLoopClosed()`: State 2 always; State 98
  with `driveCycleActive || combinedProfileActive` always; never `wProfileActive || trapProfileActive`; otherwise
  `manualMotorMode == MOTOR_TEST_VELOCITY`. Share one helper rather than keep two copies, and keep the guard's
  bring-up exclusion where it applies.
- Tests in `test/`: `A` typed during `D` and during `Y` keeps the detector armed and an inverted encoder still flips;
  manual current outside a profile still never arms it; the existing direction-detector and WQ-063 dip-window tests
  pass unchanged.
- Out of scope: the detector's thresholds and windows, D-109, the encoder loss guard (WQ-086).

**Acceptance.** All four firmware test targets pass with the new tests; Teensy 4.1 compiles with 0 warnings in the
bench and HIL configurations; a `self-review` of the diff is recorded.

**Verification.** Test counts and compile sizes in the completion entry.

---

### WQ-081 Emulator Node Clock — Give the live-EMS nodes a fine clock and record emulator process stalls

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** S · **Track:** tooling · **Env:** any (build), owner-machine (laptop check)
- **Added:** 2026-12-01 by fw39-bench plan analysis session · **Updated:** 2026-12-02 by orchestration session (the 2026-12-02 plan analysis found the drive_cycle crash deterministic: 3.0 s = 192 x 15.625 ms, 8 of 8 attempts; the "roughly 30 %" in Context is superseded. Steps 11 and 13 ran a laptop-patched node, SHA 4cb5d8aa..., not in the repo; pi_emulator 1.2.1 (bd96b15) is not yet built into the exe) · **Updated:** 2026-12-03 by orchestration session, round-20261203-1 (agent-verifiable half landed: 8bb9dfe, merged in 76cd783; released in PiEmulator 1.3.0. The 15.6 ms claim is confirmed: the 3.12.13 build interpreter and the release exe report monotonic `GetTickCount64()` 0.015625 s; the nodes see perf_counter (since 1.2.1, D-153 Emulator Node Clock proposed). New `stalls.csv` per run folder (loop and timer gaps over 30 ms, gc rows) and `laptop.clock_info` in the sidecar. Owner still runs: three live-simple starts on the bench laptop past cycle time 0, and reads `stalls.csv` on the next SDP run)
- **Depends on:** — · **Blocks:** —

**Context.** In the fw39-bench plan (`logs/plan_fw39-bench_20261201_203437/PLAN_FINDINGS.md` section 1.5) the first
live-simple attempt stopped at cycle time 0: `drive_cycle_node_newbuild.py` raised "not enough values to unpack
(expected 3, got 2)", because `_get_current()` returns 2-tuples at `t <= 0`
(`tools/pi_ros_nodes/drive_cycle_node_newbuild.py:146`) and `_publish()` unpacks three (`:225`). `elapsed` is exactly
0.0 only when `time.monotonic()` lands on `_start_t` (`:95`, `:198`). The 1.2.0 exe runs Python 3.12.13 (sidecar), and
the CPython changelog gives Windows `time.monotonic()` a 15.625 ms resolution before 3.13 (not verified on the laptop),
so a 50 ms node timer hits 0.0 on roughly 30 % of runs. The same clock gives 2.4-2.8 % of bridge samples dt = 0, which
the SoC EKF skips (`teensy_bridge_node_2026-11-03A.py:307`). The node files are byte copies pinned by SHA-256 (D-148
Laptop Live EMS Route; D-102 Pi Files Reference-Only), so the Pi-side fix is a change request (WQ-013 Pi Bridge And
SDP) and the emulator must not edit them. Separately, the SDP step showed a whole-process stall (send gaps 86.5 then
219.8 ms, telemetry receive gap 307 ms, every bag topic silent 211.7 ms), 80 ms short of the 300 ms SAFE, and the run
folder holds nothing that attributes it.

**Scope.**
- First record `time.get_clock_info("monotonic")` (implementation, resolution) inside the release exe and in the build
  interpreter, so the 15.6 ms claim is confirmed or refuted; record it in the completion entry.
- If the resolution is coarser than 1 ms: give the node modules a `time` whose `monotonic()` returns
  `time.perf_counter()` (in `tools/pi_emulator/rosshim.py`, which already loads the nodes and installs stand-in
  modules), or build the exe on Python 3.13+ (`tools/pi_emulator/build_exe.ps1`, `docs/LAPTOP_PI_EMULATOR.md` 7.5);
  choose one and state why. The node files stay byte-identical.
- Record process stalls in the run folder: a per-thread tick-overrun log (the sender loop, the receive loop, each node
  timer) with the time and the length of every gap over 30 ms, and the Python GC callbacks (`gc.callbacks`) with their
  duration, written to a `stalls.csv`.
- Correct `docs/LAPTOP_PI_EMULATOR.md` 7.4: the telemetry "bursts" note (the plan measured a 21.7 ms median receive
  spacing; the dt = 0 cases come from the clock), and add that the 0.16 share clamp makes an EMS that asks for
  battery-only (simple and SDP above SoC ~0.75) indistinguishable on the board.
- Rebuild the release zip (version 1.2.1) with the existing build recipe.
- Out of scope: the node files and `references/EMS/` (D-102, D-148); the strict packet verdict and plan order (WQ-082
  Bench Plan Validity).

**Acceptance.**
- Agent-verifiable: a test that drives the drive-cycle node through its start delay with a clock that lands exactly on
  `_start_t` no longer raises (with the chosen fix); the node SHA-256 values in `tools/pi_ros_nodes/SOURCES.json` are
  unchanged; the emulator and live test suites pass in `.venv_hil` and miniforge; `self-test` passes; a loopback live
  run writes `stalls.csv`.
- Owner-verifiable: three consecutive live-simple starts on the bench laptop run past cycle time 0.

**Verification.** Test counts verbatim, the clock-info record, the release zip name and size.

---

### WQ-082 Bench Plan Validity — Make bench plans run each step on the intended drive law and score timing correctly

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** tooling · **Env:** any (build), owner-machine (laptop check)
- **Added:** 2026-12-01 by fw39-bench plan analysis session · **Updated:** 2026-12-01 by orchestration session, round-20261201-2 (WQ-073 landed on main, PENDING FLASH, as a fw v39 revision: `FW_VERSION` and the `[BUILD]` line stay `fw=39`, so neither tells an image with the unlatch from one without it; the plan warning needs another rule, for example the operator's answer to a prompt or a behavioural probe, and must say which) · **Updated:** 2026-12-03 by orchestration session, round-20261203-1 (agent-verifiable half landed: c19ecd5, review fixes 2eba6e8, merged in e010425; orchestrator follow-through 1116cb5 (vesc-warmup in fw39-ffoff); release `tools/pi_emulator/release/PiEmulator_1.3.0.zip` (7ed96fb), exe self-test PASS. Opus review: lost slots now replay PiCommander's re-anchor rule, FAIL needs more than max(0.1 %, 3) lost slots, an unscored `vesc-warmup` Run precedes every plan's first scored Run, `fw39-bench` runs its 22-byte steps first and `fw39-bench-wq073` keeps the 33-byte-first order. D-152 Send Grid Verdict proposed. Owner still runs: install 1.3.0 on the laptop and run `fw39-bench`; `tools/pi_emulator_analysis/scout_plan.py` must show no ff_bits bit0 on the 22-byte steps)
- **Depends on:** — · **Blocks:** —

**Context.** The fw39-bench plan (`logs/plan_fw39-bench_20261201_203437/PLAN_SUMMARY.md`) produced two kinds of
misleading results. (1) The look-ahead latch set by the first 33-byte step survived Idle, so every later 22-byte step
(`ripple-fb`, `step-22`, the three live steps) ran FFL-18 under the hold rule instead of the fw v38 law the plan
intended; the plan order in `tools/pi_emulator/data/test_plans.json` (33-byte steps first) guarantees this until WQ-073
Look-Ahead Fallback Unlatch is flashed. (2) The emulator's `packet_rate_verdict` reads FAIL on 11 of 11 non-fault steps:
it applies FF 7.3.3 step 6 (every spacing 20 +- 0.2 ms) to laptop send times (`tools/pi_emulator/runner.py:345-348`).
The analysis (`PLAN_FINDINGS.md` section 1.6) shows the sender is deadline-locked (grid deviation p50 0.000, p99
0.08-0.17 ms, late sends followed by early ones, mean 20.000 ms); that the Teensy cannot meet the band either (loop-pass
quantisation puts 19-22 % of arrival spacings outside +-0.2 ms); and that thesis D-623 replaced the spacing bound by the
phase criterion. Real process stalls (gaps over 30 ms with no counter break) occurred only on steps 07, 11, 12 and 13.

**Scope.**
- Plan order: reorder `fw39-bench` so that every step meant to run the fw v38 law (`ripple-fb`, `step-22`, the live
  steps) runs before the first 33-byte step, or insert an operator power-cycle step before them; add a plan-level flag
  that says whether a step needs the latch clear, and print a warning in the `[T]` menu and `plan run` while the
  firmware has no WQ-073 unlatch (state the rule used to tell, for example the `[BUILD]` line or `FW_VERSION`). Keep
  both orders available once WQ-073 lands.
- Replace the strict verdict with a rule on the send grid, with these thresholds as defaults (proposed from the
  fw39-bench data; the owner confirms): counter, length and frame continuity unchanged; slots lost to stalls (gaps over
  30 ms, `round(gap/20) - 1` each) at most 0.1 % of slots; send grid deviation p99 at most 0.5 ms; frames more than
  2 ms off grid at most 0.5 %; no single gap over 100 ms. Report PASS / WARN / FAIL with the numbers; keep the spacing
  percentiles as report-only values. On this plan the rule gives PASS on 01-06, 09, 11a, WARN on 07, 11, 12 and FAIL
  on 13.
- Record in `summary.txt` per step that the Teensy-side check (D-623 phase error, hold ticks) is post-hoc and is scored
  by the `pi-emulator-plan-analysis` skill.
- Out of scope: the firmware latch (WQ-073); the node clock and stall logging (WQ-081 Emulator Node Clock).

**Acceptance.**
- Agent-verifiable: plan tests cover the new order or power-cycle step and the warning; verdict tests reproduce the
  classification above from the fw39-bench `commands.csv` files (read in place or copied into a test fixture); the
  emulator suites pass in `.venv_hil` and miniforge; `self-test` passes.
- Owner-verifiable: the owner accepts or changes the verdict thresholds; a `fw39-bench` run on the bench logs
  `ff_bits` without bit0 on every step meant for the fw v38 law (the `ff_bits` column of
  `tools/pi_emulator_analysis/scout_plan.py`).

**Verification.** Test counts verbatim; the verdict table on the fw39-bench folder; the scout `ff_bits` column of the
next plan run.

---

## Parking lot

Ideas noted but not yet turned into items (an exploratory session may
promote one with `work-queue-add`):

- **Error Code Name Tables** (2026-12-03, from WQ-086): `tools/hil_dashboard.py:71`, `tools/hil_plant_sim.py:194`, the Pi emulator decoders and the Pi bridge should name `error_code` 0x11 ENC_LOSS (HIL builds compile the guard out, so only the bench path shows it).
- **Plan Skill Grid Update** (2026-12-03, from WQ-082): teach the `pi-emulator-plan-analysis` skill and its plan conventions the grid verdict columns (`packet_rate_detail`, `teensy_check`), `fw39-bench-wq073`, `vesc-warmup` and the new step numbers, and read `stalls.csv` (WQ-081).
- **Ag105 Unpowered ACK Check** (2026-12-03, from WQ-085): with a battery fitted, check whether the charger answers I2C with no charger path open (VBat- is tied to GND); if it does, the unpowered skip hides a live status in Idle.
- **Wire Timeout Back-off** (2026-12-03, from WQ-085): a timed retry back-off on the powered Ag105 path if the bench shows `slow` > 0 before the FR-07 engine lands in WQ-043.
- **Stall Analysis On Bench** (2026-12-03, from WQ-081): on the next live SDP run, check whether the whole-process stall lines up with a gc row in `stalls.csv`.
- **Fallback Ramp Bound Calibration** (2026-12-02, from WQ-083): the first board run gave 0.0377 A and a clear at +41 ms; replace the provisional 0.25 A no_step bound and the 80 ms / 100 ms design values with measured ones after a second run, and drop the provisional_note.
- **Scenario Docs Reaches Idle** (2026-12-02, from WQ-084): document the `reaches_idle` scenario key and the run-request / idle-reach rules in `docs/HIL_SCENARIOS.md` and `docs/HIL_USER_MANUAL.md`.
- **Idle-Only Run Log Close** (2026-12-02, from campaign `hil_report_20261202_072837_fw39r2`): on `bringup`, `handoff-sag`, `steady` and `step-load` (no Run) the sidecar still reads the HL log `open` at leg end; the next leg's warm reset closes it. Check those HL files' trailers on the card before deciding whether the suite should close the log before the leg ends.
- **Leaky Fallback Count** (2026-12-01, from WQ-073 review): under D-146 a link that alternates 22, 22, 33-byte packets never reaches the count of 3, so two of every three frames take the FINDING A hold rule indefinitely; a leaky count (decrement on a valid 33-byte packet instead of reset) closes it but changes the D-146 rule. Owner's call; recorded in D-149 and `docs/drive_ff_prototype.md` section 12.
- **Fallback Hold Observability** (2026-12-01, from WQ-073): give `driveFfLaFallbackHold` its own `ff_bits` bit (bits 6-7 are written 0) in the next BLG / HIL-frame revision; after a re-earned latch the hold is visible only as `ff_a_ref` 0 on a ramp.
- **Drive Tick Comment Rates** (2026-12-01, from WQ-080): the `.ino` comments in the rateLimitDue / deadline / FFL-18 drive area still give a ~1136 us loop pass (measured 565-600 us, `docs/loop_period_measurement.md`); WQ-080 corrected only the logging comments.
- **Emulator Cap Reply Lines** (2026-12-01, from WQ-080): `tools/pi_emulator/usb.py` `RE_RUNLOG` does not classify the two new State-1 'L' replies "Run log: already closing / already closed (preallocation full)" (harmless today: the end-of-step 'L' gets the acknowledgement and the next step's 'L' arms); `fake_teensy.py` does not model the cap.
- **HIL Run Log Cap Margin** (2026-12-01, from WQ-080): the 64 MiB Run-log cap is 390.2 s at the HIL's 1000 records/s against 350 s FTP-75 legs; a logged leg with more than ~40 s of arm lead-in plus Run tail ends with close reason 9 (`rlog_err` 5). No suite check reads the close reason today.
- **First Run VESC Boot** (2026-12-01, from the fw39-bench plan): on the plan's first Run (step 03, RL0231) MOT_PWR closed at Run entry (`switch_state` 35 -> 39) and the motor sat on the +12 A command for ~5 s with v_act 0 and bus currents ~0, then launched to +12 % overshoot; likely VESC boot latency after a cold MOT_PWR close (unconfirmed). Consider holding the current command at 0 until the VESC draws current, or priming the VESC before the first measured Run.
- **Ramp Corner Drop Doublet** (2026-12-01, from the fw39-bench plan): a dropped look-ahead frame at a ramp corner gives a one-tick -5.13 / +3.70 A doublet (RL0237 6.01 s; HIL `hil_report_20261201_000356` 4.81 A at 6.0032 s, outside the scored 3.5-6.0 s `la_faulted_ramp_smooth` window). Extend the HIL window past the corner and judge it against D-621.
- **Sweep Clip Flicker** (2026-12-01, from the fw39-bench plan): at 1.0 m/s (I_tot ~0.30 A) the live sweep's `clip_feasible` cut the 0.15-0.85 staircase to 0.39-0.60 sent and the clipped command flickered at 20 Hz on the per-tick I_tot; a sweep needs a higher hold speed or a filtered I_tot for the clip.
- **Script-Form Skip Handling** (2026-12-01, from WQ-079): the plain-script runner of `tools/test_pi_emulator.py` stops at `pytest.Skipped` when pytest is installed (`.venv_hil`, pytest 9); catch pytest's Skipped too.
- **Live Look-Ahead Option** (2026-12-01, from WQ-077): optional 33-byte look-ahead frames from the drive-cycle CSV in laptop live-EMS runs, so FFL-18 runs under a live EMS (the deployed bridge sends 22-byte packets only).
- **Rosbag Analysis README Note** (2026-12-01, from WQ-077): add a line to `tools/rosbag_analysis/README.md` that laptop live-EMS bags live in the emulator run folders.
- **Walk F1 Intent** (2026-12-01, from WQ-075): `tools/ems_walk.py:881` passes `charge_intent=charge_now` (charge-mask gated), but the firmware disarms on charge_goal > 0 outside regen and backoff, so the walk keeps ems-ftp75c-mpc arms the board drops (stock walk 0.6264 vs 0.1945 on a firmware-intent walk).
- **Fw39 Charge Window Model** (2026-12-01, from WQ-075): the MPC planner's charge stages and the shadow's window ownership model fw v28 FC-charge windows that fw v39 never opens (`FC_CHARGE_ALLOWED` 0); settle before fw v40.
- **Re-Arm Onset Prediction** (2026-12-01, from WQ-075): about 0.25-0.30 single-stage errors at each mid-stage re-arm (ems-ftp75-mpc 126 s and 333 s, ems-mpc-det 55 s) because `re_arm_ok` is judged on the decision-time filtered total only.
- **Shadow State-1 Ticking** (2026-12-01, from WQ-075): the MPC shadow governor is ticked on State-1 feedback before Run entry; the Run-entry edge re-arm corrects the arm but not the filter and latch drift; consider freezing the shadow while `fb["state"]` is known and not 2.
- **Bench Close Check** (2026-12-01, from WQ-076): close the emulator window with the X during a bench Run on the laptop once and confirm Idle on USB (Windows Terminal host untested).
- **Pi Bridge Behaviour Check** (2026-12-01, from WQ-076): confirm the emulator's `TODO(verify: Pi bridge)` points (Run-entry instant, EMS-rate field holds, S-02 handling, shutdown SAFE share 0.5 vs 0.0) against the deployed bridge.
- **Loop Doc Rate Counters** (2026-12-01, from WQ-074): add a short section to `docs/loop_period_tracking.md` on `loopPassCount`, `shareExecCount`, the `#` USB key and the `S` rate line.
- **Look-Ahead Clear Comment Sweep** (2026-12-01, from WQ-071): four older `.ino` comments (the extern near `driveFfLa_laSeen`, the WQ-052 block, `resetDriveControlState()`, the FFL-18 header) name only `checkPiWatchdog()` as the look-ahead clear site; add `hilWarmReset()` / `clearPiLookAheadLink()`.
- **Partner CSV Subfolder Lookup** (2026-12-01, from WQ-072 and WQ-068): `_partner_csv()` in `tools/run_hil_suite.py` looks for the SD-logging A/B partner in the same directory, but `hil_report_analysis` moves each CSV into `scenario_<leg>_hifi/`, so re-scoring an analysed report folder reports the A/B as not measured. The same depth limit hits `tools/hil_sd_log.py card --results "HIL Results"` (`iter_logged_legs()` globs two levels): both card files of WQ-068 reported NO MATCH until `--results` named each report folder.
- **DP Replay Floor H-20** (2026-12-01, from WQ-062): re-derive the `ems-dp-replay` `signal_dp_fc_current_railed` 0.95 A floor from the H-20 DP table (the board reads 0.8820 A, identical to campaign II; the H-20 table commands a 0.625 rail).
- **Phase-Aware Step Settle** (2026-12-01, from WQ-062): `drive-ripple-force-ff` `ripple_step_settle` FAILs because `predict_step()` starts the 1x force ripple at phase 0 (board fly_theta 2.735 rad at the step); make the prediction phase-aware or score a one-revolution-averaged settle (1.256 s).
- **FTP75S Hash Exclusion** (2026-12-01, from WQ-062): add `FTP75S_` to `CONSTANTS_EXCLUDE_PREFIXES` in `tools/hil_plant_sim.py` so scenario-timing constants do not move `constants_hash` (moved 4749d0ab -> 4d175874 by WQ-067 with no model change).
- **SD Open Stall Loop Max** (2026-12-01, from WQ-062): the 35 ms Run-log open stall shows as a `board_us` step but not in the frame's `loop_period_max_us`; find out why (firmware observability).
- **Fw40 FC Charging HIL Legs** (2026-11-30, D-141 / D-143): the HIL legs that need FC charging (the fw v40 set in `docs/hil_campaign_plan_fw39.md`, classified by WQ-061) run on fw v40 with `FC_CHARGE_ALLOWED` 1 and the BQ25798 charger. Promote when WQ-043 BQ25798 Charger Firmware lands.
- **D16 Lever Mass Rewalk** (2026-11-30, from WQ-056): the walked H-20 lever constants `EMS_LEVER_H20_WALK_*` in `tools/sdp_ems_solver.py` re-walk at the as-built mass to L_share 0.5671181 (-60 ppm) and L_chg(0.88) 0.3810448 (+8 ppm), inside their +/- 2 % spread, so they were held; the measured-era charge lever was not re-walked. Promote if the EMS rework needs the levers at ppm precision.
- **Charger Sim Mass Literal** (2026-11-25, from WQ-051): `hardware/charger_evm_r8/sim/regen_nocut/run.py` hard-codes `M_EFF = 3.5`; align it with the as-built 3.54873559723 kg or record it as an era value when the charger sim is next run.
