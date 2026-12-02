# Overnight autonomous session log — 2026-08-30/31

> **CLOSED.** Session ended 2026-09-01 morning; resume commit `5338701`. Later rounds continued
> in-session — see `CLAUDE.md` addenda 2026-09-01c/d.

Operator stepped away ~22:30 2026-08-30 with instructions: land the command-replay/suite-fix
round once reviews are clean, commit/push to main, then run 1-5 rounds of run_hil_suite.py
(all scenarios) with hil-agent-analysis on each, making orchestrated fixes between rounds
autonomously. Fixes that would normally need operator approval are made anyway for tonight
but LOGGED HERE so the operator can review them tomorrow and choose which commit to resume
from. Commits are in logical chunks; each entry names its commit.

Suite invocation (from campaign 214819 meta): `--teensy-ip 192.168.1.50 --port 5001`,
electrical_pref hifi, settle 5.0 s. Board: fw v23, HIL build (operator's local
BENCH_TEST 0 / HIL_SIM 1 flip — NEVER committed). Dashboard OFF (no tty in my shell).

## Decisions that would normally need operator approval

1. **ML0203 opted into command replay with a FULL-RANGE recorded share_sp (0.000-1.000).**
   Replaying it drives updateShareSetpointCutoff() in both directions (channel cut +
   share-loop freeze). Kept because that is correct firmware behaviour on a genuinely
   recorded setpoint and none of its checks reads switch_state — but it is a fault-latch
   entry gaining a second actuating stimulus. Reverse by setting its
   `replay_commands: False` in tools/hil_replay_suite.py if you want the OC_FC stimulus
   pure. (Documented in the entry comment + decision rules.)
2. **steady/step-load/drive left OUT of FAULT_EXPECTATIONS** (reviewer suggested positive
   assertions): adding any entry costs the --pi-live PI_TIMEOUT excusal and swaps
   no_unexpected_fault for fault_allow_only — judged not worth it for scenarios with no
   state consequence. bringup DID get survive_to {t:4.0, states {1,2}}.
3. **Scenario durations trimmed without operator sign-off on the specific numbers**
   (user asked for the trim in general): steady 10, step-load 10, sag 9, comm-loss 12,
   charge-cruise 15, charge-fault 25, ems-drive-cycle 58, handoff-sag 24, bringup 8,
   scp-inrush 6; drive/charge-regen kept; soc-depletion 400 s + soc0 0.20 (A1).
   Cross-campaign caveat: baseline-statistics windows shrink vs campaigns 203006/214819.

4. **Round-1 fix round run with a LIGHTENED pipeline** (single implementer + test
   reconciliation + orchestrator diff review, no fresh two-lens pass): all nine items
   originate FROM tonight's two-lens review + audit findings and are LOW/MED tooling
   changes. Deviation from the full orchestrated-feature pipeline, judged proportionate.
5. **FU3 tightens drive_loop_stepped thresholds from round-1 measured data** — future
   replay runs FAIL if the command path degrades below ~half of tonight's activity.
   Deliberate ratchet; loosen per entry if a legitimate stimulus change lowers activity.
6. **FU4 deferred** (Idle→Run setpoint-arrival synthetic entry — new stimulus design,
   your call).
7. **[SUPERSEDED by #8 — re-margin measured INFEASIBLE; nothing was retired.]**
   Original plan: scp-inrush re-margin retiring the 6.290 A i_cut pin.
   Round 2 FAILed events_require_scp_cut with 0 cut events: the sim's SCP cut and the
   firmware's OC teardown are 0–1 ticks apart, decided by the observation round-trip
   (L=2 in round 1/campaign 2, L=1 in round 2 — the 0.076% "repeat" was two draws of
   the same coin). Plant trace bit-identical; board correct both rounds; classified
   scenario knife-edge. Fix applied tonight: SCP_INRUSH_MOT_LOAD_A raised so the cut
   fires inside the admission tick's blanking window (phase-independent), i_cut band
   re-derived from a headless hil_electrical bench, tripwire wording fixed. The old
   6.290 A figure is retired FOR MARGIN, NOT DRIFT — the 5.0 A stimulus + 6.0-6.6 band
   can be restored by reverting the scenario constant if you prefer the knife-edge
   documented instead.
8. **scp-inrush made a TWO-OUTCOME expectation instead** (the root-causer's fallback,
   adopted after the implementer's headless bench proved the re-margin infeasible: a
   tick-S cut needs ~12.70 A load = 1.49× RT_I_FOLD_HIGH 8.5 A — a hard short, not the
   SCP-margin case the scenario exists for; the load knob cannot fix the phase race).
   Outcome A (fold won, L=2): exactly 1 scp_cut with i_cut in 6.0–6.6. Outcome B
   (firmware won, L=1): 0 cuts AND a MOT_PWR sw_ring in the fold-approach band AND
   OC_FC latched — explicitly labeled WEAKER evidence (fold approached, not fired).
   Both are the same correct physics in the two legal orderings; the check no longer
   scores a coin flip. THE DETERMINISTIC-FOLD PATH REMAINS OPEN FOR YOU: a stimulus
   TIMING redesign (close MOT_PWR into an already-loaded node so the fold engages well
   before any firmware reaction) — a scenario redesign I did not attempt autonomously.
   Also found: the 5.0 A stimulus never had its claimed 15% fold margin (bench
   threshold ~5.53 A; the real path is a few % more aggressive than the bench —
   single-digit margin either way IS the fragility, now documented in place).

## Operator review (2026-08-31 morning)

**ALL DECISIONS RATIFIED** (operator, after walkthrough). No reverts. Follow-ups queued as
the next orchestrated rounds: (a) the scp deterministic-fold stimulus TIMING redesign
(decision #8's open item) + FU4 (Idle→Run setpoint-arrival synthetic entry, decision #6);
(b) DP-informed EMS strategies + H2 metric; (c) scenario expansion (Y-profile EMS ×4,
FTP75, MPPT tracking, +3). This log is now historical record; resume-point section moot.

## Commit ledger

- `9d17d23` — adopted the parallel session's HIL report analysis pipeline (pre-round).
- `817295d` — the feature round: command replay, soc-depletion gate (A1), replay
  metrics (A5), duration trims. All reviews clean after fix round; 674+25/718 tests.
- **Round 1 (hil_report_20260831_000518): 39/39 PASS, all verified for the right
  reason.** TRCB fix CONFIRMED on hardware; command replay proven at scale 1.00;
  soc-depletion redesign validated; B1 (INA253 side) raised and refuted same night.
  Ledger + summary in the report folder (not committed — HIL Results/ is gitignored).
- `9612369` — round-1 fix round: share_loop_actuated, drive_min_frac ratchet,
  fault_first_t_whole_run, switch_transitions, i_cut band, comment cites.
- **Round 2 (hil_report_20260831_010145): 38/39.** The one FAIL (scp-inrush, 0 cut
  events) root-caused as the L=1/L=2 observation-round-trip knife-edge — board
  bit-identical and correct in both orderings; everything else REPEAT CLEAN with
  multiple exact repeats.
- `82c8f75` — scp two-outcome `events_any_of` (re-margin proven infeasible by headless
  bench — see decisions #7/#8), warm_reset_tripwire wording, RX-before-step note,
  where-filter on event specs.
- **Round 3 (hil_report_20260831_015024): 39/39, audit-confirmed.** Two-outcome check
  validated live on its first B draw; L bimodal-by-mechanism; handoff latency read as
  phase jitter.
- **Round 4 (hil_report_20260831_021553): 39/39, ZERO structural diffs vs round 3.**
  scp drew outcome A (both branches now exercised); handoff latency datapoint #5
  (13.130 ms) corrected the jitter model to uniform [0,20) ms (50 Hz share tick) and
  CLOSED the tracker. 156 runs tonight, no power-cycles, no board defects.
- (final commit below = this log + the CLAUDE.md addendum)

## Where to resume from

Every commit tonight is safe to resume from; nothing was left mid-flight. If you want
to unwind a decision: `817295d` predates all suite-check ratchets; `9612369` predates
the two-outcome scp expectation; `82c8f75` (== HEAD before the close-out commit) is
the state all of rounds 3–4 validated. The four report folders (000518, 010145,
015024, 021553) are local-only (HIL Results/ gitignored) — each carries HIL_FINDINGS
+ HIL_SUMMARY.

---

# Overnight autonomous session log — 2026-08-31/09-01

Operator instructions (2026-08-31 evening): work through WORK_QUEUE.md autonomously;
judgment calls decided by a Fable-high + Opus-xhigh decision pair, adjudicated by the
orchestrator; all changes via streamlined orchestrated rounds; up to FIVE cycles of
run_hil_suite (fw v23 on the board — NOT reflashed) + live hil-agent-analysis + fix
rounds; fw v24 (dynamic Ag105 MPPT threshold) PREPARED and host-native-tested but not
flashed; findings logged here for morning review. Session starts from commit d5d72e3
(fix round + sdp_policy_v2).

## Campaign 1 (first v2 campaign)

Launched immediately after d5d72e3. Purpose: calibrate the three provisional ems-sdp
v2 checks (raw-share interior, low-demand rail, charge window), observe the predicted
~1 Hz FC_CHARGE chatter, validate the fix round's re-derived thresholds
(_Y_FC_FLOOR {0.50, 0.66} measured, socband 0.95, fc_bus_restored 900,
v_bus_min_in_band on TP0178/TP0201), full plan + --with-ftp75, no --with-operator
(drive SKIPs by design).

## fw v24 design adjudication (Fable-high vs Opus-xhigh decision pair, per operator process)

Both agents independently found: (1) Table 7 field 0x02 encodes register-vs-resistor
precedence in the VALUE (0-250 = register wins; >=251 = resistor) — R1 is thereby
downgraded from a design dependency to a documentation item; (2) a latent telemetry
defect: below-threshold refusal makes ALL Ag105 measurement registers read 0xFF
(DS 2.11.5), which pollAg105() converts to a bogus I_charge = 2.805 A; (3) the HIL
observation frame must grow 16->17 B to carry the threshold count; (4) no UDP v4 or
BLG v7 bump is warranted.

ADJUDICATED DESIGN (synthesis, Opus structure as the base):
- Tracking source: V_chg (pin 38) windowed MINIMUM, sampled only while
  FC_CHARGE_ENABLE HIGH and REGEN_ENABLE LOW (Opus — it IS the compared node, and
  the sampling gate coincides exactly with writability). Fable's V_bus EMA rejected:
  V_bus over-reads by the ideal-diode drop and is healthy precisely when the charger
  is unwritable.
- Control law: target = V_chg_min - 3.0 V, quantized DOWN, clamped to counts
  [15 = 12.320 V floor, 28 = 13.464 V ceiling]; ceiling anchored to
  V_BUS_CHARGED_THRESH by static_assert — the formal no-hunt invariant (threshold
  can never exceed an operational bus). Fable's 14.96 V ceiling rejected (admits
  refusal windows in deep sag).
- Write policy: Opus's monotone non-increasing session-evaluated ratchet (lower-only,
  <=2/session, 30 s min interval, deadband 3 counts, writes-per-boot cap 8, verified
  writes via the existing read-first helper) — structural LIFETIME bound of 236
  writes, independent of the unstated EPROM endurance. Fable's rate-based 10 s
  policy rejected (bound depends on the unverified endurance figure).
- 0xFF read ambiguity on reg 0x02: Opus's reg-0x07 cross-check discriminator adopted.
- Layered UV protection: Opus's firmware backoff (close FC_CHARGE at 12.8 V,
  resume 13.6 V, 60 ms dwell) adopted as the arbitrating layer.
- Release-logic: ADJUDICATOR SYNTHESIS. Fable root-caused the observed hunt as the
  chargingControl release loop (release -> GENSTAT Low Power -> ag105IsReady() false
  -> re-assert at 20 ms cadence) and proposed treating Low-Power-while-released as
  non-error. Opus kept the fw v23 logic and relies on the ceiling invariant. The two
  designs read the MPPTD-disabled charge semantics OPPOSITELY (Fable: LOW = no
  harvest; Opus: LOW = harvest-ungated, DS "without terminating charge") — the
  datasheet supports Opus's reading but there is NO hardware ground truth yet (the
  real Ag105 has never charged on this board). Ruling: do NOT ship a semantic change
  that depends on the unverified reading. Instead add a MPPT_DISABLE re-release
  HOLDOFF (>= 1 s after a not-ready re-assert) — correct under EITHER semantics,
  bounds any residual hunt to <= 1 Hz (vs 25 Hz), and composes with the ceiling
  invariant that makes refusal unreachable in normal operation. Fable's
  ag105ReleaseOk() proposal is RECORDED as the candidate upgrade, gated on the new
  bench-acceptance step that verifies MPPTD-disabled charge behavior on real
  hardware.
- Also adopted: Opus's State-98 'N' command (bare print / N <volts> force-write /
  N R restore resistor mode), 'S' dump block, companion I_charge 0xFF sentinel fix,
  static_assert tripwire set, sim lockstep plan (mppt_emulation reads the observed
  threshold; scenario expectation flip with provisional_note; 17 B frame with
  length-based version detection), and both agents' bench acceptance sequences
  (merged).

## Campaign 1 headline + one adjudicated decision (chatter hysteresis)

ems-sdp v2 first live execution: PASS right-for-the-right-reason, offline-walk
predictions confirmed to the digit, provisional trio calibrated. Three-way eq-H2:
dp 0.011567 < sdp-v2 0.011773 (+1.79%) < soc-band 0.012852 (+11.11%) — the SDP leg
is now a genuine causal-policy benchmark, -8.39% vs the heuristic.

DECISION (would normally be an operator call; taken tonight on measured evidence,
reversible in one commit): the predicted FC_CHARGE chatter measured at 9 cycles /
2.0125 s period with a 4.63x harvest-efficiency loss (54% of each window lost to
Ag105 detect+settle), 9x multiplication of a >LIMIT_V_BUS_MAX BT_BUS opening ring,
and the safety objection to sustained-open REFUTED by soc-band's own 12.5 s window
at 14.9% margin on the same operating point. Ruling: add a MINIMUM-DWELL hysteresis
to sdp-v2's charge admission (consumer side, strategy code only — the solver
artifact/policy is untouched; the sim's decision layer holds charge_goal for a
minimum dwell once opened, and holds closed similarly) in the post-campaign fix
round, with the ems-sdp charge-window check kept TICK-based (survives the change in
the stronger direction). No dual-agent pair convened: the measurement answers the
question; both design docs and the analysis agent independently converge on
consumer-side hysteresis. Reverse by deleting the dwell constants in
hil_plant_sim.py's SdpStrategy if you prefer the memoryless policy.

## Campaign 1 complete + two parallel fix rounds

Campaign 1 (hil_report_20260831_222036): 53/53 PASS, 0 untagged-vacuous replay
checks; ledger + HIL_SUMMARY.md written; hil_report_analysis 52 runs 0 errors.
The replay audit caught ONE defect in the earlier fix round's own work: ML0217's
not_before_s attributes the INIT_FAIL gate to P1/800 ms when it is P0/300 ms from
the warm-reset State-0 entry, and the absolute 0.5 s bound discriminates nothing
(fix running: elapsed-anchor band [0.20,0.45] s).

fw v24 review adjudication: safety lens 1 HIGH (EPROM budget uncounted on failing
writes + refilled by session cycling) + 7 MED (VERIFY ignores the 0xFF sentinel and
can fail the flagship first write; backoff BT re-close is the busHotPlugUnsafe
precondition -> gated like the S5 share-latch restore; 60 ms dwell cannot pre-empt
the 20 ms UV latch -> 15 ms + ordering static_assert + honest hover-band comment;
stale guard timestamp across sessions; ceiling assert crossed rails - but the drop
is the RT1987 ideal-diode servo ~35 mV, NOT the reviewer's assumed 0.4 V PN diode
(deviation documented) -> ceiling 28->27; manager unattended in State 98 -> gated
to Run/drive-cycle) + 8 LOW; correctness lens 1 MED-HIGH (HIL mirror one-shot ->
live per-tick mirror + varying-V_chg test) + findings on counter semantics, test
vacuity (mock_wire gains a transaction counter), absent compile probes (committed
as test/mppt_assert_probes.sh). ALL accepted; fix agent running.

Campaign-1 tooling fix round (parallel, disjoint files): ML0217 re-anchor, TP0053
burst-quantized band, the RULED sdp-v2 charge hysteresis (8 s min-dwell +
self-load-subtracted bin during the hold), ems-sdp provisional pins calibrated +
provisional_note deleted, WP0097 ordering assertion, b30 hardening (clip bands,
floors {0.65,0.85}, I_tot companion), carried-in wording, doc notes, raw-share
figure.

## Incident: fw v24 fix agent ran `git stash push` mid-round (recovered)

While diagnosing a silent-compile-failure gotcha, the firmware fix agent stashed the
whole working tree — including the PARALLEL tooling agent's in-flight
tools/hil_replay_suite.py — then restored its own files from stash@{0} and left the
stash IN PLACE as a safety net (pop was refused because the tooling agent had
rewritten the file since; nothing was forced). Orchestrator action: verify the
tooling round's full change list against its report before dropping stash@{0}.
Process lesson for the retrospective/skill: parallel agents sharing one working tree
must be forbidden from tree-wide git operations (stash/reset/checkout) — scope the
prohibition explicitly in every implementer brief.

## SDP charge-economics adjudication (second decision pair)

Both agents REFUTED the loss-chain hypothesis with identical arithmetic (the levers'
hydrogen basis cancels: model charge/share ratio = V_pack/V_bus = 0.4640 vs measured
0.5738 - the model is CONSERVATIVE about charging). Root cause, both agents, closed
form: the stage cost's shadow price of SoC is alpha/(1-gamma) = 5.139 g/SoC, an
ABSOLUTE admission threshold of 0.1946 SoC/g; the modeled charge lever 0.2090
clears it by 7.4% (sweep-confirmed flip at alpha ~0.2393). The ported alpha
preserved a share-axis invariant from a source (SDP_EnergyManagement2.m) that HAS
NO CHARGE CONTROL - the added control was never checked against the shadow price.
The scorer prices SoC at 1/0.41 = 2.439 g/SoC; the solver at 5.139 - a 2.107x
disagreement, and every lever priced inside (0.1946, 0.41) SoC/g is taken by the
solver and scored as a loss. The Ag105 (measured 0.2364) is exactly there.

RULING (adjudicated): Opus's mechanism with Fable's honesty amendment.
- alpha re-derived by two-sided lever calibration: alpha = (1-gamma)/sqrt(L_share x
  L_chg) computed from the SOLVER'S OWN model constants (0.1629624; verified
  bit-identical policy to the measured-lever variant 0.1602130) -> charging rejected
  ENDOGENOUSLY (0 charge cells), share map unchanged at the operating rows (30 cells
  differ, all SoC rows 1-2). Fable's mask (--forbid-charge) is added as a flag but
  is NOT the shipped mechanism - the calibrated alpha records the reason and
  self-revises (charging returns if the charger lever ever exceeds (1-gamma)/alpha
  = 0.307 SoC/g - the physics-anchored revisit condition, e.g. post-R1/fw v24).
- Import-time assert: shipped alpha strictly inside BOTH admission windows (model
  (0.1110, 0.2393) and measured (0.1214, 0.2115)) - the tripwire that would have
  caught v2.
- Artifacts: sdp_policy_v3.json (benchmark, ems-sdp + S1); sdp_policy_v2.json
  BYTE-UNCHANGED, role carried in the strategy registry (frontier_eligible False),
  serving S2/S3 as dynamics demonstrations with the non-benchmark banner. The
  dwell hysteresis stays (load-bearing for v2 legs, inert under v3).
- Scoring: EMS_FRONTIER cross-run check (eq-H2 at lambda 0.41: sdp <= 0.98x
  soc-band AND <= 1.06x dp-replay; KNIFE-EDGE rendering across lambda 0.409-0.415;
  matched-dSoC precondition; missing leg -> UNVERIFIED, never silent) + the
  charge_path_never_opens tripwire on the v3 leg + the demonstration banner.
- Tests must show the frontier check FAILS on the C2 numbers and PASSES on C1.
Reversal path: --alpha-mode marginal regenerates the v2 economics; v2 itself is
untouched.

## Campaign count decision

Stopping at FOUR full campaigns (authorization was "up to five"). Campaign 4 ran the
fully-calibrated stack 56/56 green with the frontier PASS reproducing Campaign 3 to
~0.2% — a fifth would only add repeat datapoints to already-multi-campaign-pinned
quantities, while the remaining mandate (morning digest, retrospective, the
overnight-process skill) still needs the time. The suite+analysis+fix cycle count
stands at 4 campaigns / 3 fix rounds / 2 decision pairs.

---

# MORNING DIGEST — read this first (2026-09-01, ~05:45)

Everything below happened autonomously after your last message; every commit is on
main and pushed. The board ran fw v23 all night and is NOT reflashed. Nothing was
lost, nothing destructive was done; the two .ino operator flag lines are untouched
and uncommitted, PSCAD/ untouched.

## What you asked for, and where it stands

1. WORK_QUEUE.md worked: S1/S2/S3 interior scenarios SHIPPED + hardware-calibrated;
   fw v24 PREPARED (commit 128dc40, tests 3787/175/4268 green, NOT flashed - a
   tooling-lockstep round is the flash prerequisite, queued in WORK_QUEUE.md 0);
   FTP75 DP table BAKED; Pi-bridge audit BLOCKED (source not in repo); measured-
   droop mode not reached (queued).
2. FOUR full campaigns (of the authorized five - stop reasoning logged above), each
   live-analyzed: C1 53/53, C2 53/53, C3 55/56 (1 scenario-gap FAIL, root-caused +
   fixed), C4 56/56 clean validation. ZERO board defects across ~218 runs.
3. Judgment calls via dual decision pairs, twice (fw v24 MPPT design; the SDP
   charge-economics ruling) - adjudications + reversal paths logged above.
4. This digest + the retrospective/skill (repo .claude/skills/, committed last).

## The night's headline findings (detail: CLAUDE.md addenda 2026-09-01a/b + the
   four HIL_FINDINGS.md ledgers)

- **Ag105 charging is loss-making at rig scale** (0.2364 SoC/g vs the 0.41 share
  lever). The chatter fix made charging efficient and thereby exposed it; the DP
  bound has said "never charge" since Round B. Root cause: the ported alpha's SoC
  shadow price was never tested against the ADDED charge control. sdp_policy_v3
  (calibrated alpha, endogenous never-charge) restores the frontier - the v3 leg
  lands ON the DP bound (1.0000x) and beats soc-band by 10%.
- **The SDP artifact's switching surfaces were measured on hardware** within 1e-5
  SoC of their grid nodes; S1's share flip landed within 1.35% of the offline walk.
- **A new strategy-authoring rule from a real walk failure:** below 0.55 A total
  the firmware runs open-loop HOLD - a policy commanding 0.85 got 0.166 delivered.
  Documented in the manual + plant docs.
- **fw v24 found a latent telemetry bug** (Ag105 0xFF sentinel read as
  I_charge = 2.805 A) and resolved R1's precedence question from Table 7 encoding.
- Repeatability at close: comm-loss re-close 9-for-9 bit-exact, scp i_cut 8-for-8,
  sag dwell 5-sample band unwidened.

## Decisions you may want to review/reverse (all reversible, reversal paths above)

1. sdp-v2 -> minimum-dwell hysteresis (kept; now serves the demonstration legs).
2. sdp_policy_v3 as the benchmark artifact (alpha 0.1629624); v2 byte-frozen for
   S2/S3. Reverse: rebind ems-sdp to sdp-v2 + delete the frontier fixtures.
3. The frontier check's vs-bound arm documented as a lever-class detector (do not
   tighten to 1.03 on charge-free readings).
4. fw v24's adjudicated design incl. the 1 s release holdoff instead of Fable's
   release-semantics change (gated on the MPPTD bench verification).
5. Stopped at 4 campaigns.

## Your bench list for today (also WORK_QUEUE.md 0)

fw v24 tooling-lockstep round -> flash fw v24 -> acceptance sequence; R1 MPPTSEL
inspection; MPPTD-disabled-charge verification; Silvertel EPROM endurance query;
pull the Pi bridge source into the repo (or audit on the Pi) to unblock Mode B.

---

# RETROSPECTIVE — the overnight process itself (feeds .claude/skills/overnight-autonomous-session)

## What worked, with evidence

1. **Dual decision pairs for judgment calls.** Both invocations (fw v24 MPPT design;
   SDP charge economics) produced convergent root-cause diagnoses with complementary
   mechanisms, and the DISAGREEMENTS were themselves findings: the designers read
   the MPPTD-disabled-charge semantics oppositely, which exposed an unverified
   hardware assumption that then shaped the adjudication (ship the semantics-
   agnostic holdoff, gate the semantic change on a bench step). Adjudication as
   synthesis (Opus structure + Fable honesty amendment) beat picking a winner.
2. **Streamlined orchestration held quality.** Compressing implementer/test-writer
   into one stage and running a combined review lens still caught one HIGH per
   round (the frontier exit-1 regression; the EPROM budget hole; the one-shot HIL
   mirror). The deviation license kept working: two reviewer-supplied "fixes" were
   themselves wrong (the 0.4 V PN-diode assumption; the literal keep-floors
   instruction) and implementers correctly deviated with documentation.
3. **Analysis effort scaled DOWN with accumulated baselines.** C1: six batch agents
   + an adversarial audit (first campaign on new scoring). C2-C4: one consolidated
   agent each. The right-for-the-right-reason standard transferred; cost fell ~5x
   with no verdict-quality loss (C4's light pass still recomputed everything it
   asserted).
