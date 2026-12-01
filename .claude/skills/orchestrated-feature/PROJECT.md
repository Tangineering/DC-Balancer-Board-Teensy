# orchestrated-feature — project specifics (DC-Balancer thesis repo)

<!-- Read by the `orchestrated-feature` skill before every round. SKILL.md is the kit's generic
procedure and is refreshed by the kit installer; everything specific to this repo lives here.
Created 2026-11-23 from the repo's pre-kit orchestrated-feature SKILL.md (distilled from the fw v4
round 2026-08-12 and five earlier orchestrated rounds 2026-07-31 to 2026-08-11). Sections beyond
the kit template ("Review lenses", "Stage additions", "Non-firmware rounds") carry content the
generic procedure does not have; the skill reads them as part of this file. -->

## Code layout

- `teensy_controller/teensy_controller.ino` — the whole Teensy 4.1 firmware (one file). It and
  `test/` are ONE integration unit: two firmware items may be implemented in parallel worktrees only
  when they touch disjoint state (the selector, the share setpoint and the charge path couple items
  even across disjoint functions); a parallel branch does not bump `FW_VERSION`. Integration is
  serial: one merge, then one `FW_VERSION` bump, one row in `docs/firmware-versions.md`, all four
  test targets and one self-review on the combined diff.
- `test/` — host-native C++ suite: `test_main.cpp` `#include`s the `.ino` against the mock headers
  (`mock_arduino.h`, `mock_wire.h`, `mock_spi.h`, `mock_vesc.h`, `mock_sd.h`), plus the harness
  targets (`encoder_defect_harness.cpp`, `gov_ceiling_harness.cpp`, `gov_fw28_harness.cpp`).
- `controller_design/`, `controller_design_MIMO/` — plant models and controller synthesis; they
  GENERATE `share_controller_coeffs.h` and `drive_controller_coeffs.h` (never hand-edited; the
  `regen-coeffs` skill only).
- `tools/` — Python HIL tooling (`hil_plant_sim.py`, `run_hil_suite.py`, `governor_model.py`,
  `ems_walk.py`, `mpc_ems.py`, the DP/SDP generators, `h2_map.py`), the BLG decoder and
  `benchlog_analysis/`, `rosbag_analysis/`, `pcb/` (KiCad generators), with `tools/test_*.py`.
- `hardware/charger_evm_r8/` — charger EVM boards; changed only through its `gen/` scripts.

## Checks

- **Fast checks** (implementer may run): syntax-check through the test TU from `test/`:
  `g++ -std=c++17 -Wall -Wextra -fsyntax-only -I. -I../teensy_controller -I../controller_design -I../controller_design_MIMO -DBENCH_TEST=0 -DNO_ETH_WARNING test_main.cpp`,
  and again with `-DBENCH_TEST=1 -Wno-unused-function`. g++ is MSYS2 UCRT64
  (`/c/msys64/ucrt64/bin`; set TMP/TEMP to a writable folder). For tooling:
  `.venv_hil/Scripts/python.exe -m py_compile <file>`.
- **Test suite**: the `test` skill (never `make`: `mingw32-make` from PowerShell silently reuses
  stale binaries). Four targets: `run_tests` (`-DBENCH_TEST=0 -DHIL_SIM=0`), `run_tests_bench`
  (`-DBENCH_TEST=1 -DHIL_SIM=0`), `run_tests_hil` (`-DHIL_SIM=1 -DUSE_ETHERNET=1`),
  `run_tests_encoder`. Check the binaries' timestamps changed; report counts from the run output.
- **Python tests**: stdlib suites `.venv_hil/Scripts/python.exe -m pytest tools/ --ignore=tools/test_figures.py`;
  numpy suites `C:/Users/ricky/miniforge3/python.exe -m pytest tools/ --ignore=tools/test_figures.py`
  (both collect clean with 0 failures since WQ-058, 2026-11-30; add `PYTHONUTF8=1`). Bare
  `python` is the Windows Store stub. Known wall-clock flakes under concurrent load (pass alone;
  WQ-025): `test_the_search_width_reads_no_clock`, `test_transition_roll_slices_and_completes`,
  `test_the_census_and_trajectory_are_wall_clock_free`, `test_the_roll_slice_overshoot_is_one_chunk_not_one_item`.
- **Tracked binaries**: `test/run_tests*.exe`, `test_bench.exe`, `test_prod.exe`, `test_runner.exe` are
  tracked in git; build into a scratch directory or `git restore` them, never commit rebuilt ones.
