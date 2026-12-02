---
name: pi-emulator-plan-analysis
description: Fan out parallel read-only analysis agents over a laptop Pi-emulator test-plan folder (WQ-079 `plan_<id>_<stamp>`, e.g. logs/plan_fw39-bench_*), where each step folder holds the emulator's commands.csv / telemetry.csv / usb.log / sidecar.json, the step's RLnnnn.BLG Run log and, for live EMS steps, a rosbag. Judge every step against the purpose plan.json gives it (WQ-049 loop rates, WQ-064 feedforward criteria, WQ-077 live EMS), extract anything else the logs show, keep a PLAN_FINDINGS.md ledger and close with PLAN_SUMMARY.md. Use whenever the operator drops a plan folder ("here are the Pi emulator logs", "analyze the plan run", "fw39-bench / fw39-ffoff results"). Analysis-only - firmware or emulator fixes go to orchestrated-feature / work-queue-add afterward.
---

# Pi-emulator plan analysis round

A test plan (`tools/pi_emulator/data/test_plans.json`, `PiEmulator.exe plan run <id>`) is a
sequence of bench steps, each serving a named queue item. One plan folder therefore carries
three instruments per step, and the round combines the patterns of the three older skills:

| Instrument | Files | Rate | Sees | Skill that owns its traps |
|---|---|---|---|---|
| Laptop wire log | `commands.csv`, `telemetry.csv`, `usb.log`, `sidecar.json` | 50 Hz send / ~47 Hz rx | what was sent and when (laptop clock), board telemetry, USB console lines (`#` rates, state edges, `[SD]`) | this skill, `references/plan-conventions.md` |
| Teensy Run log | `RLnnnn.BLG` (BLG v10, 172 B) | ~1 kHz loop-sampled | everything at loop rate: FFL-18 state, loop and drive-tick periods, share loop | `benchlog-agent-analysis` (`references/log-conventions.md`) |
| Rosbag (live steps) | `rosbag_<ems>_<stamp>/*.mcap`, `ros_nodes.log` | 50 Hz / 20 Hz | the Pi node graph: EMS decisions, bridge, SoC EKF | `rosbag-agent-analysis` (`references/bag-conventions.md`) |

Structure as in the other skills: Stage 0 scout -> hypothesis-split fan-out -> 7-part briefs
-> fixed report skeleton -> streaming synthesis into a ledger -> routing. The difference: the
**plan defines the hypotheses**. Each step's `purpose` line names a queue item, and that item's
acceptance text (plus the source procedure it cites) is the yardstick. Judge each step against
it first; extract everything else second.

## Stage 0 - Orchestrator scout (never skipped)

1. Read `plan.json` (definition + per-step record), `summary.txt` and `index.csv`. Note every
   attempt, not only the kept one: an aborted attempt (end reason `stopped: ...`) is a finding.
   The "Card files that match no step" list in `summary.txt` is the whole card; ignore older
   prefixes, but an `RLnnnn` that matches an earlier attempt belongs to the round.
2. Run the plan scout (stdlib, any interpreter):

   ```
   .venv_hil/Scripts/python.exe tools/pi_emulator_analysis/scout_plan.py logs/<plan dir> --json <scratchpad>/scout_plan.json
   ```

   One row per run folder: look-ahead on/off/mix, end reason, Run log records/dropped, the
   laptop send-spacing distribution, counter breaks, telemetry rows and largest gap, state
   edges, the `#` Run-window rates, faults, V_batt first/last, ros_nodes.log FATAL/ERROR count.
3. Decode the Run logs (the benchlog pipeline; output lands in `<step>/RLnnnn/` beside the BLG):

   ```
   .venv_benchlog/Scripts/python.exe tools/benchlog_analysis/scout_batch.py logs/<plan dir>/*/RL*.BLG --fix --csv <scratchpad>/scout_blg.csv
   ```

   Large logs (FTP-75 steps, ~50 MB, ~290 k records) take minutes; run it in the background
   while you write the briefs. Confirm `fw_version` per log (an FF-off build logs 1039).
   Re-run the plan scout after the decode: its `ff_bits` column then shows the law each step ran.
   **A step with `la off` whose `ff_bits` is 31 ran FFL-18 under the 22-byte hold rule (the
   look-ahead latch from an earlier 33-byte step survives Idle on fw v39), not the fw v38 law.**
   Re-label such steps in every brief before dispatch. Also flag any Run log longer than
   `LOG_PREALLOC_BYTES` / (172 B x ~854 records/s) = ~228 s: past it the loop stalls 4-43 ms every
   4 MiB, and those stalls fail the D-623 phase bound.
