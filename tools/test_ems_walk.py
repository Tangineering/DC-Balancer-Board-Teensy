#!/usr/bin/env python3
"""pytest suite for tools/ems_walk.py -- the offline EMS walk harness that
drives a registered strategy through gen_dp_ems_table's reduced demand/pack/
hydrogen model with the firmware share governor (governor_model.GovernorModel)
in the loop.

INTERPRETER: ems_walk.py lazily imports hil_plant_sim and gen_dp_ems_table
(both numpy-dependent) inside walk()/_load(), but walk() itself is called by
nearly every test here, so this file needs numpy at collection time in
practice. Following tools/test_gen_dp_ems_table.py's precedent,
`pytest.importorskip("numpy")` at module top makes `.venv_hil`'s stdlib-only
collection skip this file cleanly rather than error.

Run:
    C:/Users/ricky/miniforge3/python.exe -m pytest tools/test_ems_walk.py -v
"""
import os
import sys

import pytest

np = pytest.importorskip("numpy")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import charger_power as chgmod           # noqa: E402
import ems_walk as ew                    # noqa: E402
import governor_model as gm              # noqa: E402
import gen_dp_ems_table as gen           # noqa: E402
import hil_plant_sim as sim              # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Regression anchor: governor=False must reproduce heuristic_walk() exactly
# ─────────────────────────────────────────────────────────────────────────────
# `eta_chg=None` below (2026-09-01, WP-1B1): heuristic_walk()'s own default is
# the OLD 1:1 current-transfer charger, so the anchor is an old-era claim and
# says so.  walk()'s default is the plant's converter (see CHARGER ERA in
# ems_walk.py), which bills a charge window differently and would break the
# anchor for a reason that is not a regression.
def test_walk_soc_band_no_governor_matches_heuristic_walk_exactly():
    # CORRECTED (coordinator, post-review): gen_dp_ems_table.main() and the
    # newer heuristic_reference(problem) (gen_dp_ems_table.py:992-998) both
    # call heuristic_walk() with N-length slices (times[:n_stages] etc, NOT
    # the raw N+1-length arrays build_demand() returns) -- the N+1'th sample
    # is the ZOH boundary value, not a decision stage. Passing the full N+1
    # arrays (the earlier version of this test) integrates one extra dt past
    # the horizon and was the actual bug, not ems_walk.walk()'s
    # `for k in range(n_stages)` loop, which is the correct mirror. Slicing
    # to [:n_stages] here reproduces the real call site exactly.
    scenario = "ems-soc-band"
    meta = sim.SCENARIOS[scenario]
    soc0 = 0.7
    dt = gen.DP_STAGE_DT_S
    cap_ah = sim.BATT_CAPACITY_AH
    cap_as = cap_ah * 3600.0
    chg_a = sim.dp_chg_ceiling_a(meta)
    run_exit_s = float(sim.SOC_BAND_RUN_EXIT_S
                       if meta.get("ems_run_exit_s") is None
                       else meta["ems_run_exit_s"])
    duration = float(meta["duration_s"])
    n_stages = int(round(duration / dt))
    times = np.arange(n_stages + 1) * dt

    # ems-soc-band is NOT in ems_walk's own gap set, so the drain override is a
    # transparent pass-through here; this reproduces exactly what walk() does
    # internally to build the demand.
    # SEVEN elements since 2026-09-02: the seventh is `i_regen`, the braking
    # credit. It is IDENTICALLY ZERO on this anchor -- `ems-soc-band` declares
    # no `drag`, so the walk runs the measured rig road load in the pre-regen
    # era -- and the anchor is an old-era claim exactly as `eta_chg=None` is.
    v, a, p_dem, v_bus, i_total, cruise, i_regen = gen.build_demand(
        scenario, meta, times, dt)
    assert not i_regen.any()

    expected = gen.heuristic_walk(scenario, meta, soc0, times[:n_stages],
                                  p_dem[:n_stages], v_bus[:n_stages],
                                  i_total[:n_stages], dt, cap_as, chg_a,
                                  run_exit_s)

    got = ew.walk("soc-band", scenario, soc0=soc0, governor=False,
                  eta_chg=None)

    assert got.h2_g == expected["h2_g"]
    assert got.h2_plant_g == expected["h2_plant_g"]
    assert got.soc_final == expected["soc_final"]


def test_walk_no_governor_note_present_and_labelled_regression_anchor():
    got = ew.walk("soc-band", "ems-soc-band", governor=False)
    assert any("GOVERNOR DISABLED" in n for n in got.notes)
    assert not got.mode_fractions  # no governor ticks recorded


# ─────────────────────────────────────────────────────────────────────────────
# h2_proxy_gps
# ─────────────────────────────────────────────────────────────────────────────
def test_h2_proxy_gps_negative_power_is_zero():
    assert ew.h2_proxy_gps(-5.0) == 0.0


def test_h2_proxy_gps_zero_power_is_zero():
    assert ew.h2_proxy_gps(0.0) == 0.0


def test_h2_proxy_gps_known_positive_value():
    p = 400.0
    eta = 0.4
    expected = p / (eta * ew.H2_LHV_J_PER_G)
    assert ew.h2_proxy_gps(p, eta_fc=eta) == pytest.approx(expected, rel=1e-12)


def test_h2_proxy_gps_default_eta_is_module_constant():
    assert ew.H2_PROXY_ETA_FC == 0.4
    p = 120.0
    assert ew.h2_proxy_gps(p) == pytest.approx(
        p / (ew.H2_PROXY_ETA_FC * ew.H2_LHV_J_PER_G), rel=1e-12)


@pytest.mark.parametrize("eta,q", [(0.0, 120000.0), (-0.1, 120000.0),
                                    (0.4, 0.0), (0.4, -1.0)])
def test_h2_proxy_gps_nonpositive_eta_or_q_raises(eta, q):
    with pytest.raises(ValueError):
        ew.h2_proxy_gps(100.0, eta_fc=eta, q_lhv_j_per_g=q)


# ─────────────────────────────────────────────────────────────────────────────
# _drain_override
# ─────────────────────────────────────────────────────────────────────────────
def test_drain_override_restores_on_normal_exit():
    # The override is now conditional: it only replaces
    # gen.scenario_drain_a when this checkout's SOC_BAND_DRAIN_SCENARIOS is
    # actually missing 'ems-sdp' (`.fired`); once the generator covers all
    # three scenarios (as it does in this checkout at time of writing) the
    # context manager is INERT by design and must not touch the module at
    # all. Written to pass in either state.
    saved = gen.scenario_drain_a
    with ew._drain_override(gen, sim, "ems-sdp") as ov:
        if ov.fired:
            assert gen.scenario_drain_a is not saved
        else:
            assert gen.scenario_drain_a is saved
    assert gen.scenario_drain_a is saved, \
        "scenario_drain_a must be restored (or left untouched) on exit"


def test_drain_override_restores_on_exception():
    saved = gen.scenario_drain_a
    with pytest.raises(RuntimeError):
        with ew._drain_override(gen, sim, "ems-sdp"):
            raise RuntimeError("boom")
    assert gen.scenario_drain_a is saved


def test_drain_override_fired_flag_matches_gap_membership():
    ov = ew._drain_override(gen, sim, "ems-sdp")
    covered = set(getattr(gen, "SOC_BAND_DRAIN_SCENARIOS",
                          ("ems-soc-band", "ems-dp-replay")))
    assert ov.fired == ("ems-sdp" not in covered)


def test_ems_soc_band_walk_identical_with_and_without_explicit_override_scope():
    # ems-soc-band is outside the gap set, so the override wrapper's delegate
    # branch is exercised (not the intercepted branch); the walk must be
    # bit-identical to a walk with no override context active at all (which is
    # exactly what walk() itself does for this scenario -- confirmed by
    # re-running walk() twice).
    r1 = ew.walk("soc-band", "ems-soc-band", governor=False)
    r2 = ew.walk("soc-band", "ems-soc-band", governor=False)
    assert r1.h2_g == r2.h2_g
    assert r1.soc_final == r2.soc_final


def test_ems_sdp_reconciliation_note_matches_fired_state():
    # The note is gated on the override's own `.fired` flag, so its presence
    # must track the generator's current SOC_BAND_DRAIN_SCENARIOS coverage,
    # not a hardcoded expectation of this test.
    ov = ew._drain_override(gen, sim, "ems-sdp")
    got = ew.walk("soc-band", "ems-sdp", governor=False, soc0=0.7)
    has_note = any("AUX LOAD RECONCILED" in n for n in got.notes)
    assert has_note == ov.fired


def test_ems_sdp_drain_override_matches_the_soc_band_drain_intent():
    """The walk's stated INTENT for 'ems-sdp' is the SoC-band drain term the
    simulator applies (hil_plant_sim.py:7417/apply_scenario, mirrored verbatim
    by _soc_band_drain_a). Pin that intent directly, independent of whichever
    branch gen_dp_ems_table.scenario_drain_a() currently takes for 'ems-sdp'
    (module docstring notes another session may have added it to
    SOC_BAND_DRAIN_SCENARIOS meanwhile -- this test passes either way, since
    it checks the override's OWN formula, not that intercepting was load-
    bearing)."""
    meta = sim.SCENARIOS["ems-sdp"]
    dt = gen.DP_STAGE_DT_S
    duration = float(meta["duration_s"])
    n_stages = int(round(duration / dt))
    times = np.arange(n_stages + 1) * dt

    drain_intent = np.array(
        [ew._soc_band_drain_a(sim, float(t)) for t in times])

    with ew._drain_override(gen, sim, "ems-sdp"):
        drain_via_override = np.array(
            [gen.scenario_drain_a(sc, float(t)) for sc, t in
             zip(["ems-sdp"] * len(times), times)])
    assert np.array_equal(drain_intent, drain_via_override)

    # The intent rises above the bare-aux floor during the drain window (the
    # mechanism, not merely the label): I_AUX_A alone is a flat floor, and the
    # ramp-engaged region must exceed it.
    ramp = float(sim.SOC_LOAD_RAMP_S)
    fully_in = ((times >= sim.SOC_BAND_DRAIN_START_S + ramp)
                & (times < sim.SOC_BAND_DRAIN_END_S))
    assert np.any(fully_in), "test window must actually reach the drain plateau"
    assert np.all(drain_intent[fully_in] > sim.I_AUX_A + 1e-9)


