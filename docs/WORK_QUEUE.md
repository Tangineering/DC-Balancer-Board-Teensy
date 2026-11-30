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
next_id: WQ-063
updated: 2026-11-30
```

## Index

| ID | Name | Title | Pri | Size | Status | Depends on | Track |
|----|------|-------|-----|------|--------|------------|-------|
| WQ-001 | H-20 Purge Characterisation | Measure the H-20 purge at 1 kHz and re-derive the UV_FC constants | P1 | M | blocked:owner-machine | — | bench |
| WQ-002 | Minority Share Bench Gates | Run the fw v28 share ladder and the CAL-6 dropout sweep on the bench | P1 | M | blocked:owner-machine | — | bench |
| WQ-044 | Purge Prediction Scheme | Predict H-20 purges and move the share and charge requests off them | P1 | L | queued | — | firmware |
| WQ-046 | Idle Share Default | Default Idle to a 50/50 split with both sources on the bus | P1 | M | queued | — | firmware |
| WQ-059 | Latched Fault Telemetry | Send only latched faults to the Pi; keep transient bits on the SD log | P1 | L | queued | — | firmware |
| WQ-008 | Drive Feedforward Firmware | Ship the FFL-18 look-ahead feedforward as fw v39 | P1 | L | claimed:round-20261130-2 | — | firmware |
| WQ-005 | BLG Version 10 | Define and ship the interim BLG v10 record in fw v39 | P1 | L | queued | WQ-008 | firmware |
| WQ-043 | BQ25798 Charger Firmware | Replace the Ag105 charger firmware with the BQ25798 charger path | P1 | L | queued | WQ-008 | firmware |
| WQ-049 | Loop Period Measurement | Measure the loop and drive-tick periods on fw v39 from BLG v10 logs | P1 | S | blocked:owner-machine | WQ-008, WQ-005 | bench |
| WQ-003 | Feedforward HIL Legs | Run the HIL drive legs with the drive feedforward enabled | P1 | M | blocked:owner-machine | WQ-008, WQ-060, WQ-061 | hil |
| WQ-060 | HIL Look-Ahead Frame Send | Make the HIL PiCommander send the 33-byte look-ahead command frame | P1 | M | claimed:round-20261130-2 | — | tooling |
| WQ-061 | Fw39 HIL Suite Readiness | Prepare the HIL suite expectations and new legs for the fw v39 campaign | P1 | M | queued | WQ-060 | hil |
| WQ-062 | Fw39 HIL Campaign | Run the partial fw v39 HIL campaign and hand the results to the thesis | P1 | M | blocked:owner-machine | WQ-008, WQ-005, WQ-059, WQ-061, WQ-023 | hil |
| WQ-009 | Share Noise Bench Capture | Capture the 1 kHz share-noise BLG that settles the open noise questions | P2 | M | blocked:owner-machine | — | bench |
| WQ-010 | Share Noise Firmware Actions | Implement the fw v37 noise-review firmware actions F1, F3, F4 and F7 | P2 | L | queued | WQ-009 | firmware |
| WQ-011 | Telemetry Protocol V5 | Add fw_version, loop-rate and boxcar fields as telemetry protocol v5 | P2 | L | queued | — | firmware |
| WQ-012 | Deployed Pi Package | Commit the deployed Pi ROS 2 package and drive cycles to the repo | P2 | S | blocked:owner-machine | — | pi |
| WQ-013 | Pi Bridge And SDP | Request the Pi bridge battery-model, SAFE-fallback and SDP regen-demand changes | P2 | M | blocked:owner-machine | WQ-012 | pi |
| WQ-014 | Regen Node Diagnostics | Run the V_rgn node lab plan to locate the 0.85x sink | P2 | S | blocked:owner-machine | — | bench |
| WQ-015 | Droop Block Measurement | Measure the AD5443/OPA197 droop block with a DMM | P2 | S | blocked:owner-machine | — | bench |
| WQ-045 | HIL Purge Scenarios | Add HIL scenarios that cover purge behaviour combinations | P2 | M | queued | WQ-044 | hil |
| WQ-058 | Tools Test Triage | Triage the pre-existing tools pytest failures to a clean or documented baseline | P2 | M | claimed:round-20261130-2 | — | tooling |
| WQ-016 | Survivor Blanking Onset | Measure RT1987 conduction onset against the 30 ms survivor blanking | P3 | S | blocked:owner-machine | — | bench |
| WQ-017 | Share Cut Latency Bench | Measure the share-staircase FC cut latency from a bench log | P3 | S | blocked:owner-machine | — | bench |
| WQ-018 | Asymmetry Share Sweep | Run the open-loop share sweep above 0.60 A and re-test the +8.1 % residual | P3 | M | blocked:owner-machine | — | bench |
| WQ-019 | VESC Regen Ceiling | Characterize the VESC commanded-versus-delivered regen mapping | P3 | M | blocked:owner-machine | — | bench |
| WQ-020 | Dark-Node Decay Capture | Capture the bus and V-MOT dark-node decay on the bench | P3 | S | blocked:owner-machine | — | bench |
| WQ-021 | Bus Aux Load Capture | Measure the standstill bus load and the VESC behaviour below 5 V | P3 | S | blocked:owner-machine | — | bench |
| WQ-022 | Firmware Housekeeping Package | Ship the charger-independent items of the old fw v38 package | P3 | L | queued | — | firmware |
| WQ-023 | HIL Tooling Housekeeping | Fix the stale replay fw-version pin and the failing dp_results_db test | P3 | S | claimed:round-20261130-2 | — | tooling |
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
- **Added:** 2026-11-25 by orchestration session (thesis hand-off intake, D-127 Feedforward Handoff Go-Ahead; thesis FW-0) · **Updated:** 2026-11-25 by orchestration session (D-129 Loop Measurement On Fw39: the measurement runs on fw v39 from the WQ-055 Loop Period Tracking BLG fields; the State-98 readout is dropped; title changed from "Measure the loop and drive-tick periods on bench and HIL builds") · **Updated:** 2026-11-25 by orchestration session (D-132 Exact Tick In Fw39: verifies the fw v39 tick; depends on WQ-050; Q-25 Tick Verification Build open) · **Updated:** 2026-11-30 by orchestration session (WQ-050 Exact Drive Tick archived: the drive tick is a deadline grid in the main loop (`deadlineDue()`, no timer interrupt); expect a mean drive-tick period of exactly 2000 us with individual intervals of one or two loop passes (1136 / 2272 us at the measured loop); this item carries WQ-050's owner-verifiable line)
- **Depends on:** WQ-008, WQ-005 · **Blocks:** —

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
- **Added:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8; D-118 BLG Version 10 Content, D-116 Ag105 Item Retirement) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 1/1: D-125) · **Updated:** 2026-11-25 by orchestration session (charger hand-off review and thesis hand-off intake: r9-30 via WQ-054, FR-20 split, CSV rows 19 and 22, couplings with WQ-044 / WQ-046 / WQ-049 / WQ-050) · **Updated:** 2026-11-25 by orchestration session (D-131 Firmware Version Plan: runs after the drive-control updates, depends on WQ-008, fw v40 or later) · **Updated:** 2026-11-25 by orchestration session (WQ-048 D-BT-SQ Bridge Records archived: FR-48 and T-D-15 are retired; their replacement is the proposed D-133 Bridge-Open Check (Idle ACK probe of 0x6B against V_batt, and the FR-51 open-path criteria in Run), which needs Ricky's ruling before this round implements it; `BT_SEQUENCE_ENABLE` (pin 32) now drives an EN trace with no part on it, so state its role in the firmware and in the IO CSV Notes column; the bridge fuse part is Q-26 Bridge Fuse Part) · **Updated:** 2026-11-25 by orchestration session (D-134 Interim BLG In Fw39: no longer blocks WQ-005; this round bumps the BLG version past the interim v10 for the BQ25798 fields that replace `ag105_status_raw` and the Ag105 charger flag byte, keeping every earlier version decodable) · **Updated:** 2026-11-30 by orchestration session (owner-review intake, Review 2/2: D-133 Bridge-Open Check accepted with changes and active: implement it; the battery-link fault and the FR-51 `bat_path_fault` clear only on a later 0x6B ACK under the Idle-probe conditions, not at a power cycle or Idle entry; the regen refusal stays. D-139 Bridge Fuse Part: the fuse rating stays TODO(verify: fuse datasheet / T-A-05c)) · **Updated:** 2026-11-30 by orchestration session (D-143 FC Charging In Fw40: this round also enables FC charging, `FC_CHARGE_ALLOWED` 1, for every build of fw v40, with tests of the FC charge path through the BQ25798; the fw v35 FC-charge-path tests that `FC_CHARGE_ALLOWED` 0 disabled are restored or re-pinned (D-136). The FC-charging HIL legs then run (parking lot: Fw40 FC Charging HIL Legs))
- **Depends on:** WQ-008 · **Blocks:** —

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
- Define the BQ25798 status fields for BLG v10 (WQ-005 BLG Version 10) and for the `charger_status` byte of telemetry v5
  (WQ-011 Telemetry Protocol V5), and write them into the design note.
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

### WQ-005 BLG Version 10 — Define and ship the interim BLG v10 record in fw v39

- **Status:** queued · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-2 and the BLG v10 part of 0k-3) · **Updated:** 2026-11-24 by orchestration session (owner-review intake: D-116 Ag105 Item Retirement) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8: D-118) · **Updated:** 2026-11-25 by orchestration session (thesis hand-off intake: D-128 adds four FFL-18 fields; depends on WQ-008) · **Updated:** 2026-11-25 by orchestration session (D-130 Loop Period Tracking: loop-period fields from WQ-055) · **Updated:** 2026-11-25 by orchestration session (D-134 Interim BLG In Fw39: ships in fw v39 without the charger fields; no longer depends on WQ-043; title changed from "Define and ship one BLG v10 record for the feedforward and diagnostic fields") · **Updated:** 2026-11-30 by orchestration session (WQ-007 Feedforward Constant Generation follow-up: FF section 6.6 step 13 logs `driveFf_x` (before the increment) and `driveFf_phErr` for the D-623 bench criterion, but thesis D-609 and D-128 BLG V10 Feedforward Fields list only `driveFf_vRef`, `driveFf_aRef`, `driveFfLa_micros` and `driveFfLa_frame`; settle with the modeling session which fields the record carries)
- **Depends on:** WQ-008 · **Blocks:** WQ-049, WQ-062

**Context.** Two legacy entries planned a BLG bump, and one bump must carry both. The bench evaluation of the drive
feedforward needs `driveFf_iFF` and the delayed reference `driveFf_vErrRef` to
separate the feedforward contribution from the feedback contribution; `docs/drive_ff_prototype.md` section 7 item 4
left open whether a BLG field is needed or offline reconstruction suffices; Ricky ruled that the fields
are logged (D-118 BLG Version 10 Content). The 2026-11-04 plan also listed a
"BLG v10" for diagnostics (`docs/fw37_planning_2026-11-04.md:390`: `switch_state`, `ag105_status_raw` and the charger
flag byte in the spare bytes) and, for an exact per-slot encoder pitch map, about 13 B of encoder fields
(`docs/fw37_planning_2026-11-04.md:315`: the last accepted A-rise `micros()`, `encPosAtLastEdge`, the last stored period
and `posMag`). The BLG is v9 since fw v28 rev 5 (`teensy_controller/teensy_controller.ino:5754`
`#define LOG_FORMAT_VERSION 9u`, 116 B records). The charger byte is redefined for the BQ25798 charger (D-116 Ag105
Item Retirement).

