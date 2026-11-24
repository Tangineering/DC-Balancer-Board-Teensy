# docs/WORK_QUEUE.md — outstanding work

The central planning document for this project. An **orchestration session**
schedules work rounds from it; **exploratory sessions** add to it; **execution
agents** receive one item at a time, with the item's text as their brief.
Finished items leave this file and land in `docs/WORK_COMPLETED.md` — this file
holds **only outstanding work**.

How to use it:

- Adding or editing an item → `.claude/skills/work-queue-add/SKILL.md`.
- Pulling a round, handing off, archiving → `.claude/skills/work-queue-run/SKILL.md`.
- The queue's canonical home is the default branch; a session that finds it
  only on a side branch merges that branch first.
- IDs are `WQ-NNN`, never reused. An item keeps its ID for life (queue →
  completed). Take a new ID from `python scripts/wq.py next`, which scans every
  branch, never from `next_id` below alone: side branches add items before they
  merge. `next_id` is kept one above the highest ID on any branch, and
  `wq.py check` fails when it is not.
- Order within the index is priority, then dependency order. It is not a
  promise of execution order — the orchestration session picks rounds.
- A `blocked:user` item names its question in `docs/OPEN_QUESTIONS.md` (`Q-nn`);
  the answer is logged in `docs/DECISIONS.md` (`D-nn`) and folded into the
  item. Ideas nobody has committed to live in `docs/IDEAS.md` (`I-nn`) until a
  decision promotes one into an item.
- Every item, decision, question and idea has a **name**: a 1–5 word noun
  phrase after its ID (`WQ-014 Fuel Cell Voltage`). Sessions write the ID
  and the name together whenever they refer to an item in text for the
  owner. Rules in `work-queue-add`, "Field rules".

```yaml
next_id: WQ-001
updated: YYYY-MM-DD
```

## Index

| ID | Name | Title | Pri | Size | Status | Depends on | Track |
|----|------|-------|-----|------|--------|------------|-------|

Status values: `queued` · `claimed:<session or round>` · `blocked:<what>` ·
`blocked:user` (needs a decision only the owner can make — the item says which)
· `blocked:owner-machine` (needs data, hardware or a platform only the owner
has — the item says exactly what to run) · `blocked:owner-review` (the
agent-verifiable half has landed; the owner must approve the content before
the item is archived — cleared with the `owner-review` skill).

Mechanical edits (claim, un-claim, archive, invariant check) go through
`python scripts/wq.py …`; see `work-queue-run`.

Tracks: _(name the one-word groupings this project uses, in shipping order)_

---

## Items

_(none yet — see the item template in `work-queue-add`)_

---

## Parking lot

Ideas noted but not yet turned into items (an exploratory session may
promote one with `work-queue-add`):

- _(none yet)_
