# HIL Suite Scenario Reference

This document catalogs every scenario that `tools/run_hil_suite.py` runs, grouped by
category. For each scenario it states what the scenario tests, the pass and failure
criteria, and why the test is useful. The authoritative definitions are the `SCENARIOS`
registry in `tools/hil_plant_sim.py` (stimulus, duration, electrical engine) and the
`FAULT_EXPECTATIONS` table in `tools/run_hil_suite.py` (scoring). This document
summarizes those tables; on any disagreement, the code wins.

## 1. How scoring works

Every scenario is judged on the same machinery, so the per-scenario entries below use
these terms:

- **Post-grace fault union.** Fault bits observed before `WARM_RESET_GRACE_S` (2.0 s)
  are attributed to the previous run's inherited latch, which the fw v23 between-run
  recovery clears. Judgement applies to bits observed after the grace bound.
- **`require` / `allow_only`.** A required bit must appear in the post-grace union.
  Any bit outside the allow mask fails the run. A scenario with no
  `FAULT_EXPECTATIONS` entry is expected fault-free.
- **`not_before_s`.** A required fault that latches before its own stimulus did not
  come from the stimulus and fails.
- **`survive_to`.** The board must be un-latched and in the stated `mainState` set at
  time *t* — positive proof that the run reached its own stimulus.
- **`signals_require`.** Positive trace evidence (CSV columns, switch bits, aux pin
  bits, edge latencies) that the objective was actually exercised. This field exists
  because "no fault" alone is satisfied by a run that does nothing.
- **`events_require`.** Evidence from the hi-fi engine's `.events.jsonl` sidecar
  (SCP cuts, rings), not grace-filtered.
- **Warm-reset tripwire.** A mid-run mainState 99 → non-99 transition marks the run
  INCONCLUSIVE unless the scenario whitelists it (`warm_resets_expected`).

Electrical engine: `"any"` scenarios run under the campaign's `--electrical-pref`
(default hifi); `"hifi"` scenarios always run the `hil_electrical.py` engine.

## 2. Baseline and disturbance scenarios

### steady (10 s, any engine)

- **Tests:** the quiescent baseline — bring-up completes, then a fixed aux load with
  no stimulus event at all.
- **Pass/fail:** no `FAULT_EXPECTATIONS` entry; any post-grace fault is a failure.
  The ~8 s of post-grace steady state supplies the campaign's baseline statistics.
- **Why useful:** it is the reference every other run's medians and variances are
  compared against, and the cheapest detector of a regression in bring-up or the
  idle operating point.

### step-load (10 s, any engine)

- **Tests:** a +1.2 A aux load step at t = 5 s — a bus disturbance the share loop
  must reject.
- **Pass/fail:** expected fault-free (no table entry). The post-step settled window,
  not just the transient, is the observable.
- **Why useful:** the simplest closed-loop share-rejection stimulus; a droop or
  share-loop regression shows here before it shows anywhere subtler.

### sag (9 s, any engine)

- **Tests:** a −5 V bus sensor-path disturbance for 1 s at t = 5 s, crossing
  `LIMIT_V_BUS_MIN` (12.0 V) — the real UV path (HIL_MODE.md test H2).
- **Pass/fail:** `FAULT_UV_BUS` is required, must not latch before t = 5.0, and no
  other bit may appear. Measured dwell on hardware: 19.887 ms against the 20 ms
  design.
- **Why useful:** it validates the leaky UV-dwell integrator and the latch path
  end to end, with the injected stimulus making the dwell timing exactly repeatable.

### v-bus-sense-offset (12 s, hifi only)

- **Tests:** the `UV_BUS_DWELL_LATCH_MS` threshold (20 ms of net accumulated
  under-limit dwell, `.ino:1460`) **from both sides**, in one run. Two sensed-`V_bus`
  excursions of −5.0 V take the measured rail to ≈ 10.9 V: the first lasts **12 ms**
  (t = 5.000–5.012) and must **not** latch; the second lasts **60 ms**
  (t = 8.000–8.060) and must. The 3 s gap lets `UV_BUS_DWELL_LEAK` (0.05) drain the
  first excursion's residue completely — it needs 12 / 0.05 = 240 ms of healthy bus,
  and gets 3 s — so the second excursion latches on its own 60 ms rather than on the
  pair's sum.
- **Pass/fail:** `FAULT_UV_BUS` is required with `not_before_s` = **7.0** — placed
  between the two excursions, so a board that latched on 12 ms of dwell fails here
  rather than passing as "it latched". Three positive signals: the excursion was
  genuinely below the limit for its whole duration; the bus recovered clear of the
  limit for the whole 3 s gap; and the latch (bit **plus** `FAULT_ERROR`) landed at or
  after the second excursion opened. Latch-instant band is **provisional** — derived
  from the geometry, not yet measured on this board.
- **Engine: hifi is required, and the mode is the experiment design.** Under the hi-fi
  engine `v_bus_offset` is **sense-path-only** (`ElectricalSim.v_bus_sense_offset`,
  added in `_rails()` and never seen by the node/diode/chopper network), so it perturbs
  the one quantity under test and nothing else. In simple mode the same offset is a
  real algebraic disturbance that the sources respond to, which would move the source
  currents, the droop split and the charger gate at the same time and confound the
  dwell measurement with all three.
- **Why useful:** this is the **home of the UV-dwell objective**, moved here in 2026-09
  from `handoff-sag`, which could never deliver it — that scenario's bus floor is
  reached on the BT rail behind an `OC_BT` latch, and the two must-NOT-latch replay
  entries (TP0178/TP0201) never cross the limit at all, so they accumulate 0.0 ms and
  are a *voltage* margin rather than a dwell one. `sag` holds the bus under the limit
  for a full second and latches, which a 5 ms threshold — or no filter at all — would
  also do. Only a paired sub- and supra-threshold excursion falsifies both failure
  directions.

## 3. Link-loss and watchdog scenarios

### comm-loss (12 s, any engine, `warm_resets_expected: 1`)

- **Tests:** the simulator stops transmitting for 2 s at t = 5 s — the firmware's
  hold-then-zero staleness ladder, the `ERR_HIL_STALE` latch, and the fw v23
  run-boundary warm recovery.
- **Pass/fail:** `FAULT_PI_TIMEOUT` (0x0010, aliased by `FAULT_HIL_LINK`) is
  required, not before t = 5.0, nothing else allowed. Exactly one mid-run warm reset
  is required; more is INCONCLUSIVE, fewer fails. Unchanged under `--pi-live`
  because the HIL stale clock keys on accepted injection frames only.
- **Why useful:** the only stimulus that exercises the full link-death → latch →
  boundary → warm-reset → auto bring-up sequence; it is also the acceptance test for
  the RT1987 warm re-close fix (the pre-charged-node soft-start).

### pi-silence (14 s, any engine)

- **Tests:** the firmware's Pi watchdog (`checkPiWatchdog()`, `PI_TIMEOUT_MS` 500)
  in isolation: the emulated Pi stops commanding at t = 8.0 while the injection
  stream keeps running at full rate.
- **Pass/fail:** `FAULT_PI_TIMEOUT` required, not before t = 8.0; the board must be
  in Run at t = 7.5; the `child_tx_healthy` check must confirm the injection stream
  was continuous (the 0x0010 bit is shared with `FAULT_HIL_LINK`, so attribution is
  by elimination); and the commanded motor current must fall by ≥ 2.0 A across the
  latch — the fault's consequence, not just its flag.
- **Why useful:** it closes a verified coverage gap. Every earlier stimulus that
  stopped commands also stopped injection, which trips the HIL staleness path
  instead; `pi_mute_after_s` mutes the commander alone.

## 4. Charging-path scenarios (Ag105)

### charge-cruise (15 s, any engine)

- **Tests:** the FC-path charge bring-up in Run state — `charge_goal` at t = 8.0
  opens `FC_CHARGE_ENABLE` on intent, the Ag105 settles to Charging, and the MPPT
  release is gated on readiness.
- **Pass/fail:** `FAULT_OC_FC` is **required**, not before t = 8.0, with the board
  alive in Run at t = 8.0. Operator ruling (b): FC-path charging plus cruise is
  infeasible by design (single-source operation against `LIMIT_I_FC_MAX` 1.4 A), so
  the OC latch validates the design boundary rather than failing the run.
- ⚠️ **Charger era (WP-1C, 2026-09-02):** the LATCH TIME is now provisional.
  With `ETA_CHG` = 0.88 the charger's bus draw falls to `V_pack/(eta*V_bus)`
  ~ 0.56 of its pack current, so `I_fc` climbs the same ramp more slowly and
  crosses `LIMIT_I_FC_MAX` later — predicted ~9.1 s against the 1:1-era
  measurement of 8.7221 s. Nothing numeric in the entry moves (`not_before_s`
  and `survive_to` are both the t = 8.0 charge_goal step). If an eta-era run
  shows `I_fc` peaking under 1.4 A the latch becomes unreachable, and the fix is
  a ceiling or a load on the scenario, NOT a relaxed expectation.
- **Why useful:** it asserts a known hardware incompatibility positively, so a
  future change that silently relaxes the limit or the single-source behaviour
  becomes a visible diff.

### charge-regen (45 s, any engine, EMS `regen-harvest`)

- **Tests:** regen-path charging: continuous deceleration ramps steeper than the
  coast rate drive the commanded current negative, `charge_goal` is asserted only
  inside braking windows, and the Ag105 is fed through REGEN + MOT_PWR with
  `MPPT_DISABLE` held low.
- **Pass/fail:** completely fault-free; must survive to the first braking window
  (t = 14.0) in Run; `REGEN_ENABLE` must be set for ≥ 0.5 s inside braking window 1;
  and `I_charge` must exceed **0.03 A** through that path (lowered from 0.5 A by
  WP-C when the current stopped being bus-sourced; **re-derived unchanged** by
  WP-1C, because the eta-era cap is OUTPUT-referred and the same 0.32 W of
  harvest now delivers `ETA_CHG*p_regen/V_pack` = 0.036 A instead of the
  input-referred 0.018 A — the floor is more conservative than when it was
  written, not less). Charge ceiling is de-rated to
  1.6 A so the shared draw keeps a 37 % per-channel margin.
- **Why useful:** the regen PATH coverage — the firmware's branch selection
  (REGEN high with FC_CHARGE low, `MPPT_DISABLE` low) under a stimulus that
  genuinely holds a negative command. The original scripted design coasted
  instead of braking and latched OC before its first braking window; the positive
  signal checks prevent that regression class.
- ⚠️ **Caption corrected by WP-C (2026-09-01):** this entry used to say the
  charge seen here was bus-sourced because the plant floored regen power. The
  floor is gone (`docs/HIL_PLANT.md` §3.4) and the current IS harvested. What is
  still true is that this scenario's 1.000 m/s² command is only 5 % over the
  coast rate, so the captured force is ~0.16 N and the harvest is in the
  millijoules — it is a **path** test. `regen-harvest-true` is the **energy**
  test. ⚠️ Pre-WP-C traces of this scenario are not comparable with post-WP-C
  ones (the braking force is now clipped).

### regen-harvest-true (46 s, **hi-fi required**, EMS `regen-harvest-hard`)

- **Tests:** genuine kinetic-energy capture, end to end. Three hard braking
  windows (3.0 → 0.4 m/s commanded at 1.733 m/s², which the rig **cannot**
  achieve — the regen clip caps the braking force at `K_F · VESC_REGEN_I_MAX_A`
  = 1.13 N, so the realized decel is ~1.352 m/s² and the drive controller sits on
  its negative rail for the whole window). `charge_goal` is asserted inside each
  window, so the Ag105 is fed through REGEN + MOT_PWR.
- **Why hi-fi is REQUIRED, not preferred:** the chopper objective is an
  `events.jsonl` `chopper_clamp` episode, and only the hi-fi engine emits events.
  Simple mode models the same clamp (`Plant.step()`'s lumped V-MOT node) but has
  nowhere to report an episode.
- **Pass/fail:** fault-free; in Run at t = 14.0; `REGEN_ENABLE` set for ≥ 0.5 s
  inside braking window 1; `I_charge` ≥ 0.045 A through that path (harvested, not
  bus-sourced); `V_rgn` ≥ 17.9 V inside the window and held there for ≥ 800 ms
  (the bench signature — V-MOT lifting onto the 18.1 V clamp with V_bus unmoved;
  **measured 1173 ms of continuous dwell** on campaign `hil_report_20260902_011926`, so
  the 800 ms floor stands with 47 % of headroom and is not re-derived);
  every coalesced `chopper_clamp` episode ≥ 0.01 J; at least one episode
  ≥ **0.65 J**; and ≥ **1.9 J** of clamp energy over the run.
- ⚠️ **Charger era (WP-1C, 2026-09-02) — the two chopper-energy bounds were
  re-derived and the three signal bounds were not.** With the regen cap
  OUTPUT-referred the Ag105 takes about twice the pack current out of the same
  window and the chopper, a residual absorber, burns what is left. Measured on a
  plant probe reproducing this scenario's window (hi-fi, 1.5 s, v0 3.0 m/s,
  i_cmd −12 A, ceiling 1.6 A): chopper **1.3043 J** per window with the charger
  against 2.1741 J with the ceiling at zero, `I_charge` peak **0.1469 A**, clamp
  dwell **1026 ms**. Against the 1:1-era campaign measurement (2.3–2.9 J per
  window, 0.0677 A, 1148 ms) that is a halving of the energy, a doubling of the
  pack current and an 11 % shortening of the dwell — which is why energy and
  dwell had to be re-derived separately: the clamp is a VOLTAGE clamp, so the
  charger lowers the chopper's residual current, not the node voltage. The
  energy floors follow the measurement (3.0 → 1.9 J total, 1.0 → 0.65 J per
  episode); the `I_charge`, `V_rgn` and dwell floors are unchanged and are now
  further under their expectations than when they were written.
- ⚠️ **All five bands remain `provisional`** — the two energy floors come from
  an offline plant probe and the other three are 1:1-era campaign measurements
  re-checked against it. Re-derive them from the first eta-era campaign.
- ⚠️ **THE `sw_ring` VERDICT AND THE CLAMP THIS SCENARIO REQUIRES WERE IN
  STRUCTURAL CONFLICT BY 50 mV** (found campaign `hil_report_20260902_220604`,
  fixed 2026-09-03). `Rt1987._open()` adds a FIXED 1.95 V load-dump ring
  allowance at every cut above 50 mA, so its implied node ceiling
  `V_ABSMAX − 1.95` = 18.050 V sits **below** the chopper clamp's
  forward-conduction state `V_CHOPPER_TRIP − RT_V_FWD` = 18.065 V — which this
  scenario REQUIRES for ≥ 800 ticks. Every commanded `REGEN` open at the end of a
  braking window therefore raised `over_absmax` on a correct board (three events,
  `i_cut` 0.065 A, estimated peak 20.0139 V, over by 13.9 mV, against a physical
  ring of 0.80 mV). The VERDICT is now gated on the load-dump class
  (`hil_electrical.SW_RING_LOAD_DUMP_I_A` = the firmware's own
  `SHARE_CUT_MAX_HANDOFF_A` 0.5 A); the events and their `peak_v` are still
  emitted, `V_ABSMAX` is not relaxed, and `docs/HIL_PLANT.md` §8.5 carries the
  physics. Campaign `20260902_041414` passed only because its 2 kΩ bleed had
  pulled the node ~2 V off the clamp before the window closed.
- ✅ **BLEED-ERA MEASUREMENT (campaign `hil_report_20260902_220604`), floors
  UNCHANGED.** With `R_NODE_BLEED_OTHER` 60 kΩ the residual clamp no longer
  releases mid-window, so the run coalesced **3** `chopper_clamp` episodes where
  the previous campaign had 6: clamp dwell **1418 ticks** (was 1227, +15.6 %),
  largest episode **2.6707 J** (was 1.5938, +67.6 %), run total **7.9741 J** (was
  6.3578, +25.4 %), `V_rgn` peak 18.1732 V, `I_charge` peak 0.1333 A. The 1.0 J /
  3.0 J / 800-tick floors are **held**: each is 35–53 % under the LOW end of the
  two-era spread, which is the margin class they have always carried, and pinning
  one era's episode coalescing into a cross-era bound would not survive the bench
  bleed calibration that is still outstanding.
- ⚠️ **Do not read SoC direction here.** The harvest is single-digit joules
  against a pack simultaneously carrying the bus, so pack SoC still falls across
  the run. Read `I_charge`, the clamp event's `energy_j`, and the plant's
  `regen_energy_j` counter.
- **Why useful:** the first scenario in the suite with energy behind the regen
  path, and the only coverage of the chopper clamp — the queued "chopper
  coverage" item. It also asserts the physical asymmetry the board is designed
  around: the TL431 chopper is the fast primary clamp and the Ag105 the slow
  secondary, so the first ~0.5 s of each window is burnt rather than banked.

### charge-fault (25 s, any engine)

- **Tests:** the charger input rail collapses at t = 20 s after charging is
  established — the GENSTAT decode and the charger-loss path.
- **Pass/fail:** fault-free (GENSTAT 000 is a non-error status and
  `FAULT_I2C_CHARGER` is unreachable under HIL_SIM, so the correct response is to
  drop readiness and carry on without latching); the board must survive to t = 20 in
  Run; and `I_charge` must exceed 0.5 A in (8, 20) s, or the collapse tests nothing.
  Charge ceiling de-rated to 0.8 A so the run survives to its own stimulus.
- **Why useful:** an earlier version latched OC_FC 14 s before its own stimulus and
  still passed under the old permissive table; the `survive_to` + positive-signal
  pair is the fix, and the scenario is the only input-loss coverage the charger has.

### charge-to-full (130 s, any engine, suite forces `--soc0 0.990`)

- **Tests:** the Ag105 Fully-Charged / CV path at standstill: CC charging from
  SoC 0.990 reaches the 0.995 threshold (predicted ~t = 100, measured offline at
  98.90 s), GENSTAT 011 with the CV flag, and the current taper — plus the
  firmware's deliberate no-action response to FULL.
- **Pass/fail:** fault-free; in Run at t = 60; `I_charge` ≥ 0.8 A during CC;
  GENSTAT 011 and the CV flag each held ≥ 0.5 s after t = 60; `I_charge` ≤ 0.05 A
  after t = 125; and `FC_CHARGE_ENABLE` still open after t = 110 — the no-action
  baseline asserted positively.
- **Why useful:** the first run in the suite ever to reach AG105_ST_FULL, and it
  pins the "firmware does nothing on FULL" policy so a future change to it must
  fail a check rather than land silently.

### mppt-tracking (45 s, any engine, EMS `mppt-harvest`, `mppt_emulation` on)

⚠️ **THE OBJECTIVE INVERTED AT fw v24 (2026-09-01).** Everything below describes
the fw v24 expectation; the fw v23 record it replaces is kept at the end.

- **Tests:** the Ag105 MPPT input-voltage threshold made causal, AND — from fw v24
  — the firmware's **threshold manager**. The regen path holds `MPPT_DISABLE` low.
  On the low-cruise FC-path windows the module's threshold is whatever count the
  board reports on observation-frame byte 15: fw v24 writes reg `0x02` to
  (windowed-min `V_chg` − 3.0 V), clamped in COUNTS to **[15, 27] =
  12.320–13.376 V**, i.e. under the ~15.95 V bus — so the module stops refusing and
  cruise harvest HOLDS.
- **Pass/fail:** fault-free; in Run at t = 39.1; `MPPT_DISABLE` held low for the
  entire first braking window; the pin released (≥ 300 ticks high) across the cruise
  windows; **`MPPT_DISABLE` rose 3–8 times** in that span (phase-free edge census —
  one rise per charge window; the fw v23 hunt is ~69); `I_charge` ≥ 0.25 A;
  **GENSTAT 001 (Low Power) NOT sustained** (≤ 50 ticks, transient only);
  **`MPPT_EN` and `PWR_TRACK` both set** ≥ 1500 ticks; and, from the new
  `mppt_thresh_cnt` CSV column, a **written** reg-`0x02` count (bit 7 clear, i.e.
  not the `0xFF` resistor sentinel) for ≥ 9000 ticks after t = 28.1, with the count
  inside **[15, 27]**.
- ⚠️ **THE CRUISE TRIPWIRE'S WINDOW NOW OPENS AFTER THE MIRROR IS LIVE**
  (campaign `hil_report_20260902_220604`, fixed 2026-09-03). The
  operating-point tripwire (`mppt_threshold_peak_tripwire`, count ≤ 21) used to
  open AT `EMS_MPPT_CRUISE_WINDOWS[1][0]` = 28.1 s. That excluded the BRAKING
  window but not the value the mirror CARRIES OUT OF IT: the HIL mirror is the
  instantaneous `V_chg`, recomputed only on a settled POWERED tick and FROZEN
  across the dark gap in between (EPROM semantics — the unpowered path re-arms
  the session and deliberately keeps `ag105MpptRegCnt`). Measured geometry:
  `REGEN` closes 28.0063 s, `FC_CHARGE` opens 28.4268 s, the first mirror-live
  tick is 28.9494 s — so the frozen braking value **27** was carried **849 ticks**
  into a window written to exclude it, and the tripwire failed a correct board.
  The left edge is now DERIVED as `EMS_MPPT_CRUISE_WINDOWS[1][0] +
  EMS_MPPT_CRUISE_LEAD_IN_S + AG105_SETTLE_S + 0.2` ≈ **29.1 s**, and
  `mppt_threshold_moved` is re-pointed at the same window (it read a range of 12
  in both 2026-09-02 campaigns for the WRONG reason — the carried 27 down to the
  harvest floor; on mirror-live ticks the range is **2**, bins 15/16/17 only, in
  each of campaigns 011926, 041414 and 220604 — the 18/19 bins fall in
  28.949–29.100 s, inside the 0.2 s settle pad). **The ≤ 21 band is
  UNCHANGED and must not be widened to 27:** on mirror-live ticks the measured
  peak is 19 in both bleed eras, and the harvest operating point [15, 19] has not
  moved. The artifact **cannot occur on hardware** — the real
  `ag105ManageMpptThreshold()` gates its `V_chg` window on
  `fcChargePathIsPowering()`, so regen is structurally excluded.
- **Bleed-era anchors for this scenario** (campaign `hil_report_20260902_220604`,
  against `20260902_041414`): braking-window clamp dwell **1962 of 2100 ticks**
  (was 1035), chopper **0.9132 J** per window (was 0.4908), full-run ticks at
  count 27 **6635** (was 2164 — the intermediate ratchet bins 21–26 vanish because
  the mirror never leaves the clamp mid-braking). Harvest unchanged:
  ∫`I_charge` 2.1137 C (+0.47 %), `I_charge` peak 0.8815 A, `I_fc` peak 1.1638 A.