**Scope.**
- Append the fields of D-118 BLG Version 10 Content and D-128 BLG V10 Feedforward Fields to the BLG record as v10:
  `driveFf_iFF`, `driveFf_vErrRef`, `driveFf_vRef`, `driveFf_aRef`, `driveFfLa_micros`, `driveFfLa_frame` (the last
  four are FFL-18 state from WQ-008 Drive Feedforward Firmware; `FF_RIPPLE_FIRMWARE_HANDOFF.md` section 4 in the thesis
  repo gives the 500 Hz logging intent), the loop-period and drive-tick fields of WQ-055 Loop Period Tracking (D-130
  Loop Period Tracking),
  `switch_state` and the encoder pitch-map fields; keep `ag105_status_raw` and the Ag105 charger flag byte as they are in
  v9 (D-134 Interim BLG In Fw39: this interim v10 ships in fw v39, and the charger round WQ-043 bumps the version again
  for the BQ25798 fields); keep v1-v9 decoding byte-identical; update
  `tools/decode_benchlog.py`, `tools/benchlog_analysis` and `make_test_blg`.
- Use the `orchestrated-feature` skill (firmware change, `self-review`, all four test targets).
- Integrate in the fw v39 build with WQ-008 Drive Feedforward Firmware (D-131 Firmware Version Plan); the loop-period
  fields and the `loopStatsTakeMaxForRecord()` call are defined in `docs/loop_period_tracking.md` (WQ-055): place
  the four fields of its section 3.1 (`loop_period_last_us` u16, `loop_seq` u8, `loop_period_max_us` u16,
  `drive_tick_last_us` u16, 7 B); call `loopStatsTakeMaxForRecord()` once per STORED record, after the ring-full
  drop check in `logSampleTick()`, and once at log open with the result discarded (section 2.2), so record 1 does
  not carry the boot maximum; tell the decoder that the first record's `drive_tick_last_us` is inherited (section 3).
  Decide whether a u8 drive-tick sequence counter is added (the drive law runs about every second loop, so equal
  consecutive `drive_tick_last_us` values cannot be told from "no new execution" without it).