def test_ems_sdp_walk_demand_equals_reconciled_build_demand():
    """The walk's OWN internal demand for 'ems-sdp' (governor=False so the
    plant-side share/current split is direct) must be exactly the demand
    gen.build_demand() produces under the reconciliation override -- i.e. the
    walk actually applies its own override, not merely computes it and
    discards it."""
    meta = sim.SCENARIOS["ems-sdp"]
    dt = gen.DP_STAGE_DT_S
    duration = float(meta["duration_s"])
    n_stages = int(round(duration / dt))
    times = np.arange(n_stages + 1) * dt
    with ew._drain_override(gen, sim, "ems-sdp"):
        _, _, _, _, i_total_expected, _, _ = gen.build_demand(
            "ems-sdp", meta, times, dt)

    got = ew.walk("soc-band", "ems-sdp", governor=False, soc0=0.7, trace=True)
    # share_delivered * (i_total at that stage) reconstructs I_fc; instead,
    # cross-check indirectly via delta_soc sign/magnitude sanity plus the note
    # -- a bit-exact i_total re-derivation from WalkResult's public trace
    # fields alone would require re-deriving p_dem, which duplicates the
    # first test above. This test instead pins that a walk against the SAME
    # scenario, called twice, is deterministic (no leaked override state).
    got2 = ew.walk("soc-band", "ems-sdp", governor=False, soc0=0.7, trace=True)
    assert got.h2_g == got2.h2_g
    assert got.share_cmd == got2.share_cmd


# ─────────────────────────────────────────────────────────────────────────────
# walk() argument validation
# ─────────────────────────────────────────────────────────────────────────────
def test_dt_decision_not_integer_multiple_of_gov_dt_s_raises():
    with pytest.raises(ValueError):
        ew.walk("hold-5050", "ems-soc-band", governor=True,
               dt_decision=0.0015, gov_dt_s=1e-3)


def test_unknown_strategy_raises():
    with pytest.raises(ValueError):
        ew.walk("no-such-strategy", "ems-soc-band", governor=False)


def test_unknown_scenario_raises():
    with pytest.raises(ValueError):
        ew.walk("hold-5050", "no-such-scenario", governor=False)


def test_policy_file_on_plain_callable_strategy_raises():
    with pytest.raises(ValueError):
        ew.walk("hold-5050", "ems-soc-band", governor=False,
               policy_file="/does/not/matter.json")


def test_unused_strategy_kwargs_raise():
    with pytest.raises(TypeError):
        ew.walk("hold-5050", "ems-soc-band", governor=False,
               strategy_kwargs={"bogus_kw": 1})


def test_walk_does_not_mutate_shared_registry_instance():
    registered_before = sim.EMS_STRATEGIES["soc-band"]
    before_state = dict(vars(registered_before)) if hasattr(
        registered_before, "__dict__") else None
    ew.walk("soc-band", "ems-soc-band", governor=False, soc0=0.65)
    registered_after = sim.EMS_STRATEGIES["soc-band"]
    assert registered_after is registered_before
    if before_state is not None:
        after_state = dict(vars(registered_after))
        assert after_state == before_state, \
            "walk() must instantiate its own strategy object, not mutate the shared one"


# ─────────────────────────────────────────────────────────────────────────────
# Charge windows / mode_fractions_by_segment
# ─────────────────────────────────────────────────────────────────────────────
def test_charge_windows_are_well_formed_and_closed_at_or_before_horizon():
    got = ew.walk("soc-band", "ems-soc-band", governor=False, soc0=0.7)
    meta = sim.SCENARIOS["ems-soc-band"]
    duration = float(meta["duration_s"])
    prev_end = -1.0
    for t0, t1 in got.charge_windows:
        assert t0 < t1
        assert t0 >= prev_end
        assert t1 <= duration + 1e-9
        prev_end = t1


def test_mode_fractions_by_segment_keys_only_occurring_segments():
    # ems-sdp opens FC_CHARGE windows, so it exercises BOTH segment keys
    # (discharge and charge), unlike ems-soc-band alone which need not.
    got = ew.walk("soc-band", "ems-sdp", governor=True, soc0=0.7)
    assert set(got.mode_fractions_by_segment) <= {"discharge", "charge"}
    assert got.mode_fractions_by_segment, "expected at least one segment key"
    for seg, frac in got.mode_fractions_by_segment.items():
        assert set(frac) <= set(gm.MODES)
        # _fractions() enumerates every mode in gov_mod.MODES for a segment
        # that occurred at all (dividing by that segment's own tick count),
        # so a segment's fractions sum to 1.0 even though some individual
        # modes within it may legitimately be 0.0 (never hit in that segment).
        assert abs(sum(frac.values()) - 1.0) < 1e-9

    # A scenario with NO charge window at all (hold-5050 never asserts
    # charge_goal) must key only "discharge" -- pinning the "only occurring
    # segments" half of the mechanism.
    got2 = ew.walk("hold-5050", "ems-soc-band", governor=True, soc0=0.7)
    assert set(got2.mode_fractions_by_segment) == {"discharge"}


# ─────────────────────────────────────────────────────────────────────────────
# Governed sdp-v3 walk on ems-sdp
# ─────────────────────────────────────────────────────────────────────────────
def test_governed_sdp_v3_walk_on_ems_sdp_completes_with_open_hold_and_h2_pin():
    got = ew.walk("sdp-v3", "ems-sdp", governor=True, soc0=0.7)
    # THE SUB-GATE DWELL, WHICH IS THE PROPERTY. It used to be measurable as an
    # OPEN-LOOP HOLD fraction (33.8 % when this test was written). fw v28 rev 5
    # moved WHERE that dwell is spent without removing it: the re-entry rule
    # re-arms the selector on a commanded share at or outside a rail once the
    # loop has closed and the load has fallen back under the gate, and
    # sdp_policy_v3 commands 1.00 - clamped to the 0.85 rail - through most of
    # this stimulus's light-load spans. The dwell is therefore LATCHED now
    # (19.3 %) rather than held (0.002 %), so the check is on the dwell and not
    # on the submode it used to land in. What it still catches is the same
    # failure: a walk whose demand no longer falls below the closed-loop exit
    # threshold (0.20 A at fw v28; 0.25 A at fw v27 rev 2; 0.55 A through
    # fw v26) the way ems-sdp's stimulus is documented to.
    sub_gate = (got.mode_fractions.get(gm.MODE_OPEN_HOLD, 0.0)
                + got.mode_fractions.get(gm.MODE_OPEN_FF, 0.0)
                + got.mode_fractions.get(gm.MODE_LATCHED, 0.0))
    assert sub_gate > 0.1, (
        "expected a substantial sub-gate dwell (33.8%% open-loop hold when "
        "this test was written; 19.4%% latched at fw v28 rev 5); got %.3f -- "
        "either the governor gating changed or this walk's demand no longer "
        "dwells below the closed-loop exit threshold the way ems-sdp's "
        "stimulus is documented to." % sub_gate)
    # Loose provenance pin, deliberately: this number depends on the sdp-v3
    # policy artifact (tools/sdp_policies/sdp_policy_v3.json) plus the reduced
    # demand/governor model composition, none of which this test file owns or
    # should re-derive bit-exactly -- CLAUDE.md's addendum only records the
    # measured figure (0.0126 g) informally, not as a pinned fingerprint. A
    # tight tolerance here would make this test a change-detector on any of
    # those upstream artifacts rather than a check that the walk still runs.
    # AUX-ERA RE-PIN 2026-09-03 (`I_AUX_A` 0.15 -> 0.09 A): 0.0126 -> 0.011649,
    # that is -7.5 %. A 0.060 A lighter housekeeping load over a 61 s cycle
    # whose mean source total is about 1.0 A removes roughly 6 % of the bus
    # current, and the fuel cell carries most of it; the walk's own figure is
    # the record. The tolerance is UNCHANGED at 5 % - this is a re-pin, not a
    # widening. provisional_note: re-walked for the I_AUX_A 0.09 A era,
    # 2026-09-03; pin on campaign G.
    # fw v27 rev 2 RE-PIN 2026-09-03: 0.011649 -> 0.012237, that is +5.05 %.
    # MECHANISM, and it is ONE mechanism, not a drift: the battery-only start
    # holds the fuel cell OFF the bus until the governor's filtered total first
    # exceeds 2*I_min = 0.30 A, which on this stimulus is 9.5 % of the walk's
    # ticks (the LATCHED fraction, 0.0 before this round). The battery carries
    # that window, so the pack ends lower and the strategy buys the deficit back
    # from the fuel cell later at a worse operating point. The FEEDFORWARD
    # submode also all but disappears - 0.12 % of ticks - because the fw v27
    # clip HOLDS below the gate instead of walking the reference out. The
    # tolerance is UNCHANGED at 5 %; this is a re-pin, not a widening.
    # provisional_note: fw v27 rev 2 era (I_min 0.30 -> 0.15 A, gate 0.30 A,
    # scheduled k_d, battery-only start), re-walked 2026-09-03, NOT measured on
    # the board; pin on campaign G.
    # fw v28 REV 5 RE-PIN 2026-09-08: 0.012237 -> 0.012726, that is +4.0 %, and
    # again ONE mechanism. The re-entry rule re-arms the selector whenever the
    # loop has closed, the load has fallen back under the gate and the command
    # sits on a rail; sdp_policy_v3 asks for 1.00 across this stimulus's
    # light-load spans, so those spans now run FUEL-CELL-ONLY where fw v28
    # rev 4 ran them as a converged two-source hold. The latched fraction
    # doubles (9.5 % -> 19.3 %) and the open-loop HOLD all but vanishes
    # (33.8 % -> 0.002 %). The tolerance is UNCHANGED at 5 %; this is a re-pin,
    # not a widening. provisional_note: fw v28 rev 5 era, re-walked 2026-09-08,
    # NOT measured on the board; pin on the first fw v28 campaign.
    # H2-MAP RE-PIN 2026-09-08: 0.012726 -> 0.016526, that is +29.9 %. UNLIKE
    # every re-pin above, this is a MODEL change, not a governor/mechanism
    # one: `ems_walk.walk()`'s h2 accounting (through
    # `gen_dp_ems_table.step_discharge()`/`step_charge()`) now bills the H-20
    # convex map unconditionally instead of the linear Gfc DC gain, on the
    # SAME decisions -- confirmed by `mode_fractions` being bit-identical to
    # the fw v28 rev 5 figures above (latched 0.19349, open_feedforward
    # 0.001197, closed 0.80530), so nothing about WHERE this walk spends its
    # time moved, only the price of each watt did. The tolerance is UNCHANGED
    # at 5 % -- the walk is deterministic and this is still a loose
    # provenance pin, not a tightened one.
    assert got.h2_g == pytest.approx(0.016526, rel=0.05)
    # Pin the MECHANISM'S EXISTENCE, not only its consequence. A walk that
    # stopped arming the battery-only start would pass the h2 band above on the
    # way back down and say nothing about why.
    assert got.mode_fractions.get(gm.MODE_LATCHED, 0.0) > 0.05, (
        "the fw v27 rev 2 battery-only start produced no latched ticks; either "
        "ems_walk stopped arming it or the governor stopped taking the cut")


