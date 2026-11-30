# owner-review — project specifics (DC-Balancer thesis repo)

<!-- Read by the `owner-review` skill before every inventory, brief and intake. SKILL.md and
briefs/session.md are the kit's generic files and are refreshed by the kit installer; everything
specific to this repo lives here. First adapted 2026-11-13 from the FEA System repo; reshaped to
the work-queue kit template 2026-11-23. Section 8 is a repo extension: work areas that keep their
own registers beside the kit's. -->

## 1. Owner

- **Owner:** Ricky (Ricky Tan). The repo's records call him "the operator"; "operator" and
  "owner" mean the same person. Replace `<owner>` in the brief with "Ricky".
- **Owner-review status:** `blocked:owner-review`. Engineering content closes only on an operator
  ruling, recorded with his words and the date: footprint geometry, pin maps, electrical limits,
  fab capabilities, firmware semantics and safety constants, HIL scoring bands, controller
  designs, and the closure of legacy-queue entries during the 2026-11-23 migration.

## 2. Registers and queue files

| Role in the skill | File in this repo | Writer |
|---|---|---|
| Queue | `docs/WORK_QUEUE.md` | orchestration session, through `scripts/wq.py` |
| Archive | `docs/WORK_COMPLETED.md` | orchestration session, through `scripts/wq.py archive` |
| Decision register | `docs/DECISIONS.md` (`D-nn` rows; a proposed row has status `proposed` and attribution `Claude (proposed)`). The `D-` namespace is shared with `hardware/charger_evm_r8/LAYOUT_DECISIONS.md` (operator ruling 2026-11-23); take numbers from `wq.py next`. | orchestration session; execution agents add `Claude (proposed)` rows |
| Questions register | `docs/OPEN_QUESTIONS.md` (`Q-nn` rows; an answered question is struck through, and its "Why it matters" cell names the resolution and the `D-` row) | orchestration session |
| Ideas register (ideas mode only) | `docs/IDEAS.md` (`I-nn` rows) | orchestration session |
| Queue script | `scripts/wq.py`, run as `.venv_hil/Scripts/python.exe scripts/wq.py` from the main checkout (bare `python` is the Windows Store stub) | orchestration session only |
| Legacy queue (read-only) | `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`, mapped by `docs/WORK_QUEUE_CROSSWALK.md` | nobody (frozen) |

## 3. Attribution names

- **Owner attribution:** `Ricky`. Use it only when Ricky directed the decision.
- **Accepted attribution:** `Claude → Ricky accepted`. Use it when Ricky accepted a proposal,
  including an option picked from a list.
- **Modified attribution:** `Claude → Ricky modified`. Use it when Ricky amended a proposal.
- **Ratified attribution:** `Claude (adjudicated) → Ricky accepted`.
- **Source form:** `<review session title> (<local_… id>), chat <YYYY-MM-DD>: "<Ricky's words>"`,
  in the Basis column.
- An amended row keeps its ID: change its text and attribution, and add the source to the Basis
  column. A rejected row keeps its text, and its status becomes `rejected`. The repo supersedes
  rather than deletes.
- In the section 8 registers, keep their own form: "operator ruling <YYYY-MM-DD>" with the words
  quoted (for example `LAYOUT_DECISIONS.md` D-41, D-46).

## 4. Unattended-run summary file

- **Firmware / HIL / tooling:** the newest morning digest in `OVERNIGHT_LOG.md`. Its decision
  list gives the adjudicated and proposed `D-` rows with their reversal paths; its operator list
  gives the follow-ups and bench items.
- **Charger PCB:** the newest `hardware/charger_evm_r8/MORNING_REVIEW_<YYYY-MM-DD>.md`: section 2
  gives the decisions with their reversal paths, section 3 the operator items.

## 5. Changes the orchestration session does not apply itself

- `CLAUDE.md` is no longer on this list: since 2026-11-30 the orchestration session edits it
  (D-137 CLAUDE.md Edit Authority, which superseded D-100), including rotating superseded
  addenda into `docs/claude-md-archive.md`. The hardware bodge records never rotate.
- `teensy_controller/teensy_controller.ino` and `test/`: an execution agent applies the change
  through the `orchestrated-feature` skill, and the `test` and `self-review` skills run before the
  item closes.
- `references/Scale Car Teensy IO - IO*.csv` and the PSCAD files: Ricky's files; edit only on his
  explicit instruction for the named file.
- Board files (`*.kicad_pcb`, footprint libraries, fab packages): never hand-edited. The change
  goes into the `gen/` scripts, the board is regenerated, DRC and `gen/check_constraints.py` run,
  and the package is re-exported (`gen/export.sh`).