- **Why useful:** it is the only scenario that can tell "the hunt is absent because
  fw v24 fixed it" from "the hunt is absent because the charge windows never
  opened" — the threshold count on the wire is positive evidence a charge window
  opened (the fiat mirror's own derived value, not evidence the real manager
  executed), and a run
  against a fw v21–v23 flash (16-byte frame, blank column) FAILS the count checks
  loudly instead of passing vacuously. **R1 (is an MPPTS resistor fitted?) is no
  longer a contingency:** Table 7 encodes reg `0x02` 0–250 as register mode and
  ≥251 as the resistor, so a firmware write overrides any fitted resistor.
- **✅ CALIBRATED (2026-09-01, campaign `hil_report_20260901_080905` — 15/15 PASS).**
  Every band above is now measurement-backed: rise census **(3, 5)** (measured 3, the
  exact structural prediction); `tracking_engaged` **2400** (measured 2902);
  `charging_occurred` **0.70 A** (measured peak 0.8815, and above the fw v23 hunt's own
  0.4848 peak, so a hunt regression fails it too); `threshold_written` **12600**
  (measured 12900/12900); `refusal_absent` **20** (measured 0, against fw v23's 1481);
  observed count band **[15, 19]**. ⚠️ **THE FLOOR BINDS, and the eta era did not lift the
  count** (measured 2026-09-02, campaign `hil_report_20260902_011926`). `ETA_CHG` = 0.88
  raises `V_chg` by **+0.487 V** in the mean and **+0.774 V** at the window minimum, and
  the band was predicted to move up to about 21–22. It did not: the cruise **peak is 19**,
  because `V_chg` still sags to ≈ 14.45 V under charge, so (windowed minimum −
  `AG105_MPPT_MARGIN_V` 3.0 V) = 11.27 V — below `AG105_MPPT_N_FLOOR`'s 12.320 V. The
  effective margin is ≈ 2.13 V, not 3.0 V, over roughly 85 % of the harvest. Write a
  cruise tripwire on this count as a **peak-reaching** bound (a `min_value` on the peak),
  window it clear of the regen-lifted braking windows — where the HIL mirror alone reaches
  27 — and do not re-provisionalise the band on the eta change alone. Two additions came
  out of the same campaign:
  a **`column_range_at_least` ≥ 1** witness (`mppt_threshold_moved`; the bound was
  ≥ 2 until 2026-09-03, when the re-pointed cruise window was measured at a range of
  EXACTLY 2 in campaigns 011926, 041414 and 220604 and the check was found to be
  passing with zero margin), because the count
  PERSISTS across runs — it carried in at 15 from the predecessor, so the level check
  alone would pass on a run in which the manager never executed — and an **`I_fc` ≤
  1.30 A** tripwire (`mppt_fc_headroom`, measured peak 1.1638), because the OC budget
  below is this scenario's tightest margin and was unasserted until a latch. The
  `mppt_threshold_floor` check also changed KIND: `min_value` judges the *peak* and was
  vacuously true, so it now uses `floor_min_value`, which judges the in-window minimum.
  Only the range bound stays provisional (one hi-fi campaign; the ratchet span depends
  on how far `V_chg` sags under charge, and the simple engine's sag is unmeasured).
- **⚠️ HIL-MIRROR BOUNDARY.** Under `HIL_SIM` the reg-0x02 count is computed by the
  mirror from the clamp arithmetic and published on frame byte 15 — the real write path
  is bypassed, and the fw v24 threshold **manager is never called at all**. The mirror is
  gated only on `chargerHasPower()`, so unlike the manager it also runs on the REGEN path,
  where regen lifts `V_chg` toward the 18.1 V clamp: the mirror reads **27** inside a
  braking window (switch 0x2f) where the board would hold 15–19, and 11.8 % of a run's
  ticks differ by up to 12 counts. Any count read inside a braking window is a mirror
  artifact by construction. An HIL run validates the arithmetic, the clamp band and the frame
  plumbing; it says NOTHING about the write policy, the deadband, the ≤2-per-session
  ratchet or the ≤8-per-boot EPROM budget. The campaign's 5-step-per-second ratchet is a
  mirror artifact and must never be cited as write-budget evidence.
- **⚠️ The realized FC-path margin narrows.** The budget is unchanged (0.15 aux +
  ~0.06 motor + 1.0 ceiling = 1.21 A against `LIMIT_I_FC_MAX` 1.4 A, 14 %), but the
  hunt used to hold the mean charge current near HALF the ceiling, so that budget
  was never actually drawn. Continuous harvest draws the full ceiling. A first
  fw v24 campaign latching `FAULT_OC_FC` here is a budget finding (lower
  `chg_i_ceiling_a`), not a firmware defect. **Measured 2026-09-01: it did not — peak
  `I_fc` 1.1638 A, a 16.9 % margin, 3.8 % *under* the budget** — and that margin is now
  asserted directly by the `mppt_fc_headroom` tripwire rather than left to the fault
  path.
- **fw v23 BASELINE, RETIRED (kept because a regression reproduces it):** the hunt
  was measured twice — `MPPT_DISABLE` toggles **138** (`hil_report_20260831_191509`)
  and **134** (`_222036`), a 2.9 % move, while the median hunt PERIOD repeated to
  0.02 % (**40.0575 ms** against the 40.05 ms record). The period was the stable
  observable and the count was not: the count is the period divided into a window
  whose ENDS are decided by where the cruise windows fall relative to a toggle, so a
  sub-period shift at either end changed it by ±1 with nothing physical moving. The
  scored ceiling was 2200 ticks high; the ~3000-tick "stuck released" outcome it
  excluded is now the EXPECTED one, which is why it was replaced rather than
  re-tuned.

## 5. Source-model endurance

### soc-depletion (300 s in the suite, any engine, suite forces `--soc0 0.82`)

- **Tests:** a sustained battery-only load (share railed to 0.0, so FC_BUS is cut
  and BT carries everything): V_batt walks down the OCV curve to
  `LIMIT_V_BATT_MIN` — the honest UV_BATT path, and the thesis W7 drained-pack
  reading (`docs/hil_campaign_plan_fw39.md` section 4.5).
- **Pass/fail:** `FAULT_UV_BATT` is **required**, latched at or after t = 13 (the
  end of the load ramp; an earlier latch is a load-step sag, not depletion), and
  it is the only fault allowed; the board must survive the load ramp to t = 13 in
  Run; and the SoC must fall by ≥ 0.05 over the run. The two proofs are
  conjunctive: the latch stops the draw, so a latch early enough to be a sag
  leaves the fall short of 0.05.
- **Design (WQ-069, 2026-11-30).** The fw v30 floor is an armed leaky dwell: it
  arms on any post-bring-up tick with the BT pair closed and V_batt ≥
  `V_BATT_ARM_THRESH` 7.8 V (Idle as well as Run), adds dt below 7.4 V, leaks
  0.05 dt above it, and latches at 1000 ms. The old `--soc0 0.20` start (OCV
  7.40 V) never armed it, so Block A (`hil_report_20261130_223358`) walked V_batt
  to 5.43 V with no latch. At `--soc0 0.82` (OCV 8.008 V) an offline replay of
  the Block A board's actuator words into the hi-fi plant gives: armed in Idle at
  ~0.62 s, 0.19 V above the arm threshold; loaded V_batt 7.523 V at 16 s (+0.12 V
  over the floor); V_batt falling ~0.45 mV/s at a constant 38.85 W of pack power;
  crossing 7.4 V at **238.34 s**, latch at **239.34 s**, SoC 0.7536 (a fall of
  0.066 = 1.32× the 0.05 floor). The same replay at the Block A soc0 reproduces
  the board's V_batt to 4 decimals.
- **Uncertainty budget.** The plant is deterministic given the board's actuator
  words, so the residual is pack power: ±1 % moves the latch ∓17.5 s (±2 %:
  205–275 s), and soc0 ±0.01 moves it ±35 s. The 300 s duration is the predicted
  latch + 61 s, which covers −3.5 % of pack power. The OCV/Rs curve itself is
  `TODO(calibrate)` (`tools/hil_electrical.py` `BatterySource`).
- **Why useful:** the only long-horizon pack-model coverage, and the only path to a
  genuine (not sensor-injected) UV_BATT. History: the 2026-08-30 derivation
  (`--soc0 0.20`, 400 s, a disjunctive SoC-fall-or-latch proof) was built for the
  fw v5 6.2 V floor, where the latch at soc ≈ 0.113 foreclosed the fall; it
  measured a latch at 270.7 s in that era.

## 6. EMS (Mode A) scenarios

### 6.0 Strategy roles, and the cross-run EMS frontier check

#### Standing rule: every EMS strategy gets the full command band

⚠️ **OPERATOR RULE, 2026-09-02.** Every EMS strategy has access to the full
firmware command band **[0.15, 0.85]**, and the benchmarks are strategies for
this purpose. A bound solved over a control set narrower than the one the
causal policies use is not a bound on them: before this rule the DP grid was
[0.25, 0.75] while `SdpStrategy.clamp_share()` clamped to the band, so on every
`ems-*-sdp` leg the causal run BEAT its own lower bound.

The band is taken from `governor_model.GOV_CONST["DROOP_R_MIN"/"DROOP_R_MAX"]`
and never re-typed. Commanding the rails is safe because
`updateShareSetpointCutoff()` compares **strictly**, so 0.15 and 0.85 are IN
band, and the firmware carries `SHARE_CUTOFF_HYST` 0.01 beyond them on top of
that. `sdp-v4` has railed at 0.8500 on 100 % of ticks across campaigns
`20260902_011926` and `20260902_041414` with zero hazard cuts.

**Single-source commands (share 0 and 1) are MPC-ONLY** (operator ruling,
2026-09-02). The MPC is to gain them as candidates; the **DP and the SDP are
not**. A single-source command is issued through the **setpoint latch** rather
than through the share loop, and it is subject to the fw v25 **share-cut load
guard** (the doomed channel is cut only when its own current is at or under
0.5 A). It is NOT two more points on the share axis.

✔ **IN THE SEARCH SINCE 2026-09-03**, on the operator's **rollout-time test**
ruling. The candidate enumeration was held until then because the cut guard
reads the doomed channel's own current, which depends on the share the plan held
in the previous stage, while the planner's stage tables are control-independent
by construction. The resolution: the two candidates are offered at **block 0
only**, and admissibility is decided per decision by rolling the real
`GovernorModel` forward from the committed shadow state and evaluating the guard
on that path. `docs/modeling/mpc_design_20260901.md`, section 2026-09-03, has
the design, the admissibility statistics and the Gate-2 table.

The measured single-source bus law is what a latched stage is billed on
(`hil_plant_sim.single_source_bus_law()`, and `mpc_ems.build_demand()`'s
`source_mode`), and it matters: the peak bus falls 15.42 V two-source to
14.99 V FC-only.

⚠️ **THE READING RULE IS NOW PER LEG.** `ems-mpc-single` is the only registered
scenario that arms `mpc_single_source`; there, exactly 0.0 and exactly 1.0 are
legal commands, the two band checks exempt them and report the exempt count, and
any *other* value outside `[0.15, 0.85]` is still a defect. On **every other
leg** the old rule stands unchanged: a commanded share outside `[0.15, 0.85]` is
a defect.

⚠️ **The gain is on the SoC lever, not on a loss.** The offline walks move
equivalent hydrogen by **0.01–0.43 %** while the hydrogen headline moves up to
**49 %**, because a stage commanded at share 0 burns no hydrogen and the battery
pays for it. Quote the pair. This is a control-set completeness change, not a
performance one.


Alongside the frontier check, every scenario in this section is also ranked
INDIVIDUALLY against a dynamic-programming baseline solved to that run's own
terminal state of charge. The post-analysis pass
(`tools/hil_report_analysis.py --matched-dp`) reads solved baselines out of the
results database at `tools/dp_db/` and renders a per-campaign
"Delta-SoC-matched DP comparison" table. A cached baseline is accepted only
within 1e-5 SoC of the run's own terminal state of charge, which is 0.5 % of
these cycles' whole swing; a wider match reports a deviation that is not the
run's. It never solves by default, because a matched baseline costs seconds on
the 61 s cycles here and tens of minutes on FTP-75; baselines are populated
ahead of time with `tools/dp_results_db.py prefill`. The procedure, the two boundaries on the
comparison (no regen term in the DP demand model; the dynamic-versus-DC-gain
Gfc bias; the run-era auxiliary preload) and the prefill cost per cycle are in
`docs/HIL_USER_MANUAL.md` section 5.


Every EMS strategy carries a **role** in `hil_plant_sim.EMS_STRATEGY_META`
(`policy_file` + `frontier_eligible`), and the role decides how a run's energy
numbers may be read.

| role | strategies | what a run's `h2_cum_g` / `delta_soc` mean |
|---|---|---|
| **frontier** (`frontier_eligible: True`) | `soc-band` (causal heuristic, the eq-H2 **reference**), `sdp-v3` (causal calibrated policy, the **candidate**), `dp-replay` (non-causal offline **bound**) | an energy-management result, ranked by the frontier check below |
| **demonstration** (`frontier_eligible: False`) | `sdp-v2`, `hold-5050`, `regen-harvest`, `mppt-harvest`, the four `y-*` profiles | a measurement of the MECHANISM the run puts on the wire — **not** a competitive score. These runs are excluded from the frontier check by construction and carry a demonstration banner in REPORT.md and in their per-run `ANALYSIS.md`. |

**The EMS frontier check** (`run_hil_suite.py`, `evaluate_ems_frontier()`) is the
suite's only CROSS-RUN assertion. It exists because an energy-management result is a
comparison and no per-run threshold can express one: campaign `20260901_000816`
shipped 53/53 PASS with a 9.9 pp policy regression in it. Legs are compared on
SoC-corrected hydrogen,

```
eq_H2(run) = h2(run) - (dSoC(run) - dSoC(ems-soc-band)) / lambda
```

so a leg that ends with more charge left is **credited** the hydrogen it did not
have to burn. `lambda = 0.41 SoC/g` is the MEASURED share lever (campaign
`20260831_191509` priced share-shifting at 0.409–0.415 SoC/g on two independent
stimuli; the offline DP solve says 0.405). The two assertions are

- `eq_H2(ems-sdp) <= 0.98 x eq_H2(ems-soc-band)` — the optimal-by-construction leg
  must beat the heuristic by at least 2 %, and
- `eq_H2(ems-sdp) <= 1.06 x eq_H2(ems-dp-replay)` — it must stay near the
  non-causal bound it cannot reach. ⚠️ 1.06 is a first-campaign bound on the
  calibrated artifact; the intent is to **tighten it to 1.03** after two `sdp-v3`
  campaigns have measured the leg's spread.

Verdicts other than PASS: **KNIFE-EDGE** when the verdict flips anywhere inside the
measured lambda band \[0.409, 0.415] (lambda is known to ~1.5 %, so such a result is
not a result — neither PASS nor FAIL); **UNVERIFIED** when a leg is missing, skipped,
or failed its own checks, or when the legs' `delta_soc` differ by more than 0.010 SoC
(the correction is a linear extrapolation and is not credible over a large gap).
Anything but PASS counts as a failing suite run and is NAMED in REPORT.md — a
silently dropped leg is exactly how the regression above went unnoticed.

⚠️ **Charger era (WP-1C, 2026-09-02) — both tuples' THRESHOLDS are held and
both are now marked `provisional`.** In each tuple the reference leg is the only
charging leg, so `ETA_CHG` = 0.88 changes the reference's hydrogen while the
charge-free candidate and bound do not move at all. Governor walk, 1:1 era →
0.88 era:

| tuple | vs_reference | vs_bound | threshold |
|---|---|---|---|
| `cycle61` | 0.859 → **0.958** | 1.001 → 1.001 | ≤ 0.98 / ≤ 1.06 |
| `ftp75` | 0.984 → **0.964** | 0.998 → 0.998 | ≤ 1.02 / ≤ 1.06 |

The 0.98 ask survives with 2.3 % of headroom where it had 14 %. It is kept
because 2 % is still an order of magnitude above the ~0.05 % run-to-run h2
spread and the offline eta-era result is a 4.2 % candidate win — an ask the
policy clears rather than scrapes. It is now a TIGHT ask, and a first eta-era
reading just over 0.98 is a calibration event, not a policy failure. The 1.02
drive-cycle ask moves the other way: it was derived from an OLD-era −0.01 %
DP-vs-`soc-band` tie, and at eta 0.88 the DP's eq-H2 margin over `soc-band` on
that stimulus is −3.4 %, so 1.02 is now conservative rather than knife-edge.

⚠️ **A leg's charger era is now part of the stimulus-coherence precondition.**
`eta_chg` joined `EMS_FRONTIER_STIMULUS_KEYS`, read from each run's own
`.meta.json` sidecar rather than from the scenario registry (no scenario
declares it — it is a plant constant). An ABSENT value is the 1:1-era sentinel,
not "unknown", so a pre-eta CSV mixed into an eta-era campaign fires the
mismatch; a leg that has not run yet is simply not compared, so a partial
campaign does not.

**A second frontier, at drive-cycle scale (2026-09-01).** The check is now a
registry (`run_hil_suite.EMS_FRONTIERS`) rather than one tuple, and the second
entry runs the same three roles over the 340 s FTP-75 segment:

| id | reference | candidate | bound | vs reference | vs bound |
|---|---|---|---|---|---|
| `cycle61` | `ems-soc-band` | `ems-sdp` | `ems-dp-replay` | ≤ 0.98 x | ≤ 1.06 x |
| `ftp75` | `ems-ftp75-socband` | `ems-ftp75-sdp` | `ems-ftp75-dp` | ≤ 1.02 x | ≤ 1.06 x |
| `cycle61-mpc` | `ems-soc-band` | `ems-mpc` | `ems-dp-replay` | ≤ 0.98 x | ≤ 1.06 x |
| `ftp75-mpc` | `ems-ftp75-socband` | `ems-ftp75-mpc` | `ems-ftp75-dp` | ≤ 1.02 x | ≤ 1.06 x |

The two MPC tuples (2026-09-02) reuse their sibling's reference, bound and
thresholds verbatim; only the CANDIDATE differs, so the difference between the
`cycle61` and `cycle61-mpc` records is the difference between `sdp-v4` and
`mpc-sto` and nothing else. Both carry
`stimulus_mismatch_exit_affecting: False` for one campaign, exactly as `ftp75`
does.

**The MPC and SDP candidates are tied, and must not be ranked against each
other.** On the loss-map-era walk `cycle61-mpc` reads vs_reference **0.9691** and
vs_bound **1.0001**, against `cycle61`'s 0.9696 / 1.0006; `ftp75-mpc` reads
0.9735 / 0.9978 against `ftp75`'s 0.9737 / 0.9979. Both separations are inside
the repeatability floor.

⚠️ Their vs-bound arm is **structurally near 1.0**: the MPC opens zero
charge windows in every Gate-2 walk, so it and the bound differ only along the
share lever — and the eq-H2 exchange rate IS that lever's rate. Do not tighten
`vs_bound_max` on a charge-free reading; see §6.1.

⚠️ **The drive-cycle bands do NOT assume the DP wins, and that is the
substantive difference.** The offline solve measured the DP at **−0.01 % vs
`soc-band` at matched terminal SoC** on this cycle — a tie, not the −14.33 %
the 61 s cycle shows. The DP's advantage lives on the low-demand synthetic
cycle, where share-shifting has room to move. Demanding a 2 % improvement at
drive-cycle scale would therefore fail a CORRECT candidate against a reference
the optimum itself only ties, so `vs_reference_max` is **1.02** — "not
materially worse", which is the whole available claim at this scale. The number
is **PROVISIONAL** (derived from the offline tie plus the ~0.05 % run-to-run h2
spread, not measured) and is rendered with that qualifier; re-derive it from the
first campaign that evaluates the tuple.

**Stimulus coherence: both FTP-75 splits are RESOLVED (2026-09-01).** eq-H2
corrects for SoC, not for demand, so legs that ran different stimuli are ranked
on the stimulus difference. A precondition checks the legs' `ems_v_profile` /
`duration_s` / `ems_run_exit_s` / `aux_preload_a` / `chg_i_ceiling_a` against
the registry BEFORE any comparison — knowable before a run starts, which
matters when the alternative is 17 minutes of incomparable numbers. It used to
find two splits in the FTP-75 tuple, and finds none today:

1. **The load-bearing one, resolved by removal.** `ems-ftp75-sdp` ran
   `FTP75_SDP_PRELOAD_A` = 0.45 A while the reference and bound ran
   `FTP75_PRELOAD_A` = 0.65 A, so the candidate carried 0.20 A less
   housekeeping load for 340 s — roughly 1.1 kJ of bus energy it never
   supplied — and would have "won" on avoided load. The operator ruling took
   `aux_preload_a` to **0.0 on every drive-cycle scenario**, so both constants
   now hold the same value. Neither of the two resolutions recorded here
   before was taken; the current budget that forced the split apart is no
   longer binding (the governed FC peak on the 0.85 branch is 0.7046 A against
   `LIMIT_I_FC_MAX` 1.4 A).
2. **The second one, resolved by declaration — and it had to be.** The two
   policy legs capped the Ag105 at 0.8 A while the reference leg declared no
   cap and would have run at 2.5 A. It was inert only because the preload
   foreclosed `soc-band`'s charge branch, and the preload removal REOPENS that
   branch, so the split would have become live. `ems-ftp75-socband` now
   declares the siblings' **0.8 A**. `ems-ftp75-5050` still declares nothing,
   correctly: `hold-5050` never commands `charge_goal` and is not a leg of
   this tuple.

So the `ftp75` frontier is expected to render a real verdict from here on.
`stimulus_mismatch_exit_affecting` stays **False for one more campaign** — no
campaign has yet evaluated this tuple, so the first one to do so should confirm
the precondition passes before a mismatch is made exit-affecting. The `cycle61`
tuple's own coherence IS exit-affecting already: its three legs are documented
to share one stimulus object, so a split there would be a regression.

⚠️ **Baseline-era boundary.** Campaigns up to and including
`hil_report_20260901_151156` ran the FTP-75 legs at 0.65 A (0.45 A on the SDP
leg). Their hydrogen and SoC totals are NOT comparable with anything after
2026-09-01: 5050 0.0647 g / ΔSoC −0.02648; socband 0.09159 / −0.01533; sdp
0.0622 / −0.01845; dp 0.09291 / −0.01478. `constants_hash` moved, and so did
the `ems-ftp75-dp` table's `profile_fingerprint` (`aux_preload_a` is a
fingerprinted key, so a stale table is refused at load).

⚠️ `h2_cum_g` is the Gfc **model's estimate**. The map is scale-portable, but the
coefficients are not identified against this rig's stack (`TODO(calibrate)`), so
every frontier number is a RANKING on one rig and not an absolute mass.

### ems-drive-cycle (58 s, any engine, EMS `hold-5050`)

- **Tests:** a full accelerate / two-level cruise / decelerate / stop drive cycle
  commanded by the emulated Pi EMS layer at 50 Hz, ending Run → Finish → Idle at
  `EMS_RUN_EXIT_S`.
- **Pass/fail:** expected fault-free (no table entry). It is the suite's unattended
  drive-loop coverage; deceleration is gentler than coast so no regen branch is
  entered.
- **Why useful:** end-to-end validation of the Youla drive controller, the
  zero-cutoff, and the Mode-A command path on a realistic profile; it is the
  scenario whose sub-1 % repeatability anchors cross-campaign comparisons.

### ems-soc-band (61 s, any engine, EMS `soc-band`)

- **Tests:** the causal charge-sustaining EMS: a drain phase walks SoC out of the
  policy band so the split biases toward the fuel cell, then a quiet 1.0 m/s cruise
  admits an opportunistic FC-path charge window. The H2 metric runs end to end.
- **Pass/fail:** fault-free; in Run at t = 41; `cmd_share_sp` ≥ 0.60 (the policy
  biased); `I_fc` ≥ 0.85 A (the board acted on it); `I_charge` ≥ 0.5 A in the
  charge window; and `h2_cum_g` ≥ 1 × 10⁻³ g (the accounting ran). Thresholds are
  modelled; a miss moves the drain magnitude, never the threshold.
- **Why useful:** all three branches of the `soc-band` policy execute separably in
  one trace, and the run is one half of the DP benchmark comparison.

### ems-dp-replay (61 s, hifi only, EMS `dp-replay`)

- **Tests:** the identical cycle and drain (same profile list object as
  `ems-soc-band`), driven by the non-causal offline-optimal DP setpoint table.
  It is the benchmark the causal strategies are ranked against on `h2_cum_g` and
  terminal SoC.
- **Pass/fail:** fault-free; in Run at t = 50; `cmd_share_sp` ≥ 0.74 in (12, 20) s —
  the DP's early FC rail, unreachable by any causal policy that early, i.e. the
  "is this actually the DP table?" check; `I_fc` ≥ 0.95 A; and `h2_cum_g` ≥ 2 ×
  10⁻³ g. No charge check by design: the DP opens the charger on zero stages, which
  is a finding (share-shifting buys 0.405 SoC/g against the Ag105's 0.169).
- **Why useful:** matched-terminal-SoC hydrogen comparison against `ems-soc-band`
  (−14.33 % offline, −9.4 % live) is the thesis-level EMS result; the startup
  fingerprint refusals guarantee the table and the stimulus cannot drift apart.

### ems-sdp (61 s, any engine, EMS `sdp-v6` — THE BENCHMARK LEG)

**Rebound to `sdp-v6` (the measured charge round trip) 2026-09-03.**
`sdp_policy_v6.json` carries the measured-lever alpha 0.134110 billed at the
board's own end-to-end charge round trip 0.801173, which places it inside BOTH
admission windows and returns the charge map to empty. Nothing this scenario
observes moves: the v4 and v6 charge maps are identical (both all-zero) and
their share maps differ on SoC rows 4-5 only, 45-46 grid nodes below the target
node. Every walk-derived expectation below transferred VERBATIM; see
`docs/modeling/sdp_alpha_resolve_20260903.md` section 10. `sdp-v4` stays
registered, `frontier_eligible: False`, as the eta_chg 0.88 calibration.

**Rebound to `sdp-v4` (η era) 2026-09-02.** `sdp_policy_v4.json` is the same
two-sided lever calibration re-solved against the energy-conserving charger the
plant now models (`hil_electrical.ETA_CHG` = 0.88, α = 0.118326, still zero
charge cells by endogenous rejection). Nothing this scenario observes moves:
the v3 and v4 charge maps are identical (both all-zero, so
`charge_path_never_opens` stands) and their share maps differ on SoC rows 2–5
only — 45–48 grid nodes below the target node this run starts on. `sdp-v3`
stays registered as the old-era artifact, `frontier_eligible: False`.

- **Tests:** the identical cycle and drain again (the same profile list object as
  `ems-soc-band` and `ems-dp-replay`), driven by the causal stochastic-DP policy —
  a table indexed by STATE (SoC x demand bin) baked offline by
  `tools/sdp_ems_solver.py`. It is the causal optimal-by-construction leg between
  the `soc-band` heuristic and the non-causal `dp-replay` bound.
- **Pass/fail:** fault-free; in Run at t = 50; the profile's 1.5 m/s cruise
  commanded; `cmd_share_sp` >= 0.84 (the policy's fuel-cell rail, emitted at the
  0.85 hardware-envelope clamp — a level neither sibling can reach); the PRE-CLAMP
  `cmd_share_sp_raw` measured two-sided at the interior 0.95 on the drain plateau
  and back at the 1.00 rail on the low cruise (the checks that identify the v2
  demand map, since every table value clamps to the same emitted 0.8500);
  **`FC_CHARGE_ENABLE` never opens** (`max_ticks: 0`, whole post-grace run);
  `I_fc` >= 1.00 A; and the two hydrogen accumulators.
- **Why useful:** the third leg of the three-way EMS comparison on one stimulus,
  and the one leg `run_hil_suite.py`'s **EMS frontier check** scores as the
  candidate (eq-H2 at lambda 0.41, against `ems-soc-band` and `ems-dp-replay`).
- **⚠️ REBOUND TO `sdp-v3` (2026-09-01, the charge-economics ruling).** Campaign
  `20260901_000816` measured this leg OFF the frontier: +12.78 % over the DP
  bound and 1.54 % worse than the heuristic, because v2's alpha admits the
  Ag105 charge lever (0.2364 SoC/g) below its own 0.1946 SoC/g admission
  threshold while the campaign prices share-shifting at 0.409-0.415. The
  artifact `tools/sdp_policies/sdp_policy_v3.json` (policy-block sha256
  `0443febf…`) re-derives alpha by two-sided lever calibration and the charge
  action is then declined **ENDOGENOUSLY** — zero charge cells in all 101 x 25,
  `forbid_charge_all` FALSE. So the old `sdp_charge_window_opened` check is now
  its inverse, `charge_path_never_opens`. **The share axis is unchanged:** v2
  and v3 differ in `policy.share` on SoC rows 1-2 only, which this trajectory
  (row 50, falling ~0.0017) never reaches — but every share band above was
  CALIBRATED on v2 campaigns and the first v3 campaign is expected to repeat
  them.

### ems-sdp-alpha-greedy / -cal / -charge (61 s each, any engine, EMS `sdp-sweep`, gated behind `--with-alpha`)

*(Registration and stimulus: see the scenario rows. This entry is the
EXPECTATIONS half, written by WP-1C, 2026-09-02.)*

- **Tests:** one run per BEHAVIOUR LEG of the eta-era alpha sweep
  (`tools/sdp_policies/sweep_20260902_eta088/`, picks in its `live_picks.json`),
  all three on the `ems-sdp` stimulus so the trio's only controlled variable is
  the artifact's alpha:

  | leg | idx | alpha | charge cells | what it shows |
  |---|---|---|---|---|
  | greedy | 3 | 0.073936 | 0 | alpha under the share lever's admission threshold (0.111000013), so the share map is DEGENERATE — the policy asks for the battery rail everywhere |
  | cal | 7 | 0.118326 | 0 | the sweep anchor; its policy block IS `sdp_policy_v4.json`'s, so this is a same-stimulus repeat of `ems-sdp` |
  | charge | 14 | 0.248413 | 591 | alpha past the charge lever's admission threshold (0.239249990) — the only leg that opens the charger path |

- **Pass/fail:** fault-free; in Run at t = 50; ≥ 1000 observation rows across
  (10, 50) s; the shared `ems-sdp` drive cycle commanded (`cmd_v_sp` ≥ 1.45 over
  (12, 30) s — the assertion that the trio really is one experiment); `I_fc`
  ≤ **1.28 A** (inherited verbatim from `ems-sdp-cross`'s measured single-source
  charge budget on the same stimulus and the same 0.8 A ceiling); a per-leg share
  signature — `cmd_share_sp` ≤ 0.16 over (10, 54) s for **greedy**, ≥ 0.84 over
  (5, 54) s for the other two; an FC_CHARGE rising-edge CENSUS of **[0, 0]** for
  greedy and cal and **[1, 4]** for charge; and a two-sided `h2_cum_g` band at
  the sweep's own governor-walk total ± 25 %:

  | leg | walk h2 [g] | band [g] |
  |---|---|---|
  | greedy | 0.004093 | [0.003070, 0.005116] |
  | cal | 0.012603 | [0.009452, 0.015753] |
  | charge | 0.015065 | [0.011299, 0.018831] |

- ⚠️ **Every bound is PROVISIONAL and OFFLINE.** No campaign has run any of the
  three. The h2 bands are walk predictions; every other bound is inherited from
  `ems-sdp`, which shares this stimulus and its charge ceiling.
- **Why the checks are shaped this way:** the campaign-`024231` S2 FAIL is the
  precedent — a position or absence assertion at a model-predicted INSTANT fails
  on model error while the mechanism works. So the discriminating checks here are
  phase-free: a level band on the commanded share over a wide window, an edge
  COUNT band on the charge path, and a two-sided total. None names an instant.
  The `ems-sdp` open-loop-hold caveat applies unchanged — below the firmware's
  0.55 A drop-out the delivered split is whatever stood — so nothing here asserts
  a DELIVERED share.
- **Why gated:** they answer a question only the alpha round asks, so they belong
  to that campaign rather than to the regression campaign. `--with-alpha`, the
  same skip-record mechanism as `--with-ftp75` and a different reason: an
  experiment, not run time.

### ems-ftp75-sdp (350 s, any engine, EMS `sdp-v6`, gated behind `--with-ftp75`)

**Rebound to `sdp-v6` 2026-09-03**, with `ems-sdp` and for the same reason; v4
and v6 differ in `policy.share` on rows 4-5 only and carry an identical
all-zero charge map, so the argument below extends again unchanged.

**Rebound to `sdp-v4` (η era) 2026-09-02**, with `ems-sdp` and for the same
reason. The v2→v3 walk-transfer argument below extends unchanged: v3 and v4
differ in `policy.share` on rows 2–5 only (76 cells of 2525) and carry an
identical all-zero charge map, while this scenario spans rows ~44–63.

- **Tests:** the SDP policy's **bang-bang share law**, on the same FTP-75 profile
  object as the other two FTP-75 scenarios. The scenario key
  `sdp_soc_ref_offset = +0.013` starts the run 0.013 SoC **above** the policy's
  target node, i.e. on the table's battery-heavy branch (raw action 0.00, emitted
  at the clamp as 0.15); the cycle's own drain then walks the state across the
  switching boundary and the command steps ONCE to 0.85. Every `ems-sdp`-family
  run before this round started exactly on the node and could only discharge, so
  the wire carried one constant 0.8500 for the whole run.
  The preload is **0.0 A** since 2026-09-01, as on every sibling. It was 0.45 A
  (not the siblings' then-0.65 A) because at 0.65 the fuel-cell branch's
  governed peak was 1.355 A, 3.2 % under `LIMIT_I_FC_MAX`, and an OC_FC latch
  would have truncated the run at exactly its post-flip half. At preload 0 that
  peak is **0.7046 A**, 50 % under the limit, so the de-rating is moot — and
  the constants' equality is what resolves the drive-cycle frontier's stimulus
  split. ⚠️ The flip moves LATE with the load: governor walk **t = 272.0 s** at
  preload 0 (against 195.9 s walk / 198.537 s measured at 0.45 A), so the
  transition band is re-opened to **(240, 295) s** and every threshold on this
  entry is PROVISIONAL again.
- **Pass/fail:** fault-free (`allow_only: 0`, stricter than the socband sibling
  deliberately); in Run at t = 260; the 3.0 m/s peak commanded; `cmd_share_sp`
  never above 0.16 over (20, 185) s and reaching 0.84 over (212, 340) s — together
  a measured crossing inside **t = 185..212 s**; the same span on
  `cmd_share_sp_raw` (<= 0.01 then **>= 0.89** — the floor must admit demand bin
  24's 0.90 request, not just the 0.95/1.00 pair), which is what identifies the TABLE's
  branch rather than the emitted level; `I_fc` <= 0.35 A early (the commanded 0.15
  is below the minority governor's floor, so delivered FC is pinned at 0.300 A)
  and >= 1.08 A at the cycle peak; `I_batt` <= 0.90 A run-wide (a tripwire on the
  branch handover, where its peak lands); `h2_cum_g` in [0.056, 0.070] g.
- **Why useful:** the only run in the suite that puts the SDP policy's switching
  law itself on the wire.
- **✔ CALIBRATED (campaign `20260901_024231`), the `provisional_note` deleted.**
  Measured: flip at **t = 198.537 s** (walk 195.9, +1.35 %), one transition, both
  rails on the wire; raw 0.00 flat pre-flip and 1.00 with 0.95 dips post-flip
  (**bin 24 was not entered**, so the 0.89 raw floor stays at its boundary-case
  value rather than being tightened to the measured 0.95); `I_fc` peaks 0.3039 A
  pre-flip and 1.1516 A at the cycle peak; `I_batt` peaks 0.7117 A at the flip;
  `h2_cum_g` 0.0621749 g. This is the walk's best result — an integral quantity
  landing inside 1.4 % — and it is the one SDP-interior scenario whose drain is
  carried by a **closed** share loop throughout, which is exactly what
  `ems-sdp-cross`'s walk did not have.
- **⚠️ REBOUND TO `sdp-v3` (2026-09-01), AND THE WALK TRANSFERS VERBATIM.** The
  offline walk was measured against v2 and was NOT re-run, because a row-by-row
  diff of the two baked tables shows it does not need to be: `policy.share` is
  identical at every SoC row from 3 upward (the artifacts differ in 30 cells,
  all on rows 1-2), and this scenario spans rows ~63 down to ~44. Every number
  above — the 0.15/0.85 emitted pair, the {0.00} / {1.00, 0.95} raw requests,
  the 195.9 s flip and its (150, 250) s band — is arithmetically the same under
  v3. On the CHARGE axis, v2's cells sit in demand bins 0-5 only and this
  walk's demand never falls below bin 9 in Run, so v3's zero map removes cells
  the trajectory could not visit either way: "no charge stage is reachable" was
  already the claim, and under v3 it is additionally true by construction.

### ems-sdp-cross (200 s, any engine, EMS `sdp-v2` — DEMONSTRATION)

- **Tests:** both of the artifact's SoC switching surfaces in one run. A two-level
  cruise (2.2 m/s to t = 70, then 1.0 m/s) with `sdp_soc_ref_offset = +0.0025`
  gives the downward SHARE crossing at t = 42.3 s, and the low cruise — P_dem
  5.37 W, the top charge-admissible bin — then produces the CHARGE threshold's own
  minimum-dwell limit cycle: **nine ~8 s windows at a 16.13 s period** (measured,
  campaign `20260901_024231`; the offline walk predicted three at ~52 s, see
  below).
  ⚠️ An UPWARD share crossing is **not reachable on this rig**: raising SoC through
  the 1e-3-wide dead band around the target node inside one `SDP_CHG_MIN_DWELL_S`
  latch needs a charge ceiling above 2.25 A, which on the single-source FC path is
  an immediate OC_FC. Nothing here asserts one.
- **Pass/fail:** fault-free; in Run at t = 180; `cmd_share_sp` at the 0.15 clamp
  over (5, 35) s and reaching 0.84 over (50, 190) s (a crossing inside 35..50 s);
  `cmd_share_sp_raw` <= 0.01 early. The charge limit cycle is asserted by **four
  phase-free properties** over (70, 190) s: `FC_CHARGE_ENABLE` open >= 45 s
  (`sdpx_charge_cycled`), no single window longer than **9.0 s**
  (`sdpx_charge_max_hold` — the 8.0 s dwell plus one decision stage), the switch
  set on at most 84000 of the window's 120000 ticks (`sdpx_charge_released_fraction`
  — a released fraction of at least 0.30), and **6–12 rising edges**
  (`sdpx_charge_window_count`). Plus `I_charge` >= 0.75 A and `I_fc` <= 1.28 A.
- **Why useful:** the first live exercise of the charge dwell latch as a
  hysteresis, and of `charge_hold_status()`'s cruise-guard early drop (one ~1 s
  admit-then-drop lands inside the deceleration by construction — expected, and
  deliberately not asserted). No board-side **share-branch** check is possible at
  this operating point and the entry says so: the governor clips both branches to
  within 0.07 A of each other at 0.67 A of total.
- **✔ CALIBRATED (campaign `20260901_024231`), the `provisional_note` deleted —
  and this scenario is where the round's one FAILURE came from.** Measured: flip
  **42.292 s**; **9 charge windows**, period **16.13 s**, gaps 8.04–8.08 s
  (σ 17 ms), 64103 of 120000 ticks set (released fraction 0.466), longest hold
  **8.085 s** = dwell + 1.1 %; `I_charge` reached its full 0.8000 A ceiling;
  `I_fc` peaked 1.1920 A (14.9 % under `LIMIT_I_FC_MAX`). Both switching surfaces
  were located for the first time — share at SoC 0.69800, charge at 0.69700, both
  on the predicted grid nodes.
- **⚠️ THE RETIRED CHECK, AND THE LESSON.** `sdpx_charge_released_between`
  asserted the ABSENCE of a charge window over t = 90..108 s, an instant taken
  from the walk's ~52 s period. The board's period is 16.13 s — **the walk was
  wrong by 5.7×** — so the window sat on top of a charge window and failed a
  correct board. Root cause: the walk applied the firmware's **closed-loop**
  minority governor at a 1.0 m/s cruise drawing I_tot ≈ 0.355 A, below the
  firmware's 0.55 A open-loop drop-out. The board holds its last converged split
  there and **delivered 0.1656 against the commanded 0.85**, so the pack drained
  at −3.90e-5 SoC/s rather than the walked ~6.9e-6. Phase-locked absence
  assertions are now discouraged in favour of `max_continuous_ticks` /
  `edge_count_between`; see the strategy-authoring note in `hil_plant_sim.py`.

### ems-sdp-braking (134 s, any engine, EMS `sdp-v2` — DEMONSTRATION)

- **Tests:** the policy's charge decision on the **demand axis alone**. Four
  braking cycles (10 s at 2.2 m/s, 3 s decel to 1.0 m/s, 12 s plateau, 6 s accel
  back) with `sdp_soc_ref_offset = -0.005`, which pins the share command at a
  constant 0.85 for the whole run by design — so with the SoC axis held still,
  every FC_CHARGE transition is attributable to demand: the plateaus are bin 5
  (charge-admissible) and the cruises bin 10 (forbidden).
  ⚠️ **The SoC rise is fuel-cell-fed through FC_CHARGE, not regen harvest** —
  not because regen is floored (WP-C 2026-09-01 removed that floor) but because
  this policy never opens the REGEN path, so no harvested joule can reach the
  pack here whatever the plant models. This validates the policy's decel-window
  charge behaviour and NOT regen capture; `regen-harvest-true` is the capture
  scenario.
- **Pass/fail:** fault-free; in Run at t = 100; `cmd_share_sp` bounded in
  [0.84, 0.86] for the whole run (asserted from both sides — that bound is what
  licenses the attribution); `FC_CHARGE_ENABLE` open >= 45 s across the plateaus
  and closed for all but 0.1 s inside two of the 2.2 m/s cruise holds;
  `I_charge` >= 0.65 A; `I_fc` <= 1.32 A; and **8–10 rising edges** of
  FC_CHARGE over (2.5, 130) s — a CENSUS composed as four plateau windows plus
  4–6 cruise-guard early drops (`sdpb_charge_edge_census`).
- **Why useful:** the correlation — charging ON in the low windows and OFF in the
  cruises — is the cleanest available attribution of a policy action to the demand
  axis. The charge ceiling (0.7 A) and the acceleration rate (0.20 m/s²) are both
  **current-budget constants**: the cruise guard withdraws the charge latch only
  at the NEXT decision, so the charger can still be open one second into an
  acceleration, and at 0.40 m/s² with the usual 0.8 A ceiling that peak is 1.379 A
  — 1.5 % under `LIMIT_I_FC_MAX`.
- **✔ CALIBRATED (campaign `20260901_024231`), the `provisional_note` deleted —
  and this walk was RIGHT, for a stated reason.** These windows are DEMAND-driven,
  so they land on the profile's own fixed instants rather than on an integrated
  drain (contrast `ems-sdp-cross` above). Measured: four sustained windows of
  four, **52.479 s** of charging (walk 50.1, +4.7 %), longest 13.108 s, **zero**
  ticks inside both asserted cruise windows, and the walk's **five** cruise-guard
  early drops to the instant (t = 3.008 / 19.175 / 50.390 / 81.624 / 112.842) —
  the first live exercise of that branch, now censused. `I_charge` reached its
  full 0.7000 A ceiling.
- **⚠️ THE TIGHTEST OC MARGIN IN THE SUITE, now asserted.** Measured peak `I_fc`
  **1.2617 A** at t = 65.51, in the one-decision charge overhang into an
  acceleration — **9.9 % under `LIMIT_I_FC_MAX`**, and 8.1 % above what the walk
  modelled. `sdpb_fc_peak_bounded` (1.32 A) is the tripwire against a retune
  eating that margin without tripping an OC_FC latch. Never raise it to make a
  run green: the two knobs that move the peak are the charge ceiling and the
  acceleration rate.

### ems-y-b30-v1 / ems-y-b30-v3 (49 s, any engine, preloaded)

- **Tests:** the firmware's own 16-region 'Y' combined drive-cycle + power-share
  table, commanded from the EMS layer at Vmax 1 or 3 m/s with share bound b = 0.30.
  The **0.85 A** preload (`Y_AUX_LOAD_A`, raised from 0.60 A on 2026-08-31) holds the
  source total in 1.00–2.27 A, above the 0.60 A governor gate, so this is
  **closed-loop share tracking**. ⚠️ At the old 0.60 A the firmware's
  minority-current governor clipped the share to 0.624 / 0.672 at region 6 — *below*
  the table's own 0.70 clip — so the hi bound was **undeliverable** and b30 runs
  characterised the governor instead. b30 results do **not** compare across that
  change; b00 (no preload) is unaffected.
- **Pass/fail:** fault-free; survive to the end of the last moving region (t = 43)
  in Run; the share axis reaches its 0.70 clip in region 6 and sweeps back down by
  ≥ 0.30 across region 10; the motor axis reaches 0.95·Vmax at the region-7 ramp
  top; and `I_fc` exceeds a per-Vmax floor (**0.50 / 0.66 A**) over region 3 alone
  (13.0–16.0 s, where v is held constant so only the share command moves `I_fc`),
  proving the board acted on the bias. ⚠️ Both the window and the floors were
  RE-DERIVED FROM MEASUREMENT on 2026-08-31 (campaign `hil_report_20260831_191509`):
  the previous (13–20 s) window swallowed region 4's ramp, where a plain 0.50 split
  alone reaches 0.49 / 0.92 A, and the modelled 0.58 / 0.80 floors sat ABOVE the true
  run's own region-3 peaks (0.5659 / 0.7606 A). All windows are derived from the
  imported region table, not typed.
- **Why useful:** exercises the two loops' cross-coupling on the firmware's own
  profile geometry, with the clip band as a designed observable.

### ems-y-b00-v1 / ems-y-b00-v3 (49 s, any engine, no preload)

- **Tests:** the same table with b = 0.00: regions 6 and 11 command share 1.00 and
  0.00, outside [`DROOP_R_MIN`, `DROOP_R_MAX`], so `updateShareSetpointCutoff()`
  cuts and then restores each bus switch — **cut-and-restore topology**. No preload
  (a preload would exceed the cut's 0.5 A/channel guard), so the share loop runs
  **open loop** — entirely at Vmax 1, and for ~4/5 of the run at Vmax 3
  (only **20.6 %** above the gate, campaign `hil_report_20260831_191509`; the model
  walk over the TABLE alone gives **12.7 %** — a different denominator, and the two
  have NOT been reconciled).
  ⚠️ **AND 20.6 % DOES NOT REPRODUCE** (2026-09-02): three independent recomputations
  give **16.98 %, 19.33 % and 19.13 %**. Quote the range, not either endpoint, until a
  `tools/governor_model.py` replay of this leg settles the denominator. A raw
  instantaneous `I_total` < 0.55 A proxy is NOT comparable with either figure — it reads
  68.3 % (29 348 / 42 993 State-2 ticks on campaign `20260902_011926`) because the
  governor gates on a FILTERED total with hysteresis.
  ⚠️ Note also that "open loop" is not "inert": below the gate the firmware is in HOLD or
  in slew-limited FEEDFORWARD, and this leg's commanded setpoint changes put it in the
  latter — **356 open-loop MDAC-write ticks in 8 episodes** were measured on `b00-v3`
  (campaign `20260902_011926`; largest episode 174 ticks, command 0.650 → 0.152, codes
  (5354, 5279) → (8119, 4815)). Cut/restore
  verdicts are sound; share *amplitude* read off these runs is not.
- **Pass/fail:** fault-free; the same two axis sweeps and the motor-peak check as
  b30; plus four switch assertions — BT_BUS cut in region 6 and restored in
  region 7, FC_BUS cut in regions 10/11 and restored in regions 12/13.
- **Why useful:** the restore assertions are novel coverage — before these entries,
  nothing in the suite had ever checked that the setpoint latch releases, only that
  it takes.
- **Undocumented asymmetry, recorded not explained (campaign
  `hil_report_20260831_222036`):** b00-v3 emits an `sw_ring` sidecar event on the
  FC_BUS cut and b00-v1 does not, on otherwise identical switch sequencing. The
  plausible reading is that at Vmax 1 the channel current at the cut is below the
  hi-fi engine's ring-detection threshold, so the same physical cut produces no
  event — but nobody has verified that, and no check reads the event either way.
  Do not treat a missing FC_BUS ring on the low-speed variant as a finding until
  it is.

### ems-ftp75-5050 / ems-ftp75-socband (350 s each, any engine, gated behind `--with-ftp75`)

*(`ems-ftp75-sdp` is the third member of this gated set and has its own entry
above, with the EMS scenarios it belongs to.)*

- **Tests:** the first 340 s of the EPA FTP-75 cycle, scaled to a 3.0 m/s peak,
  driven by `hold-5050` and `soc-band` respectively — an endurance test of the EMS
  layer (~30 accelerate/cruise/decelerate/idle cycles, 345 s of continuous 50 Hz
  commanding) rather than a transient one. ⚠️ **The 0.65 A preload was removed
  2026-09-01** (operator ruling). It used to keep the share loop closed through
  the cycle's idle segments and to foreclose the `soc-band` charge window by
  construction; both were costs, not features. At preload 0 the idle source
  total is `I_AUX_A` = 0.15 A, so the firmware runs **OPEN-LOOP HOLD** through
  every idle segment (governor walk: open_hold 9.71 % / open_feedforward
  57.12 % / closed 33.17 % of ticks) — that mode content is now test content —
  and `soc-band`'s **charge branch is reachable again**, newly asserted by
  `socband_ftp_charge_opened`.
- **Pass/fail:** *5050:* fault-free; in Run at t = 300; the 3.0 m/s peak commanded
  at t ≈ 245; `I_fc` ≥ **0.40 A** at the peak; `h2_cum_g` in the PROVISIONAL
  band **[0.022, 0.037] g** (M2-equivalent governor walk 2.9888 × 10⁻² at
  preload 0; the 6.47 × 10⁻² that stood here is the retired 0.65 A era's
  measurement). ⚠️ **Charger era (WP-1C, 2026-09-02): this band does not move.**
  The `hold-5050` walk opens ZERO charge windows, so no term in its hydrogen
  passes through the charger and the 1:1 and `ETA_CHG` = 0.88 eras give
  bit-identical totals. The same holds for `ems-ftp75-sdp`, `ems-ftp75-dp`,
  `ems-dp-replay` and `ems-sdp`; `ems-ftp75-socband` is the only FTP-75 leg
  whose band moved.
  *socband:* **fault-free** — the
  `FAULT_OC_FC` allowance was RETIRED 2026-09-01 by operator ruling. It had covered the
  0.75 share ceiling leaving only **11.3 %** of peak margin against the measured
  1.2414 A, and an OC there would indeed be the correct hardware response under ruling
  (b) — but six campaigns have run this scenario and the allowance went **unused in
  every one**, while it silently excused the one fault the scenario is most likely to
  produce. Ruling (b) itself is unchanged (`charge-cruise` still *requires* OC_FC under
  it); what changed is only that this scenario is not the place to hedge. If a campaign
  latches OC_FC here now, the finding is a budget one — `FTP75_PRELOAD_A`, or the peak
  margin eroding — and deserves to be seen. Share bias ≥ 0.60 commanded and `I_fc` ≥ **0.95 A** delivered over (30, 340) s
  (re-derived AGAIN 2026-08-31: `min_value` is a PEAK-over-window test, and the
  constant-0.50 `ems-ftp75-5050` sibling peaks at 0.8275 A over the same window, so
  any floor at or below that discriminates nothing; 0.95 A sits 15 % above it and
  23 % below the measured socband peak 1.2414 A. The earlier 0.70 A and 0.55 A
  figures were derived against instants rather than window peaks);
  `h2_cum_g` in a **two-sided PROVISIONAL band [0.031, 0.052] g** — the
  governor walk +/- 25 %. The old vacuous 5 × 10⁻³ floor existed only because a
  truncated run was an allowed outcome; retiring the OC_FC allowance removes that
  outcome, so the run now always reaches t = 345 and the floor can finally bracket the
  prediction. The 9.159 × 10⁻² figure quoted in earlier revisions is the retired
  0.65 A preload era's measurement (bit-identical across all six campaigns that
  ran it in that era) and is not comparable with either the zero-preload or the
  eta-era band.
  ⚠️ **Charger era (WP-1C, 2026-09-02), and the round found two things.**
  (1) `ems-ftp75-socband` is the only FTP-75 leg the charger change moves, and it
  moves it UP, not down: cheaper charging lets `soc-band` open a THIRD charge
  window, so the walk goes 3.7526 × 10⁻² → **4.1873 × 10⁻²** g and the terminal
  SoC improves by 0.0014. (2) The band is now taken against `ems_walk.py`'s
  `h2 (Gfc, physical)` total rather than its `h2 (Gfc, plant)` total. The live
  `h2_cum_g` column integrates Gfc over the FC power the board draws and the
  charger's draw is ON that bus, so `physical` is its analogue; `plant` omits the
  charger by construction. The evidence is the 61 s frontier: its MEASURED
  vs-reference ratio (0.9003 x, campaign `20260901_151156`) sits beside the
  physical-walk prediction (0.859) and nowhere near the plant-walk one (1.127).
  (3) ⚠️ **THE CHARGE WINDOWS ARE NOW REACHABLE, AND THE FC-PEAK TRIPWIRE MUST SPLIT.**
  Campaign `hil_report_20260902_011926` is the first in which this leg ever charged:
  **five windows, 42.726 s, 30.608 C (+0.00170 SoC)** — 81.720–88.504, 96.785–120.197,
  177.620–185.564, 320.557–323.898, 329.158–330.398 s. Inside the longest window the peak
  `I_fc` is **1.1370 A** at t = 117.013 s, decomposed exactly: motor 0.4359 A
  (5.964 W / 13.6829 V) + aux 0.1500 + charger bus 0.5293
  (0.8 · 7.9390 / (0.88 · 13.6366)) + path/storage 0.0218. `V_bus` reads 13.68 V there
  because the share loop winds `r` onto `DROOP_R_MIN` = 0.14988 at MDAC quantization while
  `BT_BUS` is held open by `assertFcChargeEnable()` — designed behaviour, the FC channel at
  its droop-gain ceiling. **η is what made this reachable**: at the 1:1 charger the bus
  draw would be the full 0.8 A, putting `I_fc` at ≈ 1.41 A, at `LIMIT_I_FC_MAX` and above
  `soc-band`'s own 1.30 A exit. Consequence for scoring: a single `I_fc` ≤ 0.85 A ceiling
  now measures the charge windows rather than the share bias — **100 % of the excess is in
  them** (masking FC_CHARGE ticks, the peak over (30, 340) is 0.6929 A at 244.003 s, 18 %
  under the ceiling). The tripwire therefore splits into a **charge-free arm ≤ 0.85 A**
  (FC_CHARGE ticks masked) and a **charge-window arm ≤ 1.25 A** (sourced from the
  `LIMIT_I_FC_MAX` headroom), `socband_fc_carried` is re-pointed at the charge-free peak,
  and the h2 band is re-derived to **[0.034, 0.051] g** from the measured 0.042427323 g.
  Margins as run: 18.8 % under 1.4 A, 12.5 % under the 1.30 A exit.
  ⚠️ `soc-band` **saturates its bias at 0.75 by t = 46.8 s and holds it for the
  remaining 298 s** — past that point the run tests the firmware's share loop under
  one fixed setpoint, not the policy's law.
- **Why useful:** the longest accounting runs in the suite, on a cycle a reader
  outside the project recognises; skipped by default purely on run time (~23 min
  for the four, `ems-ftp75-sdp` and `ems-ftp75-dp` included).

### ems-ftp75-dp (350 s, **hifi only**, EMS `dp-replay`, gated behind `--with-ftp75`)

- **Tests:** the drive-cycle twin of `ems-dp-replay` — the same FTP-75 stimulus
  the other three `ems-ftp75-*` scenarios run, driven by a setpoint table solved
  offline by backward dynamic programming with full foreknowledge of the cycle
  and of the auxiliary load. It is the **non-causal lower bound** leg of the
  `ftp75` EMS frontier, not a controller.
- **Stimulus:** the same `FTP75_PROFILE` list object, the same
  `FTP75_RUN_EXIT_S`, and the same `FTP75_PRELOAD_A` — **0.0 A** since
  2026-09-01, which is now also `ems-ftp75-sdp`'s value. A bound is only a
  bound over the demand it solved, so the table was **re-solved** for the
  zero-preload demand; its `profile_fingerprint` moved with the constant and a
  stale table is refused at load rather than played. `chg_i_ceiling_a` is
  declared at 0.8 A here for the solver's sake — a DP table decides charging
  for itself, so an undeclared ceiling would hand the offline-optimal leg a
  2.5 A lever the legs it bounds never had; `ems-ftp75-socband` now declares it
  too, and `ems-ftp75-5050` still does not (`hold-5050` never commands
  `charge_goal`).
- **hifi only,** for `ems-dp-replay`'s reason exactly: the shipped table is
  solved `--charger-accounting physical`, which only a hi-fi run's `h2_cum_g`
  matches, and `bind_scenario()` refuses the mismatch at startup.
- **The table:** `tools/dp_tables/dp_ems_table_ems-ftp75-dp.csv`, ~30 min to
  solve. Regenerate with
  `C:/Users/ricky/miniforge3/python.exe tools/gen_dp_ems_table.py --scenario ems-ftp75-dp --force`.
  The strategy refuses to start unless the table's `profile_fingerprint` matches
  the live scenario AND ten header-recorded model values match the live ones.
- **Pass/fail:** fault-free; in Run at t = 300; the 3.0 m/s peak commanded at
  t ≈ 245; `I_fc` carried at the peak; `h2_cum_g` inside a PROVISIONAL band
  around the DP's own predicted total (see the entry in `FAULT_EXPECTATIONS`).
- **Why useful:** without it the drive-cycle frontier has no lower bound, and a
  causal policy's drive-cycle result can only be compared with a heuristic —
  which cannot say how much was left on the table.

### 6.1 The MPC legs (2026-09-02)

Four scenarios drive the governor-aware receding-horizon EMS of
`tools/mpc_ems.py`. The design and its adjudication are
`docs/modeling/mpc_design_20260901.md` and
`docs/modeling/mpc_design_20260901/adjudication.md`; §8 of the design is the
registration step list these four implement. Every leg REUSES an existing
stimulus object, so no new stimulus is validated in the same campaign as a new
controller.

**The stochastic planner is the default MPC (operator ruling, 2026-09-02).**
`ems-mpc`, `ems-mpc-cross` and `ems-ftp75-mpc` bind **`mpc-sto`**, and they are
the candidate legs of the `cycle61-mpc` and `ftp75-mpc` frontier tuples. The
scenario formerly named `ems-mpc-sto` is **renamed `ems-mpc-det`** and binds
`mpc-det`; it is the ablation leg on the same stimulus as `ems-mpc`, and what it
measures is the value of preview. The scenario count is unchanged at four.
`EMS_STRATEGY_META` follows: `mpc-sto` becomes `frontier_eligible: True` and
`mpc-det` becomes `frontier_eligible: False` with a role note.
⚠️ **The campaign `20260902_011926` and `20260902_041414` ledgers name
`ems-mpc-sto`,** which was then the leg carrying `mpc-sto`; those records are not
rewritten, and the old name reads as today's `ems-mpc` role, not as
`ems-mpc-det`. **All four walk pairs below were re-walked under the shipped
bindings AND the loss-map demand era** (`docs/HIL_PLANT.md` §9.4.1); no
pre-round MPC walk figure transfers across either change, so none is quoted.

Three facts apply to all four and are not repeated per entry.

- **`mpc-det` is not causal in its demand; `mpc-sto` is.** `mpc-det` reads its
  demand off the scenario's own `ems_v_profile`, which no Raspberry Pi has,
  which is why it is the ablation and not a frontier candidate. `mpc-sto` builds
  its demand from the transition matrix's conditional mean and is causal in that
  sense, while remaining a preview strategy in the weaker sense that it still
  plans over a horizon. The CONTROL both emit is portable — the two energy
  fields of the 22-byte packet — but a `mpc-det` result must never be reported
  as causal.
- **An MPC run is NOT bit-reproducible.** The planner's search is bounded by
  wall clock (`--mpc-budget-ms`, `--mpc-roll-budget-ms`), so a loaded campaign
  host explores fewer candidates and can return a different — still feasible,
  still validated — command. Never enter an MPC run in a repeatability ledger
  beside the `scp` i_cut or `ems-sdp` h2 records. `--mpc-max-candidates`, where
  the strategy offers it, is the lever that makes a leg deterministic.
- **The offline walk cannot score the MPC.** Its plant IS the controller's
  prediction model — the inverse-crime condition — so every band below asserts
  that the accounting ran at the right scale, never that the policy is good.

- **Gate 1 of the design's evaluation plan FAILS offline, and the legs ship
  with that recorded.** The prediction surrogate's delivered-share error on
  the `ems-soc-band` stimulus is mean 0.0097 / max 0.25000 against a 5e-03
  acceptance; the worst stages are `open_feedforward`, where a 1 Hz re-command
  landing in an open-loop stage triggers a governor feedforward slew neither
  model represents. `mpc_share_pred_err` is therefore banded at 0.30 from that
  offline measurement, and the first campaign is its calibration reading.
  **The stage model's known gap is a FEEDFORWARD gap specifically, not a hold
  gap** — the mode table below puts `open_hold` near zero on every leg, so
  `open_feedforward` carries the whole open-loop share. On the 61 s cycle that
  open-loop share is **50.98 %**, which is the figure quoted as ~51 % in the
  `mpc-sto` role note.
- **Each leg declares `mpc_max_candidates` = 1029**
  (`hil_plant_sim.MPC_CAMPAIGN_MAX_CANDIDATES`), the full enumeration at the
  shipped ladder, so the wall clock cannot change the candidate count. It does
  not make the run bit-reproducible: the roll-table slicing and the board are
  still wall-clock bounded.

Three diagnostic CSV columns are written on these runs and are BLANK on every
other: `mpc_solve_ms` (the last decision's search time), `mpc_share_pred_err`
(|predicted − delivered| stage share, the claim the strategy makes) and
`mpc_budget_hit` (0/1, whether the last decision fell back to the shifted
incumbent). The sidecar carries `config.mpc`, the resolved configuration plus
the decision-timing statistics merged in at finalize.

The table below gives each leg's governor mode fractions on the loss-map-era
walk, as `open_hold` / `open_feedforward` / `closed`.

| Leg | Strategy | open_hold | open_feedforward | closed |
|---|---|---|---|---|
| `ems-mpc` | `mpc-sto` | 0.0098 | 0.5000 | 0.4902 |
| `ems-mpc-det` | `mpc-det` | 0.0098 | 0.5000 | 0.4902 |
| `ems-mpc-cross` | `mpc-sto` | 0.0044 | 0.6761 | 0.3195 |
| `ems-ftp75-mpc` | `mpc-sto` | 0.0025 | 0.6650 | 0.3325 |

⚠️ **These fractions are a property of the STIMULUS, not of the strategy, so
they attach to LEGS.** The governor's mode is decided by the source-total
threshold, which the stimulus sets, which is why `ems-mpc` and `ems-mpc-det`
coincide exactly although they run different laws. Any earlier reading of a mode
fraction as a `mpc-det`-versus-`mpc-sto` difference was wrong.

#### ems-mpc (61 s, any engine, EMS `mpc-sto` — FRONTIER CANDIDATE)

- **Tests:** the `ems-soc-band` cycle and drain, planned rather than
  band-switched, with the scenario preview replaced by the demand transition
  matrix's conditional mean and the overcurrent bound tightened to that
  distribution's 90 % quantile. The candidate leg of the `cycle61-mpc` frontier
  tuple, ranked against the same reference and bound `ems-sdp` is.
- **Pass/fail:** fault-free; in Run at t = 50; `cmd_share_sp` inside the ladder's
  own [0.25, 0.75]; `I_fc` under the planner's 1.19 A margin (walk peak
  0.7357 A); at most 4 `FC_CHARGE` openings; `h2_cum_g` inside the Gate-2 walk's
  ±25 % band (walk 0.007588 g at ΔSoC −0.003591, eq-H2 0.016347 at λ = 0.41);
  `cmd_share_sp` must MOVE by ≥ 0.15, so a constant-command controller cannot
  pass; every decision under 20 ms.
- **Why useful:** it is the only leg on which the MPC, the SDP and the DP are
  ranked on one stimulus. Against the same walk, the `ems-soc-band` reference
  reads eq-H2 0.016868 and the `ems-dp-replay` bound 0.016346.
- ⚠️ Its ΔSoC-matched DP bound needs a **loss-map-era** prefill at the `mpc-sto`
  walk's terminal state. The pre-round `tools/dp_db` value, 0.010418 g, was
  matched to the `mpc-det` walk in the loss-map-free era and applies to neither
  leg as it stands.

#### ems-mpc-det (61 s, any engine, EMS `mpc-det` — ABLATION)

- **Tests:** the same 61 s stimulus with the full scenario preview restored, so
  the pair against `ems-mpc` isolates one variable and measures **the value of
  preview**.
- **Pass/fail:** the `ems-mpc` list, with its own walk pair (0.009728 g at
  ΔSoC −0.002708, eq-H2 0.016333) and a ≥ 0.25 share-motion floor. Its walk
  `I_fc` peak is **0.9809 A**, the widest of the four because `mpc-det` commands
  a wider share band on this stimulus, and it still sits 18 % under the 1.19 A
  planner budget.
- ⚠️ **NOT a frontier leg,** and it carries an ablation banner: `mpc-det`
  reads its demand off the scenario's own `ems_v_profile`, which no
  Raspberry Pi has, so its result must never be reported as causal.
- ⚠️ Its ΔSoC-matched DP bound needs a **loss-map-era** prefill as well; see the
  `ems-mpc` entry for the pre-round value and why it does not transfer.
- **Why useful:** its Gate-2 pair differs from `mpc-sto`'s on the identical
  stimulus (0.009728 / −0.002708 against 0.007588 / −0.003591) while the two
  equivalent-hydrogen totals agree to 0.09 %: the certainty-equivalent demand
  path and the 90 % overcurrent quantile move the plan along the share lever
  without moving its value. ⚠️ Its governor mode fractions are **bit-identical**
  to `ems-mpc`'s, because the two legs share one stimulus; see the mode table in
  §6.1 before reading either run as evidence about the governor.

#### ems-mpc-single (61 s, any engine, EMS `mpc-det` — SINGLE-SOURCE 0/1)

- **Tests:** the `ems-mpc-det` stimulus and law with **one scenario key
  changed**, `mpc_single_source: true`. The planner may then command a share of
  exactly **0.0** or exactly **1.0**, which takes one boost off the bus through
  `updateShareSetpointCutoff()` and leaves the other carrying the whole load.
  The pair against `ems-mpc-det` is a controlled A/B on the control set alone.
- **Admissibility is decided by a ROLLOUT-TIME test** (operator ruling,
  2026-09-02, "let's do the rollout-time test"): the real `GovernorModel` is
  rolled forward from the committed shadow state at 1 kHz and the firmware's
  0.5 A share-cut **load guard** is evaluated on the path. See
  `docs/modeling/mpc_design_20260901.md`, the 2026-09-03 section.
- **Pass/fail:** the `ems-mpc` list with two differences. (1) The two band
  checks **exempt exactly 0.0 and 1.0 and report the exempt sample count** — a
  share outside `[0.15, 0.85]` that is *not* one of those two values still
  fails, so the exemption cannot hide a real excursion. (2) The share-motion
  floor is **0.40**, against `ems-mpc-det`'s 0.25, because the walk's commanded
  range is 0.675 here (the low rail is 0.0, not 0.15).
- **Walk pair (provisional, one offline walk):** h2 **0.004770 g** at ΔSoC
  **−0.004710**, eq-H2 **0.016257 g** at λ 0.41, against `ems-mpc-det`'s
  0.009353 / −0.002859 / 0.016327. Single-source is committed on **24 of 61**
  decisions, all of them **BT-only**; FC-only is admissible at times and is
  never selected.
- ⚠️ **The equivalent hydrogen is the result and the hydrogen alone is NOT.**
  The headline h2 falls **49 %** and eq-H2 improves **0.43 %**: the command
  moves the operating point along the SoC lever, not along a loss. A ±25 % h2
  band on a quantity that halves with one decision is a plumbing check, and the
  expectation says so.
- **What to read first on the first campaign:** the `single-source 0/1
  candidates ARMED` fragment of the run's summary line — offered / admitted /
  committed plus the refusal-reason census. A leg that admits nothing is not a
  failure (it is the cut guard doing its job), but it makes every other number
  on the run a two-source number.
- **Solve budget 15 ms**, the only registered leg that declares one
  (`mpc_budget_ms`). The single-source columns widen the block-0 arm and add two
  admissibility rolls to the same callback: the full-search median moved
  9.65 → 11.04 ms on this stimulus, above the 10 ms default. They also sort
  **last** in the enumeration order, so an expiry drops them first — a leg that
  expires does not degrade gracefully, it degrades into `ems-mpc-det`.
- ⚠️ **Two arms are INFORMATIONAL on the first campaign.** `mpc_h2_accounted`
  (its band comes from an *unbounded* walk, so measure the expiry fraction
  before scoring it) and `mpc_single_source_exercised` (a floor of one exempt
  sample: a run that admits nothing is legitimate, and the arm exists so that
  run is self-describing rather than indistinguishable from one that committed
  24 stages).
- **The leg ends Run on ONE source, and no check scores the end topology.**
  The last single-source commit is never restored before the State 2 to State 1
  transition at about 58.0 s, and the bus stays single-source through Idle to
  the end of the record (61.0 s). The source depends on the plan polarity.
  Measured from the `switch` column of three campaigns:
  - Campaign `hil_report_20260903_063659` (campaign F, fw v26): the 22nd
    exact-0.0 cut (57.4229 s) was never restored, and Run ended at 58.016 s
    with `FC_BUS` LOW and the share loop idle.
  - Campaign `hil_report_20260908_200836` (campaign I, fw v28 rev 6, linear
    H2 map): an exact-0.0 cut at 53.4607 s, then a battery-only selector re-arm
    at 54.18 s; Run ended at 58.022 s with `switch` 0x26 (`BT_BUS` HIGH,
    `FC_BUS` LOW).
  - Campaign `hil_report_20260909_095715` (campaign II, fw v28 rev 6, H-20
    map): the plan polarity inverted, so an exact-1.0 cut at 53.427 s took
    `BT_BUS` LOW and a fuel-cell-only selector re-arm followed at 54.18 s; Run
    ended at 58.003 s with `switch` 0x25 (`FC_BUS` HIGH, `BT_BUS` LOW).
    `ems-mpc-det` ends Run in the same 0x25 topology on that campaign (58.021 s).

  The end topology is therefore expected and benign on this leg. Under fw v28
  the selector observables (`sel_armed`, `sel_fc`) clear in Idle, but the bus
  switches do not change. The operator item "the FC-only re-arm persisting to
  Run exit" covers whether a single-source arm should be released at Run exit;
  this section records the behaviour and does not decide it.

#### ems-mpc-cross (200 s, any engine, EMS `mpc-sto`)

- **Tests:** the `ems-sdp-cross` two-level cruise with `mpc_soc_ref_offset` at
  that scenario's +0.0025. Where the SDP's table FLIPS across its switching
  surface, the MPC's terminal price BIASES a plan, so the observable is a
  continuous walk of the commanded share rather than one sharp transition.
  ⚠️ **That walk is NARROW, and narrower than this scenario was built for: it
  spans 0.0833, over [0.2500, 0.3333].** Both laws walk exactly that — the
  figure is not a consequence of the `mpc-sto` promotion and not a consequence
  of the static-loss map, and it reproduces on the pre-round tree at commit
  `8dc180d`. The wide walk across the switching region that the cross stimulus
  was built to show is **not available from any registered leg**; recovering it
  is a question about the MPC's candidate ladder and its terminal economics on
  a two-level cruise, not about scenario registration. See
  `docs/modeling/dp_loss_map_20260902.md` §8 and the pin in
  `tools/test_run_hil_suite.py`.
- **Pass/fail:** fault-free; in Run at t = 180; the `ems-mpc` bands over
  (5, 190) s with `h2_cum_g` around the walk's 0.010835 g (ΔSoC −0.007318,
  eq-H2 0.028684, walk `I_fc` peak 0.3016 A) and `cmd_share_sp` moving by
  ≥ 0.05.
- ⚠️ **The share-motion floor was LOWERED 0.12 → 0.05 here, and that is a
  finding rather than a re-pin.** `mpc-sto` walks a share range of only 0.0833 on
  this stimulus, so the pre-swap 0.12 floor would have FAILED a correct run. The
  mechanism is the demand model and not the plant: `mpc-sto` plans against the
  demand transition matrix's conditional mean, which smooths the two cruise
  levels this scenario exists to separate, so it commands a narrower walk across
  the same operating region than `mpc-det` did.
- ⚠️ **Phase-free checks only.** The 1 Hz decision clock is not locked to the
  stimulus, and a phase-locked check has already failed a correct board on this
  very stimulus (campaign `20260901_024231`).
- ⚠️ The walk's open-loop fraction here is **0.6805**, the highest of the four
  (§6.1): most of this run is outside the closed loop by construction, so an
  improvement or a regression confined to it is unmeasurable. This leg is also
  the round's
  search-depth evidence: a 1e5 ms budget moves its hydrogen −21 % while its
  equivalent hydrogen moves 0.13 %, which is why every `h2_cum_g` band is a
  scale tripwire and the eq-H2 total is the search-invariant quantity.

#### ems-ftp75-mpc (350 s, any engine, EMS `mpc-sto`, gated behind `--with-ftp75`)

- **Tests:** the FTP-75 study segment, planned. The candidate leg of the
  `ftp75-mpc` frontier tuple; every stimulus key is the sibling FTP-75 legs' by
  reference — the same profile object, Run exit, zero preload and 0.8 A ceiling.
- **Pass/fail:** the `ems-mpc` list over (10, 340) s, `h2_cum_g` around the
  walk's 0.021983 g (ΔSoC −0.013792, walk `I_fc` peak 0.4886 A), share motion
  ≥ 0.15, prediction error ≤ 0.30.
- ⚠️ Its walk eq-H2 (0.055622) lands within 6e-6 g of `ems-ftp75-sdp`'s: two
  controllers reach the same value by different pairs, which is what the eq-H2
  metric is for.
- ⚠️ **Two open-loop figures apply to this cycle and they are different
  quantities.** 64.5 % is a property of the STIMULUS alone: the fraction of the
  FTP-75 Run window whose modelled source total sits below the 0.55 A open-loop
  line (`2 × SHARE_MINORITY_I_MIN_A − SHARE_GOV_OL_HYST_A`), derived by
  `run_hil_suite.py` for **`ems-ftp75-5050`**, whose fixed 0.50 split is what
  makes a source total predictable enough to compute that way. 66.75 % is a
  property of THIS LEG: the fraction of governor ticks the `ems-ftp75-mpc` walk
  spends in an open mode (§6.1), with the MPC's own commanded share deciding the
  source totals. A share-shifting controller loads one channel harder than the
  other, so its minority channel crosses the line at different times than
  `hold-5050`'s does. The two differ because the commanded split differs, and
  neither is stale. In both regimes the delivered split does not follow the
  command.
- ⚠️ No `dp_db` entry is prefilled for this leg: its matched solve is a job of
  tens of minutes and the FTP-75 bound leg's own table is stale.

### 6.2 The compressed-cycle legs (`ftp75c`, 2026-09-02, gated behind `--with-ftp75c`)

Five scenarios drive a **time-compressed FTP-75 cycle on a road-load-compensated
plant**. They are the first drive-cycle family on this rig that regenerates at
all, and everything specific to them follows from that one fact. Read
`docs/HIL_PLANT.md` §3.5 and §3.6 before reading a trace from any of them; the
design record is `docs/modeling/ftp75c_regen_cycle_design_20260902.md`.

**The stimulus.** `tools/ftp75c_profile.py` is the same EPA source segment as
`ftp75` (raw t = 0..340 s, sha256-verified) with the time axis multiplied by
0.5 before the profile offset, generated by
`tools/gen_ftp75_profile.py --time-factor 0.5` and never hand-edited. The
velocity axis is untouched, so the table keeps the same **234 points** and the
same 3.0 m/s peak, now at t = 125.0 s, and **every acceleration doubles** to a
peak of ±0.3492 m/s². The table runs t = 5.0..175.0 s; `FTP75C_RUN_EXIT_S` is
176.0 s and `FTP75C_DURATION_S` is 180.0 s, on the FTP-75 family's derivation
term for term. All five legs share one profile list object, one
`aux_preload_a` of 0.0 A and one `chg_i_ceiling_a`, which is what the frontier's
stimulus-coherence precondition asserts.

**The plant.** Every leg declares `"drag": "scaled-air"`, so the measured rig
road load is replaced by the study vehicle's scaled air drag, `k_air` =
0.0598 N/(m/s)², `F_c` = 0. That cuts the tractive demand by roughly 4.5× and is
what creates the regenerative braking energy: 51.25 % of braking kinetic energy
reaches the shaft, 15.662 J survives the 1.5 A VESC clip and 12.530 J reaches
the V-MOT node. ⚠️ **The compensated plant is HIL-only** and needs a second
road-load motor to replicate on the bench (`HIL_PLANT.md` §3.5). `drag` is a
fingerprinted stimulus key, so a leg run under `--drag rig` is a different
vehicle and must not be compared with one run as declared.

**The regen manager.** `charge_goal` is forced to 1.0 over **six derived
windows carrying 19.600 s**, 11.5 % of the 170 s cycle, by a **common layer over
every strategy** rather than by per-strategy logic. Every strategy brakes at the
same instants because every strategy follows the same profile, so making the
layer common is what keeps a comparison between these legs a comparison of share
policies. The windows carry a 0.20 s lead-in and a 0.20 s lead-out, and the
lead-in is safety-critical: asserting `charge_goal` one tick before the
commanded current has gone negative takes `chargingControl()`'s CRUISE branch,
calls `assertFcChargeEnable(true)`, drops BT off the bus and creates the
single-source condition that has latched `OC_FC` before. Windows are re-derived
at run time from the **resolved** drag mode, so a `--drag rig` control run of any
of these scenarios gets the empty window list its own physics implies.

**Observables, identical on all five legs.** The regen path is
strategy-independent by construction, so one builder emits the same four checks
everywhere and a drift between them would read as a strategy difference the
design says cannot exist:

- `ftp75c_regen_duty`: `SW_REGEN` set for at least 15 000 ticks over
  (5.0, 175.0) s, against a modelled 19.6 s. An **aggregate** duty and not a
  phase-locked window assertion, per the standing guidance.
- `ftp75c_regen_charge`: `I_charge` ≥ 0.06 A inside the cycle's first long
  window (62.0, 68.0) s, against a modelled peak of 0.124 A. A closed switch
  with no current behind it satisfies the duty check and nothing else.
- the chopper's `total_of` `chopper_clamp` `energy_j` ≥ 2.5 J, against a
  modelled 4.2 J in-window plus 0.5 J outside. The chopper is a **residual
  absorber**, so this is evidence of harvest and not of loss.
  ⚠️ **THIS CHECK LIVES IN `events_require`, NOT IN `signals_require`** (fixed
  2026-09-03). It shipped in the signals list on all five legs and could not pass
  on any run on any board: `scan_signals()` reads columns, so an aggregator with
  no `column` recorded nothing and `min_value` failed an unmeasured peak by
  design; with no `name` the judge named it from the label's first word, so five
  identical checks were reported as `signal_the`. It failed all five ftp75c legs
  of campaign `hil_report_20260902_220604` and left both ftp75c frontier tuples
  UNVERIFIED. Three import guards now refuse the shape: every `signals_require`
  spec must declare an observable, none may carry `total_of`/`max_of`, and every
  one needs an explicit `name`.
  ✅ **MEASURED, and the floor is UNCHANGED at 2.5 J:** the physics clears it 2.2×
  — **5.4558–5.4911 J** across the five legs (events sum, cross-checked against
  ∫`p_chop_w` to under 0.1 %), of which 3.83–3.87 J is in-window (model 4.2,
  −8 %) and **1.60–1.63 J outside** (model 0.5, **3.2×** — a bleed-era shift: with
  `R_NODE_BLEED_OTHER` 60 kΩ the RGN node parks at 18.10–18.11 V between windows
  and the chopper trickles ~11 mW).
- `ftp75c_node_lift`: `V_rgn` ≥ 17.9 V for at least 400 ms of the same window.
  The one check that cannot be satisfied by bookkeeping: it asserts that V-MOT
  actually lifted onto the 18.1 V clamp.

The four legs built by the family builder (all but `ems-ftp75c-mpc`, which is
built by `_mpc_expectation()` and carries the MPC list instead) additionally
carry `ftp75c_cadence` (≥ 140 000 rows in the Run
window, so every window-scoped bound is judged on a complete cycle),
`ftp75c_peak_commanded` (`cmd_v_sp` ≥ 2.85 over (120, 130) s) and
`ftp75c_fc_bounded`, an `I_fc` **ceiling** at twice that leg's own modelled peak.
The ceiling is per leg because the four legs command four different splits of one
0.3311 A source total, so a single shared bound would be vacuous on the
`mpc-sto` leg and a tripwire on the `sdp-v4` one.

⚠️ **`ftp75c_fc_bounded` IS TWO ARMS FROM 2026-09-03**, the
`socband_fc_peak_bounded` shape applied to this family. The single 2×-walk
ceiling failed `-5050` (+4.58 %) and `-socband` (+2.86 %) in campaign
`hil_report_20260902_220604` on a correct board and a correct plant: on **all
five** legs the in-window `I_fc` maximum is a CHARGE-HANDOFF TRANSIENT at
t ≈ 171.31 s with switch 0x35 (`BT_BUS` LOW — the `assertFcChargeEnable()`
exclusion, so the FC carries the load single-source) and the vehicle STOPPED
(v 0.090 m/s, `p_mot` 0): `I_fc` 0.3698 / 0.3818 / 0.3810 / 0.3716 / 0.3769 A =
aux 2.27–2.36 W plus the charger's referred bus draw at `I_charge` 0.38–0.40 A.
Only two legs failed because their walk peaks are the lowest, which makes the old
check a threshold-ordering accident rather than a test.

**The walk's drive-peak model is accurate and the arm that tests it does not
move.** With `SW_FC_CHARGE` masked the drive peaks are 0.1844 / 0.1898 / 0.2917 /
0.2536 A at t ≈ 143.7 s (v 2.87 m/s) against walk 0.1768 / 0.1856 / 0.2872 /
0.2490 — **+4.3 / +2.3 / +1.6 / +1.8 %**, and 47–95 % under their own ceilings.
Arm 1 keeps the 2×-walk bound with `exclude_when_switch_bit` `SW_FC_CHARGE` and
`exclude_hold_ms` **300**, a SETTLING TAIL allowance and not a window cover: the
`SW_FC_CHARGE` ticks are masked in full however long the bit stays set, and the
hold runs after it clears, because the charger's referred bus draw does not stop
at that instant. The measured charge windows are **0.08–0.46 s** long
(79.8–100.1 ms at ≈ 67.22 s, 200.0–281.2 ms at ≈ 171.05 s, and
`ems-ftp75c-socband`'s 460.1 ms at 163.5763–164.0364 s), so an earlier reading
of "0.08–0.28 s, longest 281 ms, the hold must cover the whole transient" was
wrong in both halves and 300 ms nevertheless stands. Arm 2,
`ftp75c_fc_bounded_charging`, is a whole-window **0.60 A** ceiling — unmasked, for
`socband_fc_peak_charging`'s reason (a mask keeping only charge ticks would be
vacuous on a leg that never charged) — against a measured maximum of 0.3818 A and
43 % under `LIMIT_I_FC_MAX`. It is a fixed number rather than a multiple of the
walk peak because the quantity has nothing to do with the leg's commanded split.

⚠️ **THE HANDOFF ITSELF IS A SCENARIO-DESIGN GAP AND IT IS FIXED SEPARATELY**
(ruling D-4). `RegenManager` forced `charge_goal` to the window's wall-clock end,
and on windows 3 and 6 the vehicle stops first, so the firmware read cruise with
charge intent and opened the single-source `FC_CHARGE` path. The manager now
releases on the commanded motor current reaching the firmware's own `regenActive`
exit, −0.1 A, which is ABOVE the −0.2 A the window opens on: the two levels form a
hysteresis band, and a single level was itself a defect (review finding H1 —
`docs/HIL_PLANT.md` §3.4 carries the trace).

⚠️ **THE HANDOFF IS BOUNDED, NOT CLOSED, AND ARM 2 IS WHAT BOUNDS IT.** The host
commands at 50 Hz, so a release lands up to 20 ms before the new command reaches the
firmware. Measured on campaign `hil_report_20260902_220604`, release instant to the
first `FC_CHARGE` rise: **12.93 / 20.25 / 4.88 / 13.04 / 1.04 ms** at window 3
(≈ 67.2 s) and **15.98 / 6.29 / 10.75 / 1.95 / 7.30 ms** at window 6 (≈ 171.04 s),
across `-5050` / `-dp` / `-mpc` / `-sdp` / `-socband`. Nine of the ten are inside one
commander period, so a short single-source `FC_CHARGE` handoff may still occur at
BOTH edges. Arm 2 therefore stays: it bounds whatever handoff remains rather than
assuming there is none.

✅ **FIRST-OF-KIND ftp75c PHYSICS** (campaign `hil_report_20260902_220604`, all
five legs): **6 REGEN windows carrying 19.21–19.25 s** on four legs against a
modelled 6 / 19.6 s (−2 %); the socband leg reads 7 because a 20 ms drop-out
splits window 6. `REGEN` and `FC_CHARGE` are never simultaneously high (0 overlap
ticks, five legs), `MOT_PWR` is high on every regen tick, the 8 s dwell is
respected, and every `BT_BUS` cut (0.052–0.120 A) and `FC_CHARGE` cut
(0.082–0.231 A) is under the 0.5 A guard. **Regen charge to the pack is
0.734–0.737 C per cycle** against the walk's ~1.17 C, a realizable fraction of
**0.63** against the design's modelled 70.7 % — and the cause is the
WINDOW-LENGTH DISTRIBUTION (four windows of 1.0–1.6 s against ~0.9 s of Ag105
dead time), not `ETA_REGEN` or the VESC clip. The SoC credit remains unresolvable
(+4.1e-5, below the column's quantization), which confirms the standing rule
below.

⚠️ **THESE ANCHORS ARE PRE-D-4 AND ARE NOT DIRECTLY COMPARABLE WITH THE NEXT
CAMPAIGN'S.** Campaign `hil_report_20260902_220604` ran with the manager holding
`charge_goal` to each window's WALL-CLOCK end, so its 6 windows / 19.21–19.25 s /
0.734–0.737 C were measured on a DIFFERENT COMMANDED STIMULUS from the one the next
campaign will run. Ruling D-4 releases windows 3 and 6 at the vehicle's standstill,
which removes about 0.10 s and 0.26 s of commanded regen respectively: the expected
live duty is **≈ 19.25 s minus ~0.35 s**, and the pack charge falls with it by
roughly the same fraction. Re-pin all three anchors from the first post-D-4
campaign rather than reading a drift into the difference. The `ftp75c_regen_duty`
floor of 15 000 ticks survives that reduction with ~26 % margin. The walk still
takes the wall-clock fallback (it does not carry `fb["current"]`), so its 19.600 s /
1.172913 C remain UPPER BOUNDS on the live figures rather than predictions of them.

⚠️ **DO NOT ASSERT SoC DIRECTION ON THESE LEGS.** `HIL_SCENARIOS.md` already
states this for `regen-harvest-true`, and the reason applies with more force
here: the credit is **1.1729 C**, about 1.4 % of the cycle drain, a SoC gain near
+5.5e-5 against a −0.0054 excursion. It is invisible in the SoC trace. Read the
harvest off `I_charge`, the `chopper_clamp` event's `energy_j` and the plant's
`regen_energy_j` counter.

⚠️ **The credit is identical on all five legs, 1.1729 C on the same six
windows**, because the manager is common and the credit is share-independent.
`ftp75c` validates the regen model end to end and REDUCES the DP's regen
divergence rather than closing it: the bound now earns the same credit the run
does, and what remains is the Ag105 settle and ramp, which cost roughly the
first 0.9 s of every window and hold the realizable fraction near 70.7 %. However, it is **not** expected to reorder the strategies, and a
reordering on this stimulus is a defect signal rather than a result.

⚠️ **Every band on this family is PROVISIONAL.** No campaign has run any of it.
The values are governor-walk predictions, and `ETA_REGEN` = 0.80 and
`VESC_REGEN_I_MAX_A` = 1.5 A are both `TODO(verify)`, with the whole harvest
column linear in the first.

**All five expect `allow_only: 0`.** The peak source total is 0.3311 A against
`LIMIT_I_FC_MAX` 1.4 A, so the family has far more margin than any rig-drag leg.
The specific latch to watch is `FAULT_SWITCH_CONFLICT` (0x0008): it would mean
the regen manager provoked the CRUISE branch inside a braking window, and the
window derivation is then the first thing to re-derive.

#### ems-ftp75c-5050 (180 s, any engine, EMS `hold-5050`)

- **Tests:** the constant 50/50 split, so any share deviation belongs to the
  firmware's share loop and the plant and never to the EMS. On this family it is
  also the cleanest read of the regen path, because `hold-5050` commands no
  `charge_goal` of its own at all; every assertion of it comes from the common
  manager. It is the one leg on which `chg_i_ceiling_a` is declared although the
  strategy never commands charging, because here the manager does.
- **Pass/fail:** the family's checks, with `I_fc` ≤ 0.3536 A (twice the walk
  peak of 0.1768 A, 25 % of `LIMIT_I_FC_MAX`). Walk: h2 0.006288839 g,
  ΔSoC −0.001926, 1.1729 C to the pack.

#### ems-ftp75c-socband (180 s, any engine, EMS `soc-band`, FRONTIER REFERENCE)

- **Tests:** the causal charge-sustaining policy, and the reference leg of both
  compressed-cycle frontier tuples.
- ⚠️ **It runs PER-SCENARIO charge thresholds, and the override is what makes
  it usable as a reference.** `SOC_BAND_CHARGE_ENTER_ITOT_A` is 0.60 A and this
  cycle's entire source total peaks at 0.3311 A, so the shipped threshold sits
  above every instant of the cycle: the leg would admit a charge window at the
  first cruise sample and never exit it by current, which would make it a
  charge-saturated control rather than a policy. Both thresholds are therefore
  divided by `DRAG_INERTIA_RESIDUAL` 4.486628331803267, the same factor the
  distribution POSITION it occupies, giving **0.18074 A enter and 0.33107 A exit**. The override is
  a scenario key, so the 61 s and `ftp75` legs are untouched.
- **Pass/fail:** the family's checks, with `I_fc` ≤ 0.3712 A (walk peak
  0.1856 A); plus `ftp75c_socband_not_saturated`, `SW_FC_CHARGE` set for at most
  120 000 ticks of the 170 s cycle. A FAIL there means the override did not
  arrive, and the tuple's ratios then mean nothing. Walk: h2 0.006448769 g,
  ΔSoC −0.001850.

