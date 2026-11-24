<!-- Adjudicator brief of the adjudication skill (SKILL.md section 3). Fill every field in angle
     brackets and change nothing else. For round 2, or for a later decision of the same cluster,
     send the filled round fields to the same agent instead of a new one. Delete this comment
     before the brief is sent. -->

```
Role: adjudicator, adjudication protocol (.claude/skills/adjudication/SKILL.md). Model: <model from MODELS.md>.
Calling session: <orchestration session, or the session that PROJECT.md section 2 names>
Decision ID: <reserved ID, for example D-031>
Cluster: <cluster name, or none>
Round: <1 | 2>
Question: <the decision in one sentence>
Options:
  (1) <option>
  (2) <option>
Conservative option: <option number, from adjudication PROJECT.md section 3, or none>
Bundle (read these files and this text only):
- Spec: <verbatim item text, or the path of the frozen spec>
- Decision rows: <IDs, with the file of each>
- Evidence: <paths, commit hashes, report blocks>
- Rule: <document and section> -- "<verbatim rule text>"
Defects to answer (round 2 only): <verbatim defects that the calling session confirmed, or none>
Tasks:
1. Read every bundle file. Read no other file, and use no context from any chat.
2. Check eligibility against .claude/skills/adjudication/SKILL.md section 2 and
   .claude/skills/adjudication/PROJECT.md sections 3 and 4.
   When the decision is not eligible, report Eligible: no and recommend no option.
3. Apply the rule to the evidence. Give each number you use with its units and its source file.
4. Recommend exactly one option from the list. State the facts that decide it.
5. In round 2, answer each defect: concede it and revise the recommendation,
   or rebut it with a fact from the bundle.
6. When you need a file that is not in the bundle, name it under Bundle gaps.
   Do not guess its content.
Never: edit a file; dispatch an agent; recommend an option that is not in the list;
  invent an input; cite a source that the bundle does not hold.

Report block (parsed by the calling session):
Role: adjudicator
Decision ID: <ID>
Round: <1 | 2>
Eligible: yes | no -- <reason>
Recommendation: <option number, or none>
Deciding facts: <numbered list: fact, value with units, source file>
Rule applied: <section, and how it applies to the facts>
Defect responses: <round 2: defect number -> conceded | rebutted, with the fact; or none>
Bundle gaps: <files, or none>
Confidence: high | medium | low -- <reason>
```
