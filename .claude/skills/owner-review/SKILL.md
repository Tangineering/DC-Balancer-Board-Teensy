---
name: owner-review
description: Owner-review protocol for a work-queue repo — settle the proposed decision rows (D-) and open owner questions (Q-) that hold up queued work, together with the items at blocked:owner-review, the agent-proposed follow-ups and the opt-ins that wait on a yes; group them into read-only review sessions of 3 to 5 items with numbered titles; brief each session from briefs/session.md; walk the owner through one item at a time; relay the owner's rulings verbatim to the orchestration session; then log, apply and archive. Use in the orchestration session when owner-review items, proposed decisions, open questions or follow-ups accumulate (after a round or an unattended run), when the owner asks to review, and in any session whose brief opens with "Review n/N". Ideas (I-) are reviewed only in the optional ideas mode, when the owner asks to go over open ideas.
---

# Owner review

The owner approves engineering and process content before an item is archived. Agents land the
agent-verifiable half of such an item, and the item waits at `blocked:owner-review`. This skill
turns the accumulated reviews into short, ordered review sessions. Each session walks the owner
through its items and relays the rulings to the orchestration session, which records them.

The primary purpose of the review is to settle the outstanding decision rows (`D-`) and open
questions (`Q-`), so that the queue items that wait on them can progress. The order of the
sessions follows that purpose: the entries that unblock the most queued work come first.

This file is generic, so a kit can refresh it. Everything specific to the repository is in
`PROJECT.md` beside this file: the owner's name, the registers, the attribution names, the
unattended-run summary file, the fixed background block, and the changes the orchestration
session must not apply itself. Read `PROJECT.md` before step 1 of any procedure below.

## 1. When to use

The orchestration session uses this skill in these conditions:

- Items at `blocked:owner-review`, proposed decision rows, open owner questions, or
  agent-proposed follow-ups have accumulated.
- An unattended run has ended, and the owner is back.
- The owner asks to review.

A review session uses sections 5 to 7 only. It recognizes itself by the brief title
"Review n/N: ...".

Ideas (`I-` rows) are not part of a default review. When the owner asks to go over open ideas,
use the ideas mode of section 10.

## 2. Inventory

The inventory is the list of everything that waits on the owner. When the orchestration
session worked unattended, the unattended-run summary file named in `PROJECT.md` is the
starting point: use its decision list and its order.

1. Open the unattended-run summary file, if one exists for this run.
2. List every queue item at `blocked:owner-review`.
3. List every decision row that is still proposed in the decision register, and every
   `Claude (adjudicated)` row that the owner has not ratified (`adjudication` skill,
   section 10). For an adjudicated row, put the outcome and the conservative option of its
   adjudication record in the brief.
4. List every open question in the questions register.
5. List every follow-up that an agent proposed and nobody raised or dropped.
6. List every opt-in that waits on a yes, for example a costly run or a download.
7. Attach each follow-up to the item whose report proposed it.
8. Attach each decision row and each question to the item that it concerns.
9. Keep a row or question that concerns no item as its own inventory entry.
10. For each decision row and question, note the queue items that wait on it: the
    `blocked:user` items that name it, and the items that depend on those.

## 3. Grouping and order

1. Group the entries by topic and by the files that they share.
2. Put 3 to 5 entries in each group.
3. Put an entry with much content to approve in a smaller group.
4. Order the groups by the downstream work that each group unblocks, most first. Use the
   waiting items noted in section 2, step 10.
5. Number the groups in that order.
6. Give each session the title "Review n/N: <items> (<topic>)".

The owner takes the sessions in title order. All sessions can start at once, because the order
is in the titles.

## 4. Brief

Each session gets one brief, filled from `briefs/session.md`. Fill every field in angle
brackets and change nothing else. The background block comes from `PROJECT.md` verbatim.

The brief must contain these data:

- The title, with its number "n/N".
- Each item, with its decision rows, its landed commits, and what the owner must approve.
- Explicit questions for each item. These are required. A session performs best when it knows
  the exact open choices.
- The follow-ups of each item, written as "raise or drop" questions under that item.
- The opt-ins of each item, written as "yes or no" questions under that item.
- The id of the orchestration session, so that the session reports with a direct message.
- The per-round facts, for example another session's uncommitted files in the checkout.

Do not tell a session to search for the orchestration session. Give it the id.

If the harness cannot start side sessions, use the fallback in section 9.

## 5. Session conduct

A review session is a read-only conversation with the owner. Take the items one at a time, in
brief order.

1. Read the item, its decision rows, and its landed commits.
2. Tell the owner what changed, with exact file and line pointers.
3. Tell the owner which parts are content that the owner must approve.
4. Give the proposed decision, with its lettered parts.
5. Put each explicit question from the brief to the owner.
6. Put each follow-up to the owner as "raise or drop".
7. Put each opt-in to the owner as "yes or no".
8. Ask for the ruling: approve, approve with changes, or reject.
9. When the owner approves with changes, ask for the exact replacement text or rule.
10. Record the owner's words verbatim.
11. Go to the next item.

