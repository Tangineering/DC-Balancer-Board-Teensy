# Migration of the planning system to the work-queue kit

- **Date:** 2026-11-23
- **Source kit:** `D:\Code\_Templates\work-queue-kit` (five skills, `scripts/wq.py`, ten templates)
- **Status:** executed 2026-11-23 on branch `wq-kit-migration` (section 11 records the execution).

## 1. Scope

This document defines the migration of the repository's planning system to the work-queue kit. It
covers the queue, the archive, the decision and question registers, the five kit skills, the three
`PROJECT.md` files, and every repository file that refers to the current queue. Firmware, HIL
tooling and board files are outside the scope of this document, except where a file cites the
queue by section.

## 2. Current system

### 2.1 Planning documents

The repository keeps outstanding work in `WORK_QUEUE.md` at the repository root (1383 lines). The
file is organised as dated sections (`0` to `0m`, `1` to `7d`) that each record one round. A
section mixes context prose, operator rulings, `- [ ]` / `- [x]` checklist entries, numbered
entries and inline "Shipped" sub-sections. A count on 2026-11-23 gives 50 open checklist
entries, 32 closed checklist entries and approximately 60 numbered entries without a checkbox.

The decisions of the project live in five places:

- `hardware/charger_evm_r8/LAYOUT_DECISIONS.md`: PCB decisions `D-01` to `D-97`, proposed changes
  `P-nn` (section 10) and numbered `TODO(verify)` items (section 11).
- `OVERNIGHT_LOG.md`: per-session decisions `D-1` to `D-9`, renumbered from 1 in each session.
- `CLAUDE.md` status addenda and `docs/claude-md-archive.md`.
- The auto-memory files `operator-rulings-*.md` (seven files).
- Inline "Rulings" sub-sections of `WORK_QUEUE.md` (for example sections `0c`, `0e`, `0h`).

### 2.2 Skills that touch planning

The repository already has customized versions of two kit skills:

- `.claude/skills/orchestrated-feature/SKILL.md` (198 lines): the original from which the kit's
  generic version was distilled. It holds firmware-specific stages, the two review-lens pairs and
  the failure-mode table.
- `.claude/skills/owner-review/` with a `PROJECT.md` that maps three work areas (charger PCB,
  charger design document, firmware/HIL) to their own registers.

Four further skills read or write the queue: `overnight-autonomous-session`, `hil-agent-analysis`
(its `references/hil-conventions.md`), `rosbag-agent-analysis` and `benchlog-agent-analysis`.

### 2.3 External references to the queue

45 tracked files outside `HIL Results/` and `.claude/worktrees/` cite the queue. 14 of them are
Python files under `tools/`, which cite section anchors in comments and docstrings (for example
`WORK_QUEUE 0f-15`, `WORK_QUEUE 0g-1`). The most-cited anchors are `0j`, `0f`, `0f-2`, `0f-15`,
`0h`, `0d` and `section 1`.

## 3. Differences between the kit and the repository

Table 1 lists each kit convention, the repository practice that conflicts with it, and the
adaptation that this plan applies.

**Table 1.** Kit conventions and repository adaptations.