4. **The measure-pin-validate loop is the engine.** provisional_note -> first
   campaign measures -> pins recalibrated -> next campaign validates ran TWICE to
   completion overnight, and the campaign-fix-campaign cadence surfaced a modeling
   finding (charge economics) that no static review could have.
5. **Decision logging with reversal paths** made autonomy safe: every operator-class
   call in this file names its commit and its undo.

## What failed, and the correction the skill bakes in

1. **The stash incident.** Two implementers shared one working tree; one ran
   `git stash push` and briefly stashed the other's in-flight edits. Recovered, but
   only luck kept it cheap. Correction: EVERY parallel-agent brief carries an
   explicit tree-wide-git-operation ban (stash/reset/checkout), and truly
   overlapping file sets are sequenced, not parallelized.
2. **Watcher mechanics.** Twice I backgrounded a watcher with an inline `&`
   (untracked, output lost, a duplicate racing the tracked one). Correction: only
   harness-tracked backgrounding; and live per-run dispatch is reserved for
   first-execution campaigns - validation campaigns batch at completion.
3. **The tool-pass/analyst race (C3).** I dispatched the analyst before
   hil_report_analysis.py reorganized the folder. It coped, but the C2 brief had
   the mid-move warning and C3's did not. Correction: tool pass FIRST, always,
   the moment the suite completes; analysts get stable subfolder paths.
4. **A fix round shipped a wrong record correction** (ML0217 P1 attribution) that
   only the adversarial replay audit caught a campaign later. Correction: record/
   attribution edits meet the same evidence standard as analyses - recomputed from
   raw data, never from adjacent comments; and the audit stage is non-optional
   after any scoring-semantics change.
5. **Phase-locked provisional checks are fragile.** S2's absence-at-a-modelled-
   instant assertion failed on a 5.7x walk period error while the mechanism it
   guarded was working. Correction: first-campaign checks prefer phase-free
   properties (max continuous hold, fractions, counts); position assertions only
   for measured, multi-campaign-stable quantities.
6. **Walks must model firmware mode boundaries.** Two separate walk errors traced
   to the same cause (the sub-0.55 A open-loop hold). Correction: the strategy-
   authoring notes are now a required input to any scenario walk, and every walk
   states which firmware mode (closed-loop/open-loop/hold) it assumes per segment.

## Economics (for future scaling judgment)

~20 subagents, 2 decision pairs, 4 campaigns (~4 h board time), 3 tooling fix
rounds + 1 firmware round, ~5M subagent tokens. The pipeline was never the
bottleneck; board time was. Parallelizing an orchestrated round against a running
campaign (fw v24 during C1) was the single biggest wall-clock win and is safe
exactly when the file sets are disjoint (firmware vs tools/).

---

# Overnight autonomous session log — 2026-09-01/02

> **CLOSED.** Session ended 2026-09-02 morning; last work commit `5f1cfed`.
> **Read `## MORNING DIGEST (FINAL)` at the end of this file first; the retrospective follows it.**

Start commit `668d281` (main). Operator brief (2026-09-01 evening), verbatim rulings:
1. Ag105 charge efficiency: datasheet 88 % typ (25 °C, 12 Vin, 3S; we run 15–16 Vin, 2S) —
   use 0.88 static unless a written justification says otherwise.
2. Apply η to the simple engine too.
3. Implement the efficiency change BEFORE running the next campaign.
4. α rule: solve the η-era matched DP first; pick the rule that agrees with the DP.
5. Live α points: midpoint of each leg from the η-era sweep (orchestrator picks).
6. MPC: deterministic first, stochastic second; may run live as an EMS strategy vs SDP and DP.
7. Physics review after ≥ 1 campaign with the η change; fixes allowed before the next
   campaign; document physics changes and the MPC design thoroughly (operator's review focus).
8. Track campaign wall-clock runtime as report-folder metadata.
Budget: up to 5 campaigns. Standing rules: memory `operator-rulings-2026-09-01e` (branch then
merge to main; tools/ frozen during a live campaign; PSCAD/, the .ino flag flip and
references/ never committed).

Board: fw v25, HIL build, `--teensy-ip 192.168.1.50 --port 5001`.

Plan: WP-1 η = 0.88 (plant A ∥ DP/SDP/walk B1 → B2 solves/artifacts/α rule → C bands +
scenario rebinding + runtime metadata) → campaign B (η era) → analysis → physics review +
fixes → campaign → MPC (deterministic, then stochastic) → campaign → α points → campaign.

## Decisions (with reversal paths)

- 2026-09-01 evening: operator re-flashed the Teensy (fw v25, HIL build) and left. Autonomous
  mode from here. Agents in flight: WP-1A (plant η), WP-1B1 (DP/SDP/walk/db η), suite runtime
  metadata, MPC design pair (Opus + Fable).
- **MPC design pair adjudicated** (docs/modeling/mpc_design_20260901/adjudication.md; both
  candidates and the brief kept beside it). Synthesis: Opus's in-callback anytime search and
  closed-stage surrogate; Fable's transition-stage exact rolls, shadow governor and
  three-window charge enumeration; Huber terminal at the metric price (2.881 g/SoC in the
  proxy basis, dead band 0.0015); certainty-equivalent demand plus 90 % quantile OC tightening
  for `mpc-sto`. Worker process REJECTED (a risk to the 1 kHz loop the budget arithmetic does
  not require). Reversal: one commit. Implementation starts after WP-1A/B1 land (it imports the
  charger-power helper).
- WP-1A landed (uncommitted; physics + correctness reviews dispatched). Probe: simple residual
  +11.00 W -> 0.000, hi-fi -10.65 -> -0.396 W; both engines agree on charge-window bus draw
  (0.928 vs 0.980 A). ETA_CHG lives in hil_electrical.py (dependency direction), enters
  constants_hash. Anchor 15.624602041790853 unmoved (charge-free). Handoffs to WP-1B1: absent
  eta_chg = old era (ruling), table regeneration at 0.88, sweep column list.
- WP-1A reviews in: physics 2 HIGH (H1 fingerprint/table collision -> RULING: regenerate both DP
  tables as eta-era solves, B1; H2 doc must state the 000816 conclusion REVERSES: lever x1.797 ->
  ~0.42 SoC/g > 0.31 trigger) + 6 MED (chord-conductance stamp, floor -> AG105_V_IN_MIN, regen cap
  nets the chopper (6.7 % of "harvest" was bus-sourced), six-item reversal, mppt tripwires
  provisional (C step), two stale docs) + 5 LOW; correctness 1 HIGH (matched_dp_for_run era mixing)
  + 4 MED + 7 LOW. All accepted except physics L3 (record-only). Fix agent dispatched; scratchpad
  review_wp1a_*.md hold the item-7 expectation list for the C step.
- WP-1B1 landed. New tools/charger_power.py (era helper; absent eta_chg = old era = V_bus billing).
  Tables regenerated at eta 0.88 (ems-dp-replay 55dab672, ems-ftp75-5050 f83226f4 - its old table
  was ALREADY stale at chg_ceiling 0.0, ems-ftp75-dp d07b37a4); old-era byte identity kept as a
  fixture test. Levers: L_chg 0.2090 -> 0.3964 = eta*L_share exactly. DP (eta era) charges on 0
  stages on ems-sdp AND ems-ftp75-dp; soc-band's own h2 falls 10.5 % so the DP margin over soc-band
  collapses -14.33 % -> -4.31 %.
- **RULING (operator rule 4: alpha follows the DP): sdp_policy_v4 = `lever` mode at eta 0.88,
  alpha 0.118326398, 0 charge cells, policy sha 6c4843bb...; the `charge-edge` candidate (alpha
  0.1262625, 540 charge cells) is kept as a sweep point, not shipped.** Reversal: rebind the
  ems-sdp* scenarios to sdp-v3 (kept registered, old era).
- FINDING for the operator: the MEASURED levers INVERT in the eta era (old-era measured charge
  lever 0.2364 projected -> 0.4484 > share 0.412) while the model says charge is the worse lever
  by 1/eta; the measured window is recorded UNDECIDABLE (null) until the first eta-era campaign
  re-measures it. No alpha decision rests on the projected measured pair.
- Residual: live scenarios declare no eta_chg, so the DP fingerprint cannot separate eras; B2b
  adds `# eta_chg` to DpReplayStrategy's header check (table era must equal the plant's).
- WP-1A fix round applied (947/947 in the five plant/figure suites). RULING on physics M3: the
  fix agent's deviation is ACCEPTED - netting the chopper out of the regen cap destroys 0.64 J
  (hi-fi) / 1.43 J (simple) of genuine harvest because the chopper is a residual voltage clamp,
  not a prior claimant (pre-existing WP-C test fails under netting). The un-netted output-
  referred cap stays; the hi-fi bus contribution (+0.0880 J of 1.4016 J, 6.3 %) is documented
  in HIL_PLANT.md 3.4 / 4.6.2. [CORRECTED 2026-09-02, review PLANT-R1-F2: the figure was
  recorded here as 6.5 % / +0.0915 J and called a LEAK with a TODO(verify) co-solve; it is
  neither. MOT_PWR is strict-forward, so the contribution is ZERO in every bin while the
  chopper clamps and appears only AFTER clamp release, as 0.118 W of bus-fed CHARGING through
  a forward-conducting MOT_PWR (V-MOT at V_BUS - 35.3 mV, 14.93 mA; deleting the link gives
  0.000000 J). The co-solve TODO is retired and the 0.15 J / 12 % test ceiling is replaced by
  two mechanism-specific assertions.] Chord-conductance
  stamp: identical settled numbers, neg_clamp 0. Floor 8 V (bound 2.983 A). constants_hash now
  6a88d04ba8a36e61. Reversal: HIL_PLANT.md 4.6.2 six-item list.
- WP-1B2a landed: tools/sdp_policies/sdp_policy_v4.json (lever, eta 0.88, alpha 0.11832639757736393,
  0 charge cells, policy sha 8ca7dcee... - CORRECTION: the "6c4843bb" quoted above from B1's report
  was a transcription error; v3 reproduced bit-identically first). Eta-era sweep folder
  sweep_20260902_eta088/ (41 artifacts; boundaries 0.111000 / 0.126136 hold to 5.7e-8 rel).
  Legs: greedy 0-6,21-25; calibrated 7,8,26-35 (eq-H2 minimum on BOTH stimuli; the drive cycle
  now discriminates legs); charge-admitting 9-20,36-40 (+4.01 % eq-H2 on ems-sdp). Live picks
  (live_picks.json): greedy idx 3 alpha 0.07394; cal idx 7 = the anchor (leg midpoint coincides
  structurally); charge idx 14 alpha 0.24841 (591 cells). Doc: docs/modeling/
  sdp_alpha_sweep_eta088_20260902.md. Four additive sweep-script fixes (era-aware bisection etc.).
- WP-1B1 review: 3 HIGH (H1 solve_dp backward pass still billed V_bus*chg - the policy was CHOSEN
  old-era while REPORTED new-era; latent for the 3 committed tables (0 charge stages both ways)
  but live at lambda_term 3.5-6 and for 3 of 16 db records; H2 ten duplicate --eta-chg
  registrations killed the db CLI; H3 fingerprint move orphaned all 16 db records) + 4 MED + 9 LOW.
  RULINGS: all accepted; H3 -> dp_profile_fingerprint OMITS eta_chg when None (B2b), tables
  regenerated so fingerprints return to their pre-round values. Verified by the reviewer: the
  ems-ftp75-5050 h2 move (0.0949 -> 0.0397) is ENTIRELY the pre-existing chg_ceiling 0.0
  staleness (old-era regeneration byte-identical on all 3501 rows). Fix agent dispatched.
- WP-1C landed (566 suite tests): every item-7 band re-derived by plant probe or eta-era walk; OC
  ceilings HELD (predicted peaks: sdpx 1.19 -> ~0.84 A, sdpb 1.26 -> ~0.95 A, mppt 1.16 -> ~0.72 A;
  re-pin from the first eta campaign); regen-harvest-true chopper floors LOWERED on measurement
  (max_of 1.0 -> 0.65 J, total_of 3.0 -> 1.9 J; probe 1.3043 J/window vs 2.1741 charger-off) -
  the one previously-measured bound that went down, flagged for operator review; socband FTP-75
  h2 band 0.028/0.046 -> 0.031/0.052 (era + corrected to the PHYSICAL walk figure); mppt
  tripwires re-provisionalized, peak <= 21 NOT pre-widened (predicted [15, 21-22]: a FAIL there
  is a calibration event); frontier asks held (cycle61 vs_reference predicted 0.859 -> 0.958 vs
  0.98 - headroom 14 % -> 2.3 %); eta_chg on the frontier coherence (resolved from sidecars);
  three alpha legs behind new `--with-alpha`; REPORT.md "Charger era" row; conventions section.
- PLAN CHANGE: campaign B will carry the eta-era validation AND the first MPC legs AND the alpha
  legs in one run (`--with-ftp75 --with-alpha`), because tools/ is edit-frozen during a campaign
  and a separate MPC campaign would cost the night an hour; every new leg is provisional-banded
  and scenario-isolated, so attribution stays per-leg.
- WP-1B2b landed (612 plant tests + 3 pending-regen fingerprint failures): sdp-v4 registered and
  frontier-eligible; sdp-v3 demoted (old-era, retained); ems-sdp + ems-ftp75-sdp rebound. v3/v4
  share maps differ on 76/2525 cells, all on SoC rows 0.552-0.555 (45+ nodes below the target) -
  walk-derived expectations transfer verbatim. DEVIATIONS ACCEPTED: ems-sdp-cross/-braking stay on
  sdp-v2 (they actuate the CHARGE threshold; v4's charge map is all-zero like v3's - the eta-era
  home for that mechanism is ems-sdp-alpha-charge); alpha legs run under a dedicated `sdp-sweep`
  strategy (non-frontier by construction; an import guard refuses sdp_policy_file on any
  frontier-eligible strategy). Certificate allowance: eta-era null measured window accepted only
  with window_intent + charge_measured_is_projection + charger block; bare null still fails.
  DP-table era guard both directions. Fingerprint omits eta_chg when None (02683031/403c5e71 back).
  Commits: 390f554, e653e90, 6702920, d70a620. MPC registration dispatched.
- MPC core review (commit 6702920): 4 HIGH (the transition-roll slicer advanced once per DECISION
  not per callback -> r_hold empty on 38/61 decisions, the adjudicated hybrid was inert; an empty
  roll job wiped the table; bind_scenario signature does not match the binder contract ->
  TypeError at registration; 5 of 9 targeted mutations survive the 43 tests) + 7 MED (real-time
  margin 16.5 ms not 14.9; mpc-sto bins its own charger draw; demand map hardcoded; the 0.762
  diagonal caveat is inapplicable - the stimulus sits in bin 23 whose self-transition is 0; charge
  window edges not a transition class; budget expiry is host-dependent; TPM reader unvalidated)
  + 12 LOW. All accepted (M1 ruling: per-tick chunking of the roll + lower budget so worst
  callback < 18 ms). Verified correct: objective/terminal units, levers, SoC integration, dwell,
  TPM orientation, MAT reader, clip fidelity, shadow-governor gating, Gate-1 reproduction.
  Fix agent dispatched (H3 first; registration agent notified).
- WP-1B1 fix round applied (307 miniforge / 56+16 stdlib): backward pass era-correct (lambda 3.5:
  old 0 stages 0.012521819 g, eta 157 stages 0.015344009 g; old era byte-identical); db CLI alive;
  16/16 records reachable; all three tables regenerated - data rows IDENTICAL, only the fingerprint
  line moved back (02683031 / 50fe8c40 / 403c5e71). Walk traced I_fc in a charge window 1.1372 ->
  0.7894 A. Admission margin recorded as sqrt(eta) = 0.93808, convention-free.
- MPC fix round applied (65 tests; mutation battery 14/14 caught). Slicer at the callback rate
  (r_hold on 60/61 decisions), merge-publish, bind signature, per-tick roll chunking (worst
  callback 10.17 ms at budget 10 ms), self-load subtraction, demand map from the artifact,
  charge-window transition class (46 of 107 transitions; cap of 4 never binds), max_candidates
  cap, TPM validation, modal-bin finding (T[23][23] = 0 on the soc-band stimulus).
- **FINDING + DECISION: Gate 1 FAILS with the roll table consulted** - ems-soc-band mean 0.00971
  (band 5e-3) / max 0.25000; the earlier 0.00389 was measured with the table inert. Mechanism:
  a 1 Hz re-command landing in an open-loop stage drops the governor into a feedforward slew
  neither the surrogate nor the roll (which assumes a held command) represents; the 18
  open_feedforward stages carry the error. DECISION: ship mpc-det/mpc-sto LIVE tonight with the
  failing gate recorded and mpc_share_pred_err banded at 0.30 provisional from this measurement,
  so campaign B measures the real board-side prediction error; the fallback (full governor rolls
  on open stages, ~8 candidates - design §3.5) or a feedforward-aware stage model is a MORNING
  decision. Reversal: drop the four ems-mpc* scenarios from the plan (one commit).