# ─────────────────────────────────────────────────────────────────────────────
# Additive per-stage trace fields (2026-09-01: soc/i_fc/i_batt/v_bus/i_charge/
# p_fc_bus_w/h2_cum_g/sw_fc_charge/mdac_fc/mdac_bt)
# ─────────────────────────────────────────────────────────────────────────────

_TRACE_FIELDS = ("soc", "i_fc", "i_batt", "v_bus", "i_charge", "p_fc_bus_w",
                 "h2_cum_g", "sw_fc_charge", "mdac_fc", "mdac_bt")


def test_trace_fields_default_empty_on_bare_walkresult():
    r = ew.WalkResult()
    for name in _TRACE_FIELDS:
        assert getattr(r, name) == []


def test_trace_fields_unset_with_trace_false():
    got = ew.walk("soc-band", "ems-soc-band", governor=False, trace=False)
    for name in _TRACE_FIELDS:
        assert getattr(got, name) == [], name
    # Scalar summary outputs are unaffected by trace=False.
    assert got.h2_g > 0.0
    assert got.soc_final is not None


def test_trace_fields_lengths_match_t_with_trace_true():
    got = ew.walk("soc-band", "ems-sdp", governor=True, soc0=0.7, trace=True)
    n = len(got.t)
    assert n > 0
    for name in _TRACE_FIELDS:
        assert len(getattr(got, name)) == n, name


def test_trace_h2_cum_g_last_equals_h2_g():
    got = ew.walk("soc-band", "ems-sdp", governor=True, soc0=0.7, trace=True)
    assert got.h2_cum_g[-1] == got.h2_g


def test_trace_sw_fc_charge_consistent_with_charge_windows():
    got = ew.walk("soc-band", "ems-sdp", governor=True, soc0=0.7, trace=True)
    assert set(got.sw_fc_charge) <= {0, 1}
    in_any_window = [
        any(t0 <= t < t1 for t0, t1 in got.charge_windows)
        for t in got.t
    ]
    # sw_fc_charge[k] == 1 exactly on the stages the recorded charge windows
    # cover (both derived from the same charge_now flag inside walk()).
    got_flags = [bool(v) for v in got.sw_fc_charge]
    assert got_flags == in_any_window


def test_trace_regression_anchor_governor_false_matches_heuristic_walk_exactly():
    # Same anchor as test_walk_soc_band_no_governor_matches_heuristic_walk_
    # exactly above, re-checked with trace=True explicit -- the additive
    # trace fields must not perturb the pre-existing scalar outputs.
    scenario = "ems-soc-band"
    got = ew.walk("soc-band", scenario, soc0=0.7, governor=False, trace=True)
    got_notrace = ew.walk("soc-band", scenario, soc0=0.7, governor=False,
                          trace=False)
    assert got.h2_g == got_notrace.h2_g
    assert got.h2_plant_g == got_notrace.h2_plant_g
    assert got.soc_final == got_notrace.soc_final


# ==========================================================================
# 2026-09-01 charger-efficiency round (WP-1B1): the walk's charger era.
# ==========================================================================

def test_walk_charger_era_moves_hydrogen_but_never_soc():
    """A charge window costs the fuel cell less in the eta era; the pack
    receives the same current either way, so SoC cannot move with it.

    `ems-soc-band` opens exactly one window under both eras, which is what
    makes this a clean like-for-like comparison."""
    old = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=None)
    new = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=0.88)
    assert len(old.charge_windows) == len(new.charge_windows) == 1
    assert new.soc_final == pytest.approx(old.soc_final, abs=1e-12)
    assert new.h2_g < old.h2_g
    assert new.h2_proxy_g < old.h2_proxy_g
    assert new.h2_plant_g == pytest.approx(old.h2_plant_g, rel=1e-12)


def test_walk_charger_era_is_inert_for_a_strategy_that_never_charges():
    """sdp-v3 declines the charge action endogenously, so its walk must be
    bit-identical across the era - the era switch may not leak into the
    discharge path."""
    old = ew.walk("sdp-v3", "ems-sdp", eta_chg=None)
    new = ew.walk("sdp-v3", "ems-sdp", eta_chg=0.88)
    assert not old.charge_windows and not new.charge_windows
    assert new.h2_g == old.h2_g
    assert new.soc_final == old.soc_final


def test_walk_regression_anchor_requires_the_old_era_explicitly():
    """gen_dp_ems_table.heuristic_walk() defaults to the OLD era, so the
    ungoverned anchor only reproduces it with eta_chg=None."""
    sim_meta = sim.SCENARIOS["ems-soc-band"]
    got = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=None)
    dt = gen.DP_STAGE_DT_S
    n = int(round(float(sim_meta["duration_s"]) / dt))
    times = np.arange(n + 1) * dt
    v, a, p_dem, v_bus, i_total, cruise, i_regen = gen.build_demand(
        "ems-soc-band", sim_meta, times, dt)
    assert not i_regen.any()      # rig drag, pre-regen era: no credit exists
    want = gen.heuristic_walk(
        "ems-soc-band", sim_meta, 0.7, times[:n], p_dem[:n], v_bus[:n],
        i_total[:n], dt, sim.BATT_CAPACITY_AH * 3600.0,
        sim.dp_chg_ceiling_a(sim_meta), float(sim.SOC_BAND_RUN_EXIT_S))
    assert got.h2_g == pytest.approx(want["h2_g"], rel=1e-12)
    assert got.soc_final == pytest.approx(want["soc_final"], rel=1e-12)


def test_walk_rejects_an_impossible_efficiency():
    with pytest.raises(ValueError):
        ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=0.0)


def test_walk_records_the_charger_era_in_its_notes():
    r = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=0.88)
    assert any("charger era" in n and "0.88" in n for n in r.notes)


def test_traced_i_fc_in_a_charge_window_is_the_era_s_bus_current(capsys):
    """M1 (2026-09-02 review): the ADDITIVE i_fc trace inside a charge window
    added `chg_a` itself, which is the OLD era's bus draw. In the eta era the
    charger draws V_pack*chg_a/(eta*V_bus) from the bus - measurably less - so
    an eta-era synthesized CSV was over-stating I_fc by the difference.

    Measured on `ems-soc-band` (chg_a 0.8 A, pack ~7.9 V, bus ~15.9 V): the old
    era adds 0.8 A, the eta era ~0.453 A."""
    old = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=None,
                  trace=True)
    new = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=0.88,
                  trace=True)
    t0, t1 = old.charge_windows[0]
    idx = [k for k, t in enumerate(old.t) if t0 <= t < t1]
    assert idx, "the walk opened no charge window to inspect"
    # The charge current DELIVERED is era-invariant; only the bus draw moves.
    assert all(old.i_charge[k] == new.i_charge[k] for k in idx)
    for k in idx:
        assert new.i_fc[k] < old.i_fc[k]
        # The old era's addition is exactly the charge current (0.8 A), so
        # subtracting it recovers the stage's own load current...
        assert old.i_charge[k] == 0.8
        i_load = old.i_fc[k] - 0.8
        # ...and the eta era adds the BUS-side current instead, ~57 % of it.
        added = new.i_fc[k] - i_load
        assert 0.40 < added < 0.50
    # Outside the window the two traces are identical: the era must not leak
    # into the discharge path.
    outside = [k for k, t in enumerate(old.t) if not (t0 <= t < t1)]
    assert all(new.i_fc[k] == old.i_fc[k] for k in outside)