| Kit convention | Repository practice | Adaptation |
|---|---|---|
| Queue at `docs/WORK_QUEUE.md`, one `WQ-NNN` item per unit of work | Root `WORK_QUEUE.md`, dated round sections with checklists | Freeze the root file as a legacy record; build `docs/WORK_QUEUE.md` from a triage (section 5). |
| Closed work in `docs/WORK_COMPLETED.md` with eight fields | "Shipped" sub-sections and `[x]` entries inline | Do not back-fill historical entries. `WORK_COMPLETED.md` starts empty, with one pointer to the legacy file and to `docs/firmware-versions.md`. |
| One repo-wide `D-nn` register | PCB register already uses `D-01` to `D-97`; overnight logs reuse `D-1` to `D-9` | One shared `D-` namespace: add `LAYOUT_DECISIONS.md` to the `NUMBERED` table in `scripts/wq.py` with kind `D`, so `wq.py next` returns a number above both files. `docs/DECISIONS.md` starts at `D-98`. Ruled by the operator 2026-11-23 (section 9, `Q-a`). |
| `blocked:owner-machine` for owner-only hardware | Four distinct physical environments | Use the `Env` field with four repository values: `bench` (vehicle Teensy, H-20, scope, DMM), `hil-rig` (HIL Teensy + Ethernet simulator host), `pi` (Raspberry Pi and its ROS 2 workspace), `any` (clean clone with MSYS2 g++ and the two Python environments). |
| `python scripts/wq.py` | Bare `python` is the Windows Store stub | Every `wq.py` command runs as `.venv_hil/Scripts/python.exe scripts/wq.py` (stdlib only). Record this in the `CLAUDE.md` snippet and in the `BRIEF_RULES.md` Environment paragraph of every brief. |
| Owner named `<owner>` | Records call Ricky "the operator" | Attribution strings use `Ricky` (`Claude → Ricky accepted`). Prose keeps "operator"; the snippet states that operator = owner. |
| Hub files: `.gitignore`, `CHANGELOG.md`, `CLAUDE.md`, `README.md` | `CLAUDE.md` is operator-written; `teensy_controller.ino` is one 10k-line file | Hub files: `README.md`, `PLAN.md`, `docs/firmware-versions.md`, `OVERNIGHT_LOG.md`, the five registers. `CLAUDE.md` is removed from the agent-editable hub list: agents put proposed `CLAUDE.md` text in their report. The one exception is the migration's own kit-integration edit (section 6 step 1). The `.ino` and `test/` are one ownership unit: two firmware items never run in parallel, and each firmware round bumps `FW_VERSION` once. |
| Adjudication for marginal delegated judgments | Overnight "decision pairs" (operator-prescribed, two models, identical prompt, synthesis by the orchestrator) | Replace the decision pairs with the `adjudication` skill (operator ruling 2026-11-23, `Q-c`). The overnight session becomes a calling session in `adjudication/PROJECT.md`, and its judgment types become eligible decision types (section 4.4). |
| `owner-review` registers: one queue, one decision log | Three work areas with their own registers | Keep the work-area table as an extension section of the new `owner-review/PROJECT.md`; the kit's register table becomes the "firmware/HIL/tooling" row. |
| Installer refreshes `SKILL.md` files | Two customized skills hold repository content | Extract the repository content into `PROJECT.md` before the installer runs (section 4.2). |

## 4. Installation

### 4.1 Preconditions

1. Do the migration on a branch `wq-kit-migration` from `main`.
2. Do not stage the uncommitted `teensy_controller/teensy_controller.ino` change or the untracked
   files that exist on 2026-11-23. Stage files by explicit path only.
3. Confirm that the open branches `claude/c04-drive-law-909c83` and `charger-sch-blocks` do not
   change `WORK_QUEUE.md`. A check on 2026-11-23 found no change on either branch.

### 4.2 Extraction before the installer

1. Copy the current `orchestrated-feature/SKILL.md`, `owner-review/SKILL.md` and
   `owner-review/briefs/session.md` to the scratchpad.
2. Diff each copy against the kit version.
3. Move every repository-specific line into the matching section of a new
   `orchestrated-feature/PROJECT.md` (kit template sections). Table 2 gives the mapping.
4. Re-shape `owner-review/PROJECT.md` into the kit template sections. Keep the background block,
   the "changes the orchestration session does not apply itself" list and the work-area table.
5. Keep the repository's brief form for PCB items (record lines such as "LAYOUT_DECISIONS.md
   section 11 item 14, D-41") as an example in `owner-review/PROJECT.md`, because the refreshed
   `briefs/session.md` is generic.

**Table 2.** Mapping of the current `orchestrated-feature/SKILL.md` into `PROJECT.md`.

| Current content | `PROJECT.md` section |
|---|---|
| Firmware file, test targets, `controller_design*/` generators, `tools/` | Code layout |
| `test` skill (four targets, MSYS2 g++, TMP/TEMP), Teensy compile, `self-review` skill, HIL fast set | Checks |
| Safety/sequencing lens and correctness/test-fidelity lens; data-integrity/contract lens pair for tooling | Model overrides (none) and a "Review lenses" note under Conventions |
| Writers of shared state (`chargingControl()`, State 99 drain, latch owners), BLG and telemetry layouts, `protocol-bump` | Integration-surface checklist |
| fw v4, fw v26-v30 governor and selector rounds as templates | Mechanisms to mirror |
| CLAUDE.md §2 sequencing rules, back-feed hazard, generated `*_coeffs.h`, `TODO(calibrate)` rule | Conventions and invariants |
| PSCAD files, IO CSV, `*_coeffs.h`, board files, `HIL Results/`, `logs/` | Protected paths |
| The nine-row failure-mode table | Failure-mode instances |