#### ems-ftp75c-sdp (180 s, any engine, EMS `sdp-v6`, FRONTIER CANDIDATE)

**Rebound `sdp-v4` -> `sdp-v6` 2026-09-03**; the two artifacts agree on every
row this leg traverses, so the figures below are unmoved.

- **Tests:** the causal SDP policy on the compressed cycle, earning the braking
  credit through the plant rather than through a re-solved artifact.
- ⚠️ **No new SDP artifact was solved for this stimulus, deliberately.** The
  regen credit enters through the plant and the pack, not through the policy's
  decision law, and `sdp_policy_v4`'s axes, relative SoC and a demand bin, are
  stimulus-independent by construction. Re-solving would have produced a second
  artifact differing from `sdp_policy_v4` only in the demand map it was fitted
  on, with no campaign able to tell the two apart.
- **Pass/fail:** the family's checks, with `I_fc` ≤ 0.5744 A (walk peak
  0.2872 A, the highest of the four). Walk: h2 0.009897751 g, ΔSoC −0.000464, and
  the policy holds its 0.85 share rail through the cycle, which is why it burns
  more hydrogen and drains far less pack than the reference.

#### ems-ftp75c-dp (180 s, **hifi only**, EMS `dp-replay`, FRONTIER BOUND)

- **Tests:** the non-causal lower bound, and the **first DP table ever solved
  with the braking credit in its demand model**
  (`gen_dp_ems_table.py --drag scaled-air --eta-regen 0.8`). That is the point
  of the leg: a credit-free table must supply with hydrogen the SoC the run gets
  back from braking, so its total is inflated and the run's deviation against it
  is correspondingly optimistic. The `regen_bound` correction that
  `hil_report_analysis.matched_dp_for_run()` prices per run goes to zero here.
