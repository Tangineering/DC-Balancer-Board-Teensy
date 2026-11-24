# Decision Log

Every decision that shapes the project is one row here, with who made it.
Execution agents log the choices they make as `Claude (proposed)` rows; the
owner ratifies, modifies or rejects them later. A queue item that implements a
decision names it (`D-nn`); an answered question in `docs/OPEN_QUESTIONS.md` and a
promoted idea in `docs/IDEAS.md` point at the row that records the answer.

Numbers are assigned across every branch: take the next `D-` from
`python scripts/wq.py next`, never from the highest row in your copy of this
file. Never reuse a number; a superseded row stays, with its status changed.

Attribution scheme:

| Tag | Meaning |
|---|---|
| `Ricky` | The owner decided or stated it. |
| `Claude → Ricky accepted` | Claude proposed; the owner explicitly agreed. |
| `Claude → Ricky modified` | Claude proposed; the owner changed it. |
| `Claude (delegated)` | The owner told Claude to decide. |
| `Claude (proposed)` | Claude's choice, implemented but not yet ratified. |
| `Claude (adjudicated)` | A marginal delegated decision settled by the `adjudication` skill: acted on, and awaiting the owner's ratification. Its Basis names the record in `docs/ADJUDICATIONS.md`. |
| `Claude (adjudicated) → Ricky accepted` | The owner ratified an adjudicated decision. |

Replace `Ricky` with the owner's name throughout. Status values: `active`,
`proposed`, `superseded by D-mm`, `rejected`.

The Basis column holds the evidence: the owner's words (quoted, with the
date), the measurement, or the queue item (`WQ-NNN`) and question (`Q-nn`)
the decision came from.

The Name column holds a 1–5 word noun phrase for the decision's subject
(`Fuel Cell Voltage`). Sessions refer to a row by ID and name together
("D-20 Fuel Cell Voltage"). A decision that answers a question may reuse
the question's name.