### 4.3 Kit installation

1. Run the installer:

   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\Code\_Templates\work-queue-kit\install.ps1 "C:\Life Ops\School\Thesis\DC-Balancer-Board-Teensy"
   ```

2. Confirm that the installer reports "kept existing" for `owner-review\PROJECT.md` and for the
   new `orchestrated-feature\PROJECT.md`.
3. Diff the refreshed `SKILL.md` files against the scratchpad copies. Confirm that each removed
   line exists in a `PROJECT.md` file or is generic kit text.
4. Edit the `NUMBERED` table in `scripts/wq.py` to add `LAYOUT_DECISIONS.md` with kind `D`. Write
   the row regex from the actual row form of that file, and verify it with `wq.py next`
   (expected result: `next D-98`).
5. Fill `docs/DECISIONS.md` attribution strings with `Ricky`.
6. Fill `adjudication/PROJECT.md` as section 4.4 specifies.

### 4.4 Adjudication project file

The decision pairs of the overnight protocol are replaced by the `adjudication` skill. Fill
`adjudication/PROJECT.md` as follows:

1. **Owner:** Ricky.
2. **Calling sessions:** add a row for the overnight session (`overnight-autonomous-session`)
   beside the kit's orchestration-session row.
3. **Eligible decision types:** keep the three kit rows, and add the overnight judgment types that
   the decision pairs settled. Table 3 gives the proposed rows. The operator confirms them in the
   first `owner-review` session of the migration.
4. **Never-eligible decisions (section 4):** firmware safety constants and electrical limits;
   the power-path sequencing rules of `CLAUDE.md` section 2; any flash of a board; a change to
   `FW_VERSION`, to the telemetry or command layout, or to the BLG layout; the IO CSV, the PSCAD
   files and the board files; an operator ruling recorded in `CLAUDE.md` or the registers; a PCB
   order gate; a widened scoring threshold.
5. **Record file and unattended-run summary:** `docs/ADJUDICATIONS.md` holds the record. Each
   overnight adjudication also gets a one-line entry in the `OVERNIGHT_LOG.md` morning digest that
   names the `D-` row.

**Table 3.** Proposed overnight decision types for `adjudication/PROJECT.md` section 3.

| Decision type | Where the rule is | Conservative option | Reversibility |
|---|---|---|---|
| Classification of a HIL FAIL as board defect, sim artefact or scoring-side | `hil-agent-analysis` conventions | Board defect (unclassified) | The ledger line is re-classified at review |
| Stop, continue or re-run a campaign within the budget | The overnight mandate and `overnight-autonomous-session` | Stop | The campaign is run in a later session |
| A tooling or scoring design choice inside an approved fix item | The item's Scope | The narrower change; the remainder becomes a follow-up item | The commit is reverted |
| Calibration of a provisional band from a campaign measurement | `overnight-autonomous-session`, scenario design rules | Keep the band provisional | The pin commit is reverted |

Three practices of the decision-pair protocol are kept, because the kit does not state them:

- Skip the adjudication when a measurement has already given one clear outcome, and log the
  reason. (The kit rule "do not adjudicate a decision that is not marginal" covers this.)
- Every adjudicated row carries a one-commit reversal path in its Basis column.
- A disagreement between adjudicator and adversary is reported as data in the record; it can
  expose an unverified hardware assumption.

## 5. Queue migration

### 5.1 Legacy freeze

1. Move `WORK_QUEUE.md` with `git mv` to `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`. Do not
   edit its body after the move.
2. Create a root `WORK_QUEUE.md` of fewer than ten lines. It states that the queue moved to
   `docs/WORK_QUEUE.md`, that the legacy file holds sections `0` to `7d`, and that
   `docs/WORK_QUEUE_CROSSWALK.md` maps legacy anchors to new IDs.

This keeps every existing citation resolvable. The 45 citing files, including the Python comments
under `tools/`, are not edited.

### 5.2 Triage

Each legacy entry gets exactly one disposition:

- **WQ item:** agreed, actionable work. Write it with the full kit template.
- **Q- row:** a ruling the operator has not given (for example rulings R1-R4 of section `0k`, F2 of
  section `0l`, the confirmations of section `0i` item 4).
- **I- row:** speculative work without an operator commitment.
- **Closed, superseded:** work that a later firmware version or ruling made obsolete (for example
  fw v28 tooling-mirror entries after fw v30-v38). The crosswalk names the superseding commit,
  version or `D-` row.
- **Closed, done:** a `[x]` entry or a "Shipped" record. The crosswalk names the commit.

Do the triage in three steps:

1. Dispatch three read-only Opus agents, one for each band: sections `0i` to `0m` (current),
   sections `0d` to `0h` (September HIL and governor era), sections `0` to `0c` and `1` to `7d`.
   Each agent returns a table: legacy anchor, one-line summary, proposed disposition, evidence
   (commit, version row, `D-` row or ruling), proposed `Env`, track, priority and size.
2. Verify each "superseded" and "done" claim against `git log`, `docs/firmware-versions.md` and the
   `.ino` before acceptance. A closure without evidence becomes a `Q-` row.
3. Send the proposed closures and every proposed `Q-` row to the operator in `owner-review`
   sessions. No legacy entry is closed without the operator's ruling.

Expected scale (estimate, not measured): approximately 120 legacy entries, of which 30 to 45
become WQ items, 15 to 25 become `Q-` rows, and the remainder close.

### 5.3 New queue

1. Write the triaged items into `docs/WORK_QUEUE.md` from the kit template, with verified anchors
   and an "Out of scope" line.
2. Give each item a name of 1 to 5 words.
3. Set the tracks, in shipping order: `firmware`, `bench`, `hil`, `ems`, `pi`, `tooling`,
   `charger-pcb`, `docs`, `thesis`.
4. Set `Env` from Table 1. A bench or HIL-rig item whose agent half is code splits its acceptance
   into an agent-verifiable list and an owner-verifiable list.
5. Write `docs/WORK_QUEUE_CROSSWALK.md`: one row per legacy anchor, with the disposition and the
   new `WQ-`, `Q-`, `I-` or `D-` ID with its name.
6. Run `wq.py check` and `wq.py next`.

### 5.4 Register seeding

1. **`docs/DECISIONS.md`:** add one row for each ruling that is still active in the seven
   `operator-rulings-*` memory files, the `CLAUDE.md` addenda and the legacy "Rulings" sections.
   Attribution `Ricky`; Basis quotes the source and date. Superseded rulings are not copied; the
   legacy file keeps them.
2. **`docs/OPEN_QUESTIONS.md`:** add the `Q-` rows from the triage. Each row names the WQ items it
   blocks.
3. **`docs/IDEAS.md`:** add the `I-` rows from the triage, status `parked`.
4. **Memory:** replace each `operator-rulings-*` memory body with a pointer to its `D-` rows, or
   delete the memory where the register now holds the ruling. Update `MEMORY.md` in the same step.

`LAYOUT_DECISIONS.md` keeps its rows, its `P-nn` proposals and its section 11 items. New PCB
decisions take their numbers from `wq.py next`. PCB work enters the queue only as WQ items that
cite those rows.

## 6. Reference updates

1. **`CLAUDE.md`:** the operator authorised the orchestration session (2026-11-23) to make the
   kit-integration edit, and only that edit. Insert the adapted snippet (Table 1 adaptations
   included) as one new section. Condense the snippet to approximately 30 lines so that the file
   stays under the memory-size limit without an addendum rotation. If the limit still requires a
   rotation, ask the operator first: a rotation is outside the authorised edit. Show the operator
   the diff of `CLAUDE.md` in the round report.
2. **`overnight-autonomous-session`:** replace "working WORK_QUEUE.md" with the `work-queue-run`
   round protocol (`wq.py claim` and `archive`). Replace per-session `D-1..D-n` numbering with
   `docs/DECISIONS.md` rows from `wq.py next`; the reversal path goes in the Basis column. Replace
   the "Decision pairs" section with a pointer to the `adjudication` skill and the three kept
   practices of section 4.4. The morning digest stays in `OVERNIGHT_LOG.md`.
3. **`hil-agent-analysis`, `rosbag-agent-analysis`, `benchlog-agent-analysis`:** replace "add to
   WORK_QUEUE" with "raise with `work-queue-add`"; findings that need a ruling become `Q-` rows.
4. **`owner-review/PROJECT.md` section 2:** point the firmware/HIL row at the kit registers.
5. **Code comments and design notes:** no change (section 5.1).

## 7. Verification

1. Run `wq.py check` and `wq.py next` with the `.venv_hil` interpreter. Both must pass.
2. Confirm that every legacy anchor cited in the 45 files has a crosswalk row:

   ```powershell
   rg -o --no-filename "WORK_QUEUE( section)? ?[0-9][a-z]?[-0-9a-z]*" -g "!HIL Results" -g "!.claude/worktrees" | Sort-Object -Unique
   ```

3. Run one pilot round on a size-S `Env: any` item (candidate: the `hil_replay_suite`
   `TARGET_FW_VERSION` housekeeping entry from legacy `0k-3c`). The round must exercise `claim`, a
   worktree under `.claude/worktrees/wq-NNN`, the brief from `BRIEF_RULES.md`, `archive`, and the
   round report.
4. Run an `owner-review` inventory dry run. It must find the triage closures, the `Q-` rows and
   the `blocked:owner-review` items without the legacy file.

## 8. Commit sequence

Each step is one commit. Queue edits get their own `queue:` commits.

1. `skills: extract repo specifics into orchestrated-feature and owner-review PROJECT.md`
2. `skills: install work-queue-kit (work-queue-add, work-queue-run, adjudication, refreshed skills, wq.py)`
3. `queue: freeze legacy WORK_QUEUE.md; add root pointer`
4. `queue: seed DECISIONS, OPEN_QUESTIONS, IDEAS from the triage`
5. `queue: add WQ-001..WQ-nnn from the legacy triage; add crosswalk`
6. `skills: point overnight and analysis skills at the kit protocol`
7. The pilot round commits (`WQ-NNN: ...`, then `queue: archive WQ-NNN`).

The `CLAUDE.md` kit-integration edit is its own commit, after step 6
(`docs: CLAUDE.md - integrate the work-queue kit`). The branch merges to `main` after step 7.

## 9. Open questions for the operator

- ~~**Q-a Decision Namespace:** share one `D-` namespace between `docs/DECISIONS.md` and
  `LAYOUT_DECISIONS.md`, or keep separate registers.~~ Resolved 2026-11-23, operator: "Yes,
  shared". One `D-` namespace; `docs/DECISIONS.md` starts at `D-98`. This ruling becomes the first
  row of `docs/DECISIONS.md` (section 5.4).
- ~~**Q-b Triage Depth:** triage all legacy entries now, or sections `0i` to `0m` only.~~
  Resolved 2026-11-23, operator: "Triage all now". Section 5.2 covers every section, `0` to `7d`.
- ~~**Q-c Overnight Judgment Protocol:** keep the decision pairs, or replace them with the
  `adjudication` skill.~~ Resolved 2026-11-23, operator: "Switch to adjudication". Section 4.4
  specifies the project file.
- ~~**Q-d CLAUDE.md Edit:** apply the snippet yourself, or authorise the orchestration session.~~
  Resolved 2026-11-23, operator: "You may update CLAUDE.md just for the edit to integrate this work
  kit". The authority covers the kit-integration edit only (section 6 step 1).

## 10. Risks

- The installer overwrites both customized `SKILL.md` files. Section 4.2 prevents loss; the diff in
  section 4.3 step 3 detects it.
- Closing legacy entries without evidence can drop open work. Section 5.2 step 2 and the operator
  review prevent this.
- A wrong `NUMBERED` regex for `LAYOUT_DECISIONS.md` makes `wq.py next` return a used `D-` number.
  Section 4.3 step 4 verifies the expected result.

## 11. Execution record

The migration was executed on 2026-11-23 on branch `wq-kit-migration`, in a worktree created from `main` at `68ca745`.
The deviations from this plan are:

- The triage ran as four read-only Opus agents, not three, because the band of sections `0a` to `7d` was split in two.
  The four bands sorted 250 legacy anchors. One Opus agent merged the bands into the registers and the crosswalk.
- The result is 41 queue items (WQ-001 to WQ-041), 20 open questions (Q-01 to Q-20), 15 ideas (I-01 to I-15) and 17
  decision rows (D-98 to D-114). Approximately 130 closures are proposed and wait for the owner review (D-99).
- The pilot round (section 7 step 3) ran WQ-028 HIL Tooling Hygiene instead of the `TARGET_FW_VERSION` entry, because
  WQ-028 has no owner-verifiable half and exercises the archive step. It raised WQ-042 Stdlib Suite Repairs.
- The memory step of section 5.4 (pointers from the `operator-rulings-*` memory files to `D-` rows) is not done. The
  register holds only part of those rulings, so the memory files stay unchanged until the owner review is complete.
- The owner-review dry run of section 7 step 4 is replaced by the first real owner-review sessions.
- The merge of the branch into `main` waits for the owner's approval.