4. Scout the rosbags of live steps (`scout_bags.py`, see `rosbag-agent-analysis` Stage 0;
   interpreter needs `mcap_ros2` - `C:/Users/ricky/miniforge3/python.exe` has it if the venvs
   do not).
5. For each queue item a step names, read its item text in `docs/WORK_QUEUE.md` (or
   `docs/WORK_COMPLETED.md`) and the procedure it cites. For fw39-bench these are:
   WQ-049 (loop / drive-tick / share rates, `docs/loop_period_tracking.md`), WQ-064 (thesis
   `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` section 6.6 steps 10-32, the D-623 phase
   criterion, section 7.3.3 packet rate; repo `docs/drive_ff_prototype.md` sections 10-11 for the
   HIL numbers), WQ-076 / WQ-077 / WQ-079 owner halves (`docs/LAPTOP_PI_EMULATOR.md` sections
   7-8). Copy the exact criteria and numbers into the briefs; verify each against source.
6. Announce the fan-out (agent count, split) in one short message, then dispatch.

## Stage 1 - Fan-out design

- **Split by queue item / criterion family, not by step index.** The fw39-bench split that
  worked (2026-12-01, six agents):
  1. loop, share and drive-tick rates (WQ-049): idle and Run steps, log on vs off, `#` lines
     vs BLG v10 period fields;
  2. FFL-18 ripple A/B (WQ-064): `ripple-ff` vs `ripple-fb`, same profile, look-ahead on/off;
  3. FFL-18 phase criterion and dropped frames (WQ-064, D-623): `ftp75-ff`, `ftp75-drop10`;
  4. fallback law and look-ahead faults (WQ-064 step 29, D-146): `step-22`, `la-fallback`, plus
     the `exact-tick` ff_bits shakedown;
  5. live EMS (WQ-077): every live attempt, rosbag + BLG + emulator files together;
  6. cross-cut link and health audit: packet-send spacing on every step, telemetry gaps,
     faults, the battery/bus/FC trend across the session, emulator-verdict audit.
- Target 4-6 agents; group clean steps, give anomalies their own agent.
- **Model policy:** Opus for criterion-deciding and mechanism briefs (FFL-18, live EMS);
  Sonnet for rate tables and the link audit.
- Launch every agent of a wave in one message, background, `subagent_type: general-purpose`.
- When one agent's finding changes another agent's premise (the latch finding did, for the
  fallback and live agents), verify it on the data yourself and send the correction to the
  running agents with `SendMessage` at once, rather than letting them finish on a false premise.

## Stage 2 - The brief (7 parts, ~4-6 kB, self-contained)

1. **Role + system one-liner** (scale-car DC balancer, Teensy 4.1, two boosts on a ~16 V bus,
   VESC + flywheel; the laptop emulates the Pi over UDP; plan folder path).
2. **Sandbox:** read-only on the repo and the plan folder; scratch scripts and figures in a
   named scratch dir; final message = the report.
3. **Interpreters:** `.venv_benchlog/Scripts/python.exe` (numpy, matplotlib, no pandas) for
   CSV/BLG; `C:/Users/ricky/miniforge3/python.exe` for `.mcap` (mcap_ros2). Name the decoded
   CSV paths (`<step>/RLnnnn/RLnnnn.csv`).
4. **Firmware context** with exact constants and `file:line` (verify against the `.ino` and
   the generated headers), and the build line from the sidecar.
5. **Purpose and criteria** of each step: the plan's purpose line verbatim, the queue item's
   acceptance, the procedure's criterion with numbers, and the prior baseline (HIL legs,
   model values) to compare against.