- Out of scope: enabling the feedforward by default (WQ-008 Drive Feedforward Firmware); the analyzer executable
  rebuild (WQ-024 Benchlog Analyzer Executable, re-run after this item lands).

**Acceptance.**
- `run_tests`, `run_tests_bench`, `run_tests_hil` and `run_tests_encoder` pass with 0 warnings; a decoder test reads a
  v10 record and every v1-v9 fixture unchanged.

**Verification.** Run the `test` skill for the four targets and the decoder's own test suite; record the BLG version and
the record size in `docs/firmware-versions.md`.

---

### WQ-008 Drive Feedforward Firmware — Ship the FFL-18 look-ahead feedforward as fw v39

- **Status:** claimed:round-20261130-2 · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-6) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8: D-119) · **Updated:** 2026-11-25 by orchestration session (thesis hand-off intake: D-127; the reconciled model is FFL-18; title changed from "Ship the drive reference feedforward as fw v39"; blocked on thesis WQ-143 Look-Ahead Phase Clock) · **Updated:** 2026-11-30 by orchestration session (thesis hand-off intake: thesis WQ-143 Look-Ahead Phase Clock merged on modeling main `525608d5`; D-620 to D-625 accepted by Ricky (thesis Review 1/3, 2026-11-29); the specification is `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` sections 6.3-6.6: the phase clock `driveFf_x` advanced by `DRIVE_FF_X_INC` = (Ts/t_sp)(1 + delta), correction delta = clamp(0.03 e, -0.05, 0.05) at each new frame (`DRIVE_FF_CLK_GAIN` 0.03, `DRIVE_FF_CLK_CAP` 0.05), five frames k-2..k+2 with x in [-1, `DRIVE_FF_X_HOLD` 2], the D-621 frame rules, logging of `driveFf_x`, `driveFf_xInc`, `driveFf_phErr`, and the D-623 bench criterion (phase error within +/- 0.5 frame at every new frame, replacing the D-533 spacing and dropped-frame checks; the D-533 host transcription criteria stand, D-625). Thesis WQ-173 FF Step 6 Spacing Check and WQ-171 Launch Event Values Refresh remain open on the modeling side) · **Updated:** 2026-11-30 by orchestration session (owner-review intake, Review 1/2: D-138 Feedforward Matches Modeling: implement the feedforward to match the thesis modeling repository's current main, with only the extensions a firmware build needs; report each extension relevant to the modeling back to the thesis modeling session and list them in the completion entry; WQ-047 archived) · **Updated:** 2026-11-30 by orchestration session (D-140 Signal Table Pi Hand-Off: WQ-053 is now Look-Ahead Signal Table; the Pi is assumed to implement that revision; the owner-verifiable flash line is unchanged) · **Updated:** 2026-11-30 by orchestration session (WQ-052 Look-Ahead Command Packet archived: the parsed fields are `driveFfLa_next[2]`, `driveFfLa_count`, `driveFfLa_frame`, `driveFfLa_micros` (PLAN.md block 6b-WQ-052); decide here the first-frame seed (boot `driveFfLa_frame` 0xFFFF makes a first frame 65535 read as a repeat with arrival 0) and where the `driveFfLa_*` globals reset (today nothing resets them)) · **Updated:** 2026-11-30 by orchestration session (WQ-007 Feedforward Constant Generation archived: every `DRIVE_FF_*` constant is generated by `controller_design_MIMO/synthesize_drive_siso.py` into `drive_controller_coeffs.h`; this item owns that generator too, because the FFL-18 shaper needs `FF_SHAPER["TAU_REF_S"]` set to one controller period (FF Table 4; it is still the prototype 0.020 s) and the phase-clock constants `DRIVE_FF_T_SP_S`, `DRIVE_FF_X_INC`, `DRIVE_FF_CLK_GAIN`, `DRIVE_FF_CLK_CAP`, `DRIVE_FF_X_HOLD` are emitted but unused. Report to the thesis modeling session (D-138), with the extensions of this item: firmware `DRIVE_FF_K_F` = float32(`force_per_amp()`) = 0.75378925 N/A, so FF Table 6 column `i_ff_fw` and `drive_feedforward_params.m` `p.fw` (K_F 0.7538, m_eff 3.5) no longer describe the firmware; `DRIVE_FF_X_INC` in float32 is 0.10000001; D-609 omits `driveFf_x` and `driveFf_phErr`, which FF section 6.6 step 13 logs) · **Updated:** 2026-11-30 by orchestration session (Ricky's request, relayed from the side session "btw: What's the difference?" (local_56862f86-2205-44b4-b636-cffa3cd36808): consider advancing the FFL-18 phase clock by measured elapsed time, `driveFf_x += dt / DRIVE_FF_T_SP_S` with dt from `micros()`, instead of the fixed `DRIVE_FF_X_INC` per tick, and likewise scale the shaper rate limit by dt (`dt * DRIVE_FF_A_MAX`) if FFL-18 keeps one. Reason: under WQ-050 Exact Drive Tick (deadline grid) individual ticks are 1136 / 2272 us at the measured loop, about 0.06 frame of non-accumulating per-tick phase error; a pure accumulator scales with dt exactly. The closed-loop drive law keeps its fixed 2 ms coefficients (no dt scaling of the Hanus states). Decide in the plan; if adopted it is an FFL-18 extension to report to the thesis modeling session under D-138) · **Updated:** 2026-11-30 by orchestration session (WQ-050 Exact Drive Tick archived: the shaper runs inside the drive wrappers on the once-per-tick token (`driveCtrlTickDue()`); every dependency is archived, so this item is ready)
- **Depends on:** — (WQ-004, WQ-007, WQ-050, WQ-052, WQ-053 archived) · **Blocks:** WQ-003, WQ-005, WQ-043, WQ-049, WQ-062

