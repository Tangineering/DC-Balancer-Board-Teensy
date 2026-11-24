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
