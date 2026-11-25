# adjudication — project specifics (DC-Balancer thesis repo)

<!-- Read by the `adjudication` skill and both briefs before every adjudication. SKILL.md and
briefs/ are the kit's generic files and are refreshed by the kit installer. Filled 2026-11-23: the
operator ruled that the overnight session's "decision pairs" are replaced by this skill
(docs/work_queue_migration_plan_2026-11-23.md section 4.4). The overnight decision types in
section 3 were confirmed by Ricky on 2026-11-24 (D-117 Adjudication Decision Types). -->

## 1. Owner

- **Owner:** Ricky. The repo's records call him "the operator". Replace `<owner>` in the
  attribution strings with "Ricky".

## 2. Calling sessions

| Session | Decisions it may adjudicate |
|---|---|
| Orchestration session (`work-queue-run`, `orchestrated-feature`) | The build decision types of section 3 (first three rows) |
| Overnight session (`overnight-autonomous-session`) | Every decision type of section 3 |

## 3. Eligible decision types

| Decision type | Where the rule is | Spec in the bundle | Conservative option | Reversibility (how it is undone at review) |
|---|---|---|---|---|
| Borderline scope reading inside an item (whether a change that the item implies but does not name is part of it) | The item's Scope and Out-of-scope lines; `work-queue-run` section 4 | The verbatim item text | The narrower reading; the remainder becomes a proposed follow-up item | The commit is reverted, or the follow-up item is run |
| Whether an agent's deviation stays inside the item's scope | The item's Scope line; `BRIEF_RULES.md` | The verbatim item text and the agent's report block | Outside scope: the deviation is reverted or raised as a follow-up item | The deviation is re-applied, or the follow-up item is run |
| Whether the agent-verifiable half of an item's acceptance is met | The item's Acceptance list; `work-queue-run` section 4 | The verbatim item text | Not met: the item stays open | The item is re-dispatched or archived at review |
| Classification of a HIL FAIL as board defect, sim artefact or scoring-side (accepted 2026-11-24, D-117) | `.claude/skills/hil-agent-analysis/references/hil-conventions.md` | The FAIL's ledger entry, the run artefacts it cites, and the scenario spec | Board defect (unclassified) | The ledger line is re-classified at review |
| Stop, continue or re-run a campaign within the authorised budget (accepted 2026-11-24, D-117) | The overnight mandate in `OVERNIGHT_LOG.md`; `overnight-autonomous-session` | The mandate text, the budget used, the last campaign's headline | Stop | The campaign is run in a later session |
| A tooling or scoring design choice inside an approved fix item (accepted 2026-11-24, D-117) | The item's Scope | The verbatim item text and the measured numbers | The narrower change; the remainder becomes a follow-up item | The commit is reverted |
| Calibration of a provisional band from a campaign measurement (accepted 2026-11-24, D-117) | `overnight-autonomous-session`, "Scenario/check design rules" | The band, its `provisional_note`, the campaign measurement | Keep the band provisional | The pin commit is reverted |

Practices kept from the overnight decision-pair protocol (2026-08-31 to 2026-11-04):

- Skip the adjudication when a measurement has already given one clear outcome, and log the reason
  (SKILL.md section 2 condition 2).
- Every adjudicated row carries a one-commit reversal path in its Basis column.
- Report a disagreement between adjudicator and adversary as data in the record: it can expose an
  unverified hardware assumption (the opposite readings of the Ag105 MPPTD semantics did).
- Read a verifier's consequence separately from its mechanism: severity follows the measured
  consequence.

## 4. Additional never-eligible decisions

These stay escalations to Ricky, logged as `Claude (proposed)`:

- firmware safety constants and electrical limits (fault thresholds, dwell latches, current
  ceilings);
- the power-path sequencing rules of `CLAUDE.md` section 2 and the back-feed rule;
- any flash of a board, and any change to the `.ino` build flags as committed;
- a change to `FW_VERSION`, the telemetry or command packet layout, the BLG layout or the HIL frames;
- the IO CSV, the PSCAD files, and board or footprint files;
- an operator ruling recorded in `CLAUDE.md`, `docs/DECISIONS.md` or `LAYOUT_DECISIONS.md`;
- a PCB order gate or any purchase;
- widening a scoring threshold or band (bands are re-derived from the mechanism, never widened);
- the closure of a legacy-queue entry (migration of 2026-11-23).

## 5. Registers and record file

| Role in the skill | File in this repo |
|---|---|
| Decision register | `docs/DECISIONS.md` (shared `D-` numbering with `LAYOUT_DECISIONS.md`; take numbers from `scripts/wq.py next`) |
| Record file | `docs/ADJUDICATIONS.md` |
| Unattended-run summary file | The newest morning digest in `OVERNIGHT_LOG.md`; each overnight adjudication gets one line there naming its `D-` row |

## 6. Attribution names

- **Adjudicated:** `Claude (adjudicated)`.
- **Ratified:** `Claude (adjudicated) → Ricky accepted`.
- **Parked:** `Claude (proposed)`, with the adjudication record in the Basis column.