**Context.** The prototype (`adc47c1`) is compiled in but OFF (`teensy_controller/teensy_controller.ino:4390`
`#define USE_DRIVE_FEEDFORWARD 0`). fw v38 (`b73983f`, the C-04 drive law, `FW_VERSION 38` at
`teensy_controller.ino:4305`) is pending flash. Ricky ruled the feedforward on by default (D-119 Feedforward Enable
Policy). The thesis hand-off (D-127 Feedforward Handoff Go-Ahead) makes the shipped law the R-001 law with the FFL-18
look-ahead feedforward as fw v39; the `adc47c1` prototype stays a build option that is never run (thesis D-612 Fw39
Shipped Law, D-552 Firmware Version Plan; D-131 Firmware Version Plan: fw v39 contains at least the R-001 law with
FFL-18, and firmware items that land earlier ship inside it as fw v38 revisions). The
B-spline position comes from a tick counter re-synchronized slowly to frame arrivals, not from arrival time (thesis
D-550 Tick-Counter Phase Source); FF section 6.4 changes when thesis WQ-143 Look-Ahead Phase Clock lands, so this item
waits for it. The HIL legs (WQ-003 Feedforward HIL Legs) follow this item.

**Scope.**
- When thesis WQ-143 has landed, re-read `FF_RIPPLE_FIRMWARE_HANDOFF.md` sections 6.3, 6.4 and 6.6 steps 1-9.
- Through the `orchestrated-feature` skill: implement the FFL-18 shaper (frame buffer, fallback rules of thesis D-533
  as amended by D-550, the B-spline with the tick-counter phase, constants from WQ-007 Feedforward Constant
  Generation) on the WQ-052 Look-Ahead Command Packet fields and the WQ-050 Exact Drive Tick; enable it by default
  (`USE_DRIVE_FEEDFORWARD 1` or its FFL-18 successor, no State-98 key, no Pi toggle); keep the prototype as a build
  option; add the host shaper test of FF section 6.6; set `FW_VERSION` 39 (D-131), write the ledger row in
  `docs/firmware-versions.md` and the `.ino` changelog, run `self-review`, all four test targets and a Teensy 4.1
  compile.
- Out of scope: the bench A/B after the flash (the owner-verifiable line); the BLG fields (WQ-005 BLG Version 10).

**Acceptance.**
- Agent-verifiable: the four test targets pass with 0 warnings; the host shaper test passes; the Teensy compile passes
  in the bench and HIL configurations; the ledger row is present and marked PENDING FLASH.
