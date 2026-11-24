---
name: adjudication
description: Adjudication protocol for a work-queue repo — settle a marginal decision inside Claude's delegated authority without stopping for the owner. Check eligibility and reversibility, fix a context bundle, dispatch an adjudicator and an independent adversary for two rounds at most, keep only concrete defects, take the conservative option or park the decision on persistent disagreement, log the outcome as a `Claude (adjudicated)` decision row with an adjudication record, and send it to the owner for ratification through `owner-review`. Use in the orchestration session (or any session the repo's PROJECT.md names) when a delegated judgment is borderline — a scope reading inside an item, whether an agent's deviation stays inside scope, whether the agent-verifiable half of an acceptance is met, or a decision type listed in PROJECT.md — or when a session asks to adjudicate a decision instead of escalating it to the owner.
---

# Adjudication

The adjudication protocol lets a session settle a **marginal decision** inside Claude's delegated
authority without stopping for the owner. An adjudicator recommends one option, an adversary
reviews the recommendation for concrete defects, and the outcome is logged for the owner to
accept or reverse later.

This file is generic, so a kit refresh can replace it. Everything specific to the repository is
in `PROJECT.md` beside this file: the owner's name, the calling sessions, the eligible decision
types with their conservative options, the additional never-eligible decisions, the record file,
and the ratification path. Read `PROJECT.md` before step 1 of the procedure.

## 1. Terms

- **Marginal decision.** A decision inside Claude's delegated authority whose governing rule does
  not give one clear outcome from the evidence. Either the deciding quantity lies within its
  stated tolerance of the threshold, or the rule calls for a judgment and two reasonable readings
  of the evidence give different outcomes. The stated tolerance is the tolerance that the
  governing document gives for that quantity, or the resolution of the measurement. When no
  tolerance is stated, a number alone does not make a decision marginal.
- **Calling session.** The session that owns the decision. By default this is the orchestration
  session; `PROJECT.md` section 2 can name others.
- **Adjudicator.** The agent that recommends one option.
- **Adversary.** The agent that reviews the recommendation for concrete defects.
- **Context bundle.** The fixed set of files and text that both agents receive (section 4).
- **Decision cluster.** A set of related decisions in one calling session that share one rule and
  one set of evidence files, for example the acceptance checks of one item over successive
  rounds.
- **Conservative option.** The option that `PROJECT.md` section 3 names for the decision type.
- **Parked decision.** A decision that the protocol leaves for the owner. The calling session
  pauses the affected branch of work and continues its other work.

Note that this protocol is not the orchestrator's ordinary judgment of an agent's report or of
review findings. That judgment stays with the orchestration session, as `work-queue-run` and
`orchestrated-feature` say. The protocol applies only when that judgment meets a marginal
decision of an eligible type.

## 2. Eligibility

A decision is eligible only when all three conditions hold:

1. It is inside Claude's delegated authority: a decision type in the table of `PROJECT.md`
   section 3.
2. It is marginal (section 1). When the rule gives one clear outcome, decide alone and log the
   row as `Claude (delegated)` or `Claude (proposed)`, as the repo's decision register says. Do
   not adjudicate a decision that is not marginal.
3. It passes the reversibility test: it is inexpensive to undo at review, because the commit can
   be reverted, the run can be re-done, or the item can be re-queued. The adjudication record
   names which of these applies.

These decisions are never eligible. They stay escalations to the owner, logged as
`Claude (proposed)`:

- an owner review (`blocked:owner-review`) or any approval of content that the owner must
  approve;
- an owner row in the decision register, or an answer to a question in the questions register;
- an invented input: a value, requirement or fact that no file and no owner statement supplies;
- a push, a force operation, a deletion of history, or an edit of a protected path;
- anything irreversible;
- each additional decision that `PROJECT.md` section 4 lists.

When such a decision blocks one item, the calling session pauses that item and continues its
other work.

## 3. Roles and models

| Role | Model | Brief | Lifetime |
|---|---|---|---|
| Calling session | Its own model | none | Its session |
| Adjudicator | `MODELS.md`, row "Adjudicator" | `briefs/adjudicator.md` | One decision, or one decision cluster |
| Adversary | `MODELS.md`, row "Adversary" | `briefs/adversary.md` | One decision (both rounds) |

Dispatch both agents as fresh subagents with the model that `MODELS.md` names (a repo override in
`orchestrated-feature/PROJECT.md` wins). Never use a fork: both agents must see the bundle only.
Fill each field in angle brackets of the brief, and change nothing else.

**Cluster rule.** Keep one adjudicator for each decision cluster, and send each later decision of
the cluster to the same adjudicator, so that one agent rules the cluster consistently. The
adjudicator of a cluster ends when the cluster ends or the calling session ends. An adjudicator
for a decision outside a cluster ends after that decision. The adversary is always new for each
decision, so that its review is independent of earlier rulings.

## 4. Context bundle

Both agents receive the same bundle and nothing else: no chat history and no files outside the
bundle. The bundle has five parts:

1. the question: the decision in one sentence, the options as a numbered list, and the
   conservative option (or "none");
2. the spec: the verbatim item text from `docs/WORK_QUEUE.md`, or the frozen spec that
   `PROJECT.md` section 3 names for the decision type;
3. the relevant decision rows, by ID and file;
4. the evidence files, for example the agent's report block and diff, test output, or the files
   that the decision concerns;
5. the rule in question: the document and section, and its verbatim text.

