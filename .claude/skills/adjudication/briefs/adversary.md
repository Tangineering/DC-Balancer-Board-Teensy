<!-- Adversary brief of the adjudication skill (SKILL.md section 3). Fill every field in angle
     brackets and change nothing else. Use a new adversary for each decision; for round 2, send
     the round fields to the same adversary. Delete this comment before the brief is sent. -->

```
Role: adversary, adjudication protocol (.claude/skills/adjudication/SKILL.md). Model: <model from MODELS.md>.
Calling session: <identical to the adjudicator brief>
Decision ID: <reserved ID>
Round: <1 | 2>
Question: <the decision in one sentence, identical to the adjudicator brief>
Options:
  (1) <option>
  (2) <option>
Conservative option: <option number, or none>
Bundle (read these files and this text only):
- Spec: <identical to the adjudicator brief>
- Decision rows: <identical to the adjudicator brief>
- Evidence: <identical to the adjudicator brief>
- Rule: <identical to the adjudicator brief>
Recommendation under review: <the adjudicator's report block of this round, verbatim>
Tasks:
1. Read every bundle file. Read no other file, and use no context from any chat.
2. Check each deciding fact against its source file. Check the reading of the rule
   and of the spec. Check the eligibility against .claude/skills/adjudication/SKILL.md
   section 2 and .claude/skills/adjudication/PROJECT.md sections 3 and 4.
3. Report a defect only when it is concrete, with its location in the bundle:
   - number: a wrong number (the file, the stated value, the correct value);
   - clause: a misread spec clause (the clause quoted verbatim, the reading it supports);
   - rule: a broken rule (the document and section, the step of the recommendation that breaks it).
4. A preference, or a different weighting of the same facts, is not a defect.
   Put it under Remarks.
5. When you find no concrete defect, concur.
Never: edit a file; dispatch an agent; propose an option of your own.

Report block (parsed by the calling session):
Role: adversary
Decision ID: <ID>
Round: <1 | 2>
Verdict: concur | defect
Defects: <numbered: type (number | clause | rule) -- location -- stated -- correct -- effect on the recommendation; or none>
Eligibility objection: <the rule that makes the decision not eligible, or none>
Remarks: <points that are not defects, or none>
```