- Owner-verifiable: the build is flashed after the Pi chain of WQ-053 runs and the FF section 7.3.3 packet-rate check
  passes; the bench A/B against the R-001 law with the feedforward off is recorded from BLG v10 logs (WQ-005; D-128 BLG
  V10 Feedforward Fields, no USB interim log).

**Verification.** Run the `test` and `self-review` skills; record the commit and the test counts in the completion
entry.

---

### WQ-003 Feedforward HIL Legs — Run the HIL drive legs with the drive feedforward enabled

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** hil · **Env:** hil-rig
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0m-1) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 2/8: D-119) · **Updated:** 2026-11-30 by orchestration session (D-141 HIL Campaign Goals Fw39: the hold no longer applies; this item runs as block B of WQ-062 Fw39 HIL Campaign, with the 33-byte frame send from WQ-060 HIL Look-Ahead Frame Send and the fw v39 expectations from WQ-061; the drive stimuli stay identical to fw v37 and the bench)
- **Depends on:** WQ-008, WQ-060, WQ-061 · **Blocks:** —

**Context.** Commit `adc47c1` (merged in `68ca745`, 2026-11-23) added a 2-DOF drive reference feedforward on top of
fw v38 behind `USE_DRIVE_FEEDFORWARD`, default OFF (`teensy_controller/teensy_controller.ino:4390`), so the default
build is fw v38 bit for bit. The simulation on the nominal plant predicts a step overshoot of at most 1.3 % (fw v38
8.9-22.5 %), a UDDS 50 Hz RMS speed error of 0.0024 m/s (fw v38 0.0050) and a braking peak of -6.3 A (fw v38 -12 A).
Nothing was measured on the HIL rig or the bench (`docs/drive_ff_prototype.md` section 6, "Not done: HIL campaign,
bench run, flash"). Section 4.6 of that note predicts that the 1x ripple current is unchanged by the feedforward. These
drive legs are not part of the held EMS campaign program (Q-01 HIL Campaign Hold); the 2026-11-04 drive-ripple run
took place under the hold. The legs run after the feedforward firmware is implemented (D-119 Feedforward Enable
Policy). **Updated 2026-11-25 (thesis hand-off intake, D-127):** the feedforward under test is now FFL-18, which
needs the HIL `PiCommander` to send one 33-byte frame per 20 ms with look-ahead (`FIRMWARE_HANDOFF_PLAN.md` FW-6, in
the parking lot until thesis WQ-144 HIL PiCommander Frame Send writes its procedure); the two images compare
FFL-18 on and off, and the prototype figures above are superseded as the prediction.

**Scope.**
- Build two HIL images (`HIL_SIM 1`, `USE_ETHERNET 1`) of the WQ-008 Drive Feedforward Firmware build: with
  `USE_DRIVE_FEEDFORWARD 0` and with `1`.
- Run `ems-drive-cycle`, `ems-y-b30-v1`, `drive-ripple-meas`, `drive-ripple-force` and `pi-silence` on both images
  (`docs/HIL_USER_MANUAL.md` section 5, "Running a subset").
- Compare the drive-ripple 1x currents, the step overshoot and the Run-window RMS speed error (v_actual - cmd_v_sp,
  State 2, t >= 2 s, as in the CLAUDE.md addendum of 2026-11-04) between the two images.
- Record the result in `docs/drive_ff_prototype.md` section 6 and close its section 7 item 5.
- Out of scope: changing the feedforward default (D-119 Feedforward Enable Policy); suite band re-pins for the step
  region (record the new figures only).

**Acceptance.**
- Agent-verifiable: `docs/drive_ff_prototype.md` states, per leg, both images' 1x currents, step overshoot and RMS
  speed error, with the report folder names.
- Owner-verifiable: the two HIL runs completed on the rig; the ripple-leg 1x currents of the two images agree within
  the suite's +/-15 % lock-in band; the step overshoot with the feature ON is below the fw v38 figure.

**Verification.** Run the `hil-agent-analysis` skill on the two report folders; cite the folder names in the completion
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
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0l-4 and 0k-4) · **Updated:** 2026-11-24 by orchestration session (owner-review intake, Review 1/1: D-126)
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

### WQ-023 HIL Tooling Housekeeping — Fix the stale replay fw-version pin and the failing dp_results_db test

- **Status:** claimed:round-20261130-2 · **Priority:** P3 · **Size:** S · **Track:** tooling · **Env:** any
- **Added:** 2026-11-23 by legacy-queue migration (from legacy WORK_QUEUE 0k-3c) · **Updated:** 2026-11-30 by orchestration session (D-141 HIL Campaign Goals Fw39: prerequisite of WQ-062 Fw39 HIL Campaign; the replay suite's next run is against fw v39, so bump `TARGET_FW_VERSION` to 39; the dp_results_db failure is also in WQ-058 Tools Test Triage's list, and whichever item lands second records the other)
- **Depends on:** — · **Blocks:** WQ-062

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

### WQ-058 Tools Test Triage — Triage the pre-existing tools pytest failures to a clean or documented baseline

- **Status:** claimed:round-20261130-2 · **Priority:** P2 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-30 by orchestration session (round-20261130-1, WQ-056 EMS Tooling Mass Resolve follow-up)
- **Depends on:** — · **Blocks:** —