- `share_controller_coeffs.h`, `drive_controller_coeffs.h`: generated; the `regen-coeffs` skill
  or the drive-law generator only.
- A verbatim change to a document (a register, a README, a design note, a review file) is applied
  by the orchestration session under the item's ID.

## 6. Background block

Copy this block verbatim into the `### background` section of every brief.

```
This is the DC-Balancer thesis repo (scale-car fuel-cell/battery DC balancer: Teensy 4.1 firmware, HIL tooling, EMS strategies, and the BQ25798 charger EVM boards - the CR carrier and the EIB). Read `CLAUDE.md` and the `owner-review` skill (`.claude/skills/owner-review/SKILL.md` and `PROJECT.md`) first. Planning lives in `docs/WORK_QUEUE.md` (WQ- items), `docs/DECISIONS.md` (D- rows, shared numbering with `hardware/charger_evm_r8/LAYOUT_DECISIONS.md`), `docs/OPEN_QUESTIONS.md` (Q-) and `docs/IDEAS.md` (I-); the pre-2026-11-23 queue is frozen at `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`, mapped by `docs/WORK_QUEUE_CROSSWALK.md`. Items wait at `blocked:owner-review` until Ricky approves them; they are archived only with his words quoted. If the brief names a morning review file or an OVERNIGHT_LOG.md digest, read it first: it holds the run summary and the decisions with their reversal paths. This session is a READ-ONLY review conversation: edit no files, make no commits, change no branch, do not run `scripts/wq.py`, and do not write the queue, the registers, `LAYOUT_DECISIONS.md`, the design documents, `CLAUDE.md` or any board or generator file (only the orchestration session writes them). Order nothing, download nothing, flash nothing, and start no workflow, routing run or HIL suite; if Ricky says yes to one, relay the yes. You may read manufacturer pages and datasheets in place (WebFetch or the built-in browser) to check a value, and you must cite the document, revision and table or figure; if a page is blocked by a bot check, say so and ask Ricky for the value or the PDF path. Bare `python` is the Windows Store stub: use `.venv_hil/Scripts/python.exe` for stdlib reads, `tools/pcb/.venv/Scripts/python.exe` for pcbnew/KiCad reads and `C:\Users\ricky\miniforge3\python.exe` for numpy work; KiCad CLI is `C:\Program Files\KiCad\9.0\bin\kicad-cli.exe`. Chat style: lead with the point, plain sentences, exact identifiers (refdes, net names, macro names, file:line), and every numbered item written with its short name EVERY time it is mentioned, in chat, tables and reports: WQ-, D-, Q- and I- IDs ("Q-15 Fuel Cell Voltage", never a bare "Q-15"), legacy anchors with their one-line summary, and lettered sub-items.
```

## 7. Per-round facts

The orchestration session adds these to the brief's per-round line when they hold; they are never
part of the fixed block:

- The branch and commit the session must read (review sessions share the orchestration checkout).
- Another session's uncommitted files in the checkout, by path, with "leave them alone".
- The morning review file or `OVERNIGHT_LOG.md` digest of the run, by path.
- A review that ran earlier on the same items, and what it settled.

## 8. Work areas with their own registers (repo extension)

Two work areas keep registers beside the kit's. The inventory includes their open entries; the
intake writes rulings into them in their own form, and raises any resulting work as a `WQ-` item
that cites the register row.

| Work area | Decision register | Open-items register | Generator / verify |
|---|---|---|---|
| Charger EVM PCB (CR, EIB) | `hardware/charger_evm_r8/LAYOUT_DECISIONS.md` (`D-nn`, shared numbering; section 10 `P-nn` proposed design changes) | `LAYOUT_DECISIONS.md` section 11 (numbered `TODO(verify)` items, closed with "Closed <date>" / "Amended <date>"); `bom_2026-11-11/README.md` section 7 for ordering items | `gen/` scripts; DRC + `gen/check_constraints.py`; `gen/export.sh` |
| Charger design document | `docs/charger_bq25798_wiring_design_2026-11-05.md` change rows (`r9-nn`) | the same document, J.2 open items | `adversarial-doc-review` skill |

Brief form for these items: give the record lines, for example "`LAYOUT_DECISIONS.md` section 11
item 14, D-41". For a PCB change that needs regeneration, the intake gives it to an execution
agent or runs the generator, then verifies it (DRC, constraint check, export) and returns the item
to Ricky when the derived change lands, unless he stated the change as exact text.
