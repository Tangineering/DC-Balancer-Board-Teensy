# Open Questions

Questions that block or shape current work and that only the owner, a
measurement, or a test on the owner's machine can answer. A `docs/WORK_QUEUE.md`
item with status `blocked:user` or `blocked:owner-machine` names its question
here (`Q-nn`); when the owner answers, the answer goes in `docs/DECISIONS.md`
as a `D-` row and the item is re-queued with the decision folded into its
Scope. Ideas that block nothing belong in `docs/IDEAS.md`.

Numbers are assigned across every branch: take the next `Q-` from
`python scripts/wq.py next`. Never reuse a number. A resolved question keeps
its row: strike the question through (`~~…~~`) and put the resolution and the
`D-` row in the "Why it matters" column, so the history stays readable.

"How to answer" says exactly what to run, measure or decide, in words the
owner can act on without the session's context. "Blocking?" names the queue
items that wait on the answer, or "No".

"Name" is a 1–5 word noun phrase for the question's subject (`Fuel Cell
Voltage`). Sessions refer to a question by ID and name together ("Q-15
Fuel Cell Voltage") when they ask the owner about it.

| ID | Name | Question | Why it matters | How to answer | Blocking? |
|---|---|---|---|---|---|