| ID | Name | Decision | Attribution | Basis | Status |
|---|---|---|---|---|---|
| D-98 | Decision Namespace | `docs/DECISIONS.md` and `hardware/charger_evm_r8/LAYOUT_DECISIONS.md` share one `D-` numbering; `scripts/wq.py` scans both, so repo-wide rows start at D-98. | Claude → Ricky accepted | Migration planning session, chat 2026-11-23: "Yes, shared" (`docs/work_queue_migration_plan_2026-11-23.md` section 9, Q-a) | active |
| D-99 | Legacy Triage Depth | Triage every legacy `WORK_QUEUE.md` entry (sections `0`–`0m`, `1`–`7d`) during the migration; no entry closes without Ricky's ruling. | Claude → Ricky accepted | Migration planning session, chat 2026-11-23: "Triage all now" (plan section 9, Q-b) | active |
| D-100 | CLAUDE.md Edit Authority | The orchestration session may edit `CLAUDE.md` only for the work-queue-kit integration edit; all other `CLAUDE.md` text stays Ricky's. | Ricky | Migration planning session, chat 2026-11-23: "You may update CLAUDE.md just for the edit to integrate this work kit" (plan section 9, Q-d) | active |
| D-101 | Overnight Judgment Protocol | The `adjudication` skill replaces the overnight decision pairs; the overnight decision types in `.claude/skills/adjudication/PROJECT.md` section 3 await Ricky's confirmation. | Claude → Ricky accepted | Migration planning session, chat 2026-11-23: "Switch to adjudication" (plan section 9, Q-c) | active |
| D-102 | Pi Files Reference-Only | Pi software copies under `references/EMS/` are reference copies, not live code; agents never fix them in place but write a `.md` change request for the PhD student, who authors the Pi code. | Ricky | Memory `operator-rulings-2026-09-01e.md` (2026-09-01): "Pi files under `references/EMS/Pi_2026-09-01/` are reference copies, not live; never 'fix' them — write a .md change request for the PhD student (author of the Pi code)." The 2026-11-03 import (`references/EMS/Pi_2026-11-03/`) follows the same layout. Applied in WQ-011 and WQ-013. | active |
| D-103 | EMS Share Range | Every EMS strategy gets the full firmware command band [0.15, 0.85]; the 0 / 1 single-source command is added to the MPC only and omitted from the DP and SDP; soc-band stays at 0.50 +/- 0.25 (its own design). | Ricky | Memory `operator-rulings-2026-09-02-day.md`, addenda "share range" and "0/1 modes" (2026-09-02): "STANDING RULE: every EMS strategy gets access to the full [0.15, 0.85] range"; "soc-band stays at 0.50 +/- 0.25 (its own design)". Legacy 7-b8. The 0/1 omission cited flat ETA_BOOST and a linear Gfc, which the H-20 map retired; Q-10 MPC Ladder Endpoints asks whether the MPC endpoints move. | active |
| D-104 | FC-Charge OC_FC Intent | OC_FC latching in an FC-charge window is design intent (feedback that charging should not have been enabled); the fw v26 FC-share clamp is intended functionality; FC charging is admitted only with headroom, by an EMS-side rule. | Ricky | Legacy queue section 7 (2026-09-02 evening, operator framing): "`OC_FC` latching in an FC-charge window is DESIGN INTENT - it is feedback to the EMS that charging should not have been enabled while the motor demand exceeded the fuel cell's headroom." Legacy 7-b11. `FC_CHARGE_ALLOWED 0` in the current firmware (`teensy_controller.ino:2639`) and the 2026-11-08 purge ruling constrain when FC charging happens. | active |
| D-105 | MPC Share-Step Guard | The MPC stage model takes no upward share step in the same decision as an upward demand step above 1.647 A two-source total. | Ricky | Memory `operator-rulings-2026-09-03.md` (2026-09-03 morning): "MPC share-step rule: YES - add the constraint 'no upward share step in the same decision as an upward demand step above 1.647 A two-source' to the MPC stage model"; legacy 0c-1 "MPC share-step rule: RULED IN". Implemented in `88f8e2d`. Legacy 0-1, 0c-1, 7b-b1. | active |
| D-106 | Socband Charge-Free Reference | The ftp75c socband reference is accepted as charge-free, with no constraints on leaving charge mode. | Ricky | Legacy 0c-4 (2026-09-03): "ftp75c socband reference: charge-free ACCEPTED; no constraints on leaving charge mode." Campaigns I and II measured 447.0 / 449.6 mC of charge on the leg; Q-13 Socband Charge Adjudication asks whether the ruling is withdrawn. | active |
| D-107 | Bus Housekeeping Load | The HIL plant's `I_AUX_A` is 0.09 A; it changes only at an era boundary, with every anchor re-walked first, and never inside a campaign. | Ricky | Legacy 0c-12: "RULED (2026-09-03, operator): `I_AUX_A` -> 0.09 A at the next era boundary"; applied at `tools/hil_plant_sim.py:516`. | active |
| D-108 | Share Source Selector | Below the closed-loop gate the share loop runs one source: a commanded share at or above 0.85 selects the fuel cell, at or below 0.15 the battery (inclusive), and in between the selection holds; the hysteresis sliver holds the reference; `SHARE_MINORITY_I_MIN_A` is 0.125 A; the handoff thresholds are 0.10 A dark and 0.12 A live; k_d is held at K_DROOP in single-source windows; the selector disarms before the charge path opens (F1); F7 is recorded, not built. | Ricky | Memory `operator-rulings-2026-09-08-fw28.md` (2026-09-08): "F2 -> the never-closed SOURCE SELECTOR: ... commanded share >= 0.85 selects fuel-cell-only, <= 0.15 selects battery-only, in between HOLD the selection"; "F3: ... `SHARE_MINORITY_I_MIN_A` 0.15 -> 0.125 A"; "F5: `SHARE_HANDOFF_MIN_A` 0.10 A dark / `SHARE_HANDOFF_LIVE_A` 0.12 A live (my proposal, accepted)". Shipped in `9318e16`; still in the tip (`teensy_controller.ino:3225`, `:3308`, `:3322`). Legacy 0e. | active |
| D-109 | Encoder Direction Auto-Flip | The firmware flips the encoder direction sense on a sustained positive-feedback runaway without a fault, and persists the sign in EEPROM across power cycles. | Ricky | Memory `operator-rulings-2026-09-08-fw28.md`: 2026-09-08 afternoon, "implement an encoder direction-sense AUTO-FLIP in firmware ... flip the sign WITHOUT a fault"; 2026-09-08 evening, "the encoder direction sign PERSISTS across power cycles". Shipped in `ded47f3` and `7482395`. Legacy 0e-12, 0e-13. | active |
| D-110 | Open-Loop Re-Entry Rule | After the loop has closed, a fall back under the gate holds the current split; a command at or beyond 0.15 / 0.85 re-arms the selector with that source; in-band commands never trigger single-source operation on re-entry. | Claude (proposed) | Legacy ruling text, memory `operator-rulings-2026-09-08-fw28.md` (2026-09-08 evening): "re-entry into the open-loop region - HOLD until the commanded share leaves (0.15, 0.85), which triggers single-source"; shipped in `a09d1ca` / `f0d82e4`. However, the CLAUDE.md addendum of 2026-09-16 still lists "hold vs return-to-battery on re-entry" as open, so the rule awaits Q-07 Open-Loop Re-Entry Policy. Legacy 0e-15, 0d-2. | proposed |
| D-111 | EMS-SDP Clamp Witness | The ems-sdp leg keeps its stimulus and is scored as a clamp witness; it is not re-tuned. | Ricky | Memory `operator-rulings-2026-09-08-fw28.md`, "Ruling 2026-09-08 late": "ems-sdp stimulus stays; the leg is accepted as a CLAMP WITNESS ... Do not re-tune it." This supersedes the same evening's "re-tune it". Legacy 0e-19. | active |
| D-112 | Encoder Harness Boundary | The encoder-defect harness is a separate `test/` target, never a `run_hil_suite.py` scenario; only a physical-edge run on the board belongs in the HIL suite. | Ricky | Legacy 7d: "Ruling recorded 2026-09-08: the harness is a SEPARATE `test/` target, never a `run_hil_suite.py` scenario (every HIL leg is a board reading; this one touches no board)". | active |
| D-113 | Telemetry V5 Approval | Telemetry moves to protocol v5; the planning record later moved it from fw v37 to the next package (section 9.3), and the fields are finalised in the implementing round (WQ-011 Telemetry Protocol V5). | Ricky | Ruling R4, 2026-11-04, `docs/fw37_planning_2026-11-04.md:18`: "YES - bump to v5 with fw v37 (section 4)." Legacy 0k-2. | active |
| D-114 | Charger Adverse Behaviour Requirement | The old rule R3 ("the bus never feeds the charger") is replaced by the requirement of no adverse behaviour: no circular charging loop and no runaway or unregulated charge current. | Ricky | Operator ruling 3, 2026-11-05, `docs/charger_replacement_evaluation_2026-11-05.md:40`: "R3 ('the bus never feeds the charger') is replaced by the true requirement: no adverse behaviour." Legacy 0k-2. | active |