- **Slow regression checks** (orchestrator only): a Teensy compile of the `.ino` with the flags as
  committed (available since 2026-11-30: `"/c/Program Files/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
  compile -b teensy:avr:teensy41 --build-path <scratch> --warnings default teensy_controller` from the repo root; for
  another configuration pass defines through `--build-property "build.flags.defs=-D__IMXRT1062__ -DTEENSYDUINO=160
  -DHIL_SIM=0 -DUSE_ETHERNET=0 -DBENCH_TEST=1"` — the Teensy recipe IGNORES `compiler.cpp.extra_flags`, so a `-D` given
  that way silently does nothing; compare the FLASH/RAM lines between configurations to confirm the defines took); for HIL-affecting changes, the HIL fast set (`docs/HIL_USER_MANUAL.md` section 5
  "Running a subset") — needs `Env: hil-rig`, otherwise SKIPPED with the reason.
- **UI runtime verification**: none (no UI). Bench behaviour is owner-verifiable (`Env: bench`).
- **Documentation pass**: `FW_VERSION` bump + `docs/firmware-versions.md` row (verify the
  implementer did it), `PLAN.md` sections touched (State-98 command set §9, layouts §6b), any
  whitepaper / `docs/boost-bringup-debug.md` entry the evidence trail needs, and a proposed
  `CLAUDE.md` status addendum as TEXT in the report (the operator writes `CLAUDE.md`). Then the
  mandatory `self-review` skill (CLAUDE.md "Standard practice: post-implementation self-review").

## Model overrides

None. (The Stage 3 Opus lens is re-aimed, not re-modelled: see "Review lenses".)

## Review lenses

The kit's Stage 3 lens pair is for data-integrity code. This repo uses:

- **Firmware rounds — Opus, safety/sequencing lens** (replaces the kit's data-integrity lens):
  bus-darkening, last-source, back-feed (a disabled TPS61288 passes regen through its body diode),
  hot-plug of the discharged V-MOT node, boot-lock, fault-path liveness, latch/flag lifecycle
  (enumerate every set/clear site), frozen-path staleness, operator-convention conformance (who
  else stops or owns the motor?), and the interaction of the new code with every OTHER writer of
  the same pins/state. It lists hazards checked and found CLEAN, not just findings.
- **Firmware rounds — Sonnet, correctness/test-fidelity lens**: the kit's lens, plus state-machine
  holes.
- **Tooling rounds** — data-integrity/atomicity/packaging (uninitialized buffers, non-atomic
  writes, exception swallowing, frozen-exe/import paths, cp1252 console prints) vs a
  contract-checklist lens (API signatures, CLI contracts, README and design-note claims). Scope
  the reviewers by file ownership when the lenses overlap.
- **High-risk rounds** may run the Codex adversarial loop (`adversarial-doc-review` +
  finding-verifier agents) in place of, or beside, the two-lens pass.

## Stage additions

- **Stage 0, operator-interface conventions.** Any new State-98 mode obeys: the universal `X`
  stop, single-line command parsing, the 500 ms status readout, `Q` exit semantics (→ State 1,
  `MOT_PWR_ENABLE` forced LOW), and the SD logging lifecycle (`logDrainTick()` discipline).
- **Stage 0, cross-feature check.** When features share a code path, name which existing tests'
  inputs now fall in the other feature's domain (the fw v4 vacuous-test HIGH).
- **Stage 2.** Every new global gets a `reset_test_state()` obligation; say which build section
  (production vs bench vs HIL) each test belongs in; prefer per-test setup over changing
  `reset_test_state()` defaults that existing tests exercise. The test agent never edits the `.ino`.
- **Stage 4.** Expect fixture breakage when a fix adds a guard predicate (fw v4: 39 failures from
  one `boostEnabled` term) — itemize it to the test agent as an expected cost, not a bad-fix signal.
- **Parallel Stage-1 siblings** (tooling): when one consumes a file the other writes, put the exact
  signature/contract in both prompts — "code against it via lazy import; do NOT create or edit the
  sibling's files". The test-writer stage stays mandatory for tooling.

## Integration-surface checklist

For a value the change touches, grep every reader and writer in:

- the firmware: the state functions (`doState0/1/2/3/98/99`), `chargingControl()`,
  `powerBalance()` / `applyShareRatio()`, the governor and source-selector latches,
  `detectFaults()`, the `assert*Enable()` guards (`assertFcChargeEnable()`,
  `assertMotPwrEnable()`), the State-99 teardown phases;
- the wire and log layouts: telemetry v4 (58 B, checksum over bytes 1–56) and the 22-byte command
  packet (`protocol-bump` skill; the Pi bridge parses fixed offsets), the BLG record
  (`tools/decode_benchlog.py`), the HIL 40-byte injection and 18-byte observation frames
  (`docs/HIL_MODE.md`);
- the tools mirrors: `tools/governor_model.py` and its equivalence harnesses, `tools/hil_plant_sim.py`,
  `tools/run_hil_suite.py` scoring;
- the docs: `PLAN.md` §6b/§9, `docs/firmware-versions.md`, the pin map against
  `references/Scale Car Teensy IO - IO.csv` (`pinmap-audit` skill).

## Mechanisms to mirror

- A new filtered fault → the OV persistence filter / the armed leaky-dwell UV shape (fw v30,
  `docs/fw30_fc_purge_uv.md`).
- A new latch or source decision → the fw v28 source selector (`docs/fw28_source_selector.md`).
- A current bound → the fw v26 current-ceiling governor (`docs/fw26_current_ceiling_governor.md`).
- A new State-98 profile → the `Y`/`W` combo profiles (shared `advanceComboRegion()` walk).
- A new generated controller → `regen-coeffs` and the drive-law generator (fw v37/v38).
- A cadence whose MEAN must be exact → `deadlineDue()` (WQ-050 deadline grid: anchor advances by
  the period, minimum gap between fires, re-anchor only at two or more periods late), not
  `rateLimitDue()`, which re-arms from the fire and rounds every period up to the next loop pass.
- A choice between two control laws that share state → the WQ-008 drive-path selection
  (`driveFfPathSelected()` / `driveFfPathLast`): the path in use changes only at a reset or while
  the loop is held at rest (the zero cutoff), never mid-motion.

## Conventions and invariants

- CLAUDE.md §2 sequencing rules (`FC_CHARGE_ENABLE` only after `BT_BUS_ENABLE` and `REGEN_ENABLE`
  are LOW, enforced by guard), the back-feed rule, the `MOT_PWR_ENABLE` hot-plug guard, the
  last-source guard, one-shot actuation exactness, a non-blocking fault path (nothing stalls
  `detectFaults()`).
- "What NOT to change" (CLAUDE.md): the motor and power-share PIs and their `sampleTime` gating,
  the encoder ISRs and `updateWheelSpeed()` velocity math, the UDP framing, the 5-state structure.
- No invented values: an unknown constant is `// TODO(calibrate)` or `// TODO(verify: <file>)`;
  every register, scale factor and limit cites its source.
- The `.ino` is committed AS FLASHED (flags = the mode on the testbench); a flag change is a
  deliberate commit naming the mode.
- Implementer deviation license: deviate where the spec conflicts with an invariant, and document
  it — the finding can be right while its suggested fix is wrong (fw v4 S2 vs the State-99 drain).

## Protected paths

`references/Scale Car Teensy IO - IO*.csv`, the PSCAD files, `share_controller_coeffs.h` and
`drive_controller_coeffs.h` (generated), board and footprint files (`*.kicad_pcb`, fab packages —
change only through `gen/` scripts), `HIL Results/`, `logs/`, `references/Datasheets/`. Tests use
temp directories.

## Failure-mode instances

| Failure mode | Instance in this repo |
|---|---|
| Integration-surface bug (other writers of the same state) | fw v4 S1: `chargingControl()` re-closed a latched switch in ≤ 20 ms (2026-08-12) |
| Spec error that violates an invariant | fw v4 completion-restore gap; a reviewer's S2 fix vs the State-99 drain (2026-08-12) |
| Boot-lock from new fault arming | fw v4 S3 (bring-up P3 sag), S4 (boosts-off collapse) (2026-08-12) |
| Test that passes with the feature broken | governor probes below `DROOP_R_MIN` became latch-owned (fw v4); fw v28 k_d-freeze test self-healed the same tick (2026-09-08) |
| Cross-feature test-domain collision | governor test setpoints inside the latch's domain (fw v4) |
| Operator-convention miss | the trapezoid profile ignored the universal `X` stop |
| Wrong fact in an orchestrator brief | `trap_phase` 1/2/3 vs the firmware's 0/1/2 |
| Fixture rot from a new guard precondition | 39 failures from the `boostEnabled` term (fw v4); four `chargingControl()` fixtures passed with FC_BUS never HIGH (fw v28) |
| Stale-binary green run | `mingw32-make` from PowerShell; timestamps checked at Stages 3 and 5 |
| Untested surface in a tooling round | the one tooling round that dropped the test-writer stage |
| Instrument stamped with the scheduler's own timestamp | WQ-055: the drive-tick interval was stamped with `rl_motor_last`, which a deadline-scheduled exact tick (WQ-050) would make read 2000 us forever; caught by the Opus safety lens, fixed to a separate `micros()` read (2026-11-25) |
| Catch-up threshold that silently drops ticks | WQ-050: the deadline grid re-anchored when a fire was one period late, so any single loop pass over ~2 ms dropped a tick and the "exact" mean drifted (2002-2049 us at 1 % long passes); the cadence tests used only a uniform loop; caught by the Opus safety lens with a scratch simulation, fixed to a two-period threshold with long-pass tests (2026-11-30) |
| Test pinned to an incidental scheduler phase | WQ-050: the encoder-flip recovery test passed only because the old gate fired on odd 1 ms ticks; the fix ran it at both grid phases (2026-11-30) |
| First-record window carry-over | WQ-055: the loop-period max window accumulates from boot, so BLG record 1 would carry setup and log-open stalls; caught by both lenses, fixed by a take-at-log-open rule for WQ-005 (2026-11-25) |
| Implementer extension that reintroduces the defect it found | WQ-008: a local 50 Hz frame clock for frame-less setpoint sources would have put the implementer's own Finding A (50 Hz a_ref pulses, about 9 A, on any ramp under the no-look-ahead hold rule) on every State-98 profile; rejected at the orchestrator's adjudication in favour of the feedback-only law (2026-11-30) |
| Safety condition enforced only by procedure | WQ-008: "flash fw v39 only after the Pi sends 33-byte frames" had no firmware guard; caught by the Opus safety lens, fixed with the `driveFfLa_laSeen` latch, which in turn made a mid-motion path switch reachable and needed the deferred adoption (2026-11-30) |
| Test stimulus moved to dodge a product interaction | WQ-008: the encoder-flip fixture's FF variant moved from 1.0 to 1.2 m/s because FFL-18 delayed the runaway detector; caught by the Sonnet correctness lens; the 1.0 m/s case now pins the delay (flip at tick 1003 against 517) and the detector change is queued (2026-11-30) |
| Mutation survivor on a deferred-state line | WQ-008: deleting the per-tick cutoff adoption of the drive path passed every test (the entry-edge reset masked it); caught by the correctness lens's mutation run, pinned by a standstill start-up test (2026-11-30) |
| Buffer-size change that crosses a library's internal I/O boundary | WQ-005: raising the BLG drain chunk from 464 B to 516 B (3 records) let one SdFat `write()` program two card sectors at file offset 508 mod 512, and only the first is covered by `logDrainTick()`'s `isBusy()` guard (the second waits in `waitTransferComplete()`, bounded by a 1 s card timeout); the comment claimed "the per-tick card work is that of v9". Caught by the Opus integrity lens reading the Teensy core's SdFat source; fixed by `logDrainChunkBytes()` dropping one record when a write would program two sectors, pinned by a catch-up test over the mock (2026-11-30) |
| Validity flag that releases one record too early | WQ-005: the decoder's `drive_tick_inherited` dropped to 0 at the first in-log `drive_tick_seq` change, but that first interval starts at an execution before the log opened (a pause, saturated at 65535 us, or a pre-open tick), so a statistic filtered on the flag ingested it; also a 0 interval (no measurement yet) read as valid. Caught by the Sonnet correctness lens (and the integrity lens for the 0 case); fixed by counting executions since record 1 (valid from the second) and flagging 0 intervals (2026-11-30) |
| Host-side controller that assumes a leg starts in State 0 | WQ-068: the HIL `SdLogController` treated any first state outside 0/1 as a terminal error, but every suite leg after the first starts in State 99 while the board waits out the 500 ms recovery debounce from the previous leg's dead link, so the A/B leg would never have logged in a campaign; caught by the Stage-3 integrity lens (2026-11-30) |
| Model hash that sweeps new protocol constants | WQ-068: `collect_model_constants()` hashes every uppercase numeric module constant, so new frame/flag constants (`HIL_CTL_*`, `RLOG_*`, `FF_BIT_*`) moved `constants_hash` with no model change; fix = extend `CONSTANTS_EXCLUDE_PREFIXES` and pin the hash to main's value; caught by the integrity lens (2026-11-30) |
| Gap filter that also hides the stall it is meant to measure | WQ-068: `_scan_obs_tail` took the frame-local loop maximum only inside the 50 ms gap gate, so the frame after a logging stall (the one carrying the stall) was dropped from the A/B maximum; means stay gap-gated, maxima take every frame; caught by the correctness lens (2026-11-30) |
| Bound tests whose negatives sit far from the bound | WQ-068: twelve scorer mutants (0.5 -> 0.6 phase bound, 99 % -> 90 % ACTIVE, 2 % -> 20 % drive tick, masks removed) survived because the synthetic CSVs were perfectly regular and the bad cases were far outside; fix = bound -/+ epsilon pairs, a gap case and a wraparound case; caught by the correctness lens's mutation run (2026-11-30) |
| Stale binaries from a shared build script | WQ-068: the implementer's round-1 firmware counts came from 20:41 binaries because a shared scratch build script had been overwritten by the test writer and matched none of the implementer's targets; every agent builds into its own directory and checks each `.exe` timestamp (2026-11-30) |