- **hifi only,** for `ems-dp-replay`'s reason exactly: the table is solved
  `--charger-accounting physical` and `bind_scenario()` refuses the mismatch at
  startup. That bind now carries a **third era guard**: the table's `drag` and
  `eta_regen` must match the run's plant. Its message states that the
  profile fingerprint cannot catch the `eta_regen` half at all and catches the
  `drag` half only when the scenario declares the key.
- **The table:** `tools/dp_tables/dp_ems_table_ems-ftp75c-dp.csv`. ⚠️ **A bare
  `--scenario ems-ftp75c-dp --force` does NOT regenerate it.** `--eta-chg` and
  `--loss-map` default to their own era sentinels, so that command solves a
  1:1-charger, loss-map-free table which `bind_scenario()` then refuses. The
  table's own `# command:` header line is the authoritative recipe and is
  reconstructed from the parsed arguments for exactly this reason:

  ```
  C:/Users/ricky/miniforge3/python.exe tools/gen_dp_ems_table.py \
      --scenario ems-ftp75c-dp --soc0 0.7 --capacity-ah 5.0 --stage-dt 0.1 \
      --lambda-dev 0.0 --lambda-term 1.0 --n-share 41 --soc-step 5e-06 \
      --charger-accounting physical --run-exit 176.0 \
      --match-terminal-soc heuristic --match-tol 2e-06 \
      --eta-chg 0.88 --loss-map plant --drag scaled-air --eta-regen 0.8 --force
  ```

  `--drag` alone would have sufficed for the road load, because the scenario
  declares the key; `--eta-regen` is then derived from it. Both are written out
  because the header line records the resolved values.