**Context.** WQ-056 EMS Tooling Mass Resolve took a tools pytest baseline at `33af39d` and found more failures than the
"three pre-existing" its item assumed. Miniforge (`C:/Users/ricky/miniforge3/python.exe -m pytest tools/
--ignore=tools/test_figures.py`): "8 failed, 3411 passed, 18 skipped, 2 xfailed, 1 error". Stdlib
(`.venv_hil/Scripts/python.exe -m pytest tools/ --ignore=tools/test_figures.py`): "5 failed, 2654 passed, 97 skipped, 1
xfailed, 2 errors". All reproduce in isolation and none is EMS-related: three `rail_spectral` tests (and a stdlib
collection error there); `test_dp_results_db::test_every_stored_record_is_still_reachable_by_its_own_key` (75 vs 101,
known since the 2026-11-04 addendum); two `test_drive_ripple` failures from reading `tools/*.py` with the cp1252 default
(they pass with `PYTHONUTF8=1`); `test_governor_fw28_equivalence::test_the_closed_loop_trajectory_matches_at_the_greedy_operating_point`;
`test_sdp_alpha_sweep::test_hil_csv_columns...`; `test_hil_ems_comparison::test_regret_figure...` (stdlib); a collection
error in `tools/pcb/corridor_route/smd_ban_test.py` (no `shapely`). Known wall-clock flakes
(`test_the_search_width_reads_no_clock`, `test_transition_roll_slices_and_completes`) fire under load and pass alone. A
red baseline hides new regressions: every round has to diff failure sets by hand.

**Scope.**
- For each failure, find the cause and the commit that introduced it, then either fix it (a test or tool defect), mark it
  `xfail` / `skipif` with the reason and the condition (a missing optional dependency, a gitignored local artifact), or
  re-pin it from measurement (D-136 Test Re-pin Rule; never widen a tolerance to hide a change).
- Fix the cp1252 reads in `tools/test_drive_ripple.py` by opening files with `encoding="utf-8"`.
- Exclude or guard the `tools/pcb/` collection so the tools suite does not need `shapely`.
- Record the resulting baseline (both interpreters) in the completion entry.
- Out of scope: firmware and `test/`; the HIL campaign (D-115); EMS table or band changes (WQ-056, archived).

**Acceptance.** Both tools suites run with 0 failures and 0 collection errors, apart from failures that are explicitly
`xfail` with a stated reason; each change names its cause.

**Verification.** Run both suites twice (once alone, to separate the wall-clock flakes); record the counts and the
per-failure disposition table in the completion entry.

---

### WQ-059 Latched Fault Telemetry — Send only latched faults to the Pi; keep transient bits on the SD log

- **Status:** queued · **Priority:** P1 · **Size:** L · **Track:** firmware · **Env:** any
- **Added:** 2026-11-30 by orchestration session (round-20261130-1 follow-up; D-141 to D-143 rulings)
- **Depends on:** — · **Blocks:** WQ-062

**Context.** The telemetry `fault_flags` word (offset 13, u16, `sendTelemetry()` at
`teensy_controller/teensy_controller.ino:8014`, packed at `:8051`) carries the live word that `detectFaults()`
(`:7376`) clears and rebuilds every tick. Several bits are set as transient indications without a latch: UV_FC on every
H-20 purge dip (`:7518`, fw v30 dwell), OV_BUS (`:7408`), and the armed-dwell UV_BATT / UV_BUS. The signal table's Pi
safety rule S-11 (`references/FCHEV_Signal_Table_2026-11-30A.xlsx`, Safety & Timeouts) enters SAFE on any
`fault_flags` bit, so a real Pi would stop a run at every purge (Q-29 Pi Fault Bit Rule). Ricky ruled that the Teensy
sends only real latched faults to the Pi, and that transient benign faults stay local and are logged only on the SD
card (D-142 Latched Fault Telemetry). S-11 then stays as written. `triggerFault()` (`:7340`) ORs the cause bit and
`FAULT_ERROR` (0x8000) into `fault_flags` and latches the first cause in `error_code`.

**Scope.**
- Through `orchestrated-feature`: change what `sendTelemetry()` puts in the telemetry `fault_flags` field so that it
  carries only latched faults: zero while no fault is latched; once latched, the latched cause bits with `FAULT_ERROR`.
  Define precisely which bits count as latched (for example a latched word captured in `triggerFault()`, or a mask) and
  state the choice in a design note section; the transient bits that `triggerFault()` ORs in after the latch must not
  reach the Pi as new causes.