Send images, plots and rendered output to the owner as files in the conversation. Use the
harness tool that sends a file to the user. If the harness has no such tool, give the absolute
path of each file.

Answer the owner's questions from the repository. Read code, documents and history to answer
them. Do not guess; say what is not in the repository.

When the owner states a ruling, do not rewrite it. Quote it. A change that the
owner states as exact text needs no second review round. A change that the session re-words
does.

## 6. Reply contract

Send the reply to the orchestration session by direct message, to the id in the brief. Send it
when all items are settled. Send it also when the owner stops, pauses, or leaves the review
before all items are settled. A settled item is never held back for an unsettled one.

The reply has one block for each settled item. Each block contains these fields:

- **Item:** the item ID and name.
- **Ruling:** approve, approve with changes, or reject.
- **Owner's words:** the owner's statement, quoted verbatim, with the chat date.
- **Decision rows:** the fate of each row (accept, amend, or reject), for each lettered part
  where the owner split them.
- **Answers:** the answer to each explicit question in the brief.
- **Follow-ups:** each follow-up raised or dropped, with the owner's words.
- **Opt-ins:** each yes or no, with the owner's words.
- **Changes:** each change, as the owner's exact text or rule, with its target file.

After the blocks, add a line "Remaining:" that names each unsettled item, or "none". Then end
the turn.

## 7. Read-only rules

A review session reads and talks. It does not change the repository or start work.

- Do not edit, create or delete files.
- Do not commit.
- Do not write to the queue files or to the registers named in `PROJECT.md`.
- Do not run the queue script.
- Do not start costly runs, workflows, or application sessions.
- Do not download files.
- When the owner says yes to an opt-in, relay the yes. The orchestration session acts on it.
- Run only read-only commands, with the interpreter that `PROJECT.md` names.

## 8. Orchestrator intake

The orchestration session records each reply. It does this work for each block.

1. Write each decision row with the attribution names from `PROJECT.md`.
2. Use the owner attribution when the owner directed the decision.
3. Use the accepted attribution when the owner accepted a proposal.
4. Write the source as "<session title>, chat <date>", followed by the owner's words.
   Ratify or reverse a `Claude (adjudicated)` row as the `adjudication` skill, section 10,
   says, and fill the Ratification line of its record.
5. Record each answer to an open question in the questions register, with the date.
6. Apply each verbatim change under the item's ID, in a commit prefixed with that ID.
7. Archive the item after a verbatim change, without a second review round.
8. Give each change that needs new derivation to an execution agent.
9. Return that item to `blocked:owner-review` when the agent's half lands.
10. Raise each accepted follow-up with the `work-queue-add` skill.
11. Record each dropped follow-up in the archived item's Follow-ups field.
12. Act on each opt-in yes as a normal round step.
13. Archive each approved item with the `work-queue-run` skill, and quote the owner's words.
14. Return each rejected item to `queued` or `blocked:user`, with an `Updated` line.
15. Keep queue edits in `queue:` commits, separate from item commits.

`PROJECT.md` can name the kinds of change that the orchestration session must not apply
itself, for example product code. Give a verbatim change of that kind to an execution agent.
The agent applies it as written, and the item still needs no second round.

When a reply names remaining items, keep them in the inventory for the next review.

## 9. Fallback without side sessions

Some harnesses cannot start a separate session. In that case, do the review in the
orchestration session.

1. Take the groups in title order.
2. Walk the owner through each group as section 5 tells a review session.
3. Write the reply blocks of section 6 into the session's notes.
4. Do the intake of section 8 for each group before the next group starts.

The read-only rules of section 7 apply during the walk-through. The orchestration session
writes only during the intake.

## 10. Ideas mode (optional)

The ideas mode reviews the open rows of the ideas register named in `PROJECT.md`. The
orchestration session runs it only when the owner asks to go over open ideas. A default review
never includes ideas, and an ideas review never includes the entries of section 2, unless the
owner asks for both.

1. List every idea row whose status is `parked` or `exploring`.
2. Group and order the rows as section 3 says. Put first the ideas that the owner names; then
   order by the work that each idea could enable.
3. Give each session the title "Review n/N: <idea IDs> (ideas)".
4. Fill the brief from `briefs/session.md`. In its step 3, replace the three rulings with the
   five rulings of step 5 below.
5. In the session, ask for one ruling for each idea: promote, move to a question, explore, keep
   parked, or drop.
6. For "promote", ask for the decision in the owner's words. For "move to a question", ask for
   the question. For "drop", ask for the reason.

The session conduct, the reply contract and the read-only rules of sections 5 to 7 apply. The
**Ruling** field of the reply holds one of the five rulings of step 5.

The orchestration session records each ruling as the ideas register's workflow says:

1. For "promote", write the decision row with the owner attribution, set the idea's status to
   `promoted to D-nn`, and add the queue item with the `work-queue-add` skill.
2. For "move to a question", add the question row, and set the status to `moved to Q-nn`.
3. For "explore", set the status to `exploring`, and add the owner's words to the Notes.
4. For "keep parked", leave the status, and add the date of the review to the Notes.
5. For "drop", set the status to `dropped`, and put the owner's reason in the Notes.