- ⚠️ **The bound is not strictly below the causal reference on this stimulus.**
  The offline matched solve reads the DP **+0.06 % above** the `soc-band` walk at
  matched terminal SoC (0.00598238 g against 0.00597881 g; target 0.697961,
  `lambda_term` 2.48383 in 21 solves, residual +1.82e-06 SoC). That is the
  discrete control grid; `LAMBDA_TERM` to terminal SoC is monotone but not
  continuous, and it is why the tuple's vs-bound arm reads about 1.01. Walk:
  h2 0.006619509 g, ΔSoC −0.001781.
- **All five legs carry a prefilled `dp_db` record.** Their 180 s duration is
  above `MATCHED_DP_LONG_DURATION_S` 100.0 s, so an on-the-fly matched solve
  would need `--matched-dp-allow-long`; prefilling moves it off the campaign
  critical path instead. Each was solved at that leg's own governor-walk
  terminal SoC, at `--eta-chg 0.88 --loss-map plant` with the road load and the
  regen era resolved from the scenario. Total 1367 s, 22.8 min.

  | Leg | target SoC | `h2_dp` (g) | walk h2 (g) | walk vs bound | converged |
  |---|---|---|---|---|---|
  | `ems-ftp75c-5050` | 0.698086 | 0.006287189 | 0.006288839 | +0.026 % | yes |
  | `ems-ftp75c-socband` | 0.698150 | 0.006444612 | 0.006448769 | +0.065 % | yes |
  | `ems-ftp75c-sdp` | 0.699536 | 0.010330269 | 0.009897751 | **−4.187 %** | **no** |
  | `ems-ftp75c-dp` | 0.698219 | 0.006616039 | 0.006619509 | +0.052 % | yes |
  | `ems-ftp75c-mpc` | 0.696885 | 0.003305625 | 0.003311646 | +0.182 % | yes |

  Four of the five sit within +0.19 % of their bound, against the +4.35 %
  the credit-free `ems-ftp75-dp` bound carried before this round. That
  agreement is the regen era working: the run and the bound now earn the same
  braking credit. ⚠️ **The `-sdp` row is the exception and it is not noise**;
  see that leg's entry for why its matched-DP figure is not a bound at all.

