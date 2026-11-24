# Ideas

Things worth exploring later that nobody has committed to yet. Nothing here
is planned or built. Adding a row is cheap and needs no approval; building
one does — an idea becomes work only through an owner decision in
`docs/DECISIONS.md`, and then a `docs/WORK_QUEUE.md` item.

## Which file?

| It is… | Put it in |
|---|---|
| A possible feature, an improvement, or an experiment to try someday | `docs/IDEAS.md` (here) |
| A question that blocks or shapes current work, or needs the owner to answer | `docs/OPEN_QUESTIONS.md` |
| Something decided, or a choice that has been implemented | `docs/DECISIONS.md` |
| Work that is agreed and ready for an agent | `docs/WORK_QUEUE.md` (via the `work-queue-add` skill) |

## Workflow

1. **Add** a row with the next `I-` number from `python scripts/wq.py next`
   (numbers are assigned across every branch; never reuse one) and a 1–5
   word noun phrase in the Name column (`Fuel Cell Voltage`); sessions refer
   to the idea as "I-07 Fuel Cell Voltage", ID and name together. Source uses
   the owner's name or `Claude`. Status starts as `parked`.
2. **Explore** when someone starts looking into it (a prototype, a
   measurement, research): set `exploring` and add notes or links in the
   Notes column.
3. **Close** it one of three ways, keeping the row so the history stays:
   - `promoted to D-nn` when the owner decides to build it (log the decision
     in `docs/DECISIONS.md`, then queue the work),
   - `moved to Q-nn` when it turns into a question that needs answering first
     (add it to `docs/OPEN_QUESTIONS.md`),
   - `dropped` with a one-line reason in Notes.

Claude never builds an idea straight from this list.

| ID | Name | Idea | Why it might help | Source | Status | Notes |
|---|---|---|---|---|---|---|