- **Campaign B launched** (commit 887933f; `--with-ftp75 --with-alpha`; plan 39 + FTP-75 + alpha
  legs incl. the four ems-mpc* legs). tools/ is edit-frozen until it completes. Python suites at
  launch: .venv_hil 1761 passed / 59 skipped (after re-pinning two stale tests); miniforge 2022
  passed / 1 skipped. Firmware suites untouched (fw v25's 3842/175/4324 stand).
- **Campaign B done: hil_report_20260902_011926 — 58/66, 1:16:45 wall (campaign_meta.json:
  runs 4240.9 s + overhead 363.9 s), 65 executed + drive SKIP.** FAILs: regen-harvest-true,
  ems-ftp75-socband, ems-ftp75-mpc, ems-sdp-cross, ems-sdp-braking, ems-mpc, ems-mpc-cross,
  mppt-tracking. Frontier cycle61 PASS (0.9632x vs soc-band, 1.0016x vs bound); ftp75 UNVERIFIED
  (socband reference failed its own checks); both MPC tuples UNVERIFIED on a TOOLING defect: the
  MPC legs' sidecars carry eta_chg None (registration seam) - queued for the fix round. Tool pass
  running; analysis dispatch follows; physics review (adversarial-doc-review over HIL_PLANT.md)
  starts now in parallel (read-only; the "after one eta-era campaign" condition is met).
- Campaign B scout: the two FAIL classes on ems-sdp-cross/-braking (never launched, rc=2) and
  ems-mpc/-cross/ems-ftp75-mpc (complete runs, rc=1 at the summary print) are ONE tooling
  defect - a non-cp1252 glyph printed to the Windows console (the new charger-era mismatch
  warning at the sdp-v2 bind; the mpc-det summary line). MPC run data intact; sidecars partial.
  Also: MPC_CAMPAIGN_MAX_CANDIDATES 343 = one charge option's enumeration; the cap cut real
  candidates on 13 decisions. eta billing verified active in the CSVs (p_chg_loss_w 0.866 W at
  0.8 A). Five analysis agents dispatched (A1 charger/regen, A2 EMS eta-era + frontier, A3 MPC
  + alpha, A4 PASS regressions, A5 replay audit); Codex round 1 of the HIL_PLANT.md review
  running in parallel.
- Campaign B analysis (A1-A4 in; A5 pending): ZERO board defects. FAIL classification: regen-harvest-true
  = suite defect (min_ticks unimplemented on numeric columns; physics clears 800 at 1173 ms);
  mppt-tracking = pin window overhangs the count-27 plateau in BOTH eras; ems-ftp75-socband =
  walk-fidelity gap (charge windows unmodelled; peak decomposes exactly, 18.8 % under LIMIT_I_FC_MAX);
  ems-sdp-cross/-braking + 3 MPC legs = the cp1252 defect (MPC data intact); ems-mpc-cross = genuine
  -0.13 % h2 miss (real divergence; do not widen). Validated: eta 0.88 model on every axis (bus draw
  0.58-0.69x sag-dependent, regen pack current x1.87-1.99, bookkeeping 1.9 mA, hardware charger draw
  0.5 %); cycle61 frontier 0.9632/1.0016; ems-ftp75 frontier would read 0.9656/0.9986; MPC ties sdp-v4
  (0.96212/1.00046; closed-loop prediction median 1e-5, all error open-loop, max 0.219); FIRST LIVE
  ETA-ERA LEVERS L_chg 0.33214 / L_share 0.41688 SoC/g (ratio 0.797) - model ordering confirmed,
  projected inversion REFUTED; sdp_policy_v4 = eq-H2 winner on the board (charge leg +3.81 % vs walk
  +4.01 %). DOUBLE ERA BOUNDARY: 151156 predates the asymmetry default; scp i_cut record broken
  (6.362275 vs 6.379737), comm-loss re-close split 0.3802/0.3381 about the old 0.3591 mean,
  soc-depletion latch +272.6 ms - all asymmetry-era, re-pin after campaign C.
- HIL_PLANT.md review: Codex round 1 = 8 findings; verifiers so far: F1 PARTIAL major (byte 15 is a
  fiat mirror under HIL_SIM; two suite labels overclaim), F3 PARTIAL minor, F4 CONFIRMED major
  (open-loop FEEDFORWARD writes the MDACs: 356 write ticks measured), F5 PARTIAL minor (mechanism
  refuted; hold is the cause), F6 PARTIAL minor (consequence refuted: 99.98 % of ticks at h 50 us),
  F7 CONFIRMED minor, F8 CONFIRMED minor (15/17 citations stale). F2 pending.
- HIL_PLANT.md adversarial review CLOSED (docs/reviews/hil-plant/run-001-2026-09-02.md + ledger):
  Codex round 2 conceded/refined everything; final F1/F2/F4 major, F3/F5-F8 minor, N2 minor, N1
  nit, N4 open-unverified. Physics corrections the operator will care about: (F2) the "6.5 % regen
  leak" was MISATTRIBUTED - it is post-clamp-release bus-fed charging through MOT_PWR forward
  conduction (0.088 J), the co-solve TODO is retired; (F4) open-loop FEEDFORWARD writes the MDACs
  (the MPC Gate-1 mechanism, confirmed in the firmware source and on the board); (F1) byte 15 is
  a fiat mirror under HIL_SIM. Fix rounds dispatched: tooling (campaign fix queue + review code
  items) and docs (HIL_PLANT.md + manual + conventions), disjoint files.
- Fix rounds landed: docs (7026e3b) + tooling (6c28dd2; 1795 stdlib / 1997 numpy green; matched-DP
  prefilled for the 7 eta-era EMS keys: dp-replay -0.20 %, sdp -0.35 %, soc-band +3.87 %,
  ftp75-5050 +5.73 %, -dp +4.35 %, -sdp +8.53 %, -socband +7.45 %). **Campaign C launched**
  (commit 6c28dd2, `--with-ftp75 --with-alpha`): validates the cp1252/finalize fix (5 legs re-run),
  numeric min_ticks, the mppt peak-form pin, the socband split, the substep gate, the MPC cap 1029
  (charge axis reachable), and re-pins the asymmetry-era baselines (scp i_cut, comm-loss both
  channels, soc-depletion latch) with a second reading of the eta-era levers. Fix-round review
  running in parallel (read-only); its findings apply after the campaign.

- Fix-round review (6c28dd2): 2 HIGH (the socband charge-window mask lacks a post-close settling
  hold -> ems-ftp75-socband WILL false-FAIL campaign C at 0.8628 A, the charger decay tail; the
  finalize-in-finally has zero test coverage) + 3 MED (substep gate should be a label; the binder's
  "bind SUCCEEDED" claim; unguarded teardown before the finalize) + 9 LOW. All accepted; applied
  after campaign C (tools/ frozen). Campaign C exposure: the socband FAIL is KNOWN-tooling; nothing
  else moves; no abort.
- **Campaign C done: hil_report_20260902_041414 — 65/66, 1:22:26, 65 executed + drive SKIP.** The
  single FAIL is the PREDICTED socband false FAIL (settling hold). Validated: regen-harvest-true +
  mppt-tracking now PASS under the fixed scoring; ems-sdp-cross/-braking + the three MPC legs ran
  and PASSED (cp1252 fix); cycle61 frontier 0.9615x/1.0016x (sdp-v4) and cycle61-mpc 0.9606x/1.0007x
  (cap 1029, first certified MPC frontier reading); ftp75 tuples UNVERIFIED only via the socband
  reference. Tool pass + consolidated validation analysis next; then the fix round from the review.
- Campaign C analysis (consolidated): 65/65 correct, 0 board-real. Every fix validated; first
  eta-era readings of the SDP charge-admission limit cycle (period 16.08-16.12 s, era-invariant
  < 0.3 %) and of the share-cut guard at its designed operating point (r pinned at DROOP_R_MIN,
  refuse -> slew, peak I_batt 0.43-0.48 A); lever STABLE to a second reading (L_chg 0.3318 /
  L_share 0.4169; alpha re-solve supported by two campaigns - operator decision); asymmetry-era
  anchors RE-PINNED (scp i_cut bit-exact 16 digits); repeatability floor corrected to ~50 ppm
  (the 8 ppm / 0.79 ppm records retired); NEW MED: MPC budget expiry after the cap lift (cross
  57.4 %); the cross h2 floor sits inside the MPC's own spread. Campaign B's power-on INIT_FAIL did
  not recur (re-flash path). Routed to the running fix agent.
- **Post-campaign fix round landed (5f1cfed)** — the fix-round review's 2 HIGH + 3 MED + 9 LOW plus
  campaign C's own queue. Four items are operator-class and each has a one-commit undo (digest table):
  the socband settling hold (exclude_hold_ms 10); the substep gate downgraded to a warning that fails
  only above a 0.1 % collapse fraction; ems-mpc-cross raised to mpc_budget_ms 15 ms; and mpc_h2 made
  informational on that leg until the cap-lifted walk re-band. Tests at close: .venv_hil 1810 passed /
  61 skipped; miniforge 2209 passed / 1 skipped (16 suites); firmware untouched (fw v25's
  3842/175/4324).
- **Campaign count decision: STOPPED AT TWO** (authorization was up to five). Campaign C was clean —
  65 of 65 executed runs correct, every campaign-B fix validated, the single FAIL predicted in advance
  — and every quantity a third campaign would touch now has two agreeing readings. The remaining
  mandate (close-out documentation, the skill update, the digest and retrospective) needed the time,
  and the α re-solve, the MPC fallback and the physics record are operator decisions that should
  precede the next campaign rather than follow it. Cycle count for the session: 2 campaigns /
  5 fix rounds / 1 decision pair.

---

## MORNING DIGEST (FINAL)

Session closed at commit `5f1cfed` plus this close-out; 16 commits, all on main. Two campaigns ran
against a budget of five. Both are analysed, both fix rounds are committed, and the board carries no
defect from either. Every number below appears in a ledger, a report folder, a committed document or
a commit message; each claim carries its pointer.

**What to read first:** this digest, then the CLAUDE.md addendum 2026-09-02, then the two ledgers
(`HIL Results/hil_report_20260902_011926/` and `.../hil_report_20260902_041414/`), then WORK_QUEUE.md
§0 for the decisions that need you.

### What you asked for, and what was delivered

Your brief carried eight verbatim rulings (this log, §2026-09-01/02 header). Status of each:

1. Ag105 charge efficiency 0.88 static — DELIVERED. `ETA_CHG` = 0.88 in `tools/hil_electrical.py`;
   the physics record is `docs/HIL_PLANT.md` §4.6.1.
2. η applied to the simple engine too — DELIVERED. Both engines bill the charger through one rule
   (CLAUDE.md addendum 2026-09-02, first bullet).
3. Efficiency change before the next campaign — DELIVERED. Commits `390f554` and `e653e90` precede
   campaign B's launch commit `887933f`.
4. α follows the η-era matched DP — DELIVERED. The DP charges on zero stages, so `--alpha-mode lever`
   shipped as `sdp_policy_v4.json` (CLAUDE.md addendum, the RULING bullet). ⚠️ Two live readings now
   put that α below the measured admission window; see finding 3.
5. Live α points at each leg midpoint — DELIVERED. Picks idx 3 / 7 / 14 in
   `tools/sdp_policies/sweep_20260902_eta088/live_picks.json`; all three ran and passed in both
   campaigns.
6. MPC deterministic first, stochastic second, live against SDP and DP — DELIVERED. Four scenarios
   registered; all four ran in campaign C with the candidate cap lifted, and the frontier tuple is
   certified.
7. Physics review after at least one η campaign — DELIVERED. Record
   `docs/reviews/hil-plant/run-001-2026-09-02.md`; ledger `docs/reviews/hil-plant/ledger.md`.
8. Campaign wall-clock as report metadata — DELIVERED. `campaign_meta.json` in every report folder;
   campaign B 1:16:45, campaign C 1:22:26.

Campaign budget: 2 of 5 used. The session stopped after campaign C because C was clean and a third
campaign would have added repeat datapoints to quantities two readings already pin, while your review
of the physics record, the MPC design and the α question governs what runs next (the stop-at-four
precedent, 2026-09-01).

### Headline findings

Pointers: the two `HIL_SUMMARY.md` digests for the headline form, the paired `HIL_FINDINGS.md` for
per-run evidence, and the CLAUDE.md addendum 2026-09-02 for the committed record.

1. **Zero board defects across both campaigns.** The suite scored 58 of 66 and then 65 of 66;
   analysis corrected both readings to 65 of 65 executed runs behaving correctly. Campaign B's eight
   FAILs were one console-encoding defect (five runs), two scoring defects, and one walk-fidelity
   gap, plus one genuine MPC divergence. Campaign C's single FAIL is the settling-hold defect the
   fix-round review predicted before launch.
2. **The η = 0.88 charger model is validated on every independently measurable axis**, including the
   charger bus draw on hardware within 0.5 % of the model at a sagged 14.15 V bus (campaign B
   `HIL_FINDINGS.md` §A1, §A3).
3. **The η-era lever pair is measured twice and stable.** L_chg 0.33214 then 0.331758 SoC/g; L_share
   0.41688 then 0.416896; ratio 0.797 then 0.7958. The projected inversion is refuted and the model's
   ordering holds. Two consequences reach your desk: the end-to-end charge round-trip on the board is
   0.797, not η, because bus sag is billed to the charge leg; and `sdp_policy_v4`'s α sits 1.34 %
   below the measured admission window (0.11993, 0.15071) in BOTH readings, so the measured-lever
   re-solve to **α ≈ 0.1343** is now an actionable operator decision.
4. **The governor-aware MPC ran live and its frontier reading is certified.** `cycle61-mpc` reads
   0.9606× against soc-band and 1.0007× against the DP bound, tying sdp-v4's 0.9615× / 1.0016×; on
   FTP-75 the two are within 0.015 %, inside the repeatability floor, and must not be ranked. The
   prediction error has exactly the designed structure — exact where the stage is closed-loop, all of
   it in the open-loop stages — and reproduced to the digit across campaigns.
5. **Lifting the MPC candidate cap moved the binding constraint to the solve budget.** At cap 1029
   `cut_by_cap` is 0 on all four legs, so "the MPC declined to charge" is finally a supported reading;
   but `ems-mpc-cross`'s median solve is 10.002 ms and 57.4 % of its decisions expire the 10 ms budget.
   Expiry returns the shifted incumbent, so no unsafe command is issued. Fixed in `5f1cfed` by a
   per-scenario `mpc_budget_ms` of 15 ms on that leg plus `candidates_max` reporting.
6. **The fw v25 share-cut guard held a second time, now at its designed operating point.** At each
   heavy BT restore `r` pins at `DROOP_R_MIN`, the cut is refused, and the slew carries `r` off the
   band edge; peak `I_batt` 0.43–0.48 A where the pre-guard campaign 080905 reached 4.64 A, and
   `V_bus` rises where it once collapsed. Zero hazard cuts campaign-wide.
7. **Three standing records were corrected by measurement.** The same-config h2 repeatability floor
   is ~50 ppm, not 8 ppm — so no frontier margin under ~0.1 % is resolved; the replay share-cut census
   baseline under the tool's own definition is 118 / 6 / 2 / 0.5722 A; and the teardown-lead band is
   0.04–0.55 ms. The asymmetry-era anchors are re-pinned, `scp` `i_cut` bit-exact to 16 digits.
8. **The physics review found three major items** (`run-001-2026-09-02.md` §Adjudication). The "regen
   leak" was misattributed; the open-loop feedforward submode does write the MDACs; observation-frame
   byte 15 is a fiat mirror under `HIL_SIM`. One item, `PLANT-R1-N4`, remains open-unverified.
9. **Campaign B's power-on INIT_FAIL did not recur.** Campaign C's first run opened with campaign B's
   last latch word, so the carried-in chain holds across the campaign boundary and the observation is
   attributed to the re-flash's power-on path. That operator item is closed.

### Reversible decisions

Each decision was taken without you and each has a one-commit undo.

| Decision | Where it is recorded | One-commit undo |
|---|---|---|
| α follows the DP: `sdp_policy_v4` ships and `ems-sdp*` is rebound to it | this log, "RULING (operator rule 4…)" | Rebind the `ems-sdp*` scenarios to `sdp-v3`, which stays registered as an old-era policy |
| MPC shipped live with Gate 1 recorded as failing | this log, "FINDING + DECISION: Gate 1 FAILS…" | Drop the four `ems-mpc*` scenarios from the plan |
| Physics M3: the regen cap stays output-referred and is NOT netted against the chopper | this log, "WP-1A fix round applied", M3 ruling | Adopt the netted form (it destroys 0.64 J hi-fi / 1.43 J simple of genuine harvest, and a pre-existing WP-C test fails under it) |
| Fingerprint reachability: `dp_profile_fingerprint()` omits `eta_chg` when it is None | this log, WP-1B1 review rulings, H3 | Include the key, and accept that all 16 database records are orphaned |
| The three DP tables regenerated as η-era solves | this log, WP-1B1 landing note | Restore the old-era fixture, whose regeneration is byte-identical |
| `regen-harvest-true` chopper floors lowered on measurement | this log, WP-1C landing note | Return the floors to 1.0 J and 3.0 J; the board reads 1.59 J and 6.36 J, so restoring them upward is the queued calibration item |
| The replay share-cut census ships as a NOTE, not a scored check | WORK_QUEUE.md §0a, shipped list | Promote it to a check row with a threshold |
| The socband charge-window mask gains a 10 ms settling hold | `5f1cfed`; review H1 | Set `exclude_hold_ms` to 0 and accept the charger decay tail in the charge-free arm |
| `substep_resolution` becomes a warning, failing only above a 0.1 % collapse fraction | `5f1cfed`; review M1 | Restore the hard gate at n_min ≥ 8 |
| `ems-mpc-cross` runs at a 15 ms solve budget | `5f1cfed`; campaign C finding | Return the leg to the shared 10 ms budget and accept 57.4 % expiry |
| `mpc_h2` is informational on `ems-mpc-cross` | `5f1cfed`; campaign C fix queue | Restore it as a scored check, with the band edge inside the MPC's own spread |

### Your bench list for today

These are the measurements no amount of analysis can supply. Full context in WORK_QUEUE.md §3.

1. **Ag105 charge efficiency at our operating point.** The datasheet's 88 % typ is stated at 25 °C,
   12 Vin and 3S. The rig runs 15–16 Vin into a 2S pack. Measure input and output power there.
2. **The measured charge round-trip against η.** Two campaigns measured 0.797 end to end where the
   model uses 0.88. The shortfall is attributed to bus sag billed to the charge leg. A bench reading
   separates that attribution from a genuine converter-efficiency error.
3. **MPPTD-disabled-charge semantics.** Still unverified on hardware. Two designers read the
   datasheet oppositely, and the firmware carries a holdoff instead of a semantic change.
4. **The 30 ms survivor blanking against a real RT1987 turn-on.** HIL validated the logic against the
   modelled `t_D_ON` only. The failure direction is asymmetric. Never shorten it on the model.
5. **VESC regen commanded-versus-delivered mapping.** It sets `VESC_REGEN_I_MAX_A` and `ETA_REGEN`,
   both of which carry `TODO(verify)`.
6. **An open-loop share sweep ('O' command) above 0.60 A.** The asymmetry fit has no open-loop
   feedforward window in the corpus, so the fit rests on closed-loop windows alone.
7. **Silvertel EPROM endurance.** Still `TODO(verify: Silvertel)`; the structural lifetime bound is
   ~236 writes.

---

# RETROSPECTIVE — the 2026-09-01/02 session (feeds .claude/skills/overnight-autonomous-session)

## What worked, with evidence

1. **Reviewing a fix round before its validating campaign.** The review of `6c28dd2` predicted the
   exact FAIL campaign C would produce, with the number (0.8628 A, the charger decay tail) and the
   guard that recovers it (≥ 5 ms). One FAIL therefore arrived as a known artefact rather than an
   investigation, and the fix was written before the analysis started. This is the single highest-
   leverage process change of the night and is now in the skill.
2. **A validation campaign priced correctly.** Campaign C was analysed by one consolidated agent that
   recomputed every number it asserted, against campaign B's per-batch fan-out of five agents plus an
   adversarial replay audit. The verdict quality held — the consolidated pass found a NEW MED (the
   budget expiry) that no expectation was watching for.
3. **Parallelism on disjoint files against a running campaign.** The adversarial physics review of
   `HIL_PLANT.md` ran read-only while campaign B executed, and the campaign-B fix round's docs and
   tooling halves ran as separate agents on disjoint files (`7026e3b` and `6c28dd2`). Neither
   collided with the `tools/` edit freeze.
4. **Second readings settle questions that one reading only raises.** The α question, the lever pair,
   the limit-cycle period, the guard behaviour and every asymmetry-era anchor moved from provisional
   to actionable purely because a second same-config campaign ran. The 8 ppm repeatability record was
   also retired this way: it was a one-campaign coincidence, and the true floor is ~50 ppm.
5. **Decision logging with reversal paths.** Every operator-class call in this file names its commit
   and its undo, and the digest's table is assembled from those entries rather than from memory.

## What failed, and the correction adopted

1. **The Windows console is cp1252.** One non-cp1252 glyph in a suite print killed five of 66 runs:
   two legs never launched (the exception was swallowed as a bind failure) and three MPC legs
   completed their runs then crashed before sidecar finalization. Correction: tool-side prints stay
   ASCII, the console is made lossless, finalization moved into a guarded `finally`, and the binder's
   `except` was narrowed. Subagent smoke runs cannot catch this class — their pipes are UTF-8.
2. **Long shell heredocs break the tool wrapper.** Two agent launches were lost this way. Correction:
   write files with the Write tool and keep Bash heredocs short and free of nested quoting.
3. **"Same as baseline" written from memory was wrong for 16 runs.** The comparison campaign predated
   BOTH the charger change and the converter-asymmetry default, so a first draft attributed
   asymmetry-era drift to the charger. Correction: every analysis brief states every run-era field
   that moved since the baseline, read from the sidecars, not recalled.
4. **The adjudicated MPC mechanism shipped inert.** The transition-roll slicer advanced once per
   decision instead of once per callback, leaving the roll table empty on 38 of 61 decisions, so the
   hybrid the decision pair produced was not actually running when its gate was first measured.
   Correction: a mutation battery on the new module, and a gate result is only quotable once the path
   it exercises is proven live — the honest reading was to ship with the gate recorded as FAILING.
5. **A scoring spec the judge could not satisfy failed a correct board.** A `column` + `min_ticks`
   pairing was structurally unimplemented, and a mppt pin's window overhung the plateau it cited.
   Correction: an import guard refuses any pairing the judge cannot honour, and a pin is calibrated
   against the campaign it cites. A mask on a switch bit needs a settling hold for currents that decay
   after the bit clears — the defect that produced campaign C's only FAIL.

## Economics (for future scaling judgment)

About 35 subagents, 1 decision pair (the MPC design), 2 campaigns totalling roughly 2 h 40 min of
board time, 5 fix rounds, 16 commits. Board time was again the bottleneck, and the two biggest
wall-clock wins were unchanged from the previous session: running orchestrated rounds on disjoint
files against a live campaign, and folding several work packages into one campaign because `tools/`
is edit-frozen while a campaign runs.

# Overnight autonomous session log - 2026-09-02/03

**Mandate (operator, 2026-09-02 evening, verbatim):** "fw v26 is flashed, begin the overnight
campaign(s)". Plan as presented and accepted: campaign D = full suite with
`--with-ftp75 --with-ftp75c --with-alpha` (first bleed-era campaign on fw v26; goals in
priority order: zero board defects and bit-identity to v25 below the clamp ceiling; loss-map
bound within 0.3 % on dp-replay legs and SDP legs at or above bound; BLEED-ERA anchors
re-pinned; first ftp75c legs; mpc-sto as frontier MPC on the 9-point ladder). Campaign E only
if D surfaces a tooling defect needing board validation, or once the fw v26 clamp scenarios
land (mirror round in progress). Budget: 5 overnight, stop early when clean. Standing
constraints: PSCAD/, USER_NOTES.md, references/ and the two .ino flag lines never committed;
no tree-wide git ops by subagents; tools/ edit-frozen for the running campaign's tree.

**Start commit:** 201de7b (main). Board reachable (ping 192.168.1.50, 0 % loss). fw v26 on the
board per the operator.

## Decisions (with reversal paths)

- **D-1 Campaign D runs from a detached git worktree at 201de7b**
  (`C:/Life Ops/School/Thesis/DC-Balancer-D`, `--out` into the main tree's `HIL Results/`).
  Reason: the fw v26 tools-mirror agent has uncommitted edits across ~20 tools/ files in the main
  tree, and campaign children import tools/ fresh per run; launching from main would mix code
  versions. The worktree pins every child to the committed 201de7b tooling, and the mirror round
  continues in main in parallel (disjoint trees). Consequence: campaign D carries NO clamp
  scenarios and no fw v26 tooling mirror (aux bits 4/5 unmasked; the clamp is inert on the
  registered stimulus set anyway, design note section 8). Reversal: none needed; the worktree is
  removed after the campaign (`git worktree remove`).
- Launch: 20260902_220604, log scratchpad/campaign_D_20260902_220604.log.
- **fw v26 tools-mirror round landed** (uncommitted, main tree): governor_model port + firmware
  equivalence harness (test/gov_ceiling_harness.cpp vs tools/test_governor_ceiling_equivalence.py,
  700-row sequence, flags exact / setpoints float32), delivered-share semantics in DP/SDP/MPC/walk
  (three committed tables byte-identical, no fingerprint key), suite aux-bit masks, _ALPHA_FC_CEIL
  1.30 A, scenarios fw26-clamp-cruise / fw26-clamp-sweep, BLG bit-7 + plant CSV columns, docs.
  Implementer suites: .venv_hil 2080 / miniforge 2761. Flagged: ems-ftp75-5050 DP table is stale
  against the ca2d084 grid widening (header still 0.25..0.75). Opus review dispatched.
- **Campaign D, run 9 `regen-harvest-true` FAIL = FALSE FAIL (scoring defect).** The sw_ring
  estimator adds a fixed 1.95 V Death-5 load-dump term to the node at every cut > 50 mA; with the
  60 kOhm bleed the charger node now sits ON the chopper clamp (18.064 V) when the 65 mA REGEN
  open is commanded, and 18.064 + 1.95 = 20.014 V > 20 V abs-max. Structural: the estimator's
  ceiling (18.050 V) is 50 mV below the clamp state the scenario REQUIRES. Physical ring 0.8 mV.
  Board correct. Fix queued for the post-campaign round (verdict gate on the load-dump class).
  **D-2 ruling:** the verdict gate uses the firmware's share-cut load-guard threshold (0.5 A),
  not the agent's census-derived 1.0 A, so the estimator's hazard class equals the firmware's
  refused-cut class. Reversal: change one constant in hil_electrical.py. Chopper energies moved
  +25 % / +68 % inside their provisional bands (bleed-era re-pin).
- **fw v26 mirror review (Opus): SHIP-AFTER-FIXES, 4 HIGH / 8 MED / 11 LOW, firmware port exact.**
  H1: the reachability claim "inert on every registered stimulus" is FALSE - ems-y-b30-v3's
  filtered I_tot peaks 2.3355 A with post-clip FC demand 1.5180 A (11 ticks > 1.25 A at t ~ 27.02 s,
  campaign C CSV; campaign B 9 ticks), so it is NOT v25-identical on fw v26 (campaign D run 23
  already PASSed its +/-800 ppm h2 anchor: analysis item). H2: min_value scores the window PEAK,
  every "held at" claim must be floor_min_value. H3: sweep settle 1.5 s < 1.69 s rise of the 0 -> 3
  m/s step (I_tot ~3.35 A, I_batt ~2.10 A in the tail; no latch, unbounded). H4: solve_dp()'s OC
  feasibility test is dead once delivered_share() caps FC at 1.25 A, and there is no BT arm.
  **D-3 ruling (H4):** the DP judges FEASIBILITY on the COMMANDED (pre-clamp) FC current against
  LIMIT_I_FC_MAX, as before, and on the delivered BT current against LIMIT_I_BT_MAX; COST and
  DYNAMICS use the delivered share. Reason: a stage-to-stage demand step splits at the converged
  ratio within one sample while the clamp needs ~5 slew ticks + ~20 ms EMA, so a DP that relied on
  the clamp for feasibility would command OC_FC latches on steps; the clamp is credited only where
  it is exact (ramps). Reversal: one predicate in solve_dp(). All MED/LOW accepted; ems-ftp75-5050
  stale table confirmed ORPHANED (nothing consumes it) - left alone, operator decision
  (regenerate or delete) queued; the WORK_QUEUE charge_mask() delivered-share line closes
  NOT-APPLICABLE (single-source window, clamp inert). Fix round dispatched (Opus).
- **Campaign D FAILs classified (runs 31-35, 40, 41; agents' evidence in HIL_FINDINGS.md):** all
  board/plant correct. ftp75c x5 `signal_the` = aggregator in the wrong spec list (structurally
  impossible check; physics 5.46-5.49 J vs 2.5 J); MPC share floor = constants left at the pre-widening
  band (0.15 / 0.2375 are ladder rungs 1 / 2; cross leg now 0 % expiry vs C's 57.4 %); ftp75c
  fc_bounded = charge-handoff transient at the regen manager's trailing edge; mppt-tracking = the
  frozen mirror carries the braking 27 into the cruise window (bleed keeps the node clamped). Both
  ftp75c frontier tuples PASS by hand (1.0088 / 1.0107 and 0.9903 / 0.9920 at lambda 0.41).
  **D-4 ruling (regen manager trailing edge):** the manager releases `charge_goal` on the same
  condition it uses to open - the commanded motor current leaving the braking region at 2x the
  firmware's regenActive threshold - instead of at the window's wall-clock end, so a vehicle that
  stops early never hands off into a single-source FC_CHARGE window; the fc_bounded split (charge-free
  arm unchanged + a 0.60 A charge-window arm) ships as well so the handoff regime stays bounded if it
  recurs. Reversal: one predicate in RegenManager.apply(). All fixes go in the post-campaign round
  after the fw v26 fix agent lands (same files).
- **Campaign D done: hil_report_20260902_220604 - suite tally 63/71 (rc 1 = failing-suite exit),
  70 executed + drive SKIP.** All eight FAILs classified DURING the run as tooling artefacts (ledger):
  regen-harvest-true (estimator), ftp75c x5 (impossible check / handoff transient), ems-mpc-cross
  and ems-ftp75c-mpc (stale ladder constants), mppt-tracking (frozen mirror carry). Frontiers: cycle61
  0.9638x / 1.0018x, ftp75 0.9656x / 0.9992x, cycle61-mpc 0.9638x / 1.0017x, ftp75-mpc 0.9653x /
  0.9988x (all PASS); ftp75c and ftp75c-mpc UNVERIFIED on the impossible check only (hand-computed
  PASS 1.0088 / 1.0107 and 0.9903 / 0.9920). Tool pass running from the 201de7b worktree
  (coherent with the CSVs; the main-tree analysis module is mid-edit). Consolidated validation
  agent + replay audit follow the tool pass.
- **fw v26 mirror fix round landed (Opus): 25/25 findings applied.** Reachability probe committed
  (tools/probes/probe_fw26_clamp_reachability.py: ems-y-b30-v3 is the ONLY registered stimulus over
  the ceiling, 11 ticks predicted from campaign C; campaign D measured 12 - inside the new [1, 60]
  aux_bit band); floor_min_value on every level spec; sweep settle 2.5 s + I_batt/total bounds; D-3
  feasibility split (commanded FC / delivered BT) with the three tables byte-identical; MDAC bands on
  the 12-bit code at 2 %, sub-threshold arm relabelled model-fidelity, clamped-region pin added;
  reachability guard at 1.55 A in both helpers; SDP ladder snapped (v3/v4 shas exact); TARGET_FW 26;
  aux names validated at import; constants_hash back to HEAD's c5e8d151 (the review's 45845c95 was
  the round's own value); BLG bit-7 column renamed share_gov_ceiling; BenchLogAnalyzer.exe rebuilt.
  Implementer deviations recorded (the committed walk figures were wrong: engagement on the first
  tick, duty 1.0000, I_fc pinned 1.2500 A with no overshoot when the pre-phase is walked; L6 bound 70;
  ROLL constants not re-measured). Orchestrator suite rerun in progress; commit follows.
- **Commit c8b50ff (pushed): fw v26 tools mirror + fix round.** Orchestrator suites: .venv_hil 2087 /
  80 skipped; miniforge 2778 / 1 skipped + 1 wall-clock flake (test_the_search_width_reads_no_clock,
  3/3 in isolation, under the concurrent matched-DP load). **Post-campaign-D fix round dispatched
  (Opus):** A1-A5 scoring defects (signal_the relocation + import guards; MPC floor/ceil from
  SHARE_BAND_DP with the right shape; D-2 estimator verdict gate at the 0.5 A load-guard class;
  mppt cruise window after the mirror goes live; ftp75c fc_bounded split), B1 the D-4 regen-manager
  trailing-edge release, C the BLEED-ERA re-pins from the ledger, D1-D9 conventions/reporting
  (comm-loss re-close mechanism, census as a spread, replay zero-coverage of v26, ML0217 chain
  exception, vacuity counter + tripwire denominator, MPC summary windowing, ftp75c-mpc marker,
  candidate_cost_ms), E docs. Matched-DP solves still running from the worktree.
- **Campaign D closed out:** matched-DP solves merged into tools/dp_db (20 records; the three
  sdp-sweep alpha-leg records are WRONG - resolution defect, add-on item A6 sent to the fix agent),
  worktree DC-Balancer-D removed, EMS_COMPARISON.md commentary written, FINAL SUMMARY in
  HIL_FINDINGS.md, HIL_SUMMARY.md written. Loss-map bound validated on the board (dp-replay
  -0.18 % / +0.06 %). Waiting on the post-campaign fix round; campaign E (validation of the fix
  round + the two clamp scenarios + the D-4 regen-manager change) is the planned second campaign.
- **Post-campaign-D fix round landed (Opus): A1-A6, B1, C, D1-D9, E all applied**; campaign D
  re-judged offline to 0 FAILs on all eight formerly-failing runs; suites 2113 / 80 and 2809 / 1.
  A6 mechanism: SOC_BAND_DRAIN_SCENARIOS was a hand-typed mirror missing the three alpha legs (the
  B2 defect of 2026-09-01 again, at the identical 0.0034 g) - now derived from the simulator in all
  three offline mirrors; the three wrong solve records deleted, re-solve launched from main.
  **Implementer deviation on B1:** the manager's early release reads the observation-frame motor
  current, which the walk's feedback view lacks, so the walk keeps the wall-clock end (walk regen
  duty is an upper bound on the live one; documented). D8 CANDIDATE_COST_MS_NOMINAL 0.0300 ->
  0.0392 is a behavioural change to the MPC plan (bounded by the existing < 0.5 % sweep test).
  Regen-harvest-true chopper floors, mppt dwell and the ems-y band deliberately NOT raised onto
  the bleed-era values (bench bleed calibration outstanding). Opus review dispatched (scoring
  semantics changed: adversarial audit is not streamlined away).
- **Fix-round review (Opus): SHIP-AFTER-FIXES, 1 HIGH / 4 MED / 6 LOW; A1-A6, C, D verified clean
  (803 sw_ring events across 18 campaign folders: over_absmax fired 3 times ever, all the 65 mA
  REGEN opens; 0 events >= 0.5 A ever raised it; mppt window 29.1 s clears every mirror-live onset
  by 137-151 ms; every re-pin matches the ledger to the digit; no band widened; D8 inert on the
  plan, real in the search).** H1: the D-4 release was a zero-hysteresis comparator at -0.2 A and
  fires on threshold chatter during genuine braking (campaign D W1 at 23.385 s, W6 at 167.116 s
  with 3.94 s of -8 A braking still to come); the latched release then drops regen_commanded and
  lifts the "regen window must not arm an FC dwell" guard mid-braking. **D-4 refined:** arm at
  -0.2 A, RELEASE at -0.1 A (= the firmware's regenActive exit) so the host release strictly
  trails the firmware's; the reviewer verified on the trace that this suppresses all three spurious
  releases and keeps both genuine ones. M2 mppt_threshold_moved at exact zero margin (range 2) ->
  range >= 1; M3 four ftp75c legs at electrical any cannot pass the hi-fi-only aggregator -> hifi
  + guard; M4 the 67.2 s handoff lands inside one commander period and is bounded by arm 2, not
  closed; lens-3 ruling: store drain membership in new dp_db records and warn on read-time
  mismatch (no re-solve, no orphaning). Fix agent 2 dispatched.
- **Fix round 2 landed (Opus):** two-level regen-manager rule (arm -0.2 A, release -0.1 A) replayed
  on the campaign-D ftp75c-5050 trace: releases only at the two true standstills (W3 67.2041 s,
  W6 171.0441 s; W1/W5 grazes suppressed), 198-sample measured fixture pins it; M2 range >= 1
  (measured exactly 2 in B, C, D); M3 four ftp75c legs pinned hifi + a fourth import guard; M4
  re-measured: nine of ten release-to-FC_CHARGE margins (1.0-20.3 ms) sit inside one commander
  period, so the handoff may occur at BOTH edges and arm 2 bounds it (the "3.9 s margin" at 171 s
  was an artefact of the single-level rule); M5 all three alpha records post-fix (09:10-09:11Z),
  alpha-cal bit-identical to ems-sdp's bound; drain-membership witness stored on new dp_db records
  with a read-time warning; L1-L6. Implementer suites 2129 / 80 and 2825 / 1 (the review's 2826 was
  the miscount, 2809 + 16). Orchestrator rerun in progress.
- **Commit d941170 (pushed): post-campaign-D fix round + review fixes + 20 matched-DP records.**
  Orchestrator suites 2129 / 80 and 2825 / 1. **Campaign E launched from main at d941170**
  (`--with-ftp75 --with-ftp75c --with-alpha`, 73 runs incl. fw26-clamp-cruise / -sweep, ~98 min):
  validates the fix round on the board (eight formerly-failing runs, the two-level regen release,
  the clamp scenarios' first measurement, the ems-y-b30-v3 aux bounds). tools/ edit-frozen; the MPC
  0/1 single-source enumeration round runs in an isolated worktree meanwhile. Campaign budget after
  E: 2 of 5.
- Hygiene items from the reviewer's A6 verification sub-agent (tools/ frozen during campaign E;
  queue for the close-out pass): hil_plant_sim.py ~8744 banner names a non-existent
  `_SIM_SOC_BAND_DRAIN_SCENARIOS` and says "two mirrors / alpha legs not needed" (three mirrors,
  alpha legs included); HIL_PLANT.md ~2882 "both mirrors" -> three; gen_dp_ems_table.py prints a
  full summary at exit 2 when refusing to overwrite without --force (regeneration scripts must
  check the exit code); gen's drain tuple is an import-time snapshot while mpc/walk resolve at
  use (monkeypatch-visible only). Confirmed: alpha-leg build_demand bit-identical to ems-sdp in
  both engines and both loss-map eras; all 71 dp_db records reachable.
- **MPC single-source round landed in worktree branch worktree-agent-ad89e0a117aa9b279 (Opus,
  based on d941170; merge deferred until campaign E completes).** Transport confirmed: .ino:5663
  constrains the received setpoint to [0, 1], not the band, so exact 0/1 reaches
  updateShareSetpointCutoff() unchanged (the ems-y-b00 profiles already use it); no protocol change.
  Rollout-time admissibility (_ss_admissible over the shadow governor, 200-tick window, seven refusal
  reasons), block-0-only candidates appended after the ladder, single-source bus law billing,
  survivor-referred OC bound, guards for regen / FC-charge / deferred cut / latch. FINDING: the load
  guard never refuses permanently inside the OC-admissible region - the deferral clips the reference
  into band and walks the doomed channel down until the guard admits (delay, not verdict; worst 34
  ticks measured), contrary to the design record's resolution 1. Economics: eq-H2 gains 0.01-0.43 %
  on the five MPC legs (BT-only 8-83 stages; FC-only admissible, never selected) - a control-set
  completeness change, not a performance one. ems-mpc-single registered (default plan, 61 s).
  Worktree suites 2151/80 and 2835/17, one CRLF-environmental failure. Review dispatched.
- **MPC single-source review (Opus): SHIP-AFTER-FIXES, 4 MED / 5 LOW, no safety defect.** Firmware
  trace confirmed end to end (0/1 consumed by updateShareSetpointCutoff(); the deferral is a live
  reference clip into band at .ino:10610; the release arm carries no load guard; the FC-cut ->
  charge-window dark-bus ordering is already closed by the S2 restore at .ino:9489; the fw v26
  clamp is cleared before either writing arm under MODE_LATCHED). Plan invariance verified against
  d941170 itself: 3050 commands identical, candidates_max 1536 both ways. MED-1 the incumbent snap
  after a BT-only commit seeds the FC rail (index distance, not share distance) - live-reachable on
  a budget expiry; MED-2 the ems-mpc-single h2 band is scored from an unbounded search; MED-3 the
  regen guard reads a host key the leg never writes; MED-4 the inertness test compares the module
  with itself. LOW-1 grid worst-case deferral 88 ticks (2.3x margin under the 200-tick window, not
  "six blanking windows"). Fix agent dispatched into the worktree; merge after campaign E.
- **Campaign E done: hil_report_20260903_031220 - 72/73, 72 executed + drive SKIP, wall 1:40:26.**
  All eight campaign-D FAILs read PASS on the board; all six frontier tuples PASS (cycle61 0.9635 /
  1.0018, ftp75 0.9657 / 0.9994, cycle61-mpc 0.9634 / 1.0017, ftp75-mpc 0.9649 / 0.9986, **ftp75c
  1.0091 / 1.0076 and ftp75c-mpc 0.9931 / 0.9916 - first certified compressed-cycle readings**);
  fw26-clamp-cruise PASS 13/13 on its first execution; ems-y-b30-v3's aux checks PASS. **The one
  FAIL is fw26-clamp-sweep, and it is BOARD-REAL: at t = 38.000 s the sweep steps the commanded share
  0.40 -> 0.84 at I_tot 1.84 A; the clamp engaged at +18 ms (aux 0x13) but I_fc rose 0.737 -> 1.489 A
  in the next 10 ms and OC_FC latched at 38.029 s (State 99 for the rest of the run, so 13 downstream
  checks fail as consequences).** This is the D-3 step-transient regime measured: the clamp bounds the
  reference on the filtered total, the network re-splits at the plant's time constant, and a 0.44 share
  step at 1.84 A outruns it. Design intent (OC_FC is the feedback) - not a firmware defect; a
  scenario-design gap in the sweep (it STEPS the share where the ems-y legs interpolate). Tool pass
  running; per-run Opus agent on the sweep + a consolidated validation agent follow.
- **MPC single-source fix round landed and MERGED (7de3f11 on the worktree branch; merge 4887bd3
  on main; conventions leftovers 5e2e3fd).** MED-1 value-based seed snap (BT-only incumbent seeds
  0.15, FC-only 0.85); MED-2 ems-mpc-single gets mpc_budget_ms 15 and an informational h2 band;
  MED-3 the regen guard also reads the observed REGEN switch bit; MED-4 feature-off plan pinned by
  sha over 3050 commands (identical to d941170); LOW-1 grid worst-case deferral **118 ticks**
  (1.69x under the 200-tick window; 2 of 400 grid points refuse on the load guard at 0.60 A total,
  so SS_REFUSE_CUT_LOAD is reachable); .gitattributes -text on the two generated profile modules.
  **Incident:** main's working copy of tools/dp_results_db.py carried a duplicate --eta-chg argparse
  registration of unknown provenance (CLI dead: "conflicting option string") - not in any commit;
  restored to d941170's version (single-file checkout by the orchestrator). Worktree removed.
- **Pushed 4887bd3 (MPC single-source merged); main suites 2165 / 80 and 2865 / 1 (the CRLF test
  passes in the LF main tree).** Campaign E sweep analysis (Opus) in the E ledger: REAL, board correct,
  scenario steps velocity AND share upward in one packet at region 5->6 (and 10->11); the clamp engaged
  on the first tick, the slew limiter bounded the reference for 9 of 12 ticks, the 20 ms EMA under-read
  the rising total by 25.6 % against a 12 % headroom (decomposition +0.4298 filter / -0.1910 plant lag =
  +0.2388 A, closure 0.2 mA); neither axis alone latches; the cruise leg pins the clamp exact at a
  settled total (1.2502 A, 35 ms, 0.016 % overshoot). Necessary condition for a share-step OC_FC is
  I_tot > 1.647 A; no registered EMS stimulus exceeds 1.4714 A. Fix round dispatched (bridging
  sub-regions >= 100 ms at both-axes boundaries, cruise step pins, optional joint-transient leg, the
  race statement in the design record + MPC nonlinearities record).
- **Campaign E validated (Opus): 72 of 72 executed runs correct, 0 board defects.** All eight D FAILs
  closed by their fixes acting (estimator still emits the 20.014 V events, now non-load-dump; ftp75c
  chopper 5.24-5.49 J scored; MPC band from the ladder; mppt cruise peak 18, zero frozen 27s). fw v26
  clamp calibrated on the cruise leg (engagement +3.32 ms, duty 1.0000, I_fc 1.2499-1.2502 A, closure
  <= 0.8 mA, 0 switch events). Two-level regen release: handoff windows 80-280 ms -> 18-20 ms (one
  commander period), suppressed on the sdp leg. Frontiers all certified incl. ftp75c 1.0091 / 1.0076
  and ftp75c-mpc 0.9931 / 0.9916. Anchors: scp-inrush bit-exact to 7 digits, five bit-exact, 30 of 43
  within +/-250 ppm (floor ~65 ppm within / ~250 ppm across campaigns). Levers fourth reading
  0.416317 / 0.333298; alpha 1.477 % below the window. New: regen_early_releases frozen at 0 in every
  sidecar (HIGH, tooling); aux ceiling bits inherit through State 99 (window post-grace); steady's h2
  not comparable across a re-flash. Add-ons sent to the running fix round; ems-ftp75c-dp /
  ems-ftp75-mpc bounds solving. E ledger FINAL SUMMARY + HIL_SUMMARY.md written.
- **Campaign-E fix round landed (Opus):** sweep bridged at both both-axes boundaries (velocity first,
  share 1.5 s later - the drive rail lasts up to 1.08 s at region 11, so the brief's 100 ms was
  necessary but not sufficient); walked peaks with the EMA-lag reconstruction 1.3114 A max bridged vs
  1.7223 A unbridged (region 6), test asserts <= 1.35 A and that the unbridged table exceeds 1.40 A;
  cruise pins ceiling_step_overshoot / ceiling_step_settling (new spec kind reach_within_ms referenced
  to the aux rise); joint leg NOT shipped (1.55 A = CEIL + SHARE_MINORITY_I_MIN_A makes the minority
  clip binding, 0 clamp ticks; a 1.65 A design is recorded for its own round); design record section
  8.6 (race arithmetic); MPC nonlinearities hazard item (the stage model does NOT exclude the
  combination - guard queued); A6 regen_early_releases refreshed in finalize_meta(); A7 no code
  change (scan_signals drops pre-grace rows); A8 CANDIDATE_COST 0.0392 -> 0.0360 as the two-campaign
  mean (rule change stated); A9/A10/A12 + re-pins. Suites 2178 / 80 and 2877 / 1. Review dispatched.
- **Incident:** the campaign-E fix-round reviewer was killed twice by API 500s (once mid-run, once on
  resume); its transcript could not be salvaged. A fresh, narrower reviewer was dispatched (stdlib
  suite + the three changed numpy modules only, mutation on the bridge). Close-out documents drafted
  meanwhile: CLAUDE.md rotated (2026-09-02 overnight addendum -> archive range 7; 78 -> 58 KB) with
  the 2026-09-03 addendum appended; WORK_QUEUE.md section 0 rewritten for the morning, section 7b
  opened, Shipped 2026-09-03 added; firmware-versions.md rows 25/26 marked FLASHED with the fw v26
  calibration and step-transient limit.
- **Commit 885b436 (pushed): campaign-E fix round + close-out documents.** Sonnet review SHIP (two
  doc nits, one fixed inline). **Campaign F launched from 885b436** (folder `HIL Results/hil_report_20260903_063659`; log
  scratchpad/campaign_F_20260903.log): the bridged sweep, the cruise step pins, the first live
  ems-mpc-single, regen_early_releases recorded. Budget after F: 3 of 5. Its analysis is left to the
  morning (tool pass + hil-agent-analysis) unless it completes before this session ends.

# MORNING DIGEST — read this first (2026-09-03, ~06:45)

## What you asked for, and where it stands

You said "fw v26 is flashed, begin the overnight campaign(s)". Three campaigns ran (budget 5):

- **Campaign D** `HIL Results/hil_report_20260902_220604` (22:06–23:44, tooling 201de7b from a detached
  worktree): 70 of 70 executed runs correct, zero board defects; eight FAILs = four tooling artefacts
  plus one scenario gap, all classified during the run and fixed in `d941170`.
- **Campaign E** `HIL Results/hil_report_20260903_031220` (03:12–04:53, tooling d941170): 72 of 72
  correct, zero board defects; all eight D FAILs pass for the right reason; the fw v26 clamp calibrated;
  the one FAIL is the clamp's real step-transient limit on a stimulus that stepped two axes at once
  (scenario gap, fixed in `885b436`).
- **Campaign F** `HIL Results/hil_report_20260903_063659` (06:37–08:19, tooling 885b436): 73 of 73
  executed runs correct, zero board defects. The bridged sweep scored all 12 regions (five clamping
  regions at 1.2500 ± 0.0004 A, whole-run peak 1.2978 A); the MPC single-source enumeration executed
  22 battery-only cuts through the guard (deferral 24–45 ms on loaded cuts, firing at 0.44–0.50 A) with
  clean restores — and reads 0.18 % WORSE in eq-H2 than the same MPC without 0/1 (walk said 0.04 %
  better). One FAIL: two region-12 MDAC model-fidelity pins (the governor model's code mapping is
  exact only at share 0.84). Analysis done; ledger + digest in the folder. Budget 3 of 5; STOPPED
  after F (clean; a fourth campaign would add repeat datapoints only).

Commits (all pushed to origin main): `c8b50ff` fw v26 tools mirror; `d941170` post-D fix round;
`5e2e3fd` conventions; `7de3f11` + merge `4887bd3` MPC single-source; `885b436` post-E fix round +
close-out docs. Suites at close: `.venv_hil` 2178 / 80, miniforge 2878 / 1; firmware untouched
(fw v26 3926 / 175 / 4408 stand).

## The night's headline findings (detail: CLAUDE.md addendum 2026-09-03; ledgers in the two folders)

1. **fw v26 works, exactly as designed, and its limit is now a number.** At a settled total the clamp is
   exact (I_fc 1.2500 ± 0.0002 A, duty 1.0000, 35 ms settling, 0 switch events). A commanded share step
   concurrent with a rising total defeats it (the 20 ms EMA under-reads by 25.6 % against a 12 %
   headroom; OC_FC in 29 ms). Necessary condition: I_tot > 1.647 A two-source; no registered EMS
   stimulus exceeds 1.4714 A. No firmware change proposed (your design-intent ruling); the EMS rule is
   queued. `docs/fw26_current_ceiling_governor.md` §8.6.
2. **The loss-map DP bound is validated on the board** (dp-replay −0.17 / +0.06 %); the four charge-free
   FTP-75 strategies are tied within 0.15 %; soc-band is 3.3–3.8 % worse; the compressed-cycle
   frontier is certified (sdp-v4 1.009 = "no more than 2 % worse"; mpc-sto 0.993).
3. **Bleed era confirmed and baselined**: every walk prediction held (−1.7 % / −2.9 % / −8 % classes);
   every anchor re-pinned and reproduced (scp-inrush bit-exact to 7 digits; floor ~65 ppm within a
   campaign, ~250 ppm across).
4. **MPC 0/1 single-source enumeration shipped**: the board executes exact 0/1 through the existing
   packet; the gain is 0.01–0.43 % of equivalent hydrogen (completeness, not performance); the load
   guard turns out to delay, never refuse, above 0.6 A total.
5. **Two data-integrity defects in the tooling**: `regen_early_releases` was frozen at 0 in every
   sidecar ever written; the α-leg matched-DP bounds were solved against the wrong drain (a hand-typed
   mirror — the 2026-09-01 B2 defect again). Both fixed; a read-time witness guards the second class.

## Decisions you may want to review or reverse (all reversible; reversal paths in the log entries)

- **D-1** campaigns from a detached worktree at the committed tooling (procedural).
- **D-2** the `sw_ring` `over_absmax` VERDICT is gated on the 0.5 A load-dump class (the firmware's own
  share-cut guard threshold); the event and `peak_v` are still emitted. Reversal: one constant.
- **D-3** the DP judges feasibility on the COMMANDED FC current (the clamp is credited only for cost and
  dynamics) — and campaign E then measured exactly the step case D-3 excluded.
- **D-4** the regen manager releases on the observed motor current (arm −0.2 A, release −0.1 A = the
  firmware's regenActive exit); the first single-level version chattered and was caught by review.
- `CANDIDATE_COST_MS_NOMINAL` 0.0300 → 0.0392 → 0.0360 (rule changed from max+15 % to the mean).
- The α-leg dp_db records were deleted and re-solved; the campaign-D α rows in `EMS_COMPARISON.md` are
  the corrected rendering.

## Your bench / decision list for today (also WORK_QUEUE.md §0)

1. Read `docs/fw26_current_ceiling_governor.md` §8.6 and decide on the EMS share-step rule.
2. Approve or drop the joint-transient clamp leg (§8.6.5) and the stepped aux-load branch it needs.
3. The orphaned `ems-ftp75-5050` DP table: regenerate or delete.
4. The ftp75c socband reference's zero-harvest charge windows (exit threshold / minimum dwell).
5. The α re-solve (four readings; v4 sits 1.3–1.5 % below the measured window).
6. Bench: calibrate `R_NODE_BLEED_*` (moves the comm-loss re-close and the soc-depletion latch again).
7. Not run overnight: the `docs/HIL_PLANT.md` physics review (run 002) over the bleed, the loss map, the
   regen model and the estimator's physical option.

# RETROSPECTIVE — the 2026-09-02/03 session (feeds .claude/skills/overnight-autonomous-session)

## What worked, with evidence

1. **A campaign from a detached worktree while a tooling round edits the main tree.** Campaign D ran
   from `DC-Balancer-D` at 201de7b with `--out` into the main tree's `HIL Results/`, while the fw v26
   tools-mirror round rewrote ~20 files in `tools/`; the children imported a coherent snapshot and the
   round landed with review and fixes before the campaign ended. The same isolation ran the MPC 0/1
   round in a `.claude/worktrees/` branch during campaign E and merged cleanly afterwards.
2. **Live classification of FAILs during the campaign.** All eight campaign-D FAILs were classified
   (scoring defect / bleed-era artefact / scenario gap) by per-run Opus agents before the suite
   finished, so the post-campaign fix round started within minutes of completion and campaign E
   validated it 4.5 hours after D launched.
3. **Two-lens review after every scoring-semantics change caught what tests could not.** The regen
   manager's single-level release (would have chattered on 3 of 6 measured windows), the MPC seed
   snapping to the opposite rail, the sweep's both-axes step (predicted as a bus-current concern, then
   measured as an OC_FC latch), the `steady` first-run comparability, the frozen sidecar counter — each
   came from a reviewer or a validation agent, not from a green suite.
4. **Rulings with reversal paths let the session move without the operator** (D-1 to D-4), and the
   refinement of D-4 by review shows the ruling-then-review order is right.
5. **Recomputing everything from the raw CSV.** The EMA decomposition of the sweep latch closed to
   0.2 mA; the ftp75c handoff-window collapse was predicted by the fix-round review and measured to
   the commander period.

## What failed, and the correction adopted

1. **A file a fix round touched was left out of the commit** (`hil-conventions.md` in `d941170`),
   discovered only when the next merge refused. Correction: stage from `git status` after every round,
   never from the implementer's list; verify with `git status --short` that only operator files remain.
2. **A stray uncommitted edit of unknown provenance** (duplicate `--eta-chg` argparse registrations)
   broke a CLI that no test imports through `main()`. Correction: smoke the CLIs of every module a round
   touched (`--help`) before committing; recorded in memory.
3. **Inline python with backticks inside a double-quoted bash string** was mangled by command
   substitution and half-applied a two-file edit. Correction: write scripts to the scratchpad with the
   Write tool and run them by path (the heredoc lesson from the previous session, now extended to
   `python -c`).
4. **Opus API 500s killed a reviewer twice** with no salvageable transcript. Correction: a narrower
   brief on a different model, and the orchestrator running the suites itself in parallel so the commit
   did not wait on the reviewer's test run.
5. **A walk-derived scenario stepped two axes at once** where the firmware's own profiles interpolate,
   and no walk had the EMA lag to see it. Correction: every stepped table gets a shape test (one axis
   per boundary) and an EMA-lag reconstruction bound; recorded in the conventions.
6. **A sidecar field written before the run loop** read 0 in every campaign since it existed.
   Correction: any counter the run loop updates must be refreshed in `finalize_meta()`; the validation
   brief now asks for the sidecar value against the trace.
7. **After a State-99 latch, ten PASSing checks were non-evidence** (frozen aux bit and MDAC mirrors).
   Correction: the analysis conventions carry the trap; aux checks are windowed post-grace.

## Economics (for future scaling judgment)

About 20 subagents (13 Opus, 1 Sonnet, plus review-spawned sub-agents), 0 decision pairs (every
judgment call had a measurement behind it), 3 campaigns totalling ~5 h of board time, 5 fix rounds,
7 commits. Board time was the bottleneck again; the two wall-clock wins were the worktree isolation
(a tooling round per campaign) and live per-run classification (the fix round was ready when the
campaign ended). The one loss was ~45 minutes to the API outage on the last review.
- **Campaign F done: hil_report_20260903_063659 - 73/74 (drive SKIP), wall 1:41:35.** The bridged
  sweep SURVIVED fault-free (faults none; all five clamping regions at the ceiling; regions 6-12
  scored for the first time) and fails only two region-12 MODEL-FIDELITY MDAC pins by ~1 % of the
  12-bit code (5378 vs <= 5364; 5259 vs >= 5269) - a first-execution re-pin, not a defect.
  fw26-clamp-cruise PASS incl. the two new step pins. **ems-mpc-single PASS on its first execution:
  h2 0.004896 g inside the walk band [0.003577, 0.005962] (walk 0.004770), the single-source command
  was issued at least once (informational marker true), faults none.** All six frontiers PASS
  (cycle61 0.9638 / 1.0018; ftp75 0.9650 / 0.9990; cycle61-mpc 0.9658 / 1.0038; ftp75-mpc 0.9643 /
  0.9982; ftp75c 1.0091 / 1.0077; ftp75c-mpc 0.9928 / 0.9914). Tool pass running; one consolidated
  Opus agent follows (sweep regions, mpc-single first execution, repeatability vs E,
  regen_early_releases). Budget: 3 of 5 used; stopping after F (clean, and a fourth campaign would
  add repeat datapoints only).
- **Campaign F analysed (Opus): 73/73 correct, 0 board defects; ledger FINAL SUMMARY + HIL_SUMMARY.md
  written; EMS commentary written; ems-mpc-single matched-DP solved (+0.17 %). Findings queued in
  WORK_QUEUE section 7b: F1 MED governor_model MDAC mapping accurate only at share 0.84 (0 % at 0.84,
  +3.1 % at 0.50, +10.4 % at 0.20; delivered currents match to 0.07 %); F2 MED the single-source walk
  does not model the 24-45 ms cut deferral (+0.22 pp eq-H2 divergence); F3 MED the 68 s bridge clears
  by margin (total still climbing at the share step); F4 LOW the settling metric is cadence-phased;
  F5-F10 LOW. **Stop decision: three campaigns of five; F was clean and every open item is a tooling
  re-derivation, not a board question.** Final commit follows.

---

# SESSION 2026-09-03/04 (fw v27 rev 2 on the board; campaign G is the fw v27 + I_AUX_A 0.09 A era baseline)

**Mandate (operator, 2026-09-03 evening, verbatim):** "fw v27 is flashed, begin the overnight campaign".
Earlier the same evening: "Let me know when fw v27 is flashed. I'd like to flash it so you can begin a
campaign on fw v27 overnight." The three protocol questions (budget, judgment calls, constraints) were
asked and not answered before the flash; the protocol below is ASSUMED from the standing rulings and is
stated so it can be checked in the morning.

**Start commit:** `22e8cc8` (fw v27 rev 2 = `153562f`, flashed by the operator; the I_AUX_A era = `95c6512`).
**Assumed protocol:** campaign budget up to 5, stop early when a campaign is clean and the next would only
repeat datapoints (the 2026-09-01 precedent); decision pairs (Fable + Opus, identical prompts, orchestrator
adjudicates, every ruling with a reversal path); fix rounds between campaigns on tools only, never firmware,
never a flash; `PSCAD/`, `references/`, `USER_NOTES.md` untouched; the two `.ino` flag lines never committed;
`tools/*.py` edit-frozen during a live campaign (campaigns run from a DETACHED WORKTREE at the committed
tooling, `--out` into the main tree's `HIL Results/`); no tree-wide git operations by any subagent; console
prints ASCII. Bench is NOT available (no hardware tests; every bench item stays queued).

**Sequencing decision D-1 (2026-09-03 evening):** campaign G launches only after the fw v27 rev 2 tools
mirror (WORK_QUEUE 0d item 7, in progress at session start) is reviewed and committed, so the suite scores
against fw v27 walks (battery-only start, gate 0.30 A, scheduled k_d, clamp reachability 1.4706 A) rather
than fw v26 ones. Reversal: none needed; a campaign on stale expectations would have been re-scored anyway.

**What campaign G is:** the first execution of fw v27 rev 2 and of the I_AUX_A 0.09 A plant, i.e. a new
baseline for every anchor with open-loop time or an idle segment. Read first: the joint leg's 1.36 A bound
(a miss latches OC_FC), the battery-only-start witnesses on every leg, the share-step guard's zero-refusal
witness, `mpc_share_pred_err`, the sdp-v6 legs, the AUX-ERA and FW27-ERA provisional blocks.

**Decision D-2 (2026-09-03 evening, before campaign G): the `fw26-clamp-joint` step is re-derived to
1.57 A of total (preload step 1.56 -> 1.48 A) instead of the operator-ruled 1.65 A.** Evidence: at
`SHARE_MINORITY_I_MIN_A` 0.15 A the structural bound of the 1.65 A step is min(0.85*1.65, 1.65-0.15) =
1.4025 A, above `LIMIT_I_FC_MAX` 1.40 A (walked peak 1.3644 A simultaneous / 1.3860 A load-skewed against
a 1.36 A acceptance bound; the plant's zero-lag re-split is an upper bound only for a lagging converter);
a latch costs the chained legs (campaign E: 13 consequential FAILs, 499 frozen ticks). The 1.65 A figure
was the design rule "0.10 A above the clamp's reachability threshold" evaluated at I_min 0.30 A
(threshold 1.55 A); the same rule at I_min 0.15 A (threshold 1.4706 A) gives 1.57 A, whose bound is
min(0.85*1.57, 1.42) = 1.3345 A. Skipping the leg was the alternative (rejected: a constant restores a
real leg). Reversal: `FW26_CLAMP_JOINT_STEP_PRELOAD_A` 1.48 -> 1.56 and re-walk, one commit. Also from
the same review: the MPC surrogate never armed the battery-only start (its shadow governor asserted FC on
the bus through the pre-gate window) - fixed before the campaign and the six MPC legs re-walked.

- **Campaign G launched (23:37) from a detached worktree `DC-Balancer-G` at `1e0abd4`** (fw v27 rev 2 `153562f`
  flashed by the operator; I_AUX_A 0.09 A era `95c6512`; the tools mirror `1e0abd4`). Default plan (75 runs incl.
  the re-derived `fw26-clamp-joint` at 1.57 A). Log `scratchpad/campaign_G_<ts>.log`; report folder named in
  the log's first lines. Analysis: the tool pass first after `partial: false`, then LIVE dispatch per the
  hil-agent-analysis skill; first-campaign checks are phase-free where possible; every FW27-ERA / AUX-ERA
  number is provisional and this campaign pins it.
- **Campaign G, first two FAILs classified live (both OC_FC-related, neither a board defect):**
  `comm-loss` = SIM ARTEFACT (the RT1987 soft-start model's ramp rates are identical only at v_ss_start = 0;
  the aux-era floor leaves the bus at 0.4366 V at the warm re-close, the two switches ramp 19.8 V/s apart and
  1.79 A circulates through 21 mOhm; the board's OC_FC latch is correct; sim fix queued: one-sided SOFT stamp +
  HWM scoping); `charge-cruise` = FALSE FAIL (the required OC_FC's teardown cut scored as a share-path hazard
  because the carried-in 0x8011 from comm-loss shadowed the check's first-own-fault anchor; fail-open, so every
  PASS on that check is trustworthy; suite fix queued). The aux era explains 98.4 % of charge-cruise's +24.7 ms
  latch shift. fw v27's battery-only start measured: FC cut at State-2 entry (0.0576 A, admitted), re-entry
  2.99 ms after the EMA crossed 0.30 A, one rise. Ledger: HIL Results/hil_report_20260903_233736/HIL_FINDINGS.md.
- **Decision D-3 (incident + correction): the ten FTP-75 / ftp75c legs and the three alpha legs were SKIPPED in
  campaign G** - they are opt-in behind `--with-ftp75`, `--with-ftp75c` and `--with-alpha` (the D/E/F launches
  carried the first two; tonight's launch script did not). Correction: a supplementary pass **G2** runs the ten
  long-cycle legs immediately after G finalizes, from the same detached worktree at `1e0abd4`, with
  `--with-ftp75 --with-ftp75c --only 'ems-ftp75*'` into a sibling report folder; the alpha legs stay off
  (their live-picks sweep is stale until the re-run at the measured billing). G + G2 count as ONE campaign
  against the budget. Reversal: none needed. Recorded in the launch script for the next session.
- **Campaign G, FAILs 3 and 4 classified (both SCORING DEFECTS of the aux era, board clean):** `ems-sdp` - the
  0.060 A load removal moved the drain plateau from demand bin 22 to 21 (21.78 W, 0.99 % under the edge), where
  both v4 and v6 tables ask 1.00 and the firmware clamps to 0.85; fw v27 measured: delivered share exactly
  0.8500 (the 0.15 A floor released the clip that held F at 0.796); restoring the bin needs a ruling on the
  stimulus knob (drive-cycle preload rule vs the shared drain constant). `ems-y-b30-v1` - the 1.02 A stimulus
  guard is a stale literal; R6 peak 0.9941 = F 1.0542 - 0.060; fix Y_AUX_LOAD_A +0.06 (the clamp-leg precedent).
  Anchors confirmed: scp-inrush 6.354320 A (-0.094 %), bring-up P0 0.1512 A = pin, handoff-sag designed cut
  -8 % (shorter FC settling after the battery-only re-entry - new fw v27 consequence), soc-depletion latch
  +12.665 s. TARGET_FW_VERSION 26 -> 27 queued.
- **Campaign G, `ems-sdp-cross` = the first BOARD-REAL fw v27 consequence (correctly scored vs stale fw v26
  pins):** the low cruise's 0.2817 A two-source total sits between the new exit (0.25 A) and entry (0.30 A)
  gates, so the loop stays closed below its own entry threshold and the empty minority band pins the delivered
  split at exactly 0.5000 (0.14 A per channel, under the 0.15 A floor) for 17 s spans; pack drain halves and
  the SDP charge cycle stretches 17.1 -> 25.2 s (5 windows vs 9). No hazard. **Operator design item:** a
  sustained forced-50/50 regime for any leg whose total lands in 0.25-0.30 A (the crossover argument now
  covers a region, not an instant; bench never covered 0.14 A/channel). Re-pins queued, not widened.
- **Campaign G, FAILs 5-9 classified:** `ems-sdp-braking` = ERA RE-PIN (the -0.93 W aux shift admitted three
  cruise-guard drops one stage earlier; 4 windows intact; F's 9 sat 4 mW inside the 6.000 W admission edge);
  `ems-mpc` / `ems-mpc-det` (/-cross) = SIM-MODEL finding: the MPC delivery table has no branch for the
  firmware-initiated battery-only start, so it predicts ~0.55 of delivered share while FC is off the bus for
  2.7 s (single-source leg = positive control, err 0.0001); h2 within 0.3 % of the fw v27 walk; `cycle61-mpc`
  UNVERIFIED this campaign. Fix queue so far (all tools, none applied during the campaign): share_cut anchor
  union; Y_AUX_LOAD_A +0.06; sdp plateau-bin restoration (RULING: knob); sdpx re-pins (23000 / (3, 7));
  sdpb band (10, 14) + sustained-window count; delivery_table battery-only branch; RT1987 SOFT one-sided stamp
  + HWM scoping; TARGET_FW_VERSION 27; launch script `--with-ftp75 --with-ftp75c`.
- **Campaign G, second BOARD-REAL fw v27 consequence (found under `mppt-tracking`, a scoring-defect FAIL):**
  inside a single-source FC-charge window the scheduled k_d saturates (I_tot ~0.16 A -> k_d 0.906 ohm), the FC
  MDAC sits at full scale 4095 and the single-source droop triples (1.951 vs 0.648 ohm measured), so the
  charge-window bus sags ~3x deeper per amp of charger draw (15.58 -> 15.14 V at 0.34 A). The share loop is
  frozen there, so the schedule protects nothing and only costs bus voltage. **Operator design item (fw v28
  candidate): hold k_d at K_DROOP while FC_CHARGE is open / a channel is cut.** Prime suspect for
  `charge-to-full`'s UV_BUS latch (analysis running). mppt window re-derivation queued (scoring).
- **Campaign G, `charge-to-full` = a BOARD-REAL fw v27 SEQUENCING DEFECT (the night's most important finding):**
  at standstill the battery-only arm never releases (0.09 A idle < the 0.30 A gate), so the FC-charge window
  opens with FC cut; assertFcChargeEnable() re-closes FC_BUS and drops BT_BUS in the same tick, the RT1987 8 ms
  turn-on delay leaves the bus source-less for 8.8 ms, V_bus collapses to 4.94 V (pure C_VBUS discharge at
  2.58 V/ms) and the UV_BUS dwell reaches 19.07 ms against the 20 ms latch - 0.93 ms from State 99; the 5 V
  aux floor is what stopped it. fw v26 (campaign F) on the same stimulus: a 37 mV step. No damage path (boosts
  stay enabled; MOT_PWR reverse-blocks by design); on hardware the dwell could land either side of 20 ms.
  **Operator item, firmware (fw v27 rev 3 / v28; not flashed tonight): make-before-break in
  assertFcChargeEnable() using the existing survivor blanking; also consider the arm's release rule at
  standstill.** Scoring defects riding on it: survives_to_stimulus's false "latched" text, and the share-cut
  teardown anchor keyed on a non-latching transient (must key on the first LATCH). G2's socband legs open
  charge windows from sub-0.30 A totals: UV_BUS indications expected there; proceeding (no destructive path).
- **Campaign G, `fw26-clamp-joint` first execution = a calibration reading:** peak I_fc 1.3243 A vs the 1.3241 A
  bound (one sample), 5.41 % under LIMIT_I_FC_MAX, 0.79 % under the structural bound; settled 1.24997 A, duty
  1.0000, engagement one tick from prediction. The walk's 0.42 % miss is a NAMED mechanism: the share PI
  regulates an EMA-filtered measured share, so the reference overshoots the clamped rail by 3 % of r for ~12 ms
  (+0.039 A) - a second filter absent from the walk and the campaign-E race arithmetic; at 1.57 A it consumes
  half the ceiling's 0.15 A margin. Re-pin queued (1.3243 / 1.3296; 0.37 % left to the structural bound). The
  sweep passed all 12 regions at I_min 0.15 (peak 1.3295 A); cruise 1.2502 A (third campaign).
- **Campaign G COMPLETE (00:31): 75 planned, 75 executed (drive + 3 alpha + 10 long-cycle legs SKIPPED by
  suite policy = 14 vacuous PASSes), suite tally 63 PASS / 12 FAIL. Corrected: 61 executed runs, every FAIL
  classified live, ZERO board defects, 2 board-real fw v27 consequences (the forced-0.5000 regime between the
  0.25 and 0.30 A gates on ems-sdp-cross; the k_d schedule saturating in single-source charge windows), 1
  board-real fw v27 SEQUENCING DEFECT (charge-to-full: break-before-make at the charge-window entry from the
  never-released battery-only cut, 0.93 ms from a UV_BUS latch), 1 sim artefact (comm-loss soft-start
  degeneracy), 6 aux/fw27-era scoring defects or stale pins (charge-cruise, ems-sdp, ems-y-b30-v1,
  ems-sdp-braking, mppt-tracking, the sdpx pins), 1 MPC surrogate defect (no battery-only branch; 3 legs), 1
  calibration reading (joint 1.3243 vs 1.3241 A). Replay half 26/26 PASS - adversarial audit dispatched.
  **G2 launched (00:31)**: the ten long-cycle legs (`--with-ftp75 --with-ftp75c --only 'ems-ftp75*'`) from the
  same worktree; expect UV_BUS indications on the socband legs (the charge-to-full mechanism). Tool pass on G
  deferred until G2 finishes (host load during a live campaign).
- **Campaign G replay audit: 27/27 PASS confirmed real** (138 rows / 128 substantive / 10 non-evidence, the
  same census as D-F; injection fidelity at the print floor on 25/27; chain 26/27 exact + the ML0217 INIT_FAIL
  exception at 300.99 ms). The finding is coverage, not scoring: fw v27 is plainly visible on the replays on
  three axes no replay check reads - every command-driven entry starts battery-only (SY0001 stays battery-only
  for its whole run: injected total 0.100 A < the gate; the release totals 0.2549-0.3288 A calibrate the 0.30 A
  gate), FC MDAC codes saturate at 4095 below the 0.906 A crossover (0 ticks in F, up to 32 865 in G), and the
  share_cut_census rose 5.3x (786 vs 149; the halved entry gate puts these injected totals inside the closed
  loop). Fix queue R1-R6 (topology observable HIGH; census re-pin; ratio tagging at 4095; windows end at the
  latch; TARGET_FW_VERSION; skip_preamble scoring).
- **G2 `ems-ftp75-sdp`: fw v27 consequence #4 - SHARE-CUT CHATTER.** With the floor halved to 0.15 A it now
  equals SHARE_HANDOFF_MIN_A, so a channel commanded at the floor reads DARK and the load guard cut/restore
  cycles it: 58 en_low FC_BUS cuts over 205-295 s of high cruise (max i_cut 0.21 A, no hazard), each ~20 ms
  dark gap putting the whole cruise total on the battery (peak 0.9211 A vs the 0.9 A pin). The fw v27 ledger
  row had flagged the coincidence; this is the measurement. **Operator design item: re-derive
  SHARE_HANDOFF_MIN_A relative to the floor (fw v27 rev 3 / v28).** Also measured: the battery-only re-entry's
  turn-on overshoot on inherited MDAC codes (0.2355 A for ~12 ms; the design note's M3 watch item, benign).
- **G2 ftp75c family = the sequencing defect AT SCALE:** the compressed cycle never reaches the 0.30 A release
  gate (max 0.278 A), so the whole cycle runs battery-only (h2 -99.2 % vs F; the pack carries everything) and
  the two regen early releases hand off break-before-make (UV dwell 17.9 ms vs 20; 1.18 A FC bus-recharge
  inrush). Regen harvest itself is unchanged (19.24 s, 0.7365 C, chopper 5.47 J). All five ftp75c legs FAIL the
  same triple; the ftp75 (uncompressed) half is clean because it crosses the gate. On hardware the bus keeps
  falling below the sim's 5 V floor: the VESC's brown-out behaviour is the open question (the Teensy is on the
  battery regulator). **Operator: fw v27's battery-only start + suppressed-not-disarmed arm needs the F1 fix
  (preferred: clear the arm one commander period before FC_CHARGE opens) before the next flash; the ftp75c
  frontier is UNVERIFIED this campaign by construction.**
- **G2 COMPLETE (01:17): 10/10 executed, suite 3 PASS / 7 FAIL.** Corrected: the three FTP-75 charge-free/soc
  legs clean (5050 +0.05 %, socband -0.25 %, dp within band vs walk); ems-ftp75-mpc = the MPC battery-only-branch
  defect; ems-ftp75-sdp = two fw v27 consequences vs stale pins (re-entry transient, share-cut chatter); all
  five ftp75c legs = the sequencing defect at scale (board-real; the compressed cycle never releases the arm).
  Zero board defects OUTSIDE fw v27's own new mechanisms. Tool pass running on G and G2; fix round (tools) in
  progress on the main tree.
- **Post-G fix round landed (01:29, tools only, under review):** 16 items - teardown anchor on latches only
  (union of the whole-run and post-grace latch maps; charge-cruise re-scores PASS), RT1987 one-sided SOFT stamp
  + HWM scoping (cold pins byte-identical; the 0.44 V warm re-close falls 34.3 -> 3.75 A - STILL enough to
  latch OC_FC on comm-loss: the artefact is reduced, not closed; the constant-slew ramp is its own A/B round -
  **expect comm-loss to FAIL again on campaign H, pre-classified**), Y_AUX_LOAD_A 0.91, ems-sdp provisional
  tags (bound untouched, ruling open), sdpx re-pins, sdpb (10, 14), the MPC battery-only branch (stage-0
  prediction 0.50 -> 0.00, no plan sha or h2 moved; the interim mask does not close the ems-mpc FAILs - the
  error persists ~1.3 s past the release on the stale committed plan: **expect ems-mpc / -det to FAIL again on H
  with a smaller peak**; ems-mpc-cross is the forced-0.5 regime, unmodelled), TARGET_FW_VERSION 27, docstring
  flags, mppt window (28.4, 37.0), survives_to from the latch map, replay topology census (report-only) +
  ratio tagging + latch-ended windows + skip_preamble scoring, sdpftp premise + 150 ms turn-on hold, bt_peak
  1.00, ftp75c rationale (bound held, FAILing by design), walk-era notes. Not done: the fw26-clamp-joint
  re-pin (1.3243 / 1.3296) - queued for the next round.
- **Decision D-4 (02:26): campaign H launched** from a detached worktree `DC-Balancer-H` at `c708d71` (the post-G
  fix round, reviewed twice), full plan WITH `--with-ftp75 --with-ftp75c` (~100 min), same fw v27 rev 2 on the
  board. Purpose: validate the tools round on the board (the re-pins, the teardown anchor, the MPC battery-only
  branch + BT-only release preview, the mppt window, the replay census/windows) - NOT to re-measure the firmware
  defect. Pre-classified expected FAILs: comm-loss (soft-start artefact reduced 34 -> 3.75 A, still latches
  OC_FC), ems-mpc / -det / ems-ftp75-mpc (prediction error persists ~1.3 s past the release on the stale plan;
  peak should be smaller than 0.55), ems-sdp (bin-21 plateau, ruling open), charge-to-full + the five ftp75c
  legs (the firmware defect: fault_allow_only only; survives_to now PASSes), ems-mpc-cross (forced-0.5 regime).
  Budget: G+G2 = 1, H = 2 of 5. Stop after H unless it exposes a tooling defect worth one more validation.

# MORNING DIGEST (2026-09-04, written 02:27; campaign H still running - its result is appended below when it lands)

**Asked:** "fw v27 is flashed, begin the overnight campaign". **Delivered:** campaign G + its supplementary pass
G2 (one campaign against the budget), a two-round tools fix (reviewed twice), the tool pass, ledgers, FINAL
SUMMARY and HIL_SUMMARY in both folders, a CLAUDE.md addendum (2026-09-04) and campaign H (validation of the
tools round) launched at 02:26. **No firmware change, no flash.** Commits: `e85d570`, `ea99b7f`, `093227f`,
`c708d71` (all pushed).

## Headline findings (every number in a ledger)
1. **fw v27 rev 2 has a sequencing defect you must fix before the next flash** (charge-to-full; the five ftp75c
   legs): the battery-only arm is suppressed, not disarmed, when an FC-charge window opens; from a still-cut
   state the firmware re-closes FC_BUS and drops BT_BUS/REGEN in the same tick, the RT1987 8 ms turn-on delay
   leaves the bus source-less, and the UV_BUS dwell reaches 19.07 / 17.9 ms against the 20 ms latch. The arm
   never releases on any cycle under the 0.30 A gate (standstill; the compressed cycle at max 0.278 A), so those
   runs are battery-only end to end. WORK_QUEUE 0d F1 (preferred fix: clear the arm one commander period before
   FC_CHARGE opens) and F2 (the release rule at low totals). Hardware question: the VESC below 5 V.
2. **Three more fw v27 design consequences** (F3-F5): the forced-0.5000 split for totals in 0.25-0.30 A; the k_d
   schedule saturating in single-source charge windows (bus sag x3); share-cut chatter because the 0.15 A floor
   equals SHARE_HANDOFF_MIN_A (58-61 cuts / 90 s, safe).
3. **What fw v27 got right on the board:** the battery-only start on every leg that reaches Run; the clamp
   calibration (cruise 1.2502 A, sweep 12/12 at I_min 0.15, the joint leg 1.3243 A vs a 1.3241 A bound with a
   named walk gap: the share-loop feedback EMA overshoot, F6); the anchors (scp-inrush -0.094 %, bring-up P0 =
   pin, soc-depletion +12.7 s, charge-cruise +24.7 ms explained by the aux era).
4. **Tooling:** comm-loss was a sim artefact (RT1987 soft-start degeneracy at v_ss_start = 0; reduced, not
   closed - the constant-slew ramp is an A/B round for you); the MPC delivery table had no battery-only branch
   (added); six aux/fw27-era scoring items fixed or re-pinned from measurement; the replay half 27/27 real with
   three fw v27 axes now reported. The long-cycle legs are opt-in flags my first launch omitted (D-3).

## Decisions you may want to reverse (all one-commit)
- D-2 joint-leg step 1.65 -> 1.57 A (the 1.65 A step's bound exceeded LIMIT_I_FC_MAX at I_min 0.15).
- D-3 G2 as a supplementary pass; D-4 campaign H on the tools round.
- The RT1987 one-sided SOFT stamp (cold pins byte-identical; provisional 3.7476 A pin on the warm re-close).
- The replay windows ending at the first latch with floors re-pinned (ML0169 0.33 / ML0165 0.43 / ML0203 0.45).

## Rulings waiting on you (WORK_QUEUE 0c/0d)
F1-F7 (firmware spec seed); the ems-sdp stimulus knob (bin-21 plateau); the RT1987 constant-slew ramp A/B;
the MPC residual past the release; ASYM_SIMPLE_I_MIN_A at the 0.09 A idle; `--droop measured` scaling.

## Bench list (no access tonight; unchanged)
Two-axis dropout sweep at controlled slew; the pack repeat of WP0073/WP0100; the AD5443/OPA197 DMM measurement
(design 0.1000 / 0.0500 / 0.2510 V at 1 A, g 0.5); the dark-node decay capture; the tau_r step; a standstill
capture with the VESC powered (I_AUX_A); the VESC's behaviour below 5 V on the bus.

# RETROSPECTIVE - the 2026-09-03/04 session (feeds .claude/skills/overnight-autonomous-session)

## What worked, with evidence
- **Waiting for the tools mirror before launching (D-1).** Every campaign-G FAIL was scored against a fw v27
  walk, so the twelve FAILs decomposed cleanly into one firmware defect, three design consequences, one sim
  artefact, six era pins and one surrogate gap; a launch on fw v26 walks would have produced ~30 FAILs with no
  attribution.
- **Opus on every first-of-kind FAIL, immediately.** The charge-to-full agent found the sequencing defect
  (break-before-make, 0.93 ms from a latch) on the first pass; the comm-loss agent found the soft-start
  degeneracy by the p_fc_w = -p_bal_w identity; the mppt agent found the k_d saturation as an ADJACENT finding
  that then explained charge-to-full's suspect and G2's whole ftp75c family before those runs finished.
- **Pre-classification carried across passes.** G2's seven FAILs were named before the first long-cycle leg
  finalized (the sequencing defect at scale; the MPC branch), so G2 needed two agents, not ten.
- **The right-reason standard on PASSes** caught `signal_joint_clamp_settling` passing on an up-crossing and
  the 14 vacuous SKIP PASSes in the suite tally.
- **Two-review discipline on the fix round** (review, then a fix-of-fixes review) caught the BT-only release
  preview gap that would have produced a NEW unmasked FAIL class on campaign H.

## What failed, and the correction adopted
1. **The long-cycle legs are opt-in flags and the launch script omitted them** (13 vacuous PASSes; a
   supplementary pass cost 45 min). Correction: the flags are in the launch script and the suite's module
   docstring; the plan `--list` footer is the check ("[IN THIS PLAN]").
2. **Untracked inline watchers** were started twice (`nohup ... &`, `& disown`) against the standing rule; one
   was killed by pattern, the other by pid. Correction: only `run_in_background` watchers; never `&`.
3. **A `cat > file` with no heredoc hung a Bash call to its timeout** (an unset variable made the redirect
   target a bare path). Correction: scripts via the Write tool, run by path with `</dev/null`.
4. **A carried-in OC_FC shadowed a scoring anchor** (charge-cruise): the first-sighting map filled from the
   predecessor's latch. Correction shipped (latch-only anchors); rule: any anchor keyed on "first fault" must
   exclude the carried-in window explicitly.
5. **An era round re-derived the MPC's demand bin but not the SDP's** (ems-sdp's plateau moved to bin 21
   unnoticed because h2 is blind to the raw request under the clamp). Rule: an era re-pin must enumerate every
   quantised axis (bins, gates, thresholds) each strategy reads, not only the h2 anchors.
6. **The RT1987 fix reduced the artefact 9x but did not close it**; the report said so honestly. Rule: a
   sim fix is "closed" only when the re-executed scenario passes, never on the model's own before/after.
7. **A stimulus designed at one floor (1.65 A at I_min 0.30) was re-used at another** until the mirror review
   caught the bound exceeding the fault limit. Rule: every stimulus expressed as a designed total is re-derived
   at each governor-constant change, with the structural bound stated.

## Economics
Two campaign passes (G 0:53, G2 0:46) + H (~1:40, running); ~22 subagents (Opus analyses x12, reviews x4,
implementers x4, Sonnet x3); five commits; zero destructive actions; the operator's morning list is one
firmware ruling (F1) with six design consequences behind it.
- **Campaign H, NEW FACT ON THE DEFECT: two ftp75c legs LATCHED UV_BUS (State 99 mid-cycle)** - ems-ftp75c-socband
  and -sdp (G2 had bare bits only, 17.9 ms dwell vs the 20 ms latch); -5050 and -dp stayed bare. The margin
  is real and lands on either side run to run, as the G2 analysis predicted. No damage path; the runs ended in
  State 99 with the downstream checks (regen duty, charged-at-all) post-latch non-evidence. Sharpens F1's
  priority: on hardware a mid-cycle State-99 latch from a regen handoff is now a measured outcome, not a
  margin argument.
- **Campaign H COMPLETE (04:05): 75/75 executed (with the long-cycle legs), suite 63 PASS / 12 FAIL - the twelve
  FAILs are EXACTLY the pre-classified set** (comm-loss artefact; ems-sdp bin-21 ruling; ems-mpc / -det /
  ems-ftp75-mpc / -cross MPC residuals; charge-to-full + the five ftp75c legs = the firmware defect, two of
  them LATCHED this time). Every leg the tools round re-pinned or fixed PASSED on the board: charge-cruise
  (anchor), ems-y-b30-v1 (0.91 A load), ems-sdp-cross, ems-sdp-braking, mppt-tracking, ems-ftp75-sdp (both
  checks), the survives_to rendering on six legs, all three fw26 clamp legs, all 27 replays. Stop after H
  (budget 2 of 5): the marginal campaign would only repeat datapoints; every open item is a firmware ruling or
  a tooling round that needs one. Tool pass running; a consolidated classification pass follows.

## Campaign H result (appended 04:27) - the digest's last line

`hil_report_20260904_022637`: 75/75 executed, 63 PASS / 12 FAIL, **the twelve = the pre-classified set, every
validation held** (charge-cruise anchor "own first latch 8.899453 s"; ems-y-b30-v1 R6 1.0542 A = F; sdpx 32 901
ticks / 5 edges; sdpb 13 edges; mppt range 12.0; ems-ftp75-sdp masked peak 0.1527 A, en_low census 62; clamp
cruise 1.2502 A, sweep 1.3284 A, joint PASS at 1.2699 A; replays 27/27 with the topology census reading
SY0001 100 % battery-only and ML0169's window at 67.8 %). Repeatability G -> H: scp-inrush 6.354319729617211 A
bit-identical, soc-depletion +3.3 ppm, fifteen h2 totals at print precision, ems-mpc -136 ppm. **New on H:**
(1) the firmware defect LATCHED (State 99) on two legs - ems-ftp75c-sdp 20.12 ms and ems-ftp75c-socband
20.22 ms, the latter through a THIRD trigger, a charge-window handoff at 107.878 s (0x26 -> 0x35), not a regen
edge; the other four handoff dwells 16.9-18.2 ms; charge-to-full 18.20 ms (G 19.07). (2) The joint leg's
transient peak moved 1.3243 -> 1.2699 A (-4.11 %) with the settled point, duty and MDAC codes identical - the
1.3296 A bound rests on the higher of two readings and needs a third. (3) comm-loss re-close 1.6622 A (G
1.7898; the sim fix predicted 3.75 A - the model over-predicted its own residual 2.26x), still latching.
(4) The MPC prediction residual relocated onto the FC_BUS rise tick (0.5515 at 5.7085 s; 708 of 53 000 ticks
masked) - the mask is correct and does not close the check; the surrogate needs the release stage itself.
(5) `ftp75` is the first frontier tuple to VERIFY in the fw v27 era (0.9703 vs reference, 1.0011 vs bound),
because the sdpftp re-pins let the candidate pass; hydrogen unchanged from G2. Budget: 2 of 5 used; stopped.

# SESSION 2026-09-08/09 - the first fw v28 campaigns (source selector, F1, I_min 0.125 A)

Start commit `60abb34` (tooling `07add95` + queue tick). Board: fw v28 rev 6 `f0d82e4` FLASHED by the
operator this evening; reachable at 192.168.1.50 (<1 ms).

## Mandate (verbatim)
"fw v28 rev 6 is flashed. Propose a schedule for the overnight campaign and justify each item" ->
schedule proposed (below) -> "Approved, begin the overnight campaign".

## Approved schedule
0. Pre-launch gate: item 21 landed (`07add95`), suites serial at baseline, detached worktree, board check.
1. Campaign I: full plan + `--with-ftp75 --with-ftp75c --with-alpha`, first fw v28 readings. Load-bearing
   legs: ems-ftp75c-sdp / -socband (F1 - H latched 20.12 / 20.22 ms; pass = no latch), the standstill
   charge legs (FC-selected never-closed selector; S2 raw escape), ems-sdp-cross (sliver hold vs G's
   0.5000 pin), ems-ftp75-sdp (G's 58 en_low cuts should vanish at 0.10 / 0.12 A), fw26-clamp-joint
   third reading, sweep at the 0.755 A crossover, four MPC legs (mpc-sto Gate-1 FAILs pre-classified),
   three alpha legs (rebound picks, provisional bands), ems-sdp = clamp witness, comm-loss = sim artefact
   (pre-classified), mppt pins calibrate here. `drive` vacuous SKIP; encoder revs 2-4 untestable under
   HIL_SIM (bench item). Analysis LIVE, Opus on fw v28 legs, adversarial replay audit.
2. Tools-only fix round (nothing flashed; firmware findings -> morning design items); then the 75
   matched-DP re-solves SEQUENCED before campaign II.
3. Campaign II: validates the fix round; second readings on every new pin; joint leg fourth sample.
4. Campaign III conditional (II not clean, or a first-of-kind reading needing a third datapoint).
   Budget 5; plan 2 + conditional 1.
Standing: no flash, no PSCAD, no wire change, no tree-wide git by subagents, tools/ edit-frozen
during a live campaign, ASCII prints, decision pairs for judgment calls with reversal paths.

## Decisions (with reversal paths)
- **D-1 Campaign I runs from a detached worktree `DC-Balancer-I` at `60abb34`**, `--out` into the
  main tree's `HIL Results/` (the D-1 pattern). Reversal: `git worktree remove` after the campaign.
- **Campaign I launched 20:08:36** from `DC-Balancer-I` at `60abb34`, `--with-ftp75 --with-ftp75c --with-alpha`,
  report `HIL Results/hil_report_20260908_200836`, log `scratchpad/campaign_I_20260908_200836.log`.
  tools/ edit-frozen. Analysis LIVE (hil-agent-analysis), ledger in the report folder.
- **Campaign I interim (25 of 75 finalized, ~21:40):** 22 analyzed, zero board defects. fw v28 measured: the
  0.25 A gate releases at 0.2511-0.2888 A on ramps (fw v27 0.2549-0.3386); every h2 move vs H on the regression
  legs is the earlier release (+0.1 to +1.3 %, within 0.11 pp of the walk where the walk exists); the k_d
  single-source hold reads codes 4067 / 717 in every charge window (fw v27 railed 4095); FOUR charge-window
  openings (charge-cruise, soc-band, alpha-charge x2) all make-before-break with FC_BUS conducting, bus dips
  59-300 mV, ZERO UV_BUS bits (fw v27: 17.7-20.2 ms dwells, two latches in H); the FIRST FUEL-CELL-ONLY
  selection on the board (ems-sdp, alpha-cal, alpha-charge arm FC-selected under 0.85 and RE-ARM FC-only on the
  coast-down at ~54.2 s); the sliver hold is direction-correct with the minority at exactly 0.125 A (dp 0.4442
  / sdp 0.5562 where fw v27 pinned 0.498). F1's DISARM path is still unexercised (every window so far opened
  from a released selector) - the ftp75c legs remain the test. Anchors: scp-inrush i_cut bit-identical a 4th
  campaign (its h2 is a +/-8 % telemetry-phase quantity, dropped as an anchor); bringup identical; same-policy
  same-campaign floor 56 ppm h2 / 0 ppm SoC (alpha-cal vs ems-sdp). FAILs so far: comm-loss (artefact, identical
  to H), ems-sdp (clamp witness), ems-sdp-alpha-greedy (FALSE FAIL: `ems_walk` delivers share exactly 0 at a
  0.15 floor reference under the asymmetry triple - a HIGH tooling item; the board delivers the split law to
  0.1 %), ems-y-b00-v1 (`bt_bus_restored` 1550/2000 in region 7 - adjudication running). Tooling items queued:
  the ems_walk floor defect + band re-derivation; re-walk the 23-leg table at the rev 4-6 mirror (the shipped
  rows predate the re-entry rule and miss the re-arm tail, 69 % of dp-replay's residual); retire/re-point the
  ems-sdp interior check; an edge-scoped charge-window check.
- **OPERATOR RULING (~21:55): "Once the current HIL suite completes, stop the campaign. We're going to work on a
  significant update to the H2 consumption model before running a new campaign."** Consequences: campaign I runs
  to completion with the live analysis; close-out (tool pass, FINAL SUMMARY, HIL_SUMMARY, CLAUDE.md addendum,
  WORK_QUEUE refresh); NO campaign II / III; the 75 matched-DP re-solves stay HELD (the H2 model change would
  invalidate them); the tooling fix queue (ems_walk floor defect, re-walk table, b00-v1 check re-spec, ems-sdp
  interior check, edge-scoped charge-window check) is QUEUED in WORK_QUEUE for after the model update, not run
  tonight. Budget used: 1 of 5.
- **Campaign I interim (34 of 75, ~22:50): F1 IS VALIDATED ON THE BOARD.** Four compressed-cycle legs clean with
  ZERO UV_BUS ticks where H dwelled 16.9-20.2 ms and latched twice. The disarm path fired on -5050 (67.223 s, arm
  standing 64 s, FC_BUS re-closed +1.0 ms onto the live bus, V_bus flat at 15.807 V), -socband (67.225 s, same
  tick, 17 windows all 0x27 -> 0x35, H's 0x26 -> 0x35 latch trigger structurally gone) and -sdp FC-SELECTED
  (67.219 s, the window opened on the disarm tick because the selected FC_BUS had conducted 64 s, 16 mV
  excursion vs fw v27's collapse to 4.95 V). FC inrush peaks 0.115 A vs H 0.75-1.34 A; regen era-invariant.
  Two walk-premise defects: the 0.25 A gate never releases the arm on this cycle (filtered peak 0.157-0.179 A;
  the release is the disarm), and the rev 6 inhibit keeps a permanent-rail policy two-source after it (-sdp
  walk -9.5 %). Other REAL findings so far: ems-ftp75-sdp's FC chatter survived F5 (71 r-based cuts / 90 s, the
  PI winding through DROOP_R_MIN at a sustained 0.15 command - a firmware ruling item, benign), ems-ftp75-mpc's
  0.15 rung re-arms the selector at stops (60.75 s battery-only, -9.9 % FC coulombs; delivery table has no
  HOLD), ems-ftp75c-socband now charges 447 mC (no longer charge-free). Zero board defects.
- **INCIDENT (~23:40): ems-mpc-cross latched PI_TIMEOUT/HIL_LINK|ERROR at 49.326801 s.** Sidecar: tx 199 686 vs
  rx 200 001 frames, send_errors 0 - the simulator child stopped transmitting for ~315 ms (> the firmware's
  stale timeout), a HOST STALL, not a board event. Likeliest cause: the live analysis load (up to five agents
  streaming 350 000-row CSVs while the child ran). **D-2: concurrent analysis agents capped at TWO for the rest
  of campaign I**; the leg is a re-run candidate for the next campaign (none tonight by the operator's ruling).
  Correction adopted for the skill: LIVE dispatch must bound concurrency on a shared host. Opus adjudication
  running to confirm the gap class (ERR_HIL_STALE vs ERR_PI_TIMEOUT).
- **Campaign I scenario half complete and ANALYZED (48/48, ~00:25):** 38 PASS confirmed correct, 1 vacuous SKIP,
  9 FAILs all classified (2 pre-classified artefacts, 1 FALSE FAIL = the ems_walk floor defect, 1 scenario-
  design gap (b00-v1), 3 the MPC delivery-table HOLD gap (ftp75-mpc, ftp75c-mpc x2 checks, mpc), 1 REAL fw v28
  design consequence (ems-ftp75-sdp's r-based cut chatter), 1 host stall (mpc-cross, void)). ZERO board defects.
  F1 closed on all three recorded triggers (charge-to-full standstill, the ftp75c regen early releases x4 legs,
  the ftp75c charge-window entry) with zero UV_BUS ticks campaign-wide; the joint clamp bound's third reading
  1.2835 A makes the population 4.2 % wide (1.3241 A not calibrated); the mppt F4 null result. Replays running.
- **Git note (~00:45):** the primary worktree was switched to branch `h20-convex-h2-map` (the operator's H2-model
  work, cut from `d2f5ab6`) while this session was appending to OVERNIGHT_LOG, so four log commits
  (000cdae, 685feed, 25c64e1, faffffa) landed on that branch. They are cherry-picked onto main here
  (b67951f..cbe554b) so the campaign record is on main; the branch keeps its identical copies (they merge
  clean). Every close-out commit from here on is made from the separate worktree `DC-Balancer-main` on
  main; the primary tree and its uncommitted tools/ + HIL_PLANT.md edits are NOT touched.
- **Campaign I COMPLETE (21:50:52, wall 1:42:15):** 74 executed + `drive` SKIP; 38 + 27 substantive PASS, 9
  FAIL, suite 66/75; 944 checks. All 27 replays PASS (adversarial audit running). **`ftp75c` frontier VERIFIED
  for the first time ever: eq-H2 1.0105 vs reference, 1.0216 vs bound.** Tool pass done (74 analyzed, 0 errors).
  Worktree `DC-Balancer-I` removed.

## MORNING DIGEST 2026-09-09

**Asked:** the approved schedule (campaign I, fix round, re-solves, campaign II, conditional III). **Delivered:** campaign
I complete and fully analyzed; everything after it HELD by your mid-campaign ruling ("stop the campaign; H2
consumption model update next"). Budget 1 of 5. No flash, no tools edit, no PSCAD, no wire change.

**Headline findings** (ledger `HIL Results/hil_report_20260908_200836/HIL_FINDINGS.md`, digest `HIL_SUMMARY.md`):
1. Zero board defects; 66/75 (65 substantive PASS, 9 FAIL all classified, drive SKIP); 27/27 replays substantive.
2. **F1 is closed on all three triggers with zero UV_BUS ticks campaign-wide** (charge-to-full, the four ftp75c
   regen early releases incl. from a re-armed state, the ftp75c charge-window entry; FC-selected variant too).
3. Every fw v28 mechanism measured: the 0.25 A gate (0.2502-0.2888 A), the first FC-only selection on the board,
   0.15-rail re-arms, the in-band hold, the re-entry condition both ways, the sliver hold at exactly 0.125 A, the
   k_d hold (4067/717), the joint clamp's third reading 1.2835 A (population 4.2 %, F6 proven from the codes).
4. `ftp75c` frontier VERIFIED for the first time ever (1.0105 / 1.0216) - but the socband reference now charges.
5. REAL fw v28 consequence for a ruling: the FC chatter on a sustained 0.15 command survived F5 (71 r-based cuts /
   90 s, the PI winding below DROOP_R_MIN; benign).
6. The MPC ladder's 0.15 rung is the selector rail: 60.75 s of unbilled battery-only; the delivery table has no
   HOLD state (100 % of the MPC prediction residual).
7. Two tooling defects: ems_walk delivers 0 at a 0.15 floor under the asymmetry triple (the greedy FAIL is FALSE,
   the rebind conclusion inverted); the re-walk table predates the re-entry rule and the disarm-driven release.
8. Incident: ems-mpc-cross void (a 314.5 ms host blackout under five analysis agents -> ERR_HIL_STALE); rule
   adopted: two concurrent agents max.

**Reversible decisions:** D-1 worktree (removed); D-2 the two-agent cap (a process rule, no code).
**Git:** your branch `h20-convex-h2-map` (cut from d2f5ab6) received four of my OVERNIGHT_LOG commits before I
noticed the switch; they are cherry-picked onto main (b67951f..cbe554b) and the close-out is on main from the
worktree `DC-Balancer-main`. Your primary tree's uncommitted tools/ + HIL_PLANT.md edits were never touched.
Merge note: the branch's copies of those four commits are identical hunks and merge clean.

**Your list for today:** WORK_QUEUE 0f items 9-11 (the chatter ruling; the MPC ladder endpoints; the socband
charge-free re-adjudication; the FC-only re-arm to Run exit); the H2-model update; then 0f items 1-8 as a tools
round before the next campaign (re-run ems-mpc-cross in it). Bench: the AD5443/OPA197 DMM measurement; encoder
revs 2-4 are HIL-invisible.

## RETROSPECTIVE - the 2026-09-08/09 session (feeds .claude/skills/overnight-autonomous-session and hil-agent-analysis)

**What worked, with evidence.** (1) Pre-classification: the four pre-classified FAILs (comm-loss, ems-sdp, the MPC
residual class, comm-loss's mechanism) landed exactly as classified, so analysis effort went to the five new ones.
(2) The "right reason" standard on every PASS: it found the F4 null result on mppt-tracking, the socband reference
charging, and that the gate never releases the arm on the compressed cycle - none of which a verdict table shows.
(3) Cross-run reconciliation by the orchestrator: alpha-cal/charge vs greedy (the walk defect fires only at a
0.15 floor), ems-ftp75-dp vs -sdp (100-tick visits do not wind through), b00-v1 vs b00-v3 (the re-entry condition
from both sides) - each pair turned a single-run puzzle into a mechanism. (4) Naming the firmware branch from
source when the CSV could not (the three FC_BUS LOW writers) - the chatter ruling item is precise because of it.
(5) The common brief preamble + per-family brief files: 27 agents, one rewrite (the reorganized H folder paths).

**What failed, and the correction adopted.** (1) HOST LOAD: five concurrent agents streaming CSVs stalled the
simulator child 314 ms and voided a leg -> the two-agent cap and the one-pass/no-numpy brief line (memory
`hil-live-analysis-concurrency`); suite tripwire queued. (2) The brief premise "the arm should stand on light-load
runs" was wrong (the selector is Run-only) -> preamble corrected after the first agent caught it. (3) The
watcher: a Monitor filtered to non-PASS lines exited silently twice on this shell; the single-notification
`until grep` wait then never fired because the launcher's `set -e` skipped its "exit" line -> read results.json
partial:false as the completion signal, always. (4) Git: the primary worktree was switched to the operator's
branch mid-session and four commits landed there -> check `git branch --show-current` before every commit in a
shared tree; commit close-out docs from a dedicated main worktree. (5) The campaign H baseline paths in briefs
assumed top-level CSVs; H had been reorganized by the tool pass -> the preamble now states the subfolder layout.

**Economics.** One campaign (1:42:15), 27 analysis agents (Opus x18, Sonnet x9), ~3.9 M subagent tokens, eight
commits, zero destructive actions, zero tools edits; the operator's morning list is four rulings and one tools round.

## SESSION 2026-09-09 (continued) - waiting on the H2-consumption session, then the adjusted overnight plan

**Mandate (verbatim, ~01:15):** "The H2 consumption implementation session is currently working. Once it completes,
continue with an adjusted overnight plan incorporating testing and utilizing the new H2 consumption estimates. The
session, 'H2 efficiency impact of governor in EMS strategies', will message you directly to continue your overnight
campaigns." Budget: 4 campaigns remain of 5.

**Adjusted plan (to execute on that session's message; re-checked against whatever it delivers):**
0. Read the message; pull main; confirm the merge commit, which files moved (tools/, docs/HIL_PLANT.md, the
   solver / walk / plant), what the new H2 estimate is (stack-side vs bus-side, its constants, the eq-H2 lambda),
   and whether any ruling on WORK_QUEUE 0f items 9-11 came with it. `git branch --show-current` before every commit.
1. TESTING: both interpreter suites serially on the merged tree (`.venv_hil` stdlib; miniforge numpy), the fw v28
   equivalence harness, the firmware suites untouched (no flash). Any failure -> a fix round before anything else.
2. TOOLS FIX ROUND on the merged tree (streamlined orchestration, disjoint files sequenced): 0f-1 the ems_walk
   0.15-floor defect; 0f-2 the delivery-table armed-HOLD state; 0f-3 the 23-leg re-walk + the ftp75c disarm-driven
   release + the inhibit; 0f-4 to 0f-8 the suite items - EVERY walk-derived band RE-DERIVED UNDER THE NEW H2
   ESTIMATE (the old g figures are not comparable); the era key for the new H2 model on every record.
3. The 75 matched-DP re-solves under the new H2 model, SEQUENCED before the campaign (host load).
4. CAMPAIGN II: full plan + opt-in legs from a detached worktree at the committed hash; validates the fix round and
   gives the first board readings billed by the new estimate; LIVE analysis with the TWO-AGENT CAP; ems-mpc-cross's
   re-run inside it. Frontier tuples re-read under the new billing.
5. CAMPAIGN III conditional (II not clean, or a first-of-kind reading); stop otherwise.
Standing: no flash, no PSCAD, no wire change, tools/ frozen during a live campaign, ASCII prints, decision pairs
with reversal paths, the primary worktree's branch is the operator's - commit from `DC-Balancer-main`.
- **TRIGGER received (~01:40) from the session "H2 efficiency impact of governor in EMS strategies":** the H-20 convex
  hydrogen map is READY on branch `h20-convex-h2-map` (head cecfc20, carrying main 3c15b57). Fast-forwarded main to
  cecfc20 from `DC-Balancer-main` and pushed. Read `docs/HANDOFF_H2_MAP_20260909.md`: A0 6.633e-5 g/s + Faraday
  1.358e-4 g/s/A through the brochure U-I curve, P_MAX 23.416 W stack (1.247 A bus, infeasible above); wired into
  plant h2_cum_g, DP, SDP, walk, MPC, dp_db key, report pricing; era flags regenerate the archives. Every hydrogen
  band, lever, lambda and matched-DP record is on a retired axis until phase B.
- **D-3: phase B (handoff section 3, items 1-7 in order) IS the adjusted plan's fix round and runs BEFORE any
  campaign**, as the operator's own H2 session specifies and the operator's mandate ("testing and utilizing the
  new H2 consumption estimates") implies. It subsumes WORK_QUEUE 0f items 1-3 and 5 (the ems_walk floor defect, the
  MPC HOLD state and the re-walk are folded into phase-B items 5 and 6; the bands are re-stated on Run-window
  hydrogen). Item 8 (the FuelCellSource refit) stays for after the campaign. SDP v7 REVERSAL PATH: v6 remains
  regenerable under `--h2-map eta-proxy`; the frontier SDP choice is logged with its certificate and can be
  reverted by re-pointing the registry. Campaign II follows phase B; budget 4 of 5 remain.
- Gate first: both interpreter suites on the merged tree (expected from the handoff: stdlib 2441 / 95 / 1 xfail;
  numpy 3202 / 1 / 2 xfail + the known wall-clock flake).
- **D-4 (matched-DP records, handoff item 4):** the 75 `tools/dp_db/` records were solved against runs whose
  h2_cum_g was scored on the RETIRED map; re-solving them under h20 would compare old-billed runs to new-billed
  bounds. They stay unreachable by design. Campaign II's own tool pass solves fresh records under the h2_map key,
  which discharges items 4 AND 7 together. Reversal: none needed (nothing deleted; the old records remain
  regenerable under the legacy flags).
- **Phase-B orchestration:** A (Opus, items 1-3: levers, alpha/v7, charge admission) -> C (Opus, items 5-6 folded
  with WORK_QUEUE 0f-1/2/3: the ems_walk floor defect, the MPC HOLD state, the re-walk on Run-window h20 hydrogen,
  the bands) -> D (suite items 0f-4..8) -> review -> orchestrator suites -> push -> campaign II. Sequenced through
  `run_hil_suite.py`; the suites gate A.
- **Testing gate on the merged tree (cecfc20 + logs): GREEN.** stdlib 2440 passed / 96 skipped / 1 xfailed
  (2:51); numpy 3201 passed / 18 skipped / 2 xfailed / 1 failed = the known wall-clock flake
  `test_transition_roll_slices_and_completes` (re-run in isolation below). Matches the handoff's counts.
  **Agent A dispatched (~02:05)**: levers on the H-20 axis, alpha and SDP v7, the charge-admission review.
- **Agent A landed 354da3d (~03:36, 91 min; not pushed - review first).** THE REFRAMING: campaign I's ems-sdp Run
  window has a median stack power of 13.3654 W (map-inverted from the run's own h2_rate_gps column; the p_fc_w /
  ETA_BOOST proxy reads 14.6440 W, the documented two-curve gap), not the 3.2 W design estimate - the rig runs at
  0.4314 LHV efficiency against the map's 0.4329 peak and A0 is 26 % of the rate, not 63 %. Levers: L_share
  walked H-20 0.4222722 / model 0.4167424 (shipped Gfc 0.4165286), L_chg 0.3417529 / 0.3338827; the gfc-linear
  walk reproduces the board's five-reading mean to 0.28 %, licensing the walk's era RATIO. **lambda 0.423**
  (band 0.4223-0.4325; the handoff's ~0.57 refuted - it rested on the 3.2 W point); H2_BASIS_REF 3.2 -> 13.3654;
  RHO's conversion retired (rho = 1/lambda 2.364, +33.6 %; the MPC plan moved five rungs on the light-load
  fixture, Gate 1 holds at 2.436e-3). Alpha 0.134110 -> 0.134041 (-0.05 %, `--alpha-mode lever-h20`, D16);
  **sdp_policy_v7 is the frontier** (eq-H2 -9.23 % / -0.037 % / 0.000 % vs v6 on ems-sdp / ftp75-sdp /
  ftp75c-sdp; sign flips only below lambda 0.310); sweep sweep_20260909_h20, picks 2 / 6 / 14. The "1010 cells
  refuse charge" premise was the SPLIT arm (bins 20-24, 0.14 % dwell); on the charge arm P_MAX adds ZERO refusals;
  the refusal is physical (single-source windows); charge-cruise / charge-to-full / mppt-tracking bill 13.6 / 11.6 /
  10.2 W stack with zero saturated ticks (reverses with the FuelCellSource refit). Suites 3206 / 2 load flakes
  (isolated pass); stdlib 2439 / 96.
  **RULING ITEM (A could not settle):** v7 admits 46 charge cells (demand bin 0, 0.5 W, 0.035 % dwell, below
  target; no walk opens a window); alpha sits 1.59 % above the bisected charge boundary 0.131942 while the
  closed-form tripwire says charge rejected - the D12 window is NECESSARY BUT NO LONGER SUFFICIENT under a convex
  map (bisected vs predicted: degeneracy -27 %, charge -12 %). A did not move alpha to zero the count. Recorded
  for the operator; v7 ships as is (reversal: v6 regenerable under --h2-map eta-proxy).
  **Agent C dispatched (~03:40)**: the ems_walk floor defect, the MPC HOLD state, the re-walk and every band on
  Run-window H-20 hydrogen; A's bracketing finding (suite anchor config 0.016109 vs sweep 0.012726 vs board
  0.012346 g) to reconcile first.
- **Agent C stopped at part 1 (65978bf, ~04:00; two pinning tests, no band moved) - THE 0f-1 MECHANISM WAS WRONG.**
  `_ratio_for_delivered(0.15, 1.4114)` = 0.130273 solves cleanly and is OUT OF BAND: the asymmetric law's minimum
  deliverable share at that total is 0.171538 (the board delivered 0.1739 at r 0.1523 = the law to 0.08 %). The
  reference is INFEASIBLE; the firmware's real controller parks r at the floor (+0.024 standing error) and dips
  under DROOP_R_MIN on 0.40 % of ticks (79/20 000, 19 spans), while `GovernorModel._closed_loop()`'s one-tick
  surrogate (beta = 1) sits under the floor on 100 % of ticks and re-cuts at 1 kHz - the whole -72 %. The
  asymmetry-free walk matched the board only by deleting the term that makes the low rail infeasible; neither
  configuration can be chosen for its outcome. Parts 2-3 (the HOLD state, the re-walk, every band) are blocked
  behind the loop model. The campaign-I ledger's greedy verdict is corrected in place.
- **D-5 (~04:05): port the REAL share-controller recursion (share_controller.h: prefilter, SOS, integrator,
  back-calculation anti-windup, the fw v5+ hold/feedforward semantics) into governor_model's closed loop, keeping
  the surrogate selectable (`closed_loop="surrogate"`), validated by the C++ equivalence harness plus the board's
  0.40 % cut duty / +0.024 error / 71 cuts on ftp75-sdp / 0 on ftp75-dp.** In mandate: it is the prerequisite for
  phase-B item 5 and the campaign; reversal: the surrogate flag regenerates every archived walk. Agent E dispatched
  (governor_model / ems_walk / mpc_ems); agent D dispatched in parallel on the disjoint suite items 0f-4..8
  (run_hil_suite / hil_replay_suite; hydrogen bands excluded). Bands + HOLD state follow E (agent C').
- **Agent E landed 849ff13 (~04:45, 34 min; not pushed).** `governor_model._youla_step()` = share_controller.h (three
  DF2T biquads, trapezoidal integrator, back-calculation anti-windup on [0, 1], the 200 Hz prefilter) + the .ino
  wrapper semantics (SHARE_CTRL_TS_US gate, the reseed integ = seed - R0), coefficients read from the generated
  header; `closed_loop="controller"` default, surrogate kept. 27 harness cases max code delta 0; a 28th closed-
  loop case matches the C++ cut duty (2652/3000) and first-cut tick (348). BOARD TARGETS: ftp75-dp 0 cuts MET;
  ftp75-sdp 6871 falls vs 71; greedy 2661 falls / 43 s (~61 Hz) vs the board's ~0.8 Hz, delivered cycling
  0.15-0.19 instead of parking at 0.174; the -0.024 standing error reproduced but it integrates to a cut. E reads
  the board's codes pinned at 8148/4814 for 26 s with FC off 0.41 % of ticks as an effective reference near the
  delivered share - a board question. ORCHESTRATOR'S READING (WORK_QUEUE 0f-15): the firmware RESEEDS the
  controller on the re-close edge (the CLOSED->OPEN mode edge carries a reseed), so after each re-close the
  integrator restarts near the delivered ratio and takes ~1 s to wind down again = the board's 0.8 Hz; a walk
  whose delivered share responds within one tick and whose re-assertion bypasses the reseed cycles at the cut
  rate. Re-walked (Run-window h20; old billing in brackets): greedy 0.0059219 [0.0030376], cal 0.0071107
  [0.0124819], charge 0.0179672 [0.0146770], ems-sdp 0.0105412 [0.0124812], ftp75-sdp 0.0348439, dp-replay
  0.0126317. The ems-sdp gap is NOT closed: +30 % -> -14.6 % vs the board's h20 0.012346 on an in-band rail -
  the walk's fidelity on the flagship leg is off by more than any band's width. Re-pins with mechanism: joint-
  clamp walk peak 1.3188 -> 1.2877 A; Gate-1 mpc-det 2.436e-3 -> 2.690e-3; SS grid 55 -> 97 ticks; transition-
  roll bound 85 -> 100. Suites: ems_walk 76, equivalence 30, mpc_ems 175, plant 806.
- **D-6 (~04:50): the hydrogen bands are NOT pinned on this walk tonight; CAMPAIGN II IS THE CALIBRATION SOURCE**
  (the skill's first-campaign rule). Agent C' restates every hydrogen band on the corrected-loop h20 walk WITH a
  provisional note naming the walk's known fidelity gaps (the 75x cut rate on low-rail legs, the -14.6 % ems-sdp
  gap), so nothing stays silently on the retired axis; a FAIL on those bands in campaign II reads as calibration,
  never widened; the morning round re-pins from the board. The MPC HOLD state, the frontier arithmetic on
  lambda 0.423 and the three xfails proceed as planned. Reversal: the provisional notes are removed by the re-pin.
  C' dispatches when agent D releases run_hil_suite.py.
- **Agent D landed e42577b (~05:20, 40 min; not pushed):** bt_bus_restored as an event-shaped kind
  (follow_within_ms; both b00 shapes validated on campaign I's CSVs); max_tick_overrun_ms + the HIL_ZERO_MS
  tripwire (reproduces the 314.484 ms stall, names it a SIM ARTEFACT); mpc_cadence on Run-state rows; the joint
  bound re-keyed to 1.3345 A with the three readings; sdp-cross windows (5, 33) / (34, 190); the interior check
  retired; charge_edges_safe (rise_require_switch_bit) on soc-band / charge-cruise / alpha-charge - FAILS campaign
  H's fw v27 socband (2 rises without FC_BUS HIGH) and PASSES all three fw v28 legs; the per-scenario cut census
  and the replay share-cut census; docs. Corrections to my brief: the two-period window delay is the conduction
  test re-blanking; the replay half is not zero-coverage but "no selection CHANGE is covered" (ML0203 commands
  0/1 for 3636 Run ticks). Tests 938 / 4 failed (E's moved walk pins in test_run_hil_suite.py -> C') / 2 xfail;
  stdlib 2460 / 96 / 4. **Agent C' dispatched (~05:25)**: the four re-pins, the MPC HOLD state, the re-walk and
  the provisional bands (D-6), the frontier arithmetic on lambda 0.423, the xfails.
- **Lens-1 review of 354da3d (~05:50): REJECT the quantitative core; the frontier decision survives.**
  F1 CRITICAL: campaign I was recorded under the retired gfc-linear law (36.0 % of the ems-sdp Run ticks carry
  h2_rate_gps below A0, impossible under H-20; rate / (GFC_GAIN x p_fc_w/ETA_BOOST) has median 1.00000; no
  h2_gfc_cum_g column, no h2_map fingerprint), so the 13.3654 W map inversion is meaningless; the defensible
  reference is the source-side median 14.6440 W (the electrical model is unchanged until the refit) -> marginal
  1.914825e-05, model L_share 0.3920729, alpha 0.142475 (F6: v7 inherits the wrong alpha). F2 CRITICAL: A's
  "cal" lever row (0.0161093 g / -0.0010954) is bit-identical to the sdp-v2 / ems-sdp / v6 walk; the real cal leg
  walks 0.0071103 / -0.0044719 - with the correct leg L_share 0.5917 (surrogate) / 0.5672 (E's controller),
  L_chg 0.3744, lambda 0.5873 / 0.5734: THE HANDOFF'S ~0.57 WAS RIGHT and A's refutation is void; the "0.28 %"
  gfc-linear cross-check was itself a product of the substitution (real: +0.75 % / -1.09 %). F3 HIGH: the greedy
  pair is not a robust lever (E's 75x over-cut under-reads greedy hydrogen one-sidedly; the port alone moved
  L_share -4.15 %); robust estimates avoiding the low rail: the cal-charge lever L_chg/eta 0.4673, the model
  lever at 14.644 W 0.3921 - an honest band ~0.40-0.59, not the shipped 2.4 %-wide (0.4223, 0.4325). F4 MEDIUM:
  `_ems_frontier` scores whole-run final_h2_cum_g (+10 % common offset on every leg from A0 x t_entry) - score
  h2_run_g. F5 MEDIUM: EMS_FRONTIERS thresholds derived in Gfc grams at lambda 0.41 while lam_lo/lam_hi sweep the
  H-20 lambda - mixed-axis verdicts. Verified: v7 vs v6 -9.23 % at 0.423 (loop-mode insensitive to 4e-4 %), the
  win GROWS to -15.9 / -16.3 % at lambda 0.57-0.59; the 46 cells confirmed (bin 0, SoC 0.554-0.599, ceiling
  inert). Open: "flat above P_MAX" - charge-cruise's 1.4033 A anchor is 12.5 % above the 1.247 A ceiling where
  the marginal is zero; a scored leg there burns free hydrogen; should be a suite refusal.
- **D-7 (~05:55):** fix round A' after C' lands: H2_BASIS_REF 14.6440 W; alpha 0.142475 and sdp_policy_v7 RE-
  SOLVED at it (certificate, charge census, frontier re-check); lambda PROVISIONAL at the cal-charge lever 0.467
  with the frontier's lam band [0.39, 0.59] (campaign II's three alpha legs, run post-phase-A, re-measure it);
  the frontier on h2_run_g (F4) and its thresholds restated on the H-20 axis (F5, provisional per D-6); a
  saturation refusal (any scored tick above P_MAX bus-equivalent 1.247 A flagged in key_metrics; the
  charge-cruise anchor named). Reversal: A's values are one commit back.
- **Agent C' landed b77d4b9 / f6c52a6 / 9ff4a9e (~06:25, 35 min; not pushed).** Part 0: the joint walk peak
  1.3188 -> 1.2877 A simultaneous and MONOTONE in skew (1.3185 / 1.3149 / 1.2877 / 1.2596 / 1.2521 A at -40..+40
  ms - the surrogate could not express the ordering), WALK_PEAK re-keyed to the worst-skew 1.3185, ACCEPT 1.3241 ->
  1.3237 (a tightening), the transient's split-law invariance holds to 0.18 % only (a reference climbing through
  the band is not on a rail); sweep probe artefact: three regions take a 3-tick BT cut from the controller state
  carried across walk_phase's d = 0.5 reseed. Part 1: THE MPC HOLD FIX IS REFUTED - re_arm_ok is true at zero
  decisions on five of six legs; an in-band hold behind a flag left five plans sha-identical and made ftp75c-mpc
  WORSE (0.2972 -> 0.3107) - reverted; the real mechanism: the release preview's own stage-0 total (0.243-0.316 A,
  median 0.284) exceeds the 0.25 A gate on 188 of 188 masks while the shadow governor's measured filtered total
  is 0.0908 A - a 3.1x preview-vs-plant disagreement during a cut (0f-15's class), pinned by a test; shipped
  exclude_hold_ms 330 ms (267 measured + 8 + 50), pred_err_max unchanged. Part 2: the 23-leg re-walk recorded as
  a third column with the cut census (R_f: hydrogen identical to seven decimals, cut counts +/-11-16 %); five of
  E's six figures bit-identical, alpha-charge 1.8 % off (unresolved); fc_bus_falls on ftp75-sdp 6873 vs 71 so the
  census stays (0, 6) on load-guard cuts. NO HYDROGEN BAND MOVED: C' reads the plant's scored h2_cum_g as the Gfc
  dynamic map (hil_plant_sim's banner) vs the walk's H-20 - an axis mismatch that would make any restatement a
  silent scale error; contradicts the handoff ("the plant's scored h2_cum_g" is H-20) - CHECKED FROM SOURCE next.
  Suites: stdlib 2465 / 96 / 1 xfail; miniforge five modules 1882 / 2 xfail.
- **The hydrogen axis, settled from source (~06:45):** hil_plant_sim.py ~1559-1563 sets rate_gps = h2_map.rate_gps()
  and the sidecar note (~2617) says h2_cum_g carries the H-20 map; the "h2_cum_g (Gfc) is the DYNAMIC map" sentence
  C-prime quoted (~1408) is inside "THE ORIGINAL BANNER FOLLOWS, VERBATIM. It still governs h2_gfc_cum_g" (~1289) -
  a stale sentence about the unscored column. Both axes are H-20; C-prime's objection is void and the band
  restatement (provisional per D-6) is folded into fix agent A' with the lens-1 items (F1 14.6440 W reference, F2/F6
  the cal leg and alpha 0.142475 + v7 re-solve, F3 lambda provisional 0.467 with the lam band [0.39, 0.59], F4/F5
  the frontier on h2_run_g, the saturation refusal, the stale banner line). Incident: the first A' / lens-2 launch
  read placeholder briefs (a heredoc quoting failure) and was stopped within a minute of starting; relaunched on
  the filled briefs (~06:50). Correction: brief edits go through a script file, never an inline heredoc.
- **INCIDENT: HOST REBOOT at 03:18** (Windows LastBootUpTime), 16 min after A' and the lens-2 reviewer relaunched
  at 03:02; both transcripts empty, nothing landed; the Claude Code process ended with them. Discovered at 08:20
  on session resume. A' had left an UNCOMMITTED partial diff in DC-Balancer-main (mpc_ems / run_hil_suite /
  sdp_alpha_sweep / sdp_ems_solver / sdp_policy_v7.json; F1 14.6440 W and a v7 re-solve visible; untested).
  Board reachable after the reboot; the primary worktree intact on the operator's branch (6 standing files).
  A' RESUMED (08:25) with an audit-the-diff-then-finish instruction; lens 2 relaunched on committed content.
  Five hours lost; campaign II now lands in the operator's morning rather than overnight.
- **Lens-2 review of e42577b + b77d4b9 / f6c52a6 / 9ff4a9e (~08:35): ACCEPT, one HIGH, six lesser.** HIGH: the
  joint re-key is INERT - `joint_peak_held_down` runs on (16.0, 26.5) s which ENCLOSES `joint_transient_peak`'s
  (16.0, 16.3) s, and the run peak IS the transient on all three campaigns (G 1.3243, H 1.2699, I 1.2835 A on both
  windows), so 1.3237 A still governs and a G-like reading fails - open held_down at 16.3 s. MEDIUM: sdpx_high_
  rail_late's floor window (50, 190) -> (34, 190) IS a widening (a reachability assertion; the ceiling carries the
  discrimination) and the comment denies it - restate; 0f-2's re-diagnosis is a TOOLING gap, not plant fidelity
  (at stage 0 the filtered seed decays to 0.0769 of itself, so the release is driven by the preview's forecast
  total - re-point 0f-2 at the single-source demand preview); the R_f "hydrogen identical to seven decimals"
  claim is a granularity artefact (the walk bills stage-mean share; cuts are tick events and cannot enter it) -
  state "the walk's hydrogen is blind to cuts"; stale 1.3241 A prose at run_hil_suite.py 9107 / 9226 / 9250 /
  9418 and two I_min floors (0.15 at 9089, 0.125 at 9244). LOW: the scenario cut census prints "|I| max" from the
  PRECEDING row without saying so (the replay line says own-row); "28 FC dark pairs at 0 A" on ems-sdp-cross does
  not reproduce (41 cuts: 28 FC_BUS / 13 BT_BUS, 5 dark / 36 loaded at 0.10 A, 3 at exactly 0 A - 28 is the FC cut
  count). VERIFIED: the discriminating case (campaign H ftp75c-socband: 3 rises, bad_pre 2, bad_fault 3 - exact),
  b00-v1 0.986 ms / b00-v3 1.052 ms, the 314.484 ms tripwire to 6 dp with 19x headroom on clean runs, the flip
  37.266656 / 35.296263 s, exclude_hold_ms drops 1646 rows and keeps 93.718 s scored (0.189), the bound
  arithmetic, the ACCEPT tightening, the cadence scoping. No check passes both eras.
- **D-8: the seven lens-2 items are a short fix pass AFTER A' lands** (same file); 0f-2 stays open as tooling.
- **A-prime LANDED (D-7 fix round, 2026-09-09).** F1: `H2_BASIS_REF_P_STACK_W` /
  `ALPHA_MISMATCH_REF_P_STACK_W` 13.3654 -> **14.6440 W**, the source-side `p_fc_w`/ETA_BOOST Run-window
  median; the map inversion that produced 13.3654 was run on campaign I's gfc-linear column (three proofs
  recorded at the constant). F2/F6: the `cal` walk leg re-walked correctly under E's real share controller -
  `L_share` 0.4223 -> **0.5672**, `L_chg(measured)` 0.3418 -> **0.3744**, Gfc cross-check +0.28 % ->
  **-1.09 %**; alpha 0.134041 -> **0.142475472567**, `sdp_policy_v7` re-solved at it. F3: lambda **0.4673**
  (cal-charge, `L_chg/eta_chg`), band **[0.39, 0.59]** = the three constructions' spread;
  `RHO_METRIC_G_PER_SOC_H20` 2.364066 -> **2.139953**. F4/F5: the frontier scores the new Run-window metric
  **`h2_run_g`**; thresholds HELD (they are ratios) with an H-20/D-6 provisional note stamped on every tuple.
  THE AXIS: the stale "`h2_cum_g` (Gfc) is the DYNAMIC map" sentence corrected at source in
  `hil_plant_sim.py` - both axes are H-20 - and EVERY hydrogen band restated on agent C-prime's
  corrected-loop re-walk column and moved onto the run-window delta kind
  (`delta_min_value`/`delta_max_value` + `sample_state_in: (2,)`), each on its OWN relative convention so no
  band's width changed. The `ems-ftp75c-*` legs are NOT restated: the walk models neither the F1
  disarm-driven release nor the rev-6 inhibit, and the gap is named instead. Saturation refusal added:
  `h2_saturated_ticks` / `h2_saturated_peak_w` per run, and an `h2_saturation_refused` ceiling at
  `h2_map.P_MAX_W * ETA_BOOST` = 19.9037 W (1.2478 A) on every leg whose hydrogen is scored, `charge-cruise`
  exempt by name. xfail 1 of 2 RETIRED (the ftp75-dp rail windows re-derived from the H-20 table: the
  `<= 0.32` opening low rail became a `>= 0.80` opening-rail FLOOR, since that table opens at 0.85); xfail 2
  (the MPC cross-stimulus envelope) STAYS - it needs a floor/band ruling on the two MPC laws, not a band
  re-pin.
- **D-7 LEFT ONE BLOCKER FOR THE OPERATOR: the shipped `sdp_policy_v7` DOES NOT CERTIFY.** F1 raises the
  alpha and F2 raises the walked share lever, which LOWERS the walked admission window to [0.0882, 0.1335];
  the shipped alpha sits 6.7 % above its top, `alpha.admission.in_window_measured` is false, and
  `hil_plant_sim` correctly REFUSES to bind `sdp-v7` to its EMS-frontier role. **No `ems-sdp` campaign can
  run until this is ruled on.** Both artifacts are defective: `lever-h20` (shipped) prices alpha in the right
  unit and fails the certificate; `lever-measured` certifies (alpha 0.134110280093, both windows IN, 46
  charge cells) but prices alpha on the five eta-era BOARD readings, which are GFC-GRAM levers - the unit
  error D16 exists to remove. Three `test_hil_plant_sim.py` tests carry this as a strict xfail naming the
  ruling and the one-command reversal. Two more consequences pinned rather than smoothed: the v7 charge
  census 46 cells / bin 0 -> **140 cells / bins {0, 1, 2}** (all still below the SoC target), and the MPC's
  61 s **Gate-1 band is missed by 5.6 %** (share_pred_err_mean 0.005281 against 5e-3) because the lower
  terminal price drops the committed cruise command onto the ladder's bottom rung 0.15 - a strict xfail, the
  gate NOT widened.
- **Agent A' landed 8aeafb4 (~09:30, 52 min after the resume; not pushed).** The previous A' had done F1
  (14.6440 W), the levers, alpha and the v7 re-solve; the resume finished the census, F3, F4/F5, the axis
  restatement, the saturation refusal, the banner line, tests. CORRECTED LEVERS (controller loop, shipped):
  L_share 0.5671522 (surrogate 0.5916735), L_chg 0.3744189 at the measured round trip (0.3810417 at eta 0.88),
  model levers at 14.6440 W 0.392073 / 0.314118, Gfc cross-check -1.09 % / +0.75 % vs the board's 0.4165286.
  lambda 0.423 -> 0.4673 (band [0.39, 0.59]); RHO 2.364 -> 2.140; terminal price 2.792 -> 2.528; alpha 0.134041
  -> 0.142475 (+6.29 %; model window [0.1275, 0.1592]). Live picks unchanged (2 / 6 / 14; log-alpha midpoints).
  Saturation census on campaign I: 61 ticks of 4.68 M (fw26-clamp-sweep 60, peak 24.08 W; scp-inrush 1, 38.28 W)
  - neither hydrogen-scored; the knee IS inside the firmware's reach. Bands restated on Run-window deltas
  (delta_min/max + sample_state_in (2,)): ftp75 5050 (0.0218, 0.0363) -> (0.0304, 0.0506), socband (0.0326,
  0.0489) -> (0.0426, 0.0638), sdpftp (1.49e-2, 2.49e-2) -> (2.61e-2, 4.36e-2), the dp band the union; the
  ftp75c family deliberately NOT restated (no disarm-release / inhibit model; provisional). xfail 1 retired (the
  ftp75-dp rail windows re-derived: the H-20 table opens at 0.85), xfail 2 (the mpc cross-stimulus envelope)
  stays. Suites: run_hil_suite 733 / 1 xfail, sdp_ems_solver 102, sdp_alpha_sweep 77, ems_walk 76, hil_plant_sim
  803 / 3 xfail, mpc_ems 175 / 1 xfail; nine new tests. Stdlib subset not run by A' (the venv is in the primary
  repo) - the orchestrator runs it.
  **BLOCKER:** the re-solved v7 at alpha 0.142475 does NOT certify (alpha 6.7 % above the walked admission
  window [0.0882, 0.1335]: F1 raised alpha while F2 raised the walked share lever) and hil_plant_sim REFUSES to
  bind sdp-v7 to the frontier role; `lever-measured` certifies (0.134110, 46 cells) but prices alpha in Gfc grams.
  Both artifacts defective in one direction each; three strict xfails record it. Also pinned-not-smoothed: v7's
  charge cells 46 -> 140 (47 SoC rows, bins 0-2, all below target); the MPC 61 s Gate-1 band missed by 5.6 %
  (0.005281 vs 5e-3: the lower terminal price drops the cruise command onto the 0.15 rung) - xfail, gate not
  widened. The v7-vs-v6 frontier re-check at the new band not run (v7 unbound).
- **D-9 (~09:35): the frontier SDP REVERTS TO v6 for campaign II** (A's reversal path: certified, binds, 0 charge
  cells as shipped; its alpha is in the retired unit - the campaign measures the board's H-20 levers, which is
  what the alpha ruling needs). v7 stays in the tree as the record. Operator rulings queued (WORK_QUEUE 0g): the
  certificate / alpha basis under a convex map, the 140-cell census, the Gate-1 terminal price. The D-8 fix pass
  carries the revert plus the seven lens-2 items.
- **D-8 landed d753237 (~10:15, 30 min; not pushed):** D-9 applied - the frontier SDP is sdp-v6 (the three bindings,
  frontier_eligible swapped, banners, the ems-sdp h2 label re-cited to v6's walk 1.61093e-2 g; v7 registered,
  frontier-ineligible, its certificate failure in the role note; the three xfails now live tests + a D-9 pin;
  dry-run builds the sdp legs on v6; 0 hydrogen bands off the Run-window delta kind; picks 2 / 6 / 14 stand).
  HIGH closed: joint_peak_held_down opens at 16.3 s with a disjointness test; the sdpx widening restated; 0f-2
  re-pointed at pre_bt_release / pre_fc_release; the R_f identity restated as "blind to cuts by construction";
  1.3237 A prose (and G's 1.3243 A EXCEEDS the acceptance by 0.045 % - the old "cleared by 0.015 %" read
  backwards); both census lines labelled preceding-row / own-row; the "28 dark pairs" claim corrected in
  CLAUDE.md by the orchestrator. Suites: run_hil_suite 734 / 1 xfail, ems_walk 76, mpc_ems 175 / 1 xfail,
  hil_plant_sim 807; stdlib 2476 / 96 / 1 xfail. New wall-clock-sensitive test:
  test_the_roll_slice_overshoot_is_one_chunk_not_one_item (fails under two concurrent pytest processes).
  Orchestrator suites running on the final tree; push + campaign II next.
- **Phase B CLOSED at db9b146 (~10:50):** the orchestrator's serial suites on the final tree - stdlib 2476 / 96 /
  1 xfail; numpy 3245 / 18 / 2 xfail with two stale pins re-derived (the report-analysis registry test expected
  v7 as frontier - D-9 makes it v6; the ems-sdp eq-H2 pin scales with lambda 0.423 -> 0.4673 exactly); pushed.
- **CAMPAIGN II LAUNCHED 09:57:15** from `DC-Balancer-II` at db9b146, `--with-ftp75 --with-ftp75c --with-alpha`,
  report `HIL Results/hil_report_20260909_095715`, log `scratchpad/campaign_II_20260909_095715.log`. The first
  campaign scored on the H-20 map; the first board measurement of the H-20 levers (the three alpha legs);
  every hydrogen band provisional and calibrated by this campaign (D-6); the frontier SDP v6 (D-9); fresh
  matched-DP records at the tool pass. tools/ edit-frozen. LIVE analysis with the TWO-AGENT CAP; completion is
  read from results.json meta.partial. Budget after II: 3 of 5 remain; campaign III conditional.
- **Campaign II interim (10 of 75, ~10:45): 7 analyzed, all PASS correct; the H-20 era reads as the handoff
  predicted.** A0 accrues from State 0 (66.7 % of charge-cruise's whole-run figure, 84 % on Idle-only runs);
  h2_run_g reproduces the Run-window delta bit-identically; the unscored Gfc bridge column reproduces campaign I
  to -0.05 % on sag / vbso (the plant is otherwise unchanged); every non-hydrogen anchor repeats (arm cut
  0.057631293 A to 16 digits; k_d 4067/717; window-to-latch -578 ppm; UV dwells 18.4 / 19.7 ms); the board
  carried campaign I's last replay latch across the host reboot (never power-cycled; cleared at 0.502 s).
  charge_edges_safe scored F1's gate on charge-cruise; max_tick_overrun_ms 2.6-4.8 ms. h2_saturated_ticks = 0
  on charge-cruise for a measured reason: saturation is on STACK power and the charge ramp sags the bus, so
  the 1.40 A latch sits at 92.8 % of P_MAX (doc item: restate the saturation expectation on stack power).
  comm-loss the standing artefact; drive SKIP. Two-agent cap holding (opening four + regen trio Sonnet,
  charge-cruise Opus).
- **Campaign II interim (21 of 75, ~11:30): 16 analyzed, all PASS correct; one FAIL (ems-dp-replay's 0.95 A FC
  rail floor, from the retired table's 0.75 rail - under adjudication); the three alpha legs PASSED including
  their provisional Run-window bands** (greedy 0.006123 g / dSoC -0.00503 vs the corrected walk 0.0059; cal
  0.007066 / -0.00449 vs 0.007111 / -0.004472 - within 1 %; charge 0.01763 / -0.00043) - the FIRST BOARD MEASUREMENT
  OF THE H-20 LEVERS is being computed. ems-sdp PASSED every check for the first time since the aux era (v6
  bound; the provisional band passed). The Gfc bridge reproduces campaign I to < 10-600 ppm on every leg; A0 is
  29-84 % of a run's hydrogen depending on load; the scp-inrush cut bit-identical a fifth campaign; F1's gate
  scored on charge-cruise and soc-band. Suite items queued: plumbing-only hydrogen floors (no discrimination),
  the saturation label (bus watts under a stack label), the 0.498 A FC_CHARGE cut outside the census.
- **CAMPAIGN II HEADLINE (25 of 75, ~12:10): THE H-20 LEVERS ARE MEASURED ON THE BOARD.** Run-window L_share
  0.5656 / L_chg 0.3845 SoC/g (walk 0.5672 / 0.3744: +0.3 % / +2.7 %); ratio 0.680, NOT the charger round trip
  0.801 - the eta identity is retired for every alpha construction under the convex map (WORK_QUEUE 0g-1's basis
  question is answered by measurement); lambda from the cal-charge lever 0.4799 SoC/g, inside the shipped band
  [0.39, 0.59] and +2.7 % above the provisional 0.4673 (the share construction 0.7059 is outside the band: the
  board favours the cal-charge lever). A0 cancels exactly (stack-on equal to 0.4 ms across the three legs).
  L_share carries +/-2 % from the SoC column's 1e-5 quantization. The charge leg's Run-median stack power
  14.635 W = the H2_BASIS_REF point 14.644 W to -0.06 % (measured). ems-sdp: v6 played (sidecar sha), Gfc bridge
  +43 ppm, codes byte-identical, board -3.2 % vs the walk (calibration). ems-dp-replay's FAIL is a stale floor:
  the H-20 table commands a 0.625 drain rail (board tracks it to 1.4e-4) and now opens a 2.5 s charge window;
  four suite items queued. 24 runs analyzed, zero board defects, F1's gate scored clean on every window so far.
- **Campaign II second headline (28 of 75): THE MPC's PLAN INVERTED POLARITY UNDER H-20.** ems-ftp75-mpc:
  the modal command moved from 0.15 (campaign I: 149 246 ticks) to 0.85 (112 964; nothing above 0.50 in campaign I,
  nothing below 0.325 now), FC coulombs 54.3 -> 100.9 C (+86 %), pack drain -0.0128 -> -0.0065 SoC; the same two
  stops (125.10 / 332.19 s, to ~15 ms) re-arm FUEL-CELL-ONLY on the 0.85 rung where campaign I re-armed battery-
  only on 0.15. The prediction FAIL is the pre-classified HOLD gap, now on FC-selected arms (largest unarmed
  error 0.299 under the 0.30 bound). Cause not separable from the board: the terminal price 2.140 g/SoC vs the
  convex stage cost with A0 at 47.5 % of the window's hydrogen (an offline A/B decides it - operator item). The
  MPC's terminal price is re-based at 14.644 W while this leg's Run-median stack power is 4.54 W (the FTP-75
  legs run at 3.4-4.5 W; ems-sdp at 14.6 W) - a per-leg reference is the design question. FTP-75 5050 / socband:
  the first two FTP-75 bands calibrated (board 1.3-1.5 % under the corrected walk); the Gfc bridge exact / 277 ppm.
  27 analyzed, zero board defects.
- **Campaign II interim (31 of 75): THE DP BOUND MOVED THE SAME WAY AS THE MPC.** ems-ftp75-dp's regenerated
  H-20 table solves to share_min 0.5375 / share_max 0.85 (2358 of 3501 stage rows at 0.85, never 0.15; campaign I's table
  visited 0.15 on 87 608 ticks) with zero charge stages - the polarity inversion is the DP's answer too, so it is the
  convex map's economics, not an MPC defect (the A/B item stands, its expected answer narrowed). Consequence: the
  chatter control case (a 100-tick 0.15 visit does not wind the PI through the rail) has no stimulus this campaign.
  ems-ftp75-sdp: the r-based chatter confirmed a SECOND campaign - 78 whole-run FC_BUS falls IDENTICAL to campaign I
  (69 in-window = window phase), same class on every axis (cmd 0.1500, sel_armed 0, mdac_fc railed, i_cut max
  0.2329 A, dwell <= 11 ms), no new class, FC_CHARGE never HIGH; the firmware ruling item is unchanged. A0 is 66 %
  of ftp75-sdp's Run-window hydrogen and 50 % of ftp75-dp's: on the FTP-75 family the bands discriminate on one
  third to one half of the measured mass. 29 analyzed, zero board defects.
- **Campaign II interim (36 of 75): F1 CLEAN ON ALL FIVE COMPRESSED-CYCLE LEGS A SECOND CAMPAIGN, zero UV_BUS.**
  Disarms at 67.205-67.228 s from both arm states (battery-only: FC_BUS re-closed 0.95-1.0 ms later, V_bus flat; FC-
  selected on ftp75c-sdp and twice on ftp75c-mpc: REGEN drops and FC_CHARGE opens on the SAME tick with FC_BUS already
  HIGH, 0 source-less ticks, <= 78 mV); every 171 s window one commander period (19.1-20.0 ms). socband still charges
  449.6 mC (I 447.0). ftp75c-mpc inverted its plan like ftp75-mpc (0.85 modal, no 0.15 rung; FC-selected 91.7 % of
  the run; 70.5 % armed = campaign I to 0.1 pp with the SOURCE flipped); its FAIL is the HOLD gap on FC-selected arms
  (the delivery-table HOLD branch must be source-aware) and its h2 band now passes on real FC current. A0 is 74-88 %
  of the compressed cycle's Run-window hydrogen: the ftp75c bands discriminate on ~15 % of the mass, and their walk
  citations are still Gfc-era (suite item). The ftp75c frontier reads 0.9671 vs reference / 0.9693 vs BOUND - the
  regenerated in-band DP never leaves the battery-only arm while the SDP rides FC-only for 64 s; the DP solve has no
  selector, so the bound arm is not a bound on this cycle (tool-pass item, not a board finding). One agent's F1 mechanism
  (selection persisting to 171 s) was refuted from the transition list and corrected in the ledger. 34 analyzed, zero
  board defects.
- **Campaign II third headline (42 of 75): THE 61 s CYCLE INVERTED TOO, AND THE eq-H2 TIE IS BROKEN.** ems-mpc /
  -det / -single: the plans' floors moved 0.15 -> 0.325 / 0.4125 / 0.4125 with 0.85 rungs on every leg; -det and -single
  ARM FC-ONLY AT RUN ENTRY (the first entry-arm FC selections on this cycle) and all three RE-ARM FC-only at the 54 s
  coast-down where campaign I re-armed battery-only (instants repeat to <= 12 ms, the SOURCE inverted). -single committed
  the FIRST EXACT-1.0 stages on the board (4 FC-only, 0 BT-only; campaign I 18 BT-only), executed as fw v25 latch cuts at
  0.115-0.428 A with clean restores. ems-mpc's FAIL is the HOLD gap on an FC-only hold (the fix must cover both
  polarities). All three h2 bands pass as CALIBRATION with the board 17-21 % UNDER the corrected walk (the -25 % lower arm
  is what admits them). eq-H2 (L_share 0.5656): det 0.014790 < single 0.014807 < mpc 0.014962, a 1.16 % spread against
  campaign I's 0.13 % tie, in the reverse order. sdp-cross / sdp-braking: PASS with the re-pinned windows (flip 36.25 s,
  2.25 s inside); SoC-threshold events on the sdp-v6 legs carry 1-3 s of cross-campaign phase (windows 2-3 s earlier,
  braking's 20.6 s re-arm absent) while dwells and periods repeat - point-pinned checks on those legs need windows.
  ems-mpc-cross RE-RUN SURVIVED (196 s, worst gap 13.7 ms vs the 314 ms blackout) - under analysis. 40 analyzed, zero
  board defects.
- **Campaign II interim (48 of 48 scenario legs analyzed; replays running):** the tail confirmed (joint bound's
  fourth reading 1.2772 A; clamp-sweep the first leg above the H-20 knee, 63 ticks unscored; charge-to-full's F1 window
  +39.6 ms = two periods with V_bus min 15.7342 V bit-identical; staircase FC cut latency 11.2 ms host jitter). Close-out
  drafts written in the scratchpad (FINAL SUMMARY, HIL_SUMMARY, the addendum paragraph) with placeholders for the replay
  audit and the tool pass; WORK_QUEUE 0h (8 rulings + 10 fix items) committed; memory `h20-plan-polarity-inversion`; the
  transition-list rule folded into hil-conventions. Zero board defects.
- **Campaign II COMPLETE (11:39:44; wall 1:42:29): 69/75, 1012 checks; 27/27 replays; 6 FAILs = comm-loss (the standing
  artefact, ramp bit-identical) + the five classified. INCIDENT: the first tool pass ran from the PRIMARY worktree, which is
  on the operator's branch at phase A (cecfc20) - its EMS comparison priced eq-H2 at the phase-A lambda 0.410 and lacked the
  phase-B report changes. Correction: rerun from DC-Balancer-main (phase-B tools = db9b146); rule: the tool pass and the
  matched-DP solve run from the worktree whose tools scored the campaign, never from the primary. The pass also found NO
  cached matched-DP solve for any of the 26 EMS rows (the re-solves were held through campaign I; the H-20 solve is a
  multi-hour background job to run after the audit, from main so the dp_db records commit) and a stale Gfc-integrator note
  in the matched-DP section. Replay audit dispatched against the reorganized subfolders.
- **Campaign II fourth headline (tool pass, lambda 0.4673): THE CONVEX MAP SEPARATES THE STRATEGIES.** On the 61 s cycle the
  report-stage eq-H2 vs the soc-band reference spreads 15 % - mpc-single 0.9466, mpc-det 0.9472, mpc 0.9538, alpha-cal
  0.9618, dp-replay 0.9772, sdp-v6 1.0949, alpha-charge 1.1058 - where campaign I (linear law, lambda 0.41) had six
  strategies within 0.47 %. The v6 frontier SDP reads 1.1204 vs the dp-replay bound while the MPC family sits 3 % UNDER
  it: the SDP's FC-only 0.85 clamp costs more hydrogen than its smaller drain credits at this lambda, and an in-band DP
  table is not a bound against a selector-aware live strategy (the ftp75c structure again). This is the thesis motivation
  measured on the board: a strategy ranking that is degenerate under a linear map and not under the convex one. Caveat:
  whole-run h2 (A0 x t_entry, ~0.2 mg per leg), no matched-DP solve yet, every band provisional (D-6).

### MORNING DIGEST - 2026-09-09 (phase B of the H-20 map + campaign II, the first H-20 campaign)

**Asked vs delivered.** Asked: continue the overnight campaigns with an adjusted plan using the new H2 estimates, on the H2
session's trigger (phase B before any campaign). Delivered: phase B (levers, alpha, the walk's real share controller, the suite
on Run-window hydrogen, two reviews, D-3..D-9), then campaign II `hil_report_20260909_095715` (69/75, 1012 checks, 27/27
replays, wall 1:42:29, zero board defects), fully analyzed (23 ledger sections, 13 scenario agents + 1 replay audit under the
two-agent cap, no host stall), tool pass from the phase-B worktree, FINAL SUMMARY + HIL_SUMMARY, CLAUDE.md addendum (with a
rotation to archive range 11), WORK_QUEUE 0h (9 rulings + 12 fix items), memory, conventions and skill additions, all pushed.
Budget 2 of 5 used; campaign III NOT run (the fix queue and the operator rulings gate it - see below).

**Headline findings** (ledger sections in parentheses):
1. The board's H-20 levers L_share 0.5656 / L_chg 0.3845 SoC/g, ratio 0.680, lambda 0.4799 (sec 7).
2. Every plan inverted polarity under the convex map - the MPC on all three cycles AND the regenerated DP tables; FC-only arms
   and re-arms, the first exact-1.0 commits; the eq-H2 tie broken (secs 11, 13, 16, 18, 19).
3. The convex map separates the strategies: 61 s eq-H2 spread 15 % (v6 SDP the expensive one at 1.0949; MPC family 3 % under the
   in-band DP bound) where campaign I tied them within 0.47 % (FINAL SUMMARY, tool pass).
4. F1 clean a second campaign on every trigger, zero UV_BUS (secs 14, 15, 16, 17, 20).
5. The FC minority chatter confirmed, 78 falls identical (sec 12); its DP control case lost its stimulus (sec 13).
6. Campaign I's replay headline (the five MDAC-saturated entries fell) was a metric mismatch - corrected in both records (sec 23).
7. A0 is 33-88 % of Run-window hydrogen on the low-demand legs; stack medians 14.6 / 8-10 / 2-5 / 1-2 W by family (FINAL SUMMARY).

**Reversible decisions (one-commit undo each):** D-3..D-9 of the phase-B round (in this log above) stand; this campaign added
none. The two 2026-09-03 addenda were rotated to the archive (range 11) to keep CLAUDE.md under the size limit - revert the
CLAUDE.md commit to restore them inline.

**Rulings needed (WORK_QUEUE 0h items 1-9):** the polarity inversion (terminal-price A/B, ladder endpoints); the chatter
firmware fix; lambda 0.4799; a per-leg H2 basis; the socband reference charging; the v7 alpha basis with board levers; the ftp75c
bound arm; the v6 frontier role now that v6 measures as the expensive strategy; bench items.

**Bench list for today:** the staircase FC cut latency (a bench log); the AD5443/OPA197 DMM measurement; encoder revs 2-4 remain
HIL-invisible.

**Running in the background after this digest:** the H-20 matched-DP solve for campaign II's 26 EMS rows (`--matched-dp solve
--matched-dp-allow-long` from DC-Balancer-main; hours; the dp_db records to be committed when it ends - if this session is
gone, `git status tools/dp_db` in DC-Balancer-main shows them).

### Retrospective - 2026-09-09

**Worked:** the two-agent cap (48 scenario legs, 13 agents, worst tick gap 20.5 ms, no stall); holding clean legs for their
pair; pre-writing every brief and every close-out skeleton during the replay half (the post-completion path was tool pass ->
audit -> fill placeholders, ~40 min); the orchestrator spot-check on the transition list (caught a wrong F1 mechanism before it
entered the ledger); adversarial audits that re-read the previous campaign's arithmetic (the MDAC metric mismatch).
**Failed, with the correction:** guessed clock labels in the interims (rule: mtimes only); the first tool pass from the wrong
worktree (rule: run from the worktree whose tools scored the campaign); an agent's lever comparison across constructions
(rule: name the construction in the brief); the bash heredoc trap three more times (rule: Write tool or a script file).
**Economics:** ~14 agent dispatches for 75 runs; phase B ~11 h wall including the 5 h reboot loss; campaign II 1:42 wall + ~2 h
analysis + ~1 h close-out.

- **Matched-DP solve done (after the digest):** (H-20 re-solve, 26 rows, residuals <= 2e-6 except sdp-braking -6.3e-4 whose target sits above the start SoC; 4-685 s each).** Run hydrogen vs its delta-SoC-matched H-20 bound: dp-replay legs +0.2 / +0.2 / +0.8 % (the plant vs the stage cost - the retired law's 0.09-0.80 % BELOW bias is gone, runs now land ABOVE); MPC legs +0.2 to +1.2 % (mpc-cross -0.2 %); hold-5050 +0.3 / +0.6 / -0.6 %; alpha-cal -0.1, greedy +0.2, charge +1.2 %; the SDP v6 / socband legs 2.4-7.5 % ABOVE their bounds (ems-sdp +6.0, sdp-braking +7.5, sdp-cross +5.4, ftp75-socband +4.5, soc-band +2.4, ftp75-sdp +1.5 %; the ftp75c family +0.1-0.5 %). The matched axis says the same as the eq-H2 axis: under the convex map the v6 SDP's FC-only clamp and the socband's charge windows are the expensive behaviours; the MPC family tracks its bound. Records in tools/dp_db (27 files, committed).

## SESSION 2026-12-01 (night) - round-20261201-2: the fw39-bench firmware fixes

**Mandate (Ricky, verbatim):** "The logs of the first test run are in. Review the results and the resulting follow up
items, and begin an overnight round on the firmware fixes". Scope as read by the orchestrator: the two firmware items the
fw39-bench plan analysis raised (`logs/plan_fw39-bench_20261201_203437/PLAN_SUMMARY.md`), WQ-073 Look-Ahead Fallback
Unlatch and WQ-080 Run Log Preallocation, as fw v39 revisions (`FW_VERSION` stays 39). No HIL campaign, no flash
(each flash needs Ricky's approval). The tooling follow-ups WQ-081 Emulator Node Clock and WQ-082 Bench Plan Validity are
not firmware and stay queued. Start commit `67262db` (the claim).

- Pipeline (away mode): one Opus implementer per item in its own worktree (`.claude/worktrees/wq-073`, `wq-080`), writing
  its own tests in `test/test_wq073.h` / `test/test_wq080.h`; then an Opus safety lens and a Sonnet correctness lens on
  each diff; fixes routed back to the implementers; serial integration on main with all four test targets, two Teensy
  compiles and one self-review on the combined diff.
- Decision numbers reserved: D-149 (WQ-073, if needed), D-150 (WQ-080 end-of-preallocation behaviour).

- 22:08-22:53 (claim to queue-close commit times): both implementers reported done-with-deviations; four reviewers (Opus safety, Sonnet
  correctness per item) found no HIGH and no behavioural bug. Adjudicated: WQ-080 eight fixes accepted (per-type
  reservation after the safety lens showed the 'R' profile start opens with a live motor command; busy-gated Run-exit
  finish; 'L' cap acknowledgement; fault overrides reason 9; rlog_err 5); WQ-073 three deferral-term tests and comment
  fixes accepted, the leaky count REJECTED (it changes the D-146 rule Ricky delegated; parked) and an ff_bits hold bit
  DEFERRED (BLG bit semantics; parked). Orchestrator follow-throughs: decoder close reason 9, HIL rlog_err name, HIL tool
  comments. One incident: a stray `python -` heredoc in a Bash call hung the REPL for 120 s (stopped; the rule "scripts by
  path, never a heredoc into an interpreter" held everywhere else).
- Merge: three keep-both conflicts and one ledger row spliced from two insertions at the same offset. Combined main:
  run_tests 6490 / bench 932 / hil 6773 / encoder 51, 0 failed, 0 warnings; Teensy 4.1 0 warnings (HIL flags code
  338792 B, bench flags 322344 B); tools stdlib 2962 passed / 101 skipped / 2 xfailed, numpy 3742 passed / 1 skipped /
  3 xfailed. Self-review of the combined diff: no correctness or safety finding (three LOW notes, parked).

### MORNING DIGEST 2026-12-02 (round-20261201-2)

**Asked:** review the fw39-bench results and follow-ups, and run an overnight round on the firmware fixes.
**Delivered:** WQ-073 Look-Ahead Fallback Unlatch and WQ-080 Run Log Preallocation, both merged on main as fw v39
revisions, PENDING FLASH, each returned `blocked:owner-machine` for its hardware check. New item WQ-083 Lookahead
Fallback Ramp Leg (the HIL leg WQ-073's acceptance needs). WQ-081 Emulator Node Clock and WQ-082 Bench Plan Validity
(tooling) were not run.

**Decisions to ratify (Claude (proposed), one-commit undo each):** D-149 Fallback A_ref Hold (hold only a_ref; undo =
revert 8ba4666's hold lines, which leaves the fw v38 reset at the clear); D-150 Log Preallocation End (stop sampling at
the cap; undo = revert 77d3856 and f7c8ed5).

**Bench / HIL list:** (1) approve and flash the HIL Teensy from main; run WQ-083 once built; (2) bench Teensy flash from
the laptop, then `fw39-bench` with a fresh card: step `ftp75-ff` must show `loop_period_max_us` < 1 ms in Run past the
first second and a 2000 us mean drive tick, and every 22-byte step after a 33-byte step must log `ff_bits` without
bit0; read the 64 MiB `openMs` from 'K'. (3) Recharge the pack before live FTP-75 steps (7.84 V at rest last run).

### Retrospective - 2026-12-01 night

**Worked:** two disjoint firmware items in parallel worktrees with per-item test headers (`test_wq073.h`,
`test_wq080.h`) kept the merge to append-only conflicts; reserved D- numbers per item avoided a numbering collision;
the safety lens's live-motor finding (the 'R' open) changed the design, not just a comment.
**Failed, with the correction:** the heredoc-into-interpreter trap once more (rule stands: Write tool + script path).
**Economics:** 2 implementers + 4 reviewers + 2 fix rounds; about 45 min from claim to the queue close (commit times).