#### ems-ftp75c-mpc (180 s, any engine, EMS `mpc-sto`)

- **Tests:** the governor-aware receding-horizon controller, and the candidate
  of the `ftp75c-mpc` tuple. Reference and bound are the sibling tuple's, so the
  difference between the two records is the difference between `sdp-v4` and
  `mpc-sto` and nothing else.
- ⚠️ **One thing here is true of no other MPC leg:** the planner's prediction
  model carries the regen credit, so its charge enumeration runs against a mask
  that excludes every regen-capable stage: the exclusivity term, the host-side
  image of `assertFcChargeEnable()`. The credit is share-independent, so it
  cannot change which candidate the search prefers on a braking stage; what it
  can change is the terminal SoC the Huber cost is priced against. Read
  `mpc_share_pred_err` on this leg before reading its ratios; the band is 0.30,
  as on every other MPC leg.
- **Pass/fail:** the family's four regen checks appended to the standard MPC
  list over (5.0, 175.0) s. This leg is built by `_mpc_expectation()` and not by
  the family builder, so it carries `mpc_fc_peak_bounded`, the planner's own
  0.85 × `LIMIT_I_FC_MAX` budget, in place of the family's per-leg `I_fc`
  ceiling. Its walk peak `I_fc` is 0.0912 A, **the lowest of any registered
  drive-cycle leg**, so that bound has very wide slack here.
- ⚠️ **No degenerate-constant share guard, and the absence is deliberate.** The
  walk commands a constant 0.2500 for the whole cycle, range exactly 0.0000,
  because the compensated demand is low enough that the planner rails to the
  battery-heavy end of its ladder and stays there. That is the metric working:
  this leg drains the pack hardest (ΔSoC −0.003115 against the reference's
  −0.001850), burns the least hydrogen (h2 0.003311646 g) and has the lowest
  eq-H2 of the four precisely because the two move together. If a campaign shows
  the share moving, **that** is the finding, because it would mean the live plant's
  demand is materially above the walk's.

#### The two frontier tuples

`ftp75c` is a different `ems_v_profile`, a different `duration_s` and a
different `drag`, so it fails the stimulus-coherence precondition against the
`ftp75` legs and carries **its own tuples** rather than being slotted into the
existing entry. `ftp75c` takes reference `ems-ftp75c-socband`, candidate
`ems-ftp75c-sdp`, bound `ems-ftp75c-dp`; `ftp75c-mpc` substitutes
`ems-ftp75c-mpc` as candidate. Both carry the `ftp75` tuple's thresholds
verbatim, `vs_reference_max` 1.02 and `vs_bound_max` 1.06, so the compressed and
uncompressed records read on one scale. The governor walk gives `ftp75c`
vs_reference **1.0093–1.0169** and vs_bound **1.0090–1.0162**, and `ftp75c-mpc`
vs_reference **0.9862–0.9931** and vs_bound **0.9855–0.9928**, across the whole
λ band [0.409, 0.415]. All four asks are cleared. However, the `ftp75c`
vs-reference arm sits within **0.3 % of its 1.02 ask** at the top of the band, so
a first campaign reading just over 1.02 is a calibration event rather than a
policy failure.

**Campaign cost:** five legs at 180 s plus five 5 s settle pauses, **925 s or
15.4 min** on bench. `run_hil_suite.py --list` prints the figure alongside the
other opt-in sets, with an extra line recording that this set is the only one
that changes the plant.

## 6a. Drive-law scenarios

Legs whose subject is the velocity loop itself, not energy management. They borrow the `hold-5050` EMS only as a setpoint source (the demonstration banner it prints is cosmetic), pin the share at 0.50, and are excluded from the matched-DP pass.

### drive-ripple-meas / drive-ripple-force (67 s each, any engine, EMS `hold-5050`) — 2026-11-04

- **Tests:** the drive law's response to a once-per-flywheel-revolution ripple, the
  A/B that fw v37's lower-crossover law exists for (`docs/fw37_planning_2026-11-04.md`
  sections 6.1, 9.1). The plant's flywheel is otherwise perfectly smooth, so these
  are the only legs that contain the disturbance. Each leg injects one hypothesis
  through `Plant`'s rotation-locked hooks (`SCENARIOS[...]["drive_ripple"]`,
  `docs/HIL_PLANT.md` section 3.7), locked to the plant's own flywheel angle
  (R = 0.0762 m, `FLYWHEEL_RADIUS_M`; f_rot = 2.089 Hz per m/s):
  - `drive-ripple-meas`: **measurement** ripple (encoder artefact), 0.020 m/s peak 1x
    on the injected `v_actual` only; the true speed is untouched. The amplitude is
    **constant** in m/s; a real eccentric disc reads v(1 + e cos θ), i.e. an artefact
    proportional to speed and signed with the rotation direction. The constant form
    follows the bags' flat ~13–14 mm/s "external" component (planning section 6.2).
  - `drive-ripple-force`: **force** ripple (real speed ripple), 1.0 N peak 1x added to
    the net force; the true speed ripples and the injected speed shows it. The plant
    refuses `force_n >= F_COULOMB` and negative or non-finite amplitudes.
- **Running it:** in the default plan (not opt-in) and registered last; run the pair
  alone with `run_hil_suite.py --scenarios-only --only "drive-ripple-*"` (quote the glob;
  `docs/HIL_USER_MANUAL.md` section 5, "Running a subset"). It is skipped under `--pi-live`
  and scores against the repo `drive_controller_coeffs.h`, so the repo must match the flash.
- **Profile:** SAFE → HYBRID at 3.0 s; ramps to cruise **holds of 10 s at 1.0, 1.5,
  2.2, 2.7 m/s** (t = 5–15, 16–26, 27–37, 38–48; the first 4 s of each is settle,
  the last **6 s analysed**, 12–33 whole revolutions); setpoint drop to 0 at 48 (zero
  cutoff, coast to rest in 3.6 s); a **0 → 2.0 m/s step at 55.0 held 6 s**; setpoint 0
  at 61; Run exit at 64; end at 67. Share fixed at 0.50 (in band — the share loop is
  not exercised on purpose); no segment commands braking current (every slow-down is a
  zero-cutoff coast, because a tracked ramp-down near standstill swings the
  ripple-modulated command negative). New CSV columns `v_true` and `fly_theta` are
  appended on these two legs only. The pair is registered LAST, so no existing leg's
  plan position moves, and it is excluded from the matched-DP pass (a drive-law
  experiment, not an EMS leg).