- The internal `fault_flags` that the control and fault logic read stays unchanged. The SD log (BLG `r.fault_flags`,
  `:6664`) keeps the full live word with the transient bits, and the HIL observation frame (`hilPackOutputFrame()`,
  `:4985`, offset 13) keeps the full word too, so that the HIL suite's transient-bit checks (`tools/run_hil_suite.py`,
  `tools/hil_plant_sim.py` observation decode) keep their evidence. List every reader of the telemetry `fault_flags` in
  `tools/` (for example `tools/test_pi_bridge_v4.py`, the PiCommander's telemetry parse if it has one) and adjust those
  that assumed transient bits; never widen a tolerance (D-136 Test Re-pin Rule).
- The packet layout, length (58 B), checksum span and `PROTOCOL_VERSION` stay unchanged (v4); this is a change of a
  field's meaning, so update PLAN.md section 6b's description of `fault_flags` and the telemetry protocol memory note.
- Hand the change to the Pi as a new signal-table revision copied from the newest one (D-140 Signal Table Pi Hand-Off):
  `references/FCHEV_Signal_Table_<YYYY-MM-DD>A.xlsx` with `docs/signal_table_changes_<YYYY-MM-DD>.md`; the revision
  states the new `fault_flags` meaning in the Packet Format sheet (row H22 documents the transients today) and confirms
  S-11 unchanged. If WQ-011 Telemetry Protocol V5 or another item has written a newer revision first, copy from that one.
- Add a `docs/firmware-versions.md` row-38 "rev" line (fw v39 ships it under D-131); do not bump `FW_VERSION`.
- Out of scope: the telemetry v5 layout (WQ-011 Telemetry Protocol V5); fault thresholds and dwells; the HIL observation
  frame layout; the Pi code under `references/EMS/` (D-102).

**Acceptance.**
- The four test targets pass with 0 warnings. Tests show: a purge-class UV_FC dip that does not latch leaves the
  telemetry `fault_flags` at 0 while the BLG record and the HIL observation frame show the UV_FC bit; a latched fault
  sends its cause bit and 0x8000; a transient bit raised after the latch does not appear in telemetry.
- The new signal-table revision and its change log exist; the tools suites that read telemetry `fault_flags` pass.

**Verification.** The `test` and `self-review` skills; the tools tests that read `fault_flags` (both interpreters); record
the counts and the signal-table file name in the completion entry.

---

### WQ-060 HIL Look-Ahead Frame Send — Make the HIL PiCommander send the 33-byte look-ahead command frame

- **Status:** claimed:round-20261130-2 · **Priority:** P1 · **Size:** M · **Track:** tooling · **Env:** any
- **Added:** 2026-11-30 by orchestration session (round-20261130-1 follow-up; D-141 to D-143 rulings); promoted from the parking-lot bullet FW-6 HIL PiCommander Frame Send
- **Depends on:** — · **Blocks:** WQ-061, WQ-003

**Context.** fw v39 runs the FFL-18 look-ahead feedforward (WQ-008 Drive Feedforward Firmware), which needs the 33-byte
command packet that WQ-052 Look-Ahead Command Packet added to `receiveCommands()` (bytes 0-20 as the 22-byte packet;
21 N = 2; 22 u16 frame index; 24 / 28 f32 setpoints j+1 / j+2; 32 XOR of bytes 1-31; command protocol 2; layout in
`references/FCHEV_Signal_Table_2026-11-30A.xlsx`, WQ-053 Look-Ahead Signal Table). The HIL `PiCommander`
(`tools/hil_plant_sim.py:3117`) sends only the 22-byte packet at `PI_CMD_HZ` 50 Hz through `pack_pi_command()`
(`:3102`), so no HIL run exercises the look-ahead (thesis `FIRMWARE_HANDOFF_PLAN.md` FW-6). The thesis modeling session
reports that its procedure item, thesis WQ-144 HIL PiCommander Frame Send, has no code and that the bench repo can
implement it now, since the layout is fixed; it will check the result against its procedure. Its planned content: a
`lookahead` switch (default off), one 33-byte packet per 20 ms frame (thesis D-532), the own frame index mod 65536,
hold-present when no future value is known, end-of-profile and pi-silence behaviour, and a host byte check against FF
Table 2. Under D-141 HIL Campaign Goals Fw39 the fw v39 campaign runs the drive legs with the look-ahead both off and on.

**Scope.**
- Add a `lookahead` option to `PiCommander` (default off: the 22-byte stream stays byte-identical) that sends one
  33-byte packet per 20 ms frame with N = 2, the frame index, the setpoints of the next two frames from the scenario's
  speed profile, and the XOR checksum; hold the present setpoint when no future value exists (profile end).
- Keep pi-silence and comm-loss behaviour identical in both modes (no packet in a silence window).
- Expose the option on the `run_hil_suite.py` / `hil_plant_sim.py` command lines and in the scenario definitions so
  that a leg can run with it on or off; record the mode in the run metadata.
- Add fault-injection hooks for the `lookahead-fallback` leg of WQ-061: a switch to 22-byte packets mid-run, dropped
  frames, late frames.
- Tests: a byte-level check of the packet against the signal-table layout (offsets, little-endian, checksum span 1-31);
  the default-off byte identity against a captured constant; frame-index wrap at 65536.
- Document it in `docs/HIL_USER_MANUAL.md` and `docs/HIL_SCENARIOS.md`.
- Out of scope: firmware; new legs and expectations (WQ-061 Fw39 HIL Suite Readiness); the thesis procedure text.

**Acceptance.** The stdlib and numpy tools suites pass with no new failures against the WQ-058 Tools Test Triage
baseline; the new tests pass; with the option off, the command stream is byte-identical to the current one.

**Verification.** Run both Python suite sets; record the counts and the new test names; report the packet layout check to
the thesis modeling session (thesis WQ-144) through the completion entry's Follow-ups.

---

### WQ-061 Fw39 HIL Suite Readiness — Prepare the HIL suite expectations and new legs for the fw v39 campaign

- **Status:** queued · **Priority:** P1 · **Size:** M · **Track:** hil · **Env:** any
- **Added:** 2026-11-30 by orchestration session (round-20261130-1 follow-up; D-141 to D-143 rulings)
- **Depends on:** WQ-060 · **Blocks:** WQ-062, WQ-003

**Context.** D-141 HIL Campaign Goals Fw39 sets the campaign goals and makes the fw v39 campaign partial: every leg
except those that need FC charging, which wait for fw v40 (D-143 FC Charging In Fw40). The plan is
`docs/hil_campaign_plan_fw39.md` (blocks A to D, the thesis writing requirements W1-W11 in section 4.5 and the modeling
requirements in section 4.6). The suite expectations were set on fw v28 and a 9-leg subset ran on fw v37
(`hil_report_20261104_125053`). fw v39 changes the drive tick (WQ-050 Exact Drive Tick), the drive law mass (WQ-051), the
feedforward (WQ-008) and the command packet (WQ-052).

**Scope.**
- Classify every suite leg as fw v39 (runs), fw v40 (needs FC charging; for example `charge-cruise`, `charge-regen`,
  `regen-harvest-true` and the charge windows of the ftp75c legs — check each against `FC_CHARGE_ALLOWED` 0) or
  dropped, and add a plan selector (`--plan fw39` or equivalent) that runs the fw v39 set; the fw v40 set is listed in
  `docs/hil_campaign_plan_fw39.md`.
- Re-derive the fw v39 expectations: the drive-ripple predictions from the generated `drive_controller_coeffs.h` through
  `tools/drive_ripple.py`, step settling and overshoot bands, with the feedforward off and on. The drive stimuli stay
  identical to fw v37 and the bench (the step, the four 10 s holds, the 58 s cycle): do not re-tune the ripple
  scenarios (thesis writing requirement W4).
- Add scored checks: the WQ-050 mean drive-tick period (2000 us) from the WQ-055 loop-timing fields, the look-ahead
  packet rate, and the feedforward phase error (thesis D-623, within +/- 0.5 frame at every new frame) where the HIL
  frames expose it; state where a check needs WQ-008 or WQ-005 fields and leave it pending if they are not merged.
- Add the legs `exact-tick`, `lookahead-fallback` (uses the WQ-060 hooks), a share step (0.5 to 0.7 at 5 s into a 10 s
  hold at 2.7 m/s) and an injected purge dip that reads the UV_FC dwell without a latch.
- Set the replay suite's target per WQ-023 HIL Tooling Housekeeping if that item has not landed.
- Document the legs in `docs/HIL_SCENARIOS.md`.
- Out of scope: running the campaign (WQ-062 Fw39 HIL Campaign); the purge-prediction scenarios (WQ-045 HIL Purge
  Scenarios, which need WQ-044 Purge Prediction Scheme); EMS hydrogen bands, frontiers and the parked ideas I-16 to I-28.

**Acceptance.** Each new leg runs end to end in the offline host plant; both Python suite sets pass with no new failures
against the WQ-058 baseline; the leg classification table is in `docs/hil_campaign_plan_fw39.md`.

**Verification.** Run both Python suite sets and one offline run of each new leg; record the counts.

---

### WQ-062 Fw39 HIL Campaign — Run the partial fw v39 HIL campaign and hand the results to the thesis

- **Status:** blocked:owner-machine · **Priority:** P1 · **Size:** M · **Track:** hil · **Env:** hil-rig
- **Added:** 2026-11-30 by orchestration session (round-20261130-1 follow-up; D-141 to D-143 rulings)
- **Depends on:** WQ-008, WQ-005, WQ-059, WQ-061, WQ-023 · **Blocks:** —

**Context.** D-141 HIL Campaign Goals Fw39 lifts the D-115 hold with three goals (simple EMS strategies shown to work,
general firmware validation, HIL results for the thesis) and makes the fw v39 campaign partial: the FC-charging legs
wait for fw v40 (D-143 FC Charging In Fw40). The plan is `docs/hil_campaign_plan_fw39.md`. WQ-003 Feedforward HIL Legs is
its block B (feedforward off and on).

**Scope.**
- Build the HIL image of fw v39 (`HIL_SIM 1`, `USE_ETHERNET 1`, `BENCH_TEST 0`) as its own commit naming the mode, and
  flash the HIL Teensy (owner).
- Run blocks A to D of the plan with the WQ-061 fw v39 plan selector; block B is WQ-003 Feedforward HIL Legs.
- Analyse each report folder with the `hil-agent-analysis` skill (two live agents at most).
- Write a committed hand-off document with every number the thesis cites (leg, window, source file), in the form of
  `docs/HANDOFF_H2_MAP_20260909.md`, and a CLAUDE.md campaign addendum; send the report paths to the thesis writing
  session (TW-112, TW-144) and the modeling session.
- Out of scope: the FC-charging legs (fw v40); EMS evaluation; the power-share replay until the thesis modeling session
  retargets its procedure to fw v39.

**Acceptance.**
- Agent-verifiable: the hand-off document and the addendum exist; every FAIL is classified (board defect, simulator
  artefact, stale expectation).
- Owner-verifiable: the campaign ran on the rig at the fw v39 HIL build.

**Verification.** The `hil-agent-analysis` ledgers; cite the report folders in the completion entry.

---

## Parking lot

Ideas noted but not yet turned into items (an exploratory session may
promote one with `work-queue-add`):

- **Fw40 FC Charging HIL Legs** (2026-11-30, D-141 / D-143): the HIL legs that need FC charging (the fw v40 set in `docs/hil_campaign_plan_fw39.md`, classified by WQ-061) run on fw v40 with `FC_CHARGE_ALLOWED` 1 and the BQ25798 charger. Promote when WQ-043 BQ25798 Charger Firmware lands.
- **D16 Lever Mass Rewalk** (2026-11-30, from WQ-056): the walked H-20 lever constants `EMS_LEVER_H20_WALK_*` in `tools/sdp_ems_solver.py` re-walk at the as-built mass to L_share 0.5671181 (-60 ppm) and L_chg(0.88) 0.3810448 (+8 ppm), inside their +/- 2 % spread, so they were held; the measured-era charge lever was not re-walked. Promote if the EMS rework needs the levers at ppm precision.
- **Charger Sim Mass Literal** (2026-11-25, from WQ-051): `hardware/charger_evm_r8/sim/regen_nocut/run.py` hard-codes `M_EFF = 3.5`; align it with the as-built 3.54873559723 kg or record it as an era value when the charger sim is next run.
