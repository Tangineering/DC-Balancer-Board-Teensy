# docs/WORK_COMPLETED.md — archive of finished queue items

Items rotate here from `docs/WORK_QUEUE.md` when they are done (or deliberately
closed). Newest first. Each entry keeps its `WQ-NNN` ID and name and records **what
was done, why, and any deviation** from the item as written — the deviation
field is the important one: it is where the next session learns that the
plan met reality.

Entry template (copy verbatim; keep every heading even when the answer is
"none"):

```markdown
### WQ-NNN <Name> — <title as it stood in the queue>

- **Closed:** YYYY-MM-DD · **Outcome:** done | done-with-deviations | closed-wontdo | superseded-by WQ-MMM
- **Executed by:** <role> on <model>, plus <reviewer role / model, …> when any · **Round:** <orchestration round id, if any>
- **Commits / PR:** <hashes or PR link on the branch>

**What was done.** Two to six sentences. Name files and functions touched.

**Why.** The context the item carried, in one or two sentences, plus anything
learned during execution that changes the reasoning.

**Deviations.** What differs from the item's scope or acceptance text, and
why. "None" if none. A dropped sub-scope goes here AND becomes a new queue
item if it is still wanted.

**Verification.** What was run and its result (test counts, regression-check results,
manual checks). Say "not verified" plainly where that is the truth.

**Follow-ups.** New `WQ-` IDs raised from this work, or "none".
```

---

## Entries

### WQ-028 HIL Tooling Hygiene — Fix the stale drain-mirror banner and the campaign D-F documentation residue

- **Closed:** 2026-11-23 · **Outcome:** done
- **Executed by:** execution agent on opus; orchestrator verification on opus · **Round:** round-20261123-1 (work-queue-kit pilot round)
- **Commits / PR:** `f898813` (branch `wq-028`, merged into `wq-kit-migration`)

**What was done.** The banner above `SOC_BAND_DRAIN_SCENARIO_NAMES` in `tools/hil_plant_sim.py` now states that both
offline mirrors derive from the tuple (`gen_dp_ems_table.SOC_BAND_DRAIN_SCENARIOS`, `ems_walk._sim_drain_scenarios()`).
`docs/modeling/ftp75c_regen_cycle_design_20260902.md` sections 4.5 and 10.4 state the measured realizable fraction 0.63
with its basis (campaign `hil_report_20260902_220604`); the modelled 70.7 % is kept and marked superseded.
`docs/HIL_SCENARIOS.md` records the `ems-mpc-single` end-of-Run topology on campaigns F, I and II. In
`tools/gen_dp_ems_table.py` `main()`, the overwrite refusal runs before `prepare_problem()` and the summary print
(`--dry-run` exempt; the late check stays as a backstop); two tests in `tools/test_gen_dp_ems_table.py` pin this.

**Why.** Four leftovers of campaigns D, E and F (legacy WORK_QUEUE 7b-b5, 7b-b7, 7b-b9 finding F6) left a banner naming
a symbol that no longer exists, a superseded 70.7 % figure, an undocumented single-source Run end, and a refused DP run
that solved and printed a full report first. The F6 check found the end topology flips with the plan polarity: battery
only (`switch` 0x26) on campaign I, fuel cell only (0x25) on campaign II.

**Deviations.** Campaign I data are cited beside campaign II, because the end topology depends on the plan polarity.
The documentation records the behaviour only; whether a single-source arm is released at Run exit stays with Q-08
FC-Only Re-Arm Persistence.

**Verification.** `grep -rn _SIM_SOC_BAND_DRAIN_SCENARIOS tools/` returns nothing. Agent: numpy set (miniforge;
test_gen_dp_ems_table, test_hil_plant_sim, test_ems_walk, test_mpc_ems) "1197 passed, 1 xfailed"; stdlib
(`--continue-on-collection-errors`) "5 failed, 2654 passed, 97 skipped, 1 xfailed, 2 errors". Orchestrator: re-ran
`tools/test_gen_dp_ems_table.py` after the merge, "103 passed"; ran the four reported stdlib failures on the pre-merge
commit `e8861a2` and all four fail there (pre-existing; the fifth needs numpy). The two collection errors are numpy-only
modules under the stdlib interpreter. Firmware targets not run (no firmware change).

**Follow-ups.** WQ-042 Stdlib Suite Repairs (the four pre-existing failures' causes, the collection guard, and the late
overwrite refusal in `tools/sdp_ems_solver.py`). Q-08 FC-Only Re-Arm Persistence gains the end-topology evidence.

---

Legacy work closed before 2026-11-23 is recorded in `docs/archive/WORK_QUEUE_legacy_2026-11-23.md`,
`docs/firmware-versions.md` and `docs/WORK_QUEUE_CROSSWALK.md`. No legacy entry is back-filled here; the
crosswalk lists each legacy closure as a proposal that awaits Ricky's ruling (D-99 Legacy Triage Depth).