6. **YOUR STEPS:** the scout rows pasted in, per-step hypothesis or anomaly flag.
7. **Conventions:** "Read `.claude/skills/pi-emulator-plan-analysis/references/plan-conventions.md`
   first" (and the benchlog / bag convention files where the brief uses those instruments);
   paste inline only the traps the brief depends on.

TASKS numbered, discriminator first, then the REPORT skeleton:

1. Metadata echo per step (folder, BLG, fw_version, records, duration, Run window).
2. **Criterion table:** one row per criterion the purpose names - criterion, source, measured
   value, bound, verdict PASS / FAIL / NOT TESTABLE (and why).
3. Discriminator answer.
4. Other findings with numbers and timestamps (what the purpose did not ask but the logs show).
5. Verdict paragraph per step.
6. Open questions, what the logs cannot tell, and the capture that would settle it.
7. Figure paths (scratch dir), read by the agent before it cites them.

## Stage 3 - Streaming synthesis and the ledger

- Write `PLAN_FINDINGS.md` in the plan folder as agents land (one block per agent: criterion
  rows, findings, open items; interim note to the user per landing). Close with
  `PLAN_SUMMARY.md`: one table of step x criterion verdicts, the headline findings ranked
  (board defects, tool defects, criteria results, new measurements), and the routing list.
- Same synthesis rules as `benchlog-agent-analysis` Stage 3: convergence is independent
  derivation; resolve contradictions into separate mechanisms; spot-check at least one
  load-bearing number per agent yourself; report what validated; hedge unconfirmed items with
  the one measurement that settles them.
- **Classify every FAIL** as board defect / emulator (tool) defect / criterion not applicable
  on this rig / test-design gap. The emulator's own `packet_rate_verdict` is a strict
  FF 7.3.3 step-6 check on laptop send times; do not forward it as a board result.

## Stage 4 - Routing

- Queue items whose owner half this plan ran: record the results where the item says
  (WQ-049 -> `docs/loop_period_measurement.md`; WQ-064 -> `docs/drive_ff_prototype.md` and the
  thesis modeling session; WQ-077 / WQ-079 -> the item's verification line). Owner-verifiable
  acceptance is Ricky's to tick: report it, never archive the item (`work-queue-run` does).
- Emulator defects -> `work-queue-add` (tooling track); firmware defects -> `work-queue-add`
  then `orchestrated-feature`; bench events -> `bench-incident`; owner-only questions -> `Q-`
  rows.
- New traps -> `references/plan-conventions.md`; new scout columns -> `scout_plan.py`.
- Firmware version judged on hardware -> CLAUDE.md addendum line + `docs/firmware-versions.md`
  (orchestration session per D-137).

## Known failure modes

| Failure mode | Guard |
|---|---|
| Laptop send jitter read as Teensy arrival jitter | conventions: commands.csv perf_s is the send time; arrival is judged by `ff_ph_err` (D-623) |
| Emulator strict packet verdict forwarded as a board FAIL | classify every FAIL (Stage 3) |
| Law inferred from frame length | read `ff_bits` per log (scout column); the latch survives Idle, so 22-byte steps after a 33-byte step run the hold rule (fw39-bench 2026-12-01: the in-build A/B and all live steps) |
| Instrument stall scored as a link or controller failure | stalls past the Run-log preallocation (~228 s); check `loop_period_max_us` before blaming the link |
| 51 ms I2C stall read as an SD or link stall | conventions trap 11: telemetry-slot timing, 72 ms telemetry interval |
| Bench RL file proven by run tag | RL headers carry no run tag; use `start_millis` vs `index.csv` |
| First Run of a boot scored as steady behaviour | MOT_PWR's first close powers the VESC; step 03 sat on +12 A for ~5 s before motion |
| Battery exhausted mid-plan | the link/health agent reports rest and loaded V_batt per step and the margin to the 7.6 V emulator stop |
| Step judged without its criterion | purpose -> queue item -> procedure, copied into the brief |
| Aborted attempt ignored because plan.json kept the retry | scout lists every run folder |
| `#` window that straddles Idle/Run averaged into a rate | scout's Run filter (drive > 400 Hz) |
| Battery drift across a session hidden between steps | link/health audit agent reads V_batt per step in order |
| Cross-build comparison (FF-on vs FF-off plans) | fw_version per BLG in every brief |