- **Pass/fail** (`FAULT_EXPECTATIONS[...]["drive_ripple"]`, `scan_drive_ripple()` /
  `judge_drive_ripple()`): fault-free (`allow_only: 0`) and in Run at t = 60.5; then,
  from a least-squares lock-in on `fly_theta` over an integer number of revolutions
  (mean and trend fitted jointly):
  - `ripple_columns` — the CSV carries `v_true` / `fly_theta` (a child that predates
    the hooks, or a scenario that did not declare them, FAILs here and nothing else
    is scored); its detail carries the scored law's sha256.
  - `ripple_law` (only on failure) — the repo `drive_controller_coeffs.h` did not
    parse. The leg FAILs with the parser's message and the rest of the campaign runs;
    `build_plan()` warns up front. The scored law's sha256 is recorded in
    `metrics["drive_ripple"]["repo_law_sha256"]`.
  - `ripple_config_consistent` — the run's own sidecar (`config.drive_ripple`,
    `config.drag`) matches the expectation. The prediction is built from the
    sidecar's values; a mismatch is a FAIL, never a silent re-score. An unreadable
    sidecar also FAILs ("NOT VERIFIED - the run's sidecar was unreadable; stimulus not
    cross-checked"), while the amplitudes are still scored from the suite constants.
  - `ripple_current_1x[v]` — the `current` 1x amplitude within **±15 %** of the
    prediction from the **repo** `drive_controller_coeffs.h` closed around this plant's
    `M_EFF`/`B_EFF`/`K_F` (`tools/drive_ripple.py`: |C S|·A_meas, or |T|·F/K_F). The fw
    v35 law's prediction (frozen table from `ab4a705`) is printed beside it.
  - `ripple_discriminator[v]` — a **hook and loop-gain** check, not a bench method.
    Meas: true/injected 1x within ±15 % of the predicted |L(f_rot)| (the
    board-dependent part) **and** injected-minus-true 1x within 10 % of A_meas. Force:
    true/injected in [0.9, 1.1] **and** injected-minus-true 1x under 5 % of the
    injected 1x. It reads `v_true`, which no bench log has; on bench observables
    i / v_inj = −C under **both** hypotheses, so it does not transfer.
  - `ripple_unsaturated[v]` — no `current` sample within 0.05 A of the ±12 A rail. A
    sanity check that the holds are linear (expected peaks 4–6 A), not a margin test.
  - `ripple_drive_law_identified` — needs **≥ 3 measured holds** and a match (within
    ±15 %) to the repo law at a **strict majority** of them; ties fail. When it fails
    and the measurement is within ±15 % of the fw v35 law at a majority, the detail
    says the board **appears to run the other drive law** (the suite cannot read
    `FW_VERSION`; check the flash first); otherwise it says the measurement **matches
    neither law** and lists next steps (the flashed build and `HIL_SIM`, the
    `achieved_rate` / `max_tick_overrun` checks, `config_mismatch`, and the per-hold
    deviations: a uniform offset suggests latency or plant, a scatter suggests noise).
    The verdict is appended to the summary row as `law: repo OK` / `law: v35-like` /
    `law: NEITHER` / `law: unmeasured`.
  - **Report only** (notes, `metrics["drive_ripple"]`): the step's 2 % settle,
    overshoot, peak `current` and rail time, all on `v_true`, which still carries the
    1x (one amplitude is +0.25–0.76 % of 2.0 m/s, riding on the overshoot); the
    `I_fc + I_batt` 1x; phases; and the **bench-transferable bus signature** below.
- **Bench-transferable signature (report only).** The bus current is billed from the
  TRUE shaft power, I_bus ≈ K_F·i·v_true/(η_boost·V_bus) + const, so to first order
  δI_bus = k_bus(v0·δi + I0·δv_true). In bench terms (measured i and v_inj phasors
  only): artefact hypothesis δv_true = −L·v_inj (L the predicted loop gain); real
  hypothesis δv_true = v_inj. Both predicted bus phasors are printed beside the
  measured one, with their contrast. The common v0·δi term dominates, so the contrast
  is small (6–12 % on the simple engine); a verdict is printed only when one residual
  is under half the other, otherwise "indistinct". Under the hi-fi engine the gain is
  approximate (the source currents are converter terminals); the phase is what
  separates the hypotheses.
- **Expected `current` 1x amplitudes** (HIL plant, nominal 1.0 ms pipeline latency,
  2.0 ms controller period; holds 1.0 / 1.5 / 2.2 / 2.7 m/s):

  | law | meas (A) | force (A) | meas true/injected |
  |-----|----------|-----------|--------------------|
  | fw v37 (repo) | 0.642 / 0.624 / 0.587 / 0.555 | 0.698 / 0.453 / 0.290 / 0.224 | 0.461 / 0.297 / 0.192 / 0.150 |
  | fw v35 | 1.511 / 1.798 / 1.846 / 1.818 | 1.645 / 1.305 / 0.913 / 0.733 | 1.409 / 0.861 / 0.557 / 0.442 |

  Step (offline simulation, true speed): fw v37 ~1.8 s settle / ~9 % overshoot; fw v35
  ~1.25 s / ~3–4 %; both ~1.05 s on the +12 A rail. The fw v37 figure is on the HIL
  plant (`M_EFF`/`B_EFF`/`K_F` plus Coulomb friction and the ±12 A rail), so it does not
  equal the 1.624 s / 11.6 % in the ledger, which is the synthesis plant's.
- **Tolerance basis (±15 %, tightened from the spec's proposed ±25 %; re-derived in
  the fix round):**

  | term | bound |
  |------|-------|
  | HIL pipeline latency outside the controller ZOH, band [0, 3] ms around a 1.0 ms nominal (host-tick round trip R = 1–3 ms, minus the tick the step-before-send lead cancels, plus a late-`loop()` tick) | ≤ 4.1 % (fw v35), ≤ 1.4 % (fw v37) |
  | board's effective controller period 2.0–2.1 ms (`rateLimitDue()` re-arms from `now`; since WQ-050 Exact Drive Tick the drive gate is a deadline grid whose hardware mean is exactly 2.0 ms on a 1136 / 2272 us mix and which still fires every 2.0 ms on the 1 ms HIL loop, so the band stays valid) | ≤ 1.1 % alone; ≤ 4.1 % jointly with the latency band |
  | predictor vs a tick-exact simulation of the same Hanus recursion and plant | ≤ 0.022 % |
  | lock-in estimation | < 0.1 % |

  About 4.3 % is accounted for, which leaves roughly 3.5x margin. The two laws differ
  by 2.4–3.3x, so the band can never admit the other law. Within one 6 s window the
  free-running clock phases are a fixed draw, not their mean, so a run sits at one
  round trip (or alternates between two adjacent ones).
- **Deviation from the first spec:** the meas-leg discriminator was specified as
  "true/injected < 0.3". That ratio is the loop gain |L(f_rot)|, which is 0.46 for fw
  v37 and 1.41 for fw v35 at the 1.0 m/s hold, so a fixed bound fails a correct board;
  it is scored against the prediction instead, and the artefact itself (injected minus
  true) is scored directly.
- **Why useful:** the only HIL evidence of the drive law's ripple amplification; a
  validation of the plant hooks and of the board's loop gain where the truth is known;
  a bench-transferable bus signature to compare against the SD capture; and, because
  the suite cannot see `FW_VERSION`, a drive-law identifier.

## 7. Share-loop and topology scenarios

### handoff-sag (24 s, hifi only, suite forces `--soc0 0.90`)

- **Tests:** the TP0178/TP0201 class: at a 0.74 A pre-load the share setpoint is
  railed to 0.0, so the setpoint latch cuts FC off the bus; a +1.5 A step at t = 20
  then probes the single-source sag depth and the UV dwell decision. A reactive
  standby pickup is *not* reachable from a setpoint-latched cut (the switch is
  EN-low) — the scenario's scope is the cut's load guard and the sag, stated
  honestly in the registry.
- **Pass/fail:** only `FAULT_UV_BUS` allowed (kept as class-modelling permissiveness;
  measured min V_bus 14.43 V means it is never exercised here — OC_BT would win
  first); survive to t = 20 in Run; and `FC_BUS_ENABLE` must be open for essentially
  the whole (8, 20) s window (≤ 200 set ticks), proving the cut actually happened
  and held. The 2 s gap between the cruise step and the rail command is
  load-bearing: the drive transient must settle below the 0.5 A cut guard first.
- **Pack-floor margin (WQ-069, 2026-11-30).** The suite starts this leg at
  `--soc0 0.90` (OCV 8.120 V). At the default 0.70 (OCV 7.857 V) the +1.5 A
  step put ~5.0 A on the pack and V_batt settled 43 mV under the fw v30
  `LIMIT_V_BATT_MIN` 7.4 V, so the armed dwell latched `FAULT_UV_BATT` at
  22.706 s and Block A (`hil_report_20261130_223358`) failed `fault_allow_only`.
  An offline replay of that run's actuator words at 0.90 gives 4.86 A on the
  pack after the step and V_batt 7.655 V at the 24 s run end, **0.255 V above
  the floor**, settling toward 7.631 V (+0.231 V). `UV_BATT` is deliberately
  not in `allow_only`: a latch here means the stimulus left its design point.
- **Why useful:** live reproduction of a recorded bench hazard class, and the
  single-source sag depth on the hi-fi droop model.
- **⚠️ THE UV-DWELL OBJECTIVE MOVED OUT (2026-09-01, operator ruling).** This scenario
  never delivered it and could not: its bus floor is reached on the BT rail behind an
  `OC_BT` latch (measured min `V_bus` 14.43 V, 2.43 V above the limit), so the dwell
  decision was never the thing being measured. **`v-bus-sense-offset` is its home now**
  — it walks the *sensed* rail below the limit for a controlled 12 ms and then 60 ms and
  so asserts `UV_BUS_DWELL_LATCH_MS` from both sides. Read no UV-threshold number off
  this scenario. The `FAULT_UV_BUS` allowance stays here as class-modelling
  permissiveness, not as coverage.

### share-staircase (47 s, any engine)

- **Tests:** two motor-free phases at two loads. Phase A (I_tot ≈ 1.2 A): a
  0.80 → 0.20 share staircase straddles the governor's [0.25, 0.75] rails — the
  clip band becomes a designed observable. Phase B (I_tot ≈ 0.55 A, below the cut
  guard): excursions to 0.95 and 0.05 cut and restore BT_BUS and FC_BUS, with all
  four edge latencies measured.
- **Pass/fail:** fault-free; survive to t = 32 in Run; the top step commanded and
  the full sweep observed on `cmd_share_sp`; `I_fc` railed to ≥ 0.80 A at the top
  and falling ≥ 0.50 A across the sweep (the board tracked, not held); both cuts,
  both restores, and four edge latencies each ≤ 40 ms — a regression tripwire (the
  measured value is the deliverable; the spread is 50 Hz command-arrival phase, not
  a firmware tick).
- **Why useful:** it converts the incidentally-measured TP0170–0180 clip band into
  a designed, bidirectional sweep, and it is the only scenario that quantifies the
  cut/restore latency rather than just their occurrence.

### fw26-clamp-cruise (38 s, any engine)

- **Tests:** the fw v26 source current-ceiling clamp
  (`applyShareCurrentCeilings()`) under control. The clamp is reachable only
  above **1.55 A of two-source total** (`SHARE_GOV_I_FC_CEIL_A` 1.25 A plus the
  minority-current floor 0.30 A). WARNING - corrected 2026-09-02: this entry
  said it was the only stimulus that reaches the clamp at all, quoting a
  1.462 A set maximum that is the EMS legs' figure and omits the `ems-y`
  quartet. `ems-y-b30-v3` does reach it - reconstructed commanded `I_fc`
  **1.5180 A** for **11 ticks** at t = 27.020 s
  (`tools/probes/probe_fw26_clamp_reachability.py`; campaign B: 1.5173 A /
  9 ticks) - but only as an 11 ms transient at a region boundary, which cannot
  bound a held current or a controlled release.
  ✅ **MEASURED ON THE BOARD** (campaign `hil_report_20260902_220604`, the first
  fw v26 campaign): the clamp engaged on `ems-y-b30-v3` and **only** there — aux
  bits 4/5 zero on the other 42 scenario runs and on all 27 replays — for
  **12 ticks, t = 27.009387 to 27.020033 s**, FC flag only (aux 0x13), the BT flag
  never set. The reconstruction was right to a tick. Engagement recomputed from
  the trace: share step 0.35 → 0.65 at 27.006249 s, filtered total 2.3191 A
  (EMA α 0.05), implied FC demand 1.5074 A = +20.6 % over the ceiling; release
  when the demand first falls below 1.20 A at 27.018192 s, flag off 27.021046 s
  (the ~1.9 ms round trip) — **hysteresis confirmed, engagement-only**. The
  `fw26_ceiling_engaged` / `_transient` band [1, 60] stands as written.
  ⚠️ **The one live engagement fired on a STALE filtered total** (EMA 2.32 A while
  the load had already fallen to 1.00 A one tick after the share step), and
  delivered `I_fc` 0.67 A = 46 % under the ceiling. That is intended
  reference-side behaviour, not a genuine FC overdraw. The clamp explains
  5.78e-08 g = **0.054 %** of the leg's whole-run h2 delta; ≥ 99.9 % is the bleed
  era. Nothing else on the registered
  set gets there: the next-highest commanded fuel-cell current is `ems-sdp`'s
  **1.1861 A**. Motor-free, like `share-staircase` and for the same reason:
  the acceptance criteria bound `I_fc` inside a 0.10 A window, and a drive
  transient would move `I_tot` and with it both the engagement boundary and the
  window. An auxiliary preload puts the two-source total at a constant 2.00 A.
  Phase A (t = 8..24, share 0.75) asks for 1.50 A of fuel-cell current and must
  get 1.25 A, with the remaining 0.75 A forced onto the battery. Phase B
  (t = 26..34, share 0.40) asks for 0.80 A, which releases the clamp: the
  same-run negative control.
- **Pass/fail:** fault-free — an `OC_FC` latch here does not merely fail a
  check, it falsifies the mechanism; survive to t = 30 in Run or Finish; the FC
  clamp bit set for at least 12 000 ticks of phase A and for **zero** ticks of
  phase B; `I_fc` inside **[1.20, 1.30] A** through phase A (the ceiling plus
  and minus `SHARE_GOV_CEIL_HYST_A`) and at or under 0.95 A through phase B;
  `I_batt` in [0.65, 0.85] A, which at a 2.00 A total is exactly
  `|I_tot - I_fc - I_batt| <= 0.10 A`; both bus switches high across both
  phases with **zero** rising edges; and the BT ceiling never binding.
- **Why useful:** the clamp is a reference-side bound, so a decoded run cannot
  distinguish "the governor held the fuel cell at 1.25 A" from "the load
  happened to stop there" out of the logged currents alone. The aux-byte bit is
  the evidence, and the phase-B control is what makes the phase-A reading mean
  something.
- **MEASURED, campaign E (2026-09-03), 20 of 20 checks.** The leg passed and is
  now the calibration source for the whole feature: engagement +3.32 ms after
  the commanded step (Pi-cadence-limited, not clamp-limited), clamp duty
  15 500 of 15 500 ticks, `I_fc` 1.2499 to 1.2502 A, `I_batt` 0.7505 to
  0.7508 A, balance closure at or under 0.0008 A, phase B 0 clamped ticks at
  `I_fc` 0.8003 A, and the BT ceiling never binding.
- **Two step pins were added after that campaign** (fix round, 2026-09-03),
  because every other check in the entry is inset past the step and the step is
  where the sweep leg latched: `ceiling_step_overshoot` bounds the peak `I_fc`
  in t = [8.000, 8.100] at 1.30 A (measured 1.2502 A, 0.016 % over the
  ceiling), and `ceiling_step_settling` bounds the interval from the clamp's own
  aux-bit rise to the first sample at or above 1.2450 A at 60 ms (measured
  35 ms). The settling is measured from the BIT, not from the command, so the
  figure is the clamp's and not the 3.3 to 17.7 ms command cadence.
- **⚠️ The pre-campaign bounds were WALKED.** They come from an offline walk
  through
  `tools/governor_model.py` at the plant's measured asymmetry and at zero: first
  engagement on the FIRST tick after the setpoint step - the governor enters
  phase A converged at r = 0.4944 from the timeline's own 0.50 pre-phase - clamp
  duty 1.0000 of phase A, `I_fc` pinned at 1.2500 A with NO overshoot, `I_batt` 0.7500 A, applied ratio
  0.6197, zero cut refusals and zero switch edges - every one of which campaign
  E reproduced. A miss is read against the ceiling's own
  `TODO(calibrate)` (design note section 8.7) rather than absorbed by widening a
  bound.

### fw26-clamp-sweep (84 s, any engine)

- **Tests:** the second half of the fw v26 validation pair, and the one that
  separates the two ways the clamp can release. Shaped like the firmware's own
  `'Y'` table — velocity setpoint segments against a commanded share sweep —
  scripted through the Pi command path as twelve 6 s regions. It crosses the
  clamp boundary on **both axes**: five regions step the two-source total
  between 1.20 A and 2.02 A at a fixed commanded share of 0.84, and two more
  step the commanded share between 0.84 and 0.40 or 0.20 at a fixed total. A
  release that happened only when the share fell could be a share-loop artefact;
  one that happened only when the load fell could be a load artefact. An
  auxiliary preload of 1.05 A puts the standstill total at 1.20 A, below the
  1.55 A reachability threshold; the motor carries it to 1.83 A and 2.02 A in
  the high regions.
- **Pass/fail:** fault-free — an `OC_FC` latch falsifies the mechanism; survive
  to t = 74 in Run or Finish; per region, the FC clamp bit set for at least 78 %
  of the settled window in each of the five clamping regions and for **zero**
  ticks in each of the seven others; `I_fc` inside **[1.20, 1.30] A** through
  every clamping region, the floor on every sample; the BT ceiling never
  binding; `BT_BUS_ENABLE` high across the whole table with **zero** `FC_BUS`
  rising edges; and two whole-table current bounds that cover the region
  transitions the per-region windows exclude — `I_batt` at or under **2.4 A**
  (walked worst case 1.6130 A, `LIMIT_I_BT_MAX` 3.0 A) and `I_fc + I_batt` at or
  under **3.6 A** (walked worst case 2.016 A). ⚠️ The settled window is inset
  **4.0 s** from each region start (`_FW26_SWEEP_SETTLE_S`; 2.5 s until
  WQ-069, 1.5 s before H3): regions 2 and 9 step from standstill to 3.0 m/s
  and rail the drive controller at its 12 A clamp for about 1.69 s, and under
  the fw v37–v39 drive law the droop words keep moving through the post-rail
  recovery (motor 3.92 A against 4.78 A settled, speed overshoot +5.5 %). On
  fw v39 Block A (`hil_report_20261130_223358`) the 2.5 s inset opened region 2
  at `mdac_bt` 5868 against the ≤ 5804 pin (76 ticks over) with the `mdac_fc`
  floor passed by 27 codes. Measured on that run, the last sample more than
  2 codes off a region's settled range is at t0 + 3.687 s (region 9; region 2
  3.683 s); 4.0 s clears it by 0.31 s, every region check passes, and region 2
  reads `mdac_fc` 5110–5111 (111 codes over the floor) and `mdac_bt`
  5625–5626 (178 codes under the pin). Each scored window is 2.0 s (2000 ticks,
  clamp-duty floor 1560); the ±10 % band and the pins are unchanged.
- **The droop-code pins, on the board.** Two arms, and only the second
  discriminates fw v25 from fw v26.
  - *Model fidelity, three standstill sub-threshold regions.* The droop codes
    of regions 1, 8 and 12 are pinned to the walk — `(mdac_fc, mdac_bt)` =
    (4917, 6468) in regions 1 and 8 and (5339, 5293) in region 12, at **±2 % of
    the 12-bit gain CODE** (the raw word carries `MDAC_CMD_LOAD_UPDATE` 0x1000,
    and a band applied to the word is diluted by that constant offset — a ±6 %
    word band was ±36 % on the code). Standstill regions only: their total is
    the aux load alone and carries none of the drive loop's uncertainty. ⚠️ This
    arm is **not** clamp evidence: at every sub-threshold region the fuel-cell
    bound `1.25/I_tot` exceeds `DROOP_R_MAX`, so the clamp is the identity by
    construction and the pin cannot fail from a clamp defect however it is
    tuned. What it asserts is that the board's droop chain tracks the model.
  - *The fw v25/v26 discriminator, one clamped region.* Region 2's pair is
    (5088, 5679) with the clamp present and (4824, 7837) without it — codes 992
    against 728 on FC and 1583 against 3741 on BT. That pin, at ±10 % of the
    code because the region is driven, is the only `mdac` observable the clamp
    actually moves, and it is asserted to refuse the clamp-absent value.
- **Why useful:** `fw26-clamp-cruise` shows the clamp holding one operating
  point. This one shows it engaging and releasing repeatedly, from both
  directions, and shows that it does nothing at all where it should do nothing.
- **⚠️ THE BRIDGING SUB-REGION (campaign E, 2026-09-03).** The first campaign
  that ran this leg latched `FAULT_OC_FC` at t = 38.029 s with `I_fc` 1.4890 A.
  The board was correct and the stimulus was wrong: the region 5 to 6 boundary
  stepped the velocity setpoint 2.5 to 3.0 m/s AND the commanded share 0.40 to
  0.84 in one Pi packet, so the drive controller railed at its 12 A clamp
  (`I_tot` 1.8418 to 2.9895 A) while the share loop was slewing its reference
  upward, and the governor's 20 ms load EMA under-read the total by 25.6 %
  against the clamp's 12 % design headroom. Region 10 to 11 is the same defect.
  Every boundary that would move both axes upward now carries an **unscored
  1.5 s bridging sub-region**: the velocity axis steps first, at the previous
  region's commanded share, and the share axis steps once the drive
  controller's own current rail has cleared (0.27 s and 1.08 s at the two
  boundaries, at the measured 1.85 m/s² rail acceleration). The bridge ends
  2.5 s before the 4.0 s settle inset opens the first scored sample (1.0 s
  before the 2.5 s inset this was written against), and
  `run_hil_suite.py` asserts that relation at import. The hazard statement is
  `docs/fw26_current_ceiling_governor.md` section 8.6.
- **⚠️ Ten of the entry's checks PASSED on that run and every one is
  non-evidence.** After the State-99 latch the aux byte and the MDAC mirrors
  freeze, so the region 6, 9 and 11 clamp checks passed on a frozen bit and the
  `I_fc` ceilings passed at 0.0000 A on a dark bus. Regions 1 to 5 and the
  pre-latch aggregates are the only real readings: `I_batt` peak 2.0863 A
  against the 2.4 A bound and `I_fc + I_batt` peak 3.3480 A against 3.6 A.
- **⚠️ Regions 6 to 12 are still WALKED, and one input is a prediction.** The
  region totals are the host demand model's, while in a HIL run the board's own
  drive loop sets the VESC current and therefore the total. Campaign E measured
  the settled totals of regions 1 to 5 within 1.5 % of the model, so the
  prediction is good where it has been checked. The margins absorb the rest:
  sub-threshold regions clear the clamp boundary by 0.20 A to 0.29 A of
  fuel-cell demand, clamping regions exceed it by 0.29 A to 0.45 A. The first
  campaign that runs the BRIDGED table to completion re-derives regions 6 to 12.
- **The boundary reconstruction.** `tools/probes/probe_fw26_clamp_walk.py`
  walks the table with the governor's load EMA and reference slew
  AND with a drive-rail model of the total, fitted to campaign E's three
  measured boundaries. It is the only walk that can see a boundary at all: the
  bridged table's worst reconstructed `I_fc` is 1.3114 A at region 4 (a pure
  upward load step, measured 1.2954 A on the board), against 1.7120 A at region
  6 with the bridge removed.
- **⚠️ `OC_FC` in an FC-charge window is design intent, not a target of this
  feature.** That regime is single-source — `assertFcChargeEnable()` holds
  `BT_BUS_ENABLE` low, so `I_fc` equals `I_tot` and there is no second channel
  to move load onto — the clamp is structurally inert there, and the EMS reads
  the latch as feedback about a charge window it should not have opened
  (`charge-cruise`, operator ruling (b) of 2026-08-30). Neither clamp scenario
  opens a charge window.

## 8. Hi-fi bring-up and RT1987 scenarios

### bringup (8 s, hifi only)

- **Tests:** the firmware's staged bring-up (P0–P3) from dark against the real
  RT1987 t_D(ON) and soft-start delays.
- **Pass/fail:** fault-free, plus `survive_to`: un-latched and in Idle or Run at
  t = 4.0 (~6× the measured 0.62 s completion, clear of the grace bound). The
  positive assertion exists because "no fault" is also satisfied by a board that
  never left State 0.
- **Why useful:** the canonical sequencing check — every other run depends on this
  path, and its per-phase peak currents are exact-to-four-decimals repeatable
  cross-campaign, making it a sensitive drift detector.

### scp-inrush (6 s, hifi only, `vesc_cap_f` 0.9 mF)

- **Tests:** RT1987 soft-start foldback and SCP: MOT_PWR ramps up unloaded during
  P3, a 6.5 A pulse lands mid-soft-start once V-MOT crosses 1.2 V, the foldback
  binds and cuts inside that same 1 kHz tick (deterministically ahead of any
  firmware reaction), the 64 ms retry completes to ON, and a 5.0 A run load then
  latches OC_FC.
- **Pass/fail:** judged on the events sidecar, not fault flags: exactly one
  `scp_cut` on MOT_PWR with `i_cut` in [6.15, 6.55] A (live board: 6.3797373 A,
  bit-identical across three runs) and no ring above the 20 V abs-max (the Death-5
  signature must not appear). `FAULT_OC_FC` and `FAULT_MOT_HOTPLUG` are allowed —
  both are correct outcomes of the designed sequence — and no `not_before_s` /
  `survive_to` is legal because the whole stimulus completes inside the grace
  window.
- **Why useful:** the only coverage of the RT1987 foldback/SCP state machine and
  its retry cadence. The 2026-08-31 three-phase redesign made the outcome
  deterministic, retiring the two-outcome race check that had been scoring a coin
  flip.

## 9. Operator-gated scenario

### drive (30 s, any engine, `operator_required`)

- **Tests:** plant only — the operator drives the firmware by hand over USB
  (`V`, `D`, `Y`) against injected sensors.
- **Pass/fail:** rendered SKIPPED unless `--with-operator` is given. Unattended it
  commands nothing (the board idles and the drive loop is never stepped), and
  scoring that as a PASS would advertise coverage the run does not have.
- **Why useful:** it gives an operator a scored, logged harness for ad-hoc
  hand-driven experiments inside a campaign; unattended drive-loop coverage belongs
  to `ems-drive-cycle`.

## 10. Scenarios outside this document's scope

The suite's replay half (27 curated BLG replays, including the synthetic SY0001
entry) is documented in `docs/HIL_REPLAY_LOGS.md` and is deliberately not duplicated
here. The replay half is deprecated (D-144 Replay Suite Deprecated, 2026-11-30):
`--plan fw39` does not run it.

## 11. Look-ahead scenario keys (WQ-060)

Two optional scenario keys select the command packet of a leg. WQ-060 HIL Look-Ahead Frame Send added the keys and the mechanism; WQ-061 Fw39 HIL Suite Readiness sets them on the fw v39 legs (section 12).

- `pi_lookahead` (bool): the emulated Pi sends the 33-byte look-ahead command packet (command protocol 2) instead of the 22-byte packet. Absent means off. `--lookahead on|off` on `hil_plant_sim.py` or `run_hil_suite.py` overrides it.
- `pi_lookahead_faults` (dict): fault hooks of the look-ahead stream, with the keys `fallback_from_s`, `fallback_until_s`, `drop_every`, `late_every` and `late_ms`. The key needs `pi_lookahead`. Any `--la-*` flag replaces it as a whole.

`docs/HIL_USER_MANUAL.md` Section 8 gives the frame-index rule, the future-setpoint rule and the fault semantics. The CSV meta sidecar records the mode in `config.pi_lookahead` on every run.

## 12. The fw v39 legs (WQ-061 Fw39 HIL Suite Readiness)

This section documents the legs and checks that WQ-061 adds for the fw v39 campaign (WQ-062 Fw39 HIL Campaign). The plan selector `--plan fw39` runs them (`docs/HIL_USER_MANUAL.md` section 5); the leg classification is in `docs/hil_campaign_plan_fw39.md` section 7.

### 12.1 Feedforward off and on

fw v39 runs the FFL-18 look-ahead feedforward only for a Pi stream that has sent a valid 33-byte packet (`driveFfPathSelected()`); a 22-byte-only stream runs the fw v38 feedback law. Each drive leg therefore runs twice:

| Feedforward off (22-byte) | Feedforward on (33-byte, `pi_lookahead` True) |
|---|---|
| `drive-ripple-meas` | `drive-ripple-meas-ff` |
| `drive-ripple-force` | `drive-ripple-force-ff` |
| `ems-drive-cycle` | `ems-drive-cycle-ff` |

Each `-ff` twin is a copy of its parent with the same profile object and one added key, `pi_lookahead`. The stimuli are those of fw v37 and of the bench (thesis writing requirement W4): the 0 to 2 m/s step, the four 10 s holds and the 58 s cycle are unchanged.

### 12.2 Drive-ripple predictions and step bands for fw v39

The ripple predictions come from the generated `teensy_controller/drive_controller_coeffs.h` (fw v39, sha256 prefix `bd68a3b258b34410`) through `tools/drive_ripple.py`, as on fw v37. Table 12-1 gives the predicted motor-current 1x amplitude.

Table 12-1. Predicted `current` 1x amplitude, fw v39 law, rig road load.

| Hold [m/s] | `drive-ripple-meas` (0.020 m/s) [A] | `drive-ripple-force` (1.0 N) [A] |
|---|---|---|
| 1.0 | 0.6543 | 0.7024 |
| 1.5 | 0.6371 | 0.4560 |
| 2.2 | 0.5991 | 0.2923 |
| 2.7 | 0.5663 | 0.2252 |

The predictions are the same with the feedforward on. The feedforward current reads the reference only (`driveFeedforwardCurrent()`), and at a constant hold the delayed reference is constant, so a ripple on the measured speed or in the plant force passes through the same C S and T as on the feedback path. The scored tolerance stays `PREDICTION_TOL_FRAC` 0.15.

The 0 to 2 m/s step is scored since WQ-061 (`ripple_step_settle`, `ripple_step_overshoot`). `drive_ripple.predict_step()` simulates the step through `simulate_profile()`, which is `simulate_hold()`'s plant and pipeline with an optional port of the FFL-18 shaper (`Ffl18Shaper`: the frame buffer and frame rules, the phase clock, the B-spline, the tick rate limit, the model-inverse feedforward and the feedback against the reference delayed by Td_est(v)). The prediction is computed per run from the repo header and the stimulus in the run sidecar. Table 12-2 gives the values at the nominal pipeline.

Table 12-2. Predicted 2 % settle and overshoot of the 0 to 2 m/s step.

| Path | Hook | Settle [s] | Overshoot [%] |
|---|---|---|---|
| Feedback (22-byte) | meas | 1.820 | 8.67 |
| Feedback (22-byte) | force | 1.835 | 9.09 |
| FFL-18 (33-byte) | meas | 1.225 | 1.67 |
| FFL-18 (33-byte) | force | 1.235 | 1.57 |

The bands are the prediction +/- 0.15 s (`STEP_SETTLE_TOL_S`) and +/- 1.0 percentage point (`STEP_OVERSHOOT_TOL_PP`). Calibration: the same simulation on the fw v37 header (`db59fb7`) at the fw v37 plant mass (3.5 kg) gives 1.810 s / 8.81 % (meas) and 1.825 s / 9.21 % (force), against the fw v37 HIL measurement of 1.82 s and 8.59 % / 9.18 % (`hil_report_20261104_125053`). The settle agrees to 0.01 s and the overshoot to 0.22 percentage point; the bands are 15 and 4.5 times these errors. The FFL-18 band has no board calibration yet and is marked PROVISIONAL in the check detail.