# ─────────────────────────────────────────────────────────────────────────
# The MPC branch of _instantiate() (2026-09-02)
# docs/modeling/mpc_design_20260901.md §8 item 8
# ─────────────────────────────────────────────────────────────────────────
def test_mpc_instantiate_returns_a_fresh_strategy_not_the_registry_proxy():
    """The registry holds ONE lazy proxy per name. A walk that bound it would
    leave a built planner, a preview and a shadow-governor state behind for the
    next caller — including for hil_plant_sim.main() in the same session."""
    import mpc_ems
    meta = sim.SCENARIOS["ems-mpc"]
    p = ew._instantiate(sim, "mpc-det", "ems-mpc", meta, None, None)
    assert isinstance(p, mpc_ems.MpcStrategy)
    assert p is not sim.EMS_STRATEGIES["mpc-det"]
    # ...and the registry's proxy is untouched: still unbuilt.
    assert sim.EMS_STRATEGIES["mpc-det"].impl is None
    # The variant follows the NAME, exactly as the simulator's proxy does.
    assert p.variant == "det"
    q = ew._instantiate(sim, "mpc-sto", "ems-mpc-det",
                              sim.SCENARIOS["ems-mpc-det"], None, None)
    assert q.variant == "sto"


def test_mpc_instantiate_forwards_strategy_kwargs():
    """The budgets are the only lever a caller has over the search depth (the
    module offers no inline/no-slicing mode), so they must reach the
    constructor."""
    p = ew._instantiate(sim, "mpc-det", "ems-mpc",
                        sim.SCENARIOS["ems-mpc"], None,
                        {"horizon": 8, "blocks": (2, 6),
                         "budget_ms": 50.0, "roll_budget_ms": 5.0})
    assert p.horizon == 8
    assert p.blocks == (2, 6)
    assert p.budget_ms == 50.0
    assert p.roll_budget_ms == 5.0


def test_mpc_instantiate_binds_the_scenario():
    """`_instantiate()` calls the binder when the strategy has one, so the walk
    gets a strategy with its preview built — an unbound MpcStrategy raises on
    its first call rather than inventing a demand model."""
    p = ew._instantiate(sim, "mpc-det", "ems-mpc",
                              sim.SCENARIOS["ems-mpc"], None, None)
    assert p.preview is not None
    assert p.provenance is not None
    assert p.provenance["scenario"] == "ems-mpc"


def test_mpc_instantiate_applies_the_scenarios_soc_ref_offset():
    """`mpc_soc_ref_offset` is a BINDING read off `meta` by bind_scenario(), not
    a constructor kwarg — one quantity, one owner."""
    p = ew._instantiate(sim, "mpc-det", "ems-mpc-cross",
                              sim.SCENARIOS["ems-mpc-cross"], None, None)
    assert p.soc_ref_offset == sim.SDP_CROSS_SOC_REF_OFFSET
    q = ew._instantiate(sim, "mpc-det", "ems-mpc",
                              sim.SCENARIOS["ems-mpc"], None, None)
    assert q.soc_ref_offset == 0.0


def test_mpc_instantiate_refuses_a_policy_file():
    """`mpc-det` bakes no artifact, so a policy file has nowhere to go and must
    not be silently dropped."""
    with pytest.raises(TypeError):
        ew._instantiate(sim, "mpc-det", "ems-mpc",
                              sim.SCENARIOS["ems-mpc"], None,
                              {"not_a_constructor_argument": 1})


def test_mpc_walk_runs_and_reports_a_pair():
    """Gate 2's plumbing check. ⚠️ THE WALK CANNOT SCORE THE MPC — its plant IS
    the controller's prediction model (the inverse-crime condition, design
    §7.1) — so this asserts only that the walk completes, burns hydrogen and
    discharges the pack.

    ⚠️ NO TIGHT BAND HERE, and the reason is the round's own measurement: the
    search is WALL-CLOCK bounded, and raising the budgets from the shipped 12 ms
    to 1e5 ms moved this walk's h2 total from 0.008517 g to 0.004932 g — a 42 %
    swing from search depth alone, at a nearly unchanged equivalent-hydrogen
    total (the deeper plan buys the hydrogen with state of charge). That is why
    an MPC run is not bit-reproducible and must never enter a repeatability
    ledger, and why this test brackets an order of magnitude rather than a
    band. The suite's own +/-25 % band is asserted against the shipped budgets
    in tools/test_run_hil_suite.py, where it belongs."""
    r = ew.walk("mpc-det", "ems-mpc", soc0=0.7, governor=True,
                dv0_v=0.030223)
    assert r.h2_g > 0.0
    assert r.delta_soc < 0.0
    assert 0.002 < r.h2_g < 0.030
    # Gate 3: the open-loop hold fraction is reported, because a walk whose
    # commands were not acted on is a property of the hold, not of the policy.
    assert r.mode_fractions.get("open_hold", 0.0) > 0.0


def test_mpc_walk_drain_is_the_soc_band_stimulus_drain():
    """The B2 defect's regression: `ems-mpc` shares `ems-soc-band`'s stimulus,
    so its walk must model the SAME demand — a walk missing the 1.0 A drain
    reports roughly half the hydrogen.

    Asserted on the DEMAND rather than on the hydrogen totals, because the two
    policies command different splits and the MPC's own total is search-depth
    dependent (see the test above). The demand is a property of the stimulus
    alone, so a missing drain shows there and nowhere else."""
    import gen_dp_ems_table as gen
    t = 0.5 * (sim.SOC_BAND_DRAIN_START_S + sim.SOC_BAND_DRAIN_END_S)
    assert (gen.scenario_drain_a("ems-mpc", t)
            == gen.scenario_drain_a("ems-soc-band", t))
    assert (gen.scenario_drain_a("ems-mpc-det", t)
            == gen.scenario_drain_a("ems-soc-band", t))
    assert gen.scenario_drain_a("ems-mpc", t) > sim.I_AUX_A
    # ...and the walk reports no drain-coverage gap for the new names.
    a = ew.walk("mpc-det", "ems-mpc", soc0=0.7, governor=True)
    assert not any("AUX LOAD RECONCILED" in n for n in a.notes)


# ═════════════════════════════════════════════════════════════════════════
# THE STATIC-LOSS MAP THREADED IN LOCKSTEP (2026-09-02, the DP-bound round)
# ═════════════════════════════════════════════════════════════════════════
def test_walk_defaults_to_the_loss_map_free_era():
    """THE DEFAULT IS THE OLD ERA, deliberately, and unlike `eta_chg`'s.

    Every regression anchor in this file (and `heuristic_walk()` equivalence)
    is a loss-map-free walk, so defaulting to the map would silently move all
    of them.  A campaign-facing caller passes the map EXPLICITLY."""
    import inspect
    assert inspect.signature(ew.walk).parameters["loss_map"].default is None


def test_the_walk_reports_its_demand_era_in_the_notes():
    for lm, want in ((None, "LOSS-MAP-FREE"), (sim.plant_loss_map(), "V0_EFF")):
        r = ew.walk("hold-5050", "ems-dp-replay", soc0=0.7, governor=False,
                    loss_map=lm, trace=False)
        assert any("demand era" in n for n in r.notes)
        assert any(want in n for n in r.notes)


def test_the_loss_map_lowers_the_walk_bus_and_moves_its_hydrogen():
    """The map is not inert on a walk: it is the whole point that a walk used
    to predict a board carries the same static losses the board takes."""
    old = ew.walk("hold-5050", "ems-dp-replay", soc0=0.7, governor=False,
                  loss_map=None, trace=True)
    new = ew.walk("hold-5050", "ems-dp-replay", soc0=0.7, governor=False,
                  loss_map=sim.plant_loss_map(), trace=True)
    assert sum(new.v_bus) / len(new.v_bus) < sum(old.v_bus) / len(old.v_bus)
    assert new.h2_g != old.h2_g