Write the bundle manifest into the adjudication record before you dispatch the adjudicator. An
agent that needs a file outside the bundle names the file under `Bundle gaps`. Then add the file,
record the addition, and repeat the round. A second bundle gap in the same decision parks the
decision.

## 5. Procedure

1. **Eligibility.** Check section 2. When the decision is not eligible, log it as
   `Claude (proposed)` and stop.
2. **Conservative option.** Find the decision type in `PROJECT.md` section 3, and write down its
   conservative option, or "none".
3. **Record.** Reserve the decision ID with `python scripts/wq.py next`. Write the question, the
   options, the eligibility basis and the bundle manifest into the record file.
4. **Round 1.** Dispatch the adjudicator with the bundle. Then dispatch the adversary with the
   bundle and the adjudicator's report block, verbatim.
5. **Screen.** Apply the concrete-defect rule (section 6) to each defect. When no concrete defect
   remains, adopt the recommendation, and go to step 8.
6. **Round 2.** Send the remaining defects to the same adjudicator. Then send its revised report
   block to the same adversary. Screen again. When no concrete defect remains, adopt the revised
   recommendation, and go to step 8.
7. **Persistent disagreement.** When a concrete defect remains after round 2, apply the
   conservative-or-park rule (section 7).
8. **Outcome.** State one outcome in the record (section 8).
9. **Log.** Write the decision row and complete the record (section 9).
10. **Act.** For `adopted`, `adopted-revised` and `conservative`, act on the outcome. For
    `parked`, pause the affected item and continue the other work.

When an agent reports that the decision is not eligible, and you confirm the reason against
section 2, park the decision at once.

## 6. Concrete-defect rule

The outcome is weighted toward the adjudicator. The adversary overturns a recommendation only with
a concrete defect, never with a preference. A defect is concrete when it is one of these three
types, with its location in the bundle:

- a wrong number: the file, the stated value, and the correct value;
- a misread spec clause: the clause quoted verbatim, and the reading that the clause supports;
- a broken rule: the rule cited by document and section, and the step of the recommendation that
  breaks it.

Check each defect against the bundle. Discard a defect that is a preference, a different
weighting of the same facts, or a claim that the bundle does not support, and record each discard
with its reason. A discarded defect does not change the outcome. A confirmed defect does not by
itself select another option: the outcome is always the adjudicator's recommendation, the
conservative option, or a parked decision. The adversary never introduces an option of its own.

## 7. Conservative-or-park rule

On persistent disagreement, take the conservative option. When conservatism does not apply to the
decision, park the decision for the owner.

The conservative option keeps more choices open for the owner's review, commits no resource beyond
what is already authorized, and takes the stricter classification. When these three criteria
point to different options, or no option meets them better than another, conservatism does not
apply. A decision type that `PROJECT.md` section 3 gives no conservative option is parked on
persistent disagreement.

## 8. Outcome values

- `adopted`: the round-1 recommendation, with no concrete defect;
- `adopted-revised`: the round-2 recommendation, with no concrete defect left;
- `conservative`: a concrete defect remained after round 2, and the conservative option was taken;
- `parked`: a concrete defect remained after round 2 and conservatism does not apply, or the
  decision was found not eligible, or the bundle was incomplete twice.

## 9. Log entry

Each adjudicated decision has two parts.

1. A row in the decision register (`PROJECT.md` section 5), with attribution
   `Claude (adjudicated)` and status `active`. Its Basis column names the adjudication record
   (`docs/ADJUDICATIONS.md#D-nn`), the decision type, and the outcome.
2. An adjudication record under the decision ID in the record file, in this form:

```
### D-031 Scope Of Logging Change — Does WQ-044 include the CLI flag?
- Date: <YYYY-MM-DD> | Calling session: <session> | Cluster: <name, or none> | Rounds: <1 | 2>
- Question: <the decision in one sentence>. Options: (1) <option>; (2) <option>
- Conservative option: (<n>) <option> (adjudication PROJECT.md section 3), or none
- Eligibility: decision type "<row of PROJECT.md section 3>"; marginal because <reason>; reversible because <mechanism>
- Bundle: <item text WQ-NNN>; <decision rows>; <evidence files>; <rule, document and section>
- Round 1, adjudicator (<model>): <report block, verbatim>
- Round 1, adversary (<model>): <report block, verbatim>
- Defect screen: <each defect: concrete (type, confirmed) | discarded (reason)>
- Round 2, adjudicator: <report block, verbatim> | Round 2, adversary: <report block, verbatim>
- Outcome: adopted | adopted-revised | conservative | parked
- Ratification: <owner-review session title and date, or unattended-run summary file and item, or pending>
```

A parked decision is logged as `Claude (proposed)`, with the adjudication record in its Basis
column; it is not acted on.

Keep the register row and the record in one `queue:` commit, separate from item commits.

## 10. Ratification

Every `Claude (adjudicated)` row goes to the owner, who accepts or reverses it. The
`owner-review` skill lists every unratified `Claude (adjudicated)` row in its inventory. When the
orchestration session worked unattended, also list each adjudicated decision in the
unattended-run summary file that `owner-review/PROJECT.md` section 4 names.

- **Accepted.** The row's attribution becomes `Claude (adjudicated) → <owner> accepted`, and the
  owner's words go in its Basis column. The record's Ratification line names the review.
- **Reversed.** Undo the decision by the reversibility mechanism of its record: revert the commit
  in a new commit, re-queue the item, or re-do the run. The row's status becomes
  `superseded by D-mm`, and a new row with the owner attribution records the owner's ruling.

In each round report, name every decision adjudicated in the round, with its ID, name and
outcome.