### 12.3 exact-tick (26 s, any engine, EMS `hold-5050`, feedforward on)

The leg holds 1.5 m/s from 5 s to 20 s with the drive-ripple-meas measurement ripple (0.020 m/s, 1x), so the drive output changes at every drive tick. `fw39_drive_tick` counts the changes of `current` over the State-2 rows of 8 to 20 s and scores the mean period against 2000 us +/- 2 % (WQ-050 Exact Drive Tick). A host stall that merges two ticks into one CSV row hides a change, so the reading can only be long. A row at the 12 A rail refuses the check. On the model the leg gives 6000 changes in 12 s (2000 us). This is a HIL proxy; the firmware's own WQ-055 loop-timing fields are the scored source once a HIL-visible channel carries them (`fw39_drive_tick_wq055`, PENDING on WQ-005 BLG Version 10 or WQ-011 Telemetry Protocol V5).

### 12.4 lookahead-fallback (28 s, any engine, EMS `hold-5050`, feedforward on)

The leg ramps 0 to 1.5 m/s from 3 to 6 s and holds 1.5 m/s to 22 s, with the WQ-060 fault hooks for the whole run: every 10th frame dropped, every 5th frame 8 ms late, and 22-byte packets from 12 to 16 s. The 22-byte window lies inside the hold, because a 22-byte stream on a ramp gives 50 Hz a_ref pulses (WQ-008 FINDING A). Three `fw39` no-step checks score the largest row-to-row change of `current`:

| Check | Window [s] | Bound [A] | Model value [A] |
|---|---|---|---|
| `la_fallback_enter_no_step` | 11.5 to 12.5 | 0.10 | 0.0000 |
| `la_fallback_exit_no_step` | 15.5 to 16.5 | 0.10 | 0.0000 |
| `la_faulted_ramp_smooth` | 3.5 to 6.0 | 0.50 | 0.031 |

The model values come from `simulate_profile()` with this leg's faults at the pipeline delays d = (0,0) to (2,2). The ramp window starts at 3.5 s (0.25 m/s), past the Coulomb sign ramp of the feedforward (`DRIVE_FF_V_EPS` 0.1 m/s). The late frames are every 5th, not every 7th, so that a drop is never followed by a late frame: a dropped frame followed by a late one leaves a 48 ms gap, longer than the 40 ms that the two look-ahead frames cover, and the model then gives a 2.36 A dip (the reference holds at `DRIVE_FF_X_HOLD` for a few ticks). `fw39_lookahead_rate` checks that every frame is accounted for (33-byte + 22-byte + dropped = frames).

### 12.5 share-step (24.4 s, any engine, `pi_timeline`, feedforward on)

A timeline ramps the speed 0 to 2.7 m/s from 3.0 to 8.4 s (one entry per 20 ms, 0.5 m/s^2) and holds it to 18.4 s; the share setpoint steps 0.5 to 0.7 at 13.4 s, 5 s into the 10 s hold (thesis writing reply, plan section 4.5). The checks: the commanded share before and after the step, an `I_fc` rise of at least 0.08 A across 12.4 to 15.4 s (half the stated-arithmetic rise of 0.17 A at a ~0.85 A bus load; PROVISIONAL), and `v_actual` >= 2.6 m/s after the step.

### 12.6 purge-dip (16 s, any engine, EMS `hold-5050`, feedforward on)

The leg cruises at 1.2 m/s in hybrid Run and holds the SENSED V_fc at 1.0 V for 200 ms at 10.0 s (`Plant.v_fc_sense_override`; the CSV and the injection frame carry it, the source and the node do not). This isolates the fw v30 UV_FC detector (`LIMIT_V_FC_MIN` 4.5 V, `UV_FC_DWELL_LATCH_MS` 1000 ms). The checks: the stimulus was applied, the rail was armed before the dip (V_fc >= 7.0 V), the transient `FAULT_UV_FC` bit covered 180 to 220 ticks of the dip window (the dwell read), the bit cleared after the dip, and no latch (`allow_only` = UV_FC, without the ERROR bit; the run stays in State 2). The physical purge (source collapse, share-loop cut) is WQ-045 HIL Purge Scenarios' subject.

### 12.7 The `fw39` expectation key

An entry-level key, like `drive_ripple`: `scan_fw39()` reads the CSV and the run sidecar, and `judge_fw39()` scores the output. Its parts are `drive_tick`, `lookahead_rate` (host send rate 50 Hz +/- 1 %, from `results.pi_lookahead_counts`; every frame 33-byte on a leg without faults), `no_step`, and `pending`. A pending check renders as a PASS whose detail starts "PENDING" and names the missing input. Three are pending: `fw39_drive_tick_wq055` (WQ-055 fields), `fw39_ff_phase_error` (thesis D-623, `driveFf_phErr` within +/- 0.5 frame at every new frame) and `fw39_lookahead_rx_rate` (the board-side receive count). All three need fields that only WQ-005 BLG Version 10 (SD card) or WQ-011 Telemetry Protocol V5 carry; the 18-byte observation frame carries none of them.

### 12.8 The pending checks have no BLG route (WQ-065 Fw39 Pending Check Wiring)

The three PENDING records of Section 12.7 (`fw39_drive_tick_wq055`, `fw39_ff_phase_error`, `fw39_lookahead_rx_rate`) cannot be scored from a BLG v10 log on the committed fw v39 firmware. The BLG v10 records carry the required fields (`drive_tick_last_us`, `drive_tick_seq`, `ff_ph_err`, `ff_la_frame`, `ff_la_micros`). However, the firmware never samples a record during a Run leg, for the following reasons:

- `logSampleTick()` has one call site, inside `doState98()`; `loop()` calls only `logDrainTick()`, and `doState1()` and `doState2()` do not sample.
- A manual log (`K 1`) is reachable only from State 98, and the State-98 exit (`Q`) requests the close with `LOG_CLOSE_Q`.
- The FFL-18 path requires `mainState != 98` (`driveFfPathSelected()`), so a State-98 `D` or `Y` log runs the fw v38 law and holds no D-623 phase error.
- `run_hil_suite.py` has no path that fetches a file from the SD card of the HIL Teensy.

The three records therefore stay PENDING, and each `needs` text now carries the finding. The scored route needs a firmware or HIL-frame change: either an extension of the observation frame with the drive-tick mean, the phase-error extremum at new frames and the look-ahead receive count, or a State-2 log path under `HIL_SIM` together with a card fetch. That change is outside the scope of WQ-065 and is carried by its own queue item. Three tests in `tools/test_hil_fw39.py` pin the firmware facts above, so a firmware change that opens a State-2 log path fails them and directs the reader to these records.

### 12.9 ems-ftp75-smooth and ems-ftp75-smooth-ff (343 s, any engine, EMS `hold-5050`; WQ-067 Fw39 FTP-75 Drive Leg)

These two legs run the smoothed 50 Hz FTP-75 bench cycle of the thesis (FF handoff section 7.3.1; D-518 Recommended Corner Smoothing, D-587 Smoothed Reconciled Cycle). `ems-ftp75-smooth` sends 22-byte packets (feedforward off, the fw v38 law). `ems-ftp75-smooth-ff` sets `pi_lookahead`, so the commander sends the 33-byte look-ahead frame and fw v39 runs FFL-18. The two legs differ in no other key, and both use the same profile object.

**Profile.** The file `references/drive_cycles/FTP75_smoothed_50Hz_3.5mps.csv` (`time_s,v_mps`, 16651 rows at 0.02 s) is the EPA FTP-75 trace for raw t = 0 to 333 s, scaled to a 3.5 m/s peak (56.7 mph), interpolated linearly at 50 Hz, and averaged with a centred 1 s moving average. The thesis produces it with `drive_cycle_profile(drive_feedforward_study_params(), 0.02, "ma_centered")`. The generator `tools/gen_ftp75_smooth_profile.py` is a stdlib port of that method and reads the committed `ftpcol.txt` after a sha256 check. Source commit: thesis repository `7e55521a54555ff825d1eb0e7ece6a33538b18e8` (2026-11-30, read-only; `modeling/docs/FF_RIPPLE_FIRMWARE_HANDOFF.md` section 7.3.1, `modeling/src/powertrain/bench_study/drive_cycle_profile.m`).

Step 3 of section 7.3.1 requires an end time of 333 s and a largest difference of at most 0.026 m/s to `UDDS_trimmed_3.5mps.csv`. The generator measures 0.025463 m/s and fails when either bound is exceeded. Regenerate the file with `.venv_hil/Scripts/python.exe tools/gen_ftp75_smooth_profile.py --force`; `--check` compares the committed bytes with the generated bytes. `hil_plant_sim.py` pins the file sha256 (`FTP75S_CSV_SHA256`) and refuses to import a different file.

**Time base.** The scenario profile starts at 5.0 s, as `ems-ftp75-*` do (Run entry at 3.0 s, cycle starts at rest). The peak 3.5 m/s occurs at 245.0 s. The profile ends at 338.0 s with 0.0108 m/s: the centred average holds the last trace value past 333 s, so the final half-second ramp does not reach 0. This value is below `V_SP_ZERO_THRESH` (0.07 m/s) and the zero cutoff applies. The EMS hands back MODE_SAFE at 339.0 s (`ems_run_exit_s`), and the run ends at 343.0 s.

**Interpolation.** The 16651 points are an `IndexedProfile` (a list that carries its time axis), so `piecewise()` bisects instead of scanning. The result equals the linear scan for every time, including the interval ends. A plain list keeps the scan, so every other leg is unchanged.

**Suite.** Both legs are in `FTP75_SCENARIOS` (opt-in `--with-ftp75`, about 5.7 min each) and classified fw39. Their `FAULT_EXPECTATIONS` entries are provisional (first registration, no board run): no fault latches, the run is in Run until 335 s, and the commanded speed reaches at least 3.325 m/s (0.95 of the peak) from 240 to 250 s. The FF leg adds the `fw39` `lookahead_rate` check (section 12.7) and the two pending checks of the other FF legs.

**Offline run.** The host plant with a fake clock and a capturing socket (no board) completed 343 s of both legs at 1000 ticks/s. `ems-ftp75-smooth` sent 16841 22-byte packets. `ems-ftp75-smooth-ff` sent 17150 33-byte frames (50 Hz) and no 22-byte packet. The commanded speed followed the profile to within 0.0002 m/s (the 1 ms timestamp quantisation), and the look-ahead setpoints equalled the profile at +20 ms and +40 ms. The peak was 3.5000 m/s at t = 245.5 s. A closed-loop reading of the board response needs the board and belongs to WQ-062 Fw39 HIL Campaign.

### 12.10 The 65-byte frame scores the pending checks; sd-log-ab-meas-ff (WQ-068 Feedforward Measurement Logging)

WQ-068 adds a 47-byte tail to the HIL observation frame (65 bytes; bytes 0 to 16 unchanged; `docs/HIL_MODE.md`) and a Run log that samples through Idle, Run and Finish. `hil_plant_sim.py` writes the tail fields as the last CSV columns (`board_us` to `rlog_tag`, blank on a board that sends the 18-byte frame). `scan_fw39()` reads them in `_scan_obs_tail()`, and `judge_fw39()` scores each record of Section 12.7 when the tail is present:

| Check | Scored from the frame | Bound |
|---|---|---|
| `fw39_drive_tick_wq055` | the drive-tick mean on the board clock (sum of `board_us` steps over the sum of `drive_tick_seq` steps) and the mean of `drive_tick_last_us` at the frames whose seq moved, in the leg's `drive_tick` window | both within 2000 us +/- 2 %, at least 1000 ticks |
| `fw39_ff_phase_error` | `ff_ph_err` at each new FFL-18 frame (`ff_frame` changes with `ff_bits` bit0 set), and the largest `ff_x_read` | every value within +/- 0.5 frame (thesis D-623), at least 50 new frames, read position below `DRIVE_FF_X_HOLD`; PROVISIONAL |
| `fw39_lookahead_rx_rate` | the board's accepted 33-byte count over the run, and its State-2 rate on the board clock | count within 3 + 0.2 % of the host's `sent_33`; rate within 50 Hz +/- 1 % (not on a faulted leg) |

On a board that sends the 18-byte frame the three records stay PENDING, as before. Frame-to-frame gaps over 50 ms are excluded from the loop and drive means and counted.

`sd-log-ab-meas-ff` (67 s, any engine, EMS `hold-5050`, feedforward on, `sd_log` True) is `drive-ripple-meas-ff` with the board's HIL Run log on. The pair has fixed roles (`hil_plant_sim.SD_LOG_ROLES`) that `--sd-log on|off` does not override, and the A/B check requires at least 99 % of the logging leg's scored frames with the log active and none on the partner (review fixes, WQ-068). `fw39_lookahead_rx_rate` compares the board and host 33-byte counts over the scored State-2 span (CSV column `host_la_sent_33`). It carries the partner's ripple expectation, the `fw39` records above, and two `sd_log_ab` checks: `sd_log_opened` (the sidecar names the `HLnnnn.BLG`) and `sd_log_ab_loop_timing` (the State-2 loop mean, loop maximum and drive-tick mean with and without logging, after the first second of Run; scored on the logging-on drive tick, 2000 us +/- 2 %, the loop difference reported). The name does not start with `drive-ripple-`, so `DRIVE_RIPPLE_SCENARIOS` and the `drive-ripple-*` selections keep their four legs. It is classified fw39 and runs in `--plan fw39`.

The WQ-065 finding of Section 12.8 described the firmware before WQ-068. `logSampleTick()` now has a second call, in `runLogTick()` from `loop()` outside State 98, and the BLG route exists as well: an `HLnnnn.BLG` of a Run leg contains FFL-18 Run data. The suite still has no card fetch; the card is pulled by hand (`docs/HIL_USER_MANUAL.md` section 9).

**Offline run.** The host plant with a fake clock and a scripted fake board (65-byte frames; Idle at 0.6 s, Run from the commander's mode byte, the firmware's Run-log flag rules) completed `drive-ripple-meas-ff` and `sd-log-ab-meas-ff` (67 s each). The logged leg sent 6 arm frames (0.0 to 0.5 s, the board in State 0), saw the log active at 0.6 s, and sent one close frame 0.5 s after Run exit (64.5 s); both legs sent 3350 33-byte packets and no control frame was sent on the unlogged leg. The scored checks pass on the fake board's synthetic values; a board measurement belongs to WQ-062 Fw39 HIL Campaign.


### 12.11 Look-ahead grid sampling and the phase-error scope (WQ-070 Look-Ahead Grid Sampling)

The look-ahead frames of every FF-on leg are sampled at their 20 ms grid time (`docs/HIL_USER_MANUAL.md` section 8, the WQ-070 block). Successive frames of a ramp now differ by the profile's grid difference, so FFL-18 sees no host-jitter pulses. The legs `lookahead-fallback`, `exact-tick`, `purge-dip`, `share-step`, `ems-drive-cycle-ff`, `drive-ripple-meas-ff`, `drive-ripple-force-ff`, `sd-log-ab-meas-ff` and `ems-ftp75-smooth-ff` send changed 33-byte streams. A Block A reading of `la_faulted_ramp_smooth` before WQ-070 is not comparable with one after it.

`fw39_ff_phase_error` is scored only while the board is on the 33-byte path. `_fw39_phase_scope()` reads the run's `config.pi_lookahead_faults` from the sidecar:

- A frame whose CSV row lies inside a declared 22-byte fallback window [from, until) is not scored. In that window a dropped 22-byte packet is invisible to the board, so the next one counts as d = 1 with a phase error of about -1 frame.
- The read-position criterion (`ff_x_read` below `DRIVE_FF_X_HOLD`) skips the rows that precede a d >= 2 arrival. A dropped frame leaves a 40 ms gap, and the reference runs toward the hold by design.
- A leg that delays frames on purpose (`late_every` with `late_ms`) gets the bound late_ms / 20 + 0.1 frame, never below the 0.5 frame of thesis D-623. On `lookahead-fallback` (8 ms) the bound is 0.5 frame. Every other leg keeps 0.5 frame.

The detail line names the excluded windows, the number of excluded frames and the number of skipped read positions. `la_faulted_ramp_smooth` keeps its 0.50 A bound.

**Re-scored Block A (`hil_report_20261130_223358`, read-only).** `lookahead-fallback` `fw39_ff_phase_error` PASS: 668 new frames, max |ff_ph_err| 0.4673 frame, max read position 1.8807 (180 frames in the 12.0 to 16.0 s window and 3054 read positions before a d >= 2 arrival not scored). Before WQ-070 the check failed at 1.0975 frame with 180 violations, all in the window. `exact-tick` PASS (0.0616 frame) and `share-step` PASS (0.0936 frame). `la_faulted_ramp_smooth` is a property of the stimulus and stays 1.1099 A on the old CSV; it needs a new board run.

**`ff_path_clean`.** Every leg whose Pi stream is 22-byte only (sidecar `config.pi_lookahead` False, not a `--pi-live` run) gets the precondition check `ff_path_clean` (`scan_ff_path_clean()`, `ff_path_clean_check()`). It FAILs when any State-2 frame of a 65-byte board shows `ff_bits` bit0 (the FFL-18 path), and its detail names the count and the first time. On an 18-byte board the check is absent. Reason: the fw v39 look-ahead latch (`driveFfLa_seen`, `driveFfLa_laSeen`) survives `hilWarmReset()`, so a 22-byte leg run after a look-ahead leg on the same boot runs FFL-18 with the hold rule (`ff_bits` 31 instead of 22). The firmware fix is a separate item. Read-only re-score: every completed 22-byte leg of `hil_report_20261130_225210` FAILs (bit0 on every State-2 frame from about 3.00 s), and `charge-regen` of `hil_report_20261130_223358` PASSes (0 of 38692 State-2 frames).

### 12.12 lookahead-fallback-ramp (20 s, any engine, EMS `hold-5050`, feedforward on; WQ-083 Lookahead Fallback Ramp Leg)

This leg tests the WQ-073 fall-back clear (D-146 Look-Ahead Fallback Latch) and the a_ref hold (D-149 Fallback A_ref Hold) on a ramp. In `lookahead-fallback` (section 12.4) the 22-byte window lies inside a constant hold, where a_ref is 0 with or without WQ-073. Table 12.12 gives the stimulus; the constants are `LA_FALLBACK_RAMP_SPAN`, `LA_FALLBACK_RAMP_V`, `LA_FALLBACK_RAMP_WINDOW`, `LA_FALLBACK_RAMP_ZERO_T` and `LA_FALLBACK_RAMP_EXIT_T` in `tools/hil_plant_sim.py`.

**Table 12.12.** The `lookahead-fallback-ramp` stimulus.

| Time (s) | Event |
|---|---|
| 0.0 to 3.0 | Standstill; SAFE to HYBRID at 3.0 s (`hold-5050`) |
| 3.0 to 7.0 | Ramp 0 to 2.0 m/s at 0.5 m/s^2 |
| 5.0 to 9.0 | 22-byte packets for every frame due in the window (200 frames); the window starts at 1.0 m/s |
| 7.0 to 14.0 | Hold at 2.0 m/s; 33-byte frames again from 9.0 s |
| 14.0 | Setpoint 0: the zero cutoff ends the a_ref hold |
| 17.0 | `ems_run_exit_s` (MODE_SAFE); the run ends at 20.0 s |

The leg has no drop or late-frame faults. The expectation is clean (`allow_only` 0) and survives in State 2 to 13.5 s. The `fw39` key carries the faulted `lookahead_rate` check, the pending phase-error and receive-rate records, and two new parts:

- `la_fallback_bits` (`scan_la_fallback_bits()`, `judge_la_fallback_bits()`) gives three checks on the distinct State-2 frames. `la_fallback_latch_clears`: `ff_bits` bit3 (`driveFfLa_laSeen`) is set on the last frame before 5.0 s and clears no later than 5.08 s (3 frames plus one frame of host phase; the third 22-byte packet is due at 5.04 s; a design value, board-unmeasured). `la_fallback_latch_stays_clear`: bit3 stays clear on every frame from the clear to 9.0 s. `la_fallback_ffl18_kept`: bit0 (FFL-18 in use) is set on every frame from 5.0 s to the zero cutoff at 14.0 s. The detail of the first check lists the State-2 `ff_bits` transitions and, as a report value, the largest row-to-row `current` change of the two pre-clear frames. Without the WQ-068 frame tail the three checks FAIL as NOT MEASURED. `la_fallback_ffl18_kept` also passes on a pre-WQ-073 board, which keeps FFL-18 in use through the window. The checks that separate a WQ-073 board from a pre-WQ-073 one are `la_fallback_latch_clears`, `la_fallback_latch_stays_clear`, `la_fallback_ramp_no_step` and the offline `aref-hold` score.
- `no_step` `la_fallback_ramp_no_step` scores the largest row-to-row `current` change from 5.10 s to 9.5 s against 0.25 A (PROVISIONAL, carried by the new per-spec `provisional_note`). The span starts 100 ms after the window start, because the first two 22-byte frames still take the hold-rule pulse (`docs/drive_ff_prototype.md` section 12.1).

**Bound.** `drive_ripple.simulate_profile()` now models WQ-073 when it is called with `la_fallback_clear=3` (the default None keeps the pre-WQ-073 firmware). On this leg's frame stream the model gives the clear at 5.041 s, a_ref exactly 0 from the clear to the cutoff, and a largest change of 0.037 to 0.039 A in the scored span for every pipeline delay d_in, d_out in 0 to 2. The bound is 6.4 times the model. The pre-WQ-073 model gives 11.22 A in the same span: the FINDING A pulse (a_ref about a_max, M_EFF x 2.0 / K_F about 9.4 A, the command at the 12 A rail). The two pre-clear frames move the command by 8.60 to 8.62 A in both models.

**Card-log a_ref.** The observation frame carries no a_ref. With `--sd-log on`, `python tools/hil_sd_log.py aref-hold <report dir> lookahead-fallback-ramp --card <card dir>` decodes the leg's HLnnnn.BLG and scores `ff_a_ref` == 0 on every record from the first drive tick after the bit3 clear to the zero cutoff (`score_aref_hold()`). It refuses a span under 100 records, a span where `v_sp` moves by less than 0.1 m/s, and a log that does not reach the cutoff.

Run alone: `python tools/run_hil_suite.py --plan fw39 --only lookahead-fallback-ramp` (add `--sd-log on` for the card-log score).