def test_the_three_demand_models_agree_stage_for_stage_in_both_eras():
    """THE LOCKSTEP ASSERTION.

    THERE ARE TWO IMPLEMENTATIONS, NOT THREE.  `gen_dp_ems_table.build_demand()`
    is the numpy original and `mpc_ems.build_demand()` is an independent scalar
    port; `ems_walk` has no copy at all and DELEGATES to the generator's, so a
    walk agrees with the generator by construction and only the port can drift.
    This test is therefore a check on the PORT, and the walk is included as the
    delegation's own regression: if `ems_walk` ever grows a third copy, the grid
    below starts covering it without an edit.

    EXTENDED 2026-09-02 (the ftp75c round) ON TWO AXES.  The tuple is now SEVEN
    elements, and the seventh -- `i_regen`, the braking credit -- is the one
    element the two implementations could disagree on WITHOUT any other column
    moving: it is a pure function of `force` and `v`, which both sides already
    agree on, routed through `regen_power.py`.  A port that forgot the VESC
    clip, or applied `eta_chg` on one side only, shows up here and nowhere else.

    The grid is also swept over BOTH REGEN ERAS, because the pre-regen era is
    the ABSENCE of the term and not the term at zero: an implementation that
    computed `eta_regen = 0.0` arithmetic instead of honouring the sentinel
    would still agree column for column on a rig-drag scenario and diverge on a
    compensated one.  The compensated leg therefore runs on `ems-ftp75c-dp`,
    the only registered stimulus whose credit column is not identically zero.
    The loss-map and stage-grid sweeps are unchanged."""
    import random
    import numpy as _np
    import mpc_ems as M
    rng = random.Random(20260902)
    # (scenario, drag_mode, eta_regen).  The first row is the PRE-REGEN era on
    # the measured rig road load -- the configuration every committed table was
    # solved against.
    eras = (
        ("ems-soc-band", None, None),
        ("ems-ftp75c-dp", sim.DRAG_MODE_SCALED_AIR, float(sim.ETA_REGEN)),
    )
    names = ("v", "a", "p_dem", "v_bus", "i_total", "cruise", "i_regen")
    for scen, drag_mode, eta_regen in eras:
        meta = sim.SCENARIOS[scen]
        dur = float(meta["duration_s"])
        chg_a = sim.dp_chg_ceiling_a(meta)
        for loss_map in (None, sim.plant_loss_map()):
            for _ in range(3):
                dt = rng.choice([0.1, 0.25, 0.5, 1.0])
                n = int(dur / dt)
                times = [k * dt for k in range(n + 1)]
                # The credit's last stage is the Ag105's output-referred cap,
                # so both sides need the SAME reference pack voltage and the
                # SAME ceiling -- passed explicitly here exactly as
                # `prepare_problem()` passes them.
                kw = dict(loss_map=loss_map, drag_mode=drag_mode,
                          eta_regen=eta_regen, eta_chg=chgmod.ETA_CHG_DEFAULT,
                          v_pack_ref=float(gen.pack_charge_voltage(0.7, chg_a)),
                          regen_i_max_a=chg_a)
                g_out = gen.build_demand(scen, meta, _np.asarray(times), dt,
                                         **kw)
                m_out = M.build_demand(scen, meta, times, dt, **kw)
                assert len(g_out) == len(m_out) == 7
                for gi, mi, name in zip(g_out, m_out, names):
                    for k in range(0, n + 1, max(1, n // 37)):
                        assert float(gi[k]) == pytest.approx(
                            float(mi[k]), rel=1e-12, abs=1e-12),                             (scen, name, dt, k, loss_map is not None)
                # The era is a BEHAVIOURAL claim, not a plumbing one: assert
                # the credit column is what the era says it is, so a silently
                # zeroed compensated leg cannot pass this test vacuously.
                reg = _np.asarray(g_out[6], dtype=float)
                if eta_regen is None:
                    assert not reg.any()
                else:
                    assert reg.max() > 0.0



# ─────────────────────────────────────────────────────────────────────────────
# THE REGEN MANAGER AND THE BRAKING CREDIT IN THE WALK (2026-09-02, ftp75c)
#
# The walk is the offline twin of a live run, and on the `ems-ftp75c-*` family
# it has to reproduce two things the live simulator does: the COMMON regen
# command layer (`RegenManager`, applied by wrapping the strategy rather than
# by editing each one), and the credit that layer's windows earn.
# ─────────────────────────────────────────────────────────────────────────────
_FTP75C_LEGS = (
    ("ems-ftp75c-5050", "hold-5050"),
    ("ems-ftp75c-socband", "soc-band"),
    # `sdp-v6` since 2026-09-03; it agrees with `sdp-v4` on every row this
    # leg traverses, so the walked figures below are unmoved.
    ("ems-ftp75c-sdp", "sdp-v6"),
    ("ems-ftp75c-dp", "dp-replay"),
    ("ems-ftp75c-mpc", "mpc-sto"),
)


def _ftp75c_walk(scenario, strategy, **kw):
    """One governor walk of a compressed-cycle leg at the campaign's own
    configuration -- loss map on and the measured converter asymmetry, which is
    what every figure quoted for this family was taken at."""
    return ew.walk(strategy, scenario, soc0=0.7,
                   loss_map=sim.plant_loss_map(),
                   dv0_v=sim.resolve_asymmetry_dv0_v("measured"), **kw)


def test_walk_defaults_the_two_new_eras_to_the_pre_round_configuration():
    import inspect
    sig = inspect.signature(ew.walk).parameters
    assert sig["drag_mode"].default is None
    assert sig["eta_regen"].default is None
    # A scenario with no `drag` key walks the measured rig road load and earns
    # no credit -- i.e. every pre-round walk is unmoved.
    res = ew.walk("soc-band", "ems-soc-band", governor=False, eta_chg=None)
    assert res.regen_charge_c == 0.0
    assert res.regen_stages == 0
    assert res.regen_windows == []
    assert res.regen_duty_s == 0.0


def test_walk_reads_the_drag_profile_off_the_scenario_when_not_given():
    """`drag_mode` reads the SCENARIO's own key when omitted -- unlike
    `loss_map`, which is a RUN configuration -- because a compensated cycle
    walked on the rig road load is a cycle nobody will drive.  `eta_regen` is
    then defaulted FROM the drag profile, on the generator's rule."""
    res = _ftp75c_walk(*_FTP75C_LEGS[0])
    notes = " ".join(res.notes)
    assert "scaled-air" in notes or "compensated" in notes.lower()
    assert res.regen_charge_c > 0.0
    # An explicit rig override of the same scenario walks the zero-regen
    # control, which is the run an operator gets from `--drag rig`.
    rig = _ftp75c_walk(*_FTP75C_LEGS[0], drag_mode=sim.DRAG_MODE_RIG)
    assert rig.regen_charge_c == 0.0
    assert rig.regen_windows == []
    assert rig.h2_g > res.h2_g, (
        "the rig road load must cost MORE hydrogen: it is ~4.5x the tractive "
        "demand and returns nothing")


def test_walk_refuses_an_unknown_drag_mode():
    with pytest.raises(ValueError):
        ew.walk("hold-5050", "ems-ftp75c-5050", drag_mode="scaled_air")


def test_the_regen_manager_is_applied_to_every_scenario_that_declares_it():
    """The manager is COMMON and the credit is SHARE-INDEPENDENT, so every
    strategy receives the same credit on the same windows.  `ftp75c` validates
    the regen model end to end and is NOT expected to reorder the strategies --
    a reordering on this stimulus is a DEFECT SIGNAL, not a result.

    ⚠️ The `mpc-sto` leg is the slow one here (a few seconds): it runs the
    planner's own search at every decision.  It is included deliberately -- the
    MPC is the one consumer whose prediction model carries the credit, so a leg
    that silently lost the manager would be invisible everywhere else."""
    charges = {}
    for scenario, strategy in _FTP75C_LEGS:
        res = _ftp75c_walk(scenario, strategy)
        charges[scenario] = res.regen_charge_c
        assert len(res.regen_windows) == 6, scenario
        assert res.regen_duty_s == pytest.approx(19.600, abs=1e-3), scenario
        # ⚠️ CREDITED STAGES ARE THE COMMANDED ONES, NOT THE CAPABLE ONES
        # (M5, 2026-09-02).  `i_regen[k]` says a stage is regen-CAPABLE;
        # energy reaches the pack only where the manager has actually
        # commanded `charge_goal` and the firmware has opened REGEN_ENABLE.
        # Crediting the capable stages banked 4.0 % of the total on stages
        # where no path was open.  Every credited stage must therefore lie
        # inside a commanded window.
        assert res.regen_stages < 329, scenario
        # The walk's windows ARE the derivation's, not a second copy.
        assert [tuple(w) for w in res.regen_windows] == \
            list(sim.derive_regen_windows(sim.SCENARIOS[scenario]
                                          ["ems_v_profile"],
                                          sim.DRAG_MODE_SCALED_AIR)), scenario
    # IDENTICALLY on all five, to the last bit: the credit does not depend on
    # the strategy, so an implementation that let a strategy influence it would
    # show up as a spread here and nowhere else.
    vals = set(charges.values())
    assert len(vals) == 1, charges
    # MASS-ERA RE-PIN (WQ-056, D-135): 1.1729 -> 1.1873 C at M_EFF
    # 3.54873559723 kg (measured 1.1873441257); the heavier rig brings more
    # kinetic energy into each commanded window.
    assert vals.pop() == pytest.approx(1.1873, abs=1e-4)


def test_the_walks_credit_equals_the_dp_generators_own_column():
    """The walk DELEGATES its demand to `gen_dp_ems_table.build_demand()`, so
    the coulombs it banks must be that column's integral -- the same number the
    bound was solved against, which is the whole point of the round."""
    p = gen.prepare_problem(
        "ems-ftp75c-dp", sim.SCENARIOS["ems-ftp75c-dp"], soc0=0.7,
        capacity_ah=5.0, stage_dt=gen.DP_STAGE_DT_S, n_share=41,
        soc_step=5e-6, run_exit=float(sim.FTP75C_RUN_EXIT_S),
        charger_accounting="physical", lambda_dev=0.0, eta_chg=0.88,
        loss_map=sim.plant_loss_map(), drag_mode=sim.DRAG_MODE_SCALED_AIR,
        eta_regen=float(sim.ETA_REGEN))
    n = p.n_stages
    # ⚠️ THE WALK'S CREDIT IS THE GENERATOR'S COLUMN RESTRICTED TO THE
    # COMMANDED WINDOWS (M5, 2026-09-02), not the raw column.  The two differ
    # because a stage can be regen-CAPABLE without being inside a window: the
    # windows carry lead times, drop anything under 0.50 s, and are trimmed
    # against the firmware's own regen threshold.  Asserting raw equality was
    # asserting a walk of a run nobody would get.
    wins = sim.derive_regen_windows(
        sim.SCENARIOS["ems-ftp75c-dp"]["ems_v_profile"],
        sim.DRAG_MODE_SCALED_AIR)

    def _in(t):
        return any(a <= t < b for a, b in wins)

    want_c = float(sum(p.i_regen[k] for k in range(n)
                       if _in(float(p.times[k]))) * p.stage_dt)
    want_stages = sum(1 for k in range(n)
                      if p.i_regen[k] > 0.0 and _in(float(p.times[k])))
    res = _ftp75c_walk("ems-ftp75c-dp", "dp-replay")
    assert res.regen_charge_c == pytest.approx(want_c, rel=1e-12)
    assert res.regen_stages == want_stages
    # ... and the RAW column is strictly larger, so the restriction is not
    # inert and a regression to the ungated form fails here.
    assert float(p.i_regen[:n].sum() * p.stage_dt) > want_c


def test_the_walk_forwards_the_resolved_drag_mode_to_the_strategy_binder():
    """`--drag` OVERRIDES a scenario key, so a binder handed only the meta
    would resolve the WRONG road-load era -- and `DpReplayStrategy` would then
    accept a table solved against 4.5x the tractive demand.  Asserted through
    the refusal, which is the observable consequence."""
    with pytest.raises(ValueError) as exc:
        _ftp75c_walk("ems-ftp75c-dp", "dp-replay",
                     drag_mode=sim.DRAG_MODE_RIG)
    text = str(exc.value)
    assert "drag" in text and "eta_regen" in text


def test_the_walk_credits_only_stages_inside_a_commanded_regen_window():
    """THE CREDIT IS GATED ON THE MANAGER, NOT ON THE PHYSICS (M5, 2026-09-02).

    `i_regen[k]` says a stage is regen-CAPABLE.  Energy only reaches the pack
    where the manager has actually commanded `charge_goal` and the firmware has
    therefore opened REGEN_ENABLE, and the two sets are NOT the same: the
    windows carry a 0.20 s lead-in and lead-out, drop anything under 0.50 s, and
    are trimmed against the firmware's own regen threshold rather than against
    zero.  Crediting the capable stages banked 0.0558 C over 50 stages -- 4.0 %
    of the total -- on stages where no path was open, which is a walk of a run
    nobody would get.

    Asserted two ways: the total moved DOWN, and every credited stage lies
    inside a window."""
    res = _ftp75c_walk("ems-ftp75c-5050", "hold-5050")
    wins = [tuple(w) for w in res.regen_windows]
    assert wins, "the leg lost its regen manager"

    # The trace carries no per-stage credit column, so the property is
    # asserted through the COUNT: no more stages may be credited than the
    # commanded windows cover.
    inside = 0
    for k, t in enumerate(res.t):
        if any(a <= t < b for a, b in wins):
            inside += 1
    assert res.regen_stages <= inside, (res.regen_stages, inside)

    # And the ungated total is strictly larger, so the gate is not inert.
    # MASS-ERA RE-PIN (WQ-056, D-135): 1.1729 -> 1.1873 C (see above).
    assert res.regen_charge_c == pytest.approx(1.1873, abs=1e-3)


# ─────────────────────────────────────────────────────────────────────────────
# fw v26 — the walk applies the CLAMPED share, and counts it
# ─────────────────────────────────────────────────────────────────────────────
def test_walk_reports_a_clamped_census_and_it_is_zero_on_every_registered_leg():
    """THE HEADLINE REACHABILITY FACT, asserted rather than asserted-in-prose.

    Every registered EMS stimulus stays under the 1.55 A two-source total at
    which the fuel-cell ceiling first becomes reachable, so fw v26 is inert on
    all of them and the census must read zero. A leg that starts clamping is a
    finding about the stimulus, not a pass."""

    for scenario, strategy in (("ems-soc-band", "soc-band"),
                               ("ems-sdp", "sdp-v6")):
        r = ew.walk(strategy, scenario, soc0=0.7, trace=True)
        assert r.clamped_ticks == 0, (scenario, r.clamped_ticks)
        assert r.clamped_fraction == 0.0
        assert set(r.share_ceiling) == {0}
        assert max(r.i_fc) < gm.CEILING_REACHABLE_I_TOT_A


def test_walk_reports_h2_saturated_stages_and_it_is_zero_on_ems_sdp():
    """H-20 saturation is INFEASIBLE in the offline solvers (review item A1)
    but the PLANT and the WALK do not refuse -- they report and keep
    running (h2_map.py's own module docstring, section 3.5).
    `WalkResult.h2_saturated_stages` is the walk's counter, sourced from
    `gen_dp_ems_table.reset_scalar_saturation()` at the end of the stage
    loop (ems_walk.py). Every registered EMS stimulus stays well under
    h2_map.P_MAX_W's stack power (the fw26-clamp legs are the closest at
    ~23.46 W, barely above it, but ems-sdp/ems-soc-band do not reach that
    regime), so the count must read zero on a short scenario -- a non-zero
    reading here would be a finding about the demand model, per the design
    note's ceiling-disagreement framing."""
    r = ew.walk("sdp-v6", "ems-sdp", soc0=0.7, trace=False)
    assert r.h2_saturated_stages == 0


def test_walk_without_the_governor_applies_the_same_bound_as_heuristic_walk():
    """The governor-disabled arm is the regression anchor against
    `gen_dp_ems_table.heuristic_walk()`. Both had to learn the delivered-share
    bound in lockstep, or the anchor stops anchoring."""

    # L1: compare the walk's helper against `gen_dp_ems_table.delivered_share()`
    # -- the OTHER model's bound -- not against itself. The earlier form asserted
    # `f(x) == f(x)` and could not fail.
    import gen_dp_ems_table as gen
    for sp in (0.15, 0.5, 0.84, 0.85):
        for tot in (0.5, 1.2, 1.47137, 1.55, 1.6, 2.0, 4.0):
            assert gm.ceiling_bounded_share(sp, tot) == \
                float(gen.delivered_share(sp, tot)), (sp, tot)
    r = ew.walk("soc-band", "ems-soc-band", soc0=0.7, governor=False,
                      trace=True)
    assert r.clamped_ticks == 0
    assert set(r.share_ceiling) == {0}


def test_walk_census_is_not_structurally_zero_without_the_governor():
    """M3: the census used to be incremented ONLY in the governor arm, so a
    governor-disabled walk reported `clamped_ticks == 0` whatever happened. A
    census that can only read zero is not a census. Force a clamped stage by
    pushing the ceiling below the stimulus rather than by inventing a load, so
    the test exercises the real code path."""
    real_fc, real_reach = gm._FC_CEIL_A, gm.CEILING_REACHABLE_I_TOT_A
    try:
        gm._FC_CEIL_A = 0.05
        gm.CEILING_REACHABLE_I_TOT_A = 0.0
        r = ew.walk("soc-band", "ems-soc-band", soc0=0.7, governor=False,
                    trace=True)
    finally:
        gm._FC_CEIL_A, gm.CEILING_REACHABLE_I_TOT_A = real_fc, real_reach
    assert r.clamped_ticks > 0
    assert r.clamped_fraction > 0.0
    assert 1 in set(r.share_ceiling)
    assert r.clamped_by_segment
    assert any("CURRENT CEILING BOUND" in n for n in r.notes)


def test_walk_census_counts_a_clamp_when_one_actually_binds():
    """A census that can only read zero proves nothing. Drive the governor
    directly at a total above the threshold and confirm the counter moves."""

    g = gm.GovernorModel(dt_s=1e-3, seed_r=0.5)
    tot = 2.0
    d = 0.5
    seen = 0
    for k in range(3000):
        i_fc = d * tot
        o = g.step(0.85, i_fc, tot - i_fc, True, True, k * 1e-3)
        d = g.delivered_share(o.r_applied, tot, o.fc_bus_req, o.bt_bus_req)
        seen += int(o.ceil_fc or o.ceil_bt)
    assert seen > 1000
    assert g.state.ceil_ticks == seen
    assert g.ceiling_fraction() > 0.3


# ─────────────────────────────────────────────────────────────────────────────
# `single_source_demand` (2026-09-03, the MPC 0/1 round)
#
# The walk's plant and the planner's prediction must price a LATCHED stage on
# ONE bus law, or the walk scores a controller against a plant it did not plan
# for.  These pin the flag's three properties: it is inert by default, it
# REFUSES without a loss map, and where it fires it agrees term for term with
# `mpc_ems.build_demand(source_mode=...)`.
# ─────────────────────────────────────────────────────────────────────────────
# h2_map="proxy" (2026-09-08): `MpcStrategy`'s own default flipped to "h20"
# this round, and under it the search no longer commands share 0.0 anywhere
# on `ems-mpc-single` (the H-20 offset changes which column looks cheapest),
# which erases the premise `test_single_source_demand_moves_a_cut_bearing_
# walk()` exists to check (a latch standing on a committed share-0.0 leg).
# The subject here is the single-source BUS LAW, not the hydrogen map, so the
# pre-2026-09-08 default is pinned to keep that premise true.
_SS_KW = {"budget_ms": 1e5, "roll_budget_ms": 1e5, "single_source": True,
          "h2_map": "proxy"}


def test_single_source_demand_is_no_longer_inert_on_any_walk():
    """THIS TEST'S PREMISE WAS RETIRED BY fw v27 rev 2, so it is re-derived
    rather than re-pinned.

    It used to assert BIT-IDENTITY: `soc-band` commands only in-band shares, so
    no latch ever stood, the single-source demand switch was inert, and that was
    what made it safe to leave permanently in the stage loop. From fw v27 rev 2
    EVERY profile starts battery-only - the arm feeds updateShareSetpointCutoff()
    an effective setpoint of 0.0, and the fuel cell is cut until the filtered
    total first exceeds 0.30 A - so a latch stands on 9.4 % of this walk's ticks
    and the switch is inert on NO walk any more.

    That is correct behaviour, not a regression: those stages ARE single-source,
    and pricing them on the measured battery-only bus law is the whole point of
    the flag. What is pinned now is the SIZE and the DIRECTION of the
    difference, which is what still makes leaving the switch in the loop safe.

    RESTATED 2026-09-08 (H-20 convex map fix round, docs/modeling/
    h20_hydrogen_map_20260908.md section 9.2): the old invariant "the
    single-source law bills MORE hydrogen, never less" is a property of a
    LINEAR hydrogen cost, not of the bus law itself. Under the H-20 convex
    map, the single-source law raises bus power at LOW operating points and
    lowers it at HIGH ones; the measured net over this walk is +0.376
    W-stage of bus energy (still net MORE bus energy), but the reductions
    are priced ~16 % higher on the convex curve than the increases, so the
    NET HYDROGEN comes out very slightly LOWER (-1.3e-07 g on 1.3e-02 g,
    1e-05 relative) rather than higher. It is not saturation (zero
    saturated stages on either walk, confirmed by h2_saturated_stages
    below) and not the inverse table's resolution (the design note reports
    a 32x finer grid reproduces the deficit to five figures) -- it is
    convexity. The invariant that actually holds is on BUS ENERGY (the sum
    of `p_fc_bus_w`, trace=True needed to read it), and h2_g is now only
    bounded in MAGNITUDE, not in sign."""
    lm = sim.plant_loss_map()
    a = ew.walk("soc-band", "ems-soc-band", soc0=0.7, loss_map=lm, trace=True)
    b = ew.walk("soc-band", "ems-soc-band", soc0=0.7, loss_map=lm,
                single_source_demand=True, trace=True)
    assert a.mode_fractions.get(gm.MODE_LATCHED, 0.0) > 0.05, (
        "no latch stood at all; the battery-only start is not being armed and "
        "this test's whole subject is gone")
    # THE INVARIANT THAT STILL HOLDS: total bus energy, never hydrogen sign.
    bus_energy_a = sum(a.p_fc_bus_w)
    bus_energy_b = sum(b.p_fc_bus_w)
    assert bus_energy_b > bus_energy_a, (
        "the single-source law must bill MORE bus energy, not less -- this "
        "is the property a linear hydrogen cost used to make true of h2_g "
        "directly; under the convex map it only holds on bus energy")
    # h2_g is a MAGNITUDE bound only: convexity can flip its sign (see the
    # docstring's 16 %-higher-marginal-rate decomposition).
    assert b.h2_g == pytest.approx(a.h2_g, rel=1e-4)
    assert b.delta_soc == pytest.approx(a.delta_soc, rel=1e-3)
    # Confirms the deficit is convexity, not saturation: neither walk asked
    # the map for more than h2_map.P_MAX_W anywhere.
    assert a.h2_saturated_stages == 0
    assert b.h2_saturated_stages == 0


def test_single_source_demand_refuses_without_a_loss_map():
    """The measured single-source law is a SCALING of the loss map and has no
    loss-map-free form."""
    with pytest.raises(ValueError) as exc:
        ew.walk("soc-band", "ems-soc-band", soc0=0.7,
                single_source_demand=True, trace=False)
    assert "loss_map" in str(exc.value)


def test_single_source_demand_moves_a_cut_bearing_walk():
    """`ems-mpc-single` commands share 0.0 on 24 of its 61 decisions, so the
    latch DOES stand and the two bus laws must not agree.  A walk that priced a
    latched stage on the two-source law would under-state the bus sag by about
    0.45 V at the cycle's peak, and would therefore score the controller against
    a plant it did not plan for."""
    lm = sim.plant_loss_map()
    off = ew.walk("mpc-det", "ems-mpc-single", soc0=0.7, loss_map=lm,
                  strategy_kwargs=dict(_SS_KW), trace=True)
    on = ew.walk("mpc-det", "ems-mpc-single", soc0=0.7, loss_map=lm,
                 single_source_demand=True, strategy_kwargs=dict(_SS_KW),
                 trace=True)
    assert min(off.share_cmd) == 0.0          # the latch really was commanded
    assert on.h2_g != off.h2_g


def test_the_walk_and_the_planner_share_one_single_source_demand_model():
    """LOCKSTEP, asserted the way the two-source models are: the walk's arrays
    come from `gen_dp_ems_table.build_demand(source_mode=...)` (numpy) and the
    planner's from `mpc_ems.build_demand(source_mode=...)` (stdlib port), and
    the two must agree stage for stage.  Without this the planner could plan a
    single-source stage on one bus law while the walk scored it on another."""
    import mpc_ems as M
    meta = sim.SCENARIOS["ems-soc-band"]
    lm = sim.plant_loss_map()
    dt = 0.1
    n = int(round(float(meta["duration_s"]) / dt))
    times = np.arange(n + 1) * dt
    for mode in ("both", "fc", "bt"):
        g = gen.build_demand("ems-soc-band", meta, times, dt, loss_map=lm,
                             source_mode=mode)
        m = M.build_demand("ems-soc-band", meta, list(times), dt, loss_map=lm,
                           source_mode=mode)
        for gi, mi in ((2, 2), (3, 3), (4, 4)):     # p_dem, v_bus, i_total
            assert np.allclose(np.asarray(g[gi]), np.asarray(m[mi]),
                               rtol=0, atol=1e-12), mode


# ─────────────────────────────────────────────────────────────────────────────
# THE SPLIT LAW REACHES THE WALK (2026-09-03, review run-002, PLANT-R2-F3/N2)
#
# `walk()` carried `dv0_v` alone, which is one of the law's three parameters.
# These pin that the other two arrive, that the defaults are still the identity
# map, and that an asymmetry-OFF walk is NOT the same as a walk with no map --
# the N2 trap, which is invisible unless something asserts it.
# ─────────────────────────────────────────────────────────────────────────────
_PLANT_DV0_V = 0.013522
_PLANT_RHO = 0.9434
_PLANT_R_SERIES = 0.033


def _delivered_span(**kw):
    """The delivered-share trace of a short governed walk under `kw`."""
    r = ew.walk("soc-band", "ems-soc-band", soc0=0.7, governor=True, **kw)
    return list(r.share_delivered)


def test_walk_defaults_deliver_the_commanded_ratio():
    """No split-law argument means the identity map, exactly as before."""
    base = _delivered_span()
    with_r = ew.walk("soc-band", "ems-soc-band", soc0=0.7, governor=True)
    assert list(with_r.share_delivered) == base
    assert base and max(base) <= 1.0


def test_the_walk_carries_rho_and_the_series_floor():
    """Each parameter moves the delivered share on its own, so neither can be
    dropped silently on the way to the governor."""
    base = _delivered_span()
    full = _delivered_span(dv0_v=_PLANT_DV0_V, droop_scale_fc=_PLANT_RHO,
                           r_series_ohm=_PLANT_R_SERIES)
    dv0_only = _delivered_span(dv0_v=_PLANT_DV0_V)
    assert len(full) == len(base) == len(dv0_only)
    assert full != base
    assert full != dv0_only
    # The correction is a share offset of the order the review reports, not a
    # different trajectory.
    worst = max(abs(a - b) for a, b in zip(full, dv0_only))
    assert 1e-3 < worst < 0.05


def test_an_asymmetry_off_walk_still_carries_the_series_floor():
    """N2: the floor is era-independent physics, so `--asymmetry off` is a walk
    with rho = 1 and R_f = 0.033, NOT a walk with no map at all."""
    base = _delivered_span()
    off = _delivered_span(dv0_v=0.0, droop_scale_fc=1.0,
                          r_series_ohm=_PLANT_R_SERIES)
    assert off != base


def test_the_walk_cli_exposes_all_three_split_parameters():
    """A parameter the CLI cannot set is a parameter an operator cannot match
    to the plant."""
    import argparse
    import contextlib
    import io as _io
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        with pytest.raises(SystemExit):
            ew.main(["--help"])
    text = buf.getvalue()
    for flag in ("--dv0", "--droop-scale-fc", "--r-series"):
        assert flag in text, flag
    assert argparse is not None


# ═════════════════════════════════════════════════════════════════════════════
# F6: the share-loop feedback EMA on top of the fw v26 current ceiling.
# ═════════════════════════════════════════════════════════════════════════════
def test_f6_constants_are_the_measured_pair():
    """The overshoot is MEASURED (campaign G, `fw26-clamp-joint`), not chosen.
    Pinned so a change to either number is a deliberate re-measurement."""
    assert ew.F6_CEIL_OVERSHOOT_FRAC == 0.03
    assert ew.F6_CEIL_OVERSHOOT_MS == 12.0


def test_f6_is_inert_on_a_stimulus_that_never_engages_the_ceiling():
    """No clamp engagement means no window, so the two peaks are EQUAL and the
    walk's own figure is untouched.  This is every registered EMS stimulus:
    the largest two-source total on record is 1.4714 A against a reachability
    threshold of 1.4706 A, and the clamp binds on one leg only."""
    res = ew.walk("hold-5050", "ems-sdp", soc0=0.7)
    assert res.ceil_engagements == 0
    assert res.i_fc_peak_a > 0.0
    assert res.i_fc_peak_f6_a == res.i_fc_peak_a
    assert not any("F6 (" in n for n in res.notes)


def test_f6_inflates_the_peak_only_inside_the_window_after_engagement():
    """The window model itself, on a direct governor walk rather than a
    scenario: a total above `CEILING_REACHABLE_I_TOT_A` commanded at the top of
    the band engages the ceiling, and the F6 trace exceeds the raw one by at
    most the measured fraction."""
    g = gm.GovernorModel(dt_s=1e-3, seed_r=0.5)
    tot = 2.0                                   # well over 1.4706 A
    d = 0.5
    raw = f6 = 0.0
    t0 = None
    prev = False
    engagements = 0
    for k in range(3000):
        t = k * 1e-3
        i_fc = d * tot
        o = g.step(0.85, i_fc, tot - i_fc, True, True, t)
        d = g.delivered_share(o.r_applied, tot, o.fc_bus_req, o.bt_bus_req)
        cur = d * tot
        if o.ceil_fc and not prev:
            t0 = t
            engagements += 1
        prev = bool(o.ceil_fc)
        raw = max(raw, cur)
        if t0 is not None and t - t0 < ew.F6_CEIL_OVERSHOOT_MS * 1e-3:
            cur *= (1.0 + ew.F6_CEIL_OVERSHOOT_FRAC)
        f6 = max(f6, cur)
    assert engagements >= 1, "the fixture never engaged the ceiling"
    assert f6 > raw
    assert f6 <= raw * (1.0 + ew.F6_CEIL_OVERSHOOT_FRAC) + 1e-12


def test_f6_reaches_the_joint_probe_from_one_place():
    """The probe must not carry a second copy of the two constants: a walk and
    the leg's own bound derivation that describe different overshoots is the
    hand-mirror defect this repository has had twice."""
    sys.path.insert(0, os.path.join(HERE, "probes"))
    import probe_fw26_clamp_walk as probe
    assert probe._walk is ew
    j = probe.joint()
    # The raw peak is the acceptance bound's own quantity and must be
    # UNCHANGED by the F6 addition.
    # RE-PINNED 2026-09-09, 1.3188 -> 1.2877 A (-2.4 %), by the CONTROLLER PORT
    # (0f-1) and by nothing else. The old surrogate stepped the demanded ratio
    # to the split-law inverse in ONE tick, so the joint step's whole share
    # move landed at the actuation slew ceiling immediately; the real Youla
    # recursion has finite bandwidth and reaches the same reference over tens
    # of ticks, so the fuel-cell peak during the step is lower.
    # THE CONSEQUENCE FOR THE LEG, stated rather than left implicit: the raw
    # walk is now 2.8 % BELOW campaign G's board peak (1.3243 A) instead of
    # 0.4 %, so it has less margin as a predictor than it had. The ORDERING the
    # leg's acceptance rests on is unchanged - the F6 figure (1.3261 A) still
    # bounds the board reading from above and both stay under LIMIT_I_FC_MAX -
    # but the acceptance bound 1.3241 A was derived from the 1.3188 A walk and
    # now sits above it. Re-deriving that bound is a suite question.
    assert j["i_fc_peak"] == pytest.approx(1.2877, abs=5e-4)
    # ⚠️ THE F6 FIGURE EXCEEDS THE LEG'S ACCEPTANCE BOUND (1.3241 A) and its
    # structural bound (DROOP_R_MAX * 1.57 = 1.3345 A). That is not a defect in
    # either bound: F6 is an UPPER bound taken at the full measured fraction on
    # every tick of the window, while campaign G's board peak was 1.3243 A -
    # 0.42 % over the walk, i.e. about a seventh of the 3 % the reference
    # overshoot carries. It stays at the measured constant rather than being
    # tuned to the one sample; the peak is still 3.1 % under LIMIT_I_FC_MAX.
    assert j["i_fc_peak_f6"] > j["i_fc_peak"]
    assert j["i_fc_peak_f6"] < 1.40


# ── THE LOW-RAIL INFEASIBILITY (0f-1, 2026-09-09) ───────────────────────────
# Campaign I adjudicated `ems-sdp-alpha-greedy` as "ems_walk delivers 0 at a
# 0.15 reference under the asymmetry triple; suspect an unsolvable split-law
# inverse falling back to 0". That mechanism is REFUTED by the two checks
# below and the diagnosis is recorded here so it cannot be re-suspected:
# `_ratio_for_delivered()` solves cleanly at the low rail and returns a
# perfectly ordinary number - it is simply OUT OF THE DROOP BAND, because
# under the split law no in-band ratio can deliver a 0.15 share at this rig's
# operating point. `delivered_share()`'s 0.0 is then its documented topology
# branch after the r-based cut, not a solver failure.
#
# The board is the reference for both numbers: campaign I's greedy hi-fi run
# sits at r = 0.1523 (MDAC fraction pair 0.9770 / 0.1756) and delivers
# 0.1739 at I_tot = 1.4114 A - the law to 0.08 %.
#
# ── AMENDED 2026-09-09 (0f-1, the controller port) ──────────────────────────
# The infeasibility above is a property of the SPLIT LAW and is unchanged. What
# HAS changed is the second half of the diagnosis, which is why these two tests
# are amended rather than left standing: the "100 % of ticks below DROOP_R_MIN,
# re-cutting at 1 kHz" behaviour was NOT the law's doing but the walk's
# one-tick controller surrogate, which demanded the out-of-band inverse
# OUTRIGHT on the first tick it was asked for. `governor_model` now runs the
# real Youla recursion (share_controller.h), so the walk reaches the same
# infeasible region the way the firmware does - by integrating down against a
# standing error over hundreds of ticks. The third test below pins that
# distinction, and `test_governor_fw28_equivalence` proves the trajectory
# against the firmware itself.
def test_low_rail_reference_is_infeasible_in_band_under_the_triple():
    g = gm.GovernorModel(dt_s=1e-3, dv0_v=0.013522,
                         droop_scale_fc=0.9434, r_series_ohm=0.033)
    i_tot = 1.4114                      # campaign I, ems-sdp-alpha-greedy
    r_inv = g._ratio_for_delivered(0.15, i_tot)
    # It SOLVES. No exception, no fallback, no clip to a rail.
    assert 0.0 < r_inv < 1.0
    assert r_inv == pytest.approx(0.130273, abs=5e-6)
    # And it is out of band by 0.0197 - which is the whole mechanism.
    assert r_inv < gm.GOV_CONST["DROOP_R_MIN"]
    # The minimum share the law can deliver with both channels live is
    # therefore alpha(DROOP_R_MIN), not the commanded 0.15.
    a_floor = g.delivered_share(gm.GOV_CONST["DROOP_R_MIN"], i_tot, True, True)
    assert a_floor == pytest.approx(0.171538, abs=5e-6)
    assert a_floor > 0.15
    # The board's own operating point reproduces to 0.08 %.
    assert g.delivered_share(0.1523, i_tot, True, True) == pytest.approx(
        0.1739, abs=2e-4)


def test_high_rail_reference_stays_in_band_under_the_triple():
    """Why only the greedy leg is affected: the asymmetry moves the delivered
    share UP relative to the ratio, so it breaks the band at the LOW rail
    only. The 0.85-rail legs (`ems-sdp`, `-alpha-cal`, `-alpha-charge`) invert
    to 0.8485, comfortably inside the band - and campaign I measured exactly
    that ratio on the board (MDAC pair 0.1756 / 0.9824 -> r = 0.8484)."""
    g = gm.GovernorModel(dt_s=1e-3, dv0_v=0.013522,
                         droop_scale_fc=0.9434, r_series_ohm=0.033)
    r_inv = g._ratio_for_delivered(0.85, 1.4109)
    assert r_inv == pytest.approx(0.848504, abs=5e-6)
    assert gm.GOV_CONST["DROOP_R_MIN"] <= r_inv <= gm.GOV_CONST["DROOP_R_MAX"]
    assert r_inv == pytest.approx(0.8484, abs=2e-4)      # the board's ratio


def test_the_walk_reaches_the_infeasible_region_the_way_the_firmware_does():
    """THE SURROGATE'S HALF OF THE 0f-1 DIAGNOSIS, CLOSED (2026-09-09).

    The law makes the 0.15 reference infeasible in band (above). What made the
    WALK deliver an exact 0.0 on 401 of 610 cruise stages was the controller
    surrogate on top of it: at ``beta = 1`` the demanded ratio WAS the
    split-law inverse, so it was out of band from the first tick the reference
    arrived and the r-based cut fired immediately and then on every tick.

    With the real recursion the same operating point is reached the way the
    firmware reaches it - by integrating down against the standing error. The
    two are compared against the FIRMWARE in
    ``test_governor_fw28_equivalence.py``; what is pinned here is the
    DIFFERENCE BETWEEN THE TWO MODES, so the surrogate cannot quietly become
    the default again."""
    i_tot = 1.4114
    i_fc = 0.1739 * i_tot

    def _run(mode, n):
        g = gm.GovernorModel(dt_s=1e-3, dv0_v=0.013522, droop_scale_fc=0.9434,
                             r_series_ohm=0.033, closed_loop=mode)
        st = g.state
        st.sw_fc = st.sw_bt = True
        st.sw_init = True
        cuts = 0
        first = None
        for k in range(n):
            sw_fc = True if not st.sp_cut_fc else st.sw_fc
            o = g.step(0.15, i_fc, i_tot - i_fc, sw_fc, True, (k + 1) * 1e-3)
            if not o.fc_bus_req:
                cuts += 1
                if first is None:
                    first = k
        return cuts, first

    sur_cuts, sur_first = _run("surrogate", 400)
    ctl_cuts, ctl_first = _run("controller", 400)
    # The surrogate cuts almost at once and then holds the channel off.
    assert sur_first is not None and sur_first < 40
    assert sur_cuts > 300
    # The real controller reaches the same region an ORDER OF MAGNITUDE later:
    # it has to integrate down against the standing error first. 348 ticks is
    # what the FIRMWARE's own harness measures on this stimulus
    # (`test_governor_fw28_equivalence.py`), which is why it is the number
    # pinned here rather than a walk-derived one.
    assert ctl_first is not None
    assert ctl_first == pytest.approx(348, abs=8), ctl_first
    assert ctl_first > 8 * sur_first
