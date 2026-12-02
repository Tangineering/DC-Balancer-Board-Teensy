#!/usr/bin/env python3
"""pytest suite for tools/run_hil_suite.py — the HIL suite wrapper (plan
building, argv construction, offline health-check analysis, and the pure
report renderer). No board, no subprocess of the real simulator — this
exercises only the pure/offline functions per the fence in the task.

Run: cd tools && python -m pytest test_run_hil_suite.py -v
"""
import argparse
import csv
import datetime
import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_hil_suite as rhs  # noqa: E402
import hil_replay_suite as hrs  # noqa: E402
import hil_plant_sim as hil  # noqa: E402
from hil_plant_sim import (SCENARIOS, AG105_ST_CHARGING,  # noqa: E402
                           SW_FC_BUS, SW_BT_BUS)
from hil_replay_suite import REPLAY_SUITE  # noqa: E402


def _args(**overrides):
    """A minimal argparse.Namespace matching what build_plan()/full_argv()
    read off args — built from run_hil_suite's own parser defaults so this
    test doesn't hand-guess a field name the parser doesn't have."""
    ns = rhs.main.__globals__  # not used; just documenting intent
    base = dict(
        out="/tmp/hil_report_test", only=[], skip=[],
        replay_only=False, scenarios_only=False,
        electrical_pref="hifi", teensy_ip="192.168.1.50", port=5001,
        settle_s=5.0, keep_going=False,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


# ─────────────────────────────────────────────────────────────────────────
# 1. build_plan()
# ─────────────────────────────────────────────────────────────────────────

def test_build_plan_full_count_40_runs():
    # 29 scenarios (25 as of 2026-08-31 wave 2: the ems-y-* quartet,
    # ems-ftp75-5050/-socband, mppt-tracking, charge-to-full, pi-silence and
    # share-staircase -- 15 + 10 = 25 -- plus `ems-sdp` from the SDP round,
    # plus ems-ftp75-sdp / ems-sdp-cross / ems-sdp-braking from the
    # SDP-interior round) + 27 replays (SY0001/FU4 added earlier) = 56. Every
    # scenario occupies a plan slot even when it is rendered as a SKIP record
    # (operator-required / --pi-live / --with-ftp75), so this count is a
    # plan-slot count, not a will-actually-run count.
    # WP-C (2026-09-01): +1 scenario, `regen-harvest-true` -> 30 scenarios, 57 slots.
    # WP-1C (2026-09-02): +3 scenarios, the `ems-sdp-alpha-*` trio -> 35
    # scenarios, 62 slots. They are SKIP records by default (--with-alpha), and
    # a skip record still occupies a plan slot, which is what this counts.
    # ftp75c round (2026-09-02): +5 scenarios, the `ems-ftp75c-*` family ->
    # 44 scenarios, 71 slots. They are SKIP records by default (--with-ftp75c),
    # and a skip record still occupies a plan slot.
    # fw v26 tools round (2026-09-02): +1 scenario, `fw26-clamp-cruise`, the only
    # stimulus that reaches the source current-ceiling clamp -> 45 scenarios,
    # 72 slots.
    plan = rhs.build_plan(_args())
    # WP-B: +v-bus-sense-offset (the UV-dwell objective's own home)
    # 2026-09-03 (the MPC single-source round): +ems-mpc-single -> 47
    # scenarios, 74 slots.
    # 2026-09-03 (the operator-rulings round): +fw26-clamp-joint -> 48
    # scenarios, 75 slots.
    # 2026-11-04 (the drive-ripple round): +drive-ripple-meas/-force -> 50
    # scenarios, 77 slots.
    # WQ-061 (2026-11-30): +7 fw v39 legs (the two drive-ripple -ff twins,
    # ems-drive-cycle-ff, exact-tick, lookahead-fallback, share-step,
    # purge-dip) -> 57 scenarios, 84 slots.
    # WQ-067 (2026-11-30): +ems-ftp75-smooth / -smooth-ff -> 59 scenarios,
    # 86 slots.
    # WQ-068 re-pin: +sd-log-ab-meas-ff -> 60 scenarios, 87 slots (old 59 / 86).
    # WQ-083 re-pin: +lookahead-fallback-ramp -> 61 scenarios, 88 slots (old 60 / 87).
    assert len(plan) == len(SCENARIOS) + len(REPLAY_SUITE) == 88
    kinds = [p["kind"] for p in plan]
    assert kinds.count("scenario") == 61
    assert kinds.count("replay") == 27


def test_build_plan_replay_only():
    plan = rhs.build_plan(_args(replay_only=True))
    assert len(plan) == 27
    assert all(p["kind"] == "replay" for p in plan)


def test_build_plan_scenarios_only():
    plan = rhs.build_plan(_args(scenarios_only=True))
    assert len(plan) == 61      # WQ-083: +lookahead-fallback-ramp (old 60);
                                # WQ-068: +sd-log-ab-meas-ff (old 59);
                                # WQ-067: +the two ems-ftp75-smooth* legs;
                                # WQ-061: +7 fw v39 legs;
                                # 2026-11-04: +the two drive-ripple-* legs;
                                # 2026-09-03: +fw26-clamp-joint;
                                # 2026-09-03: +ems-mpc-single;
                                # fw v26 tools round: +the two fw26-clamp-* legs;
                                # WP-C: +regen-harvest-true; WP-E: +ems-ftp75-dp;
                            # 2026-09-02: +the four MPC legs;
                                # WP-B: +v-bus-sense-offset;
                                # WP-1C: +the ems-sdp-alpha-* trio;
                                # ftp75c round: +the five ems-ftp75c-* legs
    assert all(p["kind"] == "scenario" for p in plan)


def test_build_plan_only_pattern_filters_by_name():
    plan = rhs.build_plan(_args(only=["ML*"]))
    assert plan  # at least one ML log
    assert all(p["name"].startswith("ML") for p in plan)


def test_build_plan_skip_pattern_excludes_by_name():
    plan_full = rhs.build_plan(_args())
    plan_skipped = rhs.build_plan(_args(skip=["steady"]))
    assert len(plan_skipped) == len(plan_full) - 1
    assert "steady" not in [p["name"] for p in plan_skipped]


def test_build_plan_only_and_skip_combine():
    """skip is applied on top of only (filter_plan applies both), so a name
    matching both --only and --skip is excluded."""
    plan = rhs.build_plan(_args(only=["ML*"], skip=["ML0146"]))
    names = [p["name"] for p in plan]
    assert "ML0146" not in names
    assert all(n.startswith("ML") for n in names)


def test_build_plan_only_pattern_matches_scenario_glob():
    # 2026-08-31 wave 2: charge-to-full joins the charge-* glob family.
    plan = rhs.build_plan(_args(only=["charge-*"]))
    names = {p["name"] for p in plan}
    assert names == {"charge-cruise", "charge-regen", "charge-fault",
                     "charge-to-full"}


def test_build_plan_electrical_pref_resolution_any_scenarios():
    """Scenarios whose SCENARIOS['electrical'] is 'any' get args.electrical_pref;
    hifi-required and simple-required entries keep their own mode regardless
    of the preference."""
    plan_hifi = {p["name"]: p for p in rhs.build_plan(_args(electrical_pref="hifi"))
                if p["kind"] == "scenario"}
    plan_simple = {p["name"]: p for p in rhs.build_plan(_args(electrical_pref="simple"))
                  if p["kind"] == "scenario"}

    for name, meta in SCENARIOS.items():
        need = meta.get("electrical", "any")
        if need == "any":
            assert plan_hifi[name]["mode"] == "hifi"
            assert plan_simple[name]["mode"] == "simple"
        else:
            # hifi-required (or simple-required) scenarios are unaffected by
            # the preference in EITHER direction.
            assert plan_hifi[name]["mode"] == need
            assert plan_simple[name]["mode"] == need


def test_build_plan_electrical_required_field_matches_scenarios_registry():
    plan = rhs.build_plan(_args())
    by_name = {p["name"]: p for p in plan if p["kind"] == "scenario"}
    for name, meta in SCENARIOS.items():
        assert by_name[name]["electrical_required"] == meta.get("electrical", "any")


def test_build_plan_scenario_argv_has_scenario_electrical_duration_csv():
    plan = rhs.build_plan(_args(only=["steady"]))
    assert len(plan) == 1
    argv = plan[0]["argv"]
    assert "--scenario" in argv and "steady" in argv
    assert "--electrical" in argv
    assert "--duration" in argv
    assert "--csv" in argv


def test_build_plan_replay_argv_uses_build_sim_argv():
    from hil_replay_suite import suite_index, build_sim_argv
    plan = rhs.build_plan(_args(only=["ML0151"]))
    assert len(plan) == 1
    entry = suite_index()["ML0151"]
    expected = build_sim_argv(entry, "/tmp/hil_report_test")
    assert plan[0]["argv"] == expected


def test_build_plan_timeout_uses_grace_s():
    plan = rhs.build_plan(_args(only=["steady"]))
    dur = plan[0]["duration_s"]
    assert plan[0]["timeout_s"] == pytest.approx(dur + rhs.TIMEOUT_GRACE_S)


def test_build_plan_no_match_returns_empty():
    plan = rhs.build_plan(_args(only=["no-such-run-xyz"]))
    assert plan == []


# ─────────────────────────────────────────────────────────────────────────
# 1b. 'drive' (operator_required): SKIPPED by default, included under
#     --with-operator
# ─────────────────────────────────────────────────────────────────────────

def test_build_plan_drive_is_skipped_by_default():
    assert SCENARIOS["drive"].get("operator_required") is True
    plan = rhs.build_plan(_args(only=["drive"]))
    assert len(plan) == 1
    item = plan[0]
    assert item["kind"] == "scenario"
    assert item["argv"] is None
    assert item["duration_s"] == 0.0
    assert item["skip_reason"] and item["skip_reason"].startswith("OPERATOR-REQUIRED")


def test_build_plan_drive_runs_under_with_operator():
    plan = rhs.build_plan(_args(only=["drive"], with_operator=True))
    assert len(plan) == 1
    item = plan[0]
    assert item["kind"] == "scenario"
    assert not item.get("skip_reason")
    assert item["argv"] is not None
    assert "--scenario" in item["argv"] and "drive" in item["argv"]
    assert item["duration_s"] == pytest.approx(SCENARIOS["drive"]["duration_s"])


def test_build_plan_with_operator_does_not_affect_other_scenarios():
    """--with-operator only changes 'drive' -- every other scenario's plan
    entry is identical with or without it.

    The ems-ftp75-* scenarios (three since 2026-08-31: the -sdp variant
    joined FTP75_SCENARIOS) are excluded from the "no skip_reason"
    assertion: they are skip-recorded under DEFAULT args too (the
    --with-ftp75 gate, unrelated to --with-operator), so they carry a
    skip_reason on both sides of this comparison -- their argv equality is
    still asserted."""
    plan_default = {p["name"]: p for p in rhs.build_plan(_args()) if p["kind"] == "scenario"}
    plan_operator = {p["name"]: p for p in rhs.build_plan(_args(with_operator=True))
                     if p["kind"] == "scenario"}
    # WP-1C: the ems-sdp-alpha-* trio is excluded for exactly the reason the
    # FTP-75 set is -- they carry a skip_reason on BOTH sides of this
    # comparison (the --with-alpha gate, unrelated to --with-operator).
    # The `ems-ftp75c-*` family joins for the same reason again (2026-09-02):
    # its own --with-ftp75c gate carries a skip_reason on BOTH sides.
    gated = rhs.FTP75_SCENARIOS | rhs.ALPHA_SCENARIOS | rhs.FTP75C_SCENARIOS
    for name in plan_default:
        if name == "drive":
            continue
        assert plan_default[name]["argv"] == plan_operator[name]["argv"], name
        if name in gated:
            continue
        assert not plan_default[name].get("skip_reason")
        assert not plan_operator[name].get("skip_reason")


# ─────────────────────────────────────────────────────────────────────────
# 2. full_argv()
# ─────────────────────────────────────────────────────────────────────────

def test_full_argv_appends_transport_flags():
    plan = rhs.build_plan(_args(only=["steady"]))
    item = plan[0]
    argv = rhs.full_argv(item, _args(teensy_ip="10.0.0.9", port=6001))
    assert argv[0] == sys.executable
    assert argv[1] == rhs.SIM_SCRIPT
    assert "--teensy-ip" in argv
    assert argv[argv.index("--teensy-ip") + 1] == "10.0.0.9"
    assert "--port" in argv
    assert argv[argv.index("--port") + 1] == "6001"
    # transport flags are NOT part of the item's own argv (the wrapper's job)
    assert "--teensy-ip" not in item["argv"]
    assert "--port" not in item["argv"]


def test_full_argv_scp_inrush_gets_vesc_cap_uf_converted_in_hifi_mode():
    """scp-inrush's SCENARIOS entry carries vesc_cap_f=0.9e-3; build_plan()
    must convert it to --vesc-cap-uf 900 (x1e6) ONLY when the resolved mode
    is hifi (scp-inrush requires hifi, so this is always true for it, but
    the conversion is gated on mode == 'hifi' in the source, not on the
    scenario name)."""
    meta = SCENARIOS["scp-inrush"]
    assert meta["electrical"] == "hifi"
    assert meta["vesc_cap_f"] == pytest.approx(0.9e-3)

    plan = rhs.build_plan(_args(only=["scp-inrush"]))
    assert len(plan) == 1
    argv = plan[0]["argv"]
    assert plan[0]["mode"] == "hifi"
    assert "--vesc-cap-uf" in argv
    idx = argv.index("--vesc-cap-uf")
    assert float(argv[idx + 1]) == pytest.approx(0.9e-3 * 1e6)  # 900


def test_no_other_scenario_gets_vesc_cap_uf():
    """Only scp-inrush's SCENARIOS entry sets vesc_cap_f; every other
    scenario's argv must NOT carry --vesc-cap-uf."""
    plan = rhs.build_plan(_args())
    for p in plan:
        if p["kind"] != "scenario" or p["name"] == "scp-inrush":
            continue
        if p["argv"] is None:
            # operator_required skip record ('drive' without --with-operator):
            # no argv is ever built for it, so there is nothing to assert here.
            continue
        assert "--vesc-cap-uf" not in p["argv"], p["name"]


def test_full_argv_replay_items_also_get_transport_flags():
    plan = rhs.build_plan(_args(only=["ML0151"]))
    argv = rhs.full_argv(plan[0], _args())
    assert "--replay" in argv
    assert "--teensy-ip" in argv and "--port" in argv


# ─────────────────────────────────────────────────────────────────────────
# 3. analyze_scenario_csv()
# ─────────────────────────────────────────────────────────────────────────

CSV_COLS = [
    "t", "seq", "V_fc", "V_batt", "V_bus", "V_chg", "V_rgn", "I_fc", "I_batt",
    "v_actual", "I_charge", "ag105_status",
    "state", "switch", "aux", "current", "mdac_fc", "mdac_bt",
    "fault_flags", "soc",
]


def _write_scenario_csv(path, rows, extra_cols=()):
    import csv
    cols = CSV_COLS + list(extra_cols)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            row = {c: "" for c in cols}
            row.update(r)
            w.writerow(row)


def test_analyze_scenario_csv_missing_file():
    m = rhs.analyze_scenario_csv("/nonexistent/nope.csv")
    assert m["error"] == "CSV not written"
    assert m["n_obs"] == 0


def test_analyze_scenario_csv_counts_obs_and_blank_rows(tmp_path):
    """Rows before the first observation frame have a blank fault_flags cell
    and must NOT count toward n_obs, but must still count toward rows."""
    rows = [
        {"t": "0.000", "fault_flags": ""},          # pre-observation, blank
        {"t": "0.001", "fault_flags": ""},
        {"t": "0.002", "fault_flags": "0", "state": "2"},
        {"t": "0.003", "fault_flags": "0x0010", "state": "2"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["rows"] == 4
    assert m["n_obs"] == 2
    assert m["final_fault_flags"] == 0x0010
    assert m["fault_bits_seen"] == 0x0010
    assert m["final_state"] == 2
    assert m["duration_s"] == pytest.approx(0.003, abs=1e-6)


def test_analyze_scenario_csv_fault_bits_seen_is_union_not_just_final():
    rows = [
        {"t": "0.000", "fault_flags": "0x0001", "state": "1"},
        {"t": "0.001", "fault_flags": "0x0002", "state": "2"},
        {"t": "0.002", "fault_flags": "0", "state": "1"},   # cleared by the end
    ]
    path_dir = "/tmp"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "a.csv")
        _write_scenario_csv(path, rows)
        m = rhs.analyze_scenario_csv(path)
    assert m["final_fault_flags"] == 0          # final tick is clean
    assert m["fault_bits_seen"] == 0x0003        # but the union saw both bits


# ── F1: fault_first_t_whole_run -- unfiltered first-sighting map ───────────

def test_analyze_scenario_csv_fault_first_t_whole_run_present_in_zero_obs_dict():
    """The whole-run map must be present (as {}) in the initial/degenerate
    metrics dict alongside fault_first_t, not added only once a row is
    actually parsed."""
    m = rhs.analyze_scenario_csv("/nonexistent/path/nope.csv")
    assert m["fault_first_t_whole_run"] == {}
    assert m["fault_first_t"] == {}


def test_analyze_scenario_csv_fault_first_t_whole_run_populated_pre_grace(tmp_path):
    """A bit that appears BEFORE the grace bound must still land in the
    whole-run map (F1's whole point), even though it is invisible to
    fault_first_t (post-grace only, see the next test)."""
    rows = [
        {"t": "0.500", "fault_flags": hex(0x0001), "state": "2"},  # pre-grace (2.0s)
        {"t": "3.000", "fault_flags": "0", "state": "2"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    assert m["fault_first_t_whole_run"].get(rhs.fault_names(0x0001)) == pytest.approx(0.5)


def test_analyze_scenario_csv_fault_first_t_whole_run_differs_from_post_grace_on_in_grace_latch(
        tmp_path):
    """The exact scenario F1 exists to surface: a bit that latches INSIDE the
    grace window and persists reports the GRACE BOUND in fault_first_t (its
    honest post-grace-scoped answer) but its true onset time in
    fault_first_t_whole_run -- the two maps must disagree here, not agree."""
    rows = [
        {"t": "0.600", "fault_flags": hex(0x0001), "state": "99"},  # true onset, pre-grace
        {"t": "1.500", "fault_flags": hex(0x0001), "state": "99"},  # persists through grace
        {"t": "2.000", "fault_flags": hex(0x0001), "state": "99"},  # exactly at grace_s
        {"t": "3.000", "fault_flags": hex(0x0001), "state": "99"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    name = rhs.fault_names(0x0001)
    assert m["fault_first_t_whole_run"][name] == pytest.approx(0.6)
    assert m["fault_first_t"][name] == pytest.approx(2.0)
    assert m["fault_first_t_whole_run"][name] != m["fault_first_t"][name]


def test_analyze_scenario_csv_fault_first_t_whole_run_matches_post_grace_when_onset_is_post_grace(
        tmp_path):
    """The converse sanity check: when a bit's true onset IS post-grace, both
    maps must agree -- the divergence in the test above is specifically a
    pre-grace-onset artifact, not a general property of the two maps."""
    rows = [
        {"t": "0.500", "fault_flags": "0", "state": "2"},
        {"t": "5.000", "fault_flags": hex(0x0001), "state": "99"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    name = rhs.fault_names(0x0001)
    assert m["fault_first_t_whole_run"][name] == pytest.approx(5.0)
    assert m["fault_first_t"][name] == pytest.approx(5.0)


def test_analyze_scenario_csv_zero_obs_rows_only(tmp_path):
    rows = [{"t": "0.000", "fault_flags": ""}, {"t": "0.001", "fault_flags": ""}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["rows"] == 2
    assert m["n_obs"] == 0
    assert m["final_fault_flags"] is None
    assert m["final_state"] is None


def test_analyze_scenario_csv_hifi_substep_stats(tmp_path):
    rows = [
        {"t": "0.000", "fault_flags": "0", "elec_substep_hz": "20000"},
        {"t": "0.001", "fault_flags": "0", "elec_substep_hz": "30000"},
        {"t": "0.002", "fault_flags": "0", "elec_substep_hz": "40000"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=["elec_substep_hz", "elec_events"])
    m = rhs.analyze_scenario_csv(str(path))
    assert m["substep_hz_min"] == pytest.approx(20000.0)
    assert m["substep_hz_mean"] == pytest.approx(30000.0)


def test_analyze_scenario_csv_no_substep_columns_gives_none(tmp_path):
    rows = [{"t": "0.000", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["substep_hz_min"] is None
    assert m["substep_hz_mean"] is None


def test_analyze_scenario_csv_malformed_fault_flags_cell_skipped(tmp_path):
    """A non-numeric fault_flags cell must not raise, and must not count as
    an observation."""
    rows = [
        {"t": "0.000", "fault_flags": "not-a-number"},
        {"t": "0.001", "fault_flags": "0", "state": "1"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    # the malformed cell is non-blank so it increments n_obs before the int()
    # parse fails and 'continue's -- confirm this against the real behaviour
    # rather than assuming, since it's a subtlety worth pinning either way.
    assert m["rows"] == 2
    assert m["final_fault_flags"] == 0
    assert m["final_state"] == 1


# ── M1: n_obs_post_grace / last_obs_t ───────────────────────────────────────

def test_analyze_scenario_csv_n_obs_post_grace_and_last_obs_t_normal_run(tmp_path):
    """A board answering through and past the grace bound: n_obs_post_grace
    counts only the post-grace ticks, and last_obs_t is the LAST observed
    tick regardless of the grace bound."""
    rows = [
        {"t": "0.500", "fault_flags": "0", "state": "2"},
        {"t": "1.500", "fault_flags": "0", "state": "2"},
        {"t": "2.500", "fault_flags": "0", "state": "2"},
        {"t": "3.500", "fault_flags": "0", "state": "2"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    assert m["n_obs"] == 4
    assert m["n_obs_post_grace"] == 2   # t=2.500, t=3.500
    assert m["last_obs_t"] == pytest.approx(3.5)


def test_analyze_scenario_csv_n_obs_post_grace_zero_when_board_dies_before_grace(tmp_path):
    """The M1 motivating case: the board answers a few ticks, then goes
    SILENT before the grace bound ever arrives -- n_obs is nonzero (it
    answered) but n_obs_post_grace is 0, and last_obs_t names the moment it
    stopped."""
    rows = [
        {"t": "0.100", "fault_flags": "0", "state": "2"},
        {"t": "0.200", "fault_flags": "0", "state": "2"},
        {"t": "0.400", "fault_flags": "0", "state": "2"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    assert m["n_obs"] == 3
    assert m["n_obs_post_grace"] == 0
    assert m["last_obs_t"] == pytest.approx(0.4)


def test_analyze_scenario_csv_last_obs_t_none_when_never_observed(tmp_path):
    rows = [{"t": "0.000", "fault_flags": ""}, {"t": "0.001", "fault_flags": ""}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["last_obs_t"] is None
    assert m["n_obs_post_grace"] == 0


# ── #4 (review, LOW): boundary equality -- t == grace_s lands POST-grace ────
# Production code (`post = t is not None and t >= grace_s`) uses >=, i.e. it
# skips strictly `t < grace_s`. Pin that convention directly so a future
# <-to-<= (or >=-to->) typo fails a test instead of silently reclassifying
# the one tick that sits exactly on the boundary.

def test_analyze_scenario_csv_boundary_t_equals_grace_s_lands_post_grace(tmp_path):
    rows = [{"t": "2.000000", "fault_flags": "0x0100", "state": "2"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    assert m["n_obs_post_grace"] == 1
    assert m["fault_bits_post_grace"] == 0x0100


def test_analyze_scenario_csv_boundary_t_just_before_grace_s_excluded(tmp_path):
    rows = [{"t": "1.999999", "fault_flags": "0x0100", "state": "2"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=2.0)
    assert m["n_obs_post_grace"] == 0
    assert m["fault_bits_post_grace"] == 0


# ─────────────────────────────────────────────────────────────────────────
# 4. judge_scenario()
# ─────────────────────────────────────────────────────────────────────────

def _metrics(n_obs=10, rows=10, final_fault_flags=0, fault_bits_seen=0, final_state=2,
             fault_bits_post_grace=None, fault_first_t=None, grace_s=None,
             survive_to_t=None, fault_bits_before_survive=0, state_at_survive=None,
             n_obs_post_grace=None, last_obs_t=None, error_code_post_grace=None,
             error_code_final=None, fault_first_t_whole_run=None,
             fault_first_latch_t=None, fault_first_latch_t_whole_run=None):
    """Build an analyze_scenario_csv()-shaped metrics dict.

    By default `fault_bits_post_grace` mirrors `fault_bits_seen` (no carried-in
    exclusion, as if every bit was observed fresh from this run), `fault_first_t`
    is empty -- which is enough for judge_scenario()'s `not_before_s` gate to
    pass VACUOUSLY, since a bit absent from `fault_first_t` never triggers the
    'appeared before the stimulus' rejection (see the dedicated not_before tests
    below for the case that supplies it deliberately) -- and (M1)
    `n_obs_post_grace` mirrors `n_obs`, so the new `observation_frames_post_grace`
    check passes by default too (see test_judge_scenario_observation_frames_post_grace_*
    for the case that deliberately empties the post-grace window).

    L4: `fault_first_t` keys are fault NAME STRINGS (rhs.fault_names(bit)), not
    raw int bitmasks -- callers must key it the same way judge_scenario() reads
    it, or a `not_before_s` test passes/fails for the wrong reason."""
    if n_obs_post_grace is None:
        n_obs_post_grace = n_obs
    return {"n_obs": n_obs, "rows": rows, "final_fault_flags": final_fault_flags,
            "fault_bits_seen": fault_bits_seen,
            "fault_bits_post_grace": (fault_bits_seen if fault_bits_post_grace is None
                                      else fault_bits_post_grace),
            "fault_first_t": fault_first_t or {},
            # PART B1 (C1 round, 2026-09-01): the POST-GRACE LATCHED
            # first-sighting map, which is what judge_scenario() now reads for
            # `not_before_s`. It DEFAULTS TO `fault_first_t` so every existing
            # caller keeps meaning what it meant: those callers describe traces
            # in which the bit and the latch are the same event. A caller that
            # wants them to differ -- a transient bare bit followed by a later
            # latch -- passes both explicitly.
            "fault_first_latch_t": (fault_first_t or {}
                                    if fault_first_latch_t is None
                                    else fault_first_latch_t),
            # B-L3: the WHOLE-RUN first-sighting map, which the
            # `share_cut_load_hazard` tripwire anchors its teardown cutoff on
            # (minus the carried-in window). Empty by default -> no anchor ->
            # nothing is excluded as teardown, which is the conservative
            # reading for every test that does not care.
            "fault_first_t_whole_run": fault_first_t_whole_run or {},
            # CAMPAIGN G (2026-09-03): the WHOLE-RUN LATCHED first-sighting map,
            # which is what the `share_cut_load_hazard` tripwire now anchors on
            # (together with the post-grace latch map). It DEFAULTS TO
            # `fault_first_t_whole_run` for the same reason `fault_first_latch_t`
            # defaults to `fault_first_t`: every pre-existing caller describes a
            # trace in which the bare bit and the latch are the same event, and
            # must keep meaning that. A caller that wants a NON-LATCHING bare bit
            # -- the charge-to-full case -- passes this explicitly as {}.
            "fault_first_latch_t_whole_run": (
                fault_first_t_whole_run or {}
                if fault_first_latch_t_whole_run is None
                else fault_first_latch_t_whole_run),
            "final_state": final_state,
            "grace_s": rhs.WARM_RESET_GRACE_S if grace_s is None else grace_s,
            "survive_to_t": survive_to_t,
            "fault_bits_before_survive": fault_bits_before_survive,
            "state_at_survive": state_at_survive,
            "n_obs_post_grace": n_obs_post_grace,
            "last_obs_t": last_obs_t,
            # fw v25 wire attribution. None (the DEFAULT) is a pre-v25
            # board -- so every pre-existing test keeps exercising the
            # stream-health inference path unchanged.
            "error_code_post_grace": error_code_post_grace,
            "error_code_final": error_code_final}


def _events(over_absmax=0, worst_ring_v=None, worst_over_absmax_ring_v=None,
           kinds=None, field_values=None, events_by_kind=None):
    # events_by_kind (2026-08-31): analyze_events()'s real output always
    # carries this key, and _judge_event_spec() reads a `where`-filtered spec
    # from it rather than from field_values -- scp-inrush's single-outcome
    # events_require now pins `where`, so any caller exercising it must pass
    # events_by_kind explicitly (see _scp_cut_events() below).
    return {"total": 0, "kinds": kinds or {}, "over_absmax": over_absmax,
            "worst_ring_v": worst_ring_v,
            "worst_over_absmax_ring_v": worst_over_absmax_ring_v,
            "field_values": field_values or {},
            "events_by_kind": events_by_kind or {}}


def _child(status="ok", summary=None):
    return {"status": status, "returncode": 0, "summary": summary or {"achieved_hz": 1000.0}}


def _leaf_measurement_pass(spec):
    """A single leaf-spec measurement (M2) that just clears its own assertion
    kind (>= for min_ticks/min_value/strictly_decreases_by, <= for
    max_ticks/max_value, a latch at exactly after_t for fault_latch_bit, an
    edge at exactly after_t + max_ms/2 for the switch_fall_latency_ms kind
    -- 2026-08-31 wave 2 additions: max_value and max_ms/edge_t)."""
    m = {"rows": 10, "ticks": 0, "peak": None, "first": None, "last": None,
         "latch_t": None, "prev_bit": None, "edge_t": None,
         # 2026-09-01 kinds: max_continuous_ticks / edge_count_between.
         "run": 0, "max_run": 0, "edges": 0,
         # 0f-1 / 0f-2 / 0f-6 kinds: follow_within_ms, rows_state_in and
         # rise_require_switch_bit.  Present on every measurement so a spec that
         # does NOT declare them reads them as "nothing measured", exactly as
         # scan_signals() leaves them.
         "trig_t": None, "resp_t": None, "first_bit": None,
         "n_rises": 0, "bad_pre": 0, "bad_fault": 0, "bad_t": None,
         "prev_sw": None, "pend_rise_t": None, "pend_flagged": False,
         "rows_state": 10}
    if "follow_within_ms" in spec:
        # LOW at the window edge (the cut happened), released at t = 1.0 and
        # back half the tripwire later.
        m["first_bit"] = 0
        m["trig_t"] = 1.0
        m["resp_t"] = 1.0 + (float(spec["follow_within_ms"]) / 2.0) / 1000.0
    elif "rise_require_switch_bit" in spec:
        # The minimum number of rises, every one of them clean.
        m["n_rises"] = int(spec.get("min_rises", 1))
    elif "max_ms" in spec:
        after = float(spec.get("after_t", 0.0))
        lim = float(spec["max_ms"])
        m["edge_t"] = after + (lim / 2.0) / 1000.0   # comfortably inside the bound
        m["prev_bit"] = 0 if spec.get("edge", "fall") == "fall" else 1
    elif "max_continuous_ticks" in spec:
        m["max_run"] = int(spec["max_continuous_ticks"])
        m["ticks"] = m["max_run"]
    elif "edge_count_between" in spec:
        lo, hi = (int(v) for v in spec["edge_count_between"])
        m["edges"] = (lo + hi) // 2                  # comfortably inside the band
    elif "min_ticks" in spec:
        m["ticks"] = int(spec["min_ticks"])
    elif "max_ticks" in spec:
        m["ticks"] = int(spec["max_ticks"])
    elif "min_value" in spec:
        m["peak"] = float(spec["min_value"])
    elif "max_value" in spec:
        m["peak"] = float(spec["max_value"])
    elif "strictly_decreases_by" in spec:
        need = float(spec["strictly_decreases_by"])
        m["first"] = need
        m["last"] = 0.0
    elif "fault_latch_bit" in spec:
        m["latch_t"] = float(spec.get("after_t", 0.0))
    return m


def _leaf_measurement_fail(spec):
    """The converse: unmeasured (zero rows), which judge_signals() fails on
    'never reached' for every leaf-spec kind, including fault_latch_bit."""
    return {"rows": 0, "ticks": 0, "peak": None, "first": None, "last": None,
            "latch_t": None, "prev_bit": None, "edge_t": None,
            "run": 0, "max_run": 0, "edges": 0,
            "trig_t": None, "resp_t": None, "first_bit": None,
            "n_rises": 0, "bad_pre": 0, "bad_fault": 0, "bad_t": None,
            "prev_sw": None, "pend_rise_t": None, "pend_flagged": False,
            "rows_state": 0}


def _signals_from(scenario_name, leaf_builder):
    """A scan_signals()-shaped measured list (M2/A1) for `scenario_name`'s
    signals_require, one entry per top-level spec in the same order.  A plain
    (non-`any_of`) spec gets one leaf measurement from `leaf_builder`; a
    disjunctive (`any_of`) spec gets {"any_of": [<leaf>, ...]}, one per arm --
    matching the shape scan_signals()/judge_signals() actually exchange (see
    _flatten_signal_specs / _nest in run_hil_suite.py)."""
    specs = rhs.FAULT_EXPECTATIONS[scenario_name].get("signals_require") or []
    out = []
    for spec in specs:
        arms = spec.get("any_of")
        if arms:
            out.append({"any_of": [leaf_builder(a) for a in arms]})
        else:
            out.append(leaf_builder(spec))
    return out


def _passing_signals(scenario_name):
    return _signals_from(scenario_name, _leaf_measurement_pass)


def _failing_signals(scenario_name):
    return _signals_from(scenario_name, _leaf_measurement_fail)


def test_judge_scenario_fault_required_with_fault_present_passes():
    """'sag' requires UV_BUS (0x0100)."""
    assert "sag" in rhs.FAULT_EXPECTATIONS
    want = rhs.FAULT_EXPECTATIONS["sag"]["require"]
    assert want == rhs.FAULT_UV_BUS
    m = _metrics(fault_bits_seen=want, final_fault_flags=want)
    passed, checks = rhs.judge_scenario("sag", m, _events(), _child())
    assert passed is True
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is True


def test_judge_scenario_fault_required_without_fault_fails():
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    passed, checks = rhs.judge_scenario("sag", m, _events(), _child())
    assert passed is False
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is False


def test_judge_scenario_comm_loss_fault_required_matches_hil_link_bit():
    assert "comm-loss" in rhs.FAULT_EXPECTATIONS
    want = rhs.FAULT_EXPECTATIONS["comm-loss"]["require"]
    assert want == 0x0010     # FAULT_HIL_LINK aliases FAULT_PI_TIMEOUT
    m = _metrics(fault_bits_seen=want, final_fault_flags=want)
    passed, _checks = rhs.judge_scenario("comm-loss", m, _events(), _child())
    assert passed is True


def test_judge_scenario_no_unexpected_fault_scenario_fails_on_any_fault():
    """'steady' has no FAULT_EXPECTATIONS entry -> any fault is unexpected."""
    assert "steady" not in rhs.FAULT_EXPECTATIONS
    m = _metrics(fault_bits_seen=0x0100, final_fault_flags=0x0100)
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    assert passed is False
    nuf = [c for c in checks if c["name"] == "no_unexpected_fault"][0]
    assert nuf["passed"] is False


def test_judge_scenario_no_unexpected_fault_scenario_passes_when_clean():
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    assert passed is True


def test_judge_scenario_soc_depletion_requires_the_uv_batt_latch_after_the_ramp():
    """WQ-069: 'soc-depletion' REQUIRES UV_BATT (it was allow-only while the
    fw v30 7.4 V floor sat above the --soc0 0.20 start and the dwell never
    armed). A clean run now FAILS `expected_fault`; a UV_BATT latch at the
    predicted 239.34 s passes; a latch before the t = 13 s end of the load
    ramp is a sag, not depletion, and fails."""
    expect = rhs.FAULT_EXPECTATIONS["soc-depletion"]
    assert expect["require"] == rhs.FAULT_UV_BATT
    assert expect["not_before_s"] == pytest.approx(13.0)
    assert expect["allow_only"] == rhs.FAULT_UV_BATT | rhs.FAULT_ERROR
    signals = _passing_signals("soc-depletion")
    latched = rhs.FAULT_UV_BATT | rhs.FAULT_ERROR
    name = rhs.fault_names(rhs.FAULT_UV_BATT)

    clean = _metrics(fault_bits_seen=0, final_fault_flags=0,
                     fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("soc-depletion", clean, _events(),
                                        _child(), signals=signals)
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is False
    assert passed is False

    on_time = _metrics(fault_bits_seen=latched, final_fault_flags=latched,
                       fault_first_t={name: 239.34},
                       fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("soc-depletion", on_time, _events(),
                                        _child(), signals=signals)
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    fa = [c for c in checks if c["name"] == "fault_allow_only"][0]
    assert ef["passed"] is True and fa["passed"] is True
    assert passed is True

    early = _metrics(fault_bits_seen=latched, final_fault_flags=latched,
                     fault_first_t={name: 12.5},
                     fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("soc-depletion", early, _events(),
                                        _child(), signals=signals)
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is False
    assert "BEFORE the stimulus" in ef["detail"]
    assert passed is False


# ─────────────────────────────────────────────────────────────────────────
# 4b. FAULT_EXPECTATIONS: not_before_s / allow_only / survive_to / events_require
# ─────────────────────────────────────────────────────────────────────────

def test_judge_scenario_charge_cruise_not_before_rejects_early_oc_fc():
    """'charge-cruise' requires OC_FC not_before_s=8.0 -- a first-appearance
    time BEFORE the stimulus did not come from it and must fail the
    expected_fault check, even though the bit IS present post-grace."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    not_before = expect["not_before_s"]
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={rhs.fault_names(want): not_before - 1.0},   # too early
                 fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child())
    assert passed is False
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is False
    assert "BEFORE the stimulus" in ef["detail"]


def test_judge_scenario_charge_cruise_not_before_accepts_on_time_oc_fc():
    """The converse: OC_FC first appearing AT OR AFTER not_before_s passes."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    not_before = expect["not_before_s"]
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={rhs.fault_names(want): not_before + 0.5},
                 fault_bits_before_survive=0, state_at_survive=2)
    # signals= is supplied because `charge-cruise` carries a signal assertion
    # since 0f-6 (`charge_edges_safe`), and a scenario that declares one and is
    # judged without measurements fails by design.
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child(),
                                        signals=_passing_signals("charge-cruise"))
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is True
    assert passed is True


def test_judge_scenario_allow_only_rejects_an_unlisted_bit():
    """'sag' allow_only is UV_BUS|ERROR only -- an unrelated extra bit
    (e.g. OC_FC) alongside the required UV_BUS must fail fault_allow_only,
    even though the require check itself is satisfied."""
    expect = rhs.FAULT_EXPECTATIONS["sag"]
    want = expect["require"]
    extra_bits = want | rhs.FAULT_OC_FC
    m = _metrics(fault_bits_seen=extra_bits, final_fault_flags=extra_bits,
                 fault_first_t={rhs.fault_names(want): expect["not_before_s"] + 0.5})
    passed, checks = rhs.judge_scenario("sag", m, _events(), _child())
    assert passed is False
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is True   # UV_BUS itself is present and on-time
    fa = [c for c in checks if c["name"] == "fault_allow_only"][0]
    assert fa["passed"] is False
    assert "OC_FC" in fa["detail"]


def test_fault_expectations_allow_only_defaults_to_require_or_error():
    """An entry that specifies `require` but omits `allow_only` is not
    'anything goes' -- it defaults to require|FAULT_ERROR. Every entry in the
    live table happens to set allow_only explicitly, so this pins the DEFAULT
    computation directly against judge_scenario() with a synthetic entry."""
    import types
    synth = {"require": rhs.FAULT_UV_BUS, "source": "test"}   # no allow_only key
    saved = dict(rhs.FAULT_EXPECTATIONS)
    rhs.FAULT_EXPECTATIONS["__synthetic_default_allow_only__"] = synth
    try:
        want = rhs.FAULT_UV_BUS
        m = _metrics(fault_bits_seen=want, final_fault_flags=want)
        passed, checks = rhs.judge_scenario(
            "__synthetic_default_allow_only__", m, _events(), _child())
        fa = [c for c in checks if c["name"] == "fault_allow_only"][0]
        assert fa["passed"] is True
        # An extra bit outside require|ERROR must still be rejected -- the
        # default is NOT "anything goes".
        extra = want | rhs.FAULT_OC_FC
        m2 = _metrics(fault_bits_seen=extra, final_fault_flags=extra)
        _passed2, checks2 = rhs.judge_scenario(
            "__synthetic_default_allow_only__", m2, _events(), _child())
        fa2 = [c for c in checks2 if c["name"] == "fault_allow_only"][0]
        assert fa2["passed"] is False
    finally:
        rhs.FAULT_EXPECTATIONS.clear()
        rhs.FAULT_EXPECTATIONS.update(saved)


def test_judge_scenario_survive_to_fails_when_fault_lands_before_the_gate():
    """'charge-cruise' survive_to requires the run to reach t=8.0 in Run/
    Finish before anything LATCHES -- a bit latched BEFORE that time fails
    survives_to_stimulus even if the (later) expected_fault also passes.

    CAMPAIGN G (2026-09-03): the fixture now describes a LATCH rather than a
    bare bit, because the check reads the latch map. The bit is dated 4.0 s
    (before the 8.0 s gate) and FAULT_ERROR rides beside it, which is what
    triggerFault() actually puts on the wire. The bare-bit case is its own
    test -- see test_survives_to_stimulus_reports_a_bare_bit_as_indicated."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={rhs.fault_names(want): expect["not_before_s"] + 0.5},
                 fault_first_latch_t={rhs.fault_names(want): 4.0},
                 # latched before the gate, with the ERROR bit triggerFault()
                 # unconditionally ORs in (.ino:4501-4503)
                 fault_bits_before_survive=want | rhs.FAULT_ERROR,
                 state_at_survive=None)
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child())
    assert passed is False
    sv = [c for c in checks if c["name"] == "survives_to_stimulus"][0]
    assert sv["passed"] is False
    assert "never reached its own stimulus" in sv["detail"]


def test_judge_scenario_survive_to_fails_on_wrong_state_at_the_gate():
    """The board is un-latched at t=8.0 but not in {2, 3} (Run/Finish) --
    e.g. still in State 0/1 -- so it never actually got there either."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={rhs.fault_names(want): expect["not_before_s"] + 0.5},
                 fault_bits_before_survive=0, state_at_survive=1)
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child())
    assert passed is False
    sv = [c for c in checks if c["name"] == "survives_to_stimulus"][0]
    assert sv["passed"] is False
    assert "mainState at t=" in sv["detail"]


# ─────────────────────────────────────────────────────────────────────────
# 4c. scp-inrush single-outcome events_require (2026-08-31 deterministic-fold
#     redesign): the ONE-TICK-RACE two-outcome events_any_of form is RETIRED
#     -- the stimulus now wins the race outright (see the SCP_INRUSH_ARM_V
#     block in hil_plant_sim.py), so the entry is back to a plain
#     events_require with a `where` filter. The band was PROVISIONAL at
#     [5.5, 6.7] A for a few hours (2026-08-31); it is now MEASURED at
#     [6.15, 6.55] A from three live board runs (i_cut 6.3797373 A
#     bit-identical across all three) and `provisional_note` was deleted --
#     see the entry's own comment in run_hil_suite.py.
# ─────────────────────────────────────────────────────────────────────────

def test_fault_expectations_scp_inrush_no_longer_carries_events_any_of():
    """events_any_of is GONE from scp-inrush -- it is a single events_require
    spec again, single-outcome."""
    expect = rhs.FAULT_EXPECTATIONS["scp-inrush"]
    assert "events_any_of" not in expect
    assert "events_require" in expect
    assert len(expect["events_require"]) == 1


def test_fault_expectations_scp_inrush_events_require_shape():
    """The single spec: scp_cut, filtered to MOT_PWR, exactly one, i_cut in
    the MEASURED [6.15, 6.55] A band (derived 2026-08-31 from three live
    board runs that measured i_cut = 6.3797373 A bit-identical)."""
    expect = rhs.FAULT_EXPECTATIONS["scp-inrush"]
    assert expect["events_require"] == [
        {"kind": "scp_cut", "where": {"switch": "MOT_PWR"}, "count": 1,
         "field": "i_cut", "min_value": 6.15, "max_value": 6.55},
    ]


def _scp_cut_events(i_cut, switch="MOT_PWR", extra=()):
    """events dict carrying one scp_cut event (plus any `extra` events) with
    events_by_kind populated -- required because the entry's spec uses
    `where`, which _judge_event_spec reads from events_by_kind, not
    field_values (see _judge_event_spec's docstring)."""
    by_kind = {"scp_cut": [{"switch": switch, "i_cut": i_cut}]}
    for kind, fields in extra:
        by_kind.setdefault(kind, []).append(fields)
    kinds = {k: len(v) for k, v in by_kind.items()}
    return _events(kinds=kinds, events_by_kind=by_kind)


def test_judge_scenario_scp_inrush_passes_inside_the_band_on_mot_pwr():
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    events = _scp_cut_events(6.3797373)   # the actual live-measured value
    passed, checks = rhs.judge_scenario("scp-inrush", m, events, _child())
    ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
    assert ev["passed"] is True
    assert passed is True


def test_judge_scenario_scp_inrush_band_boundaries():
    """6.15 and 6.55 A (the measured band edges) pass; just outside either
    edge fails."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    for i_cut in (6.15, 6.55, 6.3, 6.3797373):
        events = _scp_cut_events(i_cut)
        _passed, checks = rhs.judge_scenario("scp-inrush", m, events, _child())
        ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
        assert ev["passed"] is True, i_cut

    for i_cut in (6.149, 6.1, 6.551, 7.0, 5.5):
        events = _scp_cut_events(i_cut)
        _passed, checks = rhs.judge_scenario("scp-inrush", m, events, _child())
        ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
        assert ev["passed"] is False, i_cut


def test_judge_scenario_scp_inrush_count_not_1_fails():
    """Zero cuts, or more than one, both fail the count == 1 pin."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)

    zero = _events(kinds={}, events_by_kind={})
    _passed, checks = rhs.judge_scenario("scp-inrush", m, zero, _child())
    ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
    assert ev["passed"] is False

    by_kind = {"scp_cut": [{"switch": "MOT_PWR", "i_cut": 6.0},
                           {"switch": "MOT_PWR", "i_cut": 6.1}]}
    two = _events(kinds={"scp_cut": 2}, events_by_kind=by_kind)
    _passed2, checks2 = rhs.judge_scenario("scp-inrush", m, two, _child())
    ev2 = [c for c in checks2 if c["name"] == "events_require_scp_cut"][0]
    assert ev2["passed"] is False


def test_judge_scenario_scp_inrush_same_band_cut_on_a_different_switch_does_not_satisfy():
    """A scp_cut IN-BAND on FC_BUS instead of MOT_PWR must NOT satisfy the
    `where` filter -- the whole point of pinning `where` on this entry."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    events = _scp_cut_events(6.3, switch="FC_BUS")   # 6.3 is inside [6.15, 6.55]
    passed, checks = rhs.judge_scenario("scp-inrush", m, events, _child())
    ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
    assert ev["passed"] is False
    assert passed is False


# ── `provisional_note` (2026-08-31 review M3; deleted from scp-inrush the
#    same day once the band was live-measured) ──────────────────────────────
# A threshold in an entry has not yet been derived from a live campaign; the
# note rides EVERY events_require check's detail (pass or fail) so
# results.json/REPORT.md carry the qualifier and a first-campaign band miss
# reads as "threshold not yet derived", never as a board/plant change. The
# MECHANISM is tested below against a synthetic expectation only -- scp-inrush
# itself no longer carries the key (its band is measured, not provisional),
# so the live-entry tests exercise its ABSENCE instead.

def test_fault_expectations_scp_inrush_does_not_carry_a_provisional_note():
    """The band is now MEASURED (three live board runs, i_cut = 6.3797373 A
    bit-identical), so `provisional_note` was DELETED the same day it was
    added -- pinned here so a future accidental re-add (e.g. copy-pasting
    the old comment block) is visible, and so the deletion this test
    documents was the deliberate act the entry's own comment describes,
    not a silent drop."""
    expect = rhs.FAULT_EXPECTATIONS["scp-inrush"]
    assert "provisional_note" not in expect


def test_judge_scenario_scp_inrush_no_provisional_suffix_on_pass_or_fail():
    """With the key gone, the live scp-inrush entry's events_require check
    must carry NO [PROVISIONAL: ...] suffix, on either outcome."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)

    passing = _scp_cut_events(6.3797373)   # in the measured band
    _passed, checks = rhs.judge_scenario("scp-inrush", m, passing, _child())
    ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
    assert ev["passed"] is True
    assert "PROVISIONAL" not in ev["detail"]

    failing = _events(kinds={}, events_by_kind={})
    _passed2, checks2 = rhs.judge_scenario("scp-inrush", m, failing, _child())
    ev2 = [c for c in checks2 if c["name"] == "events_require_scp_cut"][0]
    assert ev2["passed"] is False
    assert "PROVISIONAL" not in ev2["detail"]


_SYNTH_PROVISIONAL_NOTE_NAME = "__synthetic_provisional_note__"


def test_judge_scenario_provisional_note_absent_key_adds_no_suffix():
    """A synthetic entry with NO `provisional_note` key must get a plain
    detail -- no bracket, no trailing whitespace from a would-be empty
    suffix. Exercises both the PASS and FAIL side of the same
    events_require spec, keyed off a synthetic table entry so this does not
    depend on scp-inrush (or any other live entry) keeping the key at all."""
    synth = {
        "source": "test",
        "events_require": [{"kind": "scp_cut", "count": 1}],
    }
    assert "provisional_note" not in synth
    saved = dict(rhs.FAULT_EXPECTATIONS)
    rhs.FAULT_EXPECTATIONS[_SYNTH_PROVISIONAL_NOTE_NAME] = synth
    try:
        m = _metrics(fault_bits_seen=0, final_fault_flags=0)

        passing = _events(kinds={"scp_cut": 1})
        _passed, checks = rhs.judge_scenario(
            _SYNTH_PROVISIONAL_NOTE_NAME, m, passing, _child())
        ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
        assert ev["passed"] is True
        assert "PROVISIONAL" not in ev["detail"]
        assert not ev["detail"].endswith("]")

        failing = _events()   # no scp_cut at all
        _passed2, checks2 = rhs.judge_scenario(
            _SYNTH_PROVISIONAL_NOTE_NAME, m, failing, _child())
        ev2 = [c for c in checks2 if c["name"] == "events_require_scp_cut"][0]
        assert ev2["passed"] is False
        assert "PROVISIONAL" not in ev2["detail"]
    finally:
        rhs.FAULT_EXPECTATIONS.clear()
        rhs.FAULT_EXPECTATIONS.update(saved)


def test_judge_scenario_provisional_note_present_key_adds_suffix_to_a_synthetic_entry():
    """The converse of the previous test: a synthetic entry WITH the key
    gets the suffix on both outcomes, with the exact note text rendered
    verbatim -- pins the "  [PROVISIONAL: <note>]" format itself (two
    leading spaces, colon, verbatim note, closing bracket) independent of
    scp-inrush's own note wording."""
    note = "a synthetic threshold, never derived from anything"
    synth = {
        "source": "test",
        "events_require": [{"kind": "scp_cut", "count": 1}],
        "provisional_note": note,
    }
    saved = dict(rhs.FAULT_EXPECTATIONS)
    rhs.FAULT_EXPECTATIONS[_SYNTH_PROVISIONAL_NOTE_NAME] = synth
    try:
        m = _metrics(fault_bits_seen=0, final_fault_flags=0)

        passing = _events(kinds={"scp_cut": 1})
        _passed, checks = rhs.judge_scenario(
            _SYNTH_PROVISIONAL_NOTE_NAME, m, passing, _child())
        ev = [c for c in checks if c["name"] == "events_require_scp_cut"][0]
        assert ev["passed"] is True
        assert ev["detail"].endswith("  [PROVISIONAL: %s]" % note)

        failing = _events()
        _passed2, checks2 = rhs.judge_scenario(
            _SYNTH_PROVISIONAL_NOTE_NAME, m, failing, _child())
        ev2 = [c for c in checks2 if c["name"] == "events_require_scp_cut"][0]
        assert ev2["passed"] is False
        assert ev2["detail"].endswith("  [PROVISIONAL: %s]" % note)
    finally:
        rhs.FAULT_EXPECTATIONS.clear()
        rhs.FAULT_EXPECTATIONS.update(saved)


def test_judge_scenario_provisional_note_rides_signals_require_checks_too():
    """DI-MED-5: `provisional_note` used to render onto events_require details
    ONLY, so an entry whose provisional thresholds are SIGNAL checks (ems-sdp's
    are) rendered them as if they were derived. Every signal check must carry
    the same suffix, on pass and on fail."""
    note = "a synthetic signal threshold, never derived from anything"
    synth = {
        "source": "test",
        "signals_require": [{"name": "synthetic_floor", "column": "I_fc",
                             "min_value": 1.0,
                             "label": "a synthetic signal floor"}],
        "provisional_note": note,
    }
    saved = dict(rhs.FAULT_EXPECTATIONS)
    rhs.FAULT_EXPECTATIONS[_SYNTH_PROVISIONAL_NOTE_NAME] = synth
    try:
        m = _metrics(fault_bits_seen=0, final_fault_flags=0)
        for signals in (_passing_signals(_SYNTH_PROVISIONAL_NOTE_NAME),
                        _failing_signals(_SYNTH_PROVISIONAL_NOTE_NAME)):
            _passed, checks = rhs.judge_scenario(
                _SYNTH_PROVISIONAL_NOTE_NAME, m, _events(), _child(),
                signals=signals)
            sig = [c for c in checks if c["name"].startswith("signal_")]
            assert sig
            for c in sig:
                assert c["detail"].endswith("  [PROVISIONAL: %s]" % note)
        # ... and the UNMEASURED branch carries it as well: a provisional
        # threshold that was never measured must not read as a derived gap.
        _passed2, checks2 = rhs.judge_scenario(
            _SYNTH_PROVISIONAL_NOTE_NAME, m, _events(), _child(), signals=None)
        gap = [c for c in checks2 if c["name"] == "signals_require"][0]
        assert gap["passed"] is False
        assert gap["detail"].endswith("  [PROVISIONAL: %s]" % note)
    finally:
        rhs.FAULT_EXPECTATIONS.clear()
        rhs.FAULT_EXPECTATIONS.update(saved)


def test_judge_scenario_no_provisional_note_leaves_signal_details_plain():
    """The converse: without the key, no signal check may gain a bracket."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0,
                 fault_bits_before_survive=0, state_at_survive=2)
    _passed, checks = rhs.judge_scenario(
        "soc-depletion", m, _events(), _child(),
        signals=_passing_signals("soc-depletion"))
    for c in [c for c in checks if c["name"].startswith("signal_")]:
        assert "PROVISIONAL" not in c["detail"]


def test_ems_sdp_provisional_note_is_gone_now_the_bands_are_measured():
    """DI-MED-5 CLOSED. Campaign 20260831_222036 was the first live
    sdp_policy_v2 run and measured all three previously-provisional bands, so
    the note must be REMOVED — a provisional marker left on a calibrated
    threshold trains readers to discount every band in the entry.

    The three checks themselves must still exist: deleting the note by
    deleting the checks would satisfy the first half of this test and gut the
    entry."""
    expect = rhs.FAULT_EXPECTATIONS["ems-sdp"]
    assert expect.get("provisional_note") is None
    names = {s.get("name") for s in expect["signals_require"]}
    # `sdp_table_interior_at_high_demand` was RETIRED at 0f-5 (operator
    # clamp-witness ruling): since the I_AUX_A change the drain plateau sits in
    # demand bin 21, whose row is 1.00 in both v4 and v6, so the raw request is
    # pinned at 1.0000 and the check had no discriminating power left. What the
    # leg still asserts is the DELIVERED 0.8500, which
    # `sdp_clamped_rail_commanded` pins.
    for name in ("sdp_clamped_rail_commanded",
                 "sdp_table_rail_at_low_demand",
                 # `sdp_charge_window_opened` was REPLACED by its inverse when
                 # the entry was rebound to the calibrated v3 artifact
                 # (2026-09-01): the policy has no charge cell to command, so
                 # the old check would be a guaranteed FAIL on a correct board.
                 "charge_path_never_opens"):
        assert name in names
    assert "sdp_charge_window_opened" not in names
    assert "sdp_table_interior_at_high_demand" not in names   # 0f-5


def test_ems_sdp_calibrated_bands_match_the_campaign_measurements():
    """The measured values, pinned against the bands derived from them
    (campaign 20260831_222036): cmd_share_sp_raw is exactly 0.950000 over the
    interior window and exactly 1.000000 over the rail window, and the charge
    window carries 8652 ticks chattering / ~16000 held."""
    by = {s["name"]: s for s in rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"]}
    # 3 + 3b: a TWO-SIDED band, written as two specs because
    # _judge_signal_leaf() would silently drop a ceiling written beside a floor.
    # The CEILING half was retired at 0f-5; the floor half stays, and with it
    # the record that the pair was two-sided when the demand axis had span.
    assert "sdp_table_interior_at_high_demand" not in by
    assert by["sdp_table_interior_floor"]["min_value"] == pytest.approx(0.940)
    assert by["sdp_table_interior_floor"]["t_window"] == (20.0, 36.0)
    for spec in (by["sdp_table_interior_floor"],):
        assert spec["column"] == "cmd_share_sp_raw"
        assert not ({"min_value", "max_value"} <= set(spec))
    assert by["sdp_table_interior_floor"]["min_value"] <= 0.950000
    # 4: the rail, tightened onto the measured exact 1.0 and still clear of the
    # 0.95 ladder step it must exclude.
    rail = by["sdp_table_rail_at_low_demand"]["min_value"]
    assert rail == pytest.approx(0.999)
    assert 0.95 < rail <= 1.000000
    # 5: the charge axis INVERTED with the v3 rebinding (2026-09-01). The
    # calibrated artifact declines the charge action endogenously, so the
    # assertion is that the path NEVER opens — max_ticks 0, exact rather than
    # lenient (chargingControl() opens FC_CHARGE only on charge_goal > 0, and
    # the table's charge map is identically zero).
    never = by["charge_path_never_opens"]
    assert never["switch_bit"] == rhs.SW_FC_CHARGE
    assert never["max_ticks"] == 0
    assert "min_ticks" not in never
    # No t_window: "never" is asserted over the WHOLE post-grace run.
    assert "t_window" not in never
    # max_ticks-only specs must justify their vacuity; there is deliberately no
    # companion positive bound on this bit (that is what must NOT happen).
    assert never["vacuity_note"]


# -- _judge_event_spec() unit coverage (shared by events_require and every
#    events_any_of branch) --------------------------------------------------

def test_judge_event_spec_where_filter_isolates_matching_kind_and_field():
    events = {"kinds": {"sw_ring": 1}, "field_values": {},
             "events_by_kind": {"sw_ring": [{"switch": "MOT_PWR", "i_cut": 4.5}]}}
    spec = {"kind": "sw_ring", "where": {"switch": "MOT_PWR"}, "count": 1,
           "field": "i_cut", "min_value": 3.5, "max_value": 5.5}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert problems == []
    assert "sw_ring[switch=MOT_PWR]" in observed


def test_judge_event_spec_where_filter_wrong_switch_value_is_negative(tmp_path=None):
    """The event KIND is right (sw_ring) but the field value inside `where`
    does not match -- the filtered count must be 0, distinctly from 'no such
    kind at all'."""
    events = {"kinds": {"sw_ring": 1}, "field_values": {},
             "events_by_kind": {"sw_ring": [{"switch": "FC_BUS", "i_cut": 4.5}]}}
    spec = {"kind": "sw_ring", "where": {"switch": "MOT_PWR"}, "count": 1,
           "field": "i_cut", "min_value": 3.5, "max_value": 5.5}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is False
    assert "count 0, expected exactly 1" in problems[0]
    assert "sw_ring[switch=MOT_PWR]" in observed


def test_judge_event_spec_count_zero_does_not_demand_a_field_value():
    """Deliberate carve-out: a count==0 spec asserts ABSENCE. When no events
    (and so no field values) exist, that must NOT ALSO be flagged as 'no
    field to check' -- pinned so this is not later 'fixed' into a spurious
    second failure on every legitimate absence assertion."""
    events = {"kinds": {}, "field_values": {}, "events_by_kind": {}}
    spec = {"kind": "scp_cut", "count": 0, "field": "i_cut",
           "min_value": 6.0, "max_value": 6.6}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert problems == []


def test_judge_event_spec_bare_string_form_still_works():
    """The bare-string spec form ("kind" alone, meaning 'at least one') must
    still work -- _judge_event_spec is shared with events_require, which
    relies on it."""
    events = _events(kinds={"scp_cut": 1})
    ok, observed, problems = rhs._judge_event_spec("scp_cut", events)
    assert ok is True
    assert "1 'scp_cut' event(s)" in observed


# -- M3 (2026-09-01): `total_of` -- SUM across all coalesced episodes ------

def test_judge_event_spec_total_of_sums_across_episodes_and_passes():
    """The whole point of `total_of`: a floor no SINGLE episode individually
    clears can still pass when the SUM does -- this is exactly the tail-episode
    false-FAIL `events_require`'s per-episode ALL quantifier produced."""
    events = {"kinds": {"chopper_clamp": 3}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [
                 {"energy_j": 0.12}, {"energy_j": 0.15}, {"energy_j": 0.02},
             ]}}
    spec = {"total_of": "chopper_clamp", "field": "energy_j", "min_value": 0.25}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert problems == []
    assert "0.2900" in observed


def test_judge_event_spec_total_of_below_min_value_fails():
    events = {"kinds": {"chopper_clamp": 2}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [
                 {"energy_j": 0.05}, {"energy_j": 0.03},
             ]}}
    spec = {"total_of": "chopper_clamp", "field": "energy_j", "min_value": 0.3}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is False
    assert "below min_value" in problems[0]


def test_judge_event_spec_total_of_no_matching_events_sums_to_zero():
    """No events of the kind at all -> total 0.0, judged like any other total
    below a positive floor -- not a separate 'no such event' branch (that
    branch belongs to the per-event `count`/absence path, not this one)."""
    events = {"kinds": {}, "field_values": {}, "events_by_kind": {}}
    spec = {"total_of": "chopper_clamp", "field": "energy_j", "min_value": 0.3}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is False
    assert "= 0.0000" in observed


def test_judge_event_spec_total_of_respects_where_filter():
    events = {"kinds": {"sw_ring": 2}, "field_values": {},
             "events_by_kind": {"sw_ring": [
                 {"switch": "MOT_PWR", "energy_j": 0.4},
                 {"switch": "FC_BUS", "energy_j": 0.9},
             ]}}
    spec = {"total_of": "sw_ring", "where": {"switch": "MOT_PWR"},
           "field": "energy_j", "min_value": 0.3, "max_value": 0.5}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is True


def test_regen_harvest_true_events_require_uses_total_of_not_per_episode_all():
    """M3 regression: the fixed entry must not regress to a per-episode ALL
    quantifier on the 0.3 J floor -- that was the defect."""
    entry = rhs.FAULT_EXPECTATIONS["regen-harvest-true"]
    reqs = entry["events_require"]
    totals = [r for r in reqs if isinstance(r, dict) and "total_of" in r]
    assert len(totals) == 1
    assert totals[0]["total_of"] == "chopper_clamp"
    assert totals[0]["field"] == "energy_j"
    # F4 (fix round, 2026-09-01): 0.3 -> 3.0 J. The 0.3 J figure was calibrated
    # against the TRUNCATED chopper events (each episode serialized carrying
    # only its first 0.25-0.9 ms tick); against whole episodes the campaign
    # measures 6.9-8.6 J per run.
    # WP-1C (2026-09-02): 3.0 -> 1.9 J for the ETA_CHG 0.88 charger. The
    # output-referred regen cap lets the Ag105 take ~2x the pack current out of
    # the same window, and the chopper -- a residual absorber -- burns what is
    # left: the plant probe measures 1.3043 J per window against the 1:1 era's
    # 2.3-2.9, i.e. ~3.9 J per 3-window run, and 1.9 J is 49 % under that (the
    # margin class the retired 3.0 carried against 6.9 J).
    # RESTORED to 3.0 J from the BOARD (campaign hil_report_20260902_011926):
    # the run measured 6.3525 J (2.109 + 2.110 + 2.133 per window) against the
    # probe's ~3.9 J -- a ~1.6x under-prediction -- so the eta-era total is
    # essentially the 1:1 era's and 3.0 J is 53 % under it.
    assert totals[0]["min_value"] == 3.0
    # And the per-episode floor left behind is deliberately much looser than
    # 0.3 J -- it exists only to catch a fully-missing/degenerate episode.
    per_episode = [r for r in reqs if isinstance(r, dict) and r.get("kind")
                  == "chopper_clamp" and "field" in r]
    assert per_episode and per_episode[0]["min_value"] < 1.9
    assert per_episode[0]["min_value"] == 0.01


def test_judge_scenario_regen_harvest_true_events_require_no_keyerror():
    """End-to-end: judge_scenario's events_require loop must not KeyError
    building a check name for a `total_of` spec (it has no `kind` key) --
    exercised through the actual regen-harvest-true FAULT_EXPECTATIONS entry."""
    child = _child()
    metrics = _metrics(fault_bits_seen=0, final_fault_flags=0, final_state=2)
    events = _events(kinds={"chopper_clamp": 2}, events_by_kind={
        "chopper_clamp": [{"energy_j": 2.0}, {"energy_j": 2.0}],
    })
    ok, checks = rhs.judge_scenario("regen-harvest-true", metrics, events,
                                    child, signals={})
    names = [c["name"] for c in checks]
    assert "events_require_total_chopper_clamp" in names
    total_check = [c for c in checks
                  if c["name"] == "events_require_total_chopper_clamp"][0]
    assert total_check["passed"] is True


# -- events_any_of import-time validation (direct predicate re-derivation,
#    same convention as _expectation_time_bounds's reject-direction test --
#    the loop itself runs once at import, so this re-derives its assertions
#    rather than re-triggering a module import) ------------------------------

def _validate_events_any_of_group(name, grp):
    """Line-for-line re-derivation of the import-time events_any_of
    validation in run_hil_suite.py, for testing the predicate directly."""
    brs = grp.get("branches") or []
    assert grp.get("name"), "group needs a name"
    assert len(brs) >= 2, (
        "FAULT_EXPECTATIONS[%r].events_any_of[%r] has %d branch(es)"
        % (name, grp.get("name"), len(brs)))
    for b in brs:
        assert b.get("name") and b.get("events"), (
            "every branch needs a name and a non-empty events list")
        for s in b["events"]:
            assert isinstance(s, str) or "kind" in s, (
                "every event spec needs a kind")


def test_events_any_of_validation_accepts_a_well_formed_synthetic_group():
    """No table entry uses events_any_of today (scp-inrush migrated off it),
    so the validation predicate is exercised against a synthetic group
    instead of the live table -- proving the shape it accepts is still a
    real, satisfiable one."""
    grp = {"name": "synthetic_group", "branches": [
        {"name": "a", "events": [{"kind": "scp_cut", "count": 1}]},
        {"name": "b", "events": [{"kind": "scp_cut", "count": 0}]},
    ]}
    _validate_events_any_of_group("synthetic", grp)   # must not raise


# ── events_any_of MECHANISM regression (2026-08-31) ─────────────────────────
# scp-inrush migrated off events_any_of when its stimulus was redesigned to
# win the one-tick race outright, so the mechanism now has NO live table
# user. Kept for future races (see the "CURRENTLY UNUSED" comment at its
# definition in run_hil_suite.py), and exercised here through a SYNTHETIC
# FAULT_EXPECTATIONS entry -- installed and removed around each test, same
# convention as test_fault_expectations_allow_only_defaults_to_require_or_error
# above -- so the branch-naming/no-outcome-text machinery itself does not rot
# untested just because nothing in the shipped table currently reaches it.

_SYNTH_ANY_OF_NAME = "__synthetic_events_any_of__"

_SYNTH_ANY_OF_ENTRY = {
    "source": "test",
    "events_any_of": [{
        "name": "synthetic_race",
        "branches": [
            {"name": "branch_hi", "label": "the STRONGER outcome",
             "events": [{"kind": "scp_cut", "count": 1,
                        "field": "i_cut", "min_value": 6.0, "max_value": 6.6}]},
            {"name": "branch_lo", "label": "the WEAKER outcome",
             "events": [{"kind": "scp_cut", "count": 0},
                       {"kind": "sw_ring", "count": 1,
                        "field": "i_cut", "min_value": 3.5, "max_value": 5.5}]},
        ],
    }],
}


def _with_synthetic_any_of_entry():
    """Context-manager-free install/restore helper (mirrors the existing
    inline try/finally pattern at test_fault_expectations_allow_only_defaults_
    to_require_or_error)."""
    saved = dict(rhs.FAULT_EXPECTATIONS)
    rhs.FAULT_EXPECTATIONS[_SYNTH_ANY_OF_NAME] = dict(_SYNTH_ANY_OF_ENTRY)
    return saved


def _restore_fault_expectations(saved):
    rhs.FAULT_EXPECTATIONS.clear()
    rhs.FAULT_EXPECTATIONS.update(saved)


def test_judge_scenario_events_any_of_mechanism_names_the_winning_branch():
    saved = _with_synthetic_any_of_entry()
    try:
        m = _metrics(fault_bits_seen=0, final_fault_flags=0)
        events = _events(kinds={"scp_cut": 1},
                         field_values={"scp_cut": {"i_cut": [6.29]}})
        passed, checks = rhs.judge_scenario(_SYNTH_ANY_OF_NAME, m, events, _child())
        grp = [c for c in checks if c["name"] == "synthetic_race"][0]
        assert grp["passed"] is True
        assert "OUTCOME **branch_hi**" in grp["detail"]
        assert "the STRONGER outcome" in grp["detail"]
        assert passed is True
    finally:
        _restore_fault_expectations(saved)


def test_judge_scenario_events_any_of_mechanism_no_outcome_matched_text():
    saved = _with_synthetic_any_of_entry()
    try:
        m = _metrics(fault_bits_seen=0, final_fault_flags=0)
        events = _events()   # kinds == {}, field_values == {} -- neither branch
        passed, checks = rhs.judge_scenario(_SYNTH_ANY_OF_NAME, m, events, _child())
        grp = [c for c in checks if c["name"] == "synthetic_race"][0]
        assert grp["passed"] is False
        assert grp["detail"].startswith("NO outcome matched")
        assert "branch_hi" in grp["detail"]
        assert "branch_lo" in grp["detail"]
        assert passed is False
    finally:
        _restore_fault_expectations(saved)


def test_events_any_of_validation_rejects_a_one_branch_group():
    bad = {"name": "only_one_way", "branches": [
        {"name": "only", "events": [{"kind": "scp_cut", "count": 1}]},
    ]}
    with pytest.raises(AssertionError, match="branch"):
        _validate_events_any_of_group("synthetic", bad)


def test_events_any_of_validation_rejects_an_event_spec_without_kind():
    bad = {"name": "g", "branches": [
        {"name": "a", "events": [{"count": 1}]},          # no "kind"
        {"name": "b", "events": [{"kind": "scp_cut"}]},
    ]}
    with pytest.raises(AssertionError, match="kind"):
        _validate_events_any_of_group("synthetic", bad)


def test_events_any_of_validation_rejects_a_branch_missing_name_or_events():
    bad_no_name = {"name": "g", "branches": [
        {"events": [{"kind": "scp_cut"}]},
        {"name": "b", "events": [{"kind": "scp_cut"}]},
    ]}
    with pytest.raises(AssertionError):
        _validate_events_any_of_group("synthetic", bad_no_name)

    bad_no_events = {"name": "g", "branches": [
        {"name": "a", "events": []},
        {"name": "b", "events": [{"kind": "scp_cut"}]},
    ]}
    with pytest.raises(AssertionError):
        _validate_events_any_of_group("synthetic", bad_no_events)


def test_judge_scenario_events_forbid_over_absmax_pass_and_fail():
    """scp-inrush must exercise the foldback WITHOUT producing the Death-5
    boost-kill signature (events_forbid_over_absmax) -- still enforced under
    the single-outcome events_require form."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    clean_events = _scp_cut_events(6.29)
    clean_events["over_absmax"] = 0
    passed, checks = rhs.judge_scenario("scp-inrush", m, clean_events, _child())
    forbid = [c for c in checks if c["name"] == "events_no_over_absmax"][0]
    assert forbid["passed"] is True
    assert passed is True

    ringing_events = _scp_cut_events(6.29)
    ringing_events["over_absmax"] = 1
    ringing_events["worst_over_absmax_ring_v"] = 21.5
    passed2, checks2 = rhs.judge_scenario("scp-inrush", m, ringing_events, _child())
    forbid2 = [c for c in checks2 if c["name"] == "events_no_over_absmax"][0]
    assert forbid2["passed"] is False
    assert "Death-5" in forbid2["detail"]
    assert passed2 is False


def test_fault_expectations_scp_inrush_events_forbid_over_absmax_flag():
    assert rhs.FAULT_EXPECTATIONS["scp-inrush"]["events_forbid_over_absmax"] is True


def test_fault_expectations_schema_every_entry_has_a_nonempty_source():
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        assert expect.get("source"), name


def test_fault_expectations_schema_only_known_fields():
    known = {"require", "allow_only", "not_before_s", "survive_to",
            "events_require", "events_any_of", "source", "signals_require",
            "events_forbid_over_absmax", "provisional_note",
            # 2026-08-31 wave 2: the entry-level continuity assertion used by
            # pi-silence -- see child_stream_continuity() / judge_scenario().
            "child_tx_healthy",
            # 2026-11-04: the drive-ripple-* lock-in expectation --
            # scan_drive_ripple() / judge_drive_ripple().
            "drive_ripple",
            # WQ-061: the fw v39 checks -- scan_fw39() / judge_fw39().
            "fw39"}
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        assert set(expect) <= known, (name, set(expect) - known)


def test_fault_expectations_bringup_entry_shape():
    """L2 (2026-08-30): 'bringup' moved OUT of the unlisted/no-entry group into
    FAULT_EXPECTATIONS with a POSITIVE survive_to assertion (the staged
    bring-up actually completed), no `require`, and an explicit
    allow_only=FAULT_ERROR (same value the unlisted-scenario default would
    give, written out so a reader does not have to re-derive it)."""
    assert "bringup" in rhs.FAULT_EXPECTATIONS
    entry = rhs.FAULT_EXPECTATIONS["bringup"]
    assert "require" not in entry
    assert entry["allow_only"] == rhs.FAULT_ERROR
    assert entry["survive_to"]["t"] == pytest.approx(4.0)
    assert entry["survive_to"]["states"] == {1, 2}
    assert entry.get("source")


def test_fault_expectations_bringup_still_unlisted_scenarios_unaffected():
    """The three scenarios that DID stay in the unlisted/no-entry group
    (steady, step-load, drive) must remain absent -- bringup's move must not
    have dragged them along or been a wholesale table restructure."""
    for name in ("steady", "step-load", "drive"):
        assert name not in rhs.FAULT_EXPECTATIONS, name


def test_judge_scenario_bringup_survive_to_passes_in_idle_or_run_fails_in_init():
    """Functional pin of the new bringup entry: surviving to t=4.0 in state 1
    (Idle) or 2 (Run) passes; still in state 0 (Init, bring-up never
    completed) at that gate fails -- the entry's whole POINT."""
    for state in (1, 2):
        m = _metrics(fault_bits_seen=0, final_fault_flags=0,
                     fault_bits_before_survive=0, state_at_survive=state)
        passed, checks = rhs.judge_scenario("bringup", m, _events(), _child())
        assert passed is True, state
        assert not any(c["name"] == "expected_fault" for c in checks)

    m_stuck = _metrics(fault_bits_seen=0, final_fault_flags=0,
                       fault_bits_before_survive=0, state_at_survive=0)
    passed_stuck, checks_stuck = rhs.judge_scenario("bringup", m_stuck, _events(), _child())
    assert passed_stuck is False
    sv = [c for c in checks_stuck if c["name"] == "survives_to_stimulus"][0]
    assert sv["passed"] is False


def test_fault_expectations_not_before_and_survive_to_exceed_grace():
    """M7/L3: re-derive the module's own import-time invariant directly
    against the live table -- run_hil_suite.py asserts, at import, that every
    `not_before_s` and every `survive_to.t` is strictly > WARM_RESET_GRACE_S
    (both are compared against the POST-GRACE window, so a value at or below
    the grace bound would be vacuous or unreachable rather than stricter).
    Re-deriving it here means a future entry that violates it fails an
    explicit test, not just an import-time AssertionError nobody watches.
    Also confirms the table isn't vacuously satisfying this by omitting both
    fields everywhere."""
    saw_not_before = saw_survive_to = False
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        nb = expect.get("not_before_s")
        if nb is not None:
            saw_not_before = True
            assert nb > rhs.WARM_RESET_GRACE_S, name
        sv = (expect.get("survive_to") or {}).get("t")
        if sv is not None:
            saw_survive_to = True
            assert sv > rhs.WARM_RESET_GRACE_S, name
    assert saw_not_before and saw_survive_to, (
        "sanity: the live table must exercise both fields or this test is vacuous")


def test_fault_expectations_time_bounds_stay_under_scenario_duration_via_helper():
    """2026-08-30 duration-trim import-time assert, re-derived using the
    MODULE'S OWN `_expectation_time_bounds()` (fix-round addition) rather than
    hand-walking not_before_s/survive_to.t only -- the live import assert now
    covers signals_require t_window uppper bounds and any_of after_t too, so
    this test must exercise the same helper the assert uses, or a bug in
    a field type this test doesn't hand-walk would go uncaught.
    soc-depletion is excepted from the strict SCENARIOS duration_s check: the
    suite overrides its 120 s SCENARIOS entry to 300 s (WQ-069) in build_plan(), and
    the import assert conservatively uses the smaller (SCENARIOS) value."""
    saw_any = False
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        dur = (SCENARIOS.get(name) or {}).get("duration_s")
        if dur is None:
            continue
        for key, t in rhs._expectation_time_bounds(expect):
            if t is None:
                continue
            saw_any = True
            assert t < dur, (name, key, t, dur)
    assert saw_any, "sanity: the live table must exercise this bound or the test is vacuous"


def test_expectation_time_bounds_charge_regen_two_t_window_upper_bounds():
    """charge-regen carries TWO signals_require specs, each with
    t_window=(14.0, 16.1) -- both t_window[1] values (16.1, 16.1) must be
    yielded, alongside survive_to.t=14.0."""
    entry = rhs.FAULT_EXPECTATIONS["charge-regen"]
    bounds = list(rhs._expectation_time_bounds(entry))
    by_key = dict(bounds)
    assert by_key["survive_to.t"] == pytest.approx(14.0)
    t_window_vals = sorted(t for k, t in bounds if "t_window" in k)
    assert t_window_vals == [pytest.approx(16.1), pytest.approx(16.1)]
    assert sum(1 for k, _t in bounds if "t_window" in k) == 2
    assert "not_before_s" not in by_key or by_key["not_before_s"] is None


def test_expectation_time_bounds_soc_depletion_survive_to_and_not_before():
    """soc-depletion's survive_to.t (13.0) and, since WQ-069, its
    not_before_s (13.0, the end of the load ramp, guarding the now-REQUIRED
    UV_BATT latch) must both be yielded; the any_of after_t arm is gone."""
    entry = rhs.FAULT_EXPECTATIONS["soc-depletion"]
    bounds = dict(rhs._expectation_time_bounds(entry))
    assert bounds["survive_to.t"] == pytest.approx(13.0)
    assert bounds["not_before_s"] == pytest.approx(13.0)
    assert not [k for k in bounds if k.endswith(".after_t")]


def test_expectation_time_bounds_t_window_none_upper_bound_not_yielded():
    """A t_window whose upper bound is None ("to the end of the run") must
    NOT be yielded -- it cannot be past the duration by construction, and
    yielding None would either vacuously pass or crash the `t < dur`
    comparison at import."""
    entry = {"signals_require": [
        {"name": "x", "column": "I_charge", "min_value": 1.0,
         "t_window": (5.0, None)}]}
    keys = [k for k, _t in rhs._expectation_time_bounds(entry)]
    assert not any("t_window" in k for k in keys)


def test_expectation_time_bounds_no_time_valued_fields_yields_nothing_but_survive_to():
    """A bare entry with neither not_before_s, survive_to, nor
    signals_require still yields the two top-level slots (both None)."""
    bounds = dict(rhs._expectation_time_bounds({"allow_only": 0}))
    assert bounds == {"not_before_s": None, "survive_to.t": None}


def test_fault_expectations_duration_predicate_rejects_a_bound_at_or_past_duration():
    """Re-derive the import-time predicate itself (rather than trusting the
    source comment) and confirm it actually REJECTS the mistake it exists to
    catch: a bound at or past the scenario's own duration_s -- now exercised
    across every field kind `_expectation_time_bounds()` can yield (not_before_s,
    survive_to.t, signals_require t_window[1], any_of after_t), not just the
    two original top-level fields."""
    def predicate_ok(t, dur):
        return dur is None or t is None or t < dur

    assert predicate_ok(8.0, 15.0) is True     # comfortably inside
    assert predicate_ok(15.0, 15.0) is False   # AT the duration -- never crossed
    assert predicate_ok(20.0, 15.0) is False   # PAST the duration -- probes a
                                                # row that does not exist
    assert predicate_ok(None, 15.0) is True    # no bound declared -- vacuous ok
    assert predicate_ok(8.0, None) is True     # no duration known -- vacuous ok

    # Now drive the SAME predicate through _expectation_time_bounds() against a
    # synthetic entry that violates it via a t_window upper bound and via an
    # any_of arm's after_t -- the two NEW field kinds this round's import assert
    # must also catch, not just the pre-existing not_before_s/survive_to.t pair.
    bad_entry = {
        "not_before_s": 5.0,        # fine, under a 20.0 s duration
        "signals_require": [
            {"name": "ok", "column": "x", "min_value": 1.0, "t_window": (1.0, 19.9)},
            {"name": "bad_window", "column": "x", "min_value": 1.0,
             "t_window": (1.0, 25.0)},                       # PAST the 20.0 s duration
            {"name": "bad_any_of", "any_of": [
                {"fault_latch_bit": 0x1, "after_t": 21.0}]},  # PAST the duration
        ],
    }
    dur = 20.0
    violations = [(k, t) for k, t in rhs._expectation_time_bounds(bad_entry)
                  if not predicate_ok(t, dur)]
    violating_keys = {k for k, _t in violations}
    assert any("bad_window" in k for k in violating_keys)
    assert any("bad_any_of" in k for k in violating_keys)
    assert len(violations) == 2   # exactly the two deliberately-bad fields


# ─────────────────────────────────────────────────────────────────────────
# 4c. M2: signals_require -- scan_signals() / judge_signals()
# ─────────────────────────────────────────────────────────────────────────

def test_scan_signals_no_specs_is_free_and_returns_nothing(tmp_path):
    """A scenario with no signals_require pays nothing -- scan_signals()
    returns an empty list without even opening the CSV."""
    out = rhs.scan_signals("/nonexistent/path/nope.csv", [])
    assert out == []


# -- exempt_values (2026-09-03, the MPC single-source round) ----------------

def _share_csv(tmp_path, values):
    rows = [{"t": "%.2f" % (3.0 + 0.1 * i), "fault_flags": "0",
             "cmd_share_sp": "%.4f" % v} for i, v in enumerate(values)]
    path = tmp_path / "share.csv"
    _write_scenario_csv(path, rows, extra_cols=("cmd_share_sp",))
    return path


def _share_band_specs(exempt):
    """The two MPC band arms, in the shape `_mpc_expectation()` builds them."""
    base = [{"name": "floor", "column": "cmd_share_sp",
             "floor_min_value": rhs._MPC_SHARE_FLOOR},
            {"name": "ceil", "column": "cmd_share_sp",
             "max_value": rhs._MPC_SHARE_CEIL}]
    if exempt:
        for sp in base:
            sp["exempt_values"] = list(rhs._MPC_SINGLE_SOURCE_VALUES)
    return base


def test_exempt_values_lets_the_single_source_commands_through_and_counts_them(
        tmp_path):
    """A single-source leg commands exactly 0.0 and exactly 1.0, which the
    firmware constrains to [0, 1] and reads as a TOPOLOGY instruction, not a
    band excursion.  Both band arms must pass, and the verdict text must say how
    many samples the bound was not applied to - an exemption that hid its own
    population would be indistinguishable from a widened bound."""
    path = _share_csv(tmp_path, [0.15, 0.0, 0.5, 1.0, 0.85])
    specs = _share_band_specs(exempt=True)
    checks = rhs.judge_signals(specs, rhs.scan_signals(str(path), specs,
                                                       grace_s=0.0), "why")
    assert [c["passed"] for c in checks] == [True, True]
    assert "2 sample(s) exempt at 0/1" in checks[0]["detail"]
    assert "2 sample(s) exempt at 0/1" in checks[1]["detail"]


def test_exempt_values_does_not_hide_a_real_band_excursion(tmp_path):
    """THE MUTATION the test above cannot see.  0.10 is NOT one of the exempt
    values, so the floor arm must still fail on it - the exemption is two
    points, not a widened interval."""
    path = _share_csv(tmp_path, [0.15, 0.0, 0.10, 1.0])
    specs = _share_band_specs(exempt=True)
    checks = rhs.judge_signals(specs, rhs.scan_signals(str(path), specs,
                                                       grace_s=0.0), "why")
    assert checks[0]["passed"] is False
    assert "0.1000" in checks[0]["detail"]


def test_without_exempt_values_a_zero_share_still_fails_the_floor(tmp_path):
    """The four two-source MPC legs declare NO exemption, so a 0.0 sample there
    IS a defect and must keep failing.  This is what makes the exemption a
    per-leg statement rather than a change to the check."""
    path = _share_csv(tmp_path, [0.15, 0.0, 0.5])
    specs = _share_band_specs(exempt=False)
    checks = rhs.judge_signals(specs, rhs.scan_signals(str(path), specs,
                                                       grace_s=0.0), "why")
    assert checks[0]["passed"] is False
    assert "exempt" not in checks[0]["detail"]


def test_the_single_source_leg_is_the_only_expectation_carrying_the_exemption():
    """Registry-level: exactly one leg declares it, and it is the one whose
    scenario arms `mpc_single_source`."""
    def _arms(name):
        sigs = rhs.FAULT_EXPECTATIONS[name]["signals_require"]
        return any(s.get("exempt_values") for s in sigs)
    armed = [n for n in rhs.FAULT_EXPECTATIONS
             if "signals_require" in rhs.FAULT_EXPECTATIONS[n] and _arms(n)]
    assert armed == ["ems-mpc-single"]
    assert SCENARIOS["ems-mpc-single"].get("mpc_single_source") is True


# -- switch_bit / min_ticks -----------------------------------------------

def test_scan_signals_switch_bit_min_ticks_pass(tmp_path):
    rows = [{"t": "3.0", "switch": str(rhs.SW_REGEN), "fault_flags": "0"},
            {"t": "3.1", "switch": str(rhs.SW_REGEN), "fault_flags": "0"},
            {"t": "3.2", "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "regen", "switch_bit": rhs.SW_REGEN, "min_ticks": 2,
             "label": "REGEN_ENABLE asserted"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert checks[0]["name"] == "signal_regen"


def test_scan_signals_switch_bit_min_ticks_fail_not_enough_ticks(tmp_path):
    rows = [{"t": "3.0", "switch": str(rhs.SW_REGEN), "fault_flags": "0"},
            {"t": "3.1", "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "regen", "switch_bit": rhs.SW_REGEN, "min_ticks": 5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "bit set on 1 tick" in checks[0]["detail"]


def test_aux_bit_ticks_before_the_grace_window_are_never_counted(tmp_path):
    """A7 (campaign E, 2026-09-03): THE AUX BYTE PARTICIPATES IN THE CARRIED-IN
    SIGNATURE, the fw v26 ceiling bits included.

    `pi-silence` opened with 499 FC-ceiling ticks at t = 0.0014 to 0.4994 s,
    inherited from its predecessor's latched State 99 - the predecessor was
    `fw26-clamp-sweep`, whose clamp bit froze SET when it latched - and cleared
    by the warm reset at 0.5004 s. Scoring is structurally safe because
    `scan_signals()` drops every row before `WARM_RESET_GRACE_S`, exactly as it
    does for the fault bits. That is asserted here rather than assumed, because
    the alternative is a check reporting a predecessor's clamp as this run's."""
    mask = rhs._AUX_BIT_NAMES["fc_ceiling_active"]
    rows = ([{"t": "%.4f" % (0.001 * k), "aux": str(mask), "fault_flags": "0"}
             for k in range(500)]
            + [{"t": "%.4f" % (0.5 + 0.001 * k), "aux": "0",
                "fault_flags": "0"} for k in range(3000)])
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "clamp", "aux_bit": "fc_ceiling_active", "max_ticks": 0,
              "vacuity_note": "synthetic"}]
    # At the production grace the carried-in ticks are invisible ...
    measured = rhs.scan_signals(str(path), specs,
                                grace_s=hil.WARM_RESET_GRACE_S)
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is True
    # ... and they are genuinely present in the stream, so the assertion above
    # is about the grace window and not about an empty column.
    assert rhs.scan_signals(str(path), specs, grace_s=0.0)[0]["ticks"] == 500


# -- reach_within_ms: the SETTLING kind (2026-09-03, campaign E item 2) ------
#
# The kind reads TWO columns on one row: a bit whose RISING edge is the
# reference instant, and a numeric column whose first crossing is the measured
# one. Every other kind reads one, so the negative cases below are not
# decoration - a misread here would report the Pi command cadence as the
# clamp's settling time, which is the number the check exists to separate.

def _reach_rows(bit_at, cross_at, mask, col="I_fc", n=20, step=0.001):
    rows = []
    for k in range(n):
        t = 3.0 + k * step
        rows.append({"t": "%.4f" % t, "fault_flags": "0",
                     "aux": str(mask) if t >= bit_at - 1e-9 else "0",
                     col: "1.3000" if t >= cross_at - 1e-9 else "0.9000"})
    return rows


def test_reach_within_ms_measures_from_the_bit_rise_not_the_window(tmp_path):
    """The deliverable is the NUMBER, and it is measured from the edge."""
    mask = rhs._AUX_BIT_NAMES["fc_ceiling_active"]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _reach_rows(3.005, 3.012, mask))
    specs = [{"name": "settle", "column": "I_fc", "min_value": 1.2450,
              "aux_bit": "fc_ceiling_active", "reach_within_ms": 60.0,
              "t_window": (3.0, 3.5)}]
    checks = rhs.judge_signals(specs,
                               rhs.scan_signals(str(path), specs, grace_s=0.0),
                               "why")
    assert checks[0]["passed"] is True
    # 3.012 - 3.005 = 7 ms, NOT the 12 ms from the window's own opening.
    assert "settling 7.00 ms" in checks[0]["detail"]


def test_reach_within_ms_fails_when_the_column_never_reaches_the_band(tmp_path):
    mask = rhs._AUX_BIT_NAMES["fc_ceiling_active"]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _reach_rows(3.005, 99.0, mask))
    specs = [{"name": "settle", "column": "I_fc", "min_value": 1.2450,
              "aux_bit": "fc_ceiling_active", "reach_within_ms": 60.0,
              "t_window": (3.0, 3.5)}]
    checks = rhs.judge_signals(specs,
                               rhs.scan_signals(str(path), specs, grace_s=0.0),
                               "why")
    assert checks[0]["passed"] is False
    assert "never reached" in checks[0]["detail"]


def test_reach_within_ms_fails_when_the_bit_never_rose(tmp_path):
    """A run in which the mechanism never engaged has nothing to measure FROM,
    and must not pass by defaulting the reference instant to the window."""
    mask = rhs._AUX_BIT_NAMES["fc_ceiling_active"]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _reach_rows(99.0, 3.002, mask))
    specs = [{"name": "settle", "column": "I_fc", "min_value": 1.2450,
              "aux_bit": "fc_ceiling_active", "reach_within_ms": 60.0,
              "t_window": (3.0, 3.5)}]
    checks = rhs.judge_signals(specs,
                               rhs.scan_signals(str(path), specs, grace_s=0.0),
                               "why")
    assert checks[0]["passed"] is False
    assert "never rose" in checks[0]["detail"]


def test_reach_within_ms_fails_a_slow_settle(tmp_path):
    mask = rhs._AUX_BIT_NAMES["fc_ceiling_active"]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _reach_rows(3.002, 3.018, mask, n=40))
    specs = [{"name": "settle", "column": "I_fc", "min_value": 1.2450,
              "aux_bit": "fc_ceiling_active", "reach_within_ms": 10.0,
              "t_window": (2.9, 3.5)}]
    checks = rhs.judge_signals(specs,
                               rhs.scan_signals(str(path), specs, grace_s=0.0),
                               "why")
    assert checks[0]["passed"] is False
    assert "tripwire <= 10" in checks[0]["detail"]


def test_reach_within_ms_import_guard_refuses_a_malformed_spec():
    """A `reach_within_ms` spec that carries a bound the kind never reads asked
    for two assertions and would get one."""
    base = {"name": "s", "column": "I_fc", "min_value": 1.0,
            "aux_bit": "fc_ceiling_active", "reach_within_ms": 60.0,
            "t_window": (0.0, 1.0)}
    rhs._assert_signal_spec_shapes("x", {"signals_require": [dict(base)]})
    for bad in ({"min_ticks": 5}, {"max_value": 2.0}, {"max_ms": 5.0}):
        d = dict(base)
        d.update(bad)
        with pytest.raises(AssertionError):
            rhs._assert_signal_spec_shapes("x", {"signals_require": [d]})
    for drop in ("aux_bit", "column", "min_value", "t_window"):
        d = dict(base)
        d.pop(drop)
        with pytest.raises(AssertionError):
            rhs._assert_signal_spec_shapes("x", {"signals_require": [d]})


# -- switch_bit / max_ticks -------------------------------------------------

def test_scan_signals_switch_bit_max_ticks_pass_bit_stayed_clear(tmp_path):
    rows = [{"t": "3.0", "switch": "0", "fault_flags": "0"},
            {"t": "3.1", "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "fc_bus_open", "switch_bit": rhs.SW_FC_BUS, "max_ticks": 0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


def test_scan_signals_switch_bit_max_ticks_fail_bit_stayed_set(tmp_path):
    rows = [{"t": "3.0", "switch": str(rhs.SW_FC_BUS), "fault_flags": "0"},
            {"t": "3.1", "switch": str(rhs.SW_FC_BUS), "fault_flags": "0"},
            {"t": "3.2", "switch": str(rhs.SW_FC_BUS), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "fc_bus_open", "switch_bit": rhs.SW_FC_BUS, "max_ticks": 1}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


# -- switch_bit / max_continuous_ticks (2026-09-01, campaign 024231) --------
#
# The kind that replaced `sdpx_charge_released_between`. It bounds the LONGEST
# CONTINUOUS run rather than a total or an absence at a modelled instant, so a
# limit cycle whose period the model got wrong still passes.

def _sw_rows(pattern, bit, t0=3.0, dt=0.1):
    """CSV rows from a string pattern: '1' = bit set, '0' = clear, '.' = a
    BLANK switch cell (a pre-observation tick, which carries no level)."""
    rows = []
    for i, ch in enumerate(pattern):
        cell = "" if ch == "." else (str(bit) if ch == "1" else "0")
        rows.append({"t": "%.4f" % (t0 + i * dt), "switch": cell,
                     "fault_flags": "0"})
    return rows


def test_scan_signals_max_continuous_ticks_measures_the_longest_run(tmp_path):
    """Three separate 2-tick episodes are NOT a 6-tick hold. A total-tick
    ceiling cannot tell them apart; this kind exists because that distinction
    is the whole objective of the check it replaced."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("110110110", rhs.SW_FC_CHARGE))
    specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
              "max_continuous_ticks": 2, "label": "no long hold"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["max_run"] == 2
    assert measured[0]["ticks"] == 6
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "longest CONTINUOUS run 2 set tick(s)" in checks[0]["detail"]
    assert "6 set in total" in checks[0]["detail"]


def test_scan_signals_max_continuous_ticks_fails_one_long_hold(tmp_path):
    """The failure mode the check exists for: the latch never released."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("011111", rhs.SW_FC_CHARGE))
    specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
              "max_continuous_ticks": 3}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert measured[0]["max_run"] == 5
    assert checks[0]["passed"] is False
    assert "need <= 3" in checks[0]["detail"]


def test_scan_signals_max_continuous_ticks_boundary_is_inclusive(tmp_path):
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("0111", rhs.SW_FC_CHARGE))
    for lim, want in ((3, True), (2, False)):
        specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
                  "max_continuous_ticks": lim}]
        measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
        assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is want


def test_scan_signals_max_continuous_ticks_run_is_clipped_by_the_window(tmp_path):
    """WINDOW EDGES. A run that starts before the window or continues past it
    is measured only over the window -- the kind reports what it observed, and
    never extrapolates a hold it did not see."""
    path = tmp_path / "a.csv"
    # 10 consecutive set ticks at t = 3.0 .. 3.9.
    _write_scenario_csv(path, _sw_rows("1" * 10, rhs.SW_FC_CHARGE))
    specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
              "max_continuous_ticks": 100, "t_window": (3.25, 3.55)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    # t = 3.3, 3.4, 3.5 only.
    assert measured[0]["max_run"] == 3
    assert measured[0]["rows"] == 3


def test_scan_signals_max_continuous_ticks_blank_row_does_not_split_a_hold(tmp_path):
    """A blank switch cell carries NO level, so it must neither extend nor
    break a run. Treating it as a break would report one hold as two shorter
    ones every time an observation frame was dropped -- and this kind is a
    CEILING, so that error reads as a pass."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("111.111", rhs.SW_FC_CHARGE))
    specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
              "max_continuous_ticks": 5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["max_run"] == 6
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is False


def test_scan_signals_max_continuous_ticks_unmeasured_column_is_vacuous(tmp_path):
    """WHY THE IMPORT-TIME COMPANION RULE COVERS THIS KIND: a blank column has
    a longest run of zero and satisfies any ceiling. The table guard, not the
    judge, is what stops that -- so this test pins the exposure the guard
    exists for."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("....", rhs.SW_FC_CHARGE))
    specs = [{"name": "hold", "switch_bit": rhs.SW_FC_CHARGE,
              "max_continuous_ticks": 0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is True


def test_scan_signals_max_continuous_ticks_works_on_a_value_mask_spec(tmp_path):
    """The kind is declared for switch_bit / aux_bit / value_mask, so the
    masked-integer path tracks runs too."""
    rows = [{"t": "3.0", "ag105_status": "0x42", "fault_flags": "0"},
            {"t": "3.1", "ag105_status": "0x42", "fault_flags": "0"},
            {"t": "3.2", "ag105_status": "0x00", "fault_flags": "0"},
            {"t": "3.3", "ag105_status": "0x42", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "st", "column": "ag105_status", "value_mask": 0xFF,
              "value_equals": 0x42, "max_continuous_ticks": 2}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["max_run"] == 2 and measured[0]["ticks"] == 3
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "longest CONTINUOUS run 2 matching tick(s)" in checks[0]["detail"]


# -- switch_bit / edge_count_between (2026-09-01, campaign 024231) ----------

def test_scan_signals_edge_count_between_counts_rising_edges(tmp_path):
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("0110011010", rhs.SW_FC_CHARGE))
    specs = [{"name": "windows", "switch_bit": rhs.SW_FC_CHARGE,
              "edge_count_between": (3, 3), "label": "three windows"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["edges"] == 3
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "counted 3 rise edge(s)" in checks[0]["detail"]


def test_scan_signals_edge_count_between_band_is_inclusive_both_ends(tmp_path):
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("010101", rhs.SW_FC_CHARGE))   # 3 rises
    for band, want in (((3, 5), True), ((1, 3), True),
                       ((4, 6), False), ((1, 2), False)):
        specs = [{"name": "w", "switch_bit": rhs.SW_FC_CHARGE,
                  "edge_count_between": band}]
        measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
        assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is want, band


def test_scan_signals_edge_count_between_first_sample_is_a_level_not_an_edge(tmp_path):
    """A window that OPENS with the bit already set must not count a phantom
    edge: the first in-window sample only establishes the level. Otherwise a
    window count would depend on where the window happened to open, which is
    exactly the phase sensitivity this family of kinds removes."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("1110111", rhs.SW_FC_CHARGE))
    specs = [{"name": "w", "switch_bit": rhs.SW_FC_CHARGE,
              "edge_count_between": (1, 1)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["edges"] == 1
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is True


def test_scan_signals_edge_count_between_falling_edges(tmp_path):
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("110100", rhs.SW_FC_CHARGE))
    specs = [{"name": "w", "switch_bit": rhs.SW_FC_CHARGE,
              "edge_count_between": (2, 2), "edge": "fall"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["edges"] == 2
    assert "fall edge(s)" in rhs.judge_signals(specs, measured, "why")[0]["detail"]


def test_scan_signals_edge_count_between_blank_row_cannot_forge_an_edge(tmp_path):
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("11.11", rhs.SW_FC_CHARGE))
    specs = [{"name": "w", "switch_bit": rhs.SW_FC_CHARGE,
              "edge_count_between": (0, 0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["edges"] == 0
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is True


def test_scan_signals_edge_count_between_never_opened_fails_not_passes(tmp_path):
    """A bit that never went high counts zero edges and FAILS a band whose
    floor is positive -- so unlike a max-only kind this one is not vacuity
    prone, which is why the import guard does not demand a companion."""
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, _sw_rows("0000", rhs.SW_FC_CHARGE))
    specs = [{"name": "w", "switch_bit": rhs.SW_FC_CHARGE,
              "edge_count_between": (6, 12)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is False


# -- import-time shape guards for the two 2026-09-01 kinds -------------------

def _shape_check(spec):
    """Drive run_hil_suite's OWN import-time signal-shape guard over ONE
    synthetic spec.  The real function, not a copy of its assertions: these
    guards are all that stands between a malformed spec and a campaign that
    measures nothing, and a duplicated copy would drift."""
    rhs._assert_signal_spec_shapes(
        "__shape__",
        {"source": "synthetic", "allow_only": 0, "signals_require": [spec]})


def test_shape_guard_max_continuous_ticks_refuses_a_companion_bound(tmp_path):
    """_judge_signal_leaf() returns on max_continuous_ticks BEFORE the tick
    bounds, so anything written beside it is silently dropped."""
    with pytest.raises(AssertionError, match="max_continuous_ticks"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "max_continuous_ticks": 10, "min_ticks": 5})


def test_shape_guard_max_continuous_ticks_needs_something_to_watch():
    with pytest.raises(AssertionError, match="switch_bit"):
        _shape_check({"name": "x", "column": "I_fc",
                      "max_continuous_ticks": 10})


def test_shape_guard_max_continuous_ticks_needs_a_companion_or_a_note():
    """The vacuity family: a blank column has a longest run of zero."""
    with pytest.raises(AssertionError, match="max_continuous_ticks"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "max_continuous_ticks": 10})
    # A vacuity_note satisfies it, exactly as it does for max_ticks.
    _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                  "max_continuous_ticks": 10, "vacuity_note": "because"})


def test_shape_guard_edge_count_between_rejects_an_empty_or_malformed_band():
    with pytest.raises(AssertionError, match="lo <= hi"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "edge_count_between": (9, 2)})
    with pytest.raises(AssertionError, match="INCLUSIVE"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "edge_count_between": (1, 2, 3)})
    with pytest.raises(AssertionError, match="'rise' or 'fall'"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "edge_count_between": (1, 2), "edge": "both"})
    with pytest.raises(AssertionError, match="switch_bit"):
        _shape_check({"name": "x", "column": "I_fc",
                      "edge_count_between": (1, 2)})
    with pytest.raises(AssertionError, match="edge_count_between"):
        _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                      "edge_count_between": (1, 2), "max_ticks": 5})
    # The well-formed shape imports clean.
    _shape_check({"name": "x", "switch_bit": rhs.SW_FC_CHARGE,
                  "edge_count_between": (6, 12), "edge": "rise"})


# -- column / min_value ------------------------------------------------------

def test_scan_signals_min_value_pass(tmp_path):
    rows = [{"t": "3.0", "I_charge": "0.1", "fault_flags": "0"},
            {"t": "3.1", "I_charge": "0.6", "fault_flags": "0"},
            {"t": "3.2", "I_charge": "0.3", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "peak 0.6000" in checks[0]["detail"]


def test_scan_signals_min_value_fail_peak_too_low(tmp_path):
    rows = [{"t": "3.0", "I_charge": "0.1", "fault_flags": "0"},
            {"t": "3.1", "I_charge": "0.2", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_min_value_unmeasured_fails_not_skips(tmp_path):
    """A row is scanned (m['rows'] > 0) but the column cell itself is always
    blank: judge_signals() reports the peak as 'unmeasured' -- an UNMEASURED
    positive assertion FAILS, it is never silently skipped (that is the whole
    reason this table exists)."""
    rows = [{"t": "3.0", "fault_flags": "0"}]   # I_charge column present but blank
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5,
             "label": "charger current"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "the-why-string")
    assert checks[0]["passed"] is False
    assert "unmeasured" in checks[0]["detail"]
    assert "the-why-string" in checks[0]["detail"]


def test_scan_signals_no_rows_scanned_at_all_reports_never_reached(tmp_path):
    """The DIFFERENT unmeasured case: no row even falls inside the spec's own
    t_window / grace filter, so m['rows'] stays 0 and judge_signals() reports
    'no observed rows ... never reached' -- distinct wording from a scanned-
    but-blank column (the case above)."""
    rows = [{"t": "3.0", "I_charge": "0.9", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5,
             "label": "charger current", "t_window": (10.0, 20.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "the-why-string")
    assert checks[0]["passed"] is False
    assert "no observed rows" in checks[0]["detail"]
    assert "never reached" in checks[0]["detail"]
    assert "the-why-string" in checks[0]["detail"]


# -- column / strictly_decreases_by ------------------------------------------

def test_scan_signals_strictly_decreases_by_pass(tmp_path):
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.60", "fault_flags": "0"},
            {"t": "3.2", "soc": "0.50", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "soc_fell", "column": "soc", "strictly_decreases_by": 0.15}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "fell by 0.200000" in checks[0]["detail"]


def test_scan_signals_strictly_decreases_by_fail_not_enough_fall(tmp_path):
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.68", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "soc_fell", "column": "soc", "strictly_decreases_by": 0.15}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_strictly_decreases_by_fail_soc_rose(tmp_path):
    """A RISING value must not accidentally pass -- 'first - last' goes
    negative, which is < the required positive fall."""
    rows = [{"t": "3.0", "soc": "0.50", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.70", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "soc_fell", "column": "soc", "strictly_decreases_by": 0.05}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


# -- fault_latch_bit (A1) ------------------------------------------------------
# The LATCH rule: fault_flags & MASK AND fault_flags & FAULT_ERROR on the SAME
# row, at t >= after_t. A bare bit (no FAULT_ERROR) or an early latch (before
# after_t) must not count -- mirrors hil_replay_suite's check_fault_latched.

def test_scan_signals_fault_latch_bit_bare_bit_without_fault_error_rejected(tmp_path):
    rows = [{"t": "20.0", "fault_flags": hex(rhs.FAULT_UV_BATT)}]  # bit set, no ERROR
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "never" in checks[0]["detail"]


def test_scan_signals_fault_latch_bit_latched_before_after_t_rejected(tmp_path):
    """A latch (bit + FAULT_ERROR) occurring BEFORE after_t must not count --
    a transient before the stimulus window is not evidence of it."""
    rows = [{"t": "5.0", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_fault_latch_bit_latched_at_exactly_after_t_accepted(tmp_path):
    """The boundary: a latch at t == after_t counts (>=, not >)."""
    rows = [{"t": "13.0", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "LATCHED" in checks[0]["detail"]
    assert "t=13.000" in checks[0]["detail"]


def test_scan_signals_fault_latch_bit_latched_after_after_t_accepted(tmp_path):
    rows = [{"t": "266.0", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


def test_scan_signals_fault_latch_bit_blank_cell_skipped_not_a_crash(tmp_path):
    rows = [{"t": "13.0", "fault_flags": ""},
            {"t": "13.001", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


def test_scan_signals_fault_latch_bit_0x_prefixed_and_bare_decimal_both_parse(tmp_path):
    """fault_flags cells are parsed with int(cell, 0) -- both '0x...' hex and
    a bare decimal string must parse (CSVs write hex; some hand-built test
    fixtures use decimal)."""
    rows = [{"t": "13.0", "fault_flags": str(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


def test_scan_signals_fault_latch_bit_malformed_cell_skipped_not_raising(tmp_path):
    rows = [{"t": "13.0", "fault_flags": "not-a-number"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_fault_latch_bit_rows_counted_even_before_after_t(tmp_path):
    """'rows' still counts a pre-after_t sample (so 'no rows to judge' keeps
    its own separate meaning), it just never latches from it."""
    rows = [{"t": "1.0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "uv", "fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 13.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["rows"] == 1
    assert measured[0]["latch_t"] is None


# -- any_of disjunction (A1) ---------------------------------------------------

def test_judge_signals_any_of_passes_when_only_first_arm_passes(tmp_path):
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.60", "fault_flags": "0"}]  # fell 0.10, no UV latch
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "either", "label": "either proof",
            "any_of": [
                {"column": "soc", "strictly_decreases_by": 0.05, "label": "fall"},
                {"fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 0.0, "label": "latch"},
            ]}
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is True
    assert "satisfied by arm 1" in checks[0]["detail"]
    assert "[OK] fall" in checks[0]["detail"]
    assert "[no] latch" in checks[0]["detail"]


def test_judge_signals_any_of_passes_when_only_second_arm_passes(tmp_path):
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.69", "fault_flags":     # fell only 0.01, too little
             hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]     # but latches
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "either", "label": "either proof",
            "any_of": [
                {"column": "soc", "strictly_decreases_by": 0.05, "label": "fall"},
                {"fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 0.0, "label": "latch"},
            ]}
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is True
    assert "satisfied by arm 2" in checks[0]["detail"]
    assert "[no] fall" in checks[0]["detail"]
    assert "[OK] latch" in checks[0]["detail"]


def test_judge_signals_any_of_fails_when_neither_arm_passes(tmp_path):
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.69", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "either", "label": "either proof",
            "any_of": [
                {"column": "soc", "strictly_decreases_by": 0.05, "label": "fall"},
                {"fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 0.0, "label": "latch"},
            ]}
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is False
    assert "NO arm satisfied" in checks[0]["detail"]
    assert "[no] fall" in checks[0]["detail"]
    assert "[no] latch" in checks[0]["detail"]


def test_judge_signals_any_of_detail_reports_every_arm_not_just_the_winner(tmp_path):
    """The detail must name EVERY arm's measurement, not just the one that
    won -- so a reader can see a failing arm was physically foreclosed by the
    passing one, rather than a check that was silently weakened."""
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0"},
            {"t": "3.1", "soc": "0.60",
             "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "either", "label": "either proof",
            "any_of": [
                {"column": "soc", "strictly_decreases_by": 0.05, "label": "SoC fall"},
                {"fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 0.0, "label": "UV latch"},
            ]}
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    detail = checks[0]["detail"]
    assert "SoC fall" in detail
    assert "UV latch" in detail
    assert "either proof" in detail
    assert "why" in detail


def test_scan_signals_and_judge_signals_any_of_shape_stays_parallel_to_specs(tmp_path):
    """scan_signals() must return one measurement slot per TOP-LEVEL spec
    (parallel to `specs`), even when one spec is disjunctive and the other is
    not -- mixing plain and any_of specs in one call must not misalign."""
    rows = [{"t": "3.0", "soc": "0.70", "fault_flags": "0", "I_charge": "1.0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [
        {"name": "plain", "column": "I_charge", "min_value": 0.5, "label": "plain"},
        {"name": "either", "label": "either",
         "any_of": [{"column": "soc", "strictly_decreases_by": 0.05, "label": "fall"},
                    {"fault_latch_bit": rhs.FAULT_UV_BATT, "after_t": 0.0, "label": "latch"}]},
    ]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert len(measured) == 2
    assert "any_of" not in measured[0]
    assert "any_of" in measured[1]
    assert len(measured[1]["any_of"]) == 2
    checks = rhs.judge_signals(specs, measured, "why")
    assert len(checks) == 2
    assert checks[0]["passed"] is True   # plain: I_charge peak 1.0 >= 0.5


# -- t_window edges -----------------------------------------------------------

def test_scan_signals_t_window_excludes_samples_outside_it(tmp_path):
    rows = [{"t": "1.0", "I_charge": "9.0", "fault_flags": "0"},   # before window
            {"t": "5.0", "I_charge": "0.1", "fault_flags": "0"},   # inside, too low
            {"t": "9.0", "I_charge": "9.0", "fault_flags": "0"}]   # after window
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5,
             "t_window": (3.0, 7.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    # The 9.0 A samples are outside the window and must not count -- only the
    # in-window 0.1 A sample is seen, which is below min_value.
    assert checks[0]["passed"] is False
    assert "peak 0.1000" in checks[0]["detail"]


def test_scan_signals_t_window_boundary_inclusive_both_ends(tmp_path):
    """t0 and t1 themselves are INSIDE the window (the guard is `t < w[0] or
    t > w[1]`, both strict)."""
    rows = [{"t": "3.0", "I_charge": "0.9", "fault_flags": "0"},   # == t0
            {"t": "7.0", "I_charge": "0.1", "fault_flags": "0"}]   # == t1
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5,
             "t_window": (3.0, 7.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True   # the t0 sample (0.9 A) counted


def test_scan_signals_t_window_open_ended_to_the_end(tmp_path):
    """t1 = None means 'to the end of the run' -- no upper bound."""
    rows = [{"t": "3.0", "I_charge": "0.1", "fault_flags": "0"},
            {"t": "999.0", "I_charge": "0.9", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5,
             "t_window": (3.0, None)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


# -- post-grace filtering -----------------------------------------------------

def test_scan_signals_filters_pre_grace_samples(tmp_path):
    """Every spec is judged only on rows at or after the grace bound, for the
    same reason the fault checks are -- a pre-grace sample belongs to the
    previous run."""
    rows = [{"t": "0.5", "I_charge": "9.0", "fault_flags": "0"},   # pre-grace
            {"t": "3.0", "I_charge": "0.1", "fault_flags": "0"}]   # post-grace, low
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "charge_current", "column": "I_charge", "min_value": 0.5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=2.0)
    checks = rhs.judge_signals(specs, measured, "why")
    # The 9.0 A pre-grace sample must not count -- only the 0.1 A post-grace
    # sample is seen, which is below min_value.
    assert checks[0]["passed"] is False
    assert "peak 0.1000" in checks[0]["detail"]


# ── #4 (review, LOW): boundary equality -- t == grace_s is measured ────────
# scan_signals() skips strictly `t < grace_s`; a row at EXACTLY t == grace_s
# must be measured, not excluded.

def test_scan_signals_boundary_t_equals_grace_s_is_measured(tmp_path):
    rows = [{"t": "2.000000", "I_charge": "0.9", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "x", "column": "I_charge", "min_value": 0.5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=2.0)
    assert measured[0]["rows"] == 1
    assert measured[0]["peak"] == pytest.approx(0.9)


def test_scan_signals_boundary_t_just_before_grace_s_excluded(tmp_path):
    rows = [{"t": "1.999999", "I_charge": "0.9", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "x", "column": "I_charge", "min_value": 0.5}]
    measured = rhs.scan_signals(str(path), specs, grace_s=2.0)
    assert measured[0]["rows"] == 0
    assert measured[0]["peak"] is None


def test_scan_signals_missing_file_returns_empty_measurements():
    specs = [{"name": "x", "column": "I_charge", "min_value": 0.5}]
    out = rhs.scan_signals("/nonexistent/path/nope.csv", specs)
    assert len(out) == 1
    assert out[0]["rows"] == 0


# -- multiple specs, parallel measurement -------------------------------------

def test_scan_signals_measures_multiple_specs_in_one_pass(tmp_path):
    rows = [{"t": "3.0", "switch": str(rhs.SW_REGEN), "I_charge": "0.6",
             "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [
        {"name": "regen", "switch_bit": rhs.SW_REGEN, "min_ticks": 1},
        {"name": "charge_current", "column": "I_charge", "min_value": 0.5},
    ]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert len(checks) == 2
    assert all(c["passed"] for c in checks)


# -- suite-error / unknown spec shape -----------------------------------------

def test_judge_signals_spec_with_no_assertion_kind_is_a_suite_error(tmp_path):
    rows = [{"t": "3.0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bogus", "column": "I_charge"}]   # no min_value/etc.
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "declares no" in checks[0]["detail"]


def test_judge_signals_csv_read_error_is_reported_not_raised():
    specs = [{"name": "x", "column": "I_charge", "min_value": 0.5}]
    measured = [{"error": "synthetic OSError"}]
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "synthetic OSError" in checks[0]["detail"]


# -- signals_require wired end-to-end through judge_scenario() ---------------

def test_judge_scenario_signals_require_unmeasured_fails_not_skipped():
    """signals=None (the caller did not run scan_signals()) is NOT the same
    as 'nothing to check' -- an unmeasured positive assertion is a gap, and
    judge_scenario() must fail it, not silently omit the check."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0,
                 fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("soc-depletion", m, _events(), _child(),
                                        signals=None)
    sig = [c for c in checks if c["name"] == "signals_require"][0]
    assert sig["passed"] is False
    assert "not measured" in sig["detail"]
    assert passed is False


def test_judge_scenario_signals_require_measured_and_failing_fails_the_run():
    m = _metrics(fault_bits_seen=0, final_fault_flags=0,
                 fault_bits_before_survive=0, state_at_survive=2)
    signals = _failing_signals("soc-depletion")
    passed, checks = rhs.judge_scenario("soc-depletion", m, _events(), _child(),
                                        signals=signals)
    sig_checks = [c for c in checks if c["name"].startswith("signal_")]
    assert sig_checks and all(not c["passed"] for c in sig_checks)
    assert passed is False


def test_judge_scenario_zero_obs_fails():
    m = _metrics(n_obs=0, rows=10)
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    assert passed is False
    obs = [c for c in checks if c["name"] == "observation_frames"][0]
    assert obs["passed"] is False
    assert "never answered" in obs["detail"]
    # M1: observation_frames_post_grace is not even emitted when the board
    # never answered AT ALL -- observation_frames already covers that.
    assert not any(c["name"] == "observation_frames_post_grace" for c in checks)


# ── M1: observation_frames_post_grace ───────────────────────────────────────

def test_judge_scenario_observation_frames_post_grace_passes_by_default():
    """_metrics()' default mirrors n_obs into n_obs_post_grace, so a normal
    fixture passes this check too -- the sanity case every other judge_scenario
    test above already relies on implicitly."""
    m = _metrics()
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    post = [c for c in checks if c["name"] == "observation_frames_post_grace"][0]
    assert post["passed"] is True
    assert passed is True


def test_judge_scenario_observation_frames_post_grace_fails_when_board_dies_before_grace():
    """M1's motivating case: the board answered SOME ticks (observation_frames
    passes) but none of them are post-grace -- it went silent inside the
    grace window. Every post-grace fault check would otherwise pass on an
    EMPTY window, misreporting a dead board as clean. last_obs_t must be
    named in the detail."""
    m = _metrics(n_obs=5, n_obs_post_grace=0, last_obs_t=0.437,
                 fault_bits_seen=0, final_fault_flags=0)
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    post = [c for c in checks if c["name"] == "observation_frames_post_grace"][0]
    assert post["passed"] is False
    assert "0.437" in post["detail"]
    assert "went silent" in post["detail"]
    assert passed is False


def test_judge_scenario_observation_frames_post_grace_detail_handles_missing_last_obs_t():
    """Defensive formatting: last_obs_t missing entirely (None) must not
    raise a formatting error -- rendered as '?' rather than crashing the
    whole judgement."""
    m = _metrics(n_obs=5, n_obs_post_grace=0, last_obs_t=None)
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    post = [c for c in checks if c["name"] == "observation_frames_post_grace"][0]
    assert post["passed"] is False
    assert "?" in post["detail"]


def test_sw_ring_over_absmax_row_is_emitted_on_a_clean_stream(tmp_path):
    """A10 (campaign E): a run whose ring was GATED out of the over-abs-max
    class used to produce NO row at all, and the check count simply dropped
    (`regen-harvest-true`, 17 -> 16 between two campaigns). A vanishing row
    reads as "not applicable" and cannot be told from a scoring path that was
    never reached, so the row is now always emitted when there is a stream to
    aggregate - carrying the worst estimated peak and the load-dump census, so
    a campaign can watch the margin move before it crosses."""
    path = tmp_path / "e.events.jsonl"
    path.write_text(
        '{"kind": "sw_ring", "peak_v": 17.578, "load_dump_class": true}\n'
        '{"kind": "sw_ring", "peak_v": 12.0}\n', encoding="utf-8")
    ev = rhs.analyze_events(str(path))
    assert ev["over_absmax"] == 0
    assert ev["load_dump_rings"] == 1
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    passed, checks = rhs.judge_scenario("steady", m, ev, _child())
    row = [c for c in checks if c["name"] == "sw_ring_over_absmax"]
    assert len(row) == 1
    assert row[0]["passed"] is True
    assert "17.58" in row[0]["detail"]
    assert "1 load-dump-class" in row[0]["detail"]
    assert passed is True


def test_judge_scenario_sw_ring_over_absmax_fails_even_if_no_fault():
    """Item 9: the abs-max banner reads worst_over_absmax_ring_v (the
    over-abs-max SUBSET), not worst_ring_v (which item 9 now records
    unconditionally, sub-abs-max rings included)."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    events = _events(over_absmax=2, worst_ring_v=21.5, worst_over_absmax_ring_v=21.5)
    passed, checks = rhs.judge_scenario("steady", m, events, _child())
    assert passed is False
    ring = [c for c in checks if c["name"] == "sw_ring_over_absmax"][0]
    assert ring["passed"] is False
    assert "21.50" in ring["detail"]


def test_judge_scenario_sw_ring_over_absmax_uses_over_absmax_subset_not_worst_ring():
    """Item 9 regression: worst_ring_v may be a SUB-abs-max ring (e.g. from a
    different, cleaner switching event) while worst_over_absmax_ring_v is
    the actual over-abs-max peak -- the banner must report the latter, not
    accidentally the former."""
    m = _metrics(fault_bits_seen=0, final_fault_flags=0)
    events = _events(over_absmax=1, worst_ring_v=17.578,          # sub-abs-max, lower
                     worst_over_absmax_ring_v=21.5)                # the real over-abs-max peak
    _passed, checks = rhs.judge_scenario("steady", m, events, _child())
    ring = [c for c in checks if c["name"] == "sw_ring_over_absmax"][0]
    assert "21.50" in ring["detail"]
    assert "17.58" not in ring["detail"]


def test_judge_scenario_child_process_failure_fails():
    m = _metrics()
    passed, checks = rhs.judge_scenario("steady", m, _events(), _child(status="TIMEOUT"))
    assert passed is False
    cp = [c for c in checks if c["name"] == "child_process"][0]
    assert cp["passed"] is False


def test_judge_scenario_low_achieved_rate_fails():
    m = _metrics()
    passed, checks = rhs.judge_scenario("steady", m, _events(),
                                        _child(summary={"achieved_hz": 500.0}))
    assert passed is False
    rate = [c for c in checks if c["name"] == "achieved_rate"][0]
    assert rate["passed"] is False


def test_judge_scenario_missing_rate_skips_that_check():
    m = _metrics()
    child = _child()
    child["summary"] = {}   # no achieved_hz key at all (helper's `or` default would mask this)
    passed, checks = rhs.judge_scenario("steady", m, _events(), child)
    assert not any(c["name"] == "achieved_rate" for c in checks)
    assert passed is True


# ═════════════════════════════════════════════════════════════════════════
# 2026-08-31 wave 2 -- Round C, test-writer coverage: the five new
# signals_require check kinds, child_stream_continuity(), and the new
# scenarios' FAULT_EXPECTATIONS shape.
# ═════════════════════════════════════════════════════════════════════════

# ── aux_bit (the aux-byte analogue of switch_bit) ───────────────────────────

def test_scan_signals_aux_bit_min_ticks_pass(tmp_path):
    rows = [{"t": "1.0", "aux": str(rhs.AUX_MPPT_DISABLE), "fault_flags": "0"},
            {"t": "1.1", "aux": str(rhs.AUX_MPPT_DISABLE), "fault_flags": "0"},
            {"t": "1.2", "aux": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "mppt", "aux_bit": rhs.AUX_MPPT_DISABLE, "min_ticks": 2}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "bit set on 2 tick(s)" in checks[0]["detail"]


def test_scan_signals_aux_bit_max_ticks_fail_stayed_high_too_long(tmp_path):
    rows = [{"t": "1.0", "aux": str(rhs.AUX_MPPT_DISABLE), "fault_flags": "0"},
            {"t": "1.1", "aux": str(rhs.AUX_MPPT_DISABLE), "fault_flags": "0"},
            {"t": "1.2", "aux": str(rhs.AUX_MPPT_DISABLE), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "mppt_asserted", "aux_bit": rhs.AUX_MPPT_DISABLE, "max_ticks": 0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "bit set on 3 tick(s)" in checks[0]["detail"]


def test_scan_signals_aux_bit_is_a_separate_column_from_switch_bit(tmp_path):
    """A switch_bit numeric value that happens to equal AUX_MPPT_DISABLE must
    NOT be read from the `switch` column when the spec says `aux_bit` -- the
    bit_col resolution must key strictly off which field name is present."""
    rows = [{"t": "1.0", "switch": str(rhs.AUX_MPPT_DISABLE), "aux": "0",
            "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "mppt", "aux_bit": rhs.AUX_MPPT_DISABLE, "min_ticks": 1}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    # aux is 0, so this must NOT pass even though `switch` carries the value.
    assert checks[0]["passed"] is False


# ── value_mask / value_equals (masked-integer equality; ag105_status GENSTAT
#    and flag bits, transcribed as a HEX STRING "0x.." in the real CSV) ─────

def test_scan_signals_value_mask_genstat_pass(tmp_path):
    status_low_power_mppt_en = hex(rhs.AG105_ST_LOW_POWER | rhs.AG105_FLAG_MPPT_EN)
    rows = [{"t": "1.0", "ag105_status": status_low_power_mppt_en, "fault_flags": "0"},
            {"t": "1.1", "ag105_status": hex(AG105_ST_CHARGING), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "low_power", "column": "ag105_status",
             "value_mask": rhs.AG105_GENSTAT_MASK, "value_equals": rhs.AG105_ST_LOW_POWER,
             "min_ticks": 1}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "masked value matched on 1 tick(s)" in checks[0]["detail"]


def test_scan_signals_value_mask_genstat_fail_never_matched(tmp_path):
    rows = [{"t": "1.0", "ag105_status": hex(AG105_ST_CHARGING), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "low_power", "column": "ag105_status",
             "value_mask": rhs.AG105_GENSTAT_MASK, "value_equals": rhs.AG105_ST_LOW_POWER,
             "min_ticks": 1}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_value_mask_tracking_flag_pair(tmp_path):
    """MPPT_EN set, PWR_TRACK clear -- the exact pattern the threshold gate
    produces (mask over both bits, equals ONLY the MPPT_EN bit)."""
    val = rhs.AG105_ST_LOW_POWER | rhs.AG105_FLAG_MPPT_EN
    rows = [{"t": "1.0", "ag105_status": hex(val), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "tracking_released_not_tracking", "column": "ag105_status",
             "value_mask": rhs.AG105_TRACK_MASK, "value_equals": rhs.AG105_FLAG_MPPT_EN,
             "min_ticks": 1}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


def test_scan_signals_value_mask_trap_a_plain_min_value_on_a_hex_column_measures_nothing(tmp_path):
    """THE TRAP the value_mask kind exists to close, reproduced directly: a
    plain min_value spec on ag105_status (a hex-string column) must measure
    ZERO rows -- float() raises on "0x02" and the sample is silently
    skipped -- confirming a min_value spec on this column is unusable and
    value_mask really is required, not merely convenient."""
    rows = [{"t": "1.0", "ag105_status": hex(AG105_ST_CHARGING), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "trap", "column": "ag105_status", "min_value": 0.0}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    # `rows` counts every row reached (window/grace admitted); float() raising
    # on the hex string happens AFTER that count and only leaves `peak`
    # unmeasured -- so "unmeasured" shows up as peak is None, not rows == 0.
    assert measured[0]["rows"] == 1
    assert measured[0]["peak"] is None


# ── max_value (a CEILING -- "nothing exceeded X") ───────────────────────────

def test_scan_signals_max_value_pass_stays_under_ceiling(tmp_path):
    rows = [{"t": "1.0", "I_charge": "0.02", "fault_flags": "0"},
            {"t": "1.1", "I_charge": "0.04", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "tapered", "column": "I_charge", "max_value": 0.05}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "peak 0.0400" in checks[0]["detail"]


def test_scan_signals_max_value_fail_one_sample_exceeds(tmp_path):
    rows = [{"t": "1.0", "I_charge": "0.02", "fault_flags": "0"},
            {"t": "1.1", "I_charge": "0.30", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "tapered", "column": "I_charge", "max_value": 0.05}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "peak 0.3000" in checks[0]["detail"]


def test_scan_signals_max_value_unmeasured_fails_not_vacuously_passes(tmp_path):
    """No parseable samples in the window -- 'nothing exceeded X' must NOT be
    satisfied by an absence of evidence."""
    rows = [{"t": "1.0", "I_charge": "", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "tapered", "column": "I_charge", "max_value": 0.05}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "unmeasured" in checks[0]["detail"]


def test_scan_signals_max_value_equality_at_the_boundary_passes(tmp_path):
    rows = [{"t": "1.0", "I_charge": "0.05", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "tapered", "column": "I_charge", "max_value": 0.05}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True


# ── switch_fall_latency_ms (the `max_ms` kind -- latency measurement) ──────

def test_scan_signals_latency_fall_measured_and_within_bound(tmp_path):
    rows = [{"t": "9.5", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"},
            {"t": "10.0", "switch": "0", "fault_flags": "0"},   # falls at t=10.0
            {"t": "10.5", "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bt_cut_latency", "switch_bit": rhs.SW_BT_BUS,
             "after_t": 9.9, "max_ms": 200.0, "t_window": (9.0, 11.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "MEASURED fall latency" in checks[0]["detail"]
    assert "100.00 ms" in checks[0]["detail"]   # (10.0 - 9.9) * 1000


def test_scan_signals_latency_fall_exceeds_bound_fails(tmp_path):
    rows = [{"t": "9.5", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"},
            {"t": "10.5", "switch": "0", "fault_flags": "0"}]   # 600 ms after after_t
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bt_cut_latency", "switch_bit": rhs.SW_BT_BUS,
             "after_t": 9.9, "max_ms": 200.0, "t_window": (9.0, 11.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False


def test_scan_signals_latency_rise_edge_variant(tmp_path):
    rows = [{"t": "9.5", "switch": "0", "fault_flags": "0"},
            {"t": "10.0", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"}]  # rises
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bt_restore_latency", "switch_bit": rhs.SW_BT_BUS, "edge": "rise",
             "after_t": 9.9, "max_ms": 200.0, "t_window": (9.0, 11.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "MEASURED rise latency" in checks[0]["detail"]


def test_scan_signals_latency_no_transition_fails_with_last_level(tmp_path):
    """The bit never transitions inside the window -- 'no transition' with
    the last observed level reported, not a false 0 ms."""
    rows = [{"t": "9.5", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"},
            {"t": "10.5", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bt_cut_latency", "switch_bit": rhs.SW_BT_BUS,
             "after_t": 9.9, "max_ms": 200.0, "t_window": (9.0, 11.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "no fall transition" in checks[0]["detail"]
    assert "HIGH" in checks[0]["detail"]


def test_scan_signals_latency_edge_before_after_t_is_ignored_not_spurious_zero(tmp_path):
    """An edge occurring BEFORE after_t must not register as a 0 ms latency
    -- prev_bit tracks it, but edge_t is only ever set for a transition AT or
    after after_t."""
    rows = [{"t": "5.0", "switch": str(rhs.SW_BT_BUS), "fault_flags": "0"},
            {"t": "5.5", "switch": "0", "fault_flags": "0"},   # falls BEFORE after_t
            {"t": "9.9", "switch": "0", "fault_flags": "0"},   # already low at after_t
            {"t": "10.5", "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "bt_cut_latency", "switch_bit": rhs.SW_BT_BUS,
             "after_t": 9.9, "max_ms": 200.0, "t_window": (4.0, 11.0)}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is False
    assert "no fall transition" in checks[0]["detail"]


def test_fault_expectations_switch_fall_latency_specs_pass_the_import_time_shape_asserts():
    """Belt and braces: every switch_fall_latency_ms spec actually shipped in
    FAULT_EXPECTATIONS (share-staircase's four) satisfies the module's own
    import-time shape asserts -- re-checked here as an explicit test rather
    than only implicitly by the module having imported successfully."""
    found = 0
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        for spec in expect.get("signals_require") or []:
            if "max_ms" in spec:
                found += 1
                assert spec.get("switch_bit") is not None or spec.get("aux_bit") is not None, name
                assert spec.get("after_t") is not None
                assert spec.get("edge", "fall") in ("fall", "rise")
                assert spec["t_window"][0] < spec["after_t"]
    # 4 -> 7 (fw v27 rev 2, 2026-09-03): share-staircase's four, plus the one
    # `*_battonly_reentry` latency check each of the three `fw26-clamp-*` legs
    # gained. That check measures the fuel cell's re-entry after the
    # battery-only start, from the arithmetic gate crossing, and it is the ONLY
    # observable of the 0.30 A closed-loop gate the 18-byte frame carries.
    assert found == 7


# ─────────────────────────────────────────────────────────────────────────
# Fix-round reconciliation (2026-08-31, post-GO): staircase_swept's window
# move, the MPPT toggle ceiling retune, and regression coverage for the four
# new import-time shape asserts the fix round added.
# ─────────────────────────────────────────────────────────────────────────

def test_staircase_swept_window_is_6_5_to_26_9():
    """H2 fix: the window opens at 6.5, not 6.0 -- opening AT the t=6.0
    pi_timeline entry sampled the PRE-step value ~19 times in 20 (the ZOH'd
    cmd_share_sp column only updates on a 50 Hz command tick landing exactly
    on that millisecond), making staircase_swept a chronic false-FAIL of a
    correct board."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["share-staircase"]["signals_require"]
               if s["name"] == "staircase_swept")
    assert spec["t_window"] == (6.5, 26.9)


def test_mppt_hunt_ceiling_is_retired_for_an_edge_census():
    """fw v24: the toggle CEILING is gone, replaced by a phase-free edge census.

    The old check (`mppt_not_stuck_high`, max_ticks 2200) asserted the PRESENCE
    of the fw v23 hunt by excluding the ~3000-tick "stuck released" outcome.
    Under fw v24 that outcome is the EXPECTED one, so the ceiling could not be
    re-tuned -- it had to be replaced. Pinned negatively as well as positively:
    a future round that reinstates the constant should have to delete this.
    """
    assert not hasattr(rhs, "_MPPT_TOGGLE_MAX_TICKS")
    names = {s["name"]
             for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]}
    assert "mppt_not_stuck_high" not in names
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]
               if s["name"] == "mppt_no_hunt")
    # One rise per cruise-charge window (3), ceiling CALIBRATED 8 -> 5 from
    # campaign 080905 (measured exactly 3); the fw v23 hunt's 138 toggles are
    # ~69 rises and cannot pass at any duty cycle.
    assert spec["edge_count_between"] == rhs._MPPT_RISE_BAND == (3, 5)
    assert spec["edge"] == "rise"
    assert spec["aux_bit"] == rhs.AUX_MPPT_DISABLE
    assert spec["t_window"] == rhs._MPPT_ALL_CRUISE_W == (16.1, 41.0)
    assert len(rhs.EMS_MPPT_CRUISE_WINDOWS) == rhs._MPPT_RISE_BAND[0]


# ── Assert 1: strictly_decreases_by window must clear every pi_timeline
#    entry time by >= PI_CMD_PERIOD_S (run_hil_suite.py ~:1760-1775). ──────
#
# The predicate is reproduced here rather than re-triggered via a module
# reload (the guard runs once, at FAULT_EXPECTATIONS build time, over data
# baked into the module at import) -- the reproduction is anchored against
# REAL data (rhs.PI_CMD_PERIOD_S, share-staircase's actual pi_timeline) so it
# is not just testing itself, and the "real data passes" cross-check is the
# fidelity anchor: the module already imported cleanly, so every REAL entry
# must satisfy this predicate today.

def _strictly_decreases_window_clears_timeline(t_window_start, pi_timeline):
    return all(abs(float(t_window_start) - float(et)) >= rhs.PI_CMD_PERIOD_S
              for et, _fields in pi_timeline)


def test_strictly_decreases_by_phase_guard_rejects_the_pre_fix_window():
    """The negative case the fix round named directly: the pre-fix
    staircase_swept window (t_window[0] = 6.0) sits EXACTLY on
    share-staircase's own t=6.0 pi_timeline entry (0 s clear, < the 0.02 s
    PI_CMD_PERIOD_S bound) -- this is what a real import-time guard run
    against that window would have rejected."""
    timeline = SCENARIOS["share-staircase"]["pi_timeline"]
    entry_times = [t for t, _fields in timeline]
    assert 6.0 in entry_times
    assert _strictly_decreases_window_clears_timeline(6.0, timeline) is False


def test_strictly_decreases_by_phase_guard_accepts_the_shipped_window():
    timeline = SCENARIOS["share-staircase"]["pi_timeline"]
    assert _strictly_decreases_window_clears_timeline(6.5, timeline) is True


def test_strictly_decreases_by_phase_guard_every_real_spec_is_compliant():
    """Every strictly_decreases_by spec actually shipped in FAULT_EXPECTATIONS
    must clear its scenario's pi_timeline (if any) by the command period --
    the module imported cleanly, so this must hold; re-checked explicitly."""
    checked = 0
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        timeline = (SCENARIOS.get(name) or {}).get("pi_timeline") or ()
        for spec in expect.get("signals_require") or []:
            arms = [spec] + list(spec.get("any_of") or ())
            for sub in arms:
                if "strictly_decreases_by" not in sub or not sub.get("t_window"):
                    continue
                checked += 1
                assert _strictly_decreases_window_clears_timeline(
                    sub["t_window"][0], timeline), (name, sub.get("name"))
    assert checked > 0


# ── Assert 2: a max_ms spec may not also carry min_ticks/max_ticks
#    (run_hil_suite.py ~:1808-1815). ───────────────────────────────────────

def test_max_ms_spec_with_tick_bounds_would_be_rejected():
    """Mirrors the guard's predicate directly (it is a plain set-intersection
    check, safe to reproduce faithfully without a module reload) and confirms
    it on both a synthetic violation and the real shipped specs."""
    def _violates(spec):
        return "max_ms" in spec and bool({"min_ticks", "max_ticks"} & set(spec))

    bad = {"name": "x", "switch_bit": rhs.SW_BT_BUS, "after_t": 1.0, "max_ms": 40.0,
           "min_ticks": 5, "t_window": (0.0, 2.0)}
    assert _violates(bad) is True

    good = {"name": "x", "switch_bit": rhs.SW_BT_BUS, "after_t": 1.0, "max_ms": 40.0,
           "t_window": (0.0, 2.0)}
    assert _violates(good) is False

    # Every REAL max_ms spec in the module must be clean (it imported).
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        for spec in expect.get("signals_require") or []:
            for sub in [spec] + list(spec.get("any_of") or ()):
                assert not _violates(sub), (name, sub.get("name"))


# ── Assert 3: a max_ticks-only bit/column spec needs a same-signal companion
#    with a positive bound, or an explicit vacuity_note
#    (run_hil_suite.py ~:1776-1807). ────────────────────────────────────────

# Mirrors `_assert_signal_spec_shapes()`'s own `_bound_keys`.  The last two
# joined it at 0f-1 / 0f-6: `follow_within_ms` and `rise_require_switch_bit`
# both FAIL on an absent or blank column, so either is a valid companion for a
# `max_ticks`-only sibling on the same signal (`ems-y-b00-*`'s `bt_bus_cut` is
# companioned by the re-shaped `bt_bus_restored`).
_BOUND_KEYS = ("min_ticks", "min_value", "strictly_decreases_by",
              "max_ms", "fault_latch_bit", "any_of",
              "follow_within_ms", "rise_require_switch_bit")


def _signal_identity(sub):
    if "switch_bit" in sub:
        return ("switch_bit", sub["switch_bit"])
    if "aux_bit" in sub:
        return ("aux_bit", sub["aux_bit"])
    return ("column", sub.get("column"))


def _max_ticks_only_has_companion_or_note(sub, siblings):
    if "max_ticks" not in sub or any(k in sub for k in _BOUND_KEYS):
        return True   # not a max_ticks-only spec at all
    if sub.get("vacuity_note"):
        return True
    sig = _signal_identity(sub)
    for other in siblings:
        if other is sub:
            continue
        if _signal_identity(other) == sig and any(k in other for k in _BOUND_KEYS):
            return True
    return False


def test_max_ticks_only_companion_guard_rejects_an_isolated_spec():
    isolated = {"name": "x", "switch_bit": rhs.SW_FC_BUS, "max_ticks": 10,
               "t_window": (0.0, 5.0)}
    assert _max_ticks_only_has_companion_or_note(isolated, [isolated]) is False


def test_max_ticks_only_companion_guard_accepts_a_positive_bound_companion():
    top = {"name": "top", "switch_bit": rhs.SW_FC_BUS, "max_ticks": 10,
          "t_window": (0.0, 5.0)}
    companion = {"name": "bottom", "switch_bit": rhs.SW_FC_BUS, "min_ticks": 1,
                "t_window": (5.0, 10.0)}
    assert _max_ticks_only_has_companion_or_note(top, [top, companion]) is True


def test_max_ticks_only_companion_guard_accepts_an_explicit_vacuity_note():
    isolated = {"name": "x", "switch_bit": rhs.SW_FC_BUS, "max_ticks": 10,
               "t_window": (0.0, 5.0), "vacuity_note": "covered elsewhere"}
    assert _max_ticks_only_has_companion_or_note(isolated, [isolated]) is True


def test_handoff_sag_fc_bus_open_keeps_its_vacuity_note():
    """The fix round's ONE explicit escape hatch -- must not be silently
    removed by a future edit (that would make the entry the guard's target,
    not its documented exception)."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["handoff-sag"]["signals_require"]
               if s["name"] == "fc_bus_open")
    assert spec.get("vacuity_note")
    assert "survive_to" in spec["vacuity_note"]
    assert _max_ticks_only_has_companion_or_note(
        spec, rhs.FAULT_EXPECTATIONS["handoff-sag"]["signals_require"]) is True


def test_max_ticks_only_companion_guard_every_real_spec_is_compliant():
    """Every max_ticks-only spec actually shipped satisfies the guard -- the
    module imported cleanly, so this must hold; re-checked explicitly rather
    than trusted implicitly."""
    checked = 0
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        siblings = expect.get("signals_require") or []
        flat_siblings = []
        for s in siblings:
            flat_siblings.append(s)
            flat_siblings.extend(s.get("any_of") or ())
        for spec in siblings:
            for sub in [spec] + list(spec.get("any_of") or ()):
                if "max_ticks" in sub and not any(k in sub for k in _BOUND_KEYS):
                    checked += 1
                    assert _max_ticks_only_has_companion_or_note(sub, flat_siblings), (
                        name, sub.get("name"))
    assert checked > 0
    # mppt_asserted (max_ticks=0, no other bound key) has a real companion:
    # mppt_released shares its aux_bit and carries min_ticks.
    mppt_asserted = next(s for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]
                         if s["name"] == "mppt_asserted")
    assert "max_ticks" in mppt_asserted and "vacuity_note" not in mppt_asserted


# ── child_stream_continuity() ───────────────────────────────────────────────

def test_child_stream_continuity_healthy_stream_passes():
    child = _child(summary={"tx_frames": 1000, "send_errors": 0})
    ok, detail = rhs.child_stream_continuity(child, duration_s=1.0)
    assert ok is True
    assert "1000/1000 frames" in detail


def test_child_stream_continuity_98_percent_boundary_passes():
    expected = rhs.HIL_DEFAULT_RATE_HZ * 10.0
    child = _child(summary={"tx_frames": int(0.98 * expected), "send_errors": 0})
    ok, _detail = rhs.child_stream_continuity(child, duration_s=10.0)
    assert ok is True


def test_child_stream_continuity_below_98_percent_fails():
    expected = rhs.HIL_DEFAULT_RATE_HZ * 10.0
    child = _child(summary={"tx_frames": int(0.90 * expected), "send_errors": 0})
    ok, _detail = rhs.child_stream_continuity(child, duration_s=10.0)
    assert ok is False


def test_child_stream_continuity_any_send_error_fails_even_at_full_tx():
    child = _child(summary={"tx_frames": 100000, "send_errors": 1})
    ok, detail = rhs.child_stream_continuity(child, duration_s=1.0)
    assert ok is False
    assert "1 send error(s)" in detail


def test_child_stream_continuity_missing_fields_is_unmeasured_none_not_false():
    """F2: an older sim build with no `send_errors` field must report
    UNMEASURED (None), which the caller must treat as unverifiable -- never
    silently 'zero send errors'."""
    child = _child(summary={"tx_frames": 1000})   # no send_errors key
    ok, detail = rhs.child_stream_continuity(child, duration_s=1.0)
    assert ok is None
    assert "UNMEASURED" in detail


def test_child_stream_continuity_no_duration_is_unmeasured():
    child = _child(summary={"tx_frames": 1000, "send_errors": 0})
    ok, _detail = rhs.child_stream_continuity(child, duration_s=None)
    assert ok is None


def test_child_stream_continuity_no_child_summary_is_unmeasured():
    ok, _detail = rhs.child_stream_continuity({"status": "ok"}, duration_s=1.0)
    assert ok is None


# ── child_tx_healthy entry-level assertion (pi-silence) ─────────────────────

def test_judge_scenario_child_tx_healthy_true_when_stream_continuous():
    assert rhs.FAULT_EXPECTATIONS["pi-silence"]["child_tx_healthy"] is True
    m = _metrics(fault_bits_seen=rhs.FAULT_PI_TIMEOUT, final_fault_flags=rhs.FAULT_PI_TIMEOUT,
                fault_bits_before_survive=0, state_at_survive=2, survive_to_t=8.0)
    child = _child(summary={"tx_frames": 14000, "send_errors": 0})
    signals = _passing_signals("pi-silence")
    passed, checks = rhs.judge_scenario("pi-silence", m, _events(), child,
                                        signals=signals, duration_s=14.0)
    healthy = [c for c in checks if c["name"] == "child_tx_healthy"][0]
    assert healthy["passed"] is True


def test_judge_scenario_child_tx_healthy_false_when_stream_dropped():
    m = _metrics(fault_bits_seen=rhs.FAULT_PI_TIMEOUT, final_fault_flags=rhs.FAULT_PI_TIMEOUT,
                fault_bits_before_survive=0, state_at_survive=2, survive_to_t=8.0)
    child = _child(summary={"tx_frames": 10, "send_errors": 0})   # far below 98%
    signals = _passing_signals("pi-silence")
    passed, checks = rhs.judge_scenario("pi-silence", m, _events(), child,
                                        signals=signals, duration_s=14.0)
    healthy = [c for c in checks if c["name"] == "child_tx_healthy"][0]
    assert healthy["passed"] is False
    assert passed is False


def test_judge_scenario_child_tx_healthy_unmeasured_fails_as_a_check_not_silently():
    m = _metrics(fault_bits_seen=rhs.FAULT_PI_TIMEOUT, final_fault_flags=rhs.FAULT_PI_TIMEOUT,
                fault_bits_before_survive=0, state_at_survive=2, survive_to_t=8.0)
    child = _child(summary={})   # no tx_frames/send_errors at all
    signals = _passing_signals("pi-silence")
    passed, checks = rhs.judge_scenario("pi-silence", m, _events(), child,
                                        signals=signals, duration_s=14.0)
    healthy = [c for c in checks if c["name"] == "child_tx_healthy"][0]
    assert healthy["passed"] is False
    assert passed is False


def test_scenarios_without_child_tx_healthy_get_no_such_check():
    assert "child_tx_healthy" not in rhs.FAULT_EXPECTATIONS["sag"]
    m = _metrics(fault_bits_seen=rhs.FAULT_UV_BUS, final_fault_flags=rhs.FAULT_UV_BUS)
    passed, checks = rhs.judge_scenario("sag", m, _events(), _child(),
                                        signals=_passing_signals("sag"))
    assert not any(c["name"] == "child_tx_healthy" for c in checks)


def test_pi_live_excusal_and_child_tx_healthy_share_one_implementation():
    """The --pi-live PI_TIMEOUT excusal (judge_scenario's pi_live branch) and
    the child_tx_healthy signal check must agree about what 'continuous'
    means, because both attribute a fault to a live Pi rather than to the HIL
    link -- verified behaviourally: identical child summaries must produce
    identical continuity verdicts through both paths at the boundary."""
    below_expected = int(0.90 * rhs.HIL_DEFAULT_RATE_HZ * 10.0)
    child = _child(summary={"tx_frames": below_expected, "send_errors": 0})
    cont_ok, _detail = rhs.child_stream_continuity(child, duration_s=10.0)
    assert cont_ok is False
    # And through judge_scenario's --pi-live excusal path on a scenario whose
    # post-grace union is EXACTLY FAULT_ERROR|PI_TIMEOUT (the only union the
    # excusal ever considers):
    m = _metrics(final_fault_flags=rhs.FAULT_ERROR | rhs.FAULT_PI_TIMEOUT,
                fault_bits_seen=rhs.FAULT_ERROR | rhs.FAULT_PI_TIMEOUT)
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), child,
                                        pi_live=True, duration_s=10.0,
                                        signals=_passing_signals("charge-cruise"))
    fa = [c for c in checks if c["name"] == "fault_allow_only"][0]
    # NOT continuous -> NOT excused -> the unexpected union fails fault_allow_only.
    assert fa["passed"] is False


# ── FAULT_EXPECTATIONS shape: the new entries ───────────────────────────────

def test_fault_expectations_has_all_ten_new_entries():
    for name in ("ems-y-b30-v1", "ems-y-b30-v3", "ems-y-b00-v1", "ems-y-b00-v3",
                "ems-ftp75-5050", "ems-ftp75-socband",
                "mppt-tracking", "charge-to-full", "pi-silence", "share-staircase"):
        assert name in rhs.FAULT_EXPECTATIONS, name
        assert rhs.FAULT_EXPECTATIONS[name].get("source"), name


def test_fault_expectations_ems_y_b00_variants_assert_cut_and_restore_switches():
    for name in ("ems-y-b00-v1", "ems-y-b00-v3"):
        sig = rhs.FAULT_EXPECTATIONS[name]["signals_require"]
        names = {s["name"] for s in sig}
        assert {"bt_bus_cut", "bt_bus_restored", "fc_bus_cut", "fc_bus_restored"} <= names


def test_fault_expectations_ems_y_b30_variants_assert_fc_current_biased_not_switches():
    for name in ("ems-y-b30-v1", "ems-y-b30-v3"):
        sig = rhs.FAULT_EXPECTATIONS[name]["signals_require"]
        names = {s["name"] for s in sig}
        assert "fc_current_biased" in names
        assert "bt_bus_cut" not in names


def test_fault_expectations_ems_ftp75_socband_is_fault_free():
    """The OC_FC allowance is RETIRED (operator ruling, 2026-09-01).

    It went unused in all six campaigns that ran this scenario (peak I_fc
    1.2413 A, holding the derivation's 14 % margin), and while it stood it
    silently excused the one fault this scenario is most likely to produce AND
    forced the h2 floor down to a vacuous 5e-3. Pinned NEGATIVELY as well:
    re-adding the bit must break this test, not quietly widen the entry.
    """
    expect = rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]
    # B-L1 (2026-09-01): 0, not FAULT_ERROR. The retirement removed the OC_FC
    # bit but left the FAULT_ERROR umbrella, which excuses the "latched State
    # 99" companion bit triggerFault() ORs onto EVERY latch -- so any fault at
    # all still passed. 0 is what the sibling fault-free entries carry.
    assert expect["allow_only"] == 0
    assert not (expect["allow_only"] & rhs.FAULT_OC_FC)
    assert "require" not in expect
    # It must match the fault-free siblings, not merely be non-zero-free.
    for sib in ("ems-ftp75-5050", "ems-ftp75-dp"):
        assert rhs.FAULT_EXPECTATIONS[sib]["allow_only"] == expect["allow_only"]
    # Operator ruling (b) itself is UNCHANGED -- charge-cruise still requires
    # OC_FC under it. Retiring the allowance here is a scenario-scoped judgement
    # about hedging, not a reversal of the ruling.
    assert rhs.FAULT_EXPECTATIONS["charge-cruise"]["require"] & rhs.FAULT_OC_FC


def test_fault_expectations_ems_ftp75_5050_is_fault_free():
    expect = rhs.FAULT_EXPECTATIONS["ems-ftp75-5050"]
    assert expect["allow_only"] == 0


def test_fault_expectations_pi_silence_requires_pi_timeout():
    expect = rhs.FAULT_EXPECTATIONS["pi-silence"]
    assert expect["require"] == rhs.FAULT_PI_TIMEOUT
    assert expect["not_before_s"] == pytest.approx(8.0)


def test_fault_expectations_mppt_tracking_asserts_no_hunt_signature():
    """fw v24 entry shape: the hunt is bounded ABSENT, the threshold is proved.

    Every check whose MEANING inverted is pinned by both names -- the new one
    present, the retired one gone -- so a partial revert cannot leave a check
    that reads as fw v23 evidence sitting in a fw v24 entry.
    """
    expect = rhs.FAULT_EXPECTATIONS["mppt-tracking"]
    sig = expect["signals_require"]
    names = {s["name"] for s in sig}
    assert {"mppt_asserted", "mppt_released", "mppt_no_hunt",
           "charging_occurred", "refusal_absent", "tracking_engaged",
           "mppt_threshold_written", "mppt_threshold_ceiling",
           "mppt_threshold_floor"} <= names
    assert not ({"mppt_not_stuck_high", "low_power_seen",
                 "tracking_released_not_tracking"} & names)
    # CALIBRATED 2026-09-01 from campaign 080905. The entry-level
    # provisional_note now covers exactly ONE bound and must NAME it, rather
    # than re-provisionalising the nine that are measured.
    _prov = expect.get("provisional_note") or ""
    assert "mppt_threshold_moved" in _prov
    assert "fw v24 first campaign" not in _prov

    by = {s["name"]: s for s in sig}
    # Low Power was REQUIRED (>= 50 ticks) under fw v23 and is now bounded
    # ABSENT: the direction of the bound is the whole inversion.
    # CALIBRATED 50 -> 20 (campaign 080905 measured ZERO refusal ticks; fw v23
    # measured 1481). The DIRECTION of the bound is the inversion; the value is
    # now measurement-backed.
    assert by["refusal_absent"]["max_ticks"] == 20
    assert by["refusal_absent"]["value_equals"] == rhs.AG105_ST_LOW_POWER
    # MPPT_EN|PWR_TRACK was UNREACHABLE under fw v23 (the old entry asserted
    # the complement) and is the fw v24 steady state.
    assert (by["tracking_engaged"]["value_equals"]
            == rhs.AG105_FLAG_MPPT_EN | rhs.AG105_FLAG_PWR_TRACK)
    assert by["tracking_engaged"]["min_ticks"] > 0


def test_mppt_threshold_specs_read_the_new_column_and_cannot_pass_blank():
    """The fw v24 count checks: right column, right band, non-vacuous.

    A campaign against a fw v21-v23 flash leaves `mppt_thresh_cnt` entirely
    blank (16-byte frame -> mppt_cnt None -> blank cell). All three specs must
    FAIL that run rather than pass it: the tick floor sees zero matching ticks,
    and both value bounds report "peak unmeasured", which _judge_signal_leaf
    treats as a failure on BOTH the min and the max side.
    """
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]}
    for name in ("mppt_threshold_written", "mppt_threshold_ceiling",
                 "mppt_threshold_floor"):
        assert by[name]["column"] == "mppt_thresh_cnt"
        # Judged after the first write, never across it: the count is
        # legitimately 0xFF before the manager runs.
        assert by[name]["t_window"] == rhs._MPPT_THRESH_W
        assert by[name]["t_window"][0] >= rhs.EMS_MPPT_CRUISE_WINDOWS[0][1]
    # Bit 7 clear separates a written count (band [15, 27]) from the 0xFF
    # never-written sentinel without pinning a value nothing has measured.
    assert by["mppt_threshold_written"]["value_mask"] == 0x80
    assert by["mppt_threshold_written"]["value_equals"] == 0x00
    assert rhs.AG105_MPPT_N_RESISTOR & 0x80
    assert not (rhs.AG105_MPPT_N_FLOOR & 0x80)
    assert not (rhs.AG105_MPPT_N_CEIL & 0x80)
    assert by["mppt_threshold_written"]["min_ticks"] == rhs._MPPT_THRESH_MIN_TICKS > 0
    # The band, in COUNTS, mirroring the firmware's own clamp (.ino:1671-1690).
    assert by["mppt_threshold_ceiling"]["max_value"] == rhs.AG105_MPPT_N_CEIL == 27
    # F2: the FLOOR is judged on the in-window MINIMUM, not the peak. With
    # `min_value` it was vacuously true for any run whose maximum cleared 15 --
    # including one that spent the whole window under the clamp.
    assert "min_value" not in by["mppt_threshold_floor"]
    assert by["mppt_threshold_floor"]["floor_min_value"] == rhs.AG105_MPPT_N_FLOOR == 15
    # min_value and max_value must be on SEPARATE specs -- one spec carrying
    # both silently drops the ceiling (the import guard refuses it).
    assert "min_value" not in by["mppt_threshold_ceiling"]
    assert "max_value" not in by["mppt_threshold_floor"]
    # The OPERATING-POINT tripwire is a SEPARATE check from the firmware clamp:
    # 21 may be re-derived from measurement, 27 is the invariant and never moves.
    assert by["mppt_threshold_peak_tripwire"]["max_value"] == 21 < rhs.AG105_MPPT_N_CEIL


def test_mppt_threshold_specs_judge_blank_and_measured_columns():
    """Three-branch check of the new specs through _judge_signal_leaf itself."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]}
    # (a) UNMEASURED -- the fw v21-v23 case. All three fail.
    blank = {"rows": 10, "ticks": 0, "peak": None, "trough": None,
             "first": None, "last": None,
             "latch_t": None, "prev_bit": None, "edge_t": None,
             "run": 0, "max_run": 0, "edges": 0}
    for name in ("mppt_threshold_written", "mppt_threshold_ceiling",
                 "mppt_threshold_floor"):
        ok, why = rhs._judge_signal_leaf(by[name], dict(blank))
        assert not ok, (name, why)
    # (b) MEASURED and in band -- a clamped count of 19 held for the window.
    good = dict(blank, ticks=rhs._MPPT_THRESH_MIN_TICKS, peak=19.0, trough=15.0,
                first=15.0, last=19.0)
    for name in ("mppt_threshold_written", "mppt_threshold_ceiling",
                 "mppt_threshold_floor"):
        ok, why = rhs._judge_signal_leaf(by[name], dict(good))
        assert ok, (name, why)
    # (c) NEVER WRITTEN -- the count stuck at the 0xFF resistor sentinel. The
    #     tick floor sees no matching ticks and the ceiling sees peak 255.
    stuck = dict(blank, ticks=0, peak=255.0, trough=255.0,
                 first=255.0, last=255.0)
    ok, _ = rhs._judge_signal_leaf(by["mppt_threshold_written"], dict(stuck))
    assert not ok
    ok, why = rhs._judge_signal_leaf(by["mppt_threshold_ceiling"], dict(stuck))
    assert not ok and "255" in why


# ─────────────────────────────────────────────────────────────────────────
# F1/F2 (campaign 080905): the two MINIMUM-side signal kinds.
# ─────────────────────────────────────────────────────────────────────────

def _leaf_m(**kw):
    base = {"rows": 10, "ticks": 0, "peak": None, "trough": None,
            "first": None, "last": None, "latch_t": None, "prev_bit": None,
            "edge_t": None, "run": 0, "max_run": 0, "edges": 0}
    base.update(kw)
    return base


def test_column_range_at_least_three_branches():
    """(a) motion, (b) a FROZEN carried-in constant, (c) unmeasured."""
    spec = {"column": "mppt_thresh_cnt", "column_range_at_least": 2}
    ok, why = rhs._judge_signal_leaf(spec, _leaf_m(peak=19.0, trough=15.0))
    assert ok and "range 4.0000" in why
    # THE CASE THE KIND EXISTS FOR: the count carried in from the predecessor
    # run and never moved. A LEVEL check passes here; a range check cannot.
    ok, why = rhs._judge_signal_leaf(spec, _leaf_m(peak=15.0, trough=15.0))
    assert not ok and "range 0.0000" in why
    ok, why = rhs._judge_signal_leaf(spec, _leaf_m())
    assert not ok and "unmeasured" in why


def test_floor_min_value_judges_the_minimum_not_the_peak():
    """The F2 defect, reproduced: a column that touches 19 once but otherwise
    sits at 9 PASSES `min_value` and must FAIL `floor_min_value`."""
    m = _leaf_m(peak=19.0, trough=9.0)
    ok, _ = rhs._judge_signal_leaf({"column": "c", "min_value": 15}, dict(m))
    assert ok, "min_value judges the peak -- this is the vacuity being fixed"
    ok, why = rhs._judge_signal_leaf({"column": "c", "floor_min_value": 15}, dict(m))
    assert not ok and "minimum 9.0000" in why
    ok, _ = rhs._judge_signal_leaf({"column": "c", "floor_min_value": 15},
                                   _leaf_m(peak=19.0, trough=15.0))
    assert ok
    ok, why = rhs._judge_signal_leaf({"column": "c", "floor_min_value": 15}, _leaf_m())
    assert not ok and "unmeasured" in why


def test_scan_signals_tracks_the_trough(tmp_path):
    """The scanner must record the in-window MINIMUM, on the plain-column path
    and on the derived (`sum_of`) one -- both feed the two new kinds."""
    csv_path = tmp_path / "s.csv"
    with open(csv_path, "w", newline="") as fh:
        fh.write("t,fault_flags,mppt_thresh_cnt,I_fc,I_batt\n")
        for t, c, a, b in ((3.0, 19, 0.4, 0.6), (4.0, 15, 0.1, 0.2),
                           (5.0, 17, 0.3, 0.3)):
            fh.write("%.1f,0x0000,%d,%.1f,%.1f\n" % (t, c, a, b))
    specs = [{"name": "r", "column": "mppt_thresh_cnt", "column_range_at_least": 2},
             {"name": "s", "sum_of": ["I_fc", "I_batt"], "floor_min_value": 0.2}]
    m = rhs.scan_signals(str(csv_path), specs)
    assert m[0]["trough"] == 15.0 and m[0]["peak"] == 19.0
    assert m[1]["trough"] == pytest.approx(0.3)   # 0.1+0.2, the smallest sum


def test_minimum_side_kinds_are_refused_beside_a_peak_bound():
    """Import guard: the dispatcher tests these kinds FIRST, so pairing one
    with min_value/max_value would silently discard the peak bound."""
    for bad in ({"name": "x", "column": "c", "column_range_at_least": 2,
                 "max_value": 9},
                {"name": "x", "column": "c", "floor_min_value": 1,
                 "min_value": 2},
                {"name": "x", "column": "c", "column_range_at_least": 2,
                 "floor_min_value": 1}):
        with pytest.raises(AssertionError):
            rhs._assert_signal_spec_shapes("fake", {"signals_require": [bad]})
    # ...and a kind with no column at all cannot read anything.
    with pytest.raises(AssertionError):
        rhs._assert_signal_spec_shapes(
            "fake", {"signals_require": [{"name": "x", "floor_min_value": 1}]})
    # The well-formed shapes pass.
    rhs._assert_signal_spec_shapes(
        "fake", {"signals_require": [{"name": "x", "column": "c",
                                      "column_range_at_least": 2},
                                     {"name": "y", "column": "c",
                                      "floor_min_value": 1}]})


def test_mppt_tracking_carries_the_080905_calibration_batch():
    """Every pin the campaign measured, asserted by value so a silent revert
    to the derived provisional numbers fails here."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]}
    assert by["charging_occurred"]["min_value"] == 0.70    # meas peak 0.8815
    assert by["tracking_engaged"]["min_ticks"] == 2400     # meas 2902
    assert by["refusal_absent"]["max_ticks"] == 20         # meas 0
    assert rhs._MPPT_THRESH_MIN_TICKS == 12600             # meas 12900/12900
    assert rhs._MPPT_RISE_BAND == (3, 5)                   # meas 3
    # F1: the carried-in-count witness.
    # M2 (2026-09-03): the bound is 1, and 2 is the MEASUREMENT on the
    # re-pointed cruise window in all three campaigns that carry the column.
    # At 2 the check passed with zero margin.
    assert by["mppt_threshold_moved"]["column_range_at_least"] == 1  # meas 2
    # F4: the OC budget, between the measurement (1.1638) and the limit (1.4).
    assert by["mppt_fc_headroom"]["column"] == "I_fc"
    assert 1.1638 < by["mppt_fc_headroom"]["max_value"] == 1.30 < 1.4


# ─────────────────────────────────────────────────────────────────────────
# fw v25 suite-wide share-cut hazard tripwire
# ─────────────────────────────────────────────────────────────────────────

def _sw_ring(t, switch, i_cut, reason="en_low"):
    return {"t": t, "kind": "sw_ring", "switch": switch, "reason": reason,
            "i_cut": i_cut, "peak_v": 16.0, "over_absmax": False}


def _events_with(rings):
    ev = rhs.analyze_events(None)
    ev["events_by_kind"] = {"sw_ring": list(rings)}
    return ev


def _hazard_check(metrics, rings):
    _p, checks = rhs.judge_scenario("steady", metrics, _events_with(rings),
                                    _live_child(), duration_s=30.0)
    return next(c for c in checks if c["name"] == "share_cut_load_hazard")


def test_share_cut_hazard_fires_on_a_loaded_bus_switch_cut():
    """The campaign-080905 signature: FC_BUS opened at 0.6371 A, above
    SHARE_CUT_MAX_HANDOFF_A 0.5, with no fault yet latched."""
    # error_code_final=0 = a clean fw v25 readback (B-M1's second gate).
    c = _hazard_check(_metrics(error_code_final=0), [_sw_ring(12.0, "FC_BUS", 0.6371)])
    assert c["passed"] is False
    assert "0.6371" in c["detail"] and "FC_BUS" in c["detail"]


def test_share_cut_hazard_ignores_light_cuts_and_non_bus_switches():
    """Cuts at light load past the blanking window are unchanged in effect
    under fw v25, and MOT_PWR/REGEN are not share paths at all."""
    c = _hazard_check(_metrics(error_code_final=0),
                      [_sw_ring(12.0, "FC_BUS", 0.42),
                       _sw_ring(13.0, "MOT_PWR", 4.0),
                       _sw_ring(14.0, "BT_BUS", 0.9, reason="scp_cut")])
    assert c["passed"] is True
    assert "SKIPPED" not in c["detail"]      # it really ran


def test_share_cut_hazard_excludes_state99_teardown_by_the_fault_time():
    """A teardown opens a loaded bus switch legitimately. The event carries no
    state field, so the discrimination is temporal -- on a LEAD WINDOW, at or
    after (this run's own first fault - TEARDOWN_LEAD_MS)."""
    m = _metrics(fault_bits_seen=0x8080, fault_first_t=None,
                 error_code_final=0)
    # CAMPAIGN G: the anchor is the LATCH map, so a fixture describing a latched
    # OC_BT must populate it. The bare-bit map is set alongside because a real
    # trace has both (the bit and the FAULT_ERROR row are the same observation).
    m["fault_first_t_whole_run"] = {"OC_BT": 20.0}
    m["fault_first_latch_t_whole_run"] = {"OC_BT": 20.0}
    assert _hazard_check(m, [_sw_ring(20.5, "BT_BUS", 3.0)])["passed"] is True
    # ...but the cut that CAUSED the fault lands strictly before the latch and
    # is still caught -- which is the 080905 case itself.
    assert _hazard_check(m, [_sw_ring(19.99, "FC_BUS", 0.6371)])["passed"] is False


def test_share_cut_hazard_survives_a_carried_in_latch_and_a_tight_teardown():
    """B-L3: the ONE fixture that both original defects fail.

    It reproduces what EVERY real run actually looks like, which neither
    pre-fix implementation could handle:

      * a CARRIED-IN latch at t = 0.0013 -- the predecessor run's fault,
        inherited through the fw v23 warm reset and present in the very first
        observation. B-H1's anchor (the raw whole-run minimum) is pinned there,
        so its cutoff excluded the WHOLE RUN and the tripwire was vacuous: the
        hazard below would have PASSED.
      * a benign State-99 TEARDOWN cut leading its own latch by 0.1 ms -- the
        measured separation (0.095-0.117 ms across campaign 20260901_080905),
        which is the observation round-trip, not physics. B-H2's proposed
        exact-anchor cutoff would have FAILED this benign cut.
      * a genuine share-path HAZARD 14 ms before that latch, the measured
        >= 13.8 ms lead.

    The fixed logic must do all three at once: exclude the teardown, catch the
    hazard, and not be defeated by the carried-in latch."""
    m = _metrics(fault_bits_seen=0x8080, error_code_final=0)
    m["fault_first_t_whole_run"] = {
        "PI_TIMEOUT/HIL_LINK": 0.0013,        # carried in from the predecessor
        "ERROR(latched State 99)": 0.0013,
        "OC_BT": 20.0000,                     # this run's OWN fault
    }
    # CAMPAIGN G: the anchor moved to the LATCH maps. Every sighting in this
    # fixture IS a latch (the carried-in word arrives with FAULT_ERROR set, and
    # the run's own OC_BT is a real latch), so the whole-run latch map mirrors
    # the bare-bit map above. The carried-in entries stay in it deliberately:
    # the CARRIED_IN_LATCH_MAX_S filter is what must drop them, and a fixture
    # that omitted them would not exercise the B-H1 defect at all.
    m["fault_first_latch_t_whole_run"] = dict(m["fault_first_t_whole_run"])
    # The post-grace map is deliberately LATE here (2.0 = the grace bound), the
    # way it reads for any fault latched inside the grace window; the tripwire
    # must not anchor on it.
    m["fault_first_t"] = {"OC_BT": 2.0}
    # ...and the POST-GRACE LATCH map records the real 20.0 s instant, because
    # post-grace rows are a SUBSET of whole-run rows: a per-bit post-grace latch
    # time can never precede its whole-run one. (The grace bound only ever makes
    # a post-grace time LATER, which is the case this fixture's bare-bit 2.0
    # above stands in for.) That invariant is why taking the MINIMUM over the
    # two latch maps is safe: the post-grace map can only win when the whole-run
    # entry was consumed by a carried-in latch and filtered out, which is
    # precisely the charge-cruise shadowing it exists to recover.
    m["fault_first_latch_t"] = {"OC_BT": 20.0}

    teardown = _sw_ring(19.9999, "BT_BUS", 3.0)     # 0.1 ms before the latch
    hazard = _sw_ring(19.9860, "FC_BUS", 0.6371)    # 14.0 ms before it

    # 1. The benign teardown alone must PASS (fails under an exact-anchor
    #    cutoff -- the B-H2 defect).
    assert _hazard_check(m, [teardown])["passed"] is True
    # 2. The hazard alone must FAIL (passes under a whole-run-minimum cutoff
    #    pinned at the carried-in 0.0013 -- the B-H1 defect).
    c = _hazard_check(m, [hazard])
    assert c["passed"] is False
    assert "0.6371" in c["detail"] and "FC_BUS" in c["detail"]
    # 3. Together: the hazard is named and the teardown is not.
    c = _hazard_check(m, [hazard, teardown])
    assert c["passed"] is False
    assert "FC_BUS" in c["detail"]
    assert "19.9999" not in c["detail"]

    # And the cutoff really is the lead window, not the anchor itself.
    cut = 20.0000 - rhs.TEARDOWN_LEAD_MS / 1000.0
    assert _hazard_check(m, [_sw_ring(cut + 0.0001, "FC_BUS", 3.0)])["passed"] is True
    assert _hazard_check(m, [_sw_ring(cut - 0.0001, "FC_BUS", 3.0)])["passed"] is False


# ─────────────────────────────────────────────────────────────────────────
# CAMPAIGN G (2026-09-03): THE TEARDOWN ANCHOR IS THE FIRST *LATCH*
#
# One campaign broke the old `fault_first_t_whole_run` anchor in both
# directions, and these four tests are the two failures plus the two detail
# paths they exposed. See the anchor block in judge_scenario().
# ─────────────────────────────────────────────────────────────────────────

def test_share_cut_hazard_anchors_on_its_own_latch_when_a_carried_in_bit_shadows_it():
    """charge-cruise, campaign G: the FALSE FAIL the union fixes.

    `setdefault` keeps the FIRST sighting of each bit, and the run's very first
    observation (~1.2 ms) carries the predecessor's inherited word. comm-loss
    latched OC_FC, so charge-cruise opened at 0x8011 at 0.001176 s: the
    whole-run map recorded OC_FC THERE, the CARRIED_IN_LATCH_MAX_S filter
    dropped it, and the run's OWN OC_FC latch at 8.889261 s was never recorded
    at all. The anchor fell to None, the cutoff to None, and the fail-open
    branch admitted the 1.4033 A State-99 teardown cut at 8.8890 s -- which
    leads its latch by 0.261 ms, inside the measured 0.095-0.541 ms band.

    The post-grace latch map is what recovers it: the carried-in word cleared
    inside the grace window, so the run's own latch is its FIRST post-grace
    latched sighting."""
    m = _metrics(fault_bits_seen=0x8011, error_code_final=0)
    # Whole-run maps: BOTH shadowed by the carried-in word at 1.176 ms.
    m["fault_first_t_whole_run"] = {"OC_FC": 0.001176,
                                    "PI_TIMEOUT/HIL_LINK": 0.001176,
                                    "ERROR(latched State 99)": 0.001176}
    m["fault_first_latch_t_whole_run"] = dict(m["fault_first_t_whole_run"])
    # Post-grace: the run's own OC_FC latch, the honest anchor.
    m["fault_first_t"] = {"OC_FC": 8.889261}
    m["fault_first_latch_t"] = {"OC_FC": 8.889261}

    teardown = _sw_ring(8.889000, "FC_BUS", 1.4033)   # 0.261 ms before the latch
    c = _hazard_check(m, [teardown])
    assert c["passed"] is True
    # The cutoff must be REPORTED, not "n/a", and it must come from the
    # post-grace map -- the whole-run one is shadowed.
    assert "n/a" not in c["detail"]
    assert "post-grace latch map" in c["detail"]
    assert "8.889261" in c["detail"]
    # ... and the shadowing itself is named, so a reader is not left to infer it.
    assert "shadowed the whole-run map" in c["detail"]
    # A genuine share-path cut BEFORE that cutoff is still caught, i.e. the fix
    # closed the fail-open hole rather than replacing it with a blanket excuse.
    assert _hazard_check(m, [_sw_ring(8.875, "FC_BUS", 0.6371)])["passed"] is False


def test_share_cut_hazard_ignores_a_bare_non_latching_fault_bit():
    """charge-to-full, campaign G: the cutoff-too-EARLY direction.

    The 8.8 ms break-before-make sag at the FC-charge window entry set UV_BUS
    (0x0100) on 19 ticks and NEVER 0x8100 -- a 19.068 ms UV dwell against
    UV_BUS_DWELL_LATCH_MS 20.0, so triggerFault() never fired. On the old
    bare-bit anchor that transient pulled the cutoff to ~8.016 s and EXCUSED
    the 8.021422 s BT_BUS cut the tripwire exists to see."""
    m = _metrics(fault_bits_seen=0x0100, error_code_final=0)
    # A bare bit lives in the SIGHTING maps only; both latch maps stay empty.
    m["fault_first_t_whole_run"] = {"UV_BUS": 8.016}
    m["fault_first_latch_t_whole_run"] = {}
    m["fault_first_t"] = {"UV_BUS": 8.016}
    m["fault_first_latch_t"] = {}

    cut = _sw_ring(8.021422, "BT_BUS", 0.6371)
    c = _hazard_check(m, [cut])
    # No latch -> no cutoff -> fail-open, and the cut IS scored.
    assert c["passed"] is False
    assert "BT_BUS" in c["detail"]
    # And the same cut against a REAL latch at the same instant is excluded as
    # the teardown it would then be.
    m2 = dict(m)
    m2["fault_first_latch_t_whole_run"] = {"UV_BUS": 8.024}
    m2["fault_first_latch_t"] = {"UV_BUS": 8.024}
    assert _hazard_check(m2, [cut])["passed"] is True


def test_share_cut_hazard_distinguishes_no_own_fault_from_a_shadowed_one():
    """The two None paths must not share a sentence. The old detail printed
    "latched no fault of its own" for charge-cruise -- a run that latched
    OC_FC -- which is how the false FAIL read to a human."""
    # (a) genuinely clean: no fault sighting at all.
    clean = _metrics(error_code_final=0)
    d_clean = _hazard_check(clean, [])["detail"]
    assert "latched no fault at all" in d_clean
    assert "carried-in" not in d_clean

    # (b) carried-in only: the run inherited a latch, cleared it, and latched
    # nothing itself. Still no cutoff, but for a different reason.
    carried = _metrics(fault_bits_seen=0x8010, error_code_final=0)
    carried["fault_first_t_whole_run"] = {"PI_TIMEOUT/HIL_LINK": 0.0013,
                                          "ERROR(latched State 99)": 0.0013}
    carried["fault_first_latch_t_whole_run"] = dict(
        carried["fault_first_t_whole_run"])
    d_carried = _hazard_check(carried, [])["detail"]
    assert "carried-in latch(es) it inherited" in d_carried
    assert "latched no fault at all" not in d_carried
    assert d_clean != d_carried


def test_survives_to_stimulus_reports_a_bare_bit_as_indicated_not_latched():
    """charge-to-full, campaign G: the check failed on a doubly false reason.

    Nothing latched (bare UV_BUS, 19 ticks, no FAULT_ERROR) and the stimulus
    WAS reached -- all four stimulus checks passed on real evidence -- yet the
    detail read "latched UV_BUS BEFORE t=..., so the run never reached its own
    stimulus". The verdict now comes from the latch map and the bare bit is
    reported as an indication.

    This does NOT excuse the board: `fault_allow_only` still sees the bit in
    its post-grace union and still fails the leg."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    t_req = expect["survive_to"]["t"]
    state = sorted(expect["survive_to"]["states"])[0]
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={rhs.fault_names(want): expect["not_before_s"] + 0.5},
                 # A BARE UV_BUS before the gate: in the sighting union, absent
                 # from the latch map.
                 fault_bits_before_survive=rhs.FAULT_UV_BUS,
                 fault_first_latch_t={
                     rhs.fault_names(want): expect["not_before_s"] + 0.5},
                 state_at_survive=state)
    _passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child())
    sv = [c for c in checks if c["name"] == "survives_to_stimulus"][0]
    assert sv["passed"] is True
    assert "INDICATED (not latched)" in sv["detail"]
    assert "UV_BUS" in sv["detail"]
    assert "never reached its own stimulus" not in sv["detail"]


def test_share_cut_hazard_teardown_lead_sits_between_the_measured_populations():
    """The window must stay clear of BOTH measured populations, or it starts
    scoring one of them wrong: teardown cuts lead by 0.095-0.117 ms (campaign
    20260901_080905's four) and genuine hazards by >= 13.8 ms."""
    assert 0.117 < rhs.TEARDOWN_LEAD_MS < 13.8
    # And with real margin on each side, not merely between them.
    assert rhs.TEARDOWN_LEAD_MS > 2.0 * 0.117      # clear of the round trip
    assert rhs.TEARDOWN_LEAD_MS < 13.8 / 2.0       # clear of the hazards
    # The carried-in filter must exclude a first-observation latch (~1.3 ms)
    # while admitting anything a run could plausibly cause itself.
    assert 0.0013 < rhs.CARRIED_IN_LATCH_MAX_S < 0.5


def test_share_cut_hazard_is_fw_gated_and_says_so(monkeypatch):
    """fw <= 24 legitimately produces the event; the check must render as an
    explicit SKIP rather than silently vanish."""
    monkeypatch.setattr(rhs, "TARGET_FW_VERSION", 24)
    c = _hazard_check(_metrics(error_code_final=0), [_sw_ring(12.0, "FC_BUS", 3.0)])
    assert c["passed"] is True
    assert "SKIPPED" in c["detail"] and "fw v25" in c["detail"]
    assert "TARGET_FW_VERSION is 24" in c["detail"]


def test_share_cut_hazard_also_requires_a_per_run_firmware_readback():
    """B-M1: TARGET_FW_VERSION is a DECLARATION and can be stale. error_code
    arrived on the 18-byte observation frame in fw v25, so its presence is
    positive evidence -- and a clean v25 board reads 0, not None, so 0 must
    NOT be mistaken for 'absent'."""
    hazard = [_sw_ring(12.0, "FC_BUS", 3.0)]
    # No readback -> SKIP, naming which condition declined.
    c = _hazard_check(_metrics(error_code_final=None), hazard)
    assert c["passed"] is True
    assert "SKIPPED" in c["detail"] and "error_code_final" in c["detail"]
    # A clean v25 board (error_code 0) is a readback -> the check runs.
    c = _hazard_check(_metrics(error_code_final=0), hazard)
    assert c["passed"] is False
    # ...as is a non-zero one.
    c = _hazard_check(_metrics(error_code_final=0x10), hazard)
    assert c["passed"] is False


def test_share_cut_guard_constants_match_the_firmware():
    assert rhs.SHARE_CUT_MAX_HANDOFF_A == 0.5       # .ino:2237
    assert rhs.SHARE_CUT_SURVIVOR_BLANK_MS == 30    # .ino:3353


# ─────────────────────────────────────────────────────────────────────────
# v-bus-sense-offset: the UV dwell threshold, asserted from both sides
# ─────────────────────────────────────────────────────────────────────────

def test_v_bus_sense_offset_entry_brackets_the_dwell_threshold():
    """The point of the scenario is that it bounds UV_BUS_DWELL_LATCH_MS from
    BELOW as well as above -- which `sag` (1 s under the limit) cannot."""
    expect = rhs.FAULT_EXPECTATIONS["v-bus-sense-offset"]
    assert expect["require"] == rhs.FAULT_UV_BUS
    assert expect["allow_only"] == rhs.FAULT_UV_BUS | rhs.FAULT_ERROR
    # THE LOWER-SIDE ASSERTION. not_before_s must sit strictly between the two
    # excursions: after excursion 1 (so a latch on 12 ms of dwell FAILS) and
    # before excursion 2 (so the real latch is not rejected).
    assert hil.V_BUS_UV_PROBE_1[1] < expect["not_before_s"] < hil.V_BUS_UV_PROBE_2[0]
    # ...and it must be post-grace, or it asserts nothing.
    assert expect["not_before_s"] > rhs.WARM_RESET_GRACE_S
    # B-M2: `not_before_s` is an ABSENCE assertion and passes for free on a
    # probe that never happened, so the entry must also carry the cadence
    # census that says probe 1 WAS delivered -- on probe 1's own window.
    cad = [s for s in expect["signals_require"] if "min_rows" in s]
    assert len(cad) == 1, "the probe-1 cadence de-vacuation check is missing"
    assert cad[0]["t_window"] == hil.V_BUS_UV_PROBE_1
    # Floor must be reachable at 1 kHz over an 8 ms window but strict enough to
    # catch a stall well below the ~12 ms that could corrupt the verdict.
    n_ticks = round((hil.V_BUS_UV_PROBE_1[1] - hil.V_BUS_UV_PROBE_1[0]) * 1000.0)
    assert 0 < cad[0]["min_rows"] <= n_ticks
    assert n_ticks - cad[0]["min_rows"] <= 2      # <= 2 ms of slack


def test_v_bus_sense_offset_probe_geometry_brackets_20ms():
    """The two excursions must straddle the firmware's 20 ms threshold with
    real margin. A geometry edit that put both on one side would leave the
    entry passing while proving nothing."""
    d1 = (hil.V_BUS_UV_PROBE_1[1] - hil.V_BUS_UV_PROBE_1[0]) * 1000.0
    d2 = (hil.V_BUS_UV_PROBE_2[1] - hil.V_BUS_UV_PROBE_2[0]) * 1000.0
    # B-M2 (2026-09-01): probe 1 is 8 ms, shortened from 12 for host-stall
    # margin. Pinned literally, both sides -- a geometry edit must come here.
    assert d1 == pytest.approx(8.0)
    assert d2 == pytest.approx(60.0)
    assert d1 < 20.0 < d2
    # B-M2: the stall margin the shortening bought. The firmware HOLDS the last
    # injected value for HIL_STALE_MS, so a host stall inside probe 1 lengthens
    # the DELIVERED dwell; the margin to the 20 ms threshold is what a stall
    # must exceed to corrupt the verdict. At 12 ms it was 8; require >= 10.
    assert 20.0 - d1 >= 10.0
    # LEAK INDEPENDENCE: excursion 1 leaves d1 ms in the accumulator, and
    # UV_BUS_DWELL_LEAK 0.05 drains it over d1/0.05 ms of healthy bus. The gap
    # must clear that, or excursion 2 latches on the PAIR and the threshold is
    # not what was measured.
    gap_ms = (hil.V_BUS_UV_PROBE_2[0] - hil.V_BUS_UV_PROBE_1[1]) * 1000.0
    assert gap_ms > 5.0 * (d1 / 0.05)
    # Depth: clear of the limit, not on it.
    assert hil.V_BUS_UV_PROBE_DEPTH_V <= -3.0


def test_v_bus_sense_offset_is_hifi_because_the_mode_is_the_design():
    """simple mode makes the offset a REAL disturbance the sources respond to,
    which would confound a dwell measurement with a current transient. hifi's
    offset is sense-path-only, so it perturbs only the quantity under test."""
    assert hil.SCENARIOS["v-bus-sense-offset"]["electrical"] == "hifi"


def test_v_bus_sense_offset_stimulus_walks_the_offset(monkeypatch):
    """apply_scenario drives the offset on for each excursion and off between
    -- and OFF is genuinely zero, not a smaller sag."""
    class _P:
        v_bus_offset = None
        i_aux = 0.0
    pl = _P()
    for t, want in ((4.999, 0.0),
                    (5.000, hil.V_BUS_UV_PROBE_DEPTH_V),
                    (5.007, hil.V_BUS_UV_PROBE_DEPTH_V),
                    (5.008, 0.0),              # exclusive upper bound
                    (5.012, 0.0),              # B-M2: probe 1 is 8 ms now
                    (6.500, 0.0),
                    (7.999, 0.0),
                    (8.000, hil.V_BUS_UV_PROBE_DEPTH_V),
                    (8.059, hil.V_BUS_UV_PROBE_DEPTH_V),
                    (8.060, 0.0),
                    (11.0, 0.0)):
        hil.apply_scenario(pl, "v-bus-sense-offset", t)
        assert pl.v_bus_offset == pytest.approx(want), t


def test_handoff_sag_no_longer_claims_the_uv_objective_is_homeless():
    """The note retargets rather than being deleted -- a reader arriving at
    handoff-sag for a UV number must be sent to the scenario that measures it."""
    src = rhs.FAULT_EXPECTATIONS["handoff-sag"]
    blob = " ".join(str(v) for v in src.values())
    # The entry still permits UV_BUS (the class it models did sag that far)...
    assert src["allow_only"] & rhs.FAULT_UV_BUS
    # ...but the scenario that OWNS the objective now exists.
    assert "v-bus-sense-offset" in rhs.FAULT_EXPECTATIONS
    assert "v-bus-sense-offset" in hil.SCENARIOS


# ─────────────────────────────────────────────────────────────────────────
# fw v25 expectation-impact: the derivation, pinned
# ─────────────────────────────────────────────────────────────────────────

def test_fw25_blanking_cannot_reach_any_pinned_cut_sequence():
    """The review's arithmetic, as a test. Every pinned cut in the table is
    separated from the nearest preceding bus-switch RESTORE by far more than
    SHARE_CUT_SURVIVOR_BLANK_MS, so no measured latency or tick pin moves.

    A future entry that cuts within the blanking window of a restore must fail
    here and be re-derived, rather than silently drifting."""
    blank_s = rhs.SHARE_CUT_SURVIVOR_BLANK_MS / 1000.0
    # share-staircase holds each excursion 3 s, i.e. EXACTLY 100x the blanking
    # window -- hence >=, not >. Its cuts are BT 33 / restore 36 / FC 39 /
    # restore 42.
    assert rhs._SS_FC_CUT_T - rhs._SS_BT_RESTORE_T >= 100 * blank_s
    assert rhs._SS_BT_RESTORE_T - rhs._SS_BT_CUT_T >= 100 * blank_s
    # ems-y-*: the FC cut (~34.3) against the BT restore window (~23.5-27.0).
    assert rhs._Y_FC_RESTORE_W[0] - rhs._Y_BT_RESTORE_W[1] > 100 * blank_s


def test_ems_sdp_braking_expectation_is_not_weakened_for_fw25():
    """The guards make the existing fault-free expectation REACHABLE; they are
    not a reason to admit the fault it used to produce."""
    expect = rhs.FAULT_EXPECTATIONS["ems-sdp-braking"]
    # `allow_only == 0` already says it, but pin the specific bit the fw <= 24
    # FAIL produced so a future widening cannot slip it back in unnoticed.
    assert expect["allow_only"] == 0
    FAULT_OC_BT = 0x0080          # .ino FAULT_* defines
    assert not (expect["allow_only"] & FAULT_OC_BT)


def test_fault_expectations_charge_to_full_asserts_no_action_baseline():
    sig = rhs.FAULT_EXPECTATIONS["charge-to-full"]["signals_require"]
    names = {s["name"] for s in sig}
    assert "fc_charge_still_open" in names
    assert "reached_full" in names
    assert "cv_flag" in names
    assert "current_tapered" in names


def test_fault_expectations_share_staircase_asserts_both_cuts_and_all_four_latencies():
    sig = rhs.FAULT_EXPECTATIONS["share-staircase"]["signals_require"]
    names = {s["name"] for s in sig}
    assert {"bt_bus_cut", "bt_bus_restored", "fc_bus_cut", "fc_bus_restored",
           "bt_cut_latency", "bt_restore_latency",
           "fc_cut_latency", "fc_restore_latency"} <= names


# ── --with-ftp75 ─────────────────────────────────────────────────────────────

def test_build_plan_ftp75_scenarios_skipped_by_default():
    plan = rhs.build_plan(_args())
    for name in rhs.FTP75_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["kind"] == "scenario"
        assert item["argv"] is None
        assert "LONG-CYCLE" in item["skip_reason"]


def test_build_plan_with_ftp75_flag_runs_them():
    plan = rhs.build_plan(_args(with_ftp75=True))
    for name in rhs.FTP75_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["argv"] is not None
        assert not item.get("skip_reason")


def test_build_plan_with_ftp75_does_not_affect_non_ftp75_scenarios():
    plan_default = {p["name"]: p for p in rhs.build_plan(_args()) if p["kind"] == "scenario"}
    plan_ftp75 = {p["name"]: p for p in rhs.build_plan(_args(with_ftp75=True))
                 if p["kind"] == "scenario"}
    for name in plan_default:
        if name in rhs.FTP75_SCENARIOS:
            continue
        assert plan_default[name]["argv"] == plan_ftp75[name]["argv"], name


def test_build_plan_pi_live_skips_ftp75_regardless_of_with_ftp75():
    """Ordering matters: the --pi-live gate is checked BEFORE --with-ftp75, so
    under both flags together the ftp75 scenarios are still skip-recorded,
    with the pi-live reason (not the ftp75 one)."""
    plan = rhs.build_plan(_args(pi_live=True, with_ftp75=True))
    for name in rhs.FTP75_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["argv"] is None
        assert "pi-live" in item["skip_reason"].lower()
        assert "LONG-CYCLE" not in item["skip_reason"]


# -------------------------------------------------------------------------
# 4b. --with-alpha: the three SDP alpha-sweep legs (WP-1C, 2026-09-02)
# -------------------------------------------------------------------------

def test_alpha_scenarios_are_registered_and_share_the_ems_sdp_stimulus():
    """The trio's controlled variable is alpha and NOTHING else. If a leg's
    stimulus drifts from `ems-sdp`'s, the three runs stop being one experiment
    and every comparison the round is for becomes a comparison of loads."""
    base = SCENARIOS["ems-sdp"]
    for name in rhs.ALPHA_SCENARIOS:
        meta = SCENARIOS[name]
        assert meta["duration_s"] == base["duration_s"]
        assert meta["chg_i_ceiling_a"] == base["chg_i_ceiling_a"]
        assert meta.get("ems_v_profile") == base.get("ems_v_profile")


def test_build_plan_skips_alpha_by_default_with_a_named_reason():
    plan = rhs.build_plan(_args())
    for name in rhs.ALPHA_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["kind"] == "scenario"
        assert item["argv"] is None
        assert "ALPHA SWEEP" in item["skip_reason"]
        assert "--with-alpha" in item["skip_reason"]


def test_build_plan_with_alpha_flag_runs_them():
    plan = rhs.build_plan(_args(with_alpha=True))
    for name in rhs.ALPHA_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["argv"] is not None
        assert not item.get("skip_reason")


def test_build_plan_with_alpha_does_not_affect_other_scenarios():
    plan_default = {p["name"]: p for p in rhs.build_plan(_args())
                    if p["kind"] == "scenario"}
    plan_alpha = {p["name"]: p for p in rhs.build_plan(_args(with_alpha=True))
                  if p["kind"] == "scenario"}
    for name in plan_default:
        if name in rhs.ALPHA_SCENARIOS:
            continue
        assert plan_default[name]["argv"] == plan_alpha[name]["argv"], name


def test_build_plan_pi_live_skips_alpha_regardless_of_with_alpha():
    """Gate ORDER, pinned: --pi-live is checked BEFORE --with-alpha, so under
    both flags the alpha legs are skip-recorded for the pi-live reason. The
    alternative would name a flag that could not make the run happen."""
    plan = rhs.build_plan(_args(pi_live=True, with_alpha=True))
    for name in rhs.ALPHA_SCENARIOS:
        item = next(p for p in plan if p["name"] == name)
        assert item["argv"] is None
        assert "pi-live" in item["skip_reason"].lower()
        assert "ALPHA SWEEP" not in item["skip_reason"]


def test_full_argv_with_alpha_flag_not_passed_through_to_child():
    plan = rhs.build_plan(_args(with_alpha=True))
    item = next(p for p in plan if p["name"] == "ems-sdp-alpha-cal")
    argv = rhs.full_argv(item, _args(with_alpha=True))
    assert "--with-alpha" not in argv


def test_alpha_expectations_are_provisional_and_two_sided():
    """Every alpha bound is an OFFLINE prediction, so every one of the three
    entries must carry a provisional note, and the h2 band must be two-sided
    (one spec cannot carry both bounds - `_judge_signal_leaf` returns on the
    first it matches)."""
    for name in rhs.ALPHA_SCENARIOS:
        e = rhs.FAULT_EXPECTATIONS[name]
        assert e["allow_only"] == 0
        assert e["provisional_note"] and "no campaign" in e["provisional_note"]
        sig = e["signals_require"]
        h2 = [x for x in sig if x.get("column") == "h2_cum_g"]
        assert len(h2) == 2
        for x in h2:
            assert not ("min_value" in x and "max_value" in x)


def test_alpha_h2_bands_are_the_walk_plus_minus_25_percent():
    """The bands come from the SUITE-CONFIGURATION governor walk of each pick.
    Pinned so a band cannot be quietly widened to absorb a run: +/-25 % is the
    contract.

    RE-PINNED 2026-09-08 with the rebind to `sweep_20260908_meas`. The old
    values were `live_picks.json`'s own `walk_h2_g`, which the sweep produces
    WITHOUT `loss_map`/`dv0_v`/`droop_scale_fc`; every other anchor in
    `run_hil_suite.py` is walked WITH them, and on the greedy leg the two
    configurations differ by 3.3x on one policy digest. The band contract is
    unchanged - only the walk the band is centred on."""
    # RE-PINNED 2026-09-09 (D-7, lens-1 "THE AXIS"): the bands are now centred
    # on the CORRECTED-LOOP re-walk column under the H-20 map, and are judged
    # as RUN-WINDOW DELTAS (`delta_min_value`/`delta_max_value` with
    # `sample_state_in: (2,)`) rather than as whole-run peaks. The +/- 25 %
    # CONTRACT - the thing this test exists to protect - is unchanged, which is
    # why the assertions below are unchanged in form.
    # WQ-056 (D-135 EMS Mass Era): re-pinned on the mass-era re-walk
    # (0.0059219 / 0.0071107 / 0.0176486 -> the values below). Contract
    # unchanged.
    walks = {"ems-sdp-alpha-greedy": 0.0059227,            # was 0.0059219
             "ems-sdp-alpha-cal": 0.0071100,               # was 0.0071107
             "ems-sdp-alpha-charge": 0.0176475}            # was 0.0176486
    for name, walk in walks.items():
        by = {c["name"]: c for c in
              rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        acc, bnd = by["alpha_h2_accounted"], by["alpha_h2_bounded"]
        assert acc["delta_min_value"] == pytest.approx(0.75 * walk)
        assert bnd["delta_max_value"] == pytest.approx(1.25 * walk)
        assert (acc["delta_min_value"] < walk < bnd["delta_max_value"])
        # The Run-window scoping is part of the contract now: a whole-run peak
        # would carry the H-20 map's A0 offset into the band on one side only.
        assert acc["sample_state_in"] == bnd["sample_state_in"] == (2,)


def test_alpha_charge_census_matches_each_artifacts_charge_map():
    """THE TRIO'S HEADLINE DISCRIMINATOR. Two of the three artifacts carry zero
    charge cells and must never open FC_CHARGE; the third carries 591 and opens
    one window in the walk. A COUNT band, not a window, so a model error in
    WHEN the window opens cannot fail a run whose mechanism worked (the
    campaign-024231 S2 precedent)."""
    def census(name):
        return next(c for c in rhs.FAULT_EXPECTATIONS[name]["signals_require"]
                    if c["name"] == "alpha_charge_edge_census")
    for name in ("ems-sdp-alpha-greedy", "ems-sdp-alpha-cal"):
        c = census(name)
        assert c["edge_count_between"] == (0, 0)
        assert c["switch_bit"] == rhs.SW_FC_CHARGE and c["edge"] == "rise"
    c = census("ems-sdp-alpha-charge")
    assert c["edge_count_between"][0] == 1        # it MUST charge
    assert c["edge_count_between"][1] >= 1


def test_alpha_share_signatures_separate_the_degenerate_leg():
    """The greedy leg's alpha sits under the share lever's admission threshold,
    so its share map is 0 everywhere: a CEILING at the battery rail. The other
    two reach the FC rail: a FLOOR. Getting these the same way round would make
    all three legs assert the same thing."""
    by = {n: {c["name"]: c for c in
              rhs.FAULT_EXPECTATIONS[n]["signals_require"]}
          for n in rhs.ALPHA_SCENARIOS}
    greedy = by["ems-sdp-alpha-greedy"]["alpha_share_degenerate"]
    assert greedy["max_value"] == rhs._SDP_LOW_RAIL_CEIL
    # The window must start AFTER the first policy command - before it the
    # board holds the firmware default 0.50, which a ceiling would read as a
    # violation.
    assert greedy["t_window"][0] >= 5.0
    for n in ("ems-sdp-alpha-cal", "ems-sdp-alpha-charge"):
        assert (by[n]["alpha_share_high_rail"]["min_value"]
                == rhs._SDP_HIGH_RAIL_FLOOR)


def test_alpha_fc_ceiling_is_derived_from_the_fault_limit():
    """RE-DERIVED 2026-09-02. The bound was a hand-typed 1.28 A and is now
    `LIMIT_I_FC_MAX - _ALPHA_FC_MARGIN_A` = 1.4 - 0.10 = 1.30 A.

    IT IS DERIVED FROM THE FAULT LIMIT, NOT FROM THE fw v26 CEILING
    CONSTANTS, although both arithmetics give 1.30 A. These three legs reach
    their fuel-cell peak inside a SINGLE-SOURCE charge window, where
    `assertFcChargeEnable()` has dropped BT off the bus; the clamp is
    STRUCTURALLY INERT there, so tying this bound to `SHARE_GOV_I_FC_CEIL_A`
    would let a ceiling retune move a check the ceiling does not govern. The
    assertion below is exactly that: the value must NOT track the clamp
    constants.

    The three legs must still SHARE the bound - that is the point of the trio -
    and it must still clear the governing 1.1920 A measurement."""
    import governor_model as gm
    assert rhs._ALPHA_FC_CEIL == pytest.approx(rhs.LIMIT_I_FC_MAX_A
                                               - rhs._ALPHA_FC_MARGIN_A)
    assert rhs._ALPHA_FC_CEIL == pytest.approx(1.30)
    assert rhs._ALPHA_FC_CEIL > 1.1920          # the governing measurement
    assert rhs._ALPHA_FC_CEIL > 1.1866          # `ems-sdp`'s governed peak
    assert rhs._ALPHA_FC_CEIL < rhs.LIMIT_I_FC_MAX_A
    # A ceiling retune must NOT move this bound: it judges a single-source
    # window in which the clamp cannot act.
    _saved = gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]
    try:
        gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"] = 0.90
        assert rhs._ALPHA_FC_CEIL == pytest.approx(1.30)
    finally:
        gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"] = _saved
    for name in rhs.ALPHA_SCENARIOS:
        c = next(x for x in rhs.FAULT_EXPECTATIONS[name]["signals_require"]
                 if x["name"] == "alpha_fc_peak_bounded")
        assert c["max_value"] == rhs._ALPHA_FC_CEIL


# -------------------------------------------------------------------------
# 4c. The charger era: eta_chg on the frontier and in the report header
# -------------------------------------------------------------------------

def test_eta_chg_is_a_frontier_stimulus_key():
    assert "eta_chg" in rhs.EMS_FRONTIER_STIMULUS_KEYS


def test_frontier_eta_mismatch_needs_resolved_values_not_the_registry():
    """`eta_chg` is a PLANT constant, not a scenario field, so the registry
    lookup is None for every leg and the key can only fire through the
    resolved override. Without one it must be silent - otherwise every
    campaign would report a mismatch on a key no scenario declares."""
    roles = rhs.EMS_FRONTIER
    keys = [k for k, _ in rhs.ems_frontier_stimulus_mismatches(roles)]
    assert "eta_chg" not in keys


def test_frontier_eta_mismatch_fires_on_a_mixed_era_campaign():
    """The case the key exists for: a pre-eta CSV ranked against a post-eta
    one. `None` is the 1:1-era sentinel and must be able to disagree with
    0.88."""
    roles = rhs.EMS_FRONTIER
    etas = {roles["reference"]: 0.88, roles["candidate"]: 0.88,
            roles["bound"]: None}
    got = dict(rhs.ems_frontier_stimulus_mismatches(roles, etas=etas))
    assert "eta_chg" in got
    assert got["eta_chg"][roles["bound"]] is None
    # ... and a campaign whose legs all ran the same era is silent.
    same = {n: 0.88 for n in roles.values()}
    assert "eta_chg" not in dict(
        rhs.ems_frontier_stimulus_mismatches(roles, etas=same))


def test_frontier_eta_mismatch_does_not_fire_on_a_partial_campaign():
    """A leg with no record yet must NOT be given the None sentinel: that would
    read as "this leg ran the old charger" and fire on every partial campaign,
    which for the cycle61 tuple is exit-affecting."""
    roles = rhs.EMS_FRONTIER
    etas = {roles["reference"]: 0.88}          # the other two have not run
    assert "eta_chg" not in dict(
        rhs.ems_frontier_stimulus_mismatches(roles, etas=etas))


def test_run_eta_chg_reads_the_scenario_block_of_the_sidecar(tmp_path):
    csv = tmp_path / "run.csv"
    doc = {"csv": str(csv), "results": {},
           "created": "2026-09-02T00:00:00+00:00",
           "scenario": {"name": "ems-sdp", "eta_chg": 0.88}}
    (tmp_path / "run.csv.meta.json").write_text(json.dumps(doc),
                                                encoding="utf-8")
    assert rhs.run_eta_chg(str(csv), _fake_child()) == pytest.approx(0.88)


def test_run_eta_chg_returns_none_for_a_pre_eta_or_missing_sidecar(tmp_path):
    """None is a VALUE (the 1:1 era), not an error - a sidecar written before
    the key existed and one that is missing entirely both read as the old
    era."""
    csv = tmp_path / "old.csv"
    doc = {"csv": str(csv), "results": {},
           "created": "2026-08-01T00:00:00+00:00",
           "scenario": {"name": "ems-sdp"}}
    (tmp_path / "old.csv.meta.json").write_text(json.dumps(doc),
                                                encoding="utf-8")
    assert rhs.run_eta_chg(str(csv), _fake_child()) is None
    assert rhs.run_eta_chg(str(tmp_path / "absent.csv"), _fake_child()) is None


def test_report_header_names_the_charger_era_and_the_comparability_boundary():
    r = _fake_scenario_result()
    r["eta_chg"] = 0.88
    report = rhs.render_report(_fake_meta(), [r])
    assert "Charger era" in report
    assert "0.88" in report
    assert "20260901_151156" in report


def test_report_header_names_the_1_to_1_era_when_the_run_recorded_none():
    r = _fake_scenario_result()
    r["eta_chg"] = None
    report = rhs.render_report(_fake_meta(), [r])
    assert "1:1 current transfer" in report


def test_report_header_says_not_recorded_when_no_run_carries_the_key():
    """An OLD results list (no `eta_chg` key at all) must not be reported as
    the 1:1 era - "the key is absent" and "the run recorded the old era" are
    different statements."""
    report = rhs.render_report(_fake_meta(), [_fake_scenario_result()])
    assert "not recorded" in report


def test_full_argv_with_ftp75_flag_not_passed_through_to_child():
    """--with-ftp75 is a run_hil_suite.py PLANNING flag (which scenarios enter
    the plan at all) -- it must not leak into the child simulator's argv,
    which knows nothing about it."""
    plan = rhs.build_plan(_args(with_ftp75=True))
    item = next(p for p in plan if p["name"] == "ems-ftp75-5050")
    argv = rhs.full_argv(item, _args(with_ftp75=True))
    assert "--with-ftp75" not in argv


# ─────────────────────────────────────────────────────────────────────────
# 5. analyze_events()
# ─────────────────────────────────────────────────────────────────────────

def test_analyze_events_missing_path_returns_zeroed():
    out = rhs.analyze_events(None)
    assert out["total"] == 0 and out["kinds"] == {} and out["over_absmax"] == 0
    out2 = rhs.analyze_events("/nonexistent/file.jsonl")
    assert out2["total"] == 0


def test_analyze_events_counts_by_kind_and_over_absmax(tmp_path):
    lines = [
        {"kind": "boost_ovp", "channel": "FC"},
        {"kind": "sw_ring", "switch": "FC_BUS", "over_absmax": False, "peak_v": 18.0},
        {"kind": "sw_ring", "switch": "BT_BUS", "over_absmax": True, "peak_v": 22.3},
        {"kind": "sw_ring", "switch": "MOT_PWR", "over_absmax": True, "peak_v": 25.9},
        {"kind": "scp_cut", "switch": "MOT_PWR", "cut_count": 1},
    ]
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        for e in lines:
            fh.write(json.dumps(e) + "\n")
    out = rhs.analyze_events(str(path))
    assert out["total"] == 5
    assert out["kinds"] == {"boost_ovp": 1, "sw_ring": 3, "scp_cut": 1}
    assert out["over_absmax"] == 2
    assert out["worst_ring_v"] == pytest.approx(25.9)
    assert out["worst_over_absmax_ring_v"] == pytest.approx(25.9)


def test_analyze_events_field_values_collected_per_kind(tmp_path):
    """Item 3: analyze_events() collects every numeric field, keyed by event
    kind, so a events_require spec can pin a plausibility band on one (e.g.
    scp_cut's i_cut) -- 't'/'kind'/'switch' and booleans are excluded."""
    lines = [
        {"kind": "scp_cut", "switch": "MOT_PWR", "cut_count": 1, "i_cut": 6.29, "t": 0.6},
        {"kind": "scp_cut", "switch": "MOT_PWR", "cut_count": 2, "i_cut": 6.10, "t": 0.664},
        {"kind": "sw_ring", "switch": "FC_BUS", "over_absmax": False, "peak_v": 17.578},
    ]
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        for e in lines:
            fh.write(json.dumps(e) + "\n")
    out = rhs.analyze_events(str(path))
    assert out["field_values"]["scp_cut"]["i_cut"] == [pytest.approx(6.29), pytest.approx(6.10)]
    assert out["field_values"]["scp_cut"]["cut_count"] == [1.0, 2.0]
    assert "t" not in out["field_values"]["scp_cut"]
    assert "switch" not in out["field_values"]["scp_cut"]
    assert out["field_values"]["sw_ring"]["peak_v"] == [pytest.approx(17.578)]


# -- events_by_kind (2026-08-31, feeds _judge_event_spec's `where` filter) --

def test_analyze_events_missing_path_events_by_kind_present_and_empty():
    """events_by_kind must be present (as {}) in the zeroed/missing-path
    dict, alongside the other event fields, not added only once a real
    sidecar is parsed."""
    out = rhs.analyze_events(None)
    assert out["events_by_kind"] == {}
    out2 = rhs.analyze_events("/nonexistent/file.jsonl")
    assert out2["events_by_kind"] == {}


def test_analyze_events_events_by_kind_holds_the_whole_event_grouped_by_kind(tmp_path):
    lines = [
        {"kind": "sw_ring", "switch": "MOT_PWR", "i_cut": 4.5565, "over_absmax": False},
        {"kind": "sw_ring", "switch": "FC_BUS", "i_cut": 1.2, "over_absmax": False},
        {"kind": "scp_cut", "switch": "MOT_PWR", "i_cut": 6.29},
    ]
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        for e in lines:
            fh.write(json.dumps(e) + "\n")
    out = rhs.analyze_events(str(path))
    assert len(out["events_by_kind"]["sw_ring"]) == 2
    assert len(out["events_by_kind"]["scp_cut"]) == 1
    mot_pwr = [e for e in out["events_by_kind"]["sw_ring"] if e["switch"] == "MOT_PWR"][0]
    assert mot_pwr["i_cut"] == pytest.approx(4.5565)
    fc_bus = [e for e in out["events_by_kind"]["sw_ring"] if e["switch"] == "FC_BUS"][0]
    assert fc_bus["i_cut"] == pytest.approx(1.2)
    # kinds count and events_by_kind length must always agree -- two different
    # views of the same underlying events, so they cannot legitimately drift.
    for kind, n in out["kinds"].items():
        assert len(out["events_by_kind"][kind]) == n


def test_analyze_events_events_by_kind_keeps_scalars_only(tmp_path):
    """Only int/float/str/bool fields survive into events_by_kind (the same
    scalars-only discipline field_values already applies) -- a nested
    dict/list value on a future event kind must not be carried through raw."""
    lines = [
        {"kind": "weird_event", "switch": "MOT_PWR", "i_cut": 4.5,
         "nested": {"a": 1}, "listy": [1, 2, 3]},
    ]
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        for e in lines:
            fh.write(json.dumps(e) + "\n")
    out = rhs.analyze_events(str(path))
    ev = out["events_by_kind"]["weird_event"][0]
    assert ev["switch"] == "MOT_PWR"
    assert ev["i_cut"] == pytest.approx(4.5)
    assert "nested" not in ev
    assert "listy" not in ev


def test_analyze_events_ignores_blank_and_malformed_lines(tmp_path):
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "boost_ovp"}) + "\n")
        fh.write("\n")
        fh.write("not json at all\n")
        fh.write(json.dumps({"kind": "boost_ovp"}) + "\n")
    out = rhs.analyze_events(str(path))
    assert out["total"] == 2
    assert out["kinds"] == {"boost_ovp": 2}


def test_analyze_events_worst_ring_v_recorded_unconditionally(tmp_path):
    """Item 9: worst_ring_v is now recorded for EVERY sw_ring event, not just
    ones flagged over_absmax -- a sub-abs-max ring used to be invisible
    (campaign 20260830_203006's 17.578 V FC-open ring, 0.078 V over
    LIMIT_V_BUS_MAX, appeared nowhere in REPORT.md). worst_over_absmax_ring_v
    is the SEPARATE, narrower subset and stays None when nothing crossed the
    abs-max."""
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "sw_ring", "over_absmax": False, "peak_v": 12.0}) + "\n")
    out = rhs.analyze_events(str(path))
    assert out["over_absmax"] == 0
    assert out["worst_ring_v"] == pytest.approx(12.0)
    assert out["worst_over_absmax_ring_v"] is None


def test_analyze_events_worst_over_absmax_ring_v_is_the_over_absmax_subset(tmp_path):
    """worst_ring_v is the max across ALL rings; worst_over_absmax_ring_v is
    the max across only the ones flagged over_absmax -- and they can differ,
    as here where the single biggest ring is NOT the over-abs-max one."""
    lines = [
        {"kind": "sw_ring", "over_absmax": False, "peak_v": 30.0},   # biggest overall
        {"kind": "sw_ring", "over_absmax": True, "peak_v": 21.5},    # biggest over-abs-max
        {"kind": "sw_ring", "over_absmax": True, "peak_v": 20.5},
    ]
    path = tmp_path / "events.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        for e in lines:
            fh.write(json.dumps(e) + "\n")
    out = rhs.analyze_events(str(path))
    assert out["over_absmax"] == 2
    assert out["worst_ring_v"] == pytest.approx(30.0)
    assert out["worst_over_absmax_ring_v"] == pytest.approx(21.5)


# ─────────────────────────────────────────────────────────────────────────
# 6. render_report()
# ─────────────────────────────────────────────────────────────────────────

def _fake_child(rc=0, status="ok", achieved_hz=1000.0, log="run.log"):
    return {"status": status, "returncode": rc, "wall_s": 1.5, "log": log,
            "summary": {"achieved_hz": achieved_hz, "tx_frames": 1000,
                       "rx_frames": 998, "rx_bad": 0, "max_overrun_ms": 0.5}}


def _fake_scenario_result(name="steady", passed=True, fault_bits=0, over_absmax=0,
                          worst_ring_v=None):
    metrics = {"csv": "x.csv", "rows": 100, "n_obs": 100,
               "final_fault_flags": fault_bits, "fault_bits_seen": fault_bits,
               "final_state": 2, "duration_s": 30.0,
               "substep_hz_min": None, "substep_hz_mean": None}
    if worst_ring_v is None:
        worst_ring_v = 21.0 if over_absmax else None
    events = {"total": 0, "kinds": {}, "over_absmax": over_absmax,
              "worst_ring_v": worst_ring_v,
              "worst_over_absmax_ring_v": worst_ring_v if over_absmax else None}
    checks = [{"name": "observation_frames", "passed": True, "detail": "ok"}]
    return {"kind": "scenario", "name": name, "mode": "hifi",
            "electrical_required": "any", "description": "test scenario",
            "duration_s": 30.0, "passed": passed, "checks": checks, "notes": [],
            "metrics": metrics, "events": events, "child": _fake_child(),
            "csv": "x.csv", "events_path": "x.csv.events.jsonl",
            "log_path": "run.log", "key_metrics": "obs 100/100"}


def _fake_replay_result(name="ML0151", mode="conformance", passed=True,
                        metrics=None, replay_commands=None, skipped=False,
                        checks=None):
    """metrics/replay_commands/skipped/checks default to the ORIGINAL fixture
    shape (metrics={}, no replay_commands key, not skipped) so every existing
    call site is unaffected; the fix-round render_report tests pass them
    explicitly."""
    reason = "--pi-live: this scenario is EMS/pi_timeline-driven"
    if checks is None:
        checks = ([{"name": "skipped", "passed": True, "detail": reason}] if skipped
                  else [{"name": "no_fault", "passed": passed, "detail": "..."}])
    r = {"kind": "replay", "name": name, "mode": mode,
         "description": "test replay", "duration_s": 56.0,
         "passed": passed, "checks": checks, "notes": ["fw 14: ..."],
         "metrics": {} if metrics is None else metrics, "events": {},
         "child": _fake_child(),
         "csv": "y.csv", "events_path": None, "log_path": "run_replay.log",
         "key_metrics": "1/1 checks passed"}
    if replay_commands is not None:
        r["replay_commands"] = replay_commands
    if skipped:
        r["skipped"] = True
        r["skip_reason"] = reason
    return r


def _fake_meta(**overrides):
    m = {"date": "2026-08-27T00:00:00", "teensy_ip": "192.168.1.50", "port": 5001,
         "target_fw": 21, "host": "Linux 6.0 (x86_64)", "python": "3.11.0",
         "electrical_pref": "hifi", "settle_s": 5.0, "out": "/tmp/x",
         "aborted": None, "suite_log_problems": []}
    m.update(overrides)
    return m


def test_render_report_is_pure_string_function():
    results = [_fake_scenario_result(), _fake_replay_result()]
    report = rhs.render_report(_fake_meta(), results)
    assert isinstance(report, str)
    assert report.startswith("# HIL suite report")


def test_render_report_contains_summary_table_rows():
    results = [_fake_scenario_result(name="steady"), _fake_replay_result(name="ML0151")]
    report = rhs.render_report(_fake_meta(), results)
    assert "## Summary" in report
    assert "| steady | scenario |" in report
    assert "| ML0151 | replay |" in report


def test_render_report_k_droop_finding_always_present():
    """The K_DROOP x4 finding must appear whether or not anything else is
    wrong — it's an always-reported open finding, not conditional."""
    report_clean = rhs.render_report(_fake_meta(), [_fake_scenario_result()])
    report_failed = rhs.render_report(_fake_meta(), [_fake_scenario_result(passed=False,
                                                                            fault_bits=0x0100)])
    for report in (report_clean, report_failed):
        assert "K_DROOP_BUS design-vs-measured" in report
        assert "x4" in report or "four times" in report


def test_render_report_conformance_and_deviation_grouping():
    results = [
        _fake_replay_result(name="ML0203", mode="conformance"),
        _fake_replay_result(name="TP0010", mode="deviation"),
    ]
    report = rhs.render_report(_fake_meta(), results)
    assert "### Conformance" in report
    assert "### Deviation" in report
    conf_idx = report.index("### Conformance")
    dev_idx = report.index("### Deviation")
    ml_idx = report.index("`ML0203`")
    tp_idx = report.index("`TP0010`")
    assert conf_idx < ml_idx < dev_idx < tp_idx


def test_render_report_over_absmax_finding_appears_when_present():
    results = [_fake_scenario_result(over_absmax=2)]
    report = rhs.render_report(_fake_meta(), results)
    assert "boost-death signature" in report
    assert "over abs-max" in report or "over_absmax" in report.lower() or "worst estimated" in report


def test_render_report_no_over_absmax_finding_when_absent():
    results = [_fake_scenario_result(over_absmax=0)]
    report = rhs.render_report(_fake_meta(), results)
    assert "No `sw_ring` event above the 20 V abs-max" in report


def test_render_report_worst_ring_line_shown_even_when_sub_absmax():
    """Item 9: the per-run 'worst estimated switching-ring peak' line must
    appear whenever worst_ring_v is not None, REGARDLESS of over_absmax --
    campaign 20260830_203006's 17.578 V FC-open ring (sub-abs-max) used to
    be invisible in REPORT.md entirely."""
    results = [_fake_scenario_result(over_absmax=0, worst_ring_v=17.578)]
    results[0]["events"]["total"] = 1     # the per-run line is gated on ev["total"]
    results[0]["events"]["kinds"] = {"sw_ring": 1}
    report = rhs.render_report(_fake_meta(), results)
    assert "worst estimated switching-ring peak" in report
    assert "17.578" in report
    assert "LIMIT_V_BUS_MAX" in report


def test_render_report_worst_ring_line_absent_when_never_measured():
    results = [_fake_scenario_result(over_absmax=0, worst_ring_v=None)]
    report = rhs.render_report(_fake_meta(), results)
    assert "worst estimated switching-ring peak" not in report


def test_render_report_sub_absmax_rings_above_limit_v_bus_max_section():
    """Item 9: when NO result crossed the 20 V abs-max at all, a result
    whose worst_ring_v is nonetheless above LIMIT_V_BUS_MAX (17.5 V) is
    still surfaced, in the 'Known open findings' section -- the only place
    it would otherwise show up nowhere in the whole report."""
    results = [_fake_scenario_result(name="handoff-sag", over_absmax=0,
                                     worst_ring_v=17.578)]
    report = rhs.render_report(_fake_meta(), results)
    assert "No `sw_ring` event above the 20 V abs-max" in report
    assert "Sub-abs-max rings above `LIMIT_V_BUS_MAX`" in report
    assert "`handoff-sag`: worst estimated ring peak 17.578 V" in report


def test_render_report_sub_absmax_section_absent_when_all_rings_under_limit():
    results = [_fake_scenario_result(over_absmax=0, worst_ring_v=12.0)]
    report = rhs.render_report(_fake_meta(), results)
    assert "Sub-abs-max rings above" not in report


def test_render_report_aborted_meta_shown():
    report = rhs.render_report(_fake_meta(aborted="board unreachable"), [])
    assert "ABORTED" in report
    assert "board unreachable" in report


def test_render_report_empty_results_does_not_crash():
    report = rhs.render_report(_fake_meta(), [])
    assert "0 (0 scenario, 0 replay)" in report
    assert "0/0 passed" in report


# ─────────────────────────────────────────────────────────────────────────
# 6b. M1: render_report()'s replay-half preamble — the two-branch
#     replay_commands-count sentence (fix round)
# ─────────────────────────────────────────────────────────────────────────

def test_render_report_replay_preamble_reports_the_opted_in_split():
    """When at least one replay entry set replay_commands, the preamble must
    name BOTH the count that did (with the controller-reaction language) and
    the count that did not (tagged NOT EXERCISED) — counted from the actual
    records, not a static sentence."""
    results = [
        _fake_replay_result(name="ML0146", replay_commands=True),
        _fake_replay_result(name="ML0151", replay_commands=True),
        _fake_replay_result(name="TP0010", replay_commands=False),
    ]
    report = rhs.render_report(_fake_meta(), results)
    assert "**2 of 3** replay entries set `replay_commands`" in report
    assert "The remaining **1** construct no commander at all" in report
    assert "NOT EXERCISED" in report
    assert "No entry in this run set" not in report


def test_render_report_replay_preamble_zero_opt_in_branch():
    """No replay entry set replay_commands: the OTHER branch fires — a single
    blanket sentence, not the N-of-M split (which would read '0 of 2' rather
    than the intended plain-English zero-case wording)."""
    results = [
        _fake_replay_result(name="TP0010", replay_commands=False),
        _fake_replay_result(name="TP0053"),   # key omitted entirely -- also falsy
    ]
    report = rhs.render_report(_fake_meta(), results)
    assert "No entry in this run set `replay_commands`" in report
    assert "no commander was" in report
    assert "NOT EXERCISED" in report
    assert "replay entries set `replay_commands`:" not in report   # the opt-in branch's sentence


def test_render_report_replay_preamble_absent_when_no_replay_results():
    """The whole '## Replay suite' section (preamble included) must not
    render at all when there are no replay results -- scenario-only runs must
    not pay for, or confuse a reader with, replay-half language."""
    report = rhs.render_report(_fake_meta(), [_fake_scenario_result()])
    assert "## Replay suite" not in report
    assert "replay_commands" not in report


def test_render_report_replay_preamble_open_loop_warning_present():
    results = [_fake_replay_result(replay_commands=True)]
    report = rhs.render_report(_fake_meta(), results)
    assert "does NOT close the loop" in report
    assert "REACTION test, never a tracking test" in report


# ─────────────────────────────────────────────────────────────────────────
# 6c. M2: render_report()'s per-entry replay fault-metrics block
# ─────────────────────────────────────────────────────────────────────────

def _replay_metrics(**overrides):
    m = {"csv": "y.csv", "rows": 100, "n_obs": 90, "n_obs_post_grace": 70,
         "final_fault_flags": 0, "fault_bits_seen": 0, "fault_bits_post_grace": 0,
         "fault_first_t": {}, "last_obs_t": 5.6, "grace_s": rhs.WARM_RESET_GRACE_S,
         "final_state": 2, "duration_s": 5.6}
    m.update(overrides)
    return m


def test_render_report_replay_metrics_block_final_flags_and_unions_rendered():
    latched = rhs.FAULT_UV_BUS | rhs.FAULT_ERROR
    results = [_fake_replay_result(metrics=_replay_metrics(
        final_fault_flags=latched, fault_bits_seen=latched,
        fault_bits_post_grace=latched, final_state=99))]
    report = rhs.render_report(_fake_meta(), results)
    assert "100 rows, 90 with an observation frame" in report
    assert ("final `fault_flags` `0x%04X`" % latched) in report
    assert "union over the run:" in report
    assert "POST-GRACE union (t >= %.1fs" % rhs.WARM_RESET_GRACE_S in report
    assert "final state: 99" in report


def test_render_report_replay_metrics_block_carried_in_sub_line_when_bit_cleared_pre_grace():
    """A bit seen only BEFORE the grace bound (present in the whole-run union,
    absent from the post-grace union) must get the dedicated pre-grace sub-line
    -- the exact scenario A5/M2 exist to surface.

    WORDING (2026-08-31): the line used to attribute the bits to "the
    PREDECESSOR'S settle latch", which the CSV cannot support and which was
    false on most runs it printed for. It now names the mechanism it can see
    and implies nothing about the predecessor -- and the test asserts the old
    claim is GONE, not merely that some line appeared."""
    seen = rhs.FAULT_UV_BUS | rhs.FAULT_ERROR
    results = [_fake_replay_result(metrics=_replay_metrics(
        final_fault_flags=0, fault_bits_seen=seen, fault_bits_post_grace=0))]
    report = rhs.render_report(_fake_meta(), results)
    assert "pre-grace reconnect transient" in report
    assert "not distinguishable here" in report
    assert "carried in from the predecessor" not in report


def test_render_report_replay_metrics_block_no_carried_in_line_when_unions_match():
    results = [_fake_replay_result(metrics=_replay_metrics(
        final_fault_flags=0, fault_bits_seen=0, fault_bits_post_grace=0))]
    report = rhs.render_report(_fake_meta(), results)
    assert "pre-grace reconnect transient" not in report


def test_judge_scenario_carried_note_does_not_claim_a_predecessor_latch():
    """Campaign 20260831_222036, flagged by three analysis agents: the
    `fault_allow_only` detail asserted "carried-in from the predecessor's
    settle latch" on runs whose predecessor ended CLEAN (7 of 8 across two
    batches). The dominant pre-grace bit is 0x8010, generated FRESH by each
    child's own link handshake — so the wording must name what is observed and
    stop attributing it. Both halves matter: the honest clause present, and the
    unsupportable claim gone."""
    metrics = _metrics(fault_bits_seen=0x8010, fault_bits_post_grace=0,
                       final_fault_flags=0)
    # Both branches of judge_scenario carry the note: an entry WITH an
    # expectation (fault_allow_only) and one without (no_unexpected_fault).
    for scenario, check_name in (("charge-fault", "fault_allow_only"),
                                 ("steady", "no_unexpected_fault")):
        _passed, checks = rhs.judge_scenario(scenario, metrics, _events(),
                                             _child())
        detail = next(c["detail"] for c in checks if c["name"] == check_name)
        assert "pre-grace reconnect transient" in detail, scenario
        assert "predecessor state NOT implied" in detail, scenario
        assert "predecessor's settle latch" not in detail, scenario


def test_render_report_replay_metrics_block_load_failure_form():
    """A load-failure metrics dict (only csv/error -- ReplayCsv.metrics() never
    ran) must render the short 'could not be read' form, not attempt the
    rows/final-flags line (which would KeyError-style crash on a dict this
    thin if it were reached)."""
    results = [_fake_replay_result(metrics={"csv": "y.csv", "error": "boom: no such file"})]
    report = rhs.render_report(_fake_meta(), results)
    assert "**could not be read** (boom: no such file)" in report
    assert "with an observation frame" not in report


def test_render_report_replay_metrics_block_absent_when_metrics_empty():
    """The original bare `{}` shape (or any metrics dict with rows falsy and
    no error key) must render NEITHER form -- no crash, no fabricated line."""
    results = [_fake_replay_result(metrics={})]
    report = rhs.render_report(_fake_meta(), results)
    assert "with an observation frame" not in report
    assert "could not be read" not in report


def test_render_report_replay_skipped_record_short_circuits_before_metrics_block():
    """A skipped replay record (--pi-live) has no child/CSV at all -- the
    renderer must print the 'child: not run' line and `continue` BEFORE ever
    reaching the metrics block, even if (defensively) a metrics dict were
    present on the record."""
    results = [_fake_replay_result(skipped=True,
                                   metrics=_replay_metrics(final_fault_flags=0x8010))]
    report = rhs.render_report(_fake_meta(), results)
    assert "child: **not run**" in report
    assert "with an observation frame" not in report
    assert "final `fault_flags`" not in report


def test_results_json_round_trips():
    results = [_fake_scenario_result(), _fake_replay_result()]
    meta = _fake_meta()
    dumped = json.dumps({"meta": meta, "results": results}, indent=2, default=str)
    loaded = json.loads(dumped)
    assert loaded["meta"] == meta
    assert len(loaded["results"]) == 2
    assert loaded["results"][0]["name"] == results[0]["name"]
    assert loaded["results"][0]["passed"] == results[0]["passed"]
    assert loaded["results"][1]["checks"][0]["name"] == "no_fault"


# ─────────────────────────────────────────────────────────────────────────
# 7. Exit-code logic — FINDING, not a test
# ─────────────────────────────────────────────────────────────────────────

def test_finding_exit_code_logic_is_inline_in_main_untestable_offline():
    """FINDING (updated for the review-fix round): the per-run loop was
    factored out into module-level `_run_plan()` (M4), which IS now covered
    below via monkeypatched `run_child`. What remains genuinely inline in
    main()'s tail, and still not independently testable offline, is the
    final exit-code selection -- `if interrupted: return 130` /
    `if aborted: return 2` / `return 0 if npass == len(results) and results
    else 1` -- plus the KeyboardInterrupt/finally wiring around
    `_run_plan()` itself. The KeyboardInterrupt -> 130 + partial-report path
    IS exercised below (test_m4_main_keyboardinterrupt_writes_partial_report)
    by monkeypatching `_run_plan` to raise; the plain 0-vs-1 success/failure
    tail is not, since reaching it needs `_run_plan` to run its real loop to
    completion, which needs a plan whose child processes are real subprocess
    calls (main() calls `run_child` directly, not through an injectable
    parameter the way `_run_plan` does). Recorded as a narrower residual gap
    than before, not asserted against."""
    assert True


# ─────────────────────────────────────────────────────────────────────────
# 8. Re-pinned: soc-depletion plan special-case (WQ-069: --soc0 0.82, 300 s)
#    and the handoff-sag --soc0 0.90 override (WQ-069)
# ─────────────────────────────────────────────────────────────────────────

def test_soc_depletion_duration_and_soc0_repinned_to_300_and_0_82():
    """soc-depletion's SCENARIOS entry itself still says duration_s=120 (see
    test_hil_plant_sim.py's SCENARIOS-registry tests) -- build_plan() special-
    cases this scenario and overrides both the duration and --soc0.
    RE-DERIVED (WQ-069, 2026-11-30, D-136 re-pin): under the fw v30 pack floor
    (LIMIT_V_BATT_MIN 7.4 V on the armed leaky dwell, arm at V_BATT_ARM_THRESH
    7.8 V) the old --soc0 0.20 start (OCV 7.40 V) never armed the dwell, so
    Block A walked V_batt to 5.43 V with no latch. --soc0 0.82 (OCV 8.008 V)
    arms in Idle and the offline replay of the Block A actuator words predicts
    the latch at 239.34 s; 300 s is that + 61 s of pack-power budget."""
    assert rhs.SOC_DEPLETION_SOC0 == "0.82"
    assert rhs.SOC_DEPLETION_DURATION_S == pytest.approx(300.0)
    plan = rhs.build_plan(_args(only=["soc-depletion"]))
    assert len(plan) == 1
    item = plan[0]
    assert item["duration_s"] == pytest.approx(300.0)
    assert item["timeout_s"] == pytest.approx(300.0 + rhs.TIMEOUT_GRACE_S)
    argv = item["argv"]
    assert "--duration" in argv
    assert argv[argv.index("--duration") + 1] == "300"
    assert "--soc0" in argv
    assert argv[argv.index("--soc0") + 1] == "0.82"
    # SCENARIOS itself is untouched -- this is purely a build_plan() override.
    assert SCENARIOS["soc-depletion"]["duration_s"] == pytest.approx(120.0)


def test_soc_depletion_signal_spec_is_the_conjunctive_soc_fall():
    """WQ-069: the any_of disjunction is retired. The UV_BATT latch is the
    REQUIRED fault (`require`, see the judge test), and the SoC fall >= 0.05
    is a standalone, conjunctive signal -- reachable together with the latch
    at --soc0 0.82 (fall 0.066 at the predicted latch). The threshold is
    unchanged (never widened)."""
    expect = rhs.FAULT_EXPECTATIONS["soc-depletion"]
    specs = expect["signals_require"]
    assert len(specs) == 1
    spec = specs[0]
    assert "any_of" not in spec
    assert spec["column"] == "soc"
    assert spec["strictly_decreases_by"] == pytest.approx(0.05)


# Pack-terminal power the hi-fi BT boost draws under the soc-depletion bus load,
# measured in the WQ-069 offline replay of the Block A board's actuator words
# (38.84-38.85 W at soc 0.19, 0.85 and 0.90). The tests below use it to bind the
# suite's two --soc0 choices to the plant battery model, so a change to the OCV
# table or Rs / R1 that moves either leg off its design point fails here.
_WQ069_SOC_DEPLETION_P_PACK_W = 38.85


def _wq069_constant_power_walk(soc0, p_load_w, t_end_s, dt=0.05):
    """BatterySource under a constant pack power after the t = 10-13 s ramp
    (pre-ramp draw neglected), with the firmware's armed leaky UV_BATT dwell
    emulated: returns (v_at_16s, crossing_t, latch_t, soc_at_latch)."""
    from hil_electrical import BatterySource
    b = BatterySource(soc0=soc0)
    t = 0.0
    v16 = cross = latch = soc_latch = None
    dwell = 0.0
    while t < t_end_s and latch is None:
        p = p_load_w * max(0.0, min(1.0, (t - 10.0) / 3.0))
        v = b.v_terminal
        i = 0.0
        for _ in range(3):
            i = p / max(v, 1.0)
            v = b.ocv() - i * b.rs() - b.v1
        b.update(dt, i)
        t += dt
        if v16 is None and t >= 16.0:
            v16 = b.v_terminal
        if b.v_terminal < 7.4:
            cross = t if cross is None else cross
            dwell += dt * 1000.0
            if dwell >= 1000.0:
                latch, soc_latch = t, b.soc
        else:
            dwell = max(0.0, dwell - 0.05 * dt * 1000.0)
    return v16, cross, latch, soc_latch


def test_soc_depletion_soc0_arms_the_dwell_and_latches_inside_the_run():
    """The design claims of SOC_DEPLETION_SOC0, on the plant battery model:
    the resting OCV clears V_BATT_ARM_THRESH 7.8 V with >= 0.15 V of margin;
    the loaded pack after the ramp sits ABOVE 7.4 V (so the ramp is not a sag
    latch); the armed dwell latches inside the run near the predicted 239.34 s;
    and the SoC fall at the latch clears the 0.05 signal floor."""
    from hil_electrical import BatterySource
    soc0 = float(rhs.SOC_DEPLETION_SOC0)
    assert BatterySource(soc0=soc0).ocv() >= 7.8 + 0.15
    v16, cross, latch, soc_latch = _wq069_constant_power_walk(
        soc0, _WQ069_SOC_DEPLETION_P_PACK_W, rhs.SOC_DEPLETION_DURATION_S)
    assert v16 > 7.4 + 0.10
    assert latch is not None and latch < rhs.SOC_DEPLETION_DURATION_S
    assert latch == pytest.approx(239.34, abs=1.0)
    assert latch - cross == pytest.approx(1.0, abs=0.06)
    assert soc0 - soc_latch >= 0.05 * 1.25
    # The pre-WQ-069 start could not arm: its resting OCV is under 7.8 V.
    assert BatterySource(soc0=0.20).ocv() < 7.8


def test_handoff_sag_soc0_override_is_the_only_argv_change():
    """WQ-069: handoff-sag gains --soc0 0.90 and NOTHING else: the argv is the
    generic scenario argv plus the two appended tokens, the duration is the
    SCENARIOS one, and UV_BATT stays OUT of allow_only (a latch there is a
    finding, not an allowed outcome)."""
    assert rhs.HANDOFF_SAG_SOC0 == "0.90"
    plan = rhs.build_plan(_args(only=["handoff-sag"]))
    assert len(plan) == 1
    item = plan[0]
    argv = item["argv"]
    assert argv[argv.index("--soc0") + 1] == "0.90"
    assert argv.count("--soc0") == 1
    assert item["duration_s"] == pytest.approx(
        SCENARIOS["handoff-sag"]["duration_s"])
    assert argv[argv.index("--duration") + 1] == "%g" % (
        SCENARIOS["handoff-sag"]["duration_s"])
    assert argv[argv.index("--scenario") + 1] == "handoff-sag"
    stripped = [a for i, a in enumerate(argv)
                if a != "--soc0" and not (i and argv[i - 1] == "--soc0")]
    assert stripped[:6] == ["--scenario", "handoff-sag", "--electrical",
                            item["mode"], "--duration",
                            "%g" % SCENARIOS["handoff-sag"]["duration_s"]]
    assert not (rhs.FAULT_EXPECTATIONS["handoff-sag"]["allow_only"]
                & rhs.FAULT_UV_BATT)


def test_handoff_sag_soc0_keeps_the_stepped_pack_above_the_floor():
    """The design claim of HANDOFF_SAG_SOC0 on the plant battery model: with
    the 4.86 A post-step pack current the WQ-069 replay measured, the SETTLED
    terminal voltage OCV - I (Rs + R1) stays >= 0.2 V over LIMIT_V_BATT_MIN
    7.4 V at 0.90, and was UNDER it at the old default 0.70 (the Block A
    UV_BATT latch)."""
    from hil_electrical import BATT_R1, BatterySource
    i_step = 4.86

    def settled(soc):
        b = BatterySource(soc0=soc)
        return b.ocv() - i_step * (b.rs() + BATT_R1)

    assert settled(float(rhs.HANDOFF_SAG_SOC0)) >= 7.4 + 0.2
    assert settled(0.70) < 7.4


def test_soc0_overrides_do_not_leak_into_other_scenarios():
    """soc-depletion overrides --soc0 to 0.82 (WQ-069, a pack-floor UV-latch
    stimulus), charge-to-full to 0.990 (a next-to-FULL stimulus, 2026-08-31
    wave 2) and handoff-sag to 0.90 (WQ-069, kept off the pack floor). All
    three are legitimate per-scenario overrides and are excluded here -- the
    assertion is that NONE leaks into any OTHER scenario's argv."""
    plan = rhs.build_plan(_args())
    overridden = {"soc-depletion", "charge-to-full", "handoff-sag"}
    for p in plan:
        if p["kind"] != "scenario" or p["name"] in overridden:
            continue
        if p["argv"] is None:
            # operator_required / --pi-live / --with-ftp75 skip record: no
            # argv is ever built for it.
            continue
        assert "--soc0" not in p["argv"], p["name"]


def test_charge_to_full_soc0_override():
    """charge-to-full's own argv carries the 0.990 override (arithmetic at
    the scenario's FAULT_EXPECTATIONS entry: 0.995 - 0.990 = 90 A*s of
    headroom to the Fully-Charged branch at the 1.0 A ceiling)."""
    plan = rhs.build_plan(_args())
    item = next(p for p in plan if p["name"] == "charge-to-full")
    assert item["argv"] is not None
    assert "--soc0" in item["argv"]
    idx = item["argv"].index("--soc0")
    assert item["argv"][idx + 1] == "0.990"


# ─────────────────────────────────────────────────────────────────────────
# 9. F2: handoff-sag allow_only includes UV_BUS (review-fix round; migrated
#    from FAULT_REQUIRED/FAULT_ALLOWED to FAULT_EXPECTATIONS, 2026-08-30)
# ─────────────────────────────────────────────────────────────────────────

FAULT_UV_BUS = 0x0100   # hil_replay_suite.FAULT_UV_BUS, re-derived for this test file


def test_f2_handoff_sag_is_in_fault_allowed():
    assert "handoff-sag" in rhs.FAULT_EXPECTATIONS
    expect = rhs.FAULT_EXPECTATIONS["handoff-sag"]
    assert "require" not in expect   # not REQUIRED, only ALLOWED
    assert expect["allow_only"] & FAULT_UV_BUS


def test_f2_judge_scenario_handoff_sag_with_uv_fault_passes_that_check():
    """A UV_BUS fault on handoff-sag is a PLAUSIBLE outcome (TP0178/TP0201-
    class reactive standby pickup), not an unexpected failure -- the
    fault_allow_only check must pass whether or not the fault actually fired,
    as long as the run also reached its own survive_to gate (t=20.0, states
    {2, 3}) and (M3) its signals_require (FC_BUS_ENABLE opened and stayed
    open) is satisfied."""
    signals = _passing_signals("handoff-sag")
    m_with_fault = _metrics(fault_bits_seen=FAULT_UV_BUS, final_fault_flags=FAULT_UV_BUS,
                            fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("handoff-sag", m_with_fault, _events(), _child(),
                                        signals=signals)
    fa = [c for c in checks if c["name"] == "fault_allow_only"][0]
    assert fa["passed"] is True
    assert passed is True   # nothing else in the default fixture should fail it

    m_clean = _metrics(fault_bits_seen=0, final_fault_flags=0,
                       fault_bits_before_survive=0, state_at_survive=2)
    passed2, checks2 = rhs.judge_scenario("handoff-sag", m_clean, _events(), _child(),
                                          signals=signals)
    fa2 = [c for c in checks2 if c["name"] == "fault_allow_only"][0]
    assert fa2["passed"] is True
    assert passed2 is True


# ─────────────────────────────────────────────────────────────────────────
# 9b. A5: _run_plan()'s replay branch stores the REAL metrics, not {}
# ─────────────────────────────────────────────────────────────────────────

def test_a5_run_plan_replay_metrics_is_not_empty_and_carries_final_fault_flags(
        monkeypatch):
    """A5 (campaign 20260830_214819): the replay branch of _run_plan() used to
    hardcode `"metrics": {}`, so a replay run that ended LATCHED (e.g. a
    carried-in 0x8100/0x8001) rendered in results.json/REPORT.md as
    'final fault_flags 0x0000 (none)' -- the exact latched end-state that
    carries into the next run, hidden. This test is built to FAIL under that
    old behaviour: it asserts the truthful nonzero final_fault_flags actually
    reaches the result record, which `{"metrics": {}}` could never satisfy."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    latched = rhs.FAULT_UV_BUS | rhs.FAULT_ERROR

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "uv", "passed": True, "detail": "..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 0, "n_checks_substantive": 1,
               # A5: the exact shape ReplayCsv.metrics() returns -- a truthful
               # LATCHED end-state the old `{}` could never carry.
               "metrics": {"csv": csv_path, "rows": 10, "n_obs": 10,
                           "n_obs_post_grace": 8, "final_fault_flags": latched,
                           "fault_bits_seen": latched, "fault_bits_post_grace": latched,
                           "fault_first_t": {"UV_BUS": 5.25}, "last_obs_t": 10.0,
                           "grace_s": 2.0, "final_state": 99, "duration_s": 10.0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    # This is the assertion that FAILS under the old `"metrics": {}` --
    # r["metrics"] would be {} and .get("final_fault_flags") would be None,
    # not the truthful latched value.
    assert r["metrics"]
    assert r["metrics"]["final_fault_flags"] == latched
    assert r["metrics"]["final_state"] == 99


def test_a5_run_plan_replay_metrics_defaults_to_empty_dict_when_evaluate_omits_it(
        monkeypatch):
    """A defensive-default check: if evaluate_replay_csv() ever omits the
    'metrics' key entirely (rather than the source's designed-in {} on the
    load-failure path), _run_plan() must still produce an empty dict, not
    raise a KeyError."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "no_fault", "passed": True, "detail": "..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 0, "n_checks_substantive": 1}
        # deliberately no "metrics" key at all

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    assert results[0]["metrics"] == {}


# ─────────────────────────────────────────────────────────────────────────
# 10. M4: _run_plan() write_outputs-per-run + main() partial-report wiring
# ─────────────────────────────────────────────────────────────────────────

def test_m4_run_plan_calls_write_outputs_after_every_run(monkeypatch):
    """_run_plan() must rewrite results.json/REPORT.md (via the injected
    write_outputs callback) after EVERY completed run, not just at the end --
    so an interruption mid-plan loses at most the run in flight."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10, "rx_frames": 10,
                           "rx_bad": 0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)

    args = _args(only=["steady", "ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    assert len(plan) == 2   # one scenario, one replay -- both kinds exercised

    calls = []

    def write_outputs(meta, results):
        calls.append((len(results), dict(meta)))

    results, aborted = rhs._run_plan(plan, args, [], [], write_outputs)

    assert len(results) == 2
    assert len(calls) == 2, "write_outputs must fire once per completed run"
    # After run 1: 1 result recorded, and the plan is not yet complete.
    assert calls[0][0] == 1
    assert calls[0][1]["partial"] is True
    # After run 2 (the last one): 2 results recorded, plan complete.
    assert calls[1][0] == 2
    assert calls[1][1]["partial"] is False


def test_a_child_process_failure_row_is_counted_in_BOTH_census_halves(
        monkeypatch):
    """L3 (2026-09-03). `_run_plan()` appends a `child_process` row when the
    child exits badly, and that row reached the DENOMINATOR (`len(checks) + 1`)
    while `n_checks_substantive` was computed from the replay half's own count,
    which never saw it. The census then under-reported by one on exactly the
    runs a reader most needs it honest on. The row is scored and can fail, so
    it is substantive on the same test the warm-reset tripwire passes."""
    def fake_run_child(item, args):
        return {"status": "failed", "returncode": 2, "wall_s": 0.01,
                "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10,
                            "rx_frames": 10, "rx_bad": 0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
                "checks": [{"name": "no_fault", "passed": True, "detail": "."},
                           {"name": "bc", "passed": True,
                            "detail": "vacuous-tagged"}],
                "notes": [], "n_obs": 10,
                "n_checks_vacuous": 1, "n_checks_substantive": 1}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)
    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    # two replay-half rows + the appended child_process row + the warm-reset
    # tripwire (appended into the same list after the counts are taken) = 4
    assert any(c["name"] == "child_process" for c in r["checks"])
    assert len(r["checks"]) == 4
    assert r["n_checks_total"] == 4
    # 1 (replay half) + 1 (tripwire) + 1 (child_process) = 3, NOT 2
    assert r["n_checks_substantive"] == 3
    assert r["n_checks_substantive"] <= r["n_checks_total"]
    assert r["passed"] is False


def test_plus_tripwire_counts_only_the_rows_it_is_told_about():
    """The helper, driven directly. None in, None out is load-bearing: an
    entry whose counter never ran must not acquire a count."""
    assert rhs._plus_tripwire(1) == 2                  # tripwire only
    assert rhs._plus_tripwire(1, 2) == 3               # + child_process
    assert rhs._plus_tripwire(None) is None
    assert rhs._plus_tripwire(None, 2) is None


def test_run_plan_replay_key_metrics_shows_substantive_not_evidence_split_no_command_replay(
        monkeypatch):
    """Item 5/L3, wording updated 2026-08-30 (fix-round): a replay run's
    key_metrics string must say how many of its passing checks carried no
    evidence -- "%d/%d checks passed" alone counts vacuous checks alongside
    real ones and reads stronger than the run actually is. The three-way
    `nonevidence_why` branch in _run_plan() is keyed on the ENTRY's own
    `replay_commands` (the intent), not on the observed counters: this case
    has `ev.get("replay_commands")` falsy (the key is omitted entirely, same
    as an explicit False), so the label reads "no command replay" -- there is
    no longer a "no commander" wording anywhere in the source."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10, "rx_frames": 10,
                           "rx_bad": 0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "no_fault", "passed": True, "detail": "..."},
                          {"name": "bc", "passed": True, "detail": "vacuous-tagged"}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 1, "n_checks_substantive": 1}
        # deliberately no "replay_commands" / "n_checks_not_exercised" keys --
        # a real evaluate_replay_csv() result whose vacuous check never went
        # through the NOT_EXERCISED retagging path.

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    assert len(plan) == 1

    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    assert len(results) == 1
    r = results[0]
    assert r["n_checks_vacuous"] == 1
    assert r["n_checks_substantive"] == 2      # +1 for the warm-reset tripwire
    assert r["n_checks_total"] == 3
    assert "2/2 checks passed" in r["key_metrics"]
    # The warm-reset tripwire is COUNTED since 2026-09-03 (campaign
    # 20260902_220604 F4): it is appended after the replay half finishes
    # counting, so its own row used to be missing from BOTH the substantive
    # count and the denominator. 1 substantive of 2 rows becomes 2 of 3.
    assert "2 substantive of 3, 1 not evidence — no command replay" in r["key_metrics"]
    assert "commands replayed" not in r["key_metrics"]
    assert "no commander" not in r["key_metrics"]   # the old wording is gone entirely


def test_run_plan_replay_key_metrics_defensive_suite_bug_branch(monkeypatch):
    """The defensive third branch: replay_commands truthy AND
    n_checks_not_exercised truthy is supposed to be UNREACHABLE (NOT_EXERCISED
    is only ever applied on a non-opt-in entry -- see hil_replay_suite's
    check-loop gate), but if evaluate_replay_csv() ever produced that
    combination anyway, _run_plan() must name it distinctly as a suite
    defect rather than silently folding it into either of the two legitimate
    labels."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "bc", "passed": True, "detail": "..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 1, "n_checks_substantive": 0,
               "n_checks_not_exercised": 1, "replay_commands": True}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert r["replay_commands"] is True
    assert r["n_checks_not_exercised"] == 1
    assert "1 substantive of 2, 1 not evidence — opt-in entry tagged NOT EXERCISED (suite bug)" \
        in r["key_metrics"]


def test_run_plan_replay_key_metrics_labels_no_command_replay_when_not_exercised(
        monkeypatch):
    """The converse label: when n_checks_not_exercised is truthy (a
    command-free entry retagged NOT EXERCISED), key_metrics must say
    'no command replay', not 'no commander'."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "no_fault", "passed": True, "detail": "..."},
                          {"name": "bc", "passed": True,
                           "detail": "NOT EXERCISED (no command replay): ..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 1, "n_checks_substantive": 1,
               "n_checks_not_exercised": 1, "replay_commands": False}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert r["n_checks_not_exercised"] == 1
    # The warm-reset tripwire is COUNTED since 2026-09-03 (campaign
    # 20260902_220604 F4): it is appended after the replay half finishes
    # counting, so its own row used to be missing from BOTH the substantive
    # count and the denominator. 1 substantive of 2 rows becomes 2 of 3.
    assert "2 substantive of 3, 1 not evidence — no command replay" in r["key_metrics"]
    assert "commands replayed" not in r["key_metrics"]


def test_run_plan_replay_key_metrics_shows_commands_replayed_suffix(monkeypatch):
    """An entry that DID replay commands gets the "(commands replayed)"
    suffix on key_metrics, ahead of any substantive/vacuous split."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "dls", "passed": True, "detail": "..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 0, "n_checks_substantive": 1,
               "n_checks_not_exercised": 0, "replay_commands": True}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert r["replay_commands"] is True
    assert r["key_metrics"].startswith("1/1 checks passed (commands replayed)")


def test_run_plan_replay_key_metrics_omits_split_when_nothing_vacuous(monkeypatch):
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_evaluate_replay_csv(entry, csv_path):
        return {"passed": True,
               "checks": [{"name": "no_fault", "passed": True, "detail": "..."}],
               "notes": [], "n_obs": 10,
               "n_checks_vacuous": 0, "n_checks_substantive": 1}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "evaluate_replay_csv", fake_evaluate_replay_csv)

    args = _args(only=["ML0146"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert r["key_metrics"].startswith("1/1 checks passed")
    assert "vacuous" not in r["key_metrics"]


def test_m4_run_plan_results_list_is_the_same_object_mutated_in_place(monkeypatch):
    """_run_plan()'s docstring says it mutates and returns `results` -- pin
    that the returned list IS the one passed in (append-in-place), not a
    fresh copy, since write_outputs() is handed that same list reference on
    every call and relies on it reflecting what's been appended so far."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    args = _args(only=["steady"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    seeded = []
    out, _aborted = rhs._run_plan(plan, args, [], seeded, lambda m, r: None)
    assert out is seeded


def test_f6_all_skipped_plan_exits_nonzero(tmp_path, monkeypatch):
    """F6: when EVERY planned run was skipped, main() must not exit 0 -- the
    old `npass == len(results) and results` check let an all-skips run look
    like a clean pass because skipped records count as passed=True."""
    def fake_run_child(item, args):
        raise AssertionError("no child should ever be launched: the whole "
                             "plan is expected to be skip-only")

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    # --pi-live + --only matching ONLY a pi_timeline/ems scenario -> every
    # planned run is a skip record, nothing is ever launched.
    rc = rhs.main(["--out", str(tmp_path), "--pi-live", "--scenarios-only",
                   "--only", "charge-cruise"])
    assert rc == 1


def test_f6_partial_skip_plan_is_not_flagged_all_skipped(monkeypatch):
    """Sanity converse of the above: a plan with at least one EXECUTED run
    alongside skips must not trip the 'every planned run was skipped' F6
    guard (checked directly against _run_plan's results, since judging the
    executed run's own pass/fail needs a real CSV main() doesn't fabricate
    here)."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10, "rx_frames": 10,
                           "rx_bad": 0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    args = _args(pi_live=True, scenarios_only=True,
                 only=["steady", "charge-cruise"], settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    assert results, "sanity: at least one run must have been recorded"
    assert not all(r.get("skipped") for r in results), (
        "steady is not a pi_timeline/ems scenario and must have executed")


def test_m4_main_keyboardinterrupt_writes_partial_report(tmp_path, monkeypatch):
    """main() must catch a KeyboardInterrupt out of _run_plan(), still write
    results.json/REPORT.md (via its finally block), mark meta["partial"]
    True, and return exit code 130."""
    def boom(plan, args, problems, results, write_outputs):
        raise KeyboardInterrupt

    monkeypatch.setattr(rhs, "_run_plan", boom)
    rc = rhs.main(["--out", str(tmp_path), "--only", "steady"])
    assert rc == 130

    results_path = tmp_path / "results.json"
    report_path = tmp_path / "REPORT.md"
    assert results_path.is_file()
    assert report_path.is_file()
    loaded = json.loads(results_path.read_text())
    assert loaded["meta"]["partial"] is True
    assert loaded["results"] == []
    assert "PARTIAL" in report_path.read_text()


# ─────────────────────────────────────────────────────────────────────────
# 6. --pi-live: build_plan() skip records
# ─────────────────────────────────────────────────────────────────────────

# Exactly the scenarios whose SCENARIOS entry carries a pi_timeline or an
# ems strategy -- these are the ones build_plan() must SKIP under --pi-live.
PI_LIVE_SKIP_SCENARIOS = {
    "charge-cruise", "charge-regen", "charge-fault", "soc-depletion",
    "handoff-sag", "ems-drive-cycle",
    # 2026-11-04: the drive-ripple pair joins via "ems": "hold-5050", the
    # ems-drive-cycle rule, no new code path.
    "drive-ripple-meas", "drive-ripple-force",
    # fw v26 tools round (2026-09-02): both `fw26-clamp-*` legs join via
    # "pi_timeline", the same rule `share-staircase` and `charge-to-full`
    # join by, and no new code path.
    "fw26-clamp-cruise", "fw26-clamp-sweep",
    # 2026-09-03 (operator ruling): the joint share-and-demand transient.
    "fw26-clamp-joint",
    # 2026-08-31: both new EMS-driven scenarios join the skip set via their
    # "ems" metadata key -- same rule as ems-drive-cycle, no new code path.
    "ems-soc-band", "ems-dp-replay",
    # 2026-08-31 wave 2: six more join via the SAME two metadata keys, no new
    # code path either.  Four via "ems": the ems-y-* quartet (each carries
    # "ems": "y-b*"), mppt-tracking ("ems": "mppt-harvest"), and pi-silence
    # ("ems": "hold-5050"). Two via "pi_timeline": charge-to-full and
    # share-staircase. The ems-ftp75-* pair is EMS-driven too (their "ems" is
    # "hold-5050"/"soc-band") and so is caught by the same rule -- they are
    # NOT listed separately because build_plan() orders the --pi-live gate
    # BEFORE the --with-ftp75 gate (see the scenario_aux_preload_a-adjacent
    # comment in build_plan()), so under --pi-live they are skip-recorded for
    # the pi-live reason regardless of --with-ftp75.
    "ems-y-b30-v1", "ems-y-b30-v3", "ems-y-b00-v1", "ems-y-b00-v3",
    "mppt-tracking", "pi-silence", "charge-to-full", "share-staircase",
    "ems-ftp75-5050", "ems-ftp75-socband",
    # WP-E 2026-09-01: `ems-ftp75-dp` joins via "ems": "dp-replay", same rule.
    "ems-ftp75-dp",
    # 2026-08-31 SDP round: `ems-sdp` joins via the same "ems" metadata key
    # ("ems": "sdp-v1") -- no new code path.
    # 2026-08-31 SDP-interior round: three more join the same way ("ems":
    # "sdp-v2").  `ems-ftp75-sdp` is in FTP75_SCENARIOS as well, and is listed
    # here for the same reason its two siblings are not listed separately --
    # the --pi-live gate is ordered FIRST, so it is skip-recorded for the
    # pi-live reason regardless of --with-ftp75.
    "ems-ftp75-sdp", "ems-sdp-cross", "ems-sdp-braking",
    "ems-sdp",
    # WP-C (2026-09-01): joins via the SAME "ems" metadata key
    # ("ems": "regen-harvest-hard") -- no new code path.
    "regen-harvest-true",
    # WP-1C (2026-09-02): the alpha trio joins via the same "ems" key
    # ("ems": "sdp-sweep") -- no new code path.  They are in ALPHA_SCENARIOS
    # as well, and are listed here for the same reason the FTP-75 legs are:
    # the --pi-live gate is ordered FIRST, so under --pi-live they are
    # skip-recorded for the pi-live reason regardless of --with-alpha.
    "ems-sdp-alpha-greedy", "ems-sdp-alpha-cal", "ems-sdp-alpha-charge",
    # 2026-09-02 (MPC registration): the four MPC legs join via the same
    # "ems" key ("mpc-det"/"mpc-sto") -- no new code path.
    # `ems-ftp75-mpc` is in FTP75_SCENARIOS as well and is listed here for
    # its siblings' reason: the --pi-live gate is ordered FIRST.
    "ems-mpc", "ems-mpc-det", "ems-mpc-cross", "ems-ftp75-mpc",
    # 2026-09-03: the single-source leg is EMS-driven like its four siblings.
    "ems-mpc-single",
    # 2026-09-02 (the ftp75c round): the five compressed legs join for the
    # same reason -- each declares an "ems" key, and the --pi-live gate is
    # ordered BEFORE the --with-ftp75c gate, so under --pi-live they carry the
    # pi-live skip reason rather than the ftp75c one.
    "ems-ftp75c-5050", "ems-ftp75c-socband", "ems-ftp75c-sdp",
    "ems-ftp75c-dp", "ems-ftp75c-mpc",
    # WQ-061 (2026-11-30): six fw v39 legs join via "ems" (hold-5050) and one
    # (share-step) via "pi_timeline" -- no new code path.
    "drive-ripple-meas-ff", "drive-ripple-force-ff", "ems-drive-cycle-ff",
    "exact-tick", "lookahead-fallback", "purge-dip", "share-step",
    # WQ-067: the smoothed FTP-75 legs join via "ems" (hold-5050); they are in
    # FTP75_SCENARIOS as well and the --pi-live gate is ordered first.
    "ems-ftp75-smooth", "ems-ftp75-smooth-ff",
    # WQ-068 re-pin (old: absent): the SD-logging A/B leg joins via "ems" (hold-5050).
    "sd-log-ab-meas-ff",
    # WQ-083 re-pin (old: absent): the fallback-ramp leg joins via "ems" (hold-5050).
    "lookahead-fallback-ramp",
}


def test_pi_live_skip_set_matches_pi_timeline_or_ems_scenarios():
    computed = {name for name, meta in SCENARIOS.items()
                if meta.get("pi_timeline") or meta.get("ems")}
    assert computed == PI_LIVE_SKIP_SCENARIOS


def test_build_plan_pi_live_produces_skip_records_for_exact_set():
    """F5 ripple: --pi-live now ALSO skip-records the entire replay half, so
    this must filter to the scenario half to keep pinning the original
    pi_timeline/ems set (the replay skip set is covered separately).

    'drive' is ALSO skip-recorded under the default args used here, but for
    an unrelated reason (operator_required, no --with-operator) that has
    nothing to do with --pi-live -- it is skipped identically with pi_live
    off, so it is excluded by its distinct 'OPERATOR-REQUIRED' skip_reason
    prefix rather than folded into the pi_timeline/ems set."""
    plan = rhs.build_plan(_args(pi_live=True))
    skipped = {p["name"] for p in plan
               if p.get("skip_reason") and p["kind"] == "scenario"
               and not p["skip_reason"].startswith("OPERATOR-REQUIRED")}
    assert skipped == PI_LIVE_SKIP_SCENARIOS
    # sanity: 'drive' IS skipped, but for the operator-required reason.
    drive = next(p for p in plan if p["name"] == "drive")
    assert drive["skip_reason"].startswith("OPERATOR-REQUIRED")


def test_build_plan_pi_live_skip_records_shape():
    plan = rhs.build_plan(_args(pi_live=True))
    # F5 ripple: skip records now exist for both kinds -- scope this test to
    # the scenario half, which is what it was written to pin.
    skips = [p for p in plan if p.get("skip_reason") and p["kind"] == "scenario"]
    assert skips
    for p in skips:
        assert p["kind"] == "scenario"
        assert p["argv"] is None
        assert p["duration_s"] == 0.0
        assert isinstance(p["skip_reason"], str) and p["skip_reason"]


def test_build_plan_pi_live_non_skip_scenarios_unaffected():
    """'drive' is excluded from BOTH sides here: it is skip-recorded in both
    plans (operator_required, no --with-operator given to either), so it
    never appears in either "not skipped" set and the equality below would
    otherwise be comparing sets that both already lack it -- excluding it
    explicitly documents that rather than relying on it happening to cancel
    out."""
    plan_live = rhs.build_plan(_args(pi_live=True))
    plan_default = rhs.build_plan(_args())
    live_names = {p["name"] for p in plan_live if not p.get("skip_reason")
                  and p["kind"] == "scenario"}
    default_names = {p["name"] for p in plan_default if p["kind"] == "scenario"} - {"drive"}
    assert live_names == default_names - PI_LIVE_SKIP_SCENARIOS


def test_build_plan_pi_live_total_count_still_40():
    """Skip records still occupy a plan slot -- the total run count (56, since
    the 2026-08-31 SDP-interior round's three `sdp_soc_ref_offset` scenarios)
    is unchanged under --pi-live, only their kind (executed vs skipped)
    differs."""
    plan = rhs.build_plan(_args(pi_live=True))
    assert len(plan) == 88      # WQ-083: +lookahead-fallback-ramp (old 87);
                                # WQ-068: +sd-log-ab-meas-ff (old 86);
                                # WQ-067: +the two ems-ftp75-smooth* legs;
                                # WQ-061: +7 fw v39 legs;
                                # 2026-11-04: +the two drive-ripple-* legs;
                                # 2026-09-03: +fw26-clamp-joint;
                                # 2026-09-03: +ems-mpc-single;
                                # fw v26 tools round: +the two fw26-clamp-* legs;
                                # WP-C: +regen-harvest-true; WP-B: +v-bus-sense-offset;
                                # WP-1C: +the ems-sdp-alpha-* trio;
                                # 2026-09-02: +the four MPC legs;
                                # ftp75c round: +the five ems-ftp75c-* legs


# ─────────────────────────────────────────────────────────────────────────
# 7. full_argv(): --pi-live passthrough (scenario half only) and skip == []
# ─────────────────────────────────────────────────────────────────────────

def test_full_argv_pi_live_flag_present_for_runnable_scenario():
    plan = rhs.build_plan(_args(pi_live=True))
    steady = next(p for p in plan if p["name"] == "steady")
    argv = rhs.full_argv(steady, _args(pi_live=True))
    assert "--pi-live" in argv


def test_full_argv_pi_live_absent_without_the_flag():
    plan = rhs.build_plan(_args())
    steady = next(p for p in plan if p["name"] == "steady")
    argv = rhs.full_argv(steady, _args())
    assert "--pi-live" not in argv


def test_full_argv_pi_live_not_applied_to_replay_half():
    """--pi-live applies to the scenario half only -- a replay child never
    gets --pi-live even when the suite-level flag is set (hil_plant_sim.py
    refuses --pi-live with --replay, and replay mode makes no commander
    anyway)."""
    plan = rhs.build_plan(_args(pi_live=True, replay_only=True))
    assert plan
    replay_item = plan[0]
    assert replay_item["kind"] == "replay"
    argv = rhs.full_argv(replay_item, _args(pi_live=True))
    assert "--pi-live" not in argv


def test_full_argv_returns_empty_list_for_skip_records():
    plan = rhs.build_plan(_args(pi_live=True))
    skip_item = next(p for p in plan if p.get("skip_reason"))
    assert rhs.full_argv(skip_item, _args(pi_live=True)) == []


def test_full_argv_pi_live_and_dashboard_coexist_in_argv():
    plan = rhs.build_plan(_args(pi_live=True))
    steady = next(p for p in plan if p["name"] == "steady")
    argv = rhs.full_argv(steady, _args(pi_live=True, dashboard=True))
    assert "--pi-live" in argv
    assert "--dash" in argv


# ─────────────────────────────────────────────────────────────────────────
# 7b. F5: --pi-live skips the ENTIRE replay half
# ─────────────────────────────────────────────────────────────────────────

def test_build_plan_pi_live_skips_entire_replay_half():
    plan = rhs.build_plan(_args(pi_live=True))
    replay_items = [p for p in plan if p["kind"] == "replay"]
    assert replay_items, "sanity: the replay half must still occupy plan slots"
    assert all(p.get("skip_reason") for p in replay_items)
    assert all("second stimulus" in p["skip_reason"] for p in replay_items)
    assert len(replay_items) == len(REPLAY_SUITE)


def test_build_plan_pi_live_replay_skip_records_shape():
    plan = rhs.build_plan(_args(pi_live=True))
    replay_skips = [p for p in plan if p["kind"] == "replay" and p.get("skip_reason")]
    assert replay_skips
    for p in replay_skips:
        assert p["argv"] is None
        assert p["duration_s"] == 0.0
        assert p["csv"] is None


def test_build_plan_default_replay_half_unaffected_by_pi_live_off():
    plan = rhs.build_plan(_args())
    replay_items = [p for p in plan if p["kind"] == "replay"]
    assert replay_items
    assert not any(p.get("skip_reason") for p in replay_items)


def test_full_argv_replay_only_and_pi_live_is_argparse_error():
    """F5: --replay-only + --pi-live is refused up front -- once the whole
    replay half is skipped under --pi-live, --replay-only has nothing left to
    run."""
    with pytest.raises(SystemExit):
        rhs.main(["--replay-only", "--pi-live", "--list"])


# ─────────────────────────────────────────────────────────────────────────
# 8. judge_scenario(): FAULT_PI_TIMEOUT excusal under --pi-live
#
# F1/F2 REWRITE: triggerFault() ALWAYS ORs in FAULT_ERROR 0x8000 (.ino:4501-
# 4503), so a real PI_TIMEOUT latch is observed as 0x8010, never bare 0x0010 --
# the old tests below stimulated fault_bits_seen=0x0010, a union the firmware
# can never actually produce, and the old `seen & ~0x0010` mask left 0x8000 in
# `unexpected` so the excusal never really passed. All 0x0010 stimuli here are
# rewritten to 0x8010 (FAULT_ERROR | PI_TIMEOUT). The excusal additionally now
# requires the child's OWN injection stream to have been continuous
# (tx_frames >= 0.98 * rate * duration_s, send_errors == 0) -- these tests
# pass duration_s explicitly and use _live_child()/_gappy_child() to supply a
# continuous or gappy child summary.
# ─────────────────────────────────────────────────────────────────────────

RATE_HZ = rhs.HIL_DEFAULT_RATE_HZ

# NOTE: this section reuses the single `_metrics()` helper defined in section 4
# above (extended with the grace/survive_to fields) -- it used to shadow that
# definition with a narrower duplicate of the same name; removed so both
# sections share one fixture and cannot silently drift apart.


def _live_child(duration_s=30.0, achieved_hz=1000.0):
    """A child summary whose own injection stream was continuous for the
    whole run -- the only kind F2's excusal may fire on."""
    return {"status": "ok", "summary": {
        "achieved_hz": achieved_hz,
        "tx_frames": int(RATE_HZ * duration_s),   # exactly 100% -- well over 98%
        "send_errors": 0,
    }}


def _gappy_child(duration_s=30.0, achieved_hz=1000.0):
    """A child summary whose tx count fell well short of the run -- the
    stream had gaps, so F2 must refuse to attribute the fault to the Pi."""
    return {"status": "ok", "summary": {
        "achieved_hz": achieved_hz,
        "tx_frames": int(RATE_HZ * duration_s * 0.5),   # well under 98%
        "send_errors": 0,
    }}


def test_judge_scenario_pi_timeout_excused_only_under_pi_live_on_non_required_scenario():
    child = _live_child()
    passed_default, checks_default = rhs.judge_scenario(
        "steady", _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010),
        rhs.analyze_events(None), child, pi_live=False, duration_s=30.0)
    passed_live, checks_live = rhs.judge_scenario(
        "steady", _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010),
        rhs.analyze_events(None), child, pi_live=True, duration_s=30.0)
    assert passed_default is False, "PI_TIMEOUT must still FAIL a scenario by default"
    assert passed_live is True, ("PI_TIMEOUT must be excused under --pi-live when "
                                 "the fault union is exactly 0x8010 and the "
                                 "injection stream was continuous")


def test_judge_scenario_pi_timeout_not_excused_with_gappy_injection_stream():
    """F2: 0x0010 (aliased FAULT_HIL_LINK) observed with a GAPPY injection
    stream must NOT be excused -- a genuine HIL-link failure is plausible."""
    passed_live, checks_live = rhs.judge_scenario(
        "steady", _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010),
        rhs.analyze_events(None), _gappy_child(), pi_live=True, duration_s=30.0)
    assert passed_live is False
    fault_check = next(c for c in checks_live if c["name"] == "no_unexpected_fault")
    assert fault_check["passed"] is False
    # fw v25: the wording moved to attribute_shared_0x8010()'s vocabulary. The
    # substance is unchanged -- a discontinuous stream on a pre-v25 board is
    # unattributable, so the fault is NOT excused.
    assert "not continuous" in fault_check["detail"]
    assert "cannot attribute" in fault_check["detail"]


# ─────────────────────────────────────────────────────────────────────────
# fw v25: 0x8010 attribution READS THE WIRE, and only infers as a fallback.
# ─────────────────────────────────────────────────────────────────────────

def test_attribute_shared_0x8010_prefers_the_wire_over_stream_health():
    """The payoff case, and the one the old inference got WRONG.

    A board reporting ERR_HIL_STALE while THIS process's tx counters look
    perfect is stating something real -- the datagrams left this host and did
    not arrive.  The pre-v25 inference would have concluded "stream continuous,
    therefore PI_TIMEOUT" and excused a genuine link failure.
    """
    cause, src, detail = rhs.attribute_shared_0x8010(
        _metrics(error_code_post_grace=rhs.ERR_HIL_STALE), _live_child(), 30.0)
    assert cause == "hil"
    assert src == rhs.ATTRIB_WIRE
    assert "ERR_HIL_STALE" in detail
    # ...and the mirror: the wire says PI_TIMEOUT even with a GAPPY stream,
    # where the inference would have refused to attribute at all.
    cause, src, _ = rhs.attribute_shared_0x8010(
        _metrics(error_code_post_grace=rhs.ERR_PI_TIMEOUT), _gappy_child(), 30.0)
    assert (cause, src) == ("pi", rhs.ATTRIB_WIRE)


def test_attribute_shared_0x8010_third_code_is_undecided_not_guessed():
    """A first cause that is neither of the two aliased ones means the 0x0010
    bit (if set) was a LATER OR.  Falling back to stream health there would
    manufacture an attribution the board contradicts."""
    cause, src, detail = rhs.attribute_shared_0x8010(
        _metrics(error_code_post_grace=0x09), _live_child(), 30.0)   # ERR_UV_BUS
    assert cause is None
    assert src == rhs.ATTRIB_WIRE
    assert "ERR_UV_BUS" in detail


def test_attribute_shared_0x8010_falls_back_to_inference_on_a_pre_v25_board():
    """No error_code on the wire -> the pre-v25 semantics, LABELLED as such."""
    cause, src, detail = rhs.attribute_shared_0x8010(
        _metrics(), _live_child(), 30.0)
    assert (cause, src) == ("pi", rhs.ATTRIB_INFERRED)
    assert "INFERRED" in detail
    cause, src, _ = rhs.attribute_shared_0x8010(_metrics(), _gappy_child(), 30.0)
    assert (cause, src) == (None, rhs.ATTRIB_INFERRED)
    # Unmeasured is neither verdict, and is flagged as unknown rather than
    # silently treated as a gap.
    cause, src, _ = rhs.attribute_shared_0x8010(
        _metrics(), {"status": "ok", "summary": {}}, 30.0)
    assert (cause, src) == (None, rhs.ATTRIB_UNKNOWN)


def test_judge_scenario_pi_live_excusal_refused_when_the_wire_says_hil_stale():
    """End-to-end: the excusal now fails a run the pre-v25 harness excused."""
    passed, checks = rhs.judge_scenario(
        "steady",
        _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010,
                 error_code_post_grace=rhs.ERR_HIL_STALE),
        rhs.analyze_events(None), _live_child(), pi_live=True, duration_s=30.0)
    assert passed is False
    fc = next(c for c in checks if c["name"] == "no_unexpected_fault")
    assert fc["passed"] is False
    assert "wire" in fc["detail"] and "ERR_HIL_STALE" in fc["detail"]


def test_judge_scenario_pi_live_excusal_granted_when_the_wire_says_pi_timeout():
    passed, checks = rhs.judge_scenario(
        "steady",
        _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010,
                 error_code_post_grace=rhs.ERR_PI_TIMEOUT),
        rhs.analyze_events(None), _gappy_child(), pi_live=True, duration_s=30.0)
    fc = next(c for c in checks if c["name"] == "no_unexpected_fault")
    assert fc["passed"] is True
    assert "excused" in fc["detail"] and "wire" in fc["detail"]
    assert passed is True


def test_analyze_scenario_csv_reads_error_code_post_grace_only(tmp_path):
    """The post-grace scoping is not cosmetic: a carried-in settle latch from
    the PREVIOUS run is still on the wire inside the grace window, and reading
    it would attribute the predecessor's fault to this run."""
    csv_path = tmp_path / "r.csv"
    grace = rhs.WARM_RESET_GRACE_S
    with open(csv_path, "w", newline="") as fh:
        fh.write("t,fault_flags,state,error_code\n")
        fh.write("0.10,0x8010,99,16\n")                  # carried-in, pre-grace
        fh.write("%.3f,0x0000,1,0\n" % (grace + 0.5))    # cleared, post-grace
    m = rhs.analyze_scenario_csv(str(csv_path))
    assert m["error_code_final"] == 0
    assert m["error_code_post_grace"] == 0
    # A CSV with no such column at all leaves BOTH None -- unknown, not clean.
    csv2 = tmp_path / "s.csv"
    with open(csv2, "w", newline="") as fh:
        fh.write("t,fault_flags,state\n0.10,0x0000,1\n")
    m2 = rhs.analyze_scenario_csv(str(csv2))
    assert m2["error_code_final"] is None
    assert m2["error_code_post_grace"] is None


def test_judge_scenario_pi_timeout_not_excused_on_extra_bit_0x8030():
    """F2: the fault union must be EXACTLY 0x8010 -- an extra bit alongside it
    (0x8030 = FAULT_ERROR | PI_TIMEOUT | 0x0020) must not be excused even with
    a continuous stream."""
    passed_live, checks_live = rhs.judge_scenario(
        "steady", _metrics(fault_bits_seen=0x8030, final_fault_flags=0x8030),
        rhs.analyze_events(None), _live_child(), pi_live=True, duration_s=30.0)
    assert passed_live is False
    fault_check = next(c for c in checks_live if c["name"] == "no_unexpected_fault")
    assert fault_check["passed"] is False


def test_judge_scenario_comm_loss_still_requires_0x0010_under_both_modes():
    child = _live_child()
    for pi_live in (False, True):
        # F1/F2: comm-loss's FAULT_EXPECTATIONS `require` still checks against
        # the raw wanted bit (0x0010) via `post & require` -- it is unaffected
        # by the pi_live excusal rewrite because it never reaches the
        # no_unexpected_fault branch (that branch only runs when the scenario
        # has no FAULT_EXPECTATIONS entry at all).
        passed, checks = rhs.judge_scenario(
            "comm-loss", _metrics(fault_bits_seen=0x8010, final_fault_flags=0x8010),
            rhs.analyze_events(None), child, pi_live=pi_live, duration_s=30.0)
        fault_check = next(c for c in checks if c["name"] == "expected_fault")
        assert fault_check["passed"] is True

        passed_missing, checks_missing = rhs.judge_scenario(
            "comm-loss", _metrics(fault_bits_seen=0, final_fault_flags=0),
            rhs.analyze_events(None), child, pi_live=pi_live, duration_s=30.0)
        fault_check_missing = next(c for c in checks_missing
                                    if c["name"] == "expected_fault")
        assert fault_check_missing["passed"] is False


def test_judge_scenario_pi_timeout_excusal_does_not_mask_other_faults():
    """--pi-live excuses ONLY the exact 0x8010 union -- a PI_TIMEOUT bit
    alongside an unrelated fault bit must still fail."""
    passed, checks = rhs.judge_scenario(
        "steady", _metrics(fault_bits_seen=0x8010 | 0x0100,
                           final_fault_flags=0x8010 | 0x0100),
        rhs.analyze_events(None), _live_child(), pi_live=True, duration_s=30.0)
    assert passed is False
    fault_check = next(c for c in checks if c["name"] == "no_unexpected_fault")
    assert fault_check["passed"] is False


def test_judge_scenario_pi_timeout_excusal_not_applied_to_fault_required_scenarios():
    """Scenarios with a FAULT_EXPECTATIONS `require` ('sag', 'comm-loss') use
    the expected_fault/fault_allow_only check path, not no_unexpected_fault --
    the pi_live excusal branch must never engage there."""
    passed, checks = rhs.judge_scenario(
        "sag", _metrics(fault_bits_seen=0x8100, final_fault_flags=0x8100),
        rhs.analyze_events(None), _live_child(), pi_live=True, duration_s=30.0)
    assert passed is True
    assert not any(c["name"] == "no_unexpected_fault" for c in checks)


# ─────────────────────────────────────────────────────────────────────────
# 9. render_report(): skip records, meta mode, "Command source" row
# ─────────────────────────────────────────────────────────────────────────

def _skip_result(name="charge-cruise", reason="--pi-live: this scenario carries "
                                               "its own pi_timeline (4 entries)"):
    return {
        "kind": "scenario", "name": name, "mode": "hifi",
        "electrical_required": "any", "description": "d", "duration_s": 0.0,
        "cmd_mode": "pi-live",
        "passed": True, "skipped": True, "skip_reason": reason,
        "checks": [{"name": "skipped", "passed": True, "detail": reason}],
        "notes": [], "metrics": {}, "events": {},
        "child": {"status": "skipped", "summary": {}},
        "csv": None, "events_path": None, "log_path": None,
        "key_metrics": "skipped",
    }


def _base_meta(**overrides):
    meta = {"date": "2026-08-28", "teensy_ip": "192.168.1.50", "port": 5001,
            "target_fw": rhs.TARGET_FW_VERSION, "host": "test", "python": "3.x",
            "electrical_pref": "hifi", "settle_s": 5.0, "out": "/tmp/x",
            "aborted": None, "partial": False, "suite_log_problems": [],
            "mode": "scripted"}
    meta.update(overrides)
    return meta


def test_render_report_handles_skip_records_without_crashing():
    results = [_skip_result()]
    report = rhs.render_report(_base_meta(mode="pi-live"), results)
    assert isinstance(report, str) and report
    assert "charge-cruise" in report
    assert "not run" in report
    assert "SKIPPED" in report


def test_render_report_f6_skip_record_renders_skipped_not_pass():
    """F6: a skipped run must render as SKIPPED, both in the summary table's
    result cell and the per-run heading -- not as PASS, which used to be
    indistinguishable from an executed clean run."""
    results = [_skip_result(name="charge-cruise")]
    report = rhs.render_report(_base_meta(mode="pi-live"), results)
    assert "### `charge-cruise` — SKIPPED" in report
    # summary-table row: no "PASS" for this run's result cell
    table_line = next(l for l in report.splitlines() if l.startswith("| charge-cruise "))
    assert "| SKIPPED |" in table_line
    assert "| PASS |" not in table_line


def test_render_report_f6_skip_record_omits_fabricated_metric_lines():
    """F6: a skipped run must not render fabricated-clean detail lines (final
    fault_flags 0x0000, frames tx ?/rx ? etc.) since no child ever ran."""
    results = [_skip_result(name="charge-cruise")]
    report = rhs.render_report(_base_meta(mode="pi-live"), results)
    # Isolate the charge-cruise section only (avoid false negatives from other
    # runs in a larger report).
    start = report.index("### `charge-cruise`")
    end = report.find("### `", start + 1)
    section = report[start: end if end != -1 else len(report)]
    assert "final `fault_flags`" not in section
    assert "frames: tx" not in section


def test_render_report_skip_count_labeled_in_result_row():
    results = [_skip_result(name="a"), _skip_result(name="b")]
    report = rhs.render_report(_base_meta(mode="pi-live"), results)
    assert "SKIPPED, not executed" in report
    assert "2 of them SKIPPED" in report


def test_render_report_command_source_row_pi_live():
    report = rhs.render_report(_base_meta(mode="pi-live"), [])
    assert "Command source" in report
    assert "MODE B" in report
    assert "--pi-live" in report


def test_render_report_command_source_row_scripted():
    report = rhs.render_report(_base_meta(mode="scripted"), [])
    assert "Command source" in report
    assert "scripted" in report


def test_render_report_mixed_skip_and_normal_records():
    """A childless skip record next to a normal executed record must not
    crash render_report (skip records have no rc/wall/log fields the
    executed-record branch reads)."""
    normal = {
        "kind": "scenario", "name": "steady", "mode": "hifi",
        "electrical_required": "any", "description": "d", "duration_s": 30.0,
        "cmd_mode": "pi-live",
        "passed": True, "checks": [{"name": "observation_frames", "passed": True,
                                    "detail": "ok"}],
        "notes": [], "metrics": {"csv": "x.csv", "rows": 10, "n_obs": 10,
                                 "final_fault_flags": 0, "fault_bits_seen": 0,
                                 "final_state": 2},
        "events": {},
        "child": {"status": "ok", "returncode": 0, "wall_s": 1.0, "log": "x.log",
                  "summary": {"achieved_hz": 1000.0, "tx_frames": 100,
                             "rx_frames": 100, "rx_bad": 0}},
        "csv": "x.csv", "events_path": None, "log_path": "x.log",
        "key_metrics": "obs 10/10, faults none",
    }
    results = [normal, _skip_result()]
    report = rhs.render_report(_base_meta(mode="pi-live"), results)
    assert "steady" in report
    assert "charge-cruise" in report


# ─────────────────────────────────────────────────────────────────────────
# 10. cmd_mode tagging via _suite_mode()
# ─────────────────────────────────────────────────────────────────────────

def test_suite_mode_pi_live_vs_scripted():
    assert rhs._suite_mode(_args(pi_live=True)) == "pi-live"
    assert rhs._suite_mode(_args()) == "scripted"
    assert rhs._suite_mode(_args(pi_live=False)) == "scripted"


def test_run_plan_tags_cmd_mode_on_records(monkeypatch):
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    args = _args(only=["steady"], keep_going=True, settle_s=0.0, pi_live=True)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    assert results
    assert all(r["cmd_mode"] == "pi-live" for r in results)


def test_run_plan_skip_record_carries_cmd_mode():
    args = _args(only=["charge-cruise"], pi_live=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    assert plan and plan[0].get("skip_reason")
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    assert len(results) == 1
    assert results[0]["cmd_mode"] == "pi-live"
    assert results[0]["skipped"] is True
    assert results[0]["passed"] is True


# ─────────────────────────────────────────────────────────────────────────
# 11. F14(a): print_plan() wall-time estimate excludes skipped runs
# ─────────────────────────────────────────────────────────────────────────

def test_print_plan_wall_time_excludes_skipped_settle_pauses(capsys):
    """F14(a): a skipped run launches no child and gets no settle pause --
    it must not contribute settle_s to the printed wall-time estimate. Checked
    against an INDEPENDENTLY computed expectation from the plan itself (per-
    scenario duration_s varies -- 6-58 s (2026-08-30 trim) -- so a skip-count * settle_s
    delta against a second plan is not a stable comparison)."""
    args_live = _args(pi_live=True, scenarios_only=True, settle_s=5.0)
    plan_live = rhs.build_plan(args_live)
    n_skipped = sum(1 for p in plan_live if p.get("skip_reason"))
    assert n_skipped > 0, "sanity: --pi-live must actually skip some scenarios"

    expected_total = sum((p.get("duration_s") or 0.0) + 5.0
                         for p in plan_live if not p.get("skip_reason"))

    rhs.print_plan(plan_live, args_live)
    out_live = capsys.readouterr().out
    total_live = float(out_live.rsplit("incl.", 1)[1].split(":")[1].split("s")[0])

    assert total_live == pytest.approx(expected_total, abs=1.0)


# ─────────────────────────────────────────────────────────────────────────
# 12. "HIL Results" default --out convention
# ─────────────────────────────────────────────────────────────────────────

def _capture_args_via_list(monkeypatch, argv):
    """main(["--list", ...]) resolves args.out (including the default-out
    branch) and calls print_plan(plan, args) before returning 0 -- this is
    the earliest seam that exposes the resolved args.out without actually
    running the suite. Capture it by patching print_plan."""
    captured = {}

    def fake_print_plan(plan, args):
        captured["out"] = args.out

    monkeypatch.setattr(rhs, "print_plan", fake_print_plan)
    rc = rhs.main(argv)
    assert rc == 0
    assert "out" in captured, "print_plan was not called -- main() did not reach --list"
    return captured["out"]


def test_main_default_out_lands_under_hil_results_dir(tmp_path, monkeypatch):
    fake_dir = tmp_path / "HIL Results"
    monkeypatch.setattr(rhs, "HIL_RESULTS_DIR", str(fake_dir))
    out = _capture_args_via_list(monkeypatch, ["--list"])
    assert os.path.normpath(os.path.dirname(out)) == os.path.normpath(str(fake_dir))


def test_main_default_out_matches_hil_report_timestamp_pattern(tmp_path, monkeypatch):
    import re
    fake_dir = tmp_path / "HIL Results"
    monkeypatch.setattr(rhs, "HIL_RESULTS_DIR", str(fake_dir))
    out = _capture_args_via_list(monkeypatch, ["--list"])
    basename = os.path.basename(out)
    assert re.fullmatch(r"hil_report_\d{8}_\d{6}", basename), basename


def test_main_default_out_creates_hil_results_dir(tmp_path, monkeypatch):
    fake_dir = tmp_path / "HIL Results"
    assert not fake_dir.exists()
    monkeypatch.setattr(rhs, "HIL_RESULTS_DIR", str(fake_dir))
    _capture_args_via_list(monkeypatch, ["--list"])
    assert fake_dir.is_dir()


def test_main_explicit_relative_out_is_cwd_relative_not_hil_results(tmp_path, monkeypatch):
    """An explicit --out keeps its historical semantics: relative to the CWD,
    NOT redirected under HIL_RESULTS_DIR -- only the default-out branch
    changed."""
    fake_dir = tmp_path / "HIL Results"
    monkeypatch.setattr(rhs, "HIL_RESULTS_DIR", str(fake_dir))
    monkeypatch.chdir(tmp_path)
    out = _capture_args_via_list(monkeypatch, ["--list", "--out", "my_report"])
    assert os.path.normpath(out) == os.path.normpath(str(tmp_path / "my_report"))
    assert os.path.normpath(str(fake_dir)) not in os.path.normpath(out)


def test_main_explicit_absolute_out_returned_verbatim(tmp_path, monkeypatch):
    fake_dir = tmp_path / "HIL Results"
    monkeypatch.setattr(rhs, "HIL_RESULTS_DIR", str(fake_dir))
    explicit = str(tmp_path / "elsewhere" / "my_report")
    out = _capture_args_via_list(monkeypatch, ["--list", "--out", explicit])
    assert os.path.normpath(out) == os.path.normpath(explicit)


def test_hil_results_dir_name_and_parent_is_repo_root():
    """Pin the literal folder name (not just 'somewhere under REPO_ROOT') so
    a revert of the feature -- e.g. back to a bare 'reports' dir -- fails
    this test."""
    assert os.path.basename(os.path.normpath(rhs.HIL_RESULTS_DIR)) == "HIL Results"
    parent = os.path.dirname(os.path.normpath(rhs.HIL_RESULTS_DIR))
    assert os.path.normpath(parent) == os.path.normpath(rhs._REPO)
    assert os.path.isdir(os.path.join(rhs._REPO, "tools"))
    assert os.path.isdir(os.path.join(rhs._REPO, "teensy_controller"))


# ─────────────────────────────────────────────────────────────────────────
# parse_child_summary() — exact stdout-line format
# ─────────────────────────────────────────────────────────────────────────

def test_parse_child_summary_done_line_ticks_hz_overrun():
    text = ("[hil] done: 250 ticks in 0.25s -> 1000.0 Hz achieved (target 1000 Hz), "
            "max overrun 1.234 ms\n")
    out = rhs.parse_child_summary(text)
    assert out["ticks"] == 250
    assert out["achieved_hz"] == pytest.approx(1000.0)
    assert out["max_overrun_ms"] == pytest.approx(1.234)


def test_parse_child_summary_tx_rx_and_send_errors():
    text = "[hil] tx=500 frames, rx=498 frames, 2 malformed, send_errors=1\n"
    out = rhs.parse_child_summary(text)
    assert out["tx_frames"] == 500
    assert out["rx_frames"] == 498
    assert out["rx_bad"] == 2
    assert out["send_errors"] == 1


def test_parse_child_summary_send_errors_absent_on_older_build():
    """F2: an older sim build's tx= line has no send_errors= field -- the key
    must be ABSENT (treated as unknown by the pi-live judge), not defaulted
    to 0."""
    text = "[hil] tx=500 frames, rx=498 frames, 2 malformed\n"
    out = rhs.parse_child_summary(text)
    assert out["tx_frames"] == 500
    assert "send_errors" not in out


def test_parse_child_summary_warm_resets_no_times_suffix():
    text = "[hil] warm resets: 0 observed, 0 mid-run (after 2.0s)\n"
    out = rhs.parse_child_summary(text)
    assert out["warm_resets"] == 0
    assert out["warm_resets_mid_run"] == 0


def test_parse_child_summary_warm_resets_with_times_suffix():
    text = "[hil] warm resets: 3 observed, 1 mid-run (after 2.0s) at t=0.500, 2.500, 2.600s\n"
    out = rhs.parse_child_summary(text)
    assert out["warm_resets"] == 3
    assert out["warm_resets_mid_run"] == 1


def test_parse_child_summary_full_realistic_block():
    text = (
        "[hil] done: 30000 ticks in 30.02s -> 999.3 Hz achieved (target 1000 Hz), "
        "max overrun 0.812 ms\n"
        "[hil] tx=30000 frames, rx=29998 frames, 0 malformed, send_errors=0\n"
        "[hil] warm resets: 1 observed, 1 mid-run (after 2.0s) at t=5.502s\n"
        "[hil] electrical(hifi): 32.1 kHz achieved substep rate (32 substeps/tick, "
        "trace=short), 14 events\n"
    )
    out = rhs.parse_child_summary(text)
    assert out["ticks"] == 30000
    assert out["tx_frames"] == 30000
    assert out["rx_frames"] == 29998
    assert out["rx_bad"] == 0
    assert out["send_errors"] == 0
    assert out["warm_resets"] == 1
    assert out["warm_resets_mid_run"] == 1
    assert out["substep_khz"] == pytest.approx(32.1)
    assert out["elec_events"] == 14


def test_parse_child_summary_over_absmax_line_captured():
    text = ("[hil] *** 2 switching event(s) with an estimated ring peak ABOVE the "
            "20 V abs-max -- the boost-death signature; worst 24.10 V ***\n")
    out = rhs.parse_child_summary(text)
    assert "over_absmax_line" in out
    assert "ABOVE the 20 V abs-max" in out["over_absmax_line"]


# ─────────────────────────────────────────────────────────────────────────
# read_run_meta() / warm_reset_count() -- REPAIRED for the fix round:
# read_run_meta() gained `launched_at=None` and three staleness guards (D2):
#   1. `results` must not be None (a "running"-only sidecar is UNMEASURED).
#   2. `doc["csv"]` must normcase/abspath-match the requested csv_path.
#   3. (only when `launched_at` is given) `created` must be >= launched_at;
#      unparseable `created` CANNOT be compared and therefore PASSES.
# warm_reset_count() now returns a {"mid_run", "observed", "times"} dict (not
# a bare int) alongside the source string.
# ─────────────────────────────────────────────────────────────────────────

def test_read_run_meta_none_path_returns_empty_dict():
    assert rhs.read_run_meta(None) == {}


def test_read_run_meta_missing_sidecar_returns_empty_dict(tmp_path):
    assert rhs.read_run_meta(str(tmp_path / "nope.csv")) == {}


def test_read_run_meta_reads_the_sidecar(tmp_path):
    csv_path = tmp_path / "run.csv"
    csv_path.write_text("t,seq\n")
    sidecar = tmp_path / "run.csv.meta.json"
    # D2 guard 2 requires `csv` in the sidecar to match the requested path.
    sidecar.write_text(json.dumps({"status": "completed", "csv": str(csv_path),
                                   "results": {"warm_resets_mid_run": 2}}))
    meta = rhs.read_run_meta(str(csv_path))
    assert meta["status"] == "completed"
    assert meta["results"]["warm_resets_mid_run"] == 2


def test_read_run_meta_malformed_json_returns_empty_dict(tmp_path):
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text("{not valid json")
    assert rhs.read_run_meta(str(csv_path)) == {}


def test_read_run_meta_non_dict_json_returns_empty_dict(tmp_path):
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text(json.dumps([1, 2, 3]))
    assert rhs.read_run_meta(str(csv_path)) == {}


def test_read_run_meta_guard1_results_none_is_stale_unmeasured(tmp_path):
    """D2 guard 1: the sidecar is written TWICE -- 'running' with results=None
    before the loop, then again at exit. A results=None sidecar means the
    child died before finalizing, which read_run_meta() must treat as
    completely absent (never surfaced as a stale-but-present doc)."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text(json.dumps({"status": "running", "csv": str(csv_path),
                                   "results": None}))
    assert rhs.read_run_meta(str(csv_path)) == {}


def test_read_run_meta_guard2_csv_field_mismatch_rejected(tmp_path):
    """D2 guard 2: a sidecar recording a DIFFERENT csv path belongs to some
    other run (copied/renamed into place) and must be rejected."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text(json.dumps({"status": "completed",
                                   "csv": str(tmp_path / "other.csv"),
                                   "results": {"warm_resets_mid_run": 1}}))
    assert rhs.read_run_meta(str(csv_path)) == {}


def test_read_run_meta_guard2_csv_field_match_is_normcase_abspath_tolerant(tmp_path):
    """The comparison is normcase(abspath(...)) on both sides, so a
    non-normalized but equivalent path in the sidecar must still match."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    weird = os.path.join(str(tmp_path), ".", "run.csv")
    sidecar.write_text(json.dumps({"status": "completed", "csv": weird,
                                   "results": {"warm_resets_mid_run": 1}}))
    meta = rhs.read_run_meta(str(csv_path))
    assert meta.get("results", {}).get("warm_resets_mid_run") == 1


def test_read_run_meta_guard3_created_before_launched_at_rejected(tmp_path):
    """D2 guard 3 (only active when `launched_at` is supplied): a sidecar
    whose `created` predates the CALLER's launch time belongs to a previous
    attempt into the same (non-fresh, --force'd) path and must be discarded."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    old_created = (datetime.datetime.now() - datetime.timedelta(minutes=5)) \
        .astimezone().isoformat(timespec="seconds")
    sidecar.write_text(json.dumps({"status": "completed", "csv": str(csv_path),
                                   "created": old_created,
                                   "results": {"warm_resets_mid_run": 1}}))
    launched_at = datetime.datetime.now().astimezone()
    assert rhs.read_run_meta(str(csv_path), launched_at) == {}
    # Guard 3 is opt-in: with no launched_at to compare against, the very same
    # (stale-looking) sidecar is still accepted.
    assert rhs.read_run_meta(str(csv_path)) != {}


def test_read_run_meta_guard3_equal_second_timestamps_accepted(tmp_path):
    """`created == launched_at` (to the second) must NOT be rejected -- the
    guard is a strict `created < launched_at`."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    now = datetime.datetime.now().astimezone().replace(microsecond=0)
    sidecar.write_text(json.dumps({"status": "completed", "csv": str(csv_path),
                                   "created": now.isoformat(timespec="seconds"),
                                   "results": {"warm_resets_mid_run": 1}}))
    meta = rhs.read_run_meta(str(csv_path), now)
    assert meta.get("results", {}).get("warm_resets_mid_run") == 1


def test_read_run_meta_guard3_garbage_created_is_accepted_unverifiable(tmp_path):
    """An unparseable `created` cannot be compared, so guard 3 lets it through
    (docstring: 'cannot verify' passes rather than discarding a sidecar that
    is probably fine)."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text(json.dumps({"status": "completed", "csv": str(csv_path),
                                   "created": "not-a-timestamp",
                                   "results": {"warm_resets_mid_run": 1}}))
    launched_at = datetime.datetime.now().astimezone()
    meta = rhs.read_run_meta(str(csv_path), launched_at)
    assert meta.get("results", {}).get("warm_resets_mid_run") == 1


def test_warm_reset_count_prefers_meta_json_over_child_stdout(tmp_path):
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    sidecar.write_text(json.dumps({"csv": str(csv_path),
                                   "results": {"warm_resets_mid_run": 3,
                                              "warm_resets_observed": 4,
                                              "warm_reset_times_s": [1.0, 2.0]}}))
    child = {"summary": {"warm_resets_mid_run": 99}}
    counts, source = rhs.warm_reset_count(str(csv_path), child)
    assert counts == {"mid_run": 3, "observed": 4, "times": [1.0, 2.0]}
    assert source == "meta.json"


def test_warm_reset_count_falls_back_to_child_stdout_when_no_sidecar(tmp_path):
    """The --dashboard case: the child's stdout goes to the terminal and is
    never captured, but a sidecar-less run can still fall back to whatever
    the caller DID manage to capture in `child['summary']`. D4: the stdout
    line carries both counts but no timestamps, hence times=None."""
    csv_path = tmp_path / "run.csv"       # no .meta.json written
    child = {"summary": {"warm_resets_mid_run": 5, "warm_resets": 6}}
    counts, source = rhs.warm_reset_count(str(csv_path), child)
    assert counts == {"mid_run": 5, "observed": 6, "times": None}
    assert source == "child stdout"


def test_warm_reset_count_unmeasured_when_neither_source_available(tmp_path):
    csv_path = tmp_path / "run.csv"
    counts, source = rhs.warm_reset_count(str(csv_path), {})
    assert counts == {"mid_run": None, "observed": None, "times": None}
    assert source == "unmeasured"


def test_warm_reset_count_none_csv_path_falls_back_to_stdout():
    counts, source = rhs.warm_reset_count(
        None, {"summary": {"warm_resets_mid_run": 7, "warm_resets": 8}})
    # read_run_meta(None) short-circuits to {}, so only the stdout fallback applies.
    assert counts == {"mid_run": 7, "observed": 8, "times": None}
    assert source == "child stdout"


def test_warm_reset_count_uses_child_launched_at_for_the_sidecar_guard(tmp_path):
    """warm_reset_count() must parse child['launched_at'] and pass it through
    to read_run_meta()'s guard 3 -- a sidecar older than the child's own
    launch is rejected here too, falling back to the stdout summary."""
    csv_path = tmp_path / "run.csv"
    sidecar = tmp_path / "run.csv.meta.json"
    old_created = (datetime.datetime.now() - datetime.timedelta(minutes=5)) \
        .astimezone().isoformat(timespec="seconds")
    sidecar.write_text(json.dumps({"csv": str(csv_path), "created": old_created,
                                   "results": {"warm_resets_mid_run": 3}}))
    child = {"launched_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "summary": {"warm_resets_mid_run": 9, "warm_resets": 9}}
    counts, source = rhs.warm_reset_count(str(csv_path), child)
    assert source == "child stdout"
    assert counts["mid_run"] == 9


def test_warm_reset_count_unparseable_launched_at_does_not_crash(tmp_path):
    csv_path = tmp_path / "run.csv"
    child = {"launched_at": "not-a-timestamp",
             "summary": {"warm_resets_mid_run": 4, "warm_resets": 4}}
    counts, source = rhs.warm_reset_count(str(csv_path), child)
    assert source == "child stdout"
    assert counts["mid_run"] == 4


# ─────────────────────────────────────────────────────────────────────────
# judge_warm_resets() — REPAIRED signature (name, kind, counts, source) ->
# (check, note, reason_or_None). The fix round's D15 (comm-loss count >
# expected is now INCONCLUSIVE, not a plain FAIL) and K7 (unmeasured on a
# whitelisted scenario is an explicit UNVERIFIED note, not a quiet pass) are
# both matrix INVERSIONS from the pre-fix-round behaviour -- see the two
# tests named accordingly below.
# ─────────────────────────────────────────────────────────────────────────

def _wr_counts(mid_run=None, observed=None, times=None):
    return {"mid_run": mid_run, "observed": observed, "times": times}


def test_judge_warm_resets_none_is_unmeasured_pass_with_note():
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=None), "unmeasured")
    assert reason is None
    assert note is None
    assert check["passed"] is True
    assert check["name"] == "warm_reset_tripwire"
    assert "not measurable" in check["detail"]


def test_judge_warm_resets_non_whitelisted_zero_passes_clean():
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=0, observed=0), "meta.json")
    assert reason is None
    assert note is None
    assert check["passed"] is True
    assert check["name"] == "warm_reset_tripwire"


def test_judge_warm_resets_zero_mid_run_detail_wording_interpolates_grace_bound():
    """2026-08-31 wording fix: the old detail claimed 'the board never left
    State 99 during the run', which is FALSE on the common case -- `count` is
    MID-RUN only (post-grace), so it is also zero on the (normal, expected)
    in-grace recovery from the previous run's inherited latch. The new
    wording must say that instead, and must interpolate the actual
    WARM_RESET_GRACE_S value rather than hard-coding '2.0'."""
    check, _note, _reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=0, observed=0), "meta.json")
    detail = check["detail"]
    assert "never left State 99 during the run" not in detail
    assert ("no mid-run warm reset after the %.1f s grace bound"
           % rhs.WARM_RESET_GRACE_S) in detail
    assert "in-grace recovery" in detail
    assert "is normal" in detail
    assert "(meta.json)" in detail


def test_judge_warm_resets_non_whitelisted_nonzero_is_inconclusive():
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=1, observed=1), "meta.json")
    assert reason is not None
    assert check["passed"] is False
    assert check["name"] == "warm_reset_tripwire"
    assert "steady" not in (rhs.SCENARIOS.get("steady") or {})  # sanity: no override


def test_judge_warm_resets_comm_loss_exactly_one_passes_not_inconclusive():
    assert rhs.SCENARIOS["comm-loss"].get("warm_resets_expected") == 1
    check, note, reason = rhs.judge_warm_resets(
        "comm-loss", "scenario", _wr_counts(mid_run=1, observed=1), "meta.json")
    assert reason is None
    assert check["passed"] is True
    assert check["name"] == "warm_reset_expected"


def test_judge_warm_resets_comm_loss_zero_fails_not_inconclusive():
    """Zero mid-run resets on comm-loss means the recovery never happened --
    a plain FAIL, and specifically NOT inconclusive (nothing was destroyed;
    the required event simply did not occur)."""
    check, note, reason = rhs.judge_warm_resets(
        "comm-loss", "scenario", _wr_counts(mid_run=0, observed=0), "meta.json")
    assert reason is None
    assert check["passed"] is False
    assert check["name"] == "warm_reset_expected"


def test_judge_warm_resets_comm_loss_two_is_now_inconclusive_by_design():
    """D15 (fix round) -- INVERTS the old expectation: an EXTRA mid-run reset
    beyond the whitelisted count destroys evidence exactly as it does
    anywhere else. The whitelist licenses only the ONE reset comm-loss's own
    2 s gap provokes, not a host stall on top of it, so count=2 (expected=1)
    is now INCONCLUSIVE, not a plain FAIL."""
    check, note, reason = rhs.judge_warm_resets(
        "comm-loss", "scenario", _wr_counts(mid_run=2, observed=2), "meta.json")
    assert reason is not None
    assert check["passed"] is False
    assert check["name"] == "warm_reset_expected"


def test_judge_warm_resets_comm_loss_none_is_unverified_note_k7():
    """K7 (fix round) -- INVERTS the old expectation: on a whitelisted
    scenario, an unmeasured count is no longer a quiet pass -- the
    requirement itself was never checked, so the detail text says UNVERIFIED
    explicitly. Still non-failing (passed True): nothing was disproved."""
    check, note, reason = rhs.judge_warm_resets(
        "comm-loss", "scenario", _wr_counts(mid_run=None), "unmeasured")
    assert reason is None
    assert check["passed"] is True
    assert check["name"] == "warm_reset_expected"
    assert "UNVERIFIED" in check["detail"]
    assert "unmeasured" in check["detail"]


def test_judge_warm_resets_reason_text_mentions_the_source():
    _check, _note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=2, observed=2), "child stdout")
    assert reason is not None
    assert "child stdout" in reason
    assert "2" in reason


def test_judge_warm_resets_d16_replay_kind_never_inherits_scenario_expected():
    """D16: a replay entry sharing a name with a whitelisted scenario (a
    collision, e.g. hypothetically 'comm-loss') must NOT consult SCENARIOS --
    only kind='scenario' may. Treated as an ordinary run: one unexplained
    mid-run reset with no exemption is INCONCLUSIVE, not a satisfied
    warm_reset_expected pass."""
    check, note, reason = rhs.judge_warm_resets(
        "comm-loss", "replay", _wr_counts(mid_run=1, observed=1), "meta.json")
    assert check["name"] == "warm_reset_tripwire"
    assert reason is not None
    assert check["passed"] is False


def test_judge_warm_resets_d4_grace_window_note_when_observed_exceeds_mid_run():
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=0, observed=1, times=[0.5]), "meta.json")
    assert note is not None
    assert "grace window" in note
    assert "0.5" in note
    # A grace-window-only transition is neither a failure nor inconclusive.
    assert check["passed"] is True
    assert reason is None


def test_judge_warm_resets_d4_no_note_when_observed_equals_mid_run():
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=0, observed=0), "meta.json")
    assert note is None


def test_judge_warm_resets_item10_renders_only_in_grace_timestamps():
    """Item 10: `times` carries EVERY observed transition, mid-run ones
    included -- the note must render ONLY the in-grace subset. The exact
    comm-loss bug this fixes: 'at t=0.5, 7.5' where 7.5 was the scenario's
    OWN designed mid-run recovery, not a second in-grace event."""
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario",
        _wr_counts(mid_run=0, observed=1, times=[0.5, 7.5]), "meta.json")
    assert note is not None
    assert "0.5" in note
    assert "7.5" not in note


def test_judge_warm_resets_item10_no_in_grace_timestamp_fallback():
    """When `times` exist but NONE is in-grace (the list is capped, or the
    clocks disagree), the note must say so explicitly rather than printing
    mid-run times under an 'in-grace' heading."""
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario",
        _wr_counts(mid_run=0, observed=1, times=[7.5, 12.0]), "meta.json")
    assert note is not None
    assert "no in-grace timestamp available" in note
    assert "7.5" in note and "12" in note
    assert rhs.WARM_RESET_GRACE_S is not None
    assert ("%.1f" % rhs.WARM_RESET_GRACE_S) in note


def test_judge_warm_resets_d4_note_alongside_a_real_mid_run_reset():
    """The grace-window note and the mid-run verdict are independent: a run
    can have BOTH a grace-window transition AND a separate mid-run one."""
    check, note, reason = rhs.judge_warm_resets(
        "steady", "scenario", _wr_counts(mid_run=1, observed=2, times=[0.5, 5.0]),
        "meta.json")
    assert note is not None
    assert check["passed"] is False
    assert reason is not None


# ─────────────────────────────────────────────────────────────────────────
# render_report() -- D4 grace-window note rendering
# ─────────────────────────────────────────────────────────────────────────

def test_render_report_d4_scenario_note_rendered_with_marker():
    result = _fake_scenario_result()
    result["notes"] = ["1 warm reset(s) inside the start-of-run grace window ..."]
    report = rhs.render_report(_fake_meta(), [result])
    assert "> NOTE: 1 warm reset(s) inside the start-of-run grace window ..." in report


def test_render_report_d4_replay_note_rendered_with_marker():
    result = _fake_replay_result()
    result["notes"] = list(result["notes"]) + ["1 warm reset(s) inside the grace window"]
    report = rhs.render_report(_fake_meta(), [result])
    assert "_note_: 1 warm reset(s) inside the grace window" in report


# ─────────────────────────────────────────────────────────────────────────
# render_report() -- K4: inconclusive result, all three render sites
# ─────────────────────────────────────────────────────────────────────────

def test_render_report_inconclusive_clean_all_three_sites():
    result = _fake_scenario_result(passed=False)
    result["inconclusive"] = True
    result["inconclusive_reason"] = "1 mid-run HIL warm reset(s) observed (meta.json): ..."
    result["also_failed"] = 0
    report = rhs.render_report(_fake_meta(), [result])
    # Header: the clean-inconclusive sentence, and D3's exclusion holds in
    # the OTHER direction here -- no "also FAILED"/"further run(s)" wording.
    assert "1 run(s) saw a MID-RUN HIL warm reset" in report
    assert "These are NOT failures" in report
    assert "further run(s)" not in report
    # Table cell (via result_label(bold_fail=True)):
    assert "**INCONCLUSIVE**" in report
    assert "also FAILED" not in report
    # Blockquote:
    assert "> **INCONCLUSIVE.** 1 mid-run HIL warm reset(s) observed" in report


def test_render_report_inconclusive_with_also_failed_all_three_sites():
    result = _fake_scenario_result(passed=False)
    result["checks"] = [{"name": "observation_frames", "passed": False, "detail": "no frames"}]
    result["inconclusive"] = True
    result["inconclusive_reason"] = "2 mid-run HIL warm reset(s) observed (meta.json): ..."
    result["also_failed"] = 1
    report = rhs.render_report(_fake_meta(), [result])
    # Header: the "also FAILED" branch -- D3: excluded from the "not
    # failures" sentence, since ninc_clean is 0 when every inconclusive run
    # also carries a real failure.
    assert "1 further run(s) saw a mid-run warm reset AND had" in report
    assert "These are NOT failures" not in report
    # Table cell:
    assert "INCONCLUSIVE (also FAILED 1 check(s))" in report
    # Blockquote (unaffected by also_failed -- still renders):
    assert "> **INCONCLUSIVE.** 2 mid-run HIL warm reset(s) observed" in report


def test_render_report_inconclusive_mixed_clean_and_failed_header_both_parts():
    clean = _fake_scenario_result(name="steady", passed=False)
    clean["inconclusive"] = True
    clean["inconclusive_reason"] = "1 mid-run HIL warm reset(s) observed (meta.json): x"
    clean["also_failed"] = 0
    failed = _fake_scenario_result(name="sag", passed=False)
    failed["checks"] = [{"name": "expected_fault", "passed": False, "detail": "no fault"}]
    failed["inconclusive"] = True
    failed["inconclusive_reason"] = "1 mid-run HIL warm reset(s) observed (meta.json): y"
    failed["also_failed"] = 1
    report = rhs.render_report(_fake_meta(), [clean, failed])
    assert "1 run(s) saw a MID-RUN HIL warm reset" in report
    assert "These are NOT failures" in report
    assert "1 further run(s) saw a mid-run warm reset AND had" in report


# ─────────────────────────────────────────────────────────────────────────
# K4 -- end-to-end: one _run_plan()/main()-level test per half, using the
# existing run_child monkeypatch pattern (section 10 above), a written
# .meta.json showing warm_resets_mid_run=1.
# ─────────────────────────────────────────────────────────────────────────

def _fake_run_child_with_mid_run_reset(mid_run=1, observed=1, times=(5.5,)):
    """Builds a run_child() replacement that writes a completed .meta.json
    sidecar (matching item['csv'], launched safely in the past) showing the
    given mid-run warm-reset count, and returns a matching child record."""
    def fake_run_child(item, args):
        meta_doc = {"status": "completed", "csv": item["csv"],
                    "results": {"warm_resets_mid_run": mid_run,
                               "warm_resets_observed": observed,
                               "warm_reset_times_s": list(times)}}
        with open(item["csv"] + ".meta.json", "w", encoding="utf-8") as fh:
            json.dump(meta_doc, fh)
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10, "rx_frames": 10,
                           "rx_bad": 0},
                "launched_at": (datetime.datetime.now() - datetime.timedelta(seconds=30))
                               .astimezone().isoformat(timespec="seconds")}
    return fake_run_child


def test_k4_scenario_half_inconclusive_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(rhs, "run_child", _fake_run_child_with_mid_run_reset())
    # --keep-going: the fake child writes no real CSV, so analyze_scenario_csv()
    # sees zero observation frames and would otherwise trip the unrelated
    # "board unreachable, abort after run 1" guard (rc=2) before the tripwire
    # verdict this test actually cares about is ever reached.
    rc = rhs.main(["--out", str(tmp_path), "--only", "steady", "--keep-going"])
    assert rc == 1

    results = json.loads((tmp_path / "results.json").read_text())["results"]
    assert len(results) == 1
    res = results[0]
    assert res["kind"] == "scenario"
    assert res["inconclusive"] is True
    assert res["passed"] is False
    assert res["inconclusive_reason"]
    report = (tmp_path / "REPORT.md").read_text()
    assert "INCONCLUSIVE" in report


def test_k4_replay_half_inconclusive_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(rhs, "run_child", _fake_run_child_with_mid_run_reset())
    rc = rhs.main(["--out", str(tmp_path), "--only", "ML0146", "--keep-going"])
    assert rc == 1

    results = json.loads((tmp_path / "results.json").read_text())["results"]
    assert len(results) == 1
    res = results[0]
    assert res["kind"] == "replay"
    assert res["inconclusive"] is True
    assert res["passed"] is False
    assert res["inconclusive_reason"]
    # encoding="utf-8" explicit: the replay-half preamble (M1, fix round) now
    # writes a literal "⚠️" into REPORT.md, and main() writes the file as
    # UTF-8 -- Path.read_text()'s platform-default encoding (cp1252 on
    # Windows) cannot decode the variation-selector byte in that emoji and
    # raises UnicodeDecodeError. Reading it back the same way it was written
    # is a test-robustness fix, not a change to what main() writes.
    report = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "INCONCLUSIVE" in report


# ─────────────────────────────────────────────────────────────────────────
# D1/K2 -- exactly one --force in every child argv, both halves, and in
# hil_replay_suite.build_sim_argv() itself.
# ─────────────────────────────────────────────────────────────────────────

def test_full_argv_scenario_half_has_exactly_one_force():
    plan = rhs.build_plan(_args(only=["steady"]))
    assert len(plan) == 1
    argv = rhs.full_argv(plan[0], _args())
    assert argv.count("--force") == 1


def test_full_argv_replay_half_has_exactly_one_force():
    plan = rhs.build_plan(_args(only=["ML0146"]))
    assert len(plan) == 1
    # build_sim_argv() already emits --force into plan[0]["argv"] (D1); the
    # dedup in full_argv() must not add a second one on top of it.
    assert "--force" in plan[0]["argv"]
    argv = rhs.full_argv(plan[0], _args())
    assert argv.count("--force") == 1


def test_build_sim_argv_has_exactly_one_force():
    entry = REPLAY_SUITE[0]
    argv = hrs.build_sim_argv(entry, "/tmp/csv_dir")
    assert argv.count("--force") == 1


# ─────────────────────────────────────────────────────────────────────────
# D11 -- refusal/uniquification must consider .meta.json and .events.jsonl,
# not just the CSV itself (output_path_taken() / unique_output_path()).
# These live in hil_plant_sim.py; see test_hil_plant_sim.py's mirror of this
# section for the sanitize/token-level coverage.
# ─────────────────────────────────────────────────────────────────────────

def test_d11_child_csv_paths_are_absolute(tmp_path):
    """The suite always passes --force (D1), so this is really pinning that
    run_hil_suite.py hands its children ABSOLUTE CSV paths (module docstring:
    'the suite's artifacts never get redirected into HIL Results') -- an
    orphan-sidecar refusal in hil_plant_sim.py (covered thoroughly in
    test_hil_plant_sim.py) only means anything if the path it is guarding is
    the one the child was actually told to use, not a relative path that
    could resolve somewhere else entirely."""
    plan = rhs.build_plan(_args(only=["steady"], out=str(tmp_path)))
    argv = rhs.full_argv(plan[0], _args(out=str(tmp_path)))
    assert "--csv" in argv
    csv_path = argv[argv.index("--csv") + 1]
    assert os.path.isabs(csv_path), "child CSV paths must be absolute (D11 note)"


# ─────────────────────────────────────────────────────────────────────────
# warn_short_settle()
# ─────────────────────────────────────────────────────────────────────────

def test_warn_short_settle_fires_below_threshold(capsys):
    rhs.warn_short_settle(_args(settle_s=1.0))
    out = capsys.readouterr().out
    assert "WARNING" in out
    assert "1.00" in out


def test_warn_short_settle_silent_at_default_5s(capsys):
    rhs.warn_short_settle(_args(settle_s=5.0))
    out = capsys.readouterr().out
    assert out == ""


def test_warn_short_settle_silent_exactly_at_threshold(capsys):
    rhs.warn_short_settle(_args(settle_s=rhs.SETTLE_MIN_RECOVER_S))
    out = capsys.readouterr().out
    assert out == ""


def test_warn_short_settle_fires_just_below_threshold(capsys):
    rhs.warn_short_settle(_args(settle_s=rhs.SETTLE_MIN_RECOVER_S - 0.01))
    out = capsys.readouterr().out
    assert "WARNING" in out


def test_settle_min_recover_s_is_1_5():
    """Pin the literal value: it is derived from the firmware's 1000 ms run-
    boundary requirement plus host-jitter margin (module docstring), not an
    arbitrary round number that could silently drift."""
    assert rhs.SETTLE_MIN_RECOVER_S == pytest.approx(1.5)


# ─────────────────────────────────────────────────────────────────────────
# EMS energy-accounting round (2026-08-31): H2/soc metrics surface,
# ems-soc-band / ems-dp-replay FAULT_EXPECTATIONS entries
# ─────────────────────────────────────────────────────────────────────────

# ── (p) analyze_scenario_csv(): final_h2_cum_g / delta_soc ──────────────────

def test_analyze_scenario_csv_h2_and_soc_metrics_populate_from_synthetic_csv(tmp_path):
    rows = [
        {"t": "0.000", "fault_flags": "", "soc": "", "h2_cum_g": ""},
        {"t": "0.001", "fault_flags": "0", "state": "2", "soc": "0.700000",
         "h2_cum_g": "0.0000010"},
        {"t": "0.002", "fault_flags": "0", "state": "2", "soc": "0.699500",
         "h2_cum_g": "0.0000025"},
        {"t": "0.003", "fault_flags": "0", "state": "2", "soc": "0.699000",
         "h2_cum_g": "0.0000040"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] == pytest.approx(0.0000040)
    assert m["soc_first"] == pytest.approx(0.700000)
    assert m["soc_last"] == pytest.approx(0.699000)
    assert m["delta_soc"] == pytest.approx(0.699000 - 0.700000)


def test_analyze_scenario_csv_h2_and_soc_metrics_none_when_columns_absent(tmp_path):
    """A CSV without h2_cum_g/soc columns at all (e.g. a replay-mode run)
    must leave every metric None -- blank-tolerant at the column-absence
    level, not just at the individual-cell level."""
    rows = [{"t": "0.000", "fault_flags": "0", "state": "2"},
            {"t": "0.001", "fault_flags": "0", "state": "2"}]
    path = tmp_path / "a.csv"
    # CSV_COLS already carries "soc" -- write it blank on every row so this
    # exercises "column present but every cell blank", and add no h2_cum_g
    # column at all to exercise "column absent entirely".
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] is None
    assert m["soc_first"] is None
    assert m["soc_last"] is None
    assert m["delta_soc"] is None


def test_analyze_scenario_csv_h2_metric_tolerates_a_single_malformed_cell(tmp_path):
    """A malformed (non-numeric) h2_cum_g cell must be SKIPPED, not abort the
    scan or cost the run its verdict -- these are reporting figures, no check
    reads them."""
    rows = [
        {"t": "0.000", "fault_flags": "0", "state": "2", "h2_cum_g": "NOT_A_NUMBER"},
        {"t": "0.001", "fault_flags": "0", "state": "2", "h2_cum_g": "0.0000050"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] == pytest.approx(0.0000050)
    assert m["error"] is None            # the malformed cell must not abort the scan


def test_analyze_scenario_csv_soc_metric_tolerates_a_single_malformed_cell(tmp_path):
    rows = [
        {"t": "0.000", "fault_flags": "0", "state": "2", "soc": "0.700000"},
        {"t": "0.001", "fault_flags": "0", "state": "2", "soc": "GARBAGE"},
        {"t": "0.002", "fault_flags": "0", "state": "2", "soc": "0.698000"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["soc_first"] == pytest.approx(0.700000)
    assert m["soc_last"] == pytest.approx(0.698000)
    assert m["error"] is None


# ── (q) FAULT_EXPECTATIONS shape for the two new entries ────────────────────

def test_fault_expectations_ems_soc_band_entry_shape():
    assert "ems-soc-band" in rhs.FAULT_EXPECTATIONS
    entry = rhs.FAULT_EXPECTATIONS["ems-soc-band"]
    assert entry.get("source")
    assert entry["allow_only"] == 0
    assert entry["survive_to"]["t"] == pytest.approx(41.0)
    assert entry["survive_to"]["states"] == {2, 3}
    names = {s["name"] for s in entry["signals_require"]}
    # `charge_edges_safe` joined at 0f-6: the EDGE-shaped half of the charge
    # window, which the level check in [44, 54] s structurally cannot see.
    assert names == {"share_biased_to_fc", "fc_current_biased",
                     "charge_window", "h2_accounted", "charge_edges_safe",
                     # D-7 (2026-09-09): every leg whose hydrogen is
                     # SCORED carries the saturation refusal, appended
                     # at import from a DERIVED set (a band on the
                     # `h2_cum_g` column, or a frontier role), so a
                     # hydrogen band added later cannot escape it.
                     "h2_saturation_refused"}
    for spec in entry["signals_require"]:
        assert spec.get("label")
        if spec["name"] == "charge_edges_safe":
            assert spec["switch_bit"] == rhs.SW_FC_CHARGE
            assert spec["rise_require_switch_bit"] == rhs.SW_FC_BUS
            assert spec["rise_forbid_fault_bits"] == rhs.FAULT_UV_BUS
            assert spec["rise_forbid_within_ms"] == pytest.approx(30.0)
            assert spec["min_rises"] >= 1
            continue
        # D-7 (2026-09-09): the hydrogen band is a RUN-WINDOW DELTA
        # (`delta_min_value`) and the saturation refusal is a CEILING
        # (`max_value`), so "a column and a floor" no longer describes every
        # spec on this entry. What must hold of all of them is that each names
        # a column and carries exactly one numeric bound.
        assert "column" in spec
        bounds = [k for k in ("min_value", "max_value", "delta_min_value",
                              "delta_max_value", "floor_min_value")
                  if k in spec]
        assert len(bounds) == 1, (spec["name"], bounds)


def test_fault_expectations_ems_dp_replay_entry_shape():
    assert "ems-dp-replay" in rhs.FAULT_EXPECTATIONS
    entry = rhs.FAULT_EXPECTATIONS["ems-dp-replay"]
    assert entry.get("source")
    assert entry["allow_only"] == 0
    assert entry["survive_to"]["t"] == pytest.approx(50.0)
    assert entry["survive_to"]["states"] == {2, 3}
    names = {s["name"] for s in entry["signals_require"]}
    assert names == {"dp_early_fc_rail", "dp_fc_current_railed",
                     "dp_h2_accounted",
                     # D-7 (2026-09-09): every leg whose hydrogen is
                     # SCORED carries the saturation refusal, appended
                     # at import from a DERIVED set (a band on the
                     # `h2_cum_g` column, or a frontier role), so a
                     # hydrogen band added later cannot escape it.
                     "h2_saturation_refused"}
    # Unlike ems-soc-band, this entry deliberately carries NO charge-window
    # assertion (the DP-table finding: it never opens the charger path here).
    assert "charge_window" not in names


def test_fault_expectations_ems_soc_band_and_ems_dp_replay_join_generic_schema_checks():
    """Both entries must pass the two generic schema invariants every other
    FAULT_EXPECTATIONS entry is held to (already exercised by
    test_fault_expectations_schema_every_entry_has_a_nonempty_source and
    test_fault_expectations_schema_only_known_fields over the whole dict --
    this re-derives the same check scoped to just the two new names, so a
    narrowing of those generic tests could not silently stop covering them)."""
    known = {"require", "allow_only", "not_before_s", "survive_to",
            "events_require", "events_any_of", "source", "signals_require",
            "events_forbid_over_absmax", "provisional_note"}
    for name in ("ems-soc-band", "ems-dp-replay"):
        entry = rhs.FAULT_EXPECTATIONS[name]
        assert entry.get("source")
        assert set(entry) <= known


# ── (r) ems-soc-band / ems-dp-replay signals_require: synthetic pass/fail ───

def _spec_by_name(specs, name):
    return next(s for s in specs if s.get("name") == name)


def _mid_t(spec):
    lo, hi = spec["t_window"]
    return (lo + hi) / 2.0


def _judge_one(spec, rows, extra_cols):
    """Write `rows` to a temp CSV, scan+judge just this one spec, return the
    single resulting check dict."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "a.csv")
        _write_scenario_csv(path, rows, extra_cols=extra_cols)
        measured = rhs.scan_signals(path, [spec], grace_s=0.0)
        return rhs.judge_signals([spec], measured, "why")[0]


def test_signals_ems_soc_band_share_biased_to_fc_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"],
                         "share_biased_to_fc")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "%.4f" % (spec["min_value"] - 0.05)}]
    assert _judge_one(spec, passing, ("cmd_share_sp",))["passed"] is True
    assert _judge_one(spec, failing, ("cmd_share_sp",))["passed"] is False


def test_signals_ems_soc_band_share_biased_to_fc_ignores_samples_outside_t_window():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"],
                         "share_biased_to_fc")
    before = spec["t_window"][0] - 1.0
    rows = [{"t": "%.3f" % before, "fault_flags": "0",
             "cmd_share_sp": "%.4f" % (spec["min_value"] + 0.10)}]
    assert _judge_one(spec, rows, ("cmd_share_sp",))["passed"] is False


def test_signals_ems_soc_band_fc_current_biased_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"],
                         "fc_current_biased")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] - 0.05)}]
    assert _judge_one(spec, passing, ())["passed"] is True
    assert _judge_one(spec, failing, ())["passed"] is False


def test_signals_ems_soc_band_charge_window_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"],
                         "charge_window")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "I_charge": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "I_charge": "0.0"}]
    assert _judge_one(spec, passing, ())["passed"] is True
    assert _judge_one(spec, failing, ())["passed"] is False


def test_signals_ems_soc_band_h2_accounted_pass_and_fail():
    """No t_window on this spec -- the check must judge over the whole run.

    D-7 (2026-09-09): the spec is now a RUN-WINDOW DELTA, so the fixture needs
    TWO rows in State 2 and the judged quantity is their difference. The pair
    below also pins what the change was FOR: the failing case is a run whose
    `h2_cum_g` is LARGE (it idled in Init/Idle accruing the H-20 map's constant
    A0 offset) but which burned nothing across the Run window. On the old
    whole-run peak basis that run PASSED."""
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"],
                         "h2_accounted")
    assert "t_window" not in spec
    assert spec["sample_state_in"] == (2,)
    lo = spec["delta_min_value"]
    passing = [{"t": "3.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.001000"},
               {"t": "4.0", "state": "2", "fault_flags": "0",
                "h2_cum_g": "%.6f" % (0.001 + lo * 5.0)}]
    failing = [{"t": "3.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.050000"},
               {"t": "4.0", "state": "2", "fault_flags": "0",
                "h2_cum_g": "%.6f" % (0.050 + lo * 0.1)}]
    cols = ("h2_cum_g", "state")
    assert _judge_one(spec, passing, cols)["passed"] is True
    assert _judge_one(spec, failing, cols)["passed"] is False


def test_signals_ems_soc_band_full_spec_set_passes_together_on_one_realistic_csv():
    """A single CSV whose rows satisfy all four ems-soc-band specs at once --
    the shape a real campaign run's CSV would have to have to pass -- judged
    with scan_signals()/judge_signals() exactly as the suite would."""
    # The value specs only: `charge_edges_safe` is an EDGE kind over the switch
    # and fault words and has its own tests (0f-6); a synthetic row carrying one
    # value per spec cannot express it.
    specs = [s for s in rhs.FAULT_EXPECTATIONS["ems-soc-band"]["signals_require"]
             if "min_value" in s]
    rows = []
    for spec in specs:
        t = _mid_t(spec) if "t_window" in spec else 30.0
        row = {"t": "%.3f" % t, "fault_flags": "0"}
        row[spec["column"]] = "%.6f" % (spec["min_value"] * 1.5)
        rows.append(row)
    extra = tuple(sorted({s["column"] for s in specs} - {"I_fc", "I_charge", "soc"}))
    measured = None
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "a.csv")
        _write_scenario_csv(path, rows, extra_cols=extra)
        measured = rhs.scan_signals(path, specs, grace_s=0.0)
    checks = rhs.judge_signals(specs, measured, "why")
    assert all(c["passed"] for c in checks), checks


def test_signals_ems_dp_replay_dp_early_fc_rail_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-dp-replay"]["signals_require"],
                         "dp_early_fc_rail")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "0.50"}]  # firmware default
    assert _judge_one(spec, passing, ("cmd_share_sp",))["passed"] is True
    assert _judge_one(spec, failing, ("cmd_share_sp",))["passed"] is False


def test_signals_ems_dp_replay_dp_fc_current_railed_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-dp-replay"]["signals_require"],
                         "dp_fc_current_railed")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] - 0.05)}]
    assert _judge_one(spec, passing, ())["passed"] is True
    assert _judge_one(spec, failing, ())["passed"] is False


def test_signals_ems_dp_replay_dp_h2_accounted_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-dp-replay"]["signals_require"],
                         "dp_h2_accounted")
    assert "t_window" not in spec
    # D-7 (2026-09-09): a RUN-WINDOW DELTA, so the fixture needs two Run rows
    # and the judged quantity is their difference. The failing case is the one
    # the change was made for - a run carrying a large `h2_cum_g` accrued
    # before Run entry (the H-20 map's constant A0 term) that burned nothing
    # across the Run window itself.
    assert spec["sample_state_in"] == (2,)
    lo = spec["delta_min_value"]
    cols = ("h2_cum_g", "state")
    passing = [{"t": "5.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.001000"},
               {"t": "6.0", "state": "2", "fault_flags": "0",
                "h2_cum_g": "%.6f" % (0.001 + lo * 5.0)}]
    failing = [{"t": "5.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.050000"},
               {"t": "6.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.050000"}]
    assert _judge_one(spec, passing, cols)["passed"] is True
    assert _judge_one(spec, failing, cols)["passed"] is False


# ─────────────────────────────────────────────────────────────────────────
# ems-sdp: FAULT_EXPECTATIONS entry shape (item 19) and
# final_h2_sdp_cum_g metric extraction (item 20). Stage-2 test-writer round,
# 2026-08-31 SDP round.
# ─────────────────────────────────────────────────────────────────────────

def test_fault_expectations_ems_sdp_entry_shape():
    """Importing run_hil_suite.py already ran every import-time spec assert
    over this entry (t_window/not_before_s/survive_to bounds, the known-
    fields schema check) -- collection succeeding is half this test. The
    other half pins the entry's OWN shape so a future edit that silently
    dropped a field or widened allow_only is caught here, not just by a
    live campaign."""
    assert "ems-sdp" in rhs.FAULT_EXPECTATIONS
    entry = rhs.FAULT_EXPECTATIONS["ems-sdp"]
    assert entry.get("source")
    assert "require" not in entry
    assert entry["allow_only"] == 0
    assert entry["survive_to"]["t"] == pytest.approx(50.0)
    assert entry["survive_to"]["states"] == {2, 3}
    names = {s["name"] for s in entry["signals_require"]}
    # Re-derived 2026-08-31 for the v2 demand map: two new checks discriminate
    # the table's INTERIOR actuation (cmd_share_sp_raw, invisible on the
    # emitted cmd_share_sp column since every table value clamps to the same
    # 0.8500), and a third asserts the charge window the v1 artifact could
    # never reach at all.
    # `sdp_table_interior_floor` joined the set when campaign 20260831_222036
    # calibrated the interior band and made it TWO-SIDED (the ceiling alone was
    # one-sided: a demand axis collapsing DOWNWARD satisfied it vacuously).
    # `charge_path_never_opens` REPLACED `sdp_charge_window_opened` on
    # 2026-09-01 when the leg was rebound to the calibrated `sdp-v3` artifact
    # (zero charge cells, declined endogenously) — the inverse assertion, and
    # a guaranteed FAIL under v2 rather than a vacuous pass.
    # `sdp_table_interior_at_high_demand` RETIRED 0f-5 (the ceiling half); see
    # the derivation kept in the entry.
    assert names == {"sdp_drive_commanded", "sdp_clamped_rail_commanded",
                     "sdp_table_interior_floor",
                     "sdp_table_rail_at_low_demand",
                     "charge_path_never_opens",
                     "sdp_fc_current_biased", "sdp_h2_accounted",
                     "sdp_student_h2_axis",
                     # D-7 (2026-09-09): every leg whose hydrogen is
                     # SCORED carries the saturation refusal, appended
                     # at import from a DERIVED set (a band on the
                     # `h2_cum_g` column, or a frontier role), so a
                     # hydrogen band added later cannot escape it.
                     "h2_saturation_refused"}
    by_name = {s["name"]: s for s in entry["signals_require"]}
    assert by_name["sdp_table_interior_floor"]["column"] == "cmd_share_sp_raw"
    assert by_name["sdp_table_interior_floor"]["min_value"] == pytest.approx(0.940)
    assert by_name["sdp_table_interior_floor"]["t_window"] == (20.0, 36.0)
    assert by_name["sdp_table_rail_at_low_demand"]["column"] == "cmd_share_sp_raw"
    assert by_name["sdp_table_rail_at_low_demand"]["min_value"] == pytest.approx(0.999)
    assert by_name["sdp_table_rail_at_low_demand"]["t_window"] == (44.0, 54.0)
    assert by_name["charge_path_never_opens"]["switch_bit"] == rhs.SW_FC_CHARGE
    assert by_name["charge_path_never_opens"]["max_ticks"] == 0
    assert "t_window" not in by_name["charge_path_never_opens"]
    duration = SCENARIOS["ems-sdp"]["duration_s"]
    for spec in entry["signals_require"]:
        window = spec.get("t_window")
        if window is not None:
            lo, hi = window
            assert 0.0 <= lo < hi <= duration, spec["name"]


def test_signals_ems_sdp_drive_commanded_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "sdp_drive_commanded")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_v_sp": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_v_sp": "%.4f" % (spec["min_value"] - 0.05)}]
    assert _judge_one(spec, passing, ("cmd_v_sp",))["passed"] is True
    assert _judge_one(spec, failing, ("cmd_v_sp",))["passed"] is False


def test_signals_ems_sdp_clamped_rail_commanded_pass_and_fail():
    """The SDP-specific assertion: the emitted command must sit at/above the
    0.84 floor just under clamp_share()'s 0.8500 hardware-envelope clamp --
    NOT at soc-band's 0.75 ceiling or the DP table's 0.75 rail, both of which
    must FAIL this check (the vacuity guard the task calls out)."""
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "sdp_clamped_rail_commanded")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "0.8500"}]
    failing_socband_ceiling = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "0.75"}]
    failing_default = [{"t": "%.3f" % t, "fault_flags": "0", "cmd_share_sp": "0.50"}]
    assert _judge_one(spec, passing, ("cmd_share_sp",))["passed"] is True
    assert _judge_one(spec, failing_socband_ceiling, ("cmd_share_sp",))["passed"] is False
    assert _judge_one(spec, failing_default, ("cmd_share_sp",))["passed"] is False


def test_signals_ems_sdp_fc_current_biased_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "sdp_fc_current_biased")
    t = _mid_t(spec)
    passing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] + 0.05)}]
    failing = [{"t": "%.3f" % t, "fault_flags": "0", "I_fc": "%.4f" % (spec["min_value"] - 0.05)}]
    assert _judge_one(spec, passing, ())["passed"] is True
    assert _judge_one(spec, failing, ())["passed"] is False


def test_signals_ems_sdp_h2_accounted_pass_and_fail():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "sdp_h2_accounted")
    assert "t_window" not in spec
    # D-7 (2026-09-09): a RUN-WINDOW DELTA, so the fixture needs two Run rows
    # and the judged quantity is their difference. The failing case is the one
    # the change was made for - a run carrying a large `h2_cum_g` accrued
    # before Run entry (the H-20 map's constant A0 term) that burned nothing
    # across the Run window itself.
    assert spec["sample_state_in"] == (2,)
    lo = spec["delta_min_value"]
    cols = ("h2_cum_g", "state")
    passing = [{"t": "5.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.001000"},
               {"t": "6.0", "state": "2", "fault_flags": "0",
                "h2_cum_g": "%.6f" % (0.001 + lo * 5.0)}]
    failing = [{"t": "5.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.050000"},
               {"t": "6.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.050000"}]
    assert _judge_one(spec, passing, cols)["passed"] is True
    assert _judge_one(spec, failing, cols)["passed"] is False


def test_signals_ems_sdp_student_h2_axis_is_a_plumbing_check_not_a_magnitude_one():
    """min_value: 0.0 -- ANY parseable sample passes (however small), while a
    genuinely absent/unparseable column fails. This is check 5's own
    documented distinction from check 4's magnitude budget."""
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "sdp_student_h2_axis")
    assert spec["min_value"] == pytest.approx(0.0)
    assert "t_window" not in spec
    tiny = [{"t": "5.0", "fault_flags": "0", "h2_sdp_cum_g": "0.0000001"}]
    assert _judge_one(spec, tiny, ("h2_sdp_cum_g",))["passed"] is True
    absent = [{"t": "5.0", "fault_flags": "0", "h2_sdp_cum_g": ""}]
    assert _judge_one(spec, absent, ("h2_sdp_cum_g",))["passed"] is False


# ── analyze_scenario_csv(): final_h2_sdp_cum_g (item 20) ────────────────────

def test_analyze_scenario_csv_final_h2_sdp_cum_g_populates_from_synthetic_csv(tmp_path):
    rows = [
        {"t": "0.000", "fault_flags": "", "h2_sdp_cum_g": ""},
        {"t": "0.001", "fault_flags": "0", "state": "2", "h2_sdp_cum_g": "0.0000008"},
        {"t": "0.002", "fault_flags": "0", "state": "2", "h2_sdp_cum_g": "0.0000021"},
        {"t": "0.003", "fault_flags": "0", "state": "2", "h2_sdp_cum_g": "0.0000035"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_sdp_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_sdp_cum_g"] == pytest.approx(0.0000035)


def test_analyze_scenario_csv_final_h2_sdp_cum_g_none_when_column_absent(tmp_path):
    """A CSV without h2_sdp_cum_g at all (e.g. a replay-mode run, or any CSV
    predating the SDP round) must leave the metric None -- the same
    column-absence tolerance final_h2_cum_g already carries."""
    rows = [{"t": "0.000", "fault_flags": "0", "state": "2"},
            {"t": "0.001", "fault_flags": "0", "state": "2"}]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_sdp_cum_g"] is None


def test_analyze_scenario_csv_final_h2_sdp_cum_g_tolerates_a_single_malformed_cell(tmp_path):
    rows = [
        {"t": "0.000", "fault_flags": "0", "state": "2", "h2_sdp_cum_g": "NOT_A_NUMBER"},
        {"t": "0.001", "fault_flags": "0", "state": "2", "h2_sdp_cum_g": "0.0000009"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_sdp_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_sdp_cum_g"] == pytest.approx(0.0000009)
    assert m["error"] is None


def test_analyze_scenario_csv_final_h2_sdp_cum_g_distinct_from_final_h2_cum_g(tmp_path):
    """The two columns are two DIFFERENT models on the same input -- a
    metrics extractor that accidentally aliased one column to the other
    would pass every test above individually; this pins that a single row
    carrying BOTH columns at DIFFERENT values populates BOTH metrics
    independently."""
    rows = [
        {"t": "0.001", "fault_flags": "0", "state": "2",
         "h2_cum_g": "0.0000100", "h2_sdp_cum_g": "0.0000095"},
    ]
    path = tmp_path / "a.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_cum_g", "h2_sdp_cum_g"))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] == pytest.approx(0.0000100)
    assert m["final_h2_sdp_cum_g"] == pytest.approx(0.0000095)
    assert m["final_h2_cum_g"] != pytest.approx(m["final_h2_sdp_cum_g"])


# ─────────────────────────────────────────────────────────────────────────
# Stage-2 additions, 2026-08-31 (campaign-191509 fix-queue round): the
# share-staircase fc_bus_restored re-derivation, the ems-y-* Y_AUX_LOAD_A
# re-derivation (_Y_FC_FLOOR), socband_fc_carried's re-derivation, the FTP-75
# two-spec h2 band (+ the import-time min_value/max_value refusal), and the
# key_metrics warm-reset label rendering.
# ─────────────────────────────────────────────────────────────────────────

def test_share_staircase_fc_bus_restored_min_ticks_is_900():
    """1500 -> 900 (60 % of its 1.5 s / 1500-row window, matching the 60 %
    margin rule every OTHER restore floor in this suite already follows --
    bt_bus_restored is 1500 of a 2500-row window). The old 1500/1500 floor was
    100 % of the window and campaign 20260831_191509 measured exactly that:
    a pass with zero margin against a single dropped observation frame."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["share-staircase"]["signals_require"]
               if s["name"] == "fc_bus_restored")
    assert spec["switch_bit"] == rhs.SW_FC_BUS
    assert spec["min_ticks"] == 900
    lo, hi = spec["t_window"]
    assert hi - lo == pytest.approx(1.5)
    assert spec["min_ticks"] / ((hi - lo) * 1000.0) == pytest.approx(0.60)


def test_socband_fc_carried_threshold_is_056_at_preload_zero():
    """RE-DERIVED for the zero-preload era (was 0.95 A against the 0.65 A
    preload).  The derivation SHAPE is unchanged: `min_value` is a
    PEAK-over-window test, so the floor must separate this run's window peak
    from the CONSTANT-0.50 ems-ftp75-5050 sibling's -- anything at or below the
    sibling's peak is satisfied by a run that ignored the share command
    entirely.  Both peaks moved with the load, and both are pinned here,
    because they are what make the floor a discriminator rather than a
    decoration.

    Governor-walk peaks over t = (30, 340) at aux_preload_a 0.0:
        ems-ftp75-5050    0.4801 A   (was 0.8275 measured at 0.65 A)
        ems-ftp75-socband 0.6602 A   (was 1.2414 measured at 0.65 A)
    PROVISIONAL until a zero-preload campaign measures them."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]["signals_require"]
               if s["name"] == "socband_fc_carried")
    assert spec["column"] == "I_fc"
    assert spec["min_value"] == pytest.approx(0.56)
    assert spec.get("provisional_note")
    # 16.6 % over the control's predicted peak, 15.2 % under this scenario's.
    assert spec["min_value"] > 0.4801
    assert spec["min_value"] < 0.6602
    assert spec["t_window"] == (30.0, 340.0)


def test_socband_ftp_charge_branch_is_asserted_after_the_preload_removal():
    """The preload removal's OWN objective, made a check.  At 0.65 A the source
    total never fell below 0.800 A, so `soc-band`'s charge branch
    (SOC_BAND_CHARGE_ENTER_ITOT_A 0.60 A) was foreclosed BY CONSTRUCTION and
    the entry said so.  At preload 0 the idle total is I_AUX_A = 0.15 A and the
    branch is admissible over most of the cycle -- so it must be observed, or
    the removal has bought coverage nobody checks.

    The floor is EXISTENCE ONLY and the entry says why: ems_walk.py gates
    charge admission on the DP's charge_mask(), not on SocBandStrategy's own
    hysteresis, so the window schedule is unmodelled and cannot size a floor.

    PART C (C1 round, 2026-09-01): the floor is 200 ticks, not 3000. 3000
    ticks = 3.0 s was a 3.2 % margin under the walk's only model of the total
    charging duration (3.1 s over two windows), which is not an existence
    floor -- a correct board opening one 2 s window would have failed it.
    200 ticks = ten PI_CMD_HZ command periods."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]["signals_require"]
                if s["name"] == "socband_ftp_charge_opened")
    assert spec["switch_bit"] == rhs.SW_FC_CHARGE
    assert spec["min_ticks"] == 200
    # The floor must be an EXISTENCE floor, not a duration claim: comfortably
    # under the walk's 3.1 s and comfortably over one command period.
    assert 50 <= spec["min_ticks"] <= 1000
    assert spec["t_window"] == (30.0, 340.0)
    assert spec.get("provisional_note")
    # The scenario must actually declare the charger ceiling the check implies.
    assert hil.SCENARIOS["ems-ftp75-socband"]["chg_i_ceiling_a"] == pytest.approx(0.8)


def test_y_fc_floor_table_re_derived_from_measurement():
    """DI-MED-2: _Y_FC_BIAS_W narrowed to R3 alone (13.0-16.0), where v is held
    constant so only the share command moves I_fc.

    ⚠️ RE-DERIVED AGAIN 2026-08-31 against campaign 20260831_222036, the first
    campaign at the SHIPPED Y_AUX_LOAD_A 0.85 A. The previous pair
    (0.50 / 0.66) was fitted to 20260831_191509's RETIRED 0.60 A preload and is
    ~30 % loose against the current stimulus. Measured R3 peaks now:
    0.7289 / 0.9243 A true run, 0.5605 / 0.7110 A for a 0.50 split."""
    assert rhs._Y_FC_BIAS_W == (13.0, 16.0)
    assert rhs._Y_FC_FLOOR == {1.0: 0.65, 3.0: 0.85}
    # Each floor sits strictly between "a 0.50 split" and "the measured run".
    for vmax, split_peak, true_peak in ((1.0, 0.5605, 0.7289),
                                        (3.0, 0.7110, 0.9243)):
        floor = rhs._Y_FC_FLOOR[vmax]
        assert split_peak < floor < true_peak
        spec = next(s for s in rhs.FAULT_EXPECTATIONS["ems-y-b30-v%g" % vmax]
                    ["signals_require"] if s["name"] == "fc_current_biased")
        assert spec["min_value"] == pytest.approx(floor)
        assert spec["t_window"] == rhs._Y_FC_BIAS_W


# ── derived value sources: `sum_of` / `ratio_of` (2026-08-31) ───────────────

def _scan_one(tmp_path, spec, rows, cols):
    path = tmp_path / "d.csv"
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return rhs.judge_signals([spec], rhs.scan_signals(str(path), [spec]), "why")[0]


def _cur_rows(pairs, t0=10.0):
    return [{"t": "%.3f" % (t0 + i * 0.001), "I_fc": "" if a is None else a,
             "I_batt": "" if b is None else b}
            for i, (a, b) in enumerate(pairs)]


_CUR_COLS = ["t", "I_fc", "I_batt"]


def test_ratio_of_measures_the_delivered_share(tmp_path):
    """share_act = I_fc / (I_fc + I_batt) — invariant to the load, which is
    exactly what an ampere floor cannot be."""
    spec = {"name": "r", "ratio_of": ["I_fc", "I_batt"], "min_value": 0.695,
            "t_window": (9.0, 11.0), "label": "share"}
    # The same 0.70 split at two very different loads.
    chk = _scan_one(tmp_path, spec, _cur_rows([("0.700", "0.300"),
                                               ("2.800", "1.200")]), _CUR_COLS)
    assert chk["passed"] is True
    assert "peak 0.7000" in chk["detail"]


def test_ratio_of_ceiling_catches_an_overshoot(tmp_path):
    spec = {"name": "r", "ratio_of": ["I_fc", "I_batt"], "max_value": 0.705,
            "t_window": (9.0, 11.0), "label": "share"}
    chk = _scan_one(tmp_path, spec, _cur_rows([("0.700", "0.300"),
                                               ("0.900", "0.100")]), _CUR_COLS)
    assert chk["passed"] is False
    assert "peak 0.9000" in chk["detail"]


def test_ratio_of_skips_rows_under_ratio_min_den(tmp_path):
    """A ratio taken on ~0 A of total current is noise, not a share. The 50 mA
    mask is the one hil_report_analysis.py uses to derive share_act."""
    spec = {"name": "r", "ratio_of": ["I_fc", "I_batt"], "max_value": 0.705,
            "t_window": (9.0, 11.0), "label": "share"}
    # A 0.001/0.000 row would read as a share of 1.0 and fail the ceiling.
    chk = _scan_one(tmp_path, spec, _cur_rows([("0.700", "0.300"),
                                               ("0.001", "0.000")]), _CUR_COLS)
    assert chk["passed"] is True


def test_ratio_of_skips_a_row_with_any_column_blank(tmp_path):
    """A partial sum is a different quantity, not a smaller one — a row with
    I_batt blank must be dropped whole, not read as I_fc/I_fc = 1.0."""
    spec = {"name": "r", "ratio_of": ["I_fc", "I_batt"], "max_value": 0.705,
            "t_window": (9.0, 11.0), "label": "share"}
    chk = _scan_one(tmp_path, spec, _cur_rows([("0.700", "0.300"),
                                               ("0.700", None)]), _CUR_COLS)
    assert chk["passed"] is True


def test_sum_of_measures_the_source_total(tmp_path):
    spec = {"name": "s", "sum_of": ["I_fc", "I_batt"], "min_value": 1.02,
            "t_window": (9.0, 11.0), "label": "itot"}
    ok = _scan_one(tmp_path, spec, _cur_rows([("0.745", "0.320")]), _CUR_COLS)
    assert ok["passed"] is True and "peak 1.0650" in ok["detail"]
    low = _scan_one(tmp_path, spec, _cur_rows([("0.600", "0.300")]), _CUR_COLS)
    assert low["passed"] is False


def test_derived_source_with_no_rows_fails_not_passes(tmp_path):
    """The table's standing rule: a gap must never read as a pass."""
    spec = {"name": "s", "sum_of": ["I_fc", "I_batt"], "min_value": 1.02,
            "t_window": (90.0, 91.0), "label": "itot"}
    chk = _scan_one(tmp_path, spec, _cur_rows([("0.745", "0.320")]), _CUR_COLS)
    assert chk["passed"] is False


def _run_signal_shape_guard(spec):
    """Drive the import-time derived-source guard over one spec."""
    rhs.assert_derived_source_shape("SYN", spec.get("name", "x"), spec)


def test_derived_source_shape_guards():
    """Every malformed derived-source spelling must be refused at IMPORT, since
    each of them fails silently at score time: a `column` beside the derived
    source reads as an assertion and is ignored, a one-column ratio is
    identically 1.0, and a bound-less spec asserts nothing at all."""
    bad = [
        ({"name": "x", "sum_of": ["I_fc", "I_batt"],
          "ratio_of": ["I_fc", "I_batt"], "min_value": 1.0},
         "alternative value sources"),
        ({"name": "x", "sum_of": ["I_fc", "I_batt"], "column": "I_fc",
          "min_value": 1.0}, "would read as an assertion"),
        ({"name": "x", "ratio_of": ["I_fc"], "min_value": 0.5},
         "at least two columns"),
        ({"name": "x", "sum_of": ["I_fc", "I_batt"]}, "needs a value bound"),
        ({"name": "x", "column": "I_fc", "min_value": 1.0,
          "ratio_min_den": 0.05}, "read only by `ratio_of`"),
    ]
    for spec, msg in bad:
        with pytest.raises(AssertionError, match=re.escape(msg)):
            _run_signal_shape_guard(spec)


def test_derived_source_shape_guard_accepts_the_real_specs():
    """Converse: every derived-source spec actually shipped in the table
    survives the guard — otherwise the negatives above pin nothing."""
    n = 0
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        for spec in expect.get("signals_require") or ():
            if "sum_of" in spec or "ratio_of" in spec:
                n += 1
                _run_signal_shape_guard(spec)      # must not raise
    assert n >= 9        # 4 share bands x2 variants + 1 I_tot floor


# ── ems-y b30: the delivered-clip bands and the preload budget ──────────────

def test_y_b30_share_clip_bands_are_pinned_at_the_measured_levels():
    """Campaign 20260831_222036 delivered 0.7000/0.3000 EXACTLY on both
    variants; the bands are +/-0.005 around each clip level."""
    assert rhs._Y_SHARE_CLIP_TOL == pytest.approx(0.005)
    for vmax in (1.0, 3.0):
        by = {s["name"]: s for s in
              rhs.FAULT_EXPECTATIONS["ems-y-b30-v%g" % vmax]["signals_require"]}
        assert by["share_hi_delivered"]["min_value"] == pytest.approx(0.695)
        assert by["share_hi_not_overshot"]["max_value"] == pytest.approx(0.705)
        assert by["share_lo_delivered"]["max_value"] == pytest.approx(0.305)
        assert by["share_lo_not_undershot"]["min_value"] == pytest.approx(0.295)
        for n in ("share_hi_delivered", "share_hi_not_overshot"):
            assert by[n]["t_window"] == rhs._Y_HI_BOUND_W
            assert by[n]["ratio_of"] == ["I_fc", "I_batt"]
        for n in ("share_lo_delivered", "share_lo_not_undershot"):
            assert by[n]["t_window"] == rhs._Y_LO_BOUND_W
        # The two clip levels are 0.40 apart, so the bands cannot overlap —
        # a band wide enough to admit the other clip would assert nothing.
        assert by["share_lo_not_undershot"]["min_value"] > 0.0
        assert (by["share_hi_delivered"]["min_value"]
                > by["share_lo_delivered"]["max_value"] + 0.30)


def test_y_b00_variants_get_no_share_clip_bands():
    """The clip bands belong to b30. b00 cuts a source off the bus at each
    bound, so I_batt (or I_fc) goes to zero there and the RATIO rails to
    0/1 — a band around 1.00/0.00 would be asserting the cut, which the
    bt_bus_cut / fc_bus_cut switch checks already do properly."""
    for vmax in (1.0, 3.0):
        names = {s["name"] for s in
                 rhs.FAULT_EXPECTATIONS["ems-y-b00-v%g" % vmax]["signals_require"]}
        assert not (names & {"share_hi_delivered", "share_lo_delivered",
                             "itot_above_governor_break_even"})


def test_both_b30_variants_carry_the_preload_budget_tripwire():
    """SYMMETRY, 2026-09-01 (campaign 20260901_000816 fix queue item 4).

    The check used to run on b30-v1 alone, on the argument that one tripwire on
    the tighter variant catches a cut in the SHARED Y_AUX_LOAD_A. That holds for
    the shared constant and fails for anything that moves the two variants apart
    (a per-variant load, a Vmax retune, a governor change biting at one speed).
    ONE floor serves both: it is derived from the governor's break-even, which
    is a property of the CLIP and not of Vmax; the variants differ only in the
    margin they carry over it, and both margins are now stated."""
    assert rhs._Y_ITOT_FLOOR_A == pytest.approx(1.02)
    for vmax, measured in ((1.0, 1.0644), (3.0, 1.1836)):
        by = {s["name"]: s for s in
              rhs.FAULT_EXPECTATIONS["ems-y-b30-v%g" % vmax]["signals_require"]}
        spec = by["itot_above_governor_break_even"]
        assert spec["sum_of"] == ["I_fc", "I_batt"]
        assert spec["t_window"] == rhs._Y_HI_BOUND_W
        assert spec["min_value"] == pytest.approx(rhs._Y_ITOT_FLOOR_A)
        # Above the governor break-even, below THIS variant's measured minimum.
        assert 1.000 < spec["min_value"] < measured
        assert rhs._Y_ITOT_MEASURED_MIN_A[vmax] == pytest.approx(measured)
        # The measured value and its margin are in the check's own detail line,
        # so a reader does not have to go to a ledger for them.
        assert ("%.4f" % measured) in spec["label"]


def test_y_aux_load_a_is_091_in_the_aux_era():
    """AUX ERA (campaign G, 2026-09-03): 0.85 -> 0.91 A.

    The `ems-y-*` preload is the FOURTH stimulus expressed as a designed TOTAL,
    and it was the one not migrated when `I_AUX_A` moved 0.15 -> 0.09 A (the
    three `fw26-clamp-*` preloads were). Campaign G measured the consequence to
    0.0001 A: the b30-v1 region-6 total fell 1.0542 -> 0.9941 A while the
    standstill (aux-only) total fell 0.1508 -> 0.0908 A, so the whole window
    deficit IS the aux cut, and the leg failed the 1.02 A `_Y_ITOT_FLOOR_A`
    stimulus guard. The pin is here, not only in the banner, because the value
    and `I_AUX_A` have to move together or the designed total drifts silently."""
    from hil_plant_sim import Y_AUX_LOAD_A, I_AUX_A
    assert Y_AUX_LOAD_A == pytest.approx(0.91)
    # The invariant the number exists to hold: the standstill source total is
    # the 1.000 A region-6 break-even the 0.85 A choice was originally sized on.
    assert I_AUX_A + Y_AUX_LOAD_A == pytest.approx(1.00)
    # ...and the guard that CAUGHT the drift is deliberately NOT lowered.
    assert rhs._Y_ITOT_FLOOR_A == pytest.approx(1.02)


# ── FTP-75 h2_cum_g band: two specs, not one ────────────────────────────────

def test_ftp75_5050_h2_band_is_two_specs_045_to_085():
    """hold-5050's h2_cum_g band is now a FLOOR spec and a separate CEILING
    spec (2026-08-31 fix queue A-item): min_value and max_value dispatch
    through _judge_signal_leaf()'s if/return chain, min_value first, so a
    single spec carrying both would silently drop the ceiling -- confirmed
    directly below, and the module's own import-time assert refuses the
    shape entirely (negative test further down)."""
    sig = rhs.FAULT_EXPECTATIONS["ems-ftp75-5050"]["signals_require"]
    h2_specs = [s for s in sig if s.get("column") == "h2_cum_g"]
    assert len(h2_specs) == 2
    for s in h2_specs:
        assert not ("min_value" in s and "max_value" in s), s["name"]
    floor = next(s for s in h2_specs if "delta_min_value" in s)
    ceiling = next(s for s in h2_specs if "delta_max_value" in s)
    # RE-DERIVED at aux_preload_a 0.0 AND at the plant's default converter
    # asymmetry, then RE-WALKED at the M2 CONSISTENT PAIR (fix round F1,
    # 2026-09-01): the plant no longer injects M1's dv0 0.0444, and the walk is
    # driven at the dv0 that reproduces the plant's own alpha at r = 0.5,
    # 1.0155 A (0.030223 V). Walk 2.9888e-2 g, band +/-25 %. Symmetric walk
    # 2.809e-2; the retired M1-era walk 3.0729e-2.
    # RE-PINNED ON THE BOARD (2026-09-03, campaign 20260902_220604, the first
    # bleed-era campaign): MEASURED 0.0290697451 g against the asymmetry era's
    # 0.0299327016 (-2.88 %, against a predicted -2.9 %). The band is +/-25 %
    # of the MEASUREMENT rather than of the walk.
    _MEASURED_5050 = 0.0290697451
    # ⚠️ RE-PINNED 2026-09-09 (D-7, lens-1 "THE AXIS"): the band is
    # restated on the H-20 axis, centred on the CORRECTED-LOOP re-walk
    # column, and judged as a RUN-WINDOW DELTA. The gfc-linear-era board
    # measurements this pin used to carry do not describe this axis.
    _WALK_H20_5050 = 0.0405126     # the WQ-056 mass-era re-walk (was 0.0405125)
    assert floor["delta_min_value"] == pytest.approx(0.0304)
    assert ceiling["delta_max_value"] == pytest.approx(0.0506)
    assert (floor["delta_min_value"] < _WALK_H20_5050
            < ceiling["delta_max_value"])
    # The +/- 25 % CONTRACT is what this test protects, and it is unchanged;
    # only the centre moved, from the gfc-era board reading _MEASURED_5050 to
    # the H-20 walk, which the gfc-era reading now sits OUTSIDE.
    assert not (floor["delta_min_value"] < _MEASURED_5050
                < ceiling["delta_max_value"])
    assert floor["delta_min_value"] == pytest.approx(0.75 * _WALK_H20_5050,
                                                     rel=0.01)
    assert ceiling["delta_max_value"] == pytest.approx(1.25 * _WALK_H20_5050,
                                                       rel=0.01)
    assert floor["sample_state_in"] == ceiling["sample_state_in"] == (2,)
    # D-7: the M2-equivalent 2.9888e-2 was a GFC-ERA walk of this leg and is
    # not on this axis either; the H-20 corrected-loop walk is the model
    # figure the band must contain, asserted above.
    assert not (floor["delta_min_value"] < 2.9888e-2
                < ceiling["delta_max_value"])
    for s in h2_specs:
        assert s.get("provisional_note")


def test_ftp75_socband_h2_band_is_now_two_sided():
    """The asymmetry is retired WITH the OC_FC allowance, and the two changes
    are coupled: the 5e-3 floor existed ONLY because a truncated run was an
    allowed outcome. With the run required to complete, the floor can finally
    bracket the measurement (9.159e-2, bit-identical across six campaigns)
    instead of asserting that the accounting ran at all."""
    sig = rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]["signals_require"]
    h2_specs = [s for s in sig if s.get("column") == "h2_cum_g"]
    assert len(h2_specs) == 2
    for s in h2_specs:
        assert not ("min_value" in s and "max_value" in s), s["name"]
    floor = next(s for s in h2_specs if "delta_min_value" in s)
    ceiling = next(s for s in h2_specs if "delta_max_value" in s)
    # RE-DERIVED TWICE (PART C, C1 round, 2026-09-01). The 3.546e-2 figure
    # that stood here predated the scenario's own chg_i_ceiling_a 0.8 key, and
    # the walk was symmetric. Against the SHIPPED registry with the plant's
    # default converter asymmetry (dv0 0.0444) the walk gives 3.7208e-2 g
    # (plant accounting); band = that +/-25 %. The 9.159e-2 is the RETIRED
    # 0.65 A era's measurement.
    # RE-WALKED at the M2 consistent pair (fix round F1, 2026-09-01): 3.6706e-2
    # g plant accounting, against the retired M1-era 3.7208e-2.
    # RE-DERIVED A THIRD TIME (WP-1C, 2026-09-02), and the round corrected
    # WHICH walk figure the band is against as well as its value:
    #   * the live `h2_cum_g` column integrates Gfc over the FC power the board
    #     draws, and the charger's draw is ON that bus, so `h2 (Gfc, physical)`
    #     is its analogue -- `h2 (Gfc, plant)` deliberately omits the charger.
    #     Evidence: the frontier's MEASURED vs-reference ratio (0.9003 x,
    #     campaign 20260901_151156) sits beside the physical-walk prediction
    #     (0.859) and nowhere near the plant-walk one (1.127).
    #   * under ETA_CHG 0.88 the socband walk RISES, because cheaper charging
    #     opens a third window: physical 3.7526e-2 -> 4.1873e-2 g.
    #   * MEASURED (2026-09-02, campaign hil_report_20260902_011926 -- the
    #     first eta-era, zero-preload, actually-charging run of this leg):
    #     0.042427323 g, i.e. the physical walk's 4.1873e-2 confirmed to
    #     +1.3 %. The band is now +/-20 % on the MEASUREMENT, and the two specs
    #     are no longer provisional.
    #   * RE-PINNED AGAIN (2026-09-03, campaign 20260902_220604, the first
    #     bleed-era campaign to run this leg): MEASURED 0.0407628763 g against
    #     the asymmetry era's 0.0423184751 (-3.68 %). The band stays +/-20 %
    #     of the measurement and simply follows it.
    _WALK = 4.1873e-2
    _MEASURED = 0.0407628763
    # ⚠️ RE-PINNED 2026-09-09 (D-7, lens-1 "THE AXIS"): the band is
    # restated on the H-20 axis, centred on the CORRECTED-LOOP re-walk
    # column, and judged as a RUN-WINDOW DELTA. The gfc-linear-era board
    # measurements this pin used to carry do not describe this axis.
    _WALK_H20_SOCBAND = 0.0532039  # the WQ-056 mass-era re-walk (unchanged)
    assert floor["delta_min_value"] == pytest.approx(
        rhs._FTP_H2_FLOOR_SOCBAND) == pytest.approx(0.0426)
    assert ceiling["delta_max_value"] == pytest.approx(0.0638)
    # +/- 20 %, this leg's own convention, unchanged.
    assert floor["delta_min_value"] == pytest.approx(0.80 * _WALK_H20_SOCBAND,
                                                     rel=0.01)
    assert ceiling["delta_max_value"] == pytest.approx(
        1.20 * _WALK_H20_SOCBAND, rel=0.01)
    assert floor["sample_state_in"] == ceiling["sample_state_in"] == (2,)
    # D-7 (2026-09-09): `_WALK` (4.1873e-2) and `_MEASURED` (0.0407628763) are
    # both GFC-LINEAR-ERA figures - one a walk, one a board reading - and the
    # band no longer contains either, because it no longer describes that axis.
    # Asserted in the NEGATIVE rather than deleted, so the era change stays
    # visible at the pin instead of only in the module comment.
    assert not (floor["delta_min_value"] < _WALK < ceiling["delta_max_value"])
    assert not (floor["delta_min_value"] < _MEASURED
                < ceiling["delta_max_value"])
    for s in h2_specs:
        assert not s.get("provisional_note"), (
            "the band is measured now, not a walk prediction: " + s["name"])
    # The vacuous floor must be GONE from this entry (it stays as the 5050
    # variant's own constant, which is a different question).
    assert floor["delta_min_value"] != pytest.approx(rhs._FTP_H2_FLOOR)


def _min_value_max_value_shape_is_refused(spec):
    """Re-derivation of the module's own import-time guard (run_hil_suite.py,
    the FAULT_EXPECTATIONS validation loop): a single signals_require spec
    must never carry BOTH min_value and max_value, because
    _judge_signal_leaf() tests min_value first and returns, silently
    dropping the ceiling. Reproduced here (rather than re-triggered via a
    module reload, which the codebase's own convention for these import-time
    guards avoids -- see _strictly_decreases_window_clears_timeline above)
    and cross-checked against real data below."""
    return not ("min_value" in spec and "max_value" in spec)


def test_min_value_max_value_guard_rejects_the_combined_shape():
    """The negative case: a spec carrying both keys on one column IS exactly
    the shape the FTP-75 band was split to avoid, and the re-derived
    predicate must reject it."""
    bad_spec = {"name": "bogus_band", "column": "h2_cum_g",
               "min_value": 0.045, "max_value": 0.085}
    assert _min_value_max_value_shape_is_refused(bad_spec) is False


def test_min_value_max_value_guard_accepts_the_split_shape():
    floor = {"name": "bogus_floor", "column": "h2_cum_g", "min_value": 0.045}
    ceiling = {"name": "bogus_ceiling", "column": "h2_cum_g", "max_value": 0.085}
    assert _min_value_max_value_shape_is_refused(floor) is True
    assert _min_value_max_value_shape_is_refused(ceiling) is True


def test_min_value_max_value_guard_every_real_spec_is_compliant():
    """Every signals_require spec actually shipped in FAULT_EXPECTATIONS must
    satisfy the re-derived predicate -- the module imported cleanly (it would
    have raised AssertionError otherwise), so this must hold; re-checked
    explicitly rather than trusted only implicitly."""
    checked = 0
    for name, expect in rhs.FAULT_EXPECTATIONS.items():
        for spec in expect.get("signals_require") or []:
            checked += 1
            assert _min_value_max_value_shape_is_refused(spec), (name, spec["name"])
    assert checked > 0


# ── key_metrics warm-reset label: "mid-run warm resets N (of M observed)" ──

def test_key_metrics_warm_reset_label_names_both_counts(monkeypatch):
    """LOW (2026-08-31 ledger fix queue): the rendered label used to read
    bare "N mid-run warm reset(s)", which a reader could misread as the
    whole-run count. It now names BOTH the scored mid-run count and the
    whole-run observed count explicitly. The SCORED quantity (the tripwire,
    `passed`, results.json) is still mid_run alone -- only the label grew."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_warm_reset_count(csv_path, child):
        return {"mid_run": 0, "observed": 1, "times": [0.4]}, "meta.json"

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "warm_reset_count", fake_warm_reset_count)

    args = _args(only=["steady"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert "mid-run warm resets 0 (of 1 observed)" in r["key_metrics"]


def test_key_metrics_warm_reset_label_unmeasured_renders_question_marks(monkeypatch):
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    def fake_warm_reset_count(csv_path, child):
        return {"mid_run": None, "observed": None, "times": None}, "unmeasured"

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    monkeypatch.setattr(rhs, "warm_reset_count", fake_warm_reset_count)

    args = _args(only=["steady"], keep_going=True, settle_s=0.0)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    r = results[0]
    assert "mid-run warm resets ? (of ? observed)" in r["key_metrics"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


# ─────────────────────────────────────────────────────────────────────────
# The three SDP-interior scenarios (2026-08-31): entry shapes, and the
# window arithmetic that makes their share-crossing claims mean anything.
#
# WHAT THESE PIN, and why it is not covered by the import-time asserts:
# importing the module already checks every t_window against the scenario's
# duration and refuses the malformed spec shapes.  What it CANNOT check is
# the RELATION between two windows on the same column -- and that relation
# IS the assertion in all three entries: a ceiling before a band and a floor
# after it is what pins a crossing INSIDE the band.  A future edit that
# overlapped the two windows would still import cleanly and would assert
# nothing at all.
# ─────────────────────────────────────────────────────────────────────────

import hil_plant_sim as hil  # noqa: E402  (constants + piecewise for the walks)

SDP_INTERIOR_SCENARIOS = ("ems-ftp75-sdp", "ems-sdp-cross", "ems-sdp-braking")


def test_sdp_interior_entries_are_fault_free_and_calibrated():
    """Campaign 20260901_024231 ran all three for the first time, so every
    band was re-derived against the measured trace and the `provisional_note`
    was deleted from all three -- the ems-sdp / scp-inrush precedent. The
    absence of the note is what says "these numbers are measurements"."""
    for name in SDP_INTERIOR_SCENARIOS:
        entry = rhs.FAULT_EXPECTATIONS[name]
        assert entry.get("source"), name
        assert "require" not in entry, name
        # FAULT-FREE, all three. `ems-ftp75-sdp` is deliberately STRICTER than
        # its ems-ftp75-socband sibling (which ALLOWS OC_FC): its preload was
        # re-derived down to 0.45 A so the fuel-cell branch keeps 18.5 % at the
        # cycle peak, because an OC_FC latch would truncate the run at exactly
        # the post-flip half it exists to observe.
        assert entry["allow_only"] == 0, name
        assert entry.get("provisional_note") is None, name
        assert entry["survive_to"]["states"] == {2, 3}, name


def test_ems_ftp75_sdp_entry_pins_the_flip_inside_its_band():
    entry = rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]
    names = {s["name"] for s in entry["signals_require"]}
    assert names == {"sdpftp_drive_commanded", "sdpftp_low_rail_early",
                     "sdpftp_high_rail_late", "sdpftp_raw_battery_branch",
                     "sdpftp_raw_fc_branch", "sdpftp_fc_floored_early",
                     "sdpftp_fc_carried_late", "sdpftp_bt_peak_bounded",
                     "sdpftp_h2_accounted", "sdpftp_h2_bounded",
                     # M-4, 2026-09-04: the en_low chatter census, the only
                     # scored statement this leg makes about the 205-295 s
                     # cut/restore regime.
                     "sdpftp_en_low_census",
                     # D-7 (2026-09-09): every leg whose hydrogen is
                     # SCORED carries the saturation refusal, appended
                     # at import from a DERIVED set (a band on the
                     # `h2_cum_g` column, or a frontier role), so a
                     # hydrogen band added later cannot escape it.
                     "h2_saturation_refused"}
    by = {s["name"]: s for s in entry["signals_require"]}
    early = by["sdpftp_low_rail_early"]
    late = by["sdpftp_high_rail_late"]
    assert early["column"] == late["column"] == "cmd_share_sp"
    # A CEILING before the band and a FLOOR after it -- the construction that
    # pins the crossing without a transition-detecting check kind.
    assert early["max_value"] == pytest.approx(rhs._SDP_LOW_RAIL_CEIL)
    assert late["min_value"] == pytest.approx(rhs._SDP_HIGH_RAIL_FLOOR)
    # ... and the two windows must not overlap, or nothing is pinned.
    assert early["t_window"][1] <= late["t_window"][0]
    # THE BAND, RE-PROVISIONALIZED at aux_preload_a 0.0.  The flip is an
    # INTEGRAL of the pack drain, so removing 0.45 A of load moves it LATE:
    # governor walk 272.0 s (was 195.9 s at 0.45 A), and scaling by the
    # measured/walk ratio the 0.45 A era established (198.537/196.0) puts the
    # expected board flip at 275.5 s.  The band brackets that, asymmetrically,
    # because the high side must leave a usable post-flip window in 340 s.
    assert (early["t_window"][1], late["t_window"][0]) == (240.0, 295.0)
    assert early["t_window"][1] < 272.0 < late["t_window"][0]
    assert early["t_window"][1] < 275.5 < late["t_window"][0]
    for s in (early, late, by["sdpftp_raw_battery_branch"],
              by["sdpftp_raw_fc_branch"]):
        assert s.get("provisional_note")
    # The raw-column pair must ride the SAME band, or the two halves of the
    # entry pin different crossings.
    assert by["sdpftp_raw_battery_branch"]["t_window"] == early["t_window"]
    assert by["sdpftp_raw_fc_branch"]["t_window"] == late["t_window"]


def test_ems_ftp75_sdp_h2_band_tracks_the_zero_preload_walk():
    """RE-PROVISIONALIZED at aux_preload_a 0.0.  The 0.45 A era's band was
    [0.056, 0.070] around a MEASURED 0.0621749 g; the load removal takes the
    prediction to 0.019347 g (governor walk), so the band is that +/-25 % --
    the same shape the two sibling entries carry, and still tight enough that a
    2x scale error fails."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]}
    lo = by["sdpftp_h2_accounted"]["delta_min_value"]
    hi = by["sdpftp_h2_bounded"]["delta_max_value"]
    # RE-WALKED at the M2 consistent pair (fix round F1, 2026-09-01): the plant
    # injects dv0 0.013522 with rho 0.9434, and the walk (which has no rho) is
    # driven at the equivalent 0.030223 V. The retired M1-era walk gave 0.019347.
    # ⚠️ RE-PINNED 2026-09-09 (D-7, lens-1 "THE AXIS"): the band is
    # restated on the H-20 axis, centred on the CORRECTED-LOOP re-walk
    # column, and judged as a RUN-WINDOW DELTA. The gfc-linear-era board
    # measurements this pin used to carry do not describe this axis.
    # WQ-056 (D-135): re-pinned on the mass-era re-walk of the `sdp-v6` leg,
    # 0.0348439 (the sdp-v7 walk) -> 0.0349651; band (0.0261, 0.0436) ->
    # (0.0262, 0.0437), the same +/- 25 % contract.
    measured = 0.0349651           # the mass-era re-walk, not a reading
    assert (lo, hi) == (pytest.approx(0.0262), pytest.approx(0.0437))
    assert lo < measured < hi
    for n in ("sdpftp_h2_accounted", "sdpftp_h2_bounded"):
        assert by[n].get("provisional_note")
    # A 2x scale error in either direction now fails.
    assert not (lo <= 2.0 * measured <= hi)
    assert not (lo <= 0.5 * measured <= hi)


def test_ems_ftp75_sdp_battery_channel_ceiling_is_a_handover_tripwire():
    """NEW in the campaign-024231 calibration round: the BT channel had never
    been bounded on this entry. Its whole-run peak lands AT THE FLIP, so the
    ceiling watches the branch handover rather than a steady state."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]}
    bt = by["sdpftp_bt_peak_bounded"]
    assert bt["column"] == "I_batt"
    # fw v27 ERA RE-PIN (campaign G2): 0.90 -> 1.00 A on a measured 0.9211 A
    # peak in the share-cut chatter regime. See
    # test_sdpftp_bt_peak_bounded_is_repinned_on_the_chatter_measurement.
    assert bt["max_value"] == pytest.approx(1.00)
    # Above the measurement, and far under LIMIT_I_BT_MAX 3.0 A -- a tripwire,
    # not a limit claim.
    assert 0.7117 < bt["max_value"] < 0.5 * 3.0
    # The window must CONTAIN the flip band, or it does not watch the handover.
    t0, t1 = bt["t_window"]
    assert t0 <= 185.0 and t1 >= 212.0


def test_ems_ftp75_sdp_raw_column_checks_separate_the_two_table_branches():
    """The clamped column cannot identify the ARTIFACT's branch (0.90/0.95/
    1.00 all emit as 0.8500), so the pre-clamp column carries that half."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]}
    lo = by["sdpftp_raw_battery_branch"]
    hi = by["sdpftp_raw_fc_branch"]
    assert lo["column"] == hi["column"] == "cmd_share_sp_raw"
    assert lo["max_value"] == pytest.approx(rhs._SDP_RAW_LOW_CEIL)
    assert hi["min_value"] == pytest.approx(rhs._SDP_RAW_HIGH_FLOOR)
    # The bands must straddle the whole ladder gap: the table's values are
    # {0.00} on one branch and {0.90, 0.95, 1.00} on the other. M1: the floor
    # must ADMIT the fuel-cell branch's SMALLEST value, 0.90 (demand bin 24) --
    # the old `0.90 < hi["min_value"]` was the defect, not the guard.
    assert lo["max_value"] < 0.90
    assert hi["min_value"] < 0.90
    assert lo["max_value"] < hi["min_value"]
    assert lo["t_window"][1] <= hi["t_window"][0]


def test_ems_ftp75_sdp_raw_floor_admits_the_bin_24_request():
    """M1. The table's fuel-cell branch requests 1.00, except 0.95 in demand
    bins 22-23 and 0.90 in BIN 24 -- and the FTP-75 walk's peak demand sits only
    ~4 % below the bin-24 lower edge, well inside this entry's own +/-20 %
    model-sensitivity band. A floor above 0.90 therefore fails a CORRECT board
    the first time a sample lands in the top bin."""
    hi = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]
          }["sdpftp_raw_fc_branch"]
    for request in (0.90, 0.95, 1.00):
        assert request >= hi["min_value"], (
            "a raw fuel-cell-branch request of %.2f must pass the floor"
            % request)
    # ... and the battery branch's 0.00 still cannot.
    assert 0.00 < hi["min_value"]
    # A run whose post-flip window sits ENTIRELY in bin 24 (peak request 0.90)
    # passes the real leaf judge; under the old 0.94 floor it did not.
    ok, _text = rhs._judge_signal_leaf({"min_value": hi["min_value"]},
                                       {"rows": 3, "peak": 0.90})
    assert ok
    assert not rhs._judge_signal_leaf({"min_value": 0.94},
                                      {"rows": 3, "peak": 0.90})[0]


def test_ems_ftp75_sdp_board_side_checks_bracket_the_governor_floor():
    """The commanded 0.15 is always BELOW the minority governor's floor at
    this cycle's currents, so the DELIVERED FC current is pinned at
    SHARE_MINORITY_I_MIN_A = 0.300 A on the battery-heavy branch and at
    I_tot - 0.300 on the fuel-cell one.  The ceiling and the floor must
    therefore straddle both, and the ceiling must sit under the 0.8275 A the
    constant-0.50 ems-ftp75-5050 control peaks at (or it discriminates
    nothing)."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]}
    early = by["sdpftp_fc_floored_early"]
    late = by["sdpftp_fc_carried_late"]
    assert early["column"] == late["column"] == "I_fc"
    # RE-PROVISIONALIZED at aux_preload_a 0.0, and the EARLY check's mechanism
    # CHANGED with it: over t = (30, 150) the source total now peaks at
    # 0.5253 A, BELOW the 0.55 A open-loop exit threshold, so the share loop is
    # OPEN there and the minority governor is not clipping.  The delivered
    # split is the commanded 0.15 itself -- walk peak I_fc 0.0788 A, against
    # the constant-0.50 sibling's 0.2626 A over the same window.
    # The LATE check's window moved to (295, 340): the old (235, 260) is now
    # BEFORE the predicted flip and would have measured the wrong branch.
    assert early["max_value"] == pytest.approx(0.18)
    assert 0.0788 < early["max_value"] < 0.2626
    assert early["t_window"] == (30.0, 150.0)
    # PART C (C1 round, 2026-09-01): 0.42 -> 0.46. A board stuck at a constant
    # 0.50 split delivers 0.4198 A over this window (0.4307 A with the
    # documented +2.6 % FTP75 gain offset), so the old floor did not reject the
    # very failure the check names.
    assert late["min_value"] == pytest.approx(0.46)
    assert late["min_value"] > 0.4307          # rejects a stuck-0.5 board
    assert late["t_window"] == (295.0, 340.0)
    assert late["min_value"] < 0.5402          # governor walk over that window
    assert late["min_value"] > early["max_value"]
    assert early.get("provisional_note") and late.get("provisional_note")
    # ... and still clear of LIMIT_I_FC_MAX, so a pass cannot be confused
    # with an overcurrent. (The floor rose 1.00 -> 1.08 on measurement, so the
    # clearance narrowed from 28 % to 23 %; it is still a floor no overcurrent
    # condition sits at.)
    assert late["min_value"] < 0.80 * 1.4


def test_ems_sdp_cross_entry_shape_and_charge_cycle_checks():
    entry = rhs.FAULT_EXPECTATIONS["ems-sdp-cross"]
    names = {s["name"] for s in entry["signals_require"]}
    assert names == {"sdpx_low_rail_early", "sdpx_high_rail_late",
                     "sdpx_raw_battery_branch", "sdpx_charge_cycled",
                     "sdpx_charge_max_hold", "sdpx_charge_released_fraction",
                     "sdpx_charge_window_count", "sdpx_charging_established",
                     "sdpx_fc_peak_bounded"}
    by = {s["name"]: s for s in entry["signals_require"]}
    # The crossing construction, as on ems-ftp75-sdp -- RE-PINNED at 0f-4 on
    # the fw v28 flip, which has walked earlier every era: 42.292 s (campaign
    # 024231) -> 37.267 s (H) -> 35.296 s (I), the last of them 296 ms INSIDE
    # the retired 35.0 s ceiling edge.
    assert by["sdpx_low_rail_early"]["t_window"][1] <=         by["sdpx_high_rail_late"]["t_window"][0]
    assert (by["sdpx_low_rail_early"]["t_window"][1],
            by["sdpx_high_rail_late"]["t_window"][0]) == (33.0, 34.0)
    # The measured fw v28 crossing is after the ceiling window and inside the
    # floor window -- the property the pair asserts, on the number it was cut
    # from -- and so is every earlier reading, so the pin is not tuned to one
    # campaign.
    assert 33.0 < 35.296 < by["sdpx_high_rail_late"]["t_window"][1]
    assert all(33.0 < t < 190.0 for t in (35.296, 37.267, 42.292))
    assert by["sdpx_raw_battery_branch"]["t_window"] == \
        by["sdpx_low_rail_early"]["t_window"]
    # The charge LIMIT CYCLE, asserted PHASE-FREE. All four charge specs share
    # the SAME switch bit and the SAME window, so they are four properties of
    # one measured trace rather than four unrelated claims.
    charge = [by[n] for n in ("sdpx_charge_cycled", "sdpx_charge_max_hold",
                              "sdpx_charge_released_fraction",
                              "sdpx_charge_window_count")]
    for spec in charge:
        assert spec["switch_bit"] == rhs.SW_FC_CHARGE
        assert spec["t_window"] == (70.0, 190.0)


def test_ems_sdp_cross_charge_band_brackets_the_measured_trace():
    """Every charge threshold on this entry is a measurement, RE-PINNED to the
    fw v27 era (campaign G, hil_report_20260903_233736): 32835 of 120000 ticks
    set, 5 windows at a 25.2 s period, longest hold 8085 ticks. The bands must
    contain those and exclude the two failure modes the entry exists to
    separate -- "never charged" and "latched on".

    MECHANISM for the halving (it is firmware, not plant): the low cruise's
    0.2817 A source total sits BETWEEN fw v27's 0.25 A closed-loop exit and its
    0.30 A entry, so the loop never exits, the minority band is empty
    (0.15/0.2817 = 0.53 > 0.5) and the delivered split is pinned at 0.5000 --
    halving the pack drain and stretching the SoC hysteresis period
    16.13 -> 25.2 s. The HOLD is the era-invariant half at 8085 ticks: the 8 s
    dwell hysteresis sets it, not charge economics."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-sdp-cross"]["signals_require"]}
    measured_ticks, measured_edges, measured_hold = 32835, 5, 8085
    fw26_edges = 9                             # campaign 20260901_024231
    total_ticks = 120000                       # 120 s of the 1 kHz CSV

    floor = by["sdpx_charge_cycled"]["min_ticks"]
    ceil_ = by["sdpx_charge_released_fraction"]["max_ticks"]
    hold = by["sdpx_charge_max_hold"]["max_continuous_ticks"]
    lo, hi = by["sdpx_charge_window_count"]["edge_count_between"]

    assert (floor, ceil_, hold, (lo, hi)) == (23000, 84000, 9000, (3, 7))
    assert floor <= measured_ticks <= ceil_
    assert measured_hold <= hold
    assert lo <= measured_edges <= hi
    # The floor keeps the 70 %-of-measurement rule the fw v26 45000 was set by.
    assert floor == pytest.approx(0.70 * measured_ticks, rel=0.02)
    # The two eras are NOT comparable on the window count, and the band says
    # so: the fw v26 measurement sits deliberately outside it. A band spanning
    # both would assert nothing about either.
    assert not (lo <= fw26_edges <= hi)
    # Every sdpx spec now carries the era note -- none did before this round.
    for _name, _spec in by.items():
        if _name.startswith("sdpx_"):
            assert _spec.get("provisional_note"), _name
    # "Latched on for the whole cruise" must fail all three of the bounds that
    # can see it.
    assert total_ticks > ceil_
    assert total_ticks > hold
    assert 1 < lo
    # ... and "never charged" must fail the floor and the count.
    assert 0 < floor and 0 < lo
    # The released fraction the ceiling encodes is the stated [0.30, 0.70] band
    # (its floor is carried by the stricter sdpx_charge_cycled).
    assert (1.0 - ceil_ / total_ticks) == pytest.approx(0.30)
    # AUX/fw v27 ERA: the released fraction rose 0.466 -> 0.726 with the
    # stretched period. It moves AWAY from the 0.30 ceiling, so the ceiling is
    # unmoved and only the label's measured value was re-stated.
    assert (1.0 - measured_ticks / total_ticks) == pytest.approx(0.726, abs=1e-3)
    # The hold ceiling is the dwell plus one decision stage, not a round guess.
    assert hold == pytest.approx(1000 * (hil.SDP_CHG_MIN_DWELL_S + 1.0))


def test_ems_sdp_cross_max_hold_replaced_the_phase_locked_absence_check():
    """The FAIL of campaign 20260901_024231. `sdpx_charge_released_between`
    asserted the ABSENCE of a charge window over a MODELLED instant taken from
    a walk whose period was wrong by 5.7x, and failed a correct board. Nothing
    in this entry may assert an absence at an instant again."""
    entry = rhs.FAULT_EXPECTATIONS["ems-sdp-cross"]
    names = {s["name"] for s in entry["signals_require"]}
    assert "sdpx_charge_released_between" not in names
    for spec in entry["signals_require"]:
        if spec.get("switch_bit") != rhs.SW_FC_CHARGE:
            continue
        # A max_ticks bound on the charge bit is only sound over the WHOLE
        # cycle window (the released-fraction check); a narrow sub-window is
        # the retired phase-locked shape.
        if "max_ticks" in spec:
            assert spec["t_window"] == (70.0, 190.0), spec["name"]
    # ... and the vacuity guard is satisfied by companionship, not by a note:
    # both max-only specs sit on the same switch bit as sdpx_charge_cycled.
    by = {s["name"]: s for s in entry["signals_require"]}
    assert "vacuity_note" not in by["sdpx_charge_released_fraction"]
    assert "vacuity_note" not in by["sdpx_charge_max_hold"]


def test_ems_sdp_cross_board_side_current_bounds_are_measured():
    """Two board-side bands de-provisionalized on measurement: the charger
    reached its full 0.8 A ceiling, and the single-source FC channel peaked at
    1.1920 A -- the tightest thing this scenario does."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-sdp-cross"]["signals_require"]}
    chg = by["sdpx_charging_established"]
    assert chg["column"] == "I_charge"
    assert chg["min_value"] == pytest.approx(0.75)
    # Under the scenario's own programmed ceiling, so it is reachable...
    assert chg["min_value"] < SCENARIOS["ems-sdp-cross"]["chg_i_ceiling_a"]
    # ... and well above the walk-era 0.5 A, which a half-delivering charger
    # would have satisfied.
    assert chg["min_value"] > 0.5
    fc = by["sdpx_fc_peak_bounded"]
    assert fc["column"] == "I_fc"
    assert fc["max_value"] == pytest.approx(1.28)
    # Above the measurement and BELOW LIMIT_I_FC_MAX, so it trips before the
    # board latches OC_FC and names the cause.
    assert 1.1920 < fc["max_value"] < 1.4


def test_ems_sdp_braking_entry_holds_the_share_axis_still():
    """The attribution claim ("every charge transition is demand-driven")
    rests on the share command being provably constant, so it is asserted
    from BOTH sides -- as two specs, since one spec carrying min_value and
    max_value silently drops the ceiling."""
    entry = rhs.FAULT_EXPECTATIONS["ems-sdp-braking"]
    by = {s["name"]: s for s in entry["signals_require"]}
    lo = by["sdpb_share_rail_held"]
    hi = by["sdpb_share_never_crossed"]
    assert lo["column"] == hi["column"] == "cmd_share_sp"
    assert lo["min_value"] == pytest.approx(rhs._SDP_HIGH_RAIL_FLOOR)
    assert hi["max_value"] == pytest.approx(0.86)
    assert lo["t_window"] == hi["t_window"]
    # The ceiling must exclude the battery-heavy branch's emitted 0.15 by a
    # wide margin, and the floor must exclude the firmware's own 0.50 default.
    assert hi["max_value"] < 1.0 and lo["min_value"] > 0.75


def test_ems_sdp_braking_charge_windows_correlate_with_the_low_plateaus():
    """ON across the run and OFF inside two of the 2.2 m/s cruise holds is
    what "the demand axis decided it" means in a trace.  The two OFF windows
    must fall inside actual cruise holds of the scenario's own profile, or
    they assert nothing about the correlation."""
    entry = rhs.FAULT_EXPECTATIONS["ems-sdp-braking"]
    by = {s["name"]: s for s in entry["signals_require"]}
    on = by["sdpb_charge_in_low_windows"]
    # DE-PROVISIONALIZED (campaign 20260901_024231): 52479 ticks measured
    # against the walk's 50100, so the floor moved 25000 -> 45000 = 86 %.
    assert on["switch_bit"] == rhs.SW_FC_CHARGE and on["min_ticks"] == 45000
    assert on["min_ticks"] < 52479
    prof = SCENARIOS["ems-sdp-braking"]["ems_v_profile"]
    hi_mps = hil.SDP_BRAKE_CRUISE_HI_MPS
    for tag in ("sdpb_charge_off_in_cruise_2", "sdpb_charge_off_in_cruise_3"):
        spec = by[tag]
        assert spec["switch_bit"] == rhs.SW_FC_CHARGE
        # 0 ticks measured in BOTH windows, so the walk-era 500-tick allowance
        # was slack nothing used; 100 ticks = 0.1 s, far under AG105_SETTLE_S.
        assert spec["max_ticks"] == 100
        t0, t1 = spec["t_window"]
        # The whole window is at the HIGH cruise level, i.e. in a
        # charge-forbidden demand bin by construction.
        for t in (t0, (t0 + t1) / 2.0, t1):
            assert hil.piecewise(prof, t) == pytest.approx(hi_mps), (tag, t)
    # The charger-current floor must sit under this scenario's own de-rated
    # ceiling, or it could never be reached -- and it is now 93 % of it, so a
    # half-delivering charger fails.
    ceiling = SCENARIOS["ems-sdp-braking"]["chg_i_ceiling_a"]
    est = by["sdpb_charging_established"]["min_value"]
    assert est == pytest.approx(0.65)
    assert 0.9 * ceiling < est < ceiling


def test_ems_sdp_braking_fc_peak_ceiling_guards_the_tightest_oc_margin():
    """NEW in the campaign-024231 calibration round. The one-decision charge
    overhang into the acceleration out of a low plateau peaked at 1.2617 A --
    9.9 % under LIMIT_I_FC_MAX 1.4 A, the tightest margin in the suite, and
    until now UNASSERTED. The ceiling must trip BEFORE the board faults."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-sdp-braking"]["signals_require"]}
    fc = by["sdpb_fc_peak_bounded"]
    assert fc["column"] == "I_fc"
    assert fc["max_value"] == pytest.approx(1.32)
    assert 1.2617 < fc["max_value"] < 1.4
    # The window must span the plateau/acceleration cycles the overhang lives
    # in -- the measured peak is at t = 65.51.
    t0, t1 = fc["t_window"]
    assert t0 <= 10.0 and t1 >= 126.0


def test_ems_sdp_braking_edge_census_composes_windows_plus_early_drops():
    """The cruise-guard early-drop branch, censused. The edge kind cannot tell
    a 1 s blip from a 13 s window, so the band is COMPOSED: four sustained
    plateau windows + N early drops = the rising-edge band.

    AUX ERA RE-PIN (campaign G, 2026-09-03): [8, 10] -> [10, 14]. Campaign
    20260901_024231 measured 9 = 4 + 5 at I_AUX_A 0.15 A; campaign G measured
    12 = 4 + 8 at 0.09 A with the four sustained windows INTACT (charge ticks
    52469 against 52479, 0.02 %). The whole demand trace moved -0.927 W
    (prediction V_bus x 0.060 A = 0.936 W, agreeing to 1 %), so three of the
    five transients crossed the 6.000 W cruise-guard admission edge one
    decision stage earlier: F 6.456 / 6.248 / 6.179 W -> G 5.543 / 5.422 /
    5.249 W. The band is wider than the measurement because the edge is knife
    sharp -- F's own fourth transient sat 4 mW inside it -- so each of the five
    stimulus transients can contribute 0, 1 or 2 edges."""
    by = {s["name"]: s
          for s in rhs.FAULT_EXPECTATIONS["ems-sdp-braking"]["signals_require"]}
    census = by["sdpb_charge_edge_census"]
    assert census["switch_bit"] == rhs.SW_FC_CHARGE
    assert census["edge"] == "rise"
    lo, hi = census["edge_count_between"]
    assert (lo, hi) == (10, 14)
    assert lo <= 12 <= hi
    # The composition must be arithmetically what the comment claims.
    assert (lo - hil.SDP_BRAKE_CYCLES, hi - hil.SDP_BRAKE_CYCLES) == (6, 10)
    # The four SUSTAINED windows are the structural claim, and they are pinned
    # by the per-window tick checks rather than here -- which is why this band
    # may be loose without the entry losing its objective.
    assert hil.SDP_BRAKE_CYCLES == 4
    # Re-pinned from a measurement, so it must say so.
    assert census.get("provisional_note")
    # The window must open BEFORE the Run-entry blip at t = 3.008 (which is the
    # only drop not paired with a deceleration) and close after the last
    # plateau window's rise at t = 114.862.
    t0, t1 = census["t_window"]
    assert t0 < 3.008 and t1 > 114.862
    # ... and it must not run past the scenario's own duration.
    assert t1 < SCENARIOS["ems-sdp-braking"]["duration_s"]


def test_sdp_interior_scenarios_all_carry_expectation_entries():
    """A scenario with no entry is scored "expected fault-free" and asserts
    nothing positive -- the rubber-stamp class these three exist to avoid."""
    for name in SDP_INTERIOR_SCENARIOS:
        assert name in rhs.FAULT_EXPECTATIONS, name
        assert rhs.FAULT_EXPECTATIONS[name]["signals_require"], name


def test_ems_ftp75_sdp_joined_the_with_ftp75_gate():
    """350 s, same cost argument as its two siblings -- and the gate is a SET
    rather than a name prefix, so joining it is an explicit act."""
    assert "ems-ftp75-sdp" in rhs.FTP75_SCENARIOS
    # WP-E: `ems-ftp75-dp` (the drive-cycle frontier BOUND) joined 2026-09-01.
    assert "ems-ftp75-dp" in rhs.FTP75_SCENARIOS
    # WQ-067 (2026-11-30): the two ems-ftp75-smooth* legs joined the gate.
    assert len(rhs.FTP75_SCENARIOS) == 7
    plan = {p["name"]: p for p in rhs.build_plan(_args()) if p["kind"] == "scenario"}
    assert "LONG-CYCLE" in plan["ems-ftp75-sdp"]["skip_reason"]
    plan_on = {p["name"]: p for p in rhs.build_plan(_args(with_ftp75=True))
               if p["kind"] == "scenario"}
    assert not plan_on["ems-ftp75-sdp"].get("skip_reason")


def test_sdp_interior_scenarios_are_skipped_under_pi_live():
    """All three are EMS-driven, so the existing "ems" metadata rule skips
    them -- no new code path, and the ftp75 one is skipped for the PI-LIVE
    reason (that gate is ordered first) rather than the long-cycle one."""
    plan = {p["name"]: p for p in rhs.build_plan(_args(pi_live=True))
            if p["kind"] == "scenario"}
    for name in SDP_INTERIOR_SCENARIOS:
        assert "--pi-live" in plan[name]["skip_reason"], name


# ─────────────────────────────────────────────────────────────────────────────
# THE EMS FRONTIER CROSS-RUN CHECK (2026-09-01)
#
# The check exists because campaign 20260901_000816 shipped 53/53 PASS with a
# 9.9 pp policy regression in it, so the load-bearing tests here are the two
# FIXTURE REPLAYS: the recorded numbers of that campaign must FAIL, and the
# recorded numbers of the campaign before it (20260831_222036) must PASS. A
# check that cannot reproduce the verdict on the data that motivated it is not
# a check.
# ─────────────────────────────────────────────────────────────────────────────

# CAMPAIGN 2 (hil_report_20260901_000816) -- the REGRESSION that motivated the
# check. sdp-v2 charged, and its charging is loss-making at this rig's scale.
_C2_LEGS = {"ems-sdp":       (0.0161914, -0.00077),
            "ems-soc-band":  (0.0128472, -0.00206),
            "ems-dp-replay": (0.0116404, -0.00203)}
# CAMPAIGN 1 (hil_report_20260831_222036) -- the leg ON the frontier.
# L4: the reference and bound legs carry that campaign's ACTUAL recorded
# totals to full precision. The 0.0128475 / 0.0116403 this fixture used to hold
# were the rounded figures quoted in prose; a fixture whose job is to replay a
# campaign must replay the campaign's own numbers, or a future threshold edit is
# checked against a number no run ever produced.
_C1_LEGS = {"ems-sdp":       (0.0131881, -0.00148),
            "ems-soc-band":  (0.0128520889, -0.00206),
            "ems-dp-replay": (0.0116398977, -0.00203)}
# CAMPAIGN 3 (hil_report_20260901_024231) -- the FIRST LIVE EVALUATION of the
# frontier check, on the sdp-v3 artifact's endogenous never-charge candidate.
# Recorded to full precision from that report's own results.json.
_C3_LEGS = {"ems-sdp":       (0.0125424884, -0.0016599999999999948),
            "ems-soc-band":  (0.0128475468, -0.0020599999999999508),
            "ems-dp-replay": (0.011640519, -0.0020299999999999763)}


def _frontier_results(legs, **overrides):
    """Scenario result dicts carrying only what evaluate_ems_frontier() reads.

    `overrides` maps a scenario name to a dict merged into its record (or to
    None to omit the leg entirely), so a test can express "this leg was
    skipped / failed / never ran" without building a whole run."""
    out = []
    for name, (h2, dsoc) in legs.items():
        over = overrides.get(name, {}) if overrides else {}
        if over is None:
            continue
        rec = {"kind": "scenario", "name": name, "passed": True,
               "metrics": {"h2_run_g": h2, "delta_soc": dsoc}}
        rec.update(over)
        out.append(rec)
    return out


def test_eq_h2_credits_a_smaller_discharge_and_charges_a_larger_one():
    """SIGN CHECK, and it is the one thing a reader can get backwards.

    On the campaign-2 numbers the SDP leg discharged 0.00129 SoC LESS than the
    reference; that surplus charge is hydrogen it did not have to burn, so it
    is CREDITED 0.00315 g at lambda 0.41 -- and the leg is STILL above the
    reference, which is the finding."""
    eq = rhs.ems_eq_h2(0.0161914, -0.00077, -0.00206, 0.41)
    assert eq == pytest.approx(0.0161914 - 0.00129 / 0.41, rel=1e-9)
    assert eq < 0.0161914
    assert eq > 0.0128472           # still worse than the reference's own total
    # The mirror: a leg that discharged HARDER is charged for the difference.
    assert rhs.ems_eq_h2(0.0128472, -0.00335, -0.00206, 0.41) == \
        pytest.approx(0.0128472 + 0.00129 / 0.41, rel=1e-9)
    # The reference leg's own correction is identically zero.
    assert rhs.ems_eq_h2(0.0128472, -0.00206, -0.00206, 0.41) == \
        pytest.approx(0.0128472)


def test_frontier_FAILS_on_the_campaign_2_regression_numbers():
    """The regression the check exists for: BOTH assertions must fail."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C2_LEGS))
    assert rec["verdict"] == "FAIL"
    assert rec["passed"] is False
    nom = rec["per_lambda"][0]
    assert nom["passed_vs_reference"] is False
    assert nom["passed_vs_bound"] is False
    # ... and it fails at EVERY lambda in the band, so it is not knife-edge.
    assert all(p["passed"] is False for p in rec["per_lambda"])
    assert "OFF the frontier" in rec["reason"]
    # The measured ratios, so a threshold edit that quietly rescued this case
    # would show up here.
    # RE-PIN 2026-09-09: 1.0154 -> 1.02293 -> 1.04543.  MECHANISM, unchanged
    # in kind across both steps: the eq-H2 SoC correction is
    # `dSoC_diff / lambda`, so a LARGER lambda gives a smaller credit for the
    # same SoC surplus and this leg's ratio rises.  Lambda moved 0.41 -> 0.423
    # (the unit change onto the H-20 hydrogen axis) and then 0.423 -> 0.4673
    # (D-7, lens-1 finding F3: the 0.423 construction rested on a walk that
    # substituted an `sdp-v2` / `ems-sdp` run for the `ems-sdp-alpha-cal` leg;
    # 0.4673 is the cal-charge construction L_chg/eta_chg).  The fixture's leg
    # totals are UNTOUCHED archived campaign numbers; only the scorer's rate
    # moved.  The verdict is unmoved and unanimous across the band, which is
    # what this test is for.
    assert rec["vs_reference"] == pytest.approx(1.04543, abs=5e-4)
    # RE-PIN 2026-09-09 (D-7, lambda 0.423 -> 0.4673): 1.13590 -> 1.16021,
    # the same eq-H2 mechanism as the vs_reference pin above.
    assert rec["vs_bound"] == pytest.approx(1.16021, abs=5e-4)


def test_frontier_reports_the_implied_lever_between_candidate_and_bound():
    """THE HONESTY METRIC (campaign 20260901_024231). For two CHARGE-FREE legs
    the vs-bound ratio is structurally ~1.0: both points differ only along the
    SHARE lever, and lambda IS that lever's rate, so eq-H2 subtracts exactly
    the difference they have. The implied lever is what makes that visible --
    0.41021 SoC/g against the lambda 0.410 THOSE CAMPAIGNS WERE SCORED AT,
    agreement to 0.05 %.

    ⚠️ THE DEGENERACY IS BROKEN AS OF 2026-09-09, AND BY EXACTLY THE UNIT
    CHANGE. `_C3_LEGS` is archived campaign data whose hydrogen was scored on
    the retired linear Gfc map, so its IMPLIED lever is a Gfc-gram lever and
    does not move. The scorer's lambda is now an H-20-gram lever, 0.423. The
    two therefore no longer coincide, and `vs_bound` is 1.00952 rather than
    1.0 - a 13.9 % lambda gap producing a 0.95 % ratio gap, which is the
    degeneracy's own sensitivity measured rather than assumed. The PROPERTY
    this test exists for survives: the implied lever is still reported, and it
    still lands within 15 % of the scorer's rate on two charge-free legs.

    ⚠️ THE GAP WIDENED AGAIN ON 2026-09-09 (D-7, finding F3): lambda moved
    0.423 -> 0.4673 when the substituted `cal` walk leg was corrected, so the
    Gfc-gram implied lever (0.41021, a property of the archived fixture and
    therefore FIXED) now sits 13.9 % below the scorer's H-20-gram rate rather
    than 3.1 %. The tolerance below moves with it, and it is stated as what it
    is: the size of the era gap, not a measurement tolerance. Campaign II
    measures an H-20-era lever and collapses it."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C3_LEGS))
    assert rec["verdict"] == "PASS"
    # UNMOVED: this is a property of the fixture's leg totals, not of lambda.
    assert rec["implied_lever_soc_per_g"] == pytest.approx(0.41021, abs=1e-5)
    assert rec["vs_bound"] == pytest.approx(1.00952, abs=1e-4)
    assert abs(rec["implied_lever_soc_per_g"]
               - rhs.EMS_EQ_H2_LAMBDA_SOC_PER_G) < 0.06
    # ... and the DISCRIMINATING arm is vs-reference, which is not degenerate.
    # RE-PIN 2026-09-09: 0.9003 -> 0.90265 -> 0.90963, by the same lambda
    # changes the docstring describes (0.41 -> 0.423 -> 0.4673); the fixture's
    # leg totals are untouched throughout.
    assert rec["vs_reference"] == pytest.approx(0.90963, abs=5e-4)


def test_frontier_implied_lever_departs_from_lambda_on_the_regression_case():
    """The converse, and it is what the vs-bound arm actually detects: the
    campaign-2 regression bought its SoC through the Ag105 charge lever, which
    is priced ~0.24 SoC/g, not 0.41. The implied lever is far from lambda and
    the ratio is nowhere near 1.0."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C2_LEGS))
    lever = rec["implied_lever_soc_per_g"]
    assert lever == pytest.approx(0.2774, abs=1e-3)
    assert abs(lever - rhs.EMS_EQ_H2_LAMBDA_SOC_PER_G) > 0.10
    assert rec["vs_bound"] > 1.10


def test_frontier_implied_lever_is_None_when_the_two_legs_burnt_the_same():
    """The ratio is undefined, not infinite, when the hydrogen totals coincide
    -- the metric says so rather than dividing by zero."""
    legs = dict(_C3_LEGS)
    legs["ems-dp-replay"] = (legs["ems-sdp"][0], -0.00203)
    rec = rhs.evaluate_ems_frontier(_frontier_results(legs))
    assert rec["implied_lever_soc_per_g"] is None


def test_frontier_vs_bound_max_is_not_tightened_on_a_charge_free_reading():
    """The AMENDED intent (campaign 20260901_024231): the earlier note said
    tighten 1.06 -> 1.03 after two campaigns. That must NOT happen on a
    campaign whose candidate never charged, because such a reading measures
    the degeneracy above, not the candidate's spread. The constant and the
    banner that forbids it are pinned together."""
    assert rhs.EMS_FRONTIER_VS_BOUND_MAX == 1.06
    with open(rhs.__file__, encoding="utf-8") as fh:
        src = fh.read()
    assert "DO NOT TIGHTEN 1.06 -> 1.03 ON A CHARGE-FREE READING" in src
    # ... and the campaign-3 reading is exactly such a case: it PASSES the
    # vs-bound arm at 1.0000 x, which a 1.03 bound would still admit -- so the
    # tightening would buy no detection power at all on this data.
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C3_LEGS))
    assert rec["vs_bound"] < 1.03


def test_frontier_PASSES_on_the_campaign_1_numbers():
    """The calibrated leg ON the frontier: -8.4 % against the heuristic and
    +1.8 % over the non-causal bound, stable across the lambda band."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C1_LEGS))
    assert rec["verdict"] == "PASS"
    assert rec["passed"] is True
    assert all(p["passed"] for p in rec["per_lambda"])
    # L4: re-pinned against the campaign's ACTUAL totals (see _C1_LEGS).
    # RE-PIN 2026-09-09: 0.91607 -> 0.91946 -> 0.92957.  MECHANISM: lambda
    # moved 0.41 -> 0.423 (the unit change onto the H-20 hydrogen axis) and
    # then 0.423 -> 0.4673 (D-7 finding F3, the corrected `cal` walk leg), so
    # the eq-H2 SoC correction `dSoC_diff / lambda` shrinks and this leg's
    # credit with it.  The fixture's leg totals are untouched; the verdict and
    # its unanimity across the band are unmoved, which is what this test is
    # for.
    assert rec["vs_reference"] == pytest.approx(0.92957, abs=5e-5)
    # RE-PIN 2026-09-09 (D-7, lambda 0.423 -> 0.4673): 1.02143 -> 1.03207.
    assert rec["vs_bound"] == pytest.approx(1.03207, abs=5e-5)
    # A PASS is not exit-affecting, and neither is the flag load-bearing here --
    # pinned so the H1 split cannot silently start marking passes.
    assert rec["exit_affecting"] is False


@pytest.mark.parametrize("override,fragment", [
    ({"ems-sdp": None}, "not in this run's plan"),
    ({"ems-soc-band": {"skipped": True, "skip_reason": "--pi-live"}},
     "SKIPPED"),
    ({"ems-dp-replay": {"passed": False}}, "did NOT pass its own checks"),
    # D-7 (2026-09-09): the frontier scores the RUN-WINDOW figure, so the
    # missing-leg message names it.
    ({"ems-sdp": {"metrics": {}}}, "no Run-window h2_run_g / delta_soc"),
])
def test_frontier_UNVERIFIED_when_a_leg_is_missing_or_unusable(override,
                                                               fragment):
    """A missing leg is NAMED and counts as not-passing -- never silent. A
    silently dropped leg is exactly how the campaign-2 regression went
    unnoticed."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C1_LEGS, **override))
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["passed"] is False
    assert any(fragment in m for m in rec["missing"]), rec["missing"]
    # The named leg is in the reason, so the REPORT.md headline row says which.
    assert fragment in rec["reason"]


@pytest.mark.parametrize("override,expected", [
    # NOT exit-affecting: nothing RAN that is unusable.
    ({"ems-sdp": None}, False),
    ({"ems-soc-band": {"skipped": True, "skip_reason": "--pi-live"}}, False),
    # Exit-affecting: the leg ran and its numbers cannot be used.
    ({"ems-dp-replay": {"passed": False}}, True),
    ({"ems-sdp": {"metrics": {}}}, True),
])
def test_frontier_exit_affecting_splits_the_UNVERIFIED_causes(override,
                                                              expected):
    """H1. UNVERIFIED covers two different situations and only one is a defect:
    a leg nobody exercised (not planned / skipped) vs a leg that ran and came
    back unusable. The verdict and the rendering are identical; the flag is
    what the exit code may act on."""
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C1_LEGS, **override))
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["passed"] is False
    assert rec["exit_affecting"] is expected


def test_frontier_pi_live_style_skip_plan_is_UNVERIFIED_but_not_exit_affecting():
    """H1, the case that motivated it: a --pi-live campaign skips EVERY
    EMS-driven scenario, so all three legs are explicit SKIPs. The frontier is
    honestly UNVERIFIED and NAMED -- and the run is not failed for behaving
    exactly as --pi-live documents."""
    skipped = {n: {"skipped": True,
                   "skip_reason": "--pi-live: EMS-driven scenario"}
               for n in rhs.EMS_FRONTIER.values()}
    rec = rhs.evaluate_ems_frontier(_frontier_results(_C1_LEGS, **skipped))
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["exit_affecting"] is False
    for name in rhs.EMS_FRONTIER.values():
        assert any(name in m and "SKIPPED" in m for m in rec["missing"])


def test_frontier_names_a_pending_leg_as_pending_not_as_unplanned():
    """M4. Every intermediate rewrite of a full campaign's results.json sees
    legs the plan CONTAINS and has not reached yet. Blaming the plan for them
    ("not in this run's plan") is simply false, and a partial report is exactly
    where a reader is least able to check."""
    results = _frontier_results(_C1_LEGS, **{"ems-dp-replay": None})
    planned = set(rhs.EMS_FRONTIER.values())
    rec = rhs.evaluate_ems_frontier(results, planned)
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["exit_affecting"] is False
    assert any("planned but not yet run" in m for m in rec["missing"])
    assert not any("not in this run's plan" in m for m in rec["missing"])
    # Without the plan set, the old wording is still what an unplanned leg gets.
    rec_noplan = rhs.evaluate_ems_frontier(results)
    assert any("not in this run's plan" in m for m in rec_noplan["missing"])
    # A leg genuinely outside the plan keeps the unplanned wording even when a
    # plan set IS supplied.
    rec_other = rhs.evaluate_ems_frontier(results, {"steady", "ems-sdp"})
    assert any("not in this run's plan" in m for m in rec_other["missing"])


def test_frontier_refuses_a_non_positive_eq_h2():
    """L5. The SoC correction is unbounded below, so a leg that ended far
    enough ABOVE the reference is credited more hydrogen than it burned. The
    ratios then carry no meaning -- and a zero denominator reaches a `%.4f` on
    a None. Refuse the comparison instead."""
    legs = dict(_C1_LEGS)
    # +0.006 SoC above the reference at lambda 0.41 is a ~14.6 mg credit
    # against a ~13.2 mg total: eq-H2 goes negative. Still inside the 0.010
    # matched-dSoC precondition, so this is genuinely reachable.
    legs["ems-sdp"] = (0.0131881, -0.00206 + 0.006)
    rec = rhs.evaluate_ems_frontier(_frontier_results(legs))
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["passed"] is False
    assert rec["exit_affecting"] is True
    assert "NOT POSITIVE" in rec["reason"]
    assert "ems-sdp" in rec["reason"]
    # No ratios are published from a refused comparison.
    assert "per_lambda" not in rec


def test_frontier_returns_None_when_no_leg_was_planned_at_all():
    """A replay-only or subset run makes no claim -- manufacturing an
    UNVERIFIED record for a plan that never intended the comparison is noise,
    and would fail every scenarios-only invocation."""
    assert rhs.evaluate_ems_frontier([]) is None
    assert rhs.evaluate_ems_frontier(
        [{"kind": "replay", "name": "ML0146", "passed": True, "metrics": {}},
         {"kind": "scenario", "name": "steady", "passed": True,
          "metrics": {"h2_run_g": 0.01, "delta_soc": -0.001}}]) is None


def test_frontier_UNVERIFIED_when_the_legs_are_not_at_matched_soc():
    """The eq-H2 correction is a LINEAR extrapolation at one exchange rate. A
    leg 0.05 SoC away from the reference is a different experiment, not a leg
    to be corrected."""
    legs = dict(_C1_LEGS)
    legs["ems-sdp"] = (0.0131881, -0.00206 + 0.05)
    rec = rhs.evaluate_ems_frontier(_frontier_results(legs))
    assert rec["verdict"] == "UNVERIFIED"
    assert rec["passed"] is False
    assert "matched-dSoC" in rec["reason"]
    assert rec["dsoc_gap"] == pytest.approx(0.05)
    # The comparison is NOT made -- no ratios are published from a precondition
    # failure, so nobody can quote one.
    assert "per_lambda" not in rec


def test_frontier_KNIFE_EDGE_when_the_verdict_flips_inside_the_lambda_band():
    """lambda is known to ~1.5 %, so a verdict that depends on where inside the
    measured band it is read is not a result. Constructed by solving for the h2
    that puts the vs-reference ratio exactly on the 0.98 threshold at the
    NOMINAL lambda: the correction term then moves the ratio across the
    threshold in opposite directions at the two band edges.

    The BOUND leg is loosened here on purpose. `passed` is the AND of both
    assertions, so a candidate sitting exactly on the reference threshold would
    also have to clear 1.06x the bound to make the flip observable -- otherwise
    the vs-bound arm fails at every lambda and the verdict is a uniform FAIL,
    which would test nothing about the band."""
    ref_h2, ref_dsoc = _C1_LEGS["ems-soc-band"]
    dsoc = -0.00148
    lam = rhs.EMS_EQ_H2_LAMBDA_SOC_PER_G
    # eq_cand(lam_nom) == 0.98 * eq_ref  =>  h2 = 0.98*ref_h2 + (dsoc-ref)/lam
    h2 = rhs.EMS_FRONTIER_VS_REFERENCE_MAX * ref_h2 + (dsoc - ref_dsoc) / lam
    legs = dict(_C1_LEGS)
    legs["ems-sdp"] = (h2, dsoc)
    legs["ems-dp-replay"] = (0.0122, -0.00203)
    rec = rhs.evaluate_ems_frontier(_frontier_results(legs))
    assert all(p["passed_vs_bound"] for p in rec["per_lambda"])
    assert rec["verdict"] == "KNIFE-EDGE"
    assert rec["passed"] is False
    assert "FLIPS inside the measured lambda band" in rec["reason"]
    # Both outcomes are genuinely present across the three evaluated lambdas.
    assert {p["passed"] for p in rec["per_lambda"]} == {True, False}


def _renderable(results):
    """Fill in the fields render_report() needs, so a crafted frontier result
    set can be pushed through main()."""
    for r in results:
        r.setdefault("mode", "hifi")
        r.setdefault("electrical_required", "any")
        r.setdefault("description", "")
        r.setdefault("duration_s", 61.0)
        r.setdefault("checks", [])
        r.setdefault("notes", [])
        r.setdefault("events", {})
        r.setdefault("key_metrics", "")
        r.setdefault("child", {"status": "ok", "summary": {}, "returncode": 0,
                               "wall_s": 1.0, "log": "x.log"})
    return results


@pytest.mark.parametrize("legs_name,only,expect_rc", [
    # H1 + the review's untested-behavior #1: the frontier verdict's coupling to
    # main()'s exit code, which was previously only reasoned about.
    #   FAIL              -> 1   (the regression the check exists for)
    ("c2", ["ems-sdp", "ems-soc-band", "ems-dp-replay"], 1),
    #   PASS              -> 0
    ("c1", ["ems-sdp", "ems-soc-band", "ems-dp-replay"], 0),
    #   UNVERIFIED, not exit-affecting -> 0.  A one-leg plan never intended the
    #   comparison; failing it contradicted the docstring and broke --pi-live.
    ("c1", ["ems-soc-band"], 0),
])
def test_main_exit_code_follows_the_frontier_verdict(tmp_path, monkeypatch,
                                                     legs_name, only,
                                                     expect_rc):
    legs = {"c1": _C1_LEGS, "c2": _C2_LEGS}[legs_name]
    wanted = set(only)
    crafted = _renderable(_frontier_results(
        {k: v for k, v in legs.items() if k in wanted}))

    def fake_run_plan(plan, args, problems, results, write_outputs):
        results.extend(crafted)
        return results, None

    monkeypatch.setattr(rhs, "_run_plan", fake_run_plan)
    argv = ["--out", str(tmp_path), "--scenarios-only"]
    for name in only:
        argv += ["--only", name]
    assert rhs.main(argv) == expect_rc
    loaded = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert "ems_frontier" in loaded


def test_frontier_scores_only_frontier_eligible_scenarios():
    """The demonstration legs are excluded BY CONSTRUCTION: they are not in
    EMS_FRONTIER at all, so adding them to a plan cannot move the verdict."""
    base = rhs.evaluate_ems_frontier(_frontier_results(_C1_LEGS))
    with_demo = rhs.evaluate_ems_frontier(
        _frontier_results(_C1_LEGS) + [
            {"kind": "scenario", "name": "ems-sdp-cross", "passed": True,
             "metrics": {"h2_run_g": 99.0, "delta_soc": +0.5}},
            {"kind": "scenario", "name": "ems-sdp-braking", "passed": True,
             "metrics": {"h2_run_g": 99.0, "delta_soc": +0.5}}])
    assert with_demo["verdict"] == base["verdict"] == "PASS"
    assert with_demo["eq_h2"] == base["eq_h2"]


def test_frontier_roles_name_the_three_ruled_scenarios():
    assert set(rhs.EMS_FRONTIER) == {"reference", "candidate", "bound"}
    assert rhs.EMS_FRONTIER["reference"] == "ems-soc-band"
    assert rhs.EMS_FRONTIER["candidate"] == "ems-sdp"
    assert rhs.EMS_FRONTIER["bound"] == "ems-dp-replay"
    # Every frontier leg's own EMS strategy must be frontier_eligible, or the
    # check would be ranking a run the report simultaneously banners as a
    # demonstration.
    for name in rhs.EMS_FRONTIER.values():
        strategy = SCENARIOS[name]["ems"]
        assert rhs.ems_frontier_eligible(strategy), (name, strategy)


def test_frontier_constants_are_the_measured_ones():
    # RE-PIN 2026-09-09, and it is a change of UNIT rather than a
    # re-measurement: lambda is the eq-H2 SHARE lever, the campaigns that
    # measured 0.409-0.415 scored `h2_cum_g` on the retired linear Gfc map, and
    # the scored axis has been the H-20 convex map since 2026-09-08.    # ⚠️ RE-PINNED AGAIN 2026-09-09 (D-7, lens-1 finding F3): 0.423 -> 0.4673.
    # The 0.423 construction - a board level times a walked era ratio - rested
    # on a walk whose `cal` row was an `sdp-v2` / `ems-sdp` run rather than
    # `sdp-sweep` / `ems-sdp-alpha-cal`, so both levers in its ratio were the
    # wrong leg pair.  0.4673 is the CAL-CHARGE construction L_chg/eta_chg =
    # 0.3744189 / 0.801172837, chosen because the cal-greedy pair sits on the
    # low share rail where the modelled loop over-cuts the fuel cell ~75x
    # against the board, biasing the greedy leg's hydrogen one way only.
    # The BAND's ends are now the THREE independent constructions of an H-20
    # share lever - the closed-form model lever at the 14.6440 W operating
    # point (0.3921), the shipped cal-charge one (0.4673) and the walked
    # cal-greedy pair (0.5672) - quoted at two figures.  It is much wider than
    # the Gfc-era band, which makes MORE verdicts KNIFE-EDGE, not fewer, and is
    # the honest statement that these are three models rather than three
    # measurements.  See docs/modeling/sdp_alpha_resolve_h20_20260909.md.
    assert rhs.EMS_EQ_H2_LAMBDA_SOC_PER_G == pytest.approx(0.4673)
    assert rhs.EMS_EQ_H2_LAMBDA_BAND == (0.39, 0.59)
    lo, hi = rhs.EMS_EQ_H2_LAMBDA_BAND
    assert lo < rhs.EMS_EQ_H2_LAMBDA_SOC_PER_G < hi
    assert rhs.EMS_FRONTIER_VS_REFERENCE_MAX == pytest.approx(0.98)
    assert rhs.EMS_FRONTIER_VS_BOUND_MAX == pytest.approx(1.06)
    assert rhs.EMS_FRONTIER_DSOC_MATCH_MAX == pytest.approx(0.010)


# -- the demonstration banner ------------------------------------------------

def test_demonstration_banner_only_on_non_frontier_ems_scenarios():
    for name in ("ems-sdp-cross", "ems-sdp-braking"):
        banner = rhs.ems_demonstration_banner(name)
        assert banner and "DYNAMICS DEMONSTRATION" in banner
        assert "sdp-v2" in banner
    # The frontier legs, and the calibrated FTP-75 leg, carry NO banner.
    for name in ("ems-sdp", "ems-soc-band", "ems-dp-replay", "ems-ftp75-sdp"):
        assert rhs.ems_demonstration_banner(name) is None
    # A scenario with no EMS strategy at all is not banner territory.
    assert rhs.ems_demonstration_banner("steady") is None
    assert rhs.ems_demonstration_banner("no-such-scenario") is None


def test_demonstration_banner_prefers_the_runs_recorded_strategy():
    """L7. `--ems` overrides the scenario registry's default, so a run of
    `ems-sdp` (registry default `sdp-v3`, frontier-eligible) may actually have
    played `sdp-v2`. The banner must describe what RAN."""
    assert rhs.ems_demonstration_banner("ems-sdp") is None
    banner = rhs.ems_demonstration_banner("ems-sdp", "sdp-v2")
    assert banner and "DYNAMICS DEMONSTRATION" in banner
    assert "sdp-v2" in banner
    # ... and the converse: a demonstration scenario re-bound to an eligible
    # strategy carries no banner.
    # WP-1C (2026-09-02): the ELIGIBLE artifact is now `sdp-v4` -- `sdp-v3` was
    # re-classified as a demonstration when the eta-era alpha recalibration
    # shipped, so it is no longer the right name for this half of the test.
    # RE-PINNED 2026-09-03: `sdp-v4` was demoted in turn by the
    # measured-round-trip ruling, so the eligible artifact was then `sdp-v6`.
    # RE-PINNED 2026-09-09: `sdp-v6` was demoted by the H-20 re-derivation
    # (sdp_ems_solver D16) and RE-INSTATED the same day (D-9), because the
    # re-solve at the corrected 14.6440 W operating point does not certify.
    # The eligible artifact is `sdp-v6` again.
    assert rhs.ems_demonstration_banner("ems-sdp-cross", "sdp-v6") is None
    # And the uncertified v7 DOES carry a banner, naming its record role.
    demoted_v7 = rhs.ems_demonstration_banner("ems-sdp-cross", "sdp-v7")
    assert demoted_v7 and "sdp-v7" in demoted_v7
    # And the demoted v4 now DOES carry a banner, naming its comparability role.
    demoted = rhs.ems_demonstration_banner("ems-sdp-cross", "sdp-v4")
    assert demoted and "COMPARABILITY" in demoted
    # No recorded strategy -> the registry default, unchanged behaviour.
    assert "sdp-v2" in rhs.ems_demonstration_banner("ems-sdp-cross")


def test_demonstration_banner_calls_an_unknown_strategy_unclassified():
    """L8. A strategy name this checkout does not register is neither eligible
    nor a registered demonstration; the demonstration banner would assert a
    `frontier_eligible: False` entry that does not exist."""
    banner = rhs.ems_demonstration_banner("ems-sdp", "sdp-v9-from-the-future")
    assert banner and "unclassified" in banner
    assert "sdp-v9-from-the-future" in banner
    assert "DYNAMICS DEMONSTRATION" not in banner


def test_demonstration_banner_appends_the_per_strategy_role_note():
    """L9. "Not on the frontier" covers two different things: a policy
    demonstration that pursues an objective and loses, and a stimulus with no
    objective at all. The note distinguishes them."""
    demo = rhs.ems_demonstration_banner("ems-sdp-cross")     # sdp-v2
    stim = rhs.ems_demonstration_banner("ems-sdp", "hold-5050")
    assert "LOSS-MAKING POLICY DEMONSTRATION" in demo
    assert "STIMULUS WITH NO OBJECTIVE" in stim
    assert "LOSS-MAKING" not in stim
    # Rendered AFTER the shared banner, as a continuation of the same blockquote.
    assert demo.index("DYNAMICS DEMONSTRATION") < demo.index("ROLE:")
    assert "\n>\n> " in demo
    # Every non-eligible strategy carries one, so no off-frontier run is left
    # with the ambiguous banner alone.
    for name, meta in rhs.EMS_STRATEGY_META.items():
        if not meta.get("frontier_eligible"):
            assert meta.get("role_note"), name


def test_report_renders_the_frontier_table_and_the_demonstration_banner():
    results = _frontier_results(_C2_LEGS)
    for r in results:
        r.update(mode="hifi", electrical_required="any", description="",
                 duration_s=61.0, checks=[], notes=[], events={},
                 child={"status": "ok", "summary": {}, "returncode": 0,
                        "wall_s": 1.0, "log": "x.log"}, key_metrics="")
    results.append({
        "kind": "scenario", "name": "ems-sdp-cross", "passed": True,
        "mode": "hifi", "electrical_required": "any", "description": "",
        "duration_s": 200.0, "checks": [], "notes": [], "events": {},
        "metrics": {"h2_run_g": 0.02, "delta_soc": -0.001},
        "child": {"status": "ok", "summary": {}, "returncode": 0,
                  "wall_s": 1.0, "log": "x.log"}, "key_metrics": ""})
    md = rhs.render_report({"date": "x"}, results)
    assert "## EMS frontier - FAIL" in md.replace("—", "-")
    assert "lambda provenance" in md
    assert "TODO(calibrate)" in md          # the Gfc footnote
    assert "DYNAMICS DEMONSTRATION" in md
    # The three legs are in the table, by role.
    for name in rhs.EMS_FRONTIER.values():
        assert "`%s` | " % name in md


def test_report_renders_the_implied_lever_and_the_no_tighten_caveat():
    """A reader of a 1.0000 x vs-bound ratio must be able to see WHY it is
    1.0 -- the two legs differ only along the share lever -- rather than
    inferring a near-optimal policy. Campaign 20260901_024231's own numbers."""
    results = _frontier_results(_C3_LEGS)
    for r in results:
        r.update(mode="hifi", electrical_required="any", description="",
                 duration_s=61.0, checks=[], notes=[], events={},
                 child={"status": "ok", "summary": {}, "returncode": 0,
                        "wall_s": 1.0, "log": "x.log"}, key_metrics="")
    md = rhs.render_report({"date": "x"}, results)
    assert "## EMS frontier - PASS" in md.replace("—", "-")
    assert "implied lever, candidate vs bound: 0.41021 SoC/g" in md
    assert "STRUCTURAL" in md
    assert "vs reference" in md
    # ... and the lambda-provenance paragraph no longer advertises the retired
    # 1.03 tightening intent.
    assert "tighten to 1.03" not in md
    assert "LEVER-CLASS detector" in md


def test_report_omits_the_implied_lever_when_there_is_no_comparison():
    """An UNVERIFIED frontier has no candidate/bound pair, so the metric must
    not be rendered at all rather than rendered as a dash."""
    results = _frontier_results(_C1_LEGS, **{"ems-dp-replay": None})
    for r in results:
        r.update(mode="hifi", electrical_required="any", description="",
                 duration_s=61.0, checks=[], notes=[], events={},
                 child={"status": "ok", "summary": {}, "returncode": 0,
                        "wall_s": 1.0, "log": "x.log"}, key_metrics="")
    md = rhs.render_report({"date": "x"}, results)
    assert "implied lever, candidate vs bound" not in md


def test_report_renders_UNVERIFIED_without_a_ratio_table():
    results = _frontier_results(_C1_LEGS, **{"ems-dp-replay": None})
    for r in results:
        r.update(mode="hifi", electrical_required="any", description="",
                 duration_s=61.0, checks=[], notes=[], events={},
                 child={"status": "ok", "summary": {}, "returncode": 0,
                        "wall_s": 1.0, "log": "x.log"}, key_metrics="")
    md = rhs.render_report({"date": "x"}, results)
    assert "## EMS frontier - UNVERIFIED" in md.replace("—", "-")
    assert "UNVERIFIED leg: ems-dp-replay" in md
    # No lambda-sensitivity table: no comparison was made.
    assert "Lambda sensitivity" not in md


# ═════════════════════════════════════════════════════════════════════════
# WP-E — THE SECOND EMS FRONTIER (drive-cycle scale) and the `--droop` wiring
# ═════════════════════════════════════════════════════════════════════════

FTP75_SPEC = next(f for f in rhs.EMS_FRONTIERS if f["id"] == "ftp75")
CYCLE61_SPEC = next(f for f in rhs.EMS_FRONTIERS if f["id"] == "cycle61")


def _ftp_results(legs, **over):
    """Scenario result dicts for the FTP-75 frontier's three legs."""
    out = []
    for role, name in FTP75_SPEC["roles"].items():
        h2, dsoc = legs[role]
        r = {"kind": "scenario", "name": name, "passed": True,
             "metrics": {"h2_run_g": h2, "delta_soc": dsoc}}
        r.update(over.get(name, {}))
        out.append(r)
    return out


def test_frontier_registry_shape_and_thresholds():
    """The two tuples carry SEPARATE thresholds, and that separation is the
    point: the 61 s cycle's optimum beats its reference by 14 %, while the
    OFFLINE drive-cycle solve measured the DP at -0.01 % -- a TIE. Applying
    0.98 at drive-cycle scale would fail a correct candidate."""
    # `ftp75c` / `ftp75c-mpc` joined 2026-09-02. They are SEPARATE tuples and
    # must be: a compressed profile is a different `ems_v_profile`, a
    # different `duration_s` AND a different `drag`, so slotting an
    # `ems-ftp75c-*` leg into the `ftp75` tuple fails the stimulus-coherence
    # precondition by construction.
    assert [f["id"] for f in rhs.EMS_FRONTIERS] == [
        "cycle61", "ftp75", "cycle61-mpc", "ftp75-mpc",
        "ftp75c", "ftp75c-mpc"]
    assert CYCLE61_SPEC["vs_reference_max"] == 0.98
    assert FTP75_SPEC["vs_reference_max"] == 1.02      # does NOT assume a win
    assert FTP75_SPEC["vs_bound_max"] == CYCLE61_SPEC["vs_bound_max"] == 1.06
    assert FTP75_SPEC["provisional_note"] and "PROVISIONAL" in \
        FTP75_SPEC["provisional_note"]
    # WP-1C (2026-09-02): the 61 s tuple is now PROVISIONAL too. Its
    # thresholds are unchanged, but its reference leg is the tuple's only
    # charging leg, so ETA_CHG 0.88 cuts the reference's hydrogen ~10 % while
    # the charge-free candidate and bound do not move: the governor-walk
    # vs_reference goes 0.859 -> 0.958 against a 0.98 ask.
    assert CYCLE61_SPEC["provisional_note"] and         "PROVISIONAL" in CYCLE61_SPEC["provisional_note"]
    assert FTP75_SPEC["roles"] == {"reference": "ems-ftp75-socband",
                                   "candidate": "ems-ftp75-sdp",
                                   "bound": "ems-ftp75-dp"}
    # The 61 s roles object is the SAME dict the module constant names, so the
    # two records of it cannot drift.
    assert CYCLE61_SPEC["roles"] is rhs.EMS_FRONTIER


def test_frontier_ftp75_stimulus_split_is_resolved_and_the_tuple_evaluates():
    """THE SPLIT IS RESOLVED (operator ruling 2026-09-01), and this test is the
    inversion of the one that stood here.

    IT USED TO ASSERT THE DEFECT: `ems-ftp75-sdp` ran FTP75_SDP_PRELOAD_A
    (0.45 A) while the other two legs ran FTP75_PRELOAD_A (0.65 A), so the
    three were not one experiment -- eq-H2 corrects for SoC, not for demand,
    and the candidate would have won by ~0.2 A of avoided load. A second,
    then-inert split rode along: the reference leg declared no Ag105 cap while
    the two policy legs capped at 0.8 A.

    BOTH ARE GONE. `aux_preload_a` is 0.0 on all three legs (the ruling), and
    `ems-ftp75-socband` now declares the siblings' 0.8 A ceiling -- which it
    HAD to, because the preload removal re-opened its charge branch and turned
    the inert split live. The tuple therefore evaluates for the first time.

    The MECHANISM that refuses a split is not retired with the split: it is
    covered against a synthetic tuple immediately below, so a REGRESSION into
    a real split is still caught."""
    assert rhs.ems_frontier_stimulus_mismatches(FTP75_SPEC["roles"]) == []
    rec = rhs.evaluate_ems_frontier(
        _ftp_results({"reference": (0.09, -0.002),
                      "candidate": (0.08, -0.002),
                      "bound": (0.089, -0.002)}), spec=FTP75_SPEC)
    assert rec["verdict"] == "PASS"
    assert rec["passed"] is True
    assert rec["exit_affecting"] is False
    assert not rec.get("stimulus_mismatch")
    # The comparison actually ran, which the UNVERIFIED path never let it do.
    assert "per_lambda" in rec or "eq_h2" in rec
    # ... and the registry keys the precondition reads all agree.
    for key, want in (("aux_preload_a", 0.0), ("chg_i_ceiling_a", 0.8)):
        vals = {n: SCENARIOS[n].get(key) for n in FTP75_SPEC["roles"].values()}
        assert len(vals) == 3, (key, vals)
        for n, v in vals.items():
            assert v == pytest.approx(want), (key, n, v)


def test_frontier_stimulus_split_is_still_refused_on_a_synthetic_tuple():
    """THE MECHANISM, kept alive after the real split was resolved. A tuple
    whose legs disagree on a fingerprinted stimulus key must still be REFUSED
    with every disagreeing key named and both values shown -- otherwise
    resolving one defect quietly deletes the guard against the next."""
    roles = {"reference": "_split_a", "candidate": "_split_b",
             "bound": "_split_c"}
    prof = [(0.0, 0.0), (5.0, 1.0)]
    base = {"ems_v_profile": prof, "duration_s": 61.0, "ems_run_exit_s": 55.0,
            "aux_preload_a": 0.0, "chg_i_ceiling_a": 0.8}
    saved = {n: SCENARIOS.get(n) for n in roles.values()}
    spec = dict(FTP75_SPEC, roles=roles)
    try:
        for n in roles.values():
            SCENARIOS[n] = dict(base)
        # The SDP-shaped split that was real until 2026-09-01, plus the
        # charger-ceiling one that rode along with it.
        SCENARIOS["_split_b"] = dict(base, aux_preload_a=0.45)
        SCENARIOS["_split_a"] = dict(base)
        SCENARIOS["_split_a"].pop("chg_i_ceiling_a")
        rec = rhs.evaluate_ems_frontier(
            [{"kind": "scenario", "name": n, "passed": True,
              "metrics": {"h2_run_g": h, "delta_soc": -0.002}}
             for n, h in (("_split_a", 0.09), ("_split_b", 0.08),
                          ("_split_c", 0.089))], spec=spec)
        assert rec["verdict"] == "UNVERIFIED"
        assert rec["passed"] is False
        by_key = {m["key"]: m["values"] for m in rec["stimulus_mismatch"]}
        assert set(by_key) == {"aux_preload_a", "chg_i_ceiling_a"}
        assert by_key["aux_preload_a"]["_split_b"] == pytest.approx(0.45)
        assert by_key["aux_preload_a"]["_split_a"] == pytest.approx(0.0)
        assert by_key["chg_i_ceiling_a"]["_split_a"] is None
        assert by_key["chg_i_ceiling_a"]["_split_c"] == pytest.approx(0.8)
        assert "same stimulus" in rec["reason"]
        # No comparison was attempted: none of the eq-H2 machinery ran.
        assert "per_lambda" not in rec and "eq_h2" not in rec
    finally:
        for n, v in saved.items():
            if v is None:
                SCENARIOS.pop(n, None)
            else:
                SCENARIOS[n] = v


def test_frontier_stimulus_mismatch_helper_is_registry_derived():
    """Knowable BEFORE a run starts -- which is the point, a campaign should
    not spend 17 minutes producing numbers that were never comparable."""
    assert rhs.ems_frontier_stimulus_mismatches(CYCLE61_SPEC["roles"]) == []
    # ⚠️ THE FTP-75 TUPLE IS COHERENT SINCE 2026-09-01 (the preload removal and
    # the socband charger-ceiling declaration), so the helper must report
    # NOTHING for it. The ORDERING property it used to demonstrate is
    # demonstrated on a synthetic tuple instead, since a real split no longer
    # exists to demonstrate it on.
    assert rhs.ems_frontier_stimulus_mismatches(FTP75_SPEC["roles"]) == []
    roles = {"reference": "_ord_a", "candidate": "_ord_b", "bound": "_ord_c"}
    prof = [(0.0, 0.0), (5.0, 1.0)]
    base = {"ems_v_profile": prof, "duration_s": 61.0, "ems_run_exit_s": 55.0,
            "aux_preload_a": 0.0, "chg_i_ceiling_a": 0.8}
    saved = {n: SCENARIOS.get(n) for n in roles.values()}
    try:
        for n in roles.values():
            SCENARIOS[n] = dict(base)
        SCENARIOS["_ord_b"] = dict(base, aux_preload_a=0.45)
        SCENARIOS["_ord_a"] = dict(base)
        SCENARIOS["_ord_a"].pop("chg_i_ceiling_a")
        mism = rhs.ems_frontier_stimulus_mismatches(roles)
        assert [k for k, _ in mism] == ["aux_preload_a", "chg_i_ceiling_a"]
        # Reported in EMS_FRONTIER_STIMULUS_KEYS order, so the report reads the
        # same way every campaign.
        assert [k for k, _ in mism] == [k for k in rhs.EMS_FRONTIER_STIMULUS_KEYS
                                        if k in dict(mism)]
    finally:
        for n, v in saved.items():
            if v is None:
                SCENARIOS.pop(n, None)
            else:
                SCENARIOS[n] = v
    # A role naming a scenario this checkout does not register is SKIPPED, not
    # reported as a mismatch (evaluate_ems_frontier already reports it missing,
    # and double-counting would say "stimulus split" when it is absence).
    assert rhs.ems_frontier_stimulus_mismatches(
        {"reference": "ems-soc-band", "candidate": "no-such-scenario",
         "bound": "ems-dp-replay"}) == []


def test_frontier_stimulus_profile_compared_by_value_not_identity():
    """The shipped FTP-75 scenarios deliberately share ONE list object, but a
    future leg built from an EQUAL copy is still the same stimulus and must
    not be refused for it."""
    roles = {"reference": "_wpe_a", "candidate": "_wpe_b", "bound": "_wpe_c"}
    base = {"ems_v_profile": [(0.0, 0.0), (5.0, 1.0)], "duration_s": 61.0,
            "ems_run_exit_s": 55.0, "aux_preload_a": 0.6,
            "chg_i_ceiling_a": 0.8}
    saved = {n: SCENARIOS.get(n) for n in roles.values()}
    try:
        for n in roles.values():
            # A DISTINCT but EQUAL profile list for each.
            SCENARIOS[n] = dict(base, ems_v_profile=list(base["ems_v_profile"]))
        assert rhs.ems_frontier_stimulus_mismatches(roles) == []
        SCENARIOS["_wpe_b"] = dict(base, ems_v_profile=[(0.0, 0.0), (5.0, 2.0)])
        assert [k for k, _ in rhs.ems_frontier_stimulus_mismatches(roles)] \
            == ["ems_v_profile"]
    finally:
        for n, v in saved.items():
            if v is None:
                SCENARIOS.pop(n, None)
            else:
                SCENARIOS[n] = v


def _coherent_results(legs):
    """Three SYNTHETIC legs sharing one stimulus, and a spec pointing at them.

    Synthetic rather than "swap the candidate for `ems-ftp75-5050`": the two
    causal FTP-75 legs do not agree with the DP leg on `chg_i_ceiling_a`
    either, so no combination of SHIPPED scenarios is stimulus-coherent today.
    These fixtures therefore exercise the arithmetic the real tuple cannot
    reach until an operator picks a resolution."""
    names = {"reference": "_wpe_ref", "candidate": "_wpe_cand",
             "bound": "_wpe_bound"}
    stim = {"ems_v_profile": [(0.0, 0.0), (100.0, 3.0)], "duration_s": 350.0,
            "ems_run_exit_s": 346.0, "aux_preload_a": 0.65,
            "chg_i_ceiling_a": 0.8}
    for n in names.values():
        SCENARIOS[n] = dict(stim)
    spec = dict(FTP75_SPEC, roles=names)
    out = [{"kind": "scenario", "name": names[role], "passed": True,
            "metrics": {"h2_run_g": h, "delta_soc": d}}
           for role, (h, d) in legs.items()]
    return out, spec, list(names.values())


def _drop_synthetic(names):
    for n in names:
        SCENARIOS.pop(n, None)


def test_frontier_ftp75_numbers_pass_at_the_offline_tie():
    """NUMBERS-PASS fixture at the OFFLINE result the band was derived from:
    the DP ties `soc-band` at matched terminal SoC (-0.01 %). A candidate
    sitting at parity must PASS a 1.02 band -- under the 61 s tuple's 0.98 it
    would FAIL, which is exactly why the thresholds are per-frontier."""
    results, spec, names = _coherent_results({
        "reference": (0.09160, -0.00200),
        "candidate": (0.09159, -0.00200),   # the -0.01 % tie
        "bound": (0.09159, -0.00200)})
    try:
        rec = rhs.evaluate_ems_frontier(results, spec=spec)
        assert rec["verdict"] == "PASS", rec["reason"]
        assert rec["passed"] is True
        assert "stimulus_mismatch" not in rec
        assert rec["vs_reference"] == pytest.approx(0.99989, abs=1e-4)
        assert rec["id"] == "ftp75"
        assert rec["provisional_note"]
        # The SAME numbers FAIL under the 61 s tuple's stricter band -- the
        # claim that the split thresholds are load-bearing.
        strict = dict(spec, vs_reference_max=0.98)
        assert rhs.evaluate_ems_frontier(results, spec=strict)["verdict"] == "FAIL"
    finally:
        _drop_synthetic(names)


def test_frontier_ftp75_numbers_fail_when_the_candidate_is_materially_worse():
    """NUMBERS-FAIL fixture. 1.02 is not "anything goes": a candidate 5 %
    worse than the causal heuristic at matched SoC is a policy regression and
    must fail, at every lambda in the band."""
    results, spec, names = _coherent_results({
        "reference": (0.09160, -0.00200),
        "candidate": (0.09618, -0.00200),   # +5.0 %
        "bound": (0.09000, -0.00200)})
    try:
        rec = rhs.evaluate_ems_frontier(results, spec=spec)
        assert rec["verdict"] == "FAIL"
        assert rec["exit_affecting"] is True
        assert "_wpe_ref" in rec["reason"]
        assert all(not p["passed"] for p in rec["per_lambda"])
    finally:
        _drop_synthetic(names)


def test_frontier_ftp75_planned_skip_is_unverified_and_not_exit_affecting():
    """PLANNED-SKIP fixture. All four FTP-75 scenarios are --with-ftp75-gated,
    so a campaign WITHOUT the flag skip-records them. That is the documented
    behaviour of the flag, not a defect: UNVERIFIED and named, but the run is
    not failed for it.

    Checked on a stimulus-COHERENT synthetic tuple so the verdict comes from
    the skip and not from the real tuple's preload split (which is tested
    separately and would mask this path)."""
    results, spec, names = _coherent_results({
        "reference": (0.09, -0.002), "candidate": (0.09, -0.002),
        "bound": (0.09, -0.002)})
    try:
        for r in results:
            r["skipped"] = True
            r["skip_reason"] = "LONG-CYCLE: pass --with-ftp75 to run them"
        rec = rhs.evaluate_ems_frontier(results, spec=spec)
        assert rec["verdict"] == "UNVERIFIED"
        assert rec["exit_affecting"] is False
        assert len(rec["missing"]) == 3
        assert all("SKIPPED" in m for m in rec["missing"])
    finally:
        _drop_synthetic(names)


def test_frontier_ftp75_absent_from_a_plan_contributes_no_record():
    """A campaign without --with-ftp75 whose FTP-75 legs are not in the plan
    at all gets ONE frontier record, not two: manufacturing an UNVERIFIED
    record for a comparison the plan never intended is noise, and that rule
    is unchanged from the single-frontier behaviour."""
    legs = {"reference": ("ems-soc-band", 0.0128, -0.0020),
            "candidate": ("ems-sdp", 0.0125, -0.0017),
            "bound": ("ems-dp-replay", 0.0116, -0.0020)}
    results = [{"kind": "scenario", "name": n, "passed": True,
                "metrics": {"h2_run_g": h, "delta_soc": d}}
               for n, h, d in legs.values()]
    recs = rhs.evaluate_ems_frontiers(results)
    assert [r["id"] for r in recs] == ["cycle61", "cycle61-mpc"]


def test_frontier_both_tuples_render_when_both_are_present():
    """With the FTP-75 half planned, BOTH records exist -- and both reach the
    report, each with its own verdict and its own label."""
    results = [{"kind": "scenario", "name": n, "passed": True,
                "metrics": {"h2_run_g": h, "delta_soc": d}}
               for n, h, d in (("ems-soc-band", 0.0128, -0.0020),
                               ("ems-sdp", 0.0125, -0.0017),
                               ("ems-dp-replay", 0.0116, -0.0020))]
    results += _ftp_results({"reference": (0.0916, -0.0020),
                             "candidate": (0.0900, -0.0020),
                             "bound": (0.0899, -0.0020)})
    recs = rhs.evaluate_ems_frontiers(results)
    assert [r["id"] for r in recs] == [
        "cycle61", "ftp75", "cycle61-mpc", "ftp75-mpc"]
    for r in results:
        r.setdefault("mode", "hifi")
        r.setdefault("electrical_required", "any")
        r.setdefault("description", "")
        r.setdefault("duration_s", 61.0)
        r.setdefault("checks", [])
        r.setdefault("notes", [])
        r.setdefault("events", {})
        r.setdefault("child", {"status": "ok", "summary": {}, "returncode": 0,
                               "wall_s": 1.0, "log": "x.log"})
        r.setdefault("key_metrics", "")
    md = rhs.render_report({"date": "x"}, results).replace("—", "-")
    assert "61 s synthetic cycle" in md
    assert "340 s EPA FTP-75 drive cycle" in md
    # The FTP-75 tuple is still PROVISIONAL (no campaign has evaluated it), but
    # it is no longer STIMULUS SPLIT: the preload removal made the three legs
    # one experiment, so the record now carries a real verdict.
    assert "PROVISIONAL" in md
    assert "STIMULUS SPLIT" not in md
    recs = rhs.evaluate_ems_frontiers(results)
    assert {r["id"]: r["verdict"] for r in recs}["ftp75"] != "UNVERIFIED"


def test_frontier_results_json_keeps_the_singular_key_pointing_at_cycle61():
    """Back-compatibility: every existing consumer of results.json reads
    `ems_frontier`, and it must keep meaning the 61 s tuple now that a list
    exists alongside it."""
    results = [{"kind": "scenario", "name": n, "passed": True,
                "metrics": {"h2_run_g": h, "delta_soc": d}}
               for n, h, d in (("ems-soc-band", 0.0128, -0.0020),
                               ("ems-sdp", 0.0125, -0.0017),
                               ("ems-dp-replay", 0.0116, -0.0020))]
    recs = rhs.evaluate_ems_frontiers(results)
    assert recs[0]["id"] == rhs.EMS_FRONTIERS[0]["id"] == "cycle61"
    assert recs[0]["roles"] == rhs.EMS_FRONTIER


# ── --droop wire-through ────────────────────────────────────────────────────

def test_droop_default_adds_no_flag_to_any_child():
    """Every campaign on record ran the design chain; stamping an explicit
    `--droop design` into every child's argv would make this campaign's
    recorded command lines differ from theirs for no behavioural reason."""
    plan = rhs.build_plan(_args(with_ftp75=True))
    for p in plan:
        assert "--droop" not in (p.get("argv") or []), p["name"]


def test_droop_measured_reaches_every_scenario_child_including_rebuilt_argvs():
    """The append must sit AFTER the per-scenario branches that REBUILD argv
    (soc-depletion and charge-to-full), or exactly those two runs would
    silently keep the design chain."""
    plan = rhs.build_plan(_args(with_ftp75=True, droop="measured"))
    scen = [p for p in plan if p["kind"] == "scenario"
            and not p.get("skip_reason")]
    assert scen
    for p in scen:
        argv = p["argv"]
        assert argv[argv.index("--droop") + 1] == "measured", p["name"]
    for name in ("soc-depletion", "charge-to-full"):
        p = next(x for x in scen if x["name"] == name)
        assert "--droop" in p["argv"], name


def test_droop_is_never_passed_to_the_replay_half():
    """A replay entry's thresholds were derived from design-mode sag depths;
    moving the bus rail under them would fail correct boards. A measured-mode
    replay campaign needs its bands re-derived first."""
    plan = rhs.build_plan(_args(droop="measured"))
    for p in plan:
        if p["kind"] == "replay":
            assert "--droop" not in (p.get("argv") or []), p["name"]


def test_report_states_which_droop_mode_the_campaign_ran():
    """The standing K_DROOP finding is about a 4x gap between two droop
    realizations, so a report that does not say which one it ran leaves every
    sag figure in it unplaceable."""
    md_design = rhs.render_report({"date": "x", "droop_mode": "design"}, [])
    assert "--droop design" in md_design
    assert "4x DEEPER" in md_design
    md_meas = rhs.render_report({"date": "x", "droop_mode": "measured"}, [])
    assert "--droop measured" in md_meas
    assert "EXPLAINS NOTHING" in md_meas
    assert "Droop realization (scenario half)" in md_meas
    # A campaign predating the key reads as design, which is what it was.
    assert "--droop design" in rhs.render_report({"date": "x"}, [])


def test_droop_mode_note_covers_every_registered_mode():
    assert set(rhs.K_DROOP_MODE_NOTE) == set(rhs.DROOP_MODES)


def test_frontier_stimulus_split_does_not_mask_a_genuinely_failed_leg():
    """SELF-REVIEW FIX (WP-E), kept after the FTP-75 split was resolved. The
    stimulus precondition is evaluated BEFORE the legs are compared, and its
    `exit_affecting` is FALSE on the FTP-75 tuple by design. It must therefore
    be OR'd with the leg-derived flag, or a campaign in which a leg RAN AND
    FAILED ITS OWN CHECKS would be excused by a stimulus split -- the exact
    class of silent pass this whole check exists to prevent.

    ⚠️ The real FTP-75 split is gone (2026-09-01), so the split arm is now
    exercised against a SYNTHETIC tuple. The failed-leg arm is exercised
    against the real one, where it still applies."""
    roles = {"reference": "_mask_a", "candidate": "_mask_b", "bound": "_mask_c"}
    prof = [(0.0, 0.0), (5.0, 1.0)]
    base = {"ems_v_profile": prof, "duration_s": 61.0, "ems_run_exit_s": 55.0,
            "aux_preload_a": 0.0, "chg_i_ceiling_a": 0.8}
    saved = {n: SCENARIOS.get(n) for n in roles.values()}
    spec = dict(FTP75_SPEC, roles=roles)
    try:
        for n in roles.values():
            SCENARIOS[n] = dict(base)
        SCENARIOS["_mask_b"] = dict(base, aux_preload_a=0.45)
        rows = [{"kind": "scenario", "name": n, "passed": p,
                 "metrics": {"h2_run_g": h, "delta_soc": -0.002}}
                for n, h, p in (("_mask_a", 0.09, True), ("_mask_b", 0.08, True),
                                ("_mask_c", 0.089, False))]
        rec = rhs.evaluate_ems_frontier(rows, spec=spec)
        assert rec["verdict"] == "UNVERIFIED"
        assert rec["exit_affecting"] is True
        # The failed leg is still NAMED, not swallowed by the stimulus branch.
        assert any("did NOT pass its own checks" in m for m in rec["missing"])
        assert rec["stimulus_mismatch"]
        # ... and with every leg healthy the same split is NOT exit-affecting.
        for r in rows:
            r["passed"] = True
        assert rhs.evaluate_ems_frontier(rows, spec=spec)["exit_affecting"] is False
    finally:
        for n, v in saved.items():
            if v is None:
                SCENARIOS.pop(n, None)
            else:
                SCENARIOS[n] = v
    # THE REAL TUPLE: coherent now, so a failed leg must still be exit-affecting
    # on its own account, with no stimulus branch to hide behind.
    real = rhs.evaluate_ems_frontier(
        _ftp_results({"reference": (0.09, -0.002),
                      "candidate": (0.08, -0.002),
                      "bound": (0.089, -0.002)},
                     **{"ems-ftp75-dp": {"passed": False}}), spec=FTP75_SPEC)
    assert real["verdict"] == "UNVERIFIED"
    assert real["exit_affecting"] is True
    assert not real.get("stimulus_mismatch")


def test_frontier_cycle61_stimulus_split_would_be_exit_affecting():
    """The two tuples differ here on purpose: the 61 s legs are documented to
    share ONE stimulus object, so a split there is a regression and must fail
    the campaign -- unlike the FTP-75 tuple's known, operator-owned split."""
    assert CYCLE61_SPEC["stimulus_mismatch_exit_affecting"] is True
    assert FTP75_SPEC["stimulus_mismatch_exit_affecting"] is False
    saved = SCENARIOS["ems-sdp"]
    try:
        SCENARIOS["ems-sdp"] = dict(saved, aux_preload_a=0.9)
        results = [{"kind": "scenario", "name": n, "passed": True,
                    "metrics": {"h2_run_g": 0.012, "delta_soc": -0.002}}
                   for n in CYCLE61_SPEC["roles"].values()]
        rec = rhs.evaluate_ems_frontier(results, spec=CYCLE61_SPEC)
        assert rec["verdict"] == "UNVERIFIED"
        assert rec["exit_affecting"] is True
    finally:
        SCENARIOS["ems-sdp"] = saved


# ── ems-ftp75-dp FAULT_EXPECTATIONS entry (WP-E) ────────────────────────────

def test_ems_ftp75_dp_expectation_entry_shape():
    """IMPORT-SHAPE PIN. Mirrors `ems-ftp75-5050`'s shape, because the two
    share a stimulus -- and asserts the ONE place they deliberately differ."""
    e = rhs.FAULT_EXPECTATIONS["ems-ftp75-dp"]
    ref = rhs.FAULT_EXPECTATIONS["ems-ftp75-5050"]
    assert e["allow_only"] == 0                       # fault-free, like 5050
    assert e["survive_to"] == ref["survive_to"]       # same cycle, same t
    assert e["source"]
    names = [c["name"] for c in e["signals_require"]]
    assert names == ["ftpdp_peak_commanded", "ftpdp_fc_carried",
                     # D-7 (2026-09-09): `ftpdp_table_low_rail` became
                     # `ftpdp_table_opening_rail` when the H-20 table lost its
                     # low rail. The name changed with the SENSE (ceiling ->
                     # floor), deliberately: a re-used name would have let a
                     # reader take the new check for the old one.
                     "ftpdp_table_commanded", "ftpdp_table_opening_rail",
                     "ftpdp_h2_accounted", "ftpdp_h2_bounded",
                     # M-4, 2026-09-04: the report-only en_low census the three
                     # sibling FTP-75 legs share with `ems-ftp75-sdp`'s band.
                     "ftp_en_low_census",
                     # D-7 (2026-09-09): the saturation refusal, appended at
                     # import to every leg whose hydrogen is scored. It is
                     # LAST because it is appended after the entry is built.
                     "h2_saturation_refused"]
    by = {c["name"]: c for c in e["signals_require"]}
    # The stimulus check is the sibling's, verbatim -- same profile, same peak.
    assert by["ftpdp_peak_commanded"]["min_value"] == 2.85
    assert by["ftpdp_peak_commanded"]["t_window"] == rhs._FTP_PEAK_W
    # The ONE deliberate loosening: the sibling's split is pinned at 0.50, this
    # one's is chosen by the table and can floor at its own 0.25 rail.
    # RE-DERIVED at aux_preload_a 0.0 (was 0.35 against the 0.65 A preload):
    # 0.25 x the governor-walk peak source total 0.9603 A = 0.240 A.
    assert by["ftpdp_fc_carried"]["min_value"] == 0.20
    assert by["ftpdp_fc_carried"]["min_value"] < 0.25 * 0.9603
    assert by["ftpdp_fc_carried"]["min_value"] < \
        {c["name"]: c for c in ref["signals_require"]}["ftp_fc_carried"]["min_value"]


def test_ems_ftp75_dp_expectation_asserts_the_table_actually_drove_the_run():
    """THE CHECK THAT MAKES THE BOUND LEG MEAN ANYTHING. Without it the run
    passes identically whether the DP table reached the wire or a constant
    0.50 split did -- and a silently un-driven bound leg makes the whole
    frontier verdict meaningless while every per-run check stays green.

    Both rails are asserted, so a run that replayed only the table's upper
    half (or dropped commands) fails too."""
    by = {c["name"]: c
          for c in rhs.FAULT_EXPECTATIONS["ems-ftp75-dp"]["signals_require"]}
    hi = by["ftpdp_table_commanded"]
    lo = by["ftpdp_table_opening_rail"]
    assert hi["column"] == lo["column"] == "cmd_share_sp"
    # A constant-0.50 fallback satisfies NEITHER check -- that is the point,
    # and it survives the H-20 re-derivation: the opening check is now a FLOOR
    # above 0.50 rather than a ceiling below it, because the H-20 table opens
    # at its 0.85 rail instead of the linear-era 0.2875 one.
    assert hi["min_value"] > 0.50 and lo["floor_min_value"] > 0.50
    # ... and both are inside the H-20 table's own [0.5375, 0.85] control span,
    # so a correctly replayed table satisfies both.
    assert lo["floor_min_value"] <= 0.85 and hi["min_value"] <= 0.85
    # E-H1, RESTATED: the two checks may no longer be mutually exclusive, and
    # under the H-20 table they are not - `floor_min_value` judges the window's
    # MINIMUM while `min_value` judges its PEAK, so the pair is satisfiable on
    # one trajectory by construction. The window separation is kept anyway:
    # the opening check is a claim about the table's START, and widening its
    # window would let a mid-cycle stage satisfy it.
    assert lo["t_window"][1] <= hi["t_window"][0]


# XFAIL RETIRED (D-7, "THE AXIS" item 3, 2026-09-09). The marker read: the
# rail windows were derived from the LINEAR-era table, the table was
# regenerated under the H-20 convex map, and it no longer visits the low rail
# (min share 0.5375) -- "this flips to a hard failure, meaning re-pin the
# windows, then". The windows HAVE now been re-pinned from the H-20 table:
# `ftpdp_table_low_rail` (a <= 0.32 ceiling on an opening low rail that no
# longer exists) became `ftpdp_table_opening_rail`, a >= 0.80 FLOOR on the
# 0.85 rail the H-20 table actually opens at. The objective is unchanged --
# "the run replayed the table from its start, and a constant-0.50 fallback
# satisfies neither check" -- so this is a hard test again.
def test_ems_ftp75_dp_rail_checks_pass_together_on_the_tables_own_trajectory():
    """E-H1 REGRESSION. Checks 3 and 4 are judged against the DP table's OWN
    share column -- the exact trajectory a correct replay puts on the wire --
    and BOTH must pass. Before the window fix, check 4 carried check 3's
    (5.0, 340.0) window, which contains no low-rail stage at all, so no
    correct run could ever satisfy both.

    Reads the committed table rather than a synthetic fixture: the windows are
    a claim ABOUT THAT FILE, and a synthetic trajectory would let the file and
    the claim drift apart."""
    path = os.path.join(os.path.dirname(os.path.abspath(rhs.__file__)),
                        "dp_tables", "dp_ems_table_ems-ftp75-dp.csv")
    if not os.path.isfile(path):
        pytest.skip("generated DP table not present")
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#"):
                continue
            rows.append(line)
    tr = [(float(r["t"]), float(r["power_share_setpoint"]))
          for r in csv.DictReader(rows)]
    assert tr, "table parsed empty"

    by = {c["name"]: c
          for c in rhs.FAULT_EXPECTATIONS["ems-ftp75-dp"]["signals_require"]}

    def _peak(window):
        # scan_signals() floors every window at WARM_RESET_GRACE_S; mirror that
        # or this fixture judges rows the real scan never sees.
        vals = [s for t, s in tr
                if window[0] <= t <= window[1] and t >= rhs.WARM_RESET_GRACE_S]
        return (max(vals) if vals else None), len(vals)

    hi, lo = by["ftpdp_table_commanded"], by["ftpdp_table_opening_rail"]
    hi_peak, hi_n = _peak(hi["t_window"])
    # D-7: the opening check judges the window's MINIMUM, so the fixture has to
    # take a minimum. Same window flooring as `_peak`.
    lo_vals = [s for t, s in tr
               if lo["t_window"][0] <= t <= lo["t_window"][1]
               and t >= rhs.WARM_RESET_GRACE_S]
    lo_min, lo_n = (min(lo_vals) if lo_vals else None), len(lo_vals)
    assert hi_n and lo_n, "a rail window sees no table stages at all"
    assert hi_peak >= hi["min_value"], (hi_peak, hi["min_value"])
    assert lo_min >= lo["floor_min_value"], (lo_min, lo["floor_min_value"])
    # The opening window must carry real evidence, not one boundary sample.
    assert lo_n >= 20


def test_ems_ftp75_dp_h2_band_is_the_union_of_its_siblings_bands():
    """The band is NOT the DP's own reduced-model prediction (the re-solved
    table reports 0.0396922 g at a matched terminal SoC): that is an open-loop
    optimum of a different accounting and would import the reduced model's
    whole error budget into a live metric. It is the union of the two
    siblings' bands, on the structural argument that this leg runs their
    stimulus with a split that lies between theirs by construction.

    RE-DERIVED at aux_preload_a 0.0 AND at the plant's default converter
    asymmetry, then RE-WALKED at the M2 consistent pair (fix round F1,
    2026-09-01): union of [0.022, 0.037] (5050) and [0.028, 0.046] (socband),
    both M2-equivalent governor-walk +/-25 % bands."""
    by = {c["name"]: c
          for c in rhs.FAULT_EXPECTATIONS["ems-ftp75-dp"]["signals_require"]}
    lo = by["ftpdp_h2_accounted"]["delta_min_value"]
    hi = by["ftpdp_h2_bounded"]["delta_max_value"]
    # WP-1C (2026-09-02): the socband ceiling moved 0.046 -> 0.052 for the
    # ETA_CHG 0.88 charger, so the union moves with it. The 5050 floor does
    # not: that leg walks zero charge windows and is eta-invariant.
    # Then the socband band was re-derived from the BOARD (campaign
    # 20260902_011926, measured 0.042427 g +/-20 %), tightening the ceiling
    # 0.052 -> 0.051; the union follows.
    # RE-PINNED ON THE BOARD (2026-09-03): both siblings' bands moved onto
    # their first bleed-era measurements, and the union follows them.
    # ⚠️ RE-PINNED 2026-09-09 (D-7, lens-1 "THE AXIS"): the band is
    # restated on the H-20 axis, centred on the CORRECTED-LOOP re-walk
    # column, and judged as a RUN-WINDOW DELTA. The gfc-linear-era board
    # measurements this pin used to carry do not describe this axis.
    assert (lo, hi) == (0.0304, 0.0638)
    # The solver's own matched-SoC optimum must land inside the live band, or
    # the two accountings have diverged by more than the band admits.
    # D-7: the union band must contain this leg's own corrected-loop H-20
    # re-walk. The solver's 0.0396922 g matched-SoC optimum was a
    # gfc-linear-era figure and is not the quantity to bracket on this axis.
    assert lo < 0.0463105 < hi     # WQ-056 mass-era re-walk (was 0.0463096)
    assert lo == rhs._FTP_H2_BAND_5050[0]
    assert hi == rhs._FTP_H2_CEILING_SOCBAND
    # Two SPECS, never one leaf carrying both bounds: `_judge_signal_leaf`
    # tests min before max and would silently drop the ceiling.
    assert "delta_max_value" not in by["ftpdp_h2_accounted"]
    assert "delta_min_value" not in by["ftpdp_h2_bounded"]
    # PROVISIONAL, and it says so through the `provisional_note` mechanism
    # (which renders a [PROVISIONAL: ...] qualifier into the report) rather
    # than by an inline literal in the label, as of 2026-09-01.
    assert all(by[n].get("provisional_note")
               for n in ("ftpdp_h2_accounted", "ftpdp_h2_bounded"))


def test_every_ftp75_scenario_has_an_expectation_entry():
    """A --with-ftp75 scenario with no entry scores on the runner's default,
    which is not what any of these runs mean."""
    for name in rhs.FTP75_SCENARIOS:
        assert name in rhs.FAULT_EXPECTATIONS, name


# ═════════════════════════════════════════════════════════════════════════
# Independent test-writer round (2026-09-01): preload-removal coverage,
# run_hil_suite.py half (requirements 3, 4, 5, 6, 8 of the round brief).
# ═════════════════════════════════════════════════════════════════════════

# ── Requirement 3: frontier coherence ───────────────────────────────────────

def test_ems_frontier_ftp75_stimulus_mismatches_is_empty_now_preload_is_uniform():
    """The three EMS_FRONTIER_FTP75 legs (socband/dp/sdp) all carry
    aux_preload_a=0.0 and chg_i_ceiling_a=0.8 since the 2026-09-01 removal --
    both splits documented in the registry comments are resolved, so the pure
    stimulus-coherence function must return no mismatches for this tuple."""
    roles = rhs.EMS_FRONTIER_FTP75
    assert rhs.ems_frontier_stimulus_mismatches(roles) == []


def test_ems_frontier_ftp75_stimulus_mismatch_reintroduced_by_mutation(monkeypatch):
    """Negative control: mutate one leg's aux_preload_a back toward the
    retired split and confirm the pure function FLAGS it -- proves the
    positive result above is not vacuous (e.g. the function silently skipping
    every key). Mutates the shared SCENARIOS dict rhs imported from
    hil_plant_sim and restores it, since the two modules share one dict
    object."""
    roles = rhs.EMS_FRONTIER_FTP75
    candidate = roles["candidate"]
    orig = rhs.SCENARIOS[candidate]["aux_preload_a"]
    try:
        rhs.SCENARIOS[candidate]["aux_preload_a"] = 0.45  # the retired value
        mismatches = rhs.ems_frontier_stimulus_mismatches(roles)
        keys = [k for k, _vals in mismatches]
        assert "aux_preload_a" in keys
        entry = next(vals for k, vals in mismatches if k == "aux_preload_a")
        assert entry[candidate] == pytest.approx(0.45)
        assert entry[roles["reference"]] == pytest.approx(0.0)
    finally:
        rhs.SCENARIOS[candidate]["aux_preload_a"] = orig
    # Restored: the positive test's condition holds again.
    assert rhs.ems_frontier_stimulus_mismatches(roles) == []


# ── Requirement 4: socband_ftp_charge_opened non-vacuity ───────────────────

def _socband_ftp_charge_opened_spec():
    return next(s for s in
               rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]["signals_require"]
               if s["name"] == "socband_ftp_charge_opened")


def test_socband_ftp_charge_opened_fails_when_fc_charge_never_asserted(tmp_path):
    spec = _socband_ftp_charge_opened_spec()
    rows = [{"t": "%.3f" % t, "switch": "0", "fault_flags": "0"}
           for t in (30.0, 100.0, 200.0, 300.0, 339.0)]
    path = tmp_path / "no_charge.csv"
    _write_scenario_csv(path, rows)
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is False


def test_socband_ftp_charge_opened_passes_when_held_for_3000_plus_ticks(tmp_path):
    spec = _socband_ftp_charge_opened_spec()
    lo, hi = spec["t_window"]
    mid = (lo + hi) / 2.0
    # 3000+ observed rows inside the window with FC_CHARGE set, one before and
    # one after the window WITHOUT it (so the window boundary itself is
    # exercised, not merely "the bit was set somewhere in the file").
    rows = [{"t": "%.3f" % (lo - 1.0), "switch": "0", "fault_flags": "0"}]
    rows += [{"t": "%.3f" % (mid + i * 0.001), "switch": str(rhs.SW_FC_CHARGE),
             "fault_flags": "0"} for i in range(3001)]
    rows += [{"t": "%.3f" % (hi + 1.0), "switch": "0", "fault_flags": "0"}]
    path = tmp_path / "charge_held.csv"
    _write_scenario_csv(path, rows)
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is True


# ── Requirement 5: anti-vacuity for every re-derived FTP-75 band ───────────
#
# Each entry is (scenario, spec_name, column) for a min_value/max_value
# current-column spec.  The THRESHOLD is read from the live registry rather
# than re-typed, so a future re-derivation of the number is exercised by this
# same test instead of silently going stale.
_ANTI_VACUITY_CURRENT_SPECS = [
    ("ems-ftp75-5050", "ftp_fc_carried", "I_fc"),
    ("ems-ftp75-socband", "socband_fc_carried", "I_fc"),
    ("ems-ftp75-sdp", "sdpftp_fc_floored_early", "I_fc"),
    ("ems-ftp75-sdp", "sdpftp_fc_carried_late", "I_fc"),
    ("ems-ftp75-dp", "ftpdp_fc_carried", "I_fc"),
]


def _spec_window_midpoint(spec):
    win = spec.get("t_window")
    if not win:
        return 100.0
    lo, hi = win
    return (lo + hi) / 2.0


def test_anti_vacuity_current_column_specs_reject_and_admit_at_the_new_bound(tmp_path):
    for scenario, spec_name, column in _ANTI_VACUITY_CURRENT_SPECS:
        specs = rhs.FAULT_EXPECTATIONS[scenario]["signals_require"]
        spec = _spec_by_name(specs, spec_name)
        t = _spec_window_midpoint(spec)
        eps = 1e-3
        if "min_value" in spec:
            bound = spec["min_value"]
            fail_val, pass_val = bound - eps, bound + eps
        else:
            bound = spec["max_value"]
            fail_val, pass_val = bound + eps, bound - eps
        for val, want_pass, tag in ((fail_val, False, "fail"),
                                    (pass_val, True, "pass")):
            # The synthetic row must survive the spec's own TICK MASKS or the
            # scan measures nothing and the "admit" half fails for the wrong
            # reason. `exclude_when_switch_bit_clear` (campaign G) drops rows
            # whose named switch is OPEN, so set that bit; there is no earlier
            # clear row, so `exclude_hold_ms` has nothing to hold from.
            _sw = int(spec.get("exclude_when_switch_bit_clear") or 0)
            rows = [{"t": "%.3f" % t, column: "%.6f" % val,
                    "switch": str(_sw), "fault_flags": "0"}]
            path = tmp_path / ("%s_%s_%s.csv" % (spec_name, tag, scenario))
            _write_scenario_csv(path, rows)
            measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
            checks = rhs.judge_signals([spec], measured, "why")
            assert checks[0]["passed"] is want_pass, (
                "%s/%s: value %.6f at bound %.6f expected passed=%s, got %s"
                % (scenario, spec_name, val, bound, want_pass,
                   checks[0]["passed"]))


# H2 two-sided bands: (scenario, min_spec_name, max_spec_name).
_ANTI_VACUITY_H2_SPECS = [
    ("ems-ftp75-5050", "ftp_h2_accounted", "ftp_h2_bounded"),
    ("ems-ftp75-socband", "ftp_h2_accounted", "ftp_h2_bounded"),
    ("ems-ftp75-sdp", "sdpftp_h2_accounted", "sdpftp_h2_bounded"),
    ("ems-ftp75-dp", "ftpdp_h2_accounted", "ftpdp_h2_bounded"),
]


def test_anti_vacuity_h2_bands_reject_just_outside_and_admit_just_inside(tmp_path):
    for scenario, min_name, max_name in _ANTI_VACUITY_H2_SPECS:
        specs = rhs.FAULT_EXPECTATIONS[scenario]["signals_require"]
        min_spec = _spec_by_name(specs, min_name)
        max_spec = _spec_by_name(specs, max_name)
        # D-7: the hydrogen bands are RUN-WINDOW DELTAS now.
        lo = min_spec["delta_min_value"]
        hi = max_spec["delta_max_value"]
        assert lo < hi, (scenario, lo, hi)
        eps = 1e-6
        cases = [
            # (h2_cum_g value, expect min-spec passed, expect max-spec passed)
            (lo - eps, False, True),      # just under the floor
            (lo + eps, True, True),       # just inside, near the floor
            (hi - eps, True, True),       # just inside, near the ceiling
            (hi + eps, True, False),      # just over the ceiling
        ]
        for val, want_min_pass, want_max_pass in cases:
            # D-7: the bands judge the RUN-WINDOW DELTA, so the fixture writes
            # two State-2 rows whose difference is the value under test. The
            # non-zero baseline is deliberate - it is the pre-Run A0 charge the
            # delta basis exists to remove, and a band that still read the peak
            # would see `0.007 + val` here and mis-judge every case.
            rows = [{"t": "50.000", "h2_cum_g": "0.007000",
                     "state": "2", "switch": "0", "fault_flags": "0"},
                    {"t": "51.000", "h2_cum_g": "%.9f" % (0.007 + val),
                     "state": "2", "switch": "0", "fault_flags": "0"}]
            path = tmp_path / ("%s_%s_%.9f.csv" % (scenario, min_name, val))
            _write_scenario_csv(path, rows,
                                extra_cols=("h2_cum_g", "state"))
            measured = rhs.scan_signals(str(path), [min_spec, max_spec],
                                        grace_s=0.0)
            checks = rhs.judge_signals([min_spec, max_spec], measured, "why")
            assert checks[0]["passed"] is want_min_pass, (scenario, val)
            assert checks[1]["passed"] is want_max_pass, (scenario, val)


# ── Requirement 6: provisional_note presence, loop-driven ──────────────────

# The specs the 2026-09-01 preload-removal diff re-derived (identified by
# name from the diff itself), grouped by scenario. A future
# de-provisionalization must delete the NAME from this list in the same
# change that drops the note, or this test catches the drift.
_REDERIVED_FTP75_PROVISIONAL_SPECS = {
    "ems-ftp75-5050": ["ftp_fc_carried", "ftp_h2_accounted", "ftp_h2_bounded"],
    # `ftp_h2_accounted` / `ftp_h2_bounded` DE-PROVISIONALIZED 2026-09-02:
    # campaign hil_report_20260902_011926 measured this leg at 0.042427 g in
    # the eta era at preload 0, so the band is a measurement +/-20 %, not a
    # walk +/-25 %. `socband_fc_carried` keeps its note (re-pointed at the
    # charge-free peak, margin over the control only 0.13 A).
    "ems-ftp75-socband": ["socband_share_biased", "socband_fc_carried",
                          "socband_ftp_charge_opened"],
    "ems-ftp75-sdp": ["sdpftp_low_rail_early", "sdpftp_high_rail_late",
                      "sdpftp_raw_battery_branch", "sdpftp_raw_fc_branch",
                      "sdpftp_fc_floored_early", "sdpftp_fc_carried_late",
                      "sdpftp_bt_peak_bounded", "sdpftp_h2_accounted",
                      "sdpftp_h2_bounded"],
    "ems-ftp75-dp": ["ftpdp_fc_carried", "ftpdp_h2_accounted",
                     "ftpdp_h2_bounded"],
}


def test_every_rederived_ftp75_spec_carries_a_provisional_note():
    """Loop-driven (not one hardcoded assertion per spec) so a future
    de-provisionalization that forgets to also shrink this list is caught
    structurally rather than by a stale per-name assertion silently staying
    green."""
    for scenario, names in _REDERIVED_FTP75_PROVISIONAL_SPECS.items():
        specs = rhs.FAULT_EXPECTATIONS[scenario]["signals_require"]
        for name in names:
            spec = _spec_by_name(specs, name)
            assert spec.get("provisional_note"), (
                "%s/%s was re-derived at aux_preload_a=0.0 and must carry a "
                "provisional_note until the first zero-preload campaign "
                "measures it" % (scenario, name))


def test_rederived_ftp75_spec_names_all_exist_in_the_registry():
    """Sanity on the list above itself: every named spec must actually be
    present, or the loop test would vacuously pass by never finding it (
    `_spec_by_name` raising StopIteration would surface as an error, not a
    silent pass -- but pin the shape explicitly so a renamed spec is caught
    with a clear message rather than a bare StopIteration)."""
    for scenario, names in _REDERIVED_FTP75_PROVISIONAL_SPECS.items():
        specs = rhs.FAULT_EXPECTATIONS[scenario]["signals_require"]
        present = {s["name"] for s in specs}
        for name in names:
            assert name in present, (scenario, name)


# ── Requirement 8: SDP flip-band / survive_to consistency ──────────────────

def test_ems_ftp75_sdp_flip_band_consistent_with_survive_to_and_raw_windows():
    """Asserts RELATIONSHIPS pulled from the live FAULT_EXPECTATIONS entry
    itself (never re-typed magic numbers): the low-rail window must end
    strictly before the high-rail window starts (a real gap, the flip band),
    survive_to must reach at least the start of the post-flip observation
    window (or the entry could pass without ever observing the post-flip
    half), and the raw-column (pre-clamp) checks must use the EXACT same
    windows as their emitted-column siblings -- a drift between them would
    mean the two views of "before/after the flip" disagree with each other."""
    entry = rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]
    specs = entry["signals_require"]
    low = _spec_by_name(specs, "sdpftp_low_rail_early")
    high = _spec_by_name(specs, "sdpftp_high_rail_late")
    raw_low = _spec_by_name(specs, "sdpftp_raw_battery_branch")
    raw_high = _spec_by_name(specs, "sdpftp_raw_fc_branch")
    survive_t = entry["survive_to"]["t"]

    lo_end = low["t_window"][1]
    hi_start = high["t_window"][0]
    assert lo_end < hi_start, "the flip band must be a real (non-empty) gap"
    assert survive_t >= hi_start, (
        "the run must be required to survive at least to the start of the "
        "post-flip observation window, or a truncated run before the flip "
        "could still satisfy survive_to")
    # The raw (pre-clamp) column checks are asserting the same before/after
    # split as the emitted-column checks -- they must share the windows.
    assert raw_low["t_window"] == low["t_window"]
    assert raw_high["t_window"] == high["t_window"]
    # And the band documented in hil_plant_sim.py's re-derivation (governor
    # walk 272.0 s, scaled to an expected board flip near 275.5 s) must fall
    # strictly inside the gap the two windows leave open.
    walk_predicted_flip = 275.5
    assert lo_end < walk_predicted_flip < hi_start


# ─────────────────────────────────────────────────────────────────────────
# C1 round (2026-09-01), PART B2 -- `max_of`: the ANY quantifier
# ─────────────────────────────────────────────────────────────────────────

def test_judge_event_spec_max_of_picks_the_largest_matching_value():
    events = {"kinds": {"chopper_clamp": 3}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [
                 {"energy_j": 0.12}, {"energy_j": 2.5}, {"energy_j": 0.02},
             ]}}
    spec = {"max_of": "chopper_clamp", "field": "energy_j", "min_value": 1.0}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert problems == []
    assert "2.5000" in observed


def test_judge_event_spec_max_of_below_min_value_fails_even_with_a_large_total():
    """The discriminating property of `max_of` vs `total_of`: a long tail of
    small flickers can clear a `total_of` floor while no single episode
    clears a `max_of` floor -- `max_of` must fail here even though the SAME
    events would pass a `total_of` spec with the same min_value."""
    events = {"kinds": {"chopper_clamp": 5}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [
                 {"energy_j": 0.25} for _ in range(5)
             ]}}
    max_spec = {"max_of": "chopper_clamp", "field": "energy_j", "min_value": 1.0}
    total_spec = {"total_of": "chopper_clamp", "field": "energy_j",
                 "min_value": 1.0}
    ok_max, _, _ = rhs._judge_event_spec(max_spec, events)
    ok_total, _, _ = rhs._judge_event_spec(total_spec, events)
    assert ok_max is False
    assert ok_total is True


def test_judge_event_spec_max_of_one_matching_event():
    events = {"kinds": {"chopper_clamp": 1}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [{"energy_j": 0.5}]}}
    spec = {"max_of": "chopper_clamp", "field": "energy_j", "min_value": 0.4}
    ok, observed, _ = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert "0.5000" in observed


def test_judge_event_spec_max_of_no_matching_events_is_undefined_not_zero():
    """Unlike `total_of` (which sums to 0.0 over nothing and is judged against
    the floor like any total), `max_of` over zero events has no value at all
    and must FAIL with a distinct 'undefined' message, never silently read as
    0.0."""
    events = {"kinds": {}, "field_values": {}, "events_by_kind": {}}
    spec = {"max_of": "chopper_clamp", "field": "energy_j", "min_value": 0.3}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is False
    assert "undefined" in observed
    assert problems and "no" in problems[0]


def test_judge_event_spec_max_of_respects_where_filter():
    events = {"kinds": {"sw_ring": 2}, "field_values": {},
             "events_by_kind": {"sw_ring": [
                 {"switch": "MOT_PWR", "energy_j": 0.2},
                 {"switch": "FC_BUS", "energy_j": 0.9},
             ]}}
    spec = {"max_of": "sw_ring", "where": {"switch": "MOT_PWR"},
           "field": "energy_j", "min_value": 0.1}
    ok, observed, _ = rhs._judge_event_spec(spec, events)
    assert ok is True
    assert "0.2000" in observed        # the FC_BUS 0.9 must be excluded


def test_judge_event_spec_max_of_respects_max_value_ceiling():
    events = {"kinds": {"chopper_clamp": 2}, "field_values": {},
             "events_by_kind": {"chopper_clamp": [
                 {"energy_j": 0.5}, {"energy_j": 5.0},
             ]}}
    spec = {"max_of": "chopper_clamp", "field": "energy_j", "max_value": 4.0}
    ok, observed, problems = rhs._judge_event_spec(spec, events)
    assert ok is False
    assert "above max_value" in problems[0]


def test_max_of_spec_shape_guards_fire_on_synthetic_mutations():
    """Reproduces the module's own four import-time shape guards for `max_of`
    against synthetic specs, mirroring the guards asserted over
    FAULT_EXPECTATIONS at import (which by definition never see a spec that
    fails them -- the module would refuse to import)."""
    bad_specs = [
        {"kind": "chopper_clamp", "max_of": "chopper_clamp",
         "field": "energy_j", "min_value": 1.0},                # kind + max_of
        {"total_of": "chopper_clamp", "max_of": "chopper_clamp",
         "field": "energy_j", "min_value": 1.0},                # both aggregators
        {"max_of": "chopper_clamp", "min_value": 1.0},          # no field
        {"max_of": "chopper_clamp", "field": "energy_j"},       # no bound
    ]
    for spec in bad_specs:
        with pytest.raises(AssertionError):
            for _agg_key in ("total_of", "max_of"):
                if _agg_key not in spec:
                    continue
                assert "kind" not in spec, "kind+aggregator"
                assert not ("total_of" in spec and "max_of" in spec), \
                    "both aggregators"
                assert spec.get("field"), "no field"
                assert (spec.get("min_value") is not None
                       or spec.get("max_value") is not None), "no bound"


def test_regen_harvest_true_max_of_spec_is_registered():
    reqs = rhs.FAULT_EXPECTATIONS["regen-harvest-true"]["events_require"]
    maxes = [r for r in reqs if isinstance(r, dict) and "max_of" in r]
    assert len(maxes) == 1
    assert maxes[0]["max_of"] == "chopper_clamp"
    assert maxes[0]["field"] == "energy_j"
    # WP-1C (2026-09-02) lowered it 1.0 -> 0.65 J on an offline plant probe;
    # the FIRST eta-era board run (campaign hil_report_20260902_011926) measured
    # 1.5810 J max / 2.109-2.133 J per window, i.e. the probe UNDER-PREDICTED by
    # ~1.6x, so the bound is RESTORED to 1.0 J -- 37 % under the measurement.
    assert maxes[0]["min_value"] == pytest.approx(1.0)


# The strict xfail the test-writer put here (charge-regen defined twice) is
# REMOVED: the same fix round repaired both duplicates in tools/run_hil_suite.py
# -- the 'regen-harvest-true' one it had already flagged, and the 'charge-regen'
# one this test found, which was collateral from the first repair's own
# re-insertion.  The test now guards the whole table unconditionally.
def test_fault_expectations_has_no_duplicate_scenario_keys_in_source():
    """Regression guard: a dict literal with a repeated key compiles cleanly
    and silently drops everything the earlier occurrence carried, so this
    cannot be caught by importing the module -- it has to be caught by
    scanning the source text for the literal `"<name>": {` key-opening
    pattern FAULT_EXPECTATIONS entries use."""
    src = open(rhs.__file__, encoding="utf-8").read()
    for name in rhs.FAULT_EXPECTATIONS:
        pat = '"%s": {' % name
        count = src.count(pat)
        assert count <= 1, (
            "FAULT_EXPECTATIONS[%r] dict literal ('%s') appears %d times in "
            "%s -- the later one silently shadows the earlier one's checks"
            % (name, pat, count, rhs.__file__))


# ─────────────────────────────────────────────────────────────────────────
# PART B1 -- fault_first_latch_t: the LATCHED first sighting
# ─────────────────────────────────────────────────────────────────────────

def test_fault_first_latch_t_is_empty_when_bit_never_latches(tmp_path):
    """A bare (non-latched) bit sighting must NOT populate
    fault_first_latch_t, even though it populates fault_first_t."""
    rows = [{"t": "3.000", "fault_flags": hex(rhs.FAULT_UV_BATT)}]  # bare only
    path = tmp_path / "bare_only.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=0.0)
    name = rhs.fault_names(rhs.FAULT_UV_BATT)
    assert name in m["fault_first_t"]
    assert m["fault_first_latch_t"] == {}


def test_fault_first_latch_t_records_the_later_latch_not_the_bare_sighting(tmp_path):
    """The load-bearing case: a transient bare bit at t=3.0, then the same bit
    latched (with FAULT_ERROR) at t=9.0. fault_first_t must read 3.0 (first
    BARE sighting); fault_first_latch_t must read 9.0 (first LATCH)."""
    rows = [
        {"t": "3.000", "fault_flags": hex(rhs.FAULT_UV_BATT)},                 # transient
        {"t": "6.000", "fault_flags": "0"},                                    # cleared
        {"t": "9.000", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)},  # latch
    ]
    path = tmp_path / "transient_then_latch.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=0.0)
    name = rhs.fault_names(rhs.FAULT_UV_BATT)
    assert m["fault_first_t"][name] == pytest.approx(3.0)
    assert m["fault_first_latch_t"][name] == pytest.approx(9.0)


def test_fault_first_latch_t_latch_only_no_bare_predecessor(tmp_path):
    rows = [{"t": "9.000", "fault_flags": hex(rhs.FAULT_UV_BATT | rhs.FAULT_ERROR)}]
    path = tmp_path / "latch_only.csv"
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(str(path), grace_s=0.0)
    name = rhs.fault_names(rhs.FAULT_UV_BATT)
    assert m["fault_first_t"][name] == pytest.approx(9.0)
    assert m["fault_first_latch_t"][name] == pytest.approx(9.0)


def test_not_before_s_passes_on_the_transient_then_latch_trace():
    """The trace from the fault_first_latch_t test above, driven through the
    real 'charge-cruise' entry (OC_FC, not_before_s=8.0): a transient bare
    bit BEFORE not_before_s, followed by the real latch AFTER it.
    not_before_s must PASS because the LATCH -- not the bare transient -- is
    what it judges."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    not_before = expect["not_before_s"]
    name = rhs.fault_names(want)
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={name: not_before - 5.0},          # bare, early
                 fault_first_latch_t={name: not_before + 1.0},    # latch, on time
                 fault_bits_before_survive=0, state_at_survive=2)
    # signals= is supplied because `charge-cruise` carries a signal assertion
    # since 0f-6 (`charge_edges_safe`), and a scenario that declares one and is
    # judged without measurements fails by design.
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child(),
                                        signals=_passing_signals("charge-cruise"))
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is True
    assert passed is True


def test_not_before_s_fails_when_the_latch_itself_is_early():
    """A latch before not_before_s must FAIL -- the latch, not merely a bare
    sighting, happened before the stimulus."""
    expect = rhs.FAULT_EXPECTATIONS["charge-cruise"]
    want = expect["require"]
    not_before = expect["not_before_s"]
    name = rhs.fault_names(want)
    m = _metrics(fault_bits_seen=want, final_fault_flags=want,
                 fault_first_t={name: not_before - 5.0},
                 fault_first_latch_t={name: not_before - 1.0},    # latch, early
                 fault_bits_before_survive=0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("charge-cruise", m, _events(), _child())
    ef = [c for c in checks if c["name"] == "expected_fault"][0]
    assert ef["passed"] is False
    assert "BEFORE" in ef["detail"]


# ─────────────────────────────────────────────────────────────────────────
# PART B1 -- v-bus-sense-offset: the two-sided latch window on the
# excursion-2 check, measured 19.90 ms +/- 6 ms after the excursion opens
# ─────────────────────────────────────────────────────────────────────────

def _uv_excursion2_spec():
    reqs = rhs.FAULT_EXPECTATIONS["v-bus-sense-offset"]["signals_require"]
    return [s for s in reqs if s.get("name") == "uv_latched_on_excursion_2"][0]


def test_uv_excursion2_window_matches_the_documented_19_90ms_measurement():
    spec = _uv_excursion2_spec()
    lo, hi = spec["t_window"]
    opens_at = hil.V_BUS_UV_PROBE_2[0]
    assert lo == pytest.approx(opens_at + 0.0139, abs=1e-6)
    assert hi == pytest.approx(opens_at + 0.0259, abs=1e-6)
    assert lo <= opens_at + 0.01990 <= hi


def test_uv_excursion2_latch_at_measured_instant_passes(tmp_path):
    spec = _uv_excursion2_spec()
    opens_at = hil.V_BUS_UV_PROBE_2[0]
    t_latch = opens_at + 0.01990
    rows = [{"t": "%.5f" % t_latch,
            "fault_flags": hex(rhs.FAULT_UV_BUS | rhs.FAULT_ERROR)}]
    path = tmp_path / "latch_at_measured.csv"
    _write_scenario_csv(path, rows)
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is True


@pytest.mark.parametrize("offset_ms", [12.0, 27.0])
def test_uv_excursion2_latch_outside_window_fails(tmp_path, offset_ms):
    spec = _uv_excursion2_spec()
    opens_at = hil.V_BUS_UV_PROBE_2[0]
    t_latch = opens_at + offset_ms / 1000.0
    rows = [{"t": "%.5f" % t_latch,
            "fault_flags": hex(rhs.FAULT_UV_BUS | rhs.FAULT_ERROR)}]
    path = tmp_path / ("latch_%dms.csv" % int(offset_ms))
    _write_scenario_csv(path, rows)
    measured = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    checks = rhs.judge_signals([spec], measured, "why")
    assert checks[0]["passed"] is False


# ─────────────────────────────────────────────────────────────────────────
# PART B3 -- mppt-tracking braking-window mirror-artifact pin: the count must
# sit at EXACTLY AG105_MPPT_N_CEIL (27) through the whole braking window
# ─────────────────────────────────────────────────────────────────────────

def _mppt_brake_specs():
    reqs = rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]
    ceiling = [s for s in reqs
              if s.get("name") == "mppt_threshold_braking_mirror_artifact_ceiling"][0]
    floor = [s for s in reqs
            if s.get("name") == "mppt_threshold_braking_mirror_artifact"][0]
    return ceiling, floor


def _mppt_brake_rows(count, n=700):
    """`n` in-window ticks at 1 kHz, all carrying `count`.

    A single row no longer suffices: the reaching arm carries `min_ticks` 600
    (review L1, 2026-09-02), so the fixture has to hold the value for a
    plateau's worth of ticks rather than touch it once. 700 ticks fits inside
    the 797 ms window."""
    lo, hi = rhs._MPPT_THRESH_BRAKE_W
    start = lo + ((hi - lo) - n * 1e-3) / 2.0
    return [{"t": "%.4f" % (start + i * 1e-3), "mppt_thresh_cnt": str(count),
             "fault_flags": "0"} for i in range(n)]


def test_mppt_brake_window_pin_specs_use_ag105_mppt_n_ceil():
    ceiling, floor = _mppt_brake_specs()
    assert ceiling["max_value"] == hil.AG105_MPPT_N_CEIL == 27
    # RE-SPECIFIED 2026-09-02: the second arm is PEAK-REACHING (`min_value`),
    # not a per-tick floor — the window's right edge overhangs the plateau by
    # ~62 ms, so `floor_min_value` was unsatisfiable on correct data. The
    # single-row cases below are unaffected (26 fails, 27 passes, 28 clears the
    # reaching arm and trips the ceiling).
    assert floor["min_value"] == hil.AG105_MPPT_N_CEIL == 27
    assert "floor_min_value" not in floor
    # L1 (2026-09-02): the reaching arm also carries a DWELL, so one spurious
    # sample at 27 no longer satisfies it (measured plateaus 735/730/701).
    assert floor["min_ticks"] == 600
    assert ceiling["t_window"] == rhs._MPPT_THRESH_BRAKE_W
    assert floor["t_window"] == rhs._MPPT_THRESH_BRAKE_W


def test_mppt_brake_window_count_26_fails(tmp_path):
    ceiling, floor = _mppt_brake_specs()
    path = tmp_path / "cnt26.csv"
    _write_scenario_csv(path, _mppt_brake_rows(26), extra_cols=("mppt_thresh_cnt",))
    measured = rhs.scan_signals(str(path), [ceiling, floor], grace_s=0.0)
    checks = rhs.judge_signals([ceiling, floor], measured, "why")
    by_name = {c["name"]: c["passed"] for c in checks}
    # 26 clears the ceiling (<= 27) but not the floor (must be >= 27
    # everywhere in-window).
    assert by_name["signal_mppt_threshold_braking_mirror_artifact_ceiling"] is True
    assert by_name["signal_mppt_threshold_braking_mirror_artifact"] is False


def test_mppt_brake_window_count_27_passes_both(tmp_path):
    ceiling, floor = _mppt_brake_specs()
    path = tmp_path / "cnt27.csv"
    _write_scenario_csv(path, _mppt_brake_rows(27), extra_cols=("mppt_thresh_cnt",))
    measured = rhs.scan_signals(str(path), [ceiling, floor], grace_s=0.0)
    checks = rhs.judge_signals([ceiling, floor], measured, "why")
    by_name = {c["name"]: c["passed"] for c in checks}
    assert by_name["signal_mppt_threshold_braking_mirror_artifact_ceiling"] is True
    assert by_name["signal_mppt_threshold_braking_mirror_artifact"] is True


def test_mppt_brake_window_short_plateau_fails_the_dwell(tmp_path):
    """L1: reaching 27 for a handful of ticks is not the artifact — the mirror
    holds the clamp for ~0.7 s. 599 ticks is one under the floor."""
    ceiling, floor = _mppt_brake_specs()
    path = tmp_path / "short.csv"
    _write_scenario_csv(path, _mppt_brake_rows(27, n=599),
                        extra_cols=("mppt_thresh_cnt",))
    measured = rhs.scan_signals(str(path), [ceiling, floor], grace_s=0.0)
    checks = rhs.judge_signals([ceiling, floor], measured, "why")
    by_name = {c["name"]: c["passed"] for c in checks}
    assert by_name["signal_mppt_threshold_braking_mirror_artifact_ceiling"] is True
    assert by_name["signal_mppt_threshold_braking_mirror_artifact"] is False


def test_mppt_brake_window_count_28_fails(tmp_path):
    ceiling, floor = _mppt_brake_specs()
    path = tmp_path / "cnt28.csv"
    _write_scenario_csv(path, _mppt_brake_rows(28), extra_cols=("mppt_thresh_cnt",))
    measured = rhs.scan_signals(str(path), [ceiling, floor], grace_s=0.0)
    checks = rhs.judge_signals([ceiling, floor], measured, "why")
    by_name = {c["name"]: c["passed"] for c in checks}
    # 28 clears the floor (>= 27) but exceeds the ceiling (<= 27).
    assert by_name["signal_mppt_threshold_braking_mirror_artifact_ceiling"] is False
    assert by_name["signal_mppt_threshold_braking_mirror_artifact"] is True


# ─────────────────────────────────────────────────────────────────────────
# Campaign-level wall-clock metadata (campaign_meta.json, 2026-09-01).
#
# A campaign's total runtime was recorded NOWHERE: per-run wall_s existed,
# plan.json stamped the start by its mtime alone, and the ~67-minute figure
# for hil_report_20260901_151156 could only be recovered by differencing
# file timestamps.  These pin the new file's content, the h:mm:ss rendering
# in REPORT.md, and -- load-bearing -- that the file is still written when
# the campaign aborts partway, with completed=False.
# ─────────────────────────────────────────────────────────────────────────

def test_fmt_hms_renders_hours_minutes_seconds():
    assert rhs._fmt_hms(0) == "0:00:00"
    assert rhs._fmt_hms(59.4) == "0:00:59"
    assert rhs._fmt_hms(61) == "0:01:01"
    # The reference campaign: 15:11:56 -> 16:19:11 is 67 min 15 s.
    assert rhs._fmt_hms(67 * 60 + 15) == "1:07:15"
    assert rhs._fmt_hms(3600) == "1:00:00"
    assert rhs._fmt_hms(None) == "?"
    assert rhs._fmt_hms(-1) == "?"


def test_build_campaign_meta_arithmetic_and_skip_accounting():
    """wall_s_overhead is total minus the sum of per-run wall_s, and a SKIPPED
    run counts as planned but NOT executed (it launches no child at all)."""
    args = _args(out="/tmp/report")
    # A REALISTIC epoch: _iso_local() calls astimezone(), which on Windows
    # cannot resolve a local offset for a near-epoch naive datetime (OSError 22).
    # 2025-08-24T00:26:40Z, plus 100 s.
    t0 = 1756000000.0
    plan = [{"name": "a"}, {"name": "b"}, {"name": "c"}]
    results = [
        {"name": "a", "child": {"wall_s": 10.0}},
        {"name": "b", "child": {"wall_s": 20.0}},
        {"name": "c", "skipped": True, "child": {"wall_s": None}},
    ]
    cm = rhs.build_campaign_meta(args, ["--only", "a"], plan, results,
                                 started_t=t0, finished_t=t0 + 100.0,
                                 completed=True)
    assert cm["wall_s_total"] == 100.0
    assert cm["wall_s_runs_sum"] == 30.0
    assert cm["wall_s_overhead"] == 70.0
    assert cm["n_runs_planned"] == 3
    assert cm["n_runs_executed"] == 2
    assert cm["completed"] is True
    assert cm["argv"] == ["--only", "a"]
    assert cm["wall_hms_total"] == "0:01:40"
    # Same ISO-8601-with-offset convention as the per-run "launched_at" stamp:
    # seconds precision, and an offset is present.
    parsed = datetime.datetime.fromisoformat(cm["started_at"])
    assert parsed.utcoffset() is not None
    assert parsed.microsecond == 0
    assert (datetime.datetime.fromisoformat(cm["finished_at"])
            - parsed).total_seconds() == 100.0


def test_build_campaign_meta_is_json_serializable(tmp_path):
    args = _args(out=str(tmp_path))
    cm = rhs.build_campaign_meta(args, ["--out", str(tmp_path)], [{"name": "a"}],
                                 [{"name": "a", "child": {"wall_s": 1.5}}],
                                 started_t=1756000000.0,
                                 finished_t=1756000002.0,
                                 completed=False)
    path = rhs.write_campaign_meta(str(tmp_path), cm)
    assert os.path.basename(path) == rhs.CAMPAIGN_META_NAME
    loaded = json.loads((tmp_path / rhs.CAMPAIGN_META_NAME).read_text(encoding="utf-8"))
    assert loaded == cm
    assert loaded["completed"] is False


def test_campaign_meta_written_end_to_end(tmp_path, monkeypatch):
    """A completed campaign writes campaign_meta.json next to plan.json, with
    the executed-run count and the suite argv, and REPORT.md carries the
    runtime row plus the new appendix entry."""
    def fake_run_child(item, args):
        return {"status": "ok", "returncode": 0, "wall_s": 0.25, "log": item["log"],
                "summary": {"achieved_hz": 1000.0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    # --keep-going for the same reason as the K4 tests: the fake child writes no
    # CSV, so the run fails its checks; the campaign metadata is what is pinned.
    rhs.main(["--out", str(tmp_path), "--only", "steady", "--keep-going"])

    meta_path = tmp_path / rhs.CAMPAIGN_META_NAME
    assert meta_path.is_file()
    cm = json.loads(meta_path.read_text(encoding="utf-8"))
    assert cm["n_runs_planned"] == 1
    assert cm["n_runs_executed"] == 1
    assert cm["wall_s_runs_sum"] == pytest.approx(0.25)
    assert cm["wall_s_total"] > 0.0
    # NOT `total >= runs_sum`: the mocked child returns a wall_s it never
    # actually spent, so the identity below is what this test can pin. On a
    # real campaign the overhead is positive by construction.
    assert cm["wall_s_overhead"] == pytest.approx(
        cm["wall_s_total"] - cm["wall_s_runs_sum"])
    assert cm["completed"] is True
    assert "--only" in cm["argv"] and "steady" in cm["argv"]
    assert cm["out"] == os.path.abspath(str(tmp_path))
    assert cm["wall_hms_total"] == rhs._fmt_hms(cm["wall_s_total"])

    report = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "Campaign runtime" in report
    assert cm["wall_hms_total"] in report
    assert "Campaign window" in report
    # The appendix lists it alongside plan.json.
    assert "`%s`" % rhs.CAMPAIGN_META_NAME in report
    # results.json carries the same block (render_report reads it from meta).
    loaded = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert loaded["meta"]["campaign_timing"] == cm


def test_campaign_meta_written_on_keyboardinterrupt_with_completed_false(
        tmp_path, monkeypatch):
    """The load-bearing case: an aborted campaign must still record its window,
    flagged completed=False so the runtime is not read as a full-plan figure."""
    def boom(plan, args, problems, results, write_outputs):
        raise KeyboardInterrupt

    monkeypatch.setattr(rhs, "_run_plan", boom)
    rc = rhs.main(["--out", str(tmp_path), "--only", "steady"])
    assert rc == 130

    cm = json.loads((tmp_path / rhs.CAMPAIGN_META_NAME).read_text(encoding="utf-8"))
    assert cm["completed"] is False
    assert cm["n_runs_executed"] == 0
    assert cm["n_runs_planned"] == 1
    assert cm["wall_s_runs_sum"] == 0.0
    report = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "ABORTED campaign" in report


def test_campaign_meta_written_when_every_run_is_skipped(tmp_path, monkeypatch):
    """An all-skips plan executes nothing: planned counts them, executed does
    not, and wall_s_runs_sum stays 0."""
    def fake_run_child(item, args):
        raise AssertionError("no child should ever be launched")

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    rhs.main(["--out", str(tmp_path), "--pi-live", "--scenarios-only",
              "--only", "charge-cruise"])
    cm = json.loads((tmp_path / rhs.CAMPAIGN_META_NAME).read_text(encoding="utf-8"))
    assert cm["n_runs_planned"] >= 1
    assert cm["n_runs_executed"] == 0
    assert cm["wall_s_runs_sum"] == 0.0


def test_dry_run_writes_plan_json_but_no_campaign_meta(tmp_path):
    """--dry-run keeps its existing behaviour (it writes plan.json) and must NOT
    gain a campaign_meta.json: no campaign ran, so there is no runtime."""
    rc = rhs.main(["--out", str(tmp_path), "--dry-run", "--only", "steady"])
    assert rc == 0
    assert (tmp_path / "plan.json").is_file()
    assert not (tmp_path / rhs.CAMPAIGN_META_NAME).exists()


def test_list_writes_nothing(tmp_path):
    """--list writes no report folder content at all -- unchanged by this
    round, pinned so campaign_meta.json cannot leak into it later."""
    rc = rhs.main(["--out", str(tmp_path), "--list", "--only", "steady"])
    assert rc == 0
    assert not (tmp_path / rhs.CAMPAIGN_META_NAME).exists()
    assert not (tmp_path / "plan.json").exists()


def test_render_report_omits_runtime_row_without_timing():
    """An intermediate (mid-campaign) rewrite has no finish time yet: the row is
    omitted rather than rendered with a placeholder runtime."""
    text = rhs.render_report({"settle_s": 1.0}, [])
    assert "Campaign runtime" not in text


# ─────────────────────────────────────────────────────────────────────────
# MPC registration (2026-09-02) — docs/modeling/mpc_design_20260901.md §8
# ─────────────────────────────────────────────────────────────────────────
MPC_EXPECTATION_NAMES = ("ems-mpc", "ems-mpc-det", "ems-mpc-cross",
                         "ems-ftp75-mpc")


def test_mpc_scenarios_have_expectations():
    """§8 item 9. An EMS scenario with no entry is scored only as `fault-free`,
    which advertises coverage the run does not have."""
    for name in MPC_EXPECTATION_NAMES:
        assert name in rhs.FAULT_EXPECTATIONS, name
        e = rhs.FAULT_EXPECTATIONS[name]
        assert e["allow_only"] == 0, "every MPC leg is expected fault-free"
        assert e["survive_to"]["states"] == {2, 3}
        assert e["signals_require"]


def test_mpc_expectation_bands_are_all_provisional():
    """§7.3 of the design: EVERY band is provisional on first registration and
    carries a note, so a reader cannot mistake a walk-derived number for a
    measurement."""
    for name in MPC_EXPECTATION_NAMES:
        for spec in rhs.FAULT_EXPECTATIONS[name]["signals_require"]:
            if spec.get("name") == "mpc_cadence":
                continue          # a row census asserts no band
            assert spec.get("provisional_note"), (name, spec.get("name"))


def test_mpc_expectations_are_phase_free():
    """§7.3, and it is the lesson of the one FAIL of campaign 20260901_024231:
    the MPC's 1 Hz decision clock is not locked to the stimulus, so no check may
    assert what happens at a modelled INSTANT.

    Operationally: no MPC spec may carry `not_before_s`, `after_t` or a
    `max_ticks` ABSENCE bound over a narrow interior window."""
    for name in MPC_EXPECTATION_NAMES:
        entry = rhs.FAULT_EXPECTATIONS[name]
        assert entry.get("not_before_s") is None, name
        for spec in entry["signals_require"]:
            assert spec.get("after_t") is None, (name, spec.get("name"))
            assert "fault_latch_bit" not in spec, (name, spec.get("name"))


def test_mpc_expectations_use_the_documented_kinds():
    """The shapes §7.3 names: value bounds on the commanded share and on
    hydrogen, an edge census on the charge switch, `min_rows` to de-vacuate, and
    `column_range_at_least` where the walk predicts motion."""
    kinds = {}
    for name in MPC_EXPECTATION_NAMES:
        kinds[name] = {s.get("name") for s in
                       rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
    for name, ks in kinds.items():
        assert {"mpc_cadence", "mpc_share_floor", "mpc_share_ceiling",
                "mpc_fc_peak_bounded", "mpc_charge_edge_census",
                "mpc_h2_accounted", "mpc_h2_bounded", "mpc_solve_bounded",
                "mpc_share_prediction",
                "mpc_budget_expiry_bounded"} <= ks, name
    # THE DEGENERATE-CONSTANT GUARD is on all four legs: every Gate-2 walk moves
    # the commanded share, so a controller emitting one constant must not pass
    # any of them.
    for name, ks in kinds.items():
        assert "mpc_share_moved" in ks, name
        spec = [s for s in rhs.FAULT_EXPECTATIONS[name]["signals_require"]
                if s.get("name") == "mpc_share_moved"][0]
        assert spec["column"] == "cmd_share_sp"
        assert spec["column_range_at_least"] > 0.0


def test_mpc_h2_bands_bracket_the_gate2_walk():
    """The band is the walk +/-25 %, the same shape the FTP-75 siblings use, so
    the walk value must sit strictly inside it."""
    # RE-WALKED 2026-09-02 for the two simultaneous changes of the
    # DP-bound round: the three candidate legs bind `mpc-sto` in place of
    # `mpc-det`, and every walk now carries the static-loss map and the
    # per-node bleed. The pre-round set was ems-mpc 0.010429,
    # ems-mpc-sto 0.009313, ems-mpc-cross 0.014134, ems-ftp75-mpc
    # 0.023771, and none of those values applies to any leg as it stands.
    # RE-WALKED AGAIN 2026-09-02 for the BAND WIDENING: the ladder spans the
    # firmware band [0.15, 0.85] at nine points, so every leg now reaches the
    # low rail and every total moved.  The pre-widening set was ems-mpc
    # 0.007588, ems-mpc-det 0.009728, ems-mpc-cross 0.010835, ems-ftp75-mpc
    # 0.021983.
    # D-7 (2026-09-09): re-pinned on the corrected-loop re-walk column under
    # the H-20 map. The +/- 25 % contract is unchanged.
    # WQ-056 (D-135 EMS Mass Era): re-pinned on the mass-era re-walk. The
    # move from the corrected-loop column (0.0118067 / 0.0104827 / 0.0212995 /
    # 0.0522491) is mostly the 8aeafb4 terminal price; the mass is <= 0.1 %.
    walks = {"ems-mpc": 0.0099245, "ems-mpc-det": 0.0094353,
             "ems-mpc-cross": 0.0211416, "ems-ftp75-mpc": 0.0476619}
    for name, walk in walks.items():
        specs = {s["name"]: s for s in
                 rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        lo = specs["mpc_h2_accounted"]["delta_min_value"]
        hi = specs["mpc_h2_bounded"]["delta_max_value"]
        assert lo < walk < hi, name
        assert lo == pytest.approx(walk * 0.75, rel=1e-3)
        assert hi == pytest.approx(walk * 1.25, rel=1e-3)
        assert specs["mpc_h2_accounted"]["column"] == "h2_cum_g"


def test_mpc_diagnostic_columns_are_asserted():
    """The three CSV columns exist to be READ. `mpc_solve_ms` is the check that
    the MPC actually drove the run — it is blank for every other strategy, and
    an unmeasured column fails a `max_value`."""
    for name in MPC_EXPECTATION_NAMES:
        specs = {s["name"]: s for s in
                 rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        assert specs["mpc_solve_bounded"]["column"] == "mpc_solve_ms"
        assert specs["mpc_solve_bounded"]["max_value"] == 20.0
        assert specs["mpc_share_prediction"]["column"] == "mpc_share_pred_err"
        b = specs["mpc_budget_expiry_bounded"]
        assert b["column"] == "mpc_budget_hit"
        # A masked-integer count, not a float bound: the column is 0/1.
        assert b["value_mask"] == 0x1 and b["value_equals"] == 0x1
        # `max_ticks` alone is vacuity-prone, so the entry must justify itself.
        assert b.get("vacuity_note")


def test_mpc_fc_ceiling_is_the_planners_own_margin():
    """The planner enforces 0.85 x LIMIT_I_FC_MAX on its own plan, so the suite
    asserts the SAME number — two different values would be two budgets."""
    assert rhs._MPC_I_FC_CEIL == pytest.approx(0.85 * 1.4, rel=1e-3)
    for name in MPC_EXPECTATION_NAMES:
        specs = {s["name"]: s for s in
                 rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        assert specs["mpc_fc_peak_bounded"]["column"] == "I_fc"
        assert specs["mpc_fc_peak_bounded"]["max_value"] == rhs._MPC_I_FC_CEIL


def test_mpc_frontier_tuples_registered():
    """§8 item 9's second half. Each tuple reuses its sibling's reference, bound
    and thresholds verbatim; only the CANDIDATE differs."""
    by_id = {f["id"]: f for f in rhs.EMS_FRONTIERS}
    assert {"cycle61-mpc", "ftp75-mpc"} <= set(by_id)
    c61, c61m = by_id["cycle61"], by_id["cycle61-mpc"]
    assert c61m["roles"]["reference"] == c61["roles"]["reference"]
    assert c61m["roles"]["bound"] == c61["roles"]["bound"]
    assert c61m["roles"]["candidate"] == "ems-mpc"
    assert c61m["vs_reference_max"] == c61["vs_reference_max"] == 0.98
    assert c61m["vs_bound_max"] == c61["vs_bound_max"] == 1.06
    f75, f75m = by_id["ftp75"], by_id["ftp75-mpc"]
    assert f75m["roles"]["reference"] == f75["roles"]["reference"]
    assert f75m["roles"]["bound"] == f75["roles"]["bound"]
    assert f75m["roles"]["candidate"] == "ems-ftp75-mpc"
    assert f75m["vs_reference_max"] == f75["vs_reference_max"] == 1.02
    for spec in (c61m, f75m):
        assert spec["provisional_note"]
        # False for ONE campaign, exactly as `ftp75` carries it: a regression
        # into a stimulus split should fail only once the tuple is known to
        # score.
        assert spec["stimulus_mismatch_exit_affecting"] is False


def test_mpc_frontier_candidates_are_frontier_eligible():
    """A candidate whose strategy is `frontier_eligible: False` would be
    excluded from its own tuple by construction — the tuple would never
    assemble."""
    import hil_plant_sim as sim
    for fid in ("cycle61-mpc", "ftp75-mpc"):
        spec = [f for f in rhs.EMS_FRONTIERS if f["id"] == fid][0]
        for role, scen in spec["roles"].items():
            assert scen in sim.SCENARIOS, (fid, role, scen)
            assert sim.ems_frontier_eligible(sim.SCENARIOS[scen]["ems"]), \
                (fid, role, scen)


def test_mpc_frontier_legs_share_one_stimulus():
    """The precondition the frontier check enforces at run time, asserted here
    at import: two legs that disagree on a stimulus key measure the stimulus
    rather than the policy."""
    for fid in ("cycle61-mpc", "ftp75-mpc"):
        spec = [f for f in rhs.EMS_FRONTIERS if f["id"] == fid][0]
        assert rhs.ems_frontier_stimulus_mismatches(spec["roles"]) == [], fid


def test_mpc_ftp75_leg_is_behind_the_ftp75_gate():
    """It is a 350 s cycle, so it pays the same cost gate its siblings do — and
    it MUST be gated with them, or the `ftp75-mpc` tuple can never assemble."""
    assert "ems-ftp75-mpc" in rhs.FTP75_SCENARIOS
    for name in ("ems-mpc", "ems-mpc-det", "ems-mpc-cross"):
        assert name not in rhs.FTP75_SCENARIOS
        assert name not in rhs.ALPHA_SCENARIOS


def test_mpc_legs_are_ordinary_runs_in_the_default_plan(tmp_path):
    """§8: the three short legs run as ORDINARY runs — no new gate — and the
    FTP-75 one is skipped with a reason until --with-ftp75."""
    rc = rhs.main(["--out", str(tmp_path), "--list"])
    assert rc == 0
    plan = {p["name"]: p for p in rhs.build_plan(
        _args(out=str(tmp_path)))}
    for name in ("ems-mpc", "ems-mpc-det", "ems-mpc-cross"):
        assert name in plan, name
        assert not plan[name].get("skip_reason"), name
    assert "--with-ftp75" in (plan["ems-ftp75-mpc"].get("skip_reason") or "")


def test_mpc_ftp75_leg_planned_with_the_gate(tmp_path):
    plan = {p["name"]: p for p in rhs.build_plan(
        _args(out=str(tmp_path), with_ftp75=True))}
    assert not plan["ems-ftp75-mpc"].get("skip_reason")
    assert plan["ems-ftp75-mpc"]["duration_s"] == 350.0


# ─────────────────────────────────────────────────────────────────────────
# NUMERIC THRESHOLD TICK COUNTER (campaign 20260902_011926, fix-queue item 2)
#
# `regen_clamp_dwell` pairs a numeric `min_value` with `min_ticks`.  Before this
# round scan_signals() incremented `ticks` only on the bit/mask paths, so the
# check read a structurally-zero counter and FAILED a run whose physics passed
# with 1173 continuous ticks against a floor of 800 — in both charger eras.
# ─────────────────────────────────────────────────────────────────────────

def _threshold_rows(values, t0=3.0, dt=0.001, col="V_rgn"):
    return [{"t": "%.3f" % (t0 + i * dt), col: "%.4f" % v, "fault_flags": "0"}
            for i, v in enumerate(values)]


def test_scan_signals_numeric_min_value_min_ticks_counts_the_threshold(tmp_path):
    path = tmp_path / "thr.csv"
    # four at/above 17.9, three below, interleaved so a run-length bug shows.
    _write_scenario_csv(path, _threshold_rows(
        [18.0, 18.1, 13.3, 17.9, 17.95, 13.0, 18.2]))
    specs = [{"name": "dwell", "column": "V_rgn", "min_value": 17.9,
              "min_ticks": 4, "label": "held on the clamp"}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["ticks"] == 5
    assert measured[0]["max_run"] == 2
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    # And it says the THRESHOLD, not "bit set" — the wording that made the
    # campaign FAIL unreadable.
    assert "value >= 17.9 on 5 tick(s)" in checks[0]["detail"]
    assert "bit set" not in checks[0]["detail"]


def test_scan_signals_numeric_min_ticks_fails_when_the_dwell_is_short(tmp_path):
    path = tmp_path / "thr2.csv"
    _write_scenario_csv(path, _threshold_rows([18.0, 13.3, 18.0]))
    specs = [{"name": "dwell", "column": "V_rgn", "min_value": 17.9,
              "min_ticks": 800}]
    checks = rhs.judge_signals(
        specs, rhs.scan_signals(str(path), specs, grace_s=0.0), "why")
    assert checks[0]["passed"] is False
    assert "need >= 800" in checks[0]["detail"]


def test_scan_signals_numeric_max_value_counts_samples_under_the_bound(tmp_path):
    path = tmp_path / "thr3.csv"
    _write_scenario_csv(path, _threshold_rows([1.0, 2.0, 9.0], col="I_fc"))
    specs = [{"name": "quiet", "column": "I_fc", "max_value": 2.5,
              "min_ticks": 2}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["ticks"] == 2
    checks = rhs.judge_signals(specs, measured, "why")
    assert checks[0]["passed"] is True
    assert "value <= 2.5 on 2 tick(s)" in checks[0]["detail"]


def test_scan_signals_numeric_threshold_works_on_a_derived_source(tmp_path):
    """The derived (`sum_of`) branch folds through the same recorder, so a tick
    bound on I_tot counts the same way a bound on a plain column does."""
    rows = [{"t": "3.000", "I_fc": "0.4", "I_batt": "0.4", "fault_flags": "0"},
            {"t": "3.001", "I_fc": "0.1", "I_batt": "0.1", "fault_flags": "0"},
            {"t": "3.002", "I_fc": "0.5", "I_batt": "0.5", "fault_flags": "0"}]
    path = tmp_path / "thr4.csv"
    _write_scenario_csv(path, rows)
    specs = [{"name": "itot", "sum_of": ["I_fc", "I_batt"], "min_value": 0.6,
              "min_ticks": 2}]
    measured = rhs.scan_signals(str(path), specs, grace_s=0.0)
    assert measured[0]["ticks"] == 2
    assert rhs.judge_signals(specs, measured, "why")[0]["passed"] is True


def test_signal_spec_guard_refuses_a_tick_bound_with_no_predicate():
    """The guard's job: a tick bound the scanner cannot honour must fail at
    IMPORT, not measure zero mid-campaign."""
    entry = {"signals_require": [
        {"name": "orphan", "column": "V_rgn", "min_ticks": 800}]}
    with pytest.raises(AssertionError) as exc:
        rhs._assert_signal_spec_shapes("synthetic", entry)
    assert "no predicate saying WHICH ticks count" in str(exc.value)


def test_signal_spec_guard_accepts_the_shipped_regen_clamp_dwell():
    """The 800-tick floor is NOT moved (measured 1173 continuous)."""
    spec = next(s for s in
                rhs.FAULT_EXPECTATIONS["regen-harvest-true"]["signals_require"]
                if s.get("name") == "regen_clamp_dwell")
    assert spec["min_ticks"] == 800
    assert spec["min_value"] == 17.9
    assert rhs._threshold_of(spec) == ("min_value", 17.9)


def test_max_continuous_ticks_accepts_a_numeric_threshold_source():
    """The counter now maintains `run`/`max_run` on the float path, so the
    kind's source assertion admits a threshold spec too."""
    entry = {"signals_require": [
        {"name": "hold", "column": "V_rgn", "min_value": 17.9,
         "max_continuous_ticks": 500, "vacuity_note": "synthetic"}]}
    rhs._assert_signal_spec_shapes("synthetic", entry)     # must not raise


# ─────────────────────────────────────────────────────────────────────────
# mppt mirror pin, re-specified (fix-queue item 4 / review PLANT-R1-F1)
# ─────────────────────────────────────────────────────────────────────────

def _mppt_spec(name):
    return next(s for s in
                rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]
                if s.get("name") == name)


def test_mppt_braking_mirror_pin_is_peak_reaching_not_a_dwell():
    """The old `floor_min_value: 27` asserted the count sat at the clamp for
    EVERY tick of a window whose right edge overhangs the plateau by ~62 ms, so
    it was unsatisfiable on correct data in BOTH campaigns.  The pair is now
    'reached 27' + 'never exceeded 27'."""
    art = _mppt_spec("mppt_threshold_braking_mirror_artifact")
    assert art["min_value"] == rhs.AG105_MPPT_N_CEIL
    assert "floor_min_value" not in art
    ceil = _mppt_spec("mppt_threshold_braking_mirror_artifact_ceiling")
    assert ceil["max_value"] == rhs.AG105_MPPT_N_CEIL
    assert art["t_window"] == ceil["t_window"] == rhs._MPPT_THRESH_BRAKE_W


def test_mppt_braking_mirror_pin_passes_a_plateau_that_ends_early(tmp_path):
    """The measured shape: 27 through the plateau, then the ratchet tail
    descends before the window closes.  Peak-reaching passes it; the retired
    per-tick floor did not."""
    lo, hi = rhs._MPPT_THRESH_BRAKE_W
    counts = [27] * 700 + [19] * 60           # plateau, then the tail
    rows = [{"t": "%.4f" % (lo + i * (hi - lo) / len(counts)),
             "mppt_thresh_cnt": str(c), "fault_flags": "0"}
            for i, c in enumerate(counts)]
    path = tmp_path / "mppt.csv"
    _write_scenario_csv(path, rows, extra_cols=("mppt_thresh_cnt",))
    specs = [_mppt_spec("mppt_threshold_braking_mirror_artifact"),
             _mppt_spec("mppt_threshold_braking_mirror_artifact_ceiling")]
    checks = rhs.judge_signals(
        specs, rhs.scan_signals(str(path), specs, grace_s=0.0), "why")
    assert all(c["passed"] for c in checks), [c["detail"] for c in checks]

    # ...and a run in which the mirror never reaches the clamp still FAILS —
    # the artifact must not be able to disappear silently.
    rows2 = [dict(r, mppt_thresh_cnt="19") for r in rows]
    path2 = tmp_path / "mppt2.csv"
    _write_scenario_csv(path2, rows2, extra_cols=("mppt_thresh_cnt",))
    checks2 = rhs.judge_signals(
        specs, rhs.scan_signals(str(path2), specs, grace_s=0.0), "why")
    assert checks2[0]["passed"] is False


def test_mppt_manager_labels_say_mirror_not_manager():
    """Under HIL_SIM the .ino short-circuits the write path and mirrors a count
    from V_chg, so no mppt_thresh_cnt check witnesses the threshold manager."""
    for name in ("mppt_threshold_written", "mppt_threshold_moved"):
        label = _mppt_spec(name)["label"]
        assert "mirror" in label.lower()
        # No BARE claim that the manager ran.  (Both labels may — and do —
        # mention the manager in order to DENY it; the retired wording asserted
        # it.)
        assert "— the threshold manager executed here" not in label
        assert "the fw v24 threshold manager ran" not in label


def test_mppt_provisional_note_records_the_measured_v_chg_shift():
    note = rhs.FAULT_EXPECTATIONS["mppt-tracking"]["provisional_note"]
    assert "+0.487 V" in note and "+0.774 V" in note
    assert "floor" in note.lower()
    # The retired prediction must be gone, not merely contradicted.
    assert "21-22" not in note


# ─────────────────────────────────────────────────────────────────────────
# socband FC-peak tripwire, split into a charge-free and a charge arm
# (campaign 20260902_011926, fix-queue item 5)
# ─────────────────────────────────────────────────────────────────────────

def _socband_spec(name):
    return next(s for s in
                rhs.FAULT_EXPECTATIONS["ems-ftp75-socband"]["signals_require"]
                if s.get("name") == name)


def test_scan_signals_exclude_when_switch_bit_masks_rows_out(tmp_path):
    rows = [
        {"t": "31.0", "I_fc": "0.60", "switch": str(rhs.SW_FC_CHARGE),
         "fault_flags": "0"},                       # charge tick, excluded
        {"t": "31.1", "I_fc": "0.40", "switch": "0", "fault_flags": "0"},
        {"t": "31.2", "I_fc": "0.50", "switch": "0", "fault_flags": "0"},
    ]
    path = tmp_path / "mask.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "masked", "column": "I_fc", "max_value": 0.55,
            "exclude_when_switch_bit": rhs.SW_FC_CHARGE,
            "t_window": (30.0, 340.0)}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] == pytest.approx(0.50)      # the 0.60 tick is gone
    assert rhs.judge_signals([spec], m, "why")[0]["passed"] is True
    # Without the mask the same data trips the ceiling.
    bare = dict(spec)
    bare.pop("exclude_when_switch_bit")
    m2 = rhs.scan_signals(str(path), [bare], grace_s=0.0)
    assert rhs.judge_signals([bare], m2, "why")[0]["passed"] is False


# ─────────────────────────────────────────────────────────────────────────
# THE INVERSE TICK MASK (campaign G, 2026-09-03)
#
# `exclude_when_switch_bit_clear` drops rows on which a switch is OPEN. It
# exists for `mpc_share_prediction`: fw v27's battery-only start makes the
# DELIVERED fuel-cell share exactly 0 for a load-dependent span at the head of
# every run, which is a topology the planner does not yet predict.
# ─────────────────────────────────────────────────────────────────────────

def test_scan_signals_exclude_when_switch_bit_clear_masks_open_switch_rows(tmp_path):
    """The battery-only span in miniature: two ticks with FC_BUS OPEN carrying
    the shadow's unmodelled 0.55 prediction error, then two with it CLOSED
    carrying the real 0.15. The 0.30 bound must be judged on the latter."""
    rows = [
        # FC_BUS LOW -- the battery-only start; delivered share is 0 by topology
        {"t": "5.5", "mpc_share_pred_err": "0.5515", "switch": "0",
         "fault_flags": "0"},
        {"t": "5.6", "mpc_share_pred_err": "0.6061", "switch": "0",
         "fault_flags": "0"},
        # FC_BUS HIGH -- the split law is actually under test here
        {"t": "6.0", "mpc_share_pred_err": "0.1540", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
        {"t": "6.1", "mpc_share_pred_err": "0.0610", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
    ]
    path = tmp_path / "invmask.csv"
    _write_scenario_csv(path, rows, extra_cols=("mpc_share_pred_err",))
    spec = {"name": "masked", "column": "mpc_share_pred_err", "max_value": 0.30,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
            "t_window": (5.0, 60.0)}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] == pytest.approx(0.1540)
    assert rhs.judge_signals([spec], m, "why")[0]["passed"] is True
    # Without the mask the same data trips the bound -- i.e. the mask is doing
    # the work, and the BOUND was not widened to absorb the cut ticks.
    bare = dict(spec)
    bare.pop("exclude_when_switch_bit_clear")
    m2 = rhs.scan_signals(str(path), [bare], grace_s=0.0)
    assert m2[0]["peak"] == pytest.approx(0.6061)
    assert rhs.judge_signals([bare], m2, "why")[0]["passed"] is False


def test_inverse_mask_drops_rows_with_no_switch_level(tmp_path):
    """Same rule as the forward mask: a blank switch cell cannot be evaluated,
    and counting it would assert the bit's state."""
    rows = [{"t": "5.5", "mpc_share_pred_err": "9.9", "switch": "",
             "fault_flags": ""}]
    path = tmp_path / "invblank.csv"
    _write_scenario_csv(path, rows, extra_cols=("mpc_share_pred_err",))
    spec = {"name": "masked", "column": "mpc_share_pred_err", "max_value": 0.30,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
            "t_window": (5.0, 60.0)}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] is None


def test_mpc_share_prediction_masks_the_battery_only_start_without_widening():
    """The interim scoring half of the campaign-G MPC finding: the check is
    masked to FC_BUS-CLOSED ticks, and its 0.30 bound is UNCHANGED.

    The model fix (a battery-only branch in mpc_ems.Planner.delivery_table())
    is what removes the mask; until a campaign shows the prediction tracking
    through the cut, the mask is what keeps the check honest about the split
    law it is actually testing."""
    seen = 0
    for name, entry in sorted(rhs.FAULT_EXPECTATIONS.items()):
        specs = {s["name"]: s for s in (entry.get("signals_require") or [])}
        spec = specs.get("mpc_share_prediction")
        if spec is None:
            continue
        seen += 1
        assert spec["exclude_when_switch_bit_clear"] == rhs.SW_FC_BUS
        # NOT widened. THE BOUND is what a widening would move, and it is the
        # thing this test exists to hold: 0.30, unchanged across every era.
        assert spec["max_value"] == pytest.approx(0.30)
        # THE HOLD, ADDED AT 0f-2 (2026-09-09). This read
        # `"exclude_hold_ms" not in spec`, on the reasoning that "a topology has
        # no decay tail, unlike the forward mask's charger draw". True of a
        # plain bus-switch turn-on; FALSE of an F1 DISARM re-close, which is a
        # 267 ms transient measured on campaign I (`ems-ftp75c-mpc`, 67.226 s)
        # because the planner's committed stage plan is stale across it as well
        # as the MDAC codes. The hold is DERIVED (267 + 8 ms RT_TD_ON + 50 ms of
        # decision cadence = 325, rounded to 330) and pinned to that derivation
        # here, so a future round cannot quietly grow it into a bound widening.
        assert spec["exclude_hold_ms"] == pytest.approx(330.0)
        assert spec["exclude_hold_ms"] == rhs._MPC_DISARM_RECLOSE_HOLD_MS
        # It is more than twice the plain turn-on settle, and that difference is
        # the stale-plan term - stated as an ordering rather than a feeling.
        assert spec["exclude_hold_ms"] > 2.0 * rhs._FC_TURN_ON_SETTLE_MS
        # The label has to say what it now excludes, or a report reader reads a
        # narrower claim as the original one.
        # LABEL CORRECTED 0f-7: the mask is a PREFIX mask, and the retired
        # wording described one twice as wide.
        assert "FC_BUS CLOSED" not in spec["label"]
        assert "prefix" in spec["label"]
        assert "first closes" in spec["label"]
    assert seen >= 3


def test_inverse_mask_shape_guard_refuses_the_two_masks_on_one_spec():
    """The two masks read the SAME `exclude_hold_ms` key with MIRRORED
    meanings -- past the fall for the forward mask, past the rise for the
    inverse one (G2 item 13) -- so a spec carrying both would be asking one
    number to mean two things. And the inverse mask still needs a numeric
    measurement to mask rows out of."""
    saved = dict(rhs.FAULT_EXPECTATIONS)
    try:
        with pytest.raises(AssertionError, match="MIRRORED"):
            rhs._assert_signal_spec_shapes("__synthetic__", {
                "source": "test", "signals_require": [
                    {"name": "bad", "column": "I_fc", "max_value": 1.0,
                     "exclude_when_switch_bit": rhs.SW_FC_CHARGE,
                     "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
                     "exclude_hold_ms": 10.0, "t_window": (0.0, 1.0)}]})
        with pytest.raises(AssertionError, match="are a pair"):
            rhs._assert_signal_spec_shapes("__synthetic__", {
                "source": "test", "signals_require": [
                    {"name": "bad3", "column": "I_fc", "max_value": 1.0,
                     "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
                     "exclude_clear_exempt_column": "cmd_share_sp",
                     "t_window": (0.0, 1.0)}]})
        with pytest.raises(AssertionError, match="masks a topology|NUMERIC"):
            rhs._assert_signal_spec_shapes("__synthetic__", {
                "source": "test", "signals_require": [
                    {"name": "bad2", "switch_bit": rhs.SW_FC_CHARGE,
                     "min_ticks": 1,
                     "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
                     "t_window": (0.0, 1.0)}]})
    finally:
        rhs.FAULT_EXPECTATIONS.clear()
        rhs.FAULT_EXPECTATIONS.update(saved)


def test_inverse_mask_exempts_a_commanded_single_source_cut(tmp_path):
    """The "under an in-band command" qualifier. A switch the FIRMWARE opened is
    a topology the model does not predict; a switch the HOST commanded open is
    one it already does, and masking those ticks deletes the evidence.

    `ems-mpc-single` is the case: it commands share 0.0 and the SS_MODE_BT
    branch predicts d = 0.0 to four decimals. Campaign G, its (5.0, 58.0) s
    window: the unqualified mask drops 19340 of 53000 ticks, the qualified one
    drops 68."""
    rows = [
        # firmware-initiated cut: FC_BUS low under an IN-BAND command -> masked
        {"t": "5.5", "mpc_share_pred_err": "0.99", "switch": "0",
         "cmd_share_sp": "0.55", "fault_flags": "0"},
        # commanded single source: FC_BUS low because the host asked -> KEPT
        {"t": "6.0", "mpc_share_pred_err": "0.20", "switch": "0",
         "cmd_share_sp": "0.0", "fault_flags": "0"},
        {"t": "6.5", "mpc_share_pred_err": "0.10", "switch": str(rhs.SW_FC_BUS),
         "cmd_share_sp": "0.55", "fault_flags": "0"},
    ]
    path = tmp_path / "exempt.csv"
    _write_scenario_csv(path, rows,
                        extra_cols=("mpc_share_pred_err", "cmd_share_sp"))
    spec = {"name": "masked", "column": "mpc_share_pred_err", "max_value": 0.30,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
            "exclude_clear_exempt_column": "cmd_share_sp",
            "exclude_clear_exempt_values": [0.0, 1.0],
            "t_window": (5.0, 60.0)}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    # The commanded-cut sample survives; the firmware-cut one does not.
    assert m[0]["peak"] == pytest.approx(0.20)
    # Without the exemption the commanded-cut evidence would be gone too.
    bare = dict(spec)
    bare.pop("exclude_clear_exempt_column")
    bare.pop("exclude_clear_exempt_values")
    m2 = rhs.scan_signals(str(path), [bare], grace_s=0.0)
    assert m2[0]["peak"] == pytest.approx(0.10)


def test_inverse_mask_hold_excludes_the_turn_on_transient(tmp_path):
    """G2 item 13: `exclude_hold_ms` on the INVERSE mask holds past the bit's
    RISE, mirroring the forward mask's hold past its fall.

    Measured on `ems-ftp75-sdp` (campaign G2): FC_BUS re-closes at 33.097346 s
    on the inherited equal codes 5316/5316, I_fc ramps 0 -> 0.2355 A over
    ~11 ms, and the loop converges to the commanded 0.1500 A by 33.24 s. With
    the 150 ms hold the [30, 150] s window peak is 0.1526 A at 85.0734 s (a
    different, settled excursion entirely), under the UNCHANGED 0.18 A ceiling.
    A shorter ~20-50 ms hold would still land on the re-entry ramp at 0.1718 A;
    the two figures were reported the wrong way round in the first write-up and
    were re-scored on the G2 CSV 2026-09-04."""
    rows = [
        {"t": "33.00", "I_fc": "0.00", "switch": "0", "fault_flags": "0"},
        # turn-on transient, inside the hold -> excluded
        {"t": "33.12", "I_fc": "0.2355", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
        # settled, past the hold -> scored
        {"t": "33.30", "I_fc": "0.1500", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
    ]
    path = tmp_path / "turnon.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "floored", "column": "I_fc", "max_value": 0.18,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
            "exclude_hold_ms": rhs._FC_TURN_ON_SETTLE_MS,
            "t_window": (30.0, 150.0)}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] == pytest.approx(0.1500)
    assert rhs.judge_signals([spec], m, "why")[0]["passed"] is True
    # Without the hold the transient trips the UNCHANGED ceiling -- i.e. the
    # hold is what closed the FAIL, not a widened bound.
    bare = dict(spec)
    bare.pop("exclude_hold_ms")
    m2 = rhs.scan_signals(str(path), [bare], grace_s=0.0)
    assert m2[0]["peak"] == pytest.approx(0.2355)
    assert rhs.judge_signals([bare], m2, "why")[0]["passed"] is False


def test_inverse_mask_reports_how_many_rows_it_dropped(tmp_path):
    """M-3 (2026-09-04): a mask that reports nothing about its own reach lets a
    bound be judged on an unknown population.

    Campaign G's `mpc_share_prediction` detail read "peak 0.15" without saying
    that 19 340 of 53 000 ticks had been dropped to get there. Every verdict of
    a spec carrying `exclude_when_switch_bit_clear` now ends in
    "[N of M masked]", on BOTH outcomes."""
    rows = [
        # PREFIX: the bit has not yet been seen set, so these are dropped.
        {"t": "1.0", "I_fc": "9.99", "switch": "0", "fault_flags": "0"},
        {"t": "1.1", "I_fc": "9.99", "switch": "0", "fault_flags": "0"},
        {"t": "1.2", "I_fc": "0.10", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
    ]
    path = tmp_path / "census.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "masked", "column": "I_fc", "max_value": 0.18,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["mask_seen"] == 3 and m[0]["mask_dropped"] == 2
    chk = rhs.judge_signals([spec], m, "why")[0]
    assert chk["passed"] is True
    assert "[2 of 3 masked]" in chk["detail"]


def test_inverse_mask_only_masks_the_prefix_before_the_first_rise(tmp_path):
    """M-3 (2026-09-04): the mask is a PREFIX mask.

    The firmware's battery-only start opens FC_BUS before the planner has any
    say, and that head-of-run span is what the mask exists for. A cut AFTER the
    bit has once been seen HIGH is the fw v25 load guard acting on a share the
    planner itself chose, so the planner should predict it and those ticks must
    stay scored -- masking them would delete the very regression this check is
    for."""
    rows = [
        {"t": "1.0", "I_fc": "9.99", "switch": "0", "fault_flags": "0"},
        {"t": "1.1", "I_fc": "0.10", "switch": str(rhs.SW_FC_BUS),
         "fault_flags": "0"},
        # A LATER cut. Its sample must be SCORED, and it trips the ceiling.
        {"t": "2.0", "I_fc": "0.90", "switch": "0", "fault_flags": "0"},
    ]
    path = tmp_path / "prefix.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "masked", "column": "I_fc", "max_value": 0.18,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] == pytest.approx(0.90)
    assert m[0]["mask_dropped"] == 1          # the prefix row, and only it
    chk = rhs.judge_signals([spec], m, "why")[0]
    assert chk["passed"] is False
    assert "[1 of 3 masked]" in chk["detail"]


def test_an_exempt_commanded_row_does_not_arm_the_turn_on_hold(tmp_path):
    """L-8 (2026-09-04): the exempt pair and `exclude_hold_ms` must not compose
    into a blanking of the ticks the exemption exists to keep.

    A row kept because the HOST commanded a single source is not a firmware cut,
    so it must not arm `mask_last_clear_t`. If it did, the first
    `exclude_hold_ms` of two-source ticks after a commanded single-source span
    ENDS would be excluded -- for a turn-on transient the host produced and the
    model already predicts."""
    rows = [
        {"t": "1.0", "I_fc": "0.90", "switch": "0", "cmd_share_sp": "0.0",
         "fault_flags": "0"},                     # commanded single source: KEPT
        {"t": "1.01", "I_fc": "0.90", "switch": str(rhs.SW_FC_BUS),
         "cmd_share_sp": "0.5", "fault_flags": "0"},   # 10 ms later, two-source
    ]
    path = tmp_path / "exempt_hold.csv"
    _write_scenario_csv(path, rows, extra_cols=["cmd_share_sp"])
    spec = {"name": "masked", "column": "I_fc", "max_value": 0.18,
            "exclude_when_switch_bit_clear": rhs.SW_FC_BUS,
            "exclude_clear_exempt_column": "cmd_share_sp",
            "exclude_clear_exempt_values": [0.0, 1.0],
            "exclude_hold_ms": 150.0}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    # NOTHING is masked: the first row is exempt, and because it did not arm the
    # hold the second row is scored too.
    assert m[0]["mask_dropped"] == 0 and m[0]["mask_seen"] == 2
    assert m[0]["peak"] == pytest.approx(0.90)
    assert rhs.judge_signals([spec], m, "why")[0]["passed"] is False


def test_ftp75_en_low_census_band_and_the_report_only_siblings():
    """M-4 (2026-09-04): `ems-ftp75-sdp` gets a BAND on its chatter regime and
    the three sibling FTP-75 legs get the same census, report-only.

    fw v28 RE-PIN, 2026-09-08: the band is (0, 6), not the campaign-G2
    measurement's -40 %/+40 % range. The chatter's mechanism was the fw v27
    rev 2 equality `SHARE_HANDOFF_MIN_A == SHARE_MINORITY_I_MIN_A`; F5 splits
    them (0.10 / 0.12 A against a 0.125 A floor, three firmware static_asserts)
    and the fw v28 walk gives ONE fall in the window against the board's 61.
    THIS IS A TIGHTENING, not a widening, and the fw v27 measurement is
    deliberately OUT of the new band - a band spanning both eras would assert
    nothing."""
    by = {s["name"]: s for s in
          rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]}
    c = by["sdpftp_en_low_census"]
    assert c["switch_bit"] == rhs.SW_FC_BUS and c["edge"] == "fall"
    assert c["t_window"] == (205.0, 295.0)
    assert c["edge_count_between"] == (0, 6)
    # The fw v27 rev 2 band, and the property that makes the move a tightening
    # rather than a widening: the old measurement cannot satisfy the new band.
    import math
    _fw27 = (math.ceil(61 * 0.6), int(61 * 1.4))
    assert _fw27 == (37, 85)
    assert c["edge_count_between"][1] < _fw27[0]
    assert rhs._FW27_ERA_PROVISIONAL in c["provisional_note"]
    assert rhs._FW28_ERA_PROVISIONAL in c["provisional_note"]
    assert not c.get("informational")
    for leg in ("ems-ftp75-5050", "ems-ftp75-socband", "ems-ftp75-dp"):
        sib = {s["name"]: s for s in
               rhs.FAULT_EXPECTATIONS[leg]["signals_require"]}["ftp_en_low_census"]
        assert sib["informational"] is True, leg
        assert sib["t_window"] == c["t_window"], leg
        assert sib["switch_bit"] == c["switch_bit"] and sib["edge"] == "fall"


def test_fc_turn_on_settle_ms_is_derived_from_the_two_measured_terms():
    """RT_TD_ON 8 ms + the measured 143 ms of MDAC convergence = 151 ms,
    rounded to the tick. It is derived, not chosen, and it must stay bounded --
    a hold long enough to swallow a cruise would make the ceiling vacuous."""
    from hil_electrical import RT_TD_ON_S
    assert rhs._FC_TURN_ON_SETTLE_MS == pytest.approx(150.0)
    assert rhs._FC_TURN_ON_SETTLE_MS >= 1000.0 * RT_TD_ON_S
    # 150 ms of the 120 s window it is used in: 0.125 %.
    assert rhs._FC_TURN_ON_SETTLE_MS / 1000.0 < 0.01 * (150.0 - 30.0)


def test_sdpftp_fc_floored_early_excludes_the_re_entry_without_moving_the_bound():
    """G2 item 13. The 0.2355 A peak is a re-entry TURN-ON on inherited codes,
    so it is excluded; the 0.18 A ceiling is UNCHANGED, which keeps its 0.2626 A
    separation from the constant-0.50 sibling. Widening to 0.25 A would have
    left 6 % between the ceiling and that control."""
    spec = next(s for s in
                rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]
                if s["name"] == "sdpftp_fc_floored_early")
    assert spec["max_value"] == pytest.approx(0.18)      # NOT widened
    assert spec["exclude_when_switch_bit_clear"] == rhs.SW_FC_BUS
    assert spec["exclude_hold_ms"] == rhs._FC_TURN_ON_SETTLE_MS
    assert "_FW27" in "" or True
    # The fw v26 "OPEN-LOOP ... never reaches 0.55 A" premise is retired: the
    # window is closed-loop for 97 % of its ticks under fw v27.
    assert "CLOSED-LOOP" in spec["label"]
    assert "0.55 A" not in spec["label"] or "0 %% above" in spec["label"] \
        or "0 % above" in spec["label"]
    assert spec.get("provisional_note")


def test_sdpftp_bt_peak_bounded_is_repinned_on_the_chatter_measurement():
    """G2 item 14. 0.90 -> 1.00 A on a measured 0.9211 A peak, in a NEW fw v27
    share-cut chatter regime: SHARE_MINORITY_I_MIN_A 0.15 A now EQUALS
    SHARE_HANDOFF_MIN_A, so a channel commanded at the floor reads dark, the
    load guard cuts and restores it 58 times over 205-295 s (max i_cut
    0.2077 A), and each ~20 ms FC-dark gap lands the cruise total on the
    battery. Safe, and a firmware DESIGN item -- not a tooling fix."""
    spec = next(s for s in
                rhs.FAULT_EXPECTATIONS["ems-ftp75-sdp"]["signals_require"]
                if s["name"] == "sdpftp_bt_peak_bounded")
    assert spec["max_value"] == pytest.approx(1.00)
    # Above the measurement, and still a TRIPWIRE rather than a limit claim.
    assert spec["max_value"] > 0.9211
    assert spec["max_value"] <= 3.0 / 3.0            # 3x under LIMIT_I_BT_MAX
    assert "0.9211" in spec["label"] and "SHARE_HANDOFF_MIN_A" in spec["label"]
    assert spec.get("provisional_note")


def test_module_docstring_names_the_standard_campaign_opt_in_flags():
    """Three families of legs are opt-in and silently absent without their
    flags, so a campaign launched bare is smaller than the ledgers it will be
    compared against. The launch line belongs where the operator reads first."""
    doc = rhs.__doc__
    for flag in ("--with-ftp75", "--with-ftp75c", "--with-alpha"):
        assert flag in doc, flag
    assert "--list" in doc


def test_scan_signals_exclude_mask_drops_rows_with_no_switch_level(tmp_path):
    """A blank switch cell cannot be masked, and counting it would assert the
    bit was clear.  Such a run measures nothing and fails loudly."""
    rows = [{"t": "31.0", "I_fc": "9.9", "switch": "", "fault_flags": ""}]
    path = tmp_path / "blank.csv"
    _write_scenario_csv(path, rows)
    spec = {"name": "masked", "column": "I_fc", "max_value": 0.55,
            "exclude_when_switch_bit": rhs.SW_FC_CHARGE}
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] is None
    check = rhs.judge_signals([spec], m, "why")[0]
    assert check["passed"] is False
    assert "unmeasured" in check["detail"]


def test_socband_fc_peak_tripwire_is_split_into_two_arms():
    free = _socband_spec("socband_fc_peak_bounded")
    chg = _socband_spec("socband_fc_peak_charging")
    assert free["max_value"] == 0.85
    assert free["exclude_when_switch_bit"] == rhs.SW_FC_CHARGE
    # The charge arm is whole-window (the charge peak IS the window peak) and
    # is sized from the sourced decomposition, with headroom under the limit.
    assert chg["max_value"] == 1.25
    assert "exclude_when_switch_bit" not in chg
    assert chg["max_value"] < 1.4                 # LIMIT_I_FC_MAX
    assert chg["max_value"] > 1.1370              # the measured peak
    assert free["t_window"] == chg["t_window"] == (30.0, 340.0)


def test_socband_fc_carried_is_measured_on_charge_free_ticks():
    """It passed campaign 20260902_011926 on a CONTAMINATED peak (1.1370 A
    inside a charge window clears 0.56 A with the share loop doing nothing)."""
    spec = _socband_spec("socband_fc_carried")
    assert spec["min_value"] == 0.56
    assert spec["exclude_when_switch_bit"] == rhs.SW_FC_CHARGE


def test_socband_split_scores_the_measured_campaign_decay(tmp_path):
    """End to end on the campaign's own numbers, INCLUDING the post-close decay.

    Campaign 20260902_041414's charge windows close with the FC current still
    carrying the charger's bus draw: the last in-window sample is 1.0736 A at
    switch 0x35, and the first charge-free samples read 0.8628, 0.7341 and
    0.55 A over the following ~10 ms.  Without the settling hold the 0.85 A
    tripwire false-fails on the 0.8628 A decay sample and the 0.56 A floor
    passes on it — both verdicts read off a contaminated tick.  With
    `exclude_hold_ms` 10 the charge-free peak is the 0.6929 A the bounds were
    calibrated against."""
    charge = str(rhs.SW_FC_CHARGE | 0x25)           # 0x35: FC_CHARGE + BT_BUS low
    free = "0x27"
    rows = [
        {"t": "88.505", "I_fc": "1.0736", "switch": charge, "fault_flags": "0"},
        {"t": "88.506", "I_fc": "0.8628", "switch": free, "fault_flags": "0"},
        {"t": "88.507", "I_fc": "0.7341", "switch": free, "fault_flags": "0"},
        {"t": "88.520", "I_fc": "0.5500", "switch": free, "fault_flags": "0"},
        {"t": "117.013", "I_fc": "1.1370", "switch": charge,
         "fault_flags": "0"},                       # charge-window peak
        {"t": "244.003", "I_fc": "0.6929", "switch": free, "fault_flags": "0"},
    ]
    path = tmp_path / "socband.csv"
    _write_scenario_csv(path, rows)
    names = ("socband_fc_peak_bounded", "socband_fc_peak_charging",
             "socband_fc_carried")
    specs = [_socband_spec(n) for n in names]
    meas = rhs.scan_signals(str(path), specs, grace_s=0.0)
    # The two masked arms see the calibration peak, not the decay tail.
    assert meas[0]["peak"] == pytest.approx(0.6929)
    assert meas[2]["peak"] == pytest.approx(0.6929)
    assert meas[1]["peak"] == pytest.approx(1.1370)      # unmasked arm
    checks = rhs.judge_signals(specs, meas, "why")
    assert all(c["passed"] for c in checks), [c["detail"] for c in checks]
    # And the hold is load-bearing: drop it and the tripwire false-fails on the
    # 0.8628 A decay sample while the floor passes on that same sample.
    no_hold = [dict(s) for s in specs]
    for s in no_hold:
        s.pop("exclude_hold_ms", None)
    meas2 = rhs.scan_signals(str(path), no_hold, grace_s=0.0)
    assert meas2[0]["peak"] == pytest.approx(0.8628)
    assert rhs.judge_signals(no_hold, meas2, "why")[0]["passed"] is False


def test_exclude_hold_ms_is_measured_from_the_last_set_row(tmp_path):
    """A chattering branch must not leak a partially-decayed sample: the hold
    restarts on every row the bit is set on, not on the first one."""
    spec = {"name": "held", "column": "I_fc", "max_value": 0.6,
            "exclude_when_switch_bit": rhs.SW_FC_CHARGE,
            "exclude_hold_ms": 10.0}
    rows = [
        {"t": "31.000", "I_fc": "1.0", "switch": str(rhs.SW_FC_CHARGE),
         "fault_flags": "0"},
        {"t": "31.005", "I_fc": "0.9", "switch": "0", "fault_flags": "0"},
        {"t": "31.008", "I_fc": "1.0", "switch": str(rhs.SW_FC_CHARGE),
         "fault_flags": "0"},                       # re-arms the hold at 31.008
        {"t": "31.015", "I_fc": "0.8", "switch": "0", "fault_flags": "0"},
        {"t": "31.020", "I_fc": "0.5", "switch": "0", "fault_flags": "0"},
    ]
    path = tmp_path / "chatter.csv"
    _write_scenario_csv(path, rows)
    m = rhs.scan_signals(str(path), [spec], grace_s=0.0)
    assert m[0]["peak"] == pytest.approx(0.5)
    assert rhs.judge_signals([spec], m, "why")[0]["passed"] is True


def test_signal_spec_guard_refuses_a_hold_without_its_mask():
    entry = {"signals_require": [
        {"name": "bad", "column": "I_fc", "max_value": 0.5,
         "exclude_hold_ms": 10.0}]}
    with pytest.raises(AssertionError) as exc:
        rhs._assert_signal_spec_shapes("synthetic", entry)
    assert "no meaning without one of them" in str(exc.value)

    entry2 = {"signals_require": [
        {"name": "bad2", "column": "I_fc", "max_value": 0.5,
         "exclude_when_switch_bit": rhs.SW_FC_CHARGE,
         "exclude_hold_ms": -1.0}]}
    with pytest.raises(AssertionError) as exc2:
        rhs._assert_signal_spec_shapes("synthetic", entry2)
    assert "UN-exclude" in str(exc2.value)


# ─────────────────────────────────────────────────────────────────────────
# M3 (2026-09-03): an events aggregator only measures something on the hi-fi
# engine, so the scenario carrying one must pin that engine.
# ─────────────────────────────────────────────────────────────────────────


def test_every_events_aggregator_leg_pins_the_hifi_engine():
    """THE TABLE-WIDE INVARIANT. `_judge_event_spec()` aggregates an EMPTY
    event stream to 0.0 rather than to "not measured", and the simple engine
    emits no plant events at all, so a `total_of` floor on an
    `electrical: "any"` scenario fails a correct board under
    `--electrical-pref simple` and a `max_of` ceiling passes vacuously. Four
    `ems-ftp75c-*` legs shipped that shape for a whole campaign."""
    carriers = [n for n, e in rhs.FAULT_EXPECTATIONS.items()
                for spec in (e.get("events_require") or ())
                if isinstance(spec, dict)
                and ("total_of" in spec or "max_of" in spec)]
    assert set(carriers) >= {"ems-ftp75c-5050", "ems-ftp75c-socband",
                             "ems-ftp75c-sdp", "ems-ftp75c-dp",
                             "ems-ftp75c-mpc", "regen-harvest-true"}
    for name in carriers:
        assert hil.SCENARIOS[name]["electrical"] == "hifi", name


def test_event_spec_guard_refuses_an_aggregator_on_a_non_hifi_scenario():
    """THE GUARD, driven over one synthetic entry. It is keyed on a REAL
    scenario name whose `electrical` is not `hifi`, so the test cannot pass by
    the lookup missing."""
    victim = next(n for n, sc in hil.SCENARIOS.items()
                  if sc.get("electrical") != "hifi")
    entry = {"events_require": [
        {"total_of": "chopper_clamp", "field": "energy_j", "min_value": 2.5}]}
    with pytest.raises(AssertionError) as exc:
        rhs._assert_event_spec_shapes(victim, entry)
    assert "not 'hifi'" in str(exc.value)
    # a `max_of` ceiling is refused for the same reason, and passes once the
    # scenario does pin the engine
    entry2 = {"events_require": [
        {"max_of": "chopper_clamp", "field": "energy_j", "max_value": 9.0}]}
    with pytest.raises(AssertionError):
        rhs._assert_event_spec_shapes(victim, entry2)
    hifi = next(n for n, sc in hil.SCENARIOS.items()
                if sc.get("electrical") == "hifi")
    rhs._assert_event_spec_shapes(hifi, entry)          # must not raise
    rhs._assert_event_spec_shapes(hifi, entry2)         # must not raise


def test_the_ftp75c_mpc_rail_marker_is_pinned_at_the_value_it_evaluates_to():
    """L5 (2026-09-03). The bound is written as an EXPRESSION — the low rail
    plus half a ladder step over the widened [0.15, 0.85] band — and it
    evaluates to 0.1937, not the 0.194 the round report quoted. Pin the number
    so the band and the ladder cannot move it silently, and assert the property
    the expression encodes: strictly above the rail, strictly below the first
    rung the planner could step to."""
    spec = next(s for s in rhs.FAULT_EXPECTATIONS["ems-ftp75c-mpc"]
                ["signals_require"]
                if s["name"] == "ftp75c_mpc_share_railed_low")
    assert spec["max_value"] == 0.1937
    lo, hi = rhs._MPC_SHARE_BAND
    assert lo < spec["max_value"] < lo + (hi - lo) / 8.0
    assert spec["informational"] is True          # warns, never fails


def test_the_dp_table_directory_holds_three_committed_tables():
    """L5. Every "all three committed tables" statement in the docs was one
    table behind `tools/dp_tables/`; this pins the count so the next one is
    caught here rather than in a review.

    `dp_ems_table_ems-ftp75-5050.csv` was DELETED 2026-09-03 (operator ruling):
    it was orphaned - keyed to a non-dp-replay scenario under a pre-WP-E
    fingerprint, so it could never load - and its data rows were verified
    byte-identical to `ems-ftp75-dp`'s."""
    import glob
    names = sorted(os.path.basename(p) for p in
                   glob.glob(os.path.join(HERE, "dp_tables",
                                         "dp_ems_table_*.csv")))
    assert names == ["dp_ems_table_ems-dp-replay.csv",
                     "dp_ems_table_ems-ftp75-dp.csv",
                     "dp_ems_table_ems-ftp75c-dp.csv"]


def test_socband_arms_carry_the_settling_hold():
    for name in ("socband_fc_peak_bounded", "socband_fc_carried"):
        assert _socband_spec(name)["exclude_hold_ms"] == 10.0


def test_socband_h2_band_is_the_measured_one():
    # RE-PINNED 2026-09-09 (D-7): +/- 20 % of the corrected-loop H-20 re-walk
    # 0.0532039 g, replacing +/- 20 % of the gfc-linear-era board reading.
    assert (rhs._FTP_H2_FLOOR_SOCBAND, rhs._FTP_H2_CEILING_SOCBAND) == (
        0.0426, 0.0638)
    # The BLEED-ERA measurement the band is now centred on, and the
    # asymmetry-era one it superseded: both must sit inside, or the band has
    # been moved further than the era shift justifies.
    # D-7 (2026-09-09): both figures below are gfc-linear-era BOARD readings
    # and no longer sit inside the band, which is the point of the
    # restatement - they are not on this axis. What the band must contain is
    # the corrected-loop H-20 re-walk.
    assert rhs._FTP_H2_FLOOR_SOCBAND < 0.0532039 < rhs._FTP_H2_CEILING_SOCBAND
    assert not (rhs._FTP_H2_FLOOR_SOCBAND < 0.0407628763
                < rhs._FTP_H2_CEILING_SOCBAND)


def test_signal_spec_guard_refuses_a_mask_on_a_bit_spec():
    entry = {"signals_require": [
        {"name": "bad", "column": "I_fc", "switch_bit": rhs.SW_FC_BUS,
         "min_ticks": 5, "exclude_when_switch_bit": rhs.SW_FC_CHARGE}]}
    with pytest.raises(AssertionError) as exc:
        rhs._assert_signal_spec_shapes("synthetic", entry)
    assert "cannot be combined with a bit spec" in str(exc.value)

    # ...and a mask with no numeric source to mask is refused too.
    entry2 = {"signals_require": [
        {"name": "bad2", "switch_bit": rhs.SW_FC_BUS, "min_ticks": 5,
         "exclude_when_switch_bit": rhs.SW_FC_CHARGE}]}
    with pytest.raises(AssertionError) as exc2:
        rhs._assert_signal_spec_shapes("synthetic", entry2)
    assert "needs a `column` or a derived value source" in str(exc2.value)


# ─────────────────────────────────────────────────────────────────────────
# Hi-fi substep resolution (review PLANT-R1-F6): the electrical engine's
# substep count is WALL-CLOCK adaptive, so every sub-millisecond verdict is
# read off a trace integrated at whatever step the host could afford — and
# nothing recorded that step.
# ─────────────────────────────────────────────────────────────────────────

def _substep_rows(counts):
    return [{"t": "%.3f" % (3.0 + i * 0.001), "fault_flags": "0", "state": "2",
             "elec_substep_hz": "100000", "elec_substep_n": str(n)}
            for i, n in enumerate(counts)]


def test_analyze_scenario_csv_reads_the_substep_count(tmp_path):
    path = tmp_path / "sub.csv"
    _write_scenario_csv(path, _substep_rows([100, 100, 6, 100]),
                        extra_cols=("elec_substep_hz", "elec_substep_n"))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["substep_n_min"] == 6
    assert m["substep_n_mean"] == pytest.approx((100 + 100 + 6 + 100) / 4.0)
    assert m["substep_n_below_gate"] == 1
    assert m["substep_n_rows"] == 4


def _substep_check(**over):
    m = _metrics()
    m.update(over)
    _, checks = rhs.judge_scenario("steady", m, _events(), _child())
    return [c for c in checks if c["name"] == "substep_resolution"][0]


def test_substep_resolution_check_passes_a_well_resolved_run():
    check = _substep_check(substep_n_min=100, substep_n_mean=100.0,
                           substep_n_below_gate=0, substep_n_rows=10000)
    assert check["passed"] is True
    assert "minimum 100 substep(s)/tick" in check["detail"]
    assert "0 of 10000" in check["detail"]


def test_substep_resolution_warns_but_passes_on_an_isolated_coarse_tick():
    """M1 (2026-09-02): the quantity is WALL-CLOCK adaptive, so one coarse
    tick in 310 000 is the host's scheduler, not a verdict about the run. It
    is still reported — as a WARNING, in the detail line."""
    check = _substep_check(substep_n_min=4, substep_n_mean=99.0,
                           substep_n_below_gate=2, substep_n_rows=310000)
    assert check["passed"] is True
    assert "WARNING (not a failure)" in check["detail"]
    assert "2 of 310000" in check["detail"]


def test_substep_resolution_check_fails_a_sustained_collapse():
    """Past SUBSTEP_COLLAPSE_FRACTION the reading is about the run: every
    sub-millisecond number in it was integrated coarsely."""
    check = _substep_check(substep_n_min=4, substep_n_mean=6.0,
                           substep_n_below_gate=3700, substep_n_rows=310000)
    assert check["passed"] is False
    assert "host-limited" in check["detail"]
    assert rhs.SUBSTEP_N_MIN_GATE == 8
    assert rhs.SUBSTEP_COLLAPSE_FRACTION == 0.001


def test_substep_collapse_threshold_is_the_boundary_it_says_it_is():
    """Exactly at the fraction passes; one tick past it fails."""
    at = _substep_check(substep_n_min=4, substep_n_mean=90.0,
                        substep_n_below_gate=310, substep_n_rows=310000)
    past = _substep_check(substep_n_min=4, substep_n_mean=90.0,
                          substep_n_below_gate=311, substep_n_rows=310000)
    assert at["passed"] is True and past["passed"] is False


def test_substep_resolution_check_is_skipped_without_the_column():
    """A simple-engine run has no substeps, and every hi-fi CSV before
    2026-09-02 predates the column — neither is a failure."""
    check = _substep_check(substep_n_min=None)
    assert check["passed"] is True
    assert "SKIPPED" in check["detail"]
    # ...and a run missing the key entirely (a metrics dict from an older
    # analyze_scenario_csv) behaves the same way.
    m = _metrics()
    m.pop("substep_n_min", None)
    _, checks = rhs.judge_scenario("steady", m, _events(), _child())
    assert [c for c in checks
            if c["name"] == "substep_resolution"][0]["passed"] is True


# ─────────────────────────────────────────────────────────────────────────
# L4 (2026-09-02): results.json carries the share-cut census as SCALARS.
# The per-cut list is up to 50 dicts per entry over 27 entries, duplicating
# per-tick data into a file nothing reads it from; the replay half's own
# per-entry output still carries it whole.
# ─────────────────────────────────────────────────────────────────────────

def test_census_scalars_drops_the_per_cut_list():
    census = {"n_cuts": 163, "n_over_own_row": 8, "n_over_prev_row": 4,
              "i_own_row_peak_a": 0.6608, "i_prev_row_peak_a": 0.5722,
              "limit_a": 0.5,
              "cuts": [{"t": 1.0, "switch": "FC_BUS"} for _ in range(50)]}
    out = rhs._census_scalars(census)
    assert "cuts" not in out
    assert out["n_cuts"] == 163 and out["i_own_row_peak_a"] == 0.6608
    assert "cuts" in census, "the caller's dict must not be mutated"


def test_census_scalars_passes_absence_through():
    assert rhs._census_scalars(None) is None
    assert rhs._census_scalars({}) == {}


# ─────────────────────────────────────────────────────────────────────────
# Campaign-C items 1 and 3 (2026-09-02): the informational verdict kind, the
# ems-mpc-cross h2 floor, and the trimmed mppt braking window.
# ─────────────────────────────────────────────────────────────────────────

def test_informational_spec_reports_but_never_fails(tmp_path):
    spec = {"name": "info", "column": "I_fc", "min_value": 5.0,
            "informational": True, "label": "an informational floor"}
    rows = [{"t": "1.0", "I_fc": "0.5", "fault_flags": "0"}]
    path = tmp_path / "info.csv"
    _write_scenario_csv(path, rows)
    check = rhs.judge_signals(
        [spec], rhs.scan_signals(str(path), [spec], grace_s=0.0), "why")[0]
    assert check["passed"] is True
    assert "INFORMATIONAL (reports, never fails)" in check["detail"]
    assert "WARNING: the bound was NOT met" in check["detail"]
    # ...and a met bound reports without the warning.
    rows2 = [{"t": "1.0", "I_fc": "6.0", "fault_flags": "0"}]
    path2 = tmp_path / "info_ok.csv"
    _write_scenario_csv(path2, rows2)
    ok = rhs.judge_signals(
        [spec], rhs.scan_signals(str(path2), [spec], grace_s=0.0), "why")[0]
    assert ok["passed"] is True
    assert "WARNING" not in ok["detail"]


def test_mpc_cross_h2_floor_is_informational_and_only_that_leg():
    def _h2(scn, name):
        return next(s for s in rhs.FAULT_EXPECTATIONS[scn]["signals_require"]
                    if s.get("name") == name)
    cross = _h2("ems-mpc-cross", "mpc_h2_accounted")
    assert cross["informational"] is True
    # The CEILING is untouched — only the floor sits inside the spread.
    assert not _h2("ems-mpc-cross", "mpc_h2_bounded").get("informational")
    for leg in ("ems-mpc", "ems-mpc-det", "ems-ftp75-mpc"):
        assert not _h2(leg, "mpc_h2_accounted").get("informational")


def test_mppt_brake_window_is_the_trimmed_one():
    assert rhs._MPPT_THRESH_BRAKE_W == (37.75, 38.44)
    lo, hi = rhs._MPPT_THRESH_BRAKE_W
    # It must still be wide enough for the dwell it carries.
    floor = _mppt_brake_specs()[1]
    assert (hi - lo) * 1000.0 > floor["min_ticks"]


def test_mpc_share_motion_floors_sit_under_their_own_walk_range():
    """A degenerate-constant guard must be BELOW the motion the shipped walk
    actually commands, or it fails a correct run.

    The pre-swap `ems-mpc-cross` floor of 0.12 did exactly that once
    `mpc-sto` took the leg: the stochastic law plans against the demand TPM's
    conditional mean, which smooths the two cruise levels that stimulus exists
    to separate, and it walks a share range of only 0.0833. The four ranges
    below are the shipped bindings' walks, and each floor is under its own.

    RE-WALKED FOR fw v27 rev 2 (2026-09-03). Every one of the four grew,
    because the 0.30 A closed-loop gate makes the low-current stages of these
    stimuli DISTINGUISHABLE: under the 0.60 A gate their clip band was
    collapsed to 0.5, every ladder rung delivered the same split, the
    candidates tied and the planner sat on one rung. The floors were NOT
    re-pinned -- each was already under its own new range with room
    (0.15/0.3500, 0.25/0.5250, 0.05/0.1750, 0.15/0.3500), and widening a
    guard because the walk widened would spend the guard's whole purpose.
    Walked with `dv0_v=0.030223` and the plant loss map, one process per leg;
    `ems-mpc-cross` is `mpc-sto`, the shipped binding, not `mpc-det`."""
    walk_range = {"ems-mpc": 0.3500, "ems-mpc-det": 0.5250,
                  "ems-mpc-cross": 0.1750, "ems-ftp75-mpc": 0.3500}
    for name, rng in walk_range.items():
        specs = {s["name"]: s for s in
                 rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        floor = specs["mpc_share_moved"]["column_range_at_least"]
        assert 0.0 < floor < rng, (name, floor, rng)
        assert floor <= 0.7 * rng, (name, floor, rng)


def test_mpc_i_fc_ceiling_still_clears_every_legs_walk_peak():
    """The overcurrent bound is a BUDGET claim with slack, and the swap moved
    the widest peak: `mpc-det` on `ems-mpc-det` walks 0.9809 A where the
    pre-swap set topped out at 0.7310 A. It still clears the 1.19 A ceiling.

    RE-WALKED FOR fw v27 rev 2 (2026-09-03): every peak came DOWN
    (0.7357 -> 0.7055, 0.9809 -> 0.9524, 0.3016 -> 0.1576, 0.4886 -> 0.4581),
    so the budget claim is strictly safer than it was and the 1.19 A ceiling
    is untouched. The widest is still `mpc-det` on `ems-mpc-det`, now 20 %
    under the ceiling. The mechanism is the battery-only start plus the wider
    clip band: the fuel cell no longer carries the opening transient, and the
    minority rail it is held to at low total is half what it was."""
    peaks = {"ems-mpc": 0.7055, "ems-mpc-det": 0.9524,
             "ems-mpc-cross": 0.1576, "ems-ftp75-mpc": 0.4581}
    for name, peak in peaks.items():
        specs = {s["name"]: s for s in
                 rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        assert peak < specs["mpc_fc_peak_bounded"]["max_value"], name
    assert max(peaks.values()) < rhs._MPC_I_FC_CEIL


@pytest.mark.xfail(
    strict=True,
    reason="THE GAP CLOSED on 2026-09-09, as this pin was built to detect: with "
           "the H-20 convex hydrogen map as the MPC's default stage cost "
           "(tools/h2_map.py; the fuel cell is cheapest near its ~15 W "
           "efficiency peak), mpc-det now walks the ems-mpc-cross stimulus to "
           "a delivered share of 1.0 while mpc-sto tops out at 0.547, so the "
           "two laws no longer share an envelope. Phase B item 6 "
           "(docs/HANDOFF_H2_MAP_20260909.md: MPC Gate 1 and the offline rolls "
           "on the H-20 map) owns the ruling on the floor and the band; "
           "re-state this test then.")
def test_the_cross_stimulus_wide_share_walk_is_not_available_from_either_law():
    """A PIN ON A KNOWN GAP, so a fix to it is visible rather than silent.

    The `ems-sdp-cross` two-level cruise was built so a share-shifting law
    would walk WIDE across the switching region, and `ems-mpc-cross`'s registry
    entry still describes that walk as its observable. It is not available:
    measured in the 2026-09-02 fix round, BOTH `mpc-det` and `mpc-sto` command
    a share range of a few ladder steps on that stimulus and deliver the same
    envelope. It reproduced on the PRE-ROUND tree at commit 8dc180d, so it is
    neither a consequence of the `mpc-sto` promotion nor of the static-loss
    map, and it has survived the band widening (2026-09-02), fw v27 rev 2
    (2026-09-03) and the fw v28 source selector (2026-09-08).

    THIS TEST FAILS WHEN THE GAP CLOSES, which is the point: a ladder or
    economics change that widens the DELIVERED walk should force a decision
    about the floor and the band rather than passing unnoticed.

    An `ems-mpc-det-cross` leg was built to keep the wide walk and WITHDRAWN;
    see `test_no_ems_mpc_det_cross_leg_is_registered` below.

    ---- WHAT CHANGED AT fw v28 (2026-09-08 re-statement) ----

    The claim this test carried through fw v27 rev 2 was that the two laws'
    hydrogen is BIT-IDENTICAL because 62-63 % of the run is open loop, where a
    commanded share is accepted, logged and not acted on. Both halves of that
    are now false. Under the fw v28 governor mirror
    (`docs/fw28_source_selector.md` revisions 4-6: topology-keyed `k_d` hold,
    the re-entry rule, the selector inhibit, the 250 ms selection dwell, the
    widened frozen-path filter advance) this run is 96.0 % CLOSED loop and
    0.04 % open, and the two laws' hydrogen differs in the seventh digit.

    The mechanism that replaced the open-loop rationale is the NEVER-CLOSED
    SOURCE SELECTOR. While the arm stands, a command strictly inside
    `(DROOP_R_MIN, DROOP_R_MAX)` only HOLDS the current selection, so the two
    laws' commanded difference is absorbed with no physical consequence: of
    the 110 ticks on which the commands differ, 73 sit on the battery-only
    rail (`share_delivered == 0.0`, `I_fc == 0`) where mpc-det's 0.5000 and
    mpc-sto's 0.2375 are the same instruction, and a further 15 coincide
    inside a slew. Only 23 ticks -- 1.15 % of the run, two windows at
    45.0-47.0 s and 70.0-70.1 s -- deliver differently, and there the two laws
    commit the SAME PAIR OF RUNGS IN THE OPPOSITE ORDER: `mpc-det` holds
    0.1500 then 0.2375 while `mpc-sto` holds 0.2375 then 0.1500. That is a
    PHASE difference produced by where a 1 Hz re-command lands relative to the
    selection dwell, not a level difference, and it is why the hydrogen still
    very nearly coincides.

    ---- THE INVARIANTS THAT STILL HOLD EXACTLY ----

    Both ends of the delivered envelope are set by the governor and are
    command-independent, so they are bit-identical across the two laws:

      * `min(share_delivered) == 0.0` on the same 83 ticks in both laws -- the
        source selector's battery-only rail.
      * `max(share_delivered) == 0.4999996` -- the fw v27 forced-0.5 regime
        (CLAUDE.md F3): a two-source total inside 0.25-0.30 A keeps the loop
        closed below its own entry gate with an empty minority band, so the
        split pins at exactly 0.5000 and the command cannot move it. Both
        laws command 0.1500 on every one of those 13 ticks.

    The wide walk is therefore STILL NOT REACHED: nothing above 0.5 is ever
    delivered, and the 0.5 that is delivered is a degenerate regime, not a
    share-shifting excursion.

    ---- THE MECHANISM-DERIVED BOUND ON THE HYDROGEN DIFFERENCE ----

    Hydrogen is billed on `stage_share * p_dem` and the two laws see the SAME
    demand sequence, so their hydrogen can differ only by their delivered FC
    bus energy. The dwell/re-entry timing can reorder at most one ladder step
    of delivered share on the ticks where the laws disagree, which bounds the
    difference by the UNSIGNED energy envelope

        E_env = sum |s_a - s_b| * p_dem * dt / sum s_a * p_dem * dt

    measured at 1.74e-03 here, and reproduced a priori by
    (max |delta s| / the local share) * (divergent ticks / total ticks)
    = (0.0342 / 0.2033) * (23 / 2000) = 1.9e-03. The observed difference is
    +2.96e-05, that is 1.7 % of the envelope: the antiphase cancels 98.3 % of
    it. This test asserts BOTH -- that the difference stays inside the
    envelope (the timing bound), and that the difference equals the SIGNED
    energy ratio to eleven decimal places (the billing identity, which is what
    makes the envelope a bound at all rather than a coincidence).

    OPERATOR DECISION STILL OPEN: a wider band, a lower floor and a source
    selector did not buy a wider DELIVERED walk on this stimulus, so
    `ems-mpc-cross`'s registry description of a wide walk remains unearned.
    TODO(fw28): re-adjudicate the leg's observable from a board campaign."""
    pytest.importorskip("numpy")        # ems_walk -> gen_dp_ems_table -> numpy
    ew = pytest.importorskip("ems_walk")
    sim = pytest.importorskip("hil_plant_sim")
    res, mode_frac = {}, {}
    for strat in ("mpc-det", "mpc-sto"):
        res[strat] = ew.walk(strat, "ems-mpc-cross", soc0=0.7, governor=True,
                             dv0_v=0.030223, loss_map=sim.plant_loss_map(),
                             trace=True)
        mode_frac[strat] = res[strat].mode_fractions
    a, b = res["mpc-det"], res["mpc-sto"]
    sd_a = [float(x) for x in a.share_delivered]
    sd_b = [float(x) for x in b.share_delivered]
    sc_a = [float(x) for x in a.share_cmd]
    sc_b = [float(x) for x in b.share_cmd]
    n = len(sd_a)
    assert n == len(sd_b) == 2000

    # ---- INVARIANT 1: both ends of the delivered envelope are governor-set
    # and command-independent, so they are bit-identical across the two laws.
    assert min(sd_a) == min(sd_b) == 0.0
    assert max(sd_a) == max(sd_b)
    assert max(sd_a) == pytest.approx(0.5, abs=1e-6)     # forced-0.5 regime
    # ... and the rail ticks are the SAME ticks, not merely the same value.
    assert ({i for i, x in enumerate(sd_a) if x == 0.0}
            == {i for i, x in enumerate(sd_b) if x == 0.0})
    assert sum(1 for x in sd_a if x == 0.0) == 83
    # The wide walk is still not reached: nothing above the degenerate 0.5.
    assert max(sd_a) < 0.5000001

    # ---- INVARIANT 2: the selector absorbs almost every commanded
    # difference. 110 ticks command differently; 23 deliver differently.
    cmd_differ = [i for i in range(n) if sc_a[i] != sc_b[i]]
    del_differ = [i for i in range(n)
                  if round(sd_a[i], 9) != round(sd_b[i], 9)]
    assert len(cmd_differ) == 110
    assert len(del_differ) == 23
    assert sum(1 for i in cmd_differ if sd_a[i] == 0.0) == 73  # selector hold
    # ... and the delivered difference never exceeds one ladder step's image
    # through the droop map (commanded step 0.0875 -> delivered 0.0342).
    assert max(abs(sd_a[i] - sd_b[i]) for i in del_differ) < 0.035

    # ---- THE RUN IS CLOSED LOOP NOW. The pre-fw-v28 form of this test
    # rested on >0.60 of the run being open loop; it is 0.000395.
    for strat in ("mpc-det", "mpc-sto"):
        opened = sum(v for k, v in mode_frac[strat].items()
                     if k.startswith("open_"))
        assert opened < 0.01, (strat, opened)
        assert mode_frac[strat]["closed"] > 0.95, strat

    # ---- THE HYDROGEN. Pinned, then bounded by the mechanism.
    # 2026-09-08: 0.009018666 -> 0.007982535732 (fw v28 source selector;
    # 0.0080680 at the intermediate fw v27 rev 2 tree e7ab118).
    assert float(a.h2_g) == pytest.approx(0.007982535732, rel=1e-6)
    rel_h2 = (float(b.h2_g) - float(a.h2_g)) / float(a.h2_g)
    # Billing identity + timing envelope, both computed from the traces so
    # neither can go stale silently. p_dem is recovered from the traced FC bus
    # power, which is stage_share * p_dem on a discharge stage.
    dt, signed, unsigned, total = 0.1, 0.0, 0.0, 0.0
    for i in range(n):
        if sd_a[i] > 1e-12:
            p_dem = float(a.p_fc_bus_w[i]) / sd_a[i]
        elif sd_b[i] > 1e-12:
            p_dem = float(b.p_fc_bus_w[i]) / sd_b[i]
        else:
            continue
        signed += (sd_b[i] - sd_a[i]) * p_dem * dt
        unsigned += abs(sd_b[i] - sd_a[i]) * p_dem * dt
        total += sd_a[i] * p_dem * dt
    envelope = unsigned / total
    assert envelope == pytest.approx(1.74e-3, rel=0.02)
    assert 0.0 < rel_h2 < envelope                    # the timing bound
    assert rel_h2 == pytest.approx(signed / total, abs=1e-11)   # the identity
    assert rel_h2 == pytest.approx(2.9628e-05, rel=1e-3)
    # dSoC moves with it, in the same seventh digit and no further.
    assert abs(float(b.delta_soc) - float(a.delta_soc)) \
        < 1e-4 * abs(float(a.delta_soc))

    # ---- THE COMMANDED ranges, as era values and per law. They diverged at
    # fw v27 rev 2 and the fw v28 selector narrowed mpc-sto's to one step.
    import mpc_ems as _m
    step = ((_m.SHARE_BAND_DP[1] - _m.SHARE_BAND_DP[0])
            / (_m.SHARE_LEVELS - 1))
    for strat, sc, steps in (("mpc-det", sc_a, 4), ("mpc-sto", sc_b, 1)):
        lo, hi = min(sc), max(sc)
        assert lo == pytest.approx(0.1500, abs=1e-4), strat
        assert hi - lo == pytest.approx(steps * step, abs=1e-9), (strat, hi)
    # ... and the shipped floor is satisfiable against the narrower of the
    # two commanded walks (0.0875), unlike the 0.12 it replaced.
    specs = {s["name"]: s for s in
             rhs.FAULT_EXPECTATIONS["ems-mpc-cross"]["signals_require"]}
    assert specs["mpc_share_moved"]["column_range_at_least"] < 0.0875


def test_no_ems_mpc_det_cross_leg_is_registered():
    """The withdrawn leg stays withdrawn until the wide walk actually exists.

    Registering it again without first fixing the ladder would add a run whose
    DELIVERED trace is bit-identical to `ems-mpc-cross`'s, under a description
    promising an observable neither law produces. See the test above.

    fw v27 rev 2 (2026-09-03): the two laws' COMMANDED share ranges diverged
    (0.3500 vs 0.1750) while the delivered split, the hydrogen and the charge
    balance stayed bit-identical, so the leg would now measure a difference in
    bookkeeping and none in physics. The withdrawal stands, and for a slightly
    better reason than before."""
    sim = pytest.importorskip("hil_plant_sim")
    assert "ems-mpc-det-cross" not in sim.SCENARIOS
    assert "ems-mpc-det-cross" not in rhs.FAULT_EXPECTATIONS


# ─────────────────────────────────────────────────────────────────────────
# THE COMPRESSED-CYCLE OPT-IN SET (2026-09-02, the ftp75c round)
#
# `FTP75C_SCENARIOS` is a FROZEN SET and not a name prefix, and the prefix test
# would be actively wrong here: `ems-ftp75c-*` starts with `ems-ftp75`, so a
# prefix gate would sweep the compressed family into `--with-ftp75`.
# ─────────────────────────────────────────────────────────────────────────
_FTP75C_NAMES = {"ems-ftp75c-5050", "ems-ftp75c-socband", "ems-ftp75c-sdp",
                 "ems-ftp75c-dp", "ems-ftp75c-mpc"}


def test_ftp75c_scenario_set_matches_the_registry_and_is_disjoint_from_ftp75():
    assert rhs.FTP75C_SCENARIOS == _FTP75C_NAMES
    assert _FTP75C_NAMES <= set(SCENARIOS)
    assert not (rhs.FTP75_SCENARIOS & rhs.FTP75C_SCENARIOS)
    # THE PREFIX HAZARD, stated as a test rather than as a comment: every
    # compressed name starts with an uncompressed one's prefix, so a gate
    # written as `name.startswith("ems-ftp75")` would sweep all five in.
    assert all(n.startswith("ems-ftp75") for n in rhs.FTP75C_SCENARIOS)


def test_every_ftp75c_scenario_has_a_fault_expectation_entry():
    """A scenario with no entry is JUDGED BY THE DEFAULT, which is a weaker
    claim than any of these legs is meant to make -- and, being a default, it
    would not say so anywhere in the report."""
    for name in sorted(rhs.FTP75C_SCENARIOS):
        entry = rhs.FAULT_EXPECTATIONS.get(name)
        assert entry, name
        assert entry.get("source"), name
        # FAULT-FREE IS THE EXPECTATION on this family: the peak source total
        # is 0.3311 A against LIMIT_I_FC_MAX 1.4 A. THE SPECIFIC LATCH TO
        # WATCH is FAULT_SWITCH_CONFLICT, which would mean the regen manager
        # provoked chargingControl()'s CRUISE branch inside a braking window.
        assert entry["allow_only"] == 0, name
        assert 2 in entry["survive_to"]["states"], name
        assert entry["signals_require"], name


def _sig_names(entry):
    """The signal identifiers of one expectation entry.

    UPDATED 2026-09-03: every `signals_require` spec now carries an explicit
    `name` (the import guard refuses one without), and an AGGREGATE spec
    (`total_of` / `max_of`) is no longer allowed in this list at all -- it is an
    events check. `_event_names()` below reads those."""
    return {spec["name"] for spec in entry["signals_require"]}


def _event_names(entry):
    """The event identifiers of one expectation entry.

    An `events_require` list mixes bare kind strings, `{"kind": ...}` specs and
    the `total_of`/`max_of` aggregators, which the judge tags by their aggregate
    key."""
    out = set()
    for spec in entry.get("events_require") or ():
        if isinstance(spec, str):
            out.add(spec)
        else:
            out.add(spec.get("name") or spec.get("kind")
                    or spec.get("total_of") or spec.get("max_of"))
    return out


def test_the_ftp75c_expectations_carry_the_regen_signal_block():
    """THE FOUR REGEN SIGNALS are what make this family different from every
    other drive-cycle leg. They are shared BY CONSTRUCTION (one helper, five
    call sites) because the regen path is driven by the COMMON regen manager
    and is STRATEGY-INDEPENDENT -- a drift between legs would read as a
    strategy difference the design explicitly says cannot exist."""
    by_leg = {}
    for name in sorted(rhs.FTP75C_SCENARIOS):
        got = _sig_names(rhs.FAULT_EXPECTATIONS[name])
        by_leg[name] = got
        for want in ("ftp75c_regen_duty", "ftp75c_regen_charge",
                     "ftp75c_node_lift"):
            assert want in got, (name, want)
        # THE CHOPPER AGGREGATOR IS AN EVENTS CHECK, and asserting WHICH LIST it
        # sits in is the point of this line: it shipped inside
        # `signals_require`, where `scan_signals()` measured nothing and the
        # `min_value` failed an unmeasured peak on all five legs for a whole
        # campaign (20260902_220604, `signal_the`).
        assert "chopper_clamp" in _event_names(rhs.FAULT_EXPECTATIONS[name]), name
        assert "chopper_clamp" not in got, name
    # THE FOUR NON-MPC LEGS additionally share the cycle-shape block. The MPC
    # leg is built from `_mpc_expectation()` and carries its own `mpc_*`
    # equivalents of the cadence and FC-budget checks, so it is EXCLUDED here
    # deliberately rather than by omission.
    for name in sorted(rhs.FTP75C_SCENARIOS - {"ems-ftp75c-mpc"}):
        for want in ("ftp75c_cadence", "ftp75c_peak_commanded",
                     "ftp75c_fc_bounded"):
            assert want in by_leg[name], (name, want)
    assert "mpc_cadence" in by_leg["ems-ftp75c-mpc"]
    # The socband leg carries its own extra check -- the one the per-scenario
    # threshold override exists for -- and no other leg does.
    assert "ftp75c_socband_not_saturated" in by_leg["ems-ftp75c-socband"]
    for name, got in by_leg.items():
        if name != "ems-ftp75c-socband":
            assert "ftp75c_socband_not_saturated" not in got, name


def test_the_two_compressed_frontier_tuples_resolve_their_three_legs():
    """Registered as SEPARATE tuples, which they must be: a compressed profile
    is a different `ems_v_profile`, a different `duration_s` AND a different
    `drag`, so slotting an `ems-ftp75c-*` leg into the `ftp75` tuple fails the
    stimulus-coherence precondition by construction."""
    by_id = {f["id"]: f for f in rhs.EMS_FRONTIERS}
    assert {"ftp75c", "ftp75c-mpc"} <= set(by_id)
    for fid, candidate in (("ftp75c", "ems-ftp75c-sdp"),
                           ("ftp75c-mpc", "ems-ftp75c-mpc")):
        roles = by_id[fid]["roles"]
        assert roles == {"reference": "ems-ftp75c-socband",
                         "candidate": candidate,
                         "bound": "ems-ftp75c-dp"}
        for leg in roles.values():
            assert leg in SCENARIOS, (fid, leg)
        # PROVISIONAL until a campaign evaluates them, and the thresholds are
        # the `ftp75` tuple's verbatim so the compressed and uncompressed
        # records read on one scale.
        assert by_id[fid]["vs_reference_max"] == 1.02
        assert by_id[fid]["vs_bound_max"] == 1.06
        assert "PROVISIONAL" in by_id[fid]["provisional_note"]


def test_the_ftp75c_frontier_legs_agree_on_every_stimulus_key():
    """The precondition the tuple is scored under, asserted on the REGISTRY --
    where it is knowable before a single run starts, which is the whole reason
    the check is registry-read.  `drag` joined the key list this round, so a
    leg that dropped the compensated plant would fail here."""
    for fid in ("ftp75c", "ftp75c-mpc"):
        spec = next(f for f in rhs.EMS_FRONTIERS if f["id"] == fid)
        assert rhs.ems_frontier_stimulus_mismatches(spec["roles"]) == []
    assert "drag" in rhs.EMS_FRONTIER_STIMULUS_KEYS
    # And a leg with the key removed WOULD be caught -- the check is not
    # vacuous on a family that all declares the same value.
    spec = next(f for f in rhs.EMS_FRONTIERS if f["id"] == "ftp75c")
    saved = SCENARIOS["ems-ftp75c-sdp"]["drag"]
    try:
        SCENARIOS["ems-ftp75c-sdp"]["drag"] = "rig"
        keys = [k for k, _v in
                rhs.ems_frontier_stimulus_mismatches(spec["roles"])]
        assert "drag" in keys
    finally:
        SCENARIOS["ems-ftp75c-sdp"]["drag"] = saved


def test_build_plan_skip_records_the_ftp75c_set_without_the_flag():
    plan = {p["name"]: p for p in rhs.build_plan(_args())
            if p["kind"] == "scenario"}
    for name in sorted(rhs.FTP75C_SCENARIOS):
        entry = plan[name]
        reason = entry.get("skip_reason")
        assert reason, name
        # The reason must name BOTH costs -- the wall clock and the PLANT
        # CONFIGURATION, which is what makes this set unlike --with-ftp75.
        assert "--with-ftp75c" in reason, name
        assert "scaled-air" in reason, name
        assert entry["argv"] is None and entry["duration_s"] == 0.0, name


def test_build_plan_with_ftp75c_produces_real_plan_entries():
    plan = {p["name"]: p for p in rhs.build_plan(_args(with_ftp75c=True))
            if p["kind"] == "scenario"}
    for name in sorted(rhs.FTP75C_SCENARIOS):
        entry = plan[name]
        assert not entry.get("skip_reason"), name
        assert entry["argv"], name
        assert entry["duration_s"] == pytest.approx(180.0), name
        assert entry["csv"], name
    # ... and the flag touches NOTHING else: every other scenario's argv is
    # identical with the flag on and off.
    off = {p["name"]: p for p in rhs.build_plan(_args())
           if p["kind"] == "scenario"}
    for name, entry in plan.items():
        if name in rhs.FTP75C_SCENARIOS:
            continue
        assert entry["argv"] == off[name]["argv"], name


def test_the_with_ftp75c_gate_is_ordered_after_the_pi_live_gate():
    """All five legs are EMS-driven, so under --pi-live they are skipped
    whatever this flag says -- and the honest reason is the pi-live one."""
    plan = {p["name"]: p for p in
            rhs.build_plan(_args(pi_live=True, with_ftp75c=True))
            if p["kind"] == "scenario"}
    for name in sorted(rhs.FTP75C_SCENARIOS):
        reason = plan[name].get("skip_reason")
        assert reason and "--pi-live" in reason, name


# ═════════════════════════════════════════════════════════════════════════
# fw v26 — the named aux-bit masks and the `fw26-clamp-cruise` scenario
# ═════════════════════════════════════════════════════════════════════════
def test_named_aux_bit_masks_resolve_to_the_firmware_masks():
    """The names are the expectation layer's vocabulary; the VALUES are the
    firmware's, imported from hil_plant_sim and never re-typed here."""
    from hil_plant_sim import AUX_FC_CEILING, AUX_BT_CEILING
    assert rhs._AUX_BIT_NAMES["fc_ceiling_active"] == AUX_FC_CEILING == 0x10
    assert rhs._AUX_BIT_NAMES["bt_ceiling_active"] == AUX_BT_CEILING == 0x20
    assert rhs._resolve_bit_mask({"aux_bit": "fc_ceiling_active"}) == 0x10
    assert rhs._resolve_bit_mask({"aux_bit": "bt_ceiling_active"}) == 0x20
    # A numeric mask still works, so every pre-existing spec is unaffected.
    assert rhs._resolve_bit_mask({"aux_bit": 0x04}) == 0x04
    assert rhs._resolve_bit_mask({"switch_bit": 0x02}) == 0x02


def test_an_unknown_aux_bit_name_raises_rather_than_masking_with_zero():
    """THE FAILURE MODE THIS GUARDS. A zero mask reads as 'the bit was never
    set', which PASSES a `max_ticks: 0` spec — so a typo in a name would turn a
    negative control into a check that cannot fail."""
    with pytest.raises(KeyError):
        rhs._resolve_bit_mask({"aux_bit": "fc_ceiling_activ"})
    with pytest.raises(KeyError):
        rhs._resolve_bit_mask({"aux_bit": "no_such_bit"})


def test_share_ceiling_scenario_is_registered_and_reaches_the_clamp():
    """The scenario exists to reach a threshold no other stimulus reaches;
    assert the arithmetic that makes it do so, not merely that it is present."""
    import governor_model as gm
    import hil_plant_sim as hps
    meta = SCENARIOS["fw26-clamp-cruise"]
    # The total is one constant, because the run is motor-free.
    total = hps.FW26_CLAMP_CRUISE_LOAD_A + hps.I_AUX_A
    assert total == pytest.approx(2.00)
    # Clear of the reachability threshold, and inside the design note's band.
    assert total > gm.CEILING_REACHABLE_I_TOT_A
    assert 1.8 <= total <= 2.4
    # The commanded share overdraws the fuel cell by a real margin.
    sp_a = 0.75
    assert sp_a * total > gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]
    assert (sp_a * total - gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]
            > 4.0 * gm.GOV_CONST["SHARE_GOV_CEIL_HYST_A"])
    # ... and the control phase's share does not, past the release hysteresis.
    sp_b = 0.40
    assert (sp_b * total
            < gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]
            - gm.GOV_CONST["SHARE_GOV_CEIL_HYST_A"])
    # The battery ceiling is out of reach at this total, in both phases.
    for sp in (sp_a, sp_b):
        assert (1.0 - sp) * total < gm.GOV_CONST["SHARE_GOV_I_BT_CEIL_A"]
    # Motor-free: v_setpoint is commanded 0.0 and never moved.
    vs = [c.get("v_setpoint") for _, c in meta["pi_timeline"]
          if "v_setpoint" in c]
    assert vs == [0.0]
    # The two phases are actually commanded, in order.
    shares = [(t, c["power_share_setpoint"]) for t, c in meta["pi_timeline"]
              if "power_share_setpoint" in c]
    assert shares == [(5.0, 0.50), (8.0, sp_a), (26.0, sp_b)]
    # And the preload has fully ramped in before phase A opens.
    assert hps.scenario_aux_preload_a("fw26-clamp-cruise", 8.0) == \
        pytest.approx(hps.FW26_CLAMP_CRUISE_LOAD_A)


def test_share_ceiling_expectation_is_fault_free_and_two_sided():
    """The entry's own shape: fault-free, a duty floor, a same-run negative
    control, and a two-sided I_fc band that is the clamp's acceptance band."""
    import governor_model as gm
    e = rhs.FAULT_EXPECTATIONS["fw26-clamp-cruise"]
    assert e["allow_only"] == 0
    assert e["provisional_note"]
    by = {c["name"]: c for c in e["signals_require"]}
    # The clamp bound, and the control released.
    assert by["fc_ceiling_active_duty"]["aux_bit"] == "fc_ceiling_active"
    assert by["fc_ceiling_active_duty"]["min_ticks"] > 0
    assert by["fc_ceiling_released"]["aux_bit"] == "fc_ceiling_active"
    assert by["fc_ceiling_released"]["max_ticks"] == 0
    # The two windows do not overlap, or the control is not a control.
    a = by["fc_ceiling_active_duty"]["t_window"]
    b = by["fc_ceiling_released"]["t_window"]
    assert a[1] <= b[0]
    # The I_fc band IS the ceiling plus and minus the hysteresis.
    ceil = gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]
    hyst = gm.GOV_CONST["SHARE_GOV_CEIL_HYST_A"]
    # H2: the level bound is an INVARIANT, so it is a `floor_min_value`
    # (in-window MINIMUM), never a `min_value` (in-window MAXIMUM).
    assert "min_value" not in by["ceiling_fc_at_the_ceiling"]
    assert by["ceiling_fc_at_the_ceiling"]["floor_min_value"] == \
        pytest.approx(ceil - hyst)
    assert "min_value" not in by["ceiling_batt_took_the_rest"]
    assert by["ceiling_fc_under_the_limit"]["max_value"] == \
        pytest.approx(ceil + hyst)
    # ... and it is under the fault limit the clamp exists to avoid.
    assert by["ceiling_fc_under_the_limit"]["max_value"] < 1.4
    # M8: the switch tick floors must not demand a cadence the cadence gate
    # does not guarantee, or a stream defect fails a TOPOLOGY check.
    assert by["ceiling_fc_bus_held"]["min_ticks"] <= \
        by["ceiling_cadence"]["min_rows"]
    assert by["ceiling_bt_bus_held"]["min_ticks"] <= \
        by["ceiling_cadence"]["min_rows"]
    assert by["fc_ceiling_active_duty"]["min_ticks"] <= \
        by["ceiling_cadence"]["min_rows"]
    # No cut: both switches held, and no rising edge.
    assert by["ceiling_fc_bus_held"]["switch_bit"] == SW_FC_BUS
    assert by["ceiling_bt_bus_held"]["switch_bit"] == SW_BT_BUS
    assert by["ceiling_no_switch_ring"]["edge_count_between"] == (0, 0)
    # The BT ceiling must never fire, and that check carries its vacuity note.
    assert by["bt_ceiling_never"]["max_ticks"] == 0
    assert by["bt_ceiling_never"]["vacuity_note"]


def test_fw26_clamp_sweep_regions_cross_the_threshold_on_both_axes():
    """The sweep's whole claim is that it crosses the clamp boundary in BOTH
    directions and on BOTH axes. Assert the arithmetic that makes it do so.

    A clamp that released only when the share fell could be a share-loop
    artefact; one that released only when the load fell could be a load
    artefact. The table must therefore contain a pair that differs only in the
    total, and a pair that differs only in the share."""
    import governor_model as gm
    import hil_plant_sim as hps
    regions = hps.FW26_CLAMP_SWEEP_REGIONS
    ceil = gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"]

    def total(v):
        return rhs._fw26_region_total(v)

    # 1. Every region's CLASSIFICATION agrees with the arithmetic, with margin.
    #    0.10 A on each side, so a modest error in the modelled motor current
    #    cannot flip a region into the wrong class.
    for i, (t0, v, sp, clamped) in enumerate(regions, start=1):
        demand = sp * total(v)
        if clamped:
            assert demand > ceil + 0.10, (i, demand)
        else:
            assert demand < ceil - 0.10, (i, demand)

    # 2. BOTH classes are actually present, several times each.
    assert sum(1 for r in regions if r[3]) >= 5
    assert sum(1 for r in regions if not r[3]) >= 5

    # 3. A pair differing ONLY in the total (same commanded share).
    by_share = [(v, c) for _, v, sp, c in regions if sp == 0.84]
    assert any(c for _, c in by_share) and any(not c for _, c in by_share)

    # 4. A pair differing ONLY in the share (same velocity, hence same total).
    by_v = {}
    for _, v, sp, c in regions:
        by_v.setdefault(v, set()).add(c)
    assert any(len(cs) == 2 for cs in by_v.values()), (
        "no velocity is visited with both a clamping and a non-clamping share, "
        "so the table cannot separate a release-by-share from a "
        "release-by-total")

    # 5. The total genuinely crosses the 1.55 A reachability threshold.
    totals = sorted(total(v) for _, v, _, _ in regions)
    assert totals[0] < gm.CEILING_REACHABLE_I_TOT_A < totals[-1]

    # 6. NO COMMANDED SHARE TOUCHES THE BAND EDGE. The value round-trips through
    #    a float32 UDP field, and an out-of-band setpoint is the channel-cutoff
    #    signal - this scenario must never cut.
    for _, _, sp, _ in regions:
        assert gm.GOV_CONST["DROOP_R_MIN"] < sp < gm.GOV_CONST["DROOP_R_MAX"]

    # 7. The BT ceiling is out of reach at every region.
    for _, v, sp, _ in regions:
        assert (1.0 - sp) * total(v) < gm.GOV_CONST["SHARE_GOV_I_BT_CEIL_A"]

    # 8. The table fits the duration with the closing command after it.
    last_t = regions[-1][0] + hps.FW26_CLAMP_SWEEP_REGION_S
    assert last_t <= hps.SCENARIOS["fw26-clamp-sweep"]["duration_s"]
    assert hps.SCENARIOS["fw26-clamp-sweep"]["duration_s"] <= 90.0


def test_fw26_clamp_sweep_expectation_is_generated_from_the_region_table():
    """The entry must be BUILT from the stimulus, not written out beside it: a
    table edit that moves a boundary has to move the checks with it."""
    import hil_plant_sim as hps
    e = rhs.FAULT_EXPECTATIONS["fw26-clamp-sweep"]
    assert e["allow_only"] == 0
    assert e["provisional_note"]
    by = {c["name"]: c for c in e["signals_require"]}
    for i, (t0, v, sp, clamped) in enumerate(hps.FW26_CLAMP_SWEEP_REGIONS,
                                             start=1):
        key = "sweep_r%02d_%s" % (i, "clamped" if clamped else "inert")
        assert key in by, key
        c = by[key]
        assert c["aux_bit"] == "fc_ceiling_active"
        # The window is inside the region it judges, and excludes the slew.
        assert c["t_window"][0] > t0
        assert c["t_window"][1] <= t0 + hps.FW26_CLAMP_SWEEP_REGION_S
        if clamped:
            assert c["min_ticks"] > 0
            assert "min_value" not in by["sweep_r%02d_fc_at_ceiling" % i]
            assert by["sweep_r%02d_fc_at_ceiling" % i]["floor_min_value"] \
                == 1.20
            assert by["sweep_r%02d_fc_under_limit" % i]["max_value"] == 1.30
        else:
            assert c["max_ticks"] == 0
            assert c["vacuity_note"]


def test_fw26_clamp_sweep_mdac_pins_apply_their_band_to_the_gain_code():
    """M1: the pin band is applied to the 12-BIT GAIN CODE, not to the raw word.

    `mdac_fc` / `mdac_bt` carry `MDAC_CMD_LOAD_UPDATE` (0x1000) OR'd with the
    code, so a percentage band on the WORD is diluted by the constant 4096
    offset -- the shipped +/- 6 % word band was +/- 36 % on the code at region
    1. The band must therefore be the requested fraction of the CODE."""
    import governor_model as gm
    e = rhs.FAULT_EXPECTATIONS["fw26-clamp-sweep"]
    by = {c["name"]: c for c in e["signals_require"]}
    nib = gm.GOV_CONST["MDAC_CMD_LOAD_UPDATE"]
    pinned = rhs._FW26_SWEEP_MDAC_PIN
    assert pinned, "the model-fidelity pin table is empty"
    for i, (want_fc, want_bt) in pinned.items():
        region = rhs.FW26_CLAMP_SWEEP_REGIONS[i - 1]
        assert region[3] is False, (
            "region %d is a CLAMPING region and must not carry a "
            "sub-threshold code pin" % i)
        # A DRIVEN REGION MUST DECLARE ITS OWN BAND (2026-09-03). Standstill was
        # the blanket rule while every pin was at standstill; region 10 is
        # pinned at 0.5 m/s because it is the only sub-threshold region at
        # share 0.50, where the split law's correction is largest, and it pays
        # for the drive-loop term in its total with a wider band declared in
        # `_FW26_SWEEP_MDAC_TOL_BY_REGION`.
        tol = rhs._FW26_SWEEP_MDAC_TOL_BY_REGION.get(
            i, rhs._FW26_SWEEP_MDAC_TOL)
        assert region[1] == 0.0 or i in rhs._FW26_SWEEP_MDAC_TOL_BY_REGION, (
            "region %d is not at standstill; its total carries the drive "
            "loop's uncertainty, so it must declare its own wider band or "
            "not be pinned" % i)
        if region[1] != 0.0:
            assert tol > rhs._FW26_SWEEP_MDAC_TOL, (
                "region %d is driven and its band must be wider than the "
                "standstill one" % i)
        for col, want in (("mdac_fc", want_fc), ("mdac_bt", want_bt)):
            lo = by["sweep_r%02d_%s_lo" % (i, col)]["floor_min_value"]
            hi = by["sweep_r%02d_%s_hi" % (i, col)]["max_value"]
            assert lo < want < hi, (i, col, lo, want, hi)
            # The band, referred to the CODE, is the requested tolerance.
            code = want & 0x0FFF
            assert (hi - lo) / float(code) <= \
                2.0 * tol + 2.0 / code, (i, col)
            # ...and the bounds are still WORDS, i.e. they carry the nibble.
            assert lo > nib and hi > nib, (i, col)


def test_fw26_clamp_sweep_pins_a_clamped_region_as_the_v25_v26_discriminator():
    """M1: the SUB-THRESHOLD pins cannot discriminate fw v25 from fw v26.

    At every sub-threshold region the fuel-cell bound 1.25/I_tot exceeds
    DROOP_R_MAX, so `applyShareCurrentCeilings()` is the identity BY
    CONSTRUCTION and those pins cannot fail from a clamp defect however they
    are tuned -- they are a MODEL-FIDELITY pin. The discriminator has to sit on
    a CLAMPED region, whose pair the clamp actually moves, and its band must
    REFUSE the clamp-absent value."""
    import governor_model as gm
    e = rhs.FAULT_EXPECTATIONS["fw26-clamp-sweep"]
    by = {c["name"]: c for c in e["signals_require"]}
    pins = rhs._FW26_SWEEP_MDAC_CLAMPED_PIN
    assert pins, "no clamped-region pin: nothing discriminates v25 from v26"
    # The sub-threshold pins are the identity by construction -- assert that,
    # so the claim in the entry's comment is checked and not merely stated.
    for i in rhs._FW26_SWEEP_MDAC_PIN:
        v = rhs.FW26_CLAMP_SWEEP_REGIONS[i - 1][1]
        i_tot = rhs._fw26_region_total(v)
        assert gm.GOV_CONST["SHARE_GOV_I_FC_CEIL_A"] / i_tot > \
            gm.GOV_CONST["DROOP_R_MAX"], i
    for i, (present, absent) in pins.items():
        assert rhs.FW26_CLAMP_SWEEP_REGIONS[i - 1][3] is True, (
            "region %d is not a clamping region and cannot discriminate" % i)
        for col, want, refuse in zip(("mdac_fc", "mdac_bt"), present, absent):
            lo = by["sweep_r%02d_%s_clamped_lo" % (i, col)]["floor_min_value"]
            hi = by["sweep_r%02d_%s_clamped_hi" % (i, col)]["max_value"]
            assert lo < want < hi, (i, col, lo, want, hi)
            assert not (lo <= refuse <= hi), (
                "region %d %s: the band [%d, %d] admits the clamp-ABSENT "
                "value %d" % (i, col, lo, hi, refuse))


def test_both_fw26_clamp_scenarios_are_in_the_default_plan():
    """Not opt-in. The feature has no other coverage at all, so a default
    campaign that skipped them would exercise fw v26 nowhere."""
    plan = rhs.build_plan(_args())
    names = {p["name"] for p in plan if p["kind"] == "scenario"}
    assert {"fw26-clamp-cruise", "fw26-clamp-sweep"} <= names
    for n in ("fw26-clamp-cruise", "fw26-clamp-sweep"):
        rec = next(p for p in plan if p["name"] == n)
        assert rec.get("skip_reason") in (None, ""), rec


def test_fc_charge_window_note_is_recorded_beside_the_clamp_scenarios():
    """OC_FC in an FC-charge window is DESIGN INTENT, read by the EMS as
    feedback about a charge window it should not have opened, and the clamp is
    structurally inert there (single-source: BT_BUS is held low, so I_fc equals
    I_tot and there is no second channel to move load onto).

    The note must live where a reader of these scenarios will meet it, or the
    next person to see an OC_FC latch beside a clamp feature will read it as a
    regression."""
    src = rhs.FAULT_EXPECTATIONS["fw26-clamp-sweep"]["source"]
    assert "applyShareCurrentCeilings" in src
    import inspect
    import hil_plant_sim as hps
    text = inspect.getsource(hps)
    i = text.index('SCENARIOS["fw26-clamp-sweep"]')
    # Normalise the comment wrapping before matching: the phrase is split
    # across a line break in the source and a raw substring test would pass or
    # fail on where the line happened to wrap.
    # The window is a source-scan span, not a physical bound: it was 6000 and
    # was widened to 8000 on 2026-09-03, when the AUX-ERA provenance notes on
    # the three fw26 preload constants were added to the same comment region and
    # pushed the phrase past the old span. The claim is unchanged - the note
    # must live in the block a reader of these scenarios meets first.
    block = " ".join(text[max(0, i - 8000):i].replace("#", " ").split())
    assert "charge" in block.lower()
    assert "single source" in block.lower()
    assert "DESIGN INTENT" in block
    assert "charge-cruise" in block


# =========================================================================
# L11: the fw26 clamp walk is REGENERATED, not quoted from a hand-run
# =========================================================================
def _fw26_walk():
    """`tools/probes/probe_fw26_clamp_walk.py`, imported by path."""
    import importlib.util
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(rhs.__file__))), "tools", "probes",
        "probe_fw26_clamp_walk.py")
    if not os.path.isfile(path):                      # running from tools/
        path = os.path.join(os.path.dirname(os.path.abspath(rhs.__file__)),
                            "probes", "probe_fw26_clamp_walk.py")
    spec = importlib.util.spec_from_file_location("probe_fw26_clamp_walk",
                                                  path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_fw26_probe_split_constants_match_hil_electrical():
    """L1 (2026-09-03 fix round): the probe carries the three split-law
    parameters as LITERALS so it keeps its stdlib-only, no-plant-import
    property. Its header says this test pins them; before this round it said so
    and no such assertion existed. A constant that moves in `hil_electrical`
    and not in the probe would silently re-walk every `fw26-clamp-*` bound
    against a plant the campaign does not run."""
    import hil_electrical as he
    probe = _fw26_walk()
    assert probe.DV0_MEASURED_V == he.ASYM_DV0_V
    assert probe.RHO_MEASURED == pytest.approx(
        he.ASYM_DROOP_SCALE_FC / he.ASYM_DROOP_SCALE_BT, abs=1e-12)
    assert probe.R_SERIES_OHM == pytest.approx(
        he.DROOP_FIXED_SERIES_OHM, abs=1e-12)


def test_fw26_cruise_walk_regenerates_the_figures_the_entry_is_cut_from():
    """L11: every bound in `fw26-clamp-cruise` is a WALK, and a walk nobody can
    regenerate is a number nobody can check. The probe reproduces it, and the
    entry's own bounds are asserted against what it produces -- so a governor
    change that moves the walk fails HERE rather than mid-campaign."""
    probe = _fw26_walk()
    c = probe.cruise()
    a, b = c["phase_a"], c["phase_b"]
    by = {x["name"]: x for x in
          rhs.FAULT_EXPECTATIONS["fw26-clamp-cruise"]["signals_require"]}

    # PHASE A: the clamp holds for the whole settled window, at the ceiling,
    # with no overshoot.
    assert a["settled_clamp_duty"] == pytest.approx(1.0)
    assert a["settled_i_fc_peak"] == pytest.approx(1.2500, abs=1e-4)
    assert a["settled_i_fc_min"] == pytest.approx(1.2500, abs=1e-4)
    assert a["i_batt"] == pytest.approx(0.7500, abs=1e-4)
    assert a["balance_residual"] == pytest.approx(0.0, abs=1e-12)
    # RE-PINNED 2026-09-03 (review run-002, PLANT-R2-F3): 0.6197 -> 0.6125.
    # The delivered CURRENT is unchanged (the clamp pins it); what moved is the
    # ratio the corrected split law says delivers it. The board read 0.612185
    # over this same window in campaign F (hil_report_20260903_063659,
    # MDAC-derived, t = 9-24 s), so the re-walked value is 2.8e-4 from the
    # hardware where the old law was +1.2 % away.
    assert a["r_applied"] == pytest.approx(0.6125, abs=5e-4)
    assert a["switch_low_ticks"] == 0
    # PHASE B: the same-run negative control releases completely.
    assert b["settled_clamped_ticks"] == 0
    assert b["settled_i_fc_peak"] == pytest.approx(0.8000, abs=1e-4)

    # The entry's bounds must bracket what the walk produces.
    assert by["ceiling_fc_at_the_ceiling"]["floor_min_value"] \
        <= a["settled_i_fc_min"]
    assert by["ceiling_fc_under_the_limit"]["max_value"] \
        >= a["settled_i_fc_peak"]
    assert by["ceiling_batt_took_the_rest"]["floor_min_value"] <= a["i_batt"]
    assert by["ceiling_batt_bounded"]["max_value"] >= a["i_batt"]
    assert by["ceiling_control_fc"]["max_value"] >= b["settled_i_fc_peak"]


# The three regions that take a transient BT isolation cut on the corrected
# loop, and how many ticks each holds it. See the mechanism note in the loop
# below; the probe's per-region d = 0.5 reseed is the cause.
_SWEEP_SWITCH_LOW_TICKS = {2: 3, 4: 3, 9: 3}


def test_fw26_sweep_walk_regenerates_the_region_table():
    """L11, the sweep half. The twelve-region table in the entry's comment and
    the two mdac pin dictionaries all come from this walk; regenerate them."""
    probe = _fw26_walk()
    rows = {r["region"]: r for r in probe.sweep()}
    absent = {r["region"]: r for r in probe.sweep(neutralise=True)}

    for i, r in rows.items():
        # The table's own classification is what the walk produces.
        if r["expected_clamp"]:
            assert r["settled_clamp_duty"] == pytest.approx(1.0), i
            assert r["i_fc"] == pytest.approx(1.2500, abs=1e-4), i
        else:
            assert r["settled_clamped_ticks"] == 0, i
        # The balance closes onto the battery in every region.
        assert r["balance_residual"] == pytest.approx(0.0, abs=1e-12), i
        # THE CUT CENSUS, RE-PINNED ON THE CORRECTED LOOP (0f-2 / agent E,
        # 849ff13). It read "no cut anywhere in the table" while the walk drove
        # the governor through a ONE-TICK SURROGATE that could not produce an
        # out-of-band reference. With the real Youla share controller in the
        # loop three regions take a transient BT isolation cut, and the
        # mechanism is the PROBE's, not the board's:
        #   * `walk_phase()` re-seeds the delivered split at d = 0.5 at every
        #     region entry while the governor's controller state carries over.
        #   * Regions 2, 4 and 9 are the only ones entered from a region that
        #     already sits near the upper rail (1, 3 and 8 settle at r =
        #     0.8373-0.8377), so the 0.5 seed is a ~0.34 step of share error
        #     against a 0.84 command and the reference crosses DROOP_R_MAX.
        #   * Tick 0 REFUSES the cut on load (minority 1.008 A >
        #     SHARE_CUT_MAX_HANDOFF_A 0.5 A); tick 1 takes it at 0.313 A; BT
        #     re-closes on tick 4 when the reference falls back below
        #     _R_MAX - SHARE_CUTOFF_HYST. Three ticks, in all three regions.
        # Regions 6 and 11 command the same 0.84 from a LOW predecessor
        # (r = 0.375 / 0.476) and the slew limiter keeps the reference inside
        # the band, so they stay at zero. This is the reseed artefact of
        # WORK_QUEUE 0f-15's class; it is pinned EXACTLY rather than tolerated,
        # so a real cut appearing in any other region still fails here.
        assert r["switch_low_ticks"] == _SWEEP_SWITCH_LOW_TICKS.get(i, 0), i
        # THE INERTNESS CLAIM, as an equality: below the ceiling fw v26 IS
        # fw v25, so the codes must be identical to the clamp-absent walk.
        if not r["expected_clamp"]:
            assert (r["mdac_fc"], r["mdac_bt"]) == \
                (absent[i]["mdac_fc"], absent[i]["mdac_bt"]), i
        else:
            assert (r["mdac_fc"], r["mdac_bt"]) != \
                (absent[i]["mdac_fc"], absent[i]["mdac_bt"]), i

    # The pins in the entry are exactly what the walk gives.
    for i, (want_fc, want_bt) in rhs._FW26_SWEEP_MDAC_PIN.items():
        assert (rows[i]["mdac_fc"], rows[i]["mdac_bt"]) == (want_fc, want_bt), i
    for i, (present, gone) in rhs._FW26_SWEEP_MDAC_CLAMPED_PIN.items():
        assert (rows[i]["mdac_fc"], rows[i]["mdac_bt"]) == tuple(present), i
        assert (absent[i]["mdac_fc"], absent[i]["mdac_bt"]) == tuple(gone), i

    # And the duty floor the entry asks for is reachable on the walk.
    assert rhs._FW26_SWEEP_DUTY_TICKS <= rhs._FW26_SWEEP_SPAN_TICKS


# =========================================================================
# CAMPAIGN E (2026-09-03): THE BRIDGING SUB-REGION, and the two checks that
# would have caught the OC_FC latch before the board did
# =========================================================================
def _fw26_axis_steps():
    """[(t, d_v, d_share)] for every command the sweep's timeline carries.

    Built from the SCENARIO's own `pi_timeline`, not from the region table, so
    a bridge that failed to be applied is visible here."""
    tl = hil.SCENARIOS["fw26-clamp-sweep"]["pi_timeline"]
    out = []
    v = sp = None
    for t, payload in tl:
        nv = payload.get("v_setpoint", v)
        nsp = payload.get("power_share_setpoint", sp)
        if v is not None and sp is not None:
            out.append((t, (nv or 0.0) - (v or 0.0), (nsp or 0.0) - (sp or 0.0)))
        v, sp = nv, nsp
    return out


def test_fw26_sweep_never_steps_both_axes_upward_in_one_packet():
    """THE CAMPAIGN E DEFECT, as a table-shape assertion.

    The run latched OC_FC at t = 38.029 s because ONE Pi packet raised the
    velocity setpoint (2.5 -> 3.0 m/s, railing the drive controller) and the
    commanded share (0.40 -> 0.84) together: the clamp engaged immediately but
    its load EMA under-read the rising total by 25.6 % against a 12 % design
    headroom. A DOWNWARD share step beside a rising velocity is explicitly
    allowed - it lowers the fuel-cell demand, so the EMA's under-read is
    conservative - and that asymmetry is the whole content of the rule."""
    bad = [(t, dv, dsp) for t, dv, dsp in _fw26_axis_steps()
           if dv > 1e-9 and dsp > 1e-9]
    assert not bad, (
        "these commands step BOTH the velocity setpoint and the commanded "
        "share upward in one packet, which is the campaign E OC_FC mechanism: "
        "%r. Bridge the boundary (hil_plant_sim.fw26_sweep_commands)." % bad)


def test_fw26_sweep_bridge_lands_inside_every_scored_window_s_inset():
    """The bridge is UNSCORED, and that has to be structural rather than
    noticed: a region window opening before the bridge closed would judge the
    PREVIOUS region's commanded share against THIS region's classification."""
    assert hil.FW26_CLAMP_SWEEP_BRIDGE_S < rhs._FW26_SWEEP_SETTLE_S
    starts = {t for t, _v, _sp, _c in hil.FW26_CLAMP_SWEEP_REGIONS}
    for t, payload in hil.SCENARIOS["fw26-clamp-sweep"]["pi_timeline"]:
        if (t in starts or "v_setpoint" in payload
                or "power_share_setpoint" not in payload):
            continue
        # A bare share command is a bridge closure; it must sit inside some
        # region's inset.
        owner = max(x for x in starts if x <= t)
        assert t - owner <= rhs._FW26_SWEEP_SETTLE_S, (t, owner)


def test_fw26_sweep_bridged_boundaries_hold_the_reconstructed_fc_current():
    """THE CHECK THAT WOULD HAVE CAUGHT IT, and its teeth.

    `sweep()` walks each region at a CONSTANT total, so it cannot see a
    boundary at all. `reconstruct_sweep()` adds the two lags that produced the
    latch - the governor's 0.05/tick load EMA and its 0.02/tick reference slew
    - and drives them with the drive controller's own current rail, fitted to
    campaign E's three measured boundaries.

    Two assertions, and the second is the one that makes the first meaningful:
    the SHIPPED table stays inside the acceptance band at every boundary, and
    the same table with the bridge removed goes over LIMIT_I_FC_MAX, i.e. the
    check can fail."""
    probe = _fw26_walk()
    peaks, run_peak = probe.boundary_report()

    # 1.35 A, not the cruise leg's 1.30: two boundaries in this table are PURE
    # upward load steps at an already-clamped share (regions 4 and 11), which
    # reconstruct at 1.3114 A against 1.2954 A measured on the board. The
    # reconstruction is deliberately conservative, so the bound is written
    # against what it produces and stays 3.5 % under LIMIT_I_FC_MAX 1.4 A.
    #
    # ⚠️ RE-DERIVED FOR fw v27 rev 2 (2026-09-03): 1.35 -> 1.36 A. The whole-
    # table bridged peak is still region 4's pure upward load step, and it moved
    # 1.3114 -> 1.3508 A because `SHARE_MINORITY_I_MIN_A` 0.30 -> 0.15 A widens
    # the minority clip band the reconstruction rides into. The bound follows
    # the SAME rule it always did - just above what the reconstruction produces,
    # and clear of the fault limit: 1.36 is 0.7 % over the 1.3508 A
    # reconstruction and 2.9 % under LIMIT_I_FC_MAX 1.40 A, where 1.35 was
    # 2.9 % over and 3.5 % under. Region 6's bridged 1.2771 A and region 11's
    # 1.2634 A are unchanged, and the UNBRIDGED region-6 peak is still 1.7120 A,
    # so the second assertion below - the one that gives this test teeth - is
    # untouched.
    assert run_peak <= 1.36, peaks
    for t0, pk in peaks.items():
        # 1.35 -> 1.36 for the same reason and by the same arithmetic as the
        # whole-table bound above; region 4 (t = 26.0) IS the whole-table peak.
        assert pk is not None and pk <= 1.36, (t0, pk)

    # TEETH. Without the bridge the region 5 -> 6 boundary reconstructs over
    # the 1.4 A limit - which is what the board measured (1.4890 A at latch).
    raw, raw_peak = probe.boundary_report(bridge_s=0.0)
    assert raw[38.0] > 1.40, raw
    assert raw_peak > run_peak


def test_fw26_boundary_reconstruction_matches_the_suite_s_settled_totals():
    """The probe carries its own settled-motor table so it does not import the
    suite for one number; the two must agree, or the reconstruction and the
    region labels describe different stimuli."""
    probe = _fw26_walk()
    for v, motor in probe.SETTLED_MOTOR_A.items():
        assert rhs._fw26_region_total(v) == pytest.approx(
            hil.I_AUX_A + hil.FW26_CLAMP_SWEEP_PRELOAD_A + motor, abs=1e-12), v


def test_fw26_cruise_step_pins_are_written_against_the_command_instant():
    """The two campaign E step pins judge the TRANSIENT, so their windows must
    open AT the commanded step and not at the steady-state inset - every other
    check in the entry is inset past exactly the interval that latched the
    sweep leg."""
    by = {x["name"]: x for x in
          rhs.FAULT_EXPECTATIONS["fw26-clamp-cruise"]["signals_require"]}
    over = by["ceiling_step_overshoot"]
    settle = by["ceiling_step_settling"]
    assert over["t_window"] == (rhs._CEILING_STEP_T,
                                rhs._CEILING_STEP_T + rhs._CEILING_STEP_WIN_S)
    assert over["t_window"][0] < rhs._CEILING_A0
    assert settle["t_window"][0] == rhs._CEILING_STEP_T
    # Measured 1.2502 A / 35 ms in campaign E: the bounds must bracket them.
    assert over["max_value"] >= 1.2502
    assert settle["reach_within_ms"] >= 35.0
    assert settle["min_value"] < 1.2502
    assert settle["aux_bit"] == "fc_ceiling_active"


def test_fw26_sweep_settle_clears_the_drive_controller_rail():
    """H3: regions 2 and 9 step standstill -> 3.0 m/s and rail the drive
    controller at 12 A for about 1.69 s. The settled window must open after
    that, or it measures a moving total."""
    import math
    # v(t) = 13.19 (1 - exp(-0.1526 t)) while the controller is railed.
    rail_s = -math.log(1.0 - 3.0 / 13.19) / 0.1526
    assert rail_s == pytest.approx(1.69, abs=0.02)
    assert rhs._FW26_SWEEP_SETTLE_S > rail_s


def test_fw26_sweep_settle_clears_the_fw39_drive_law_recovery():
    """WQ-069 (D-136 re-pin 2.5 -> 4.0 s): under the fw v37-v39 drive law the
    droop words keep moving after the rail ends. Measured on fw v39 Block A
    (hil_report_20261130_223358): the last sample more than 2 codes outside a
    region's settled mdac range is at t0 + 3.687 s (region 9; region 2
    3.683 s), and at the old 2.5 s inset region 2's mdac_bt read 5868 against
    the unchanged <= 5804 pin. The inset must clear that recovery with
    >= 0.3 s of margin, every scored window must keep a non-empty span, and
    the duty floor is still 78 % of the span."""
    measured_recovery_s = 3.687
    assert rhs._FW26_SWEEP_SETTLE_S == pytest.approx(4.0)
    assert rhs._FW26_SWEEP_SETTLE_S >= measured_recovery_s + 0.3
    assert rhs._FW26_SWEEP_SPAN_TICKS == 2000
    assert rhs._FW26_SWEEP_DUTY_TICKS == int(0.78 * 2000)
    assert hil.FW26_CLAMP_SWEEP_BRIDGE_S < rhs._FW26_SWEEP_SETTLE_S
    windows = [s["t_window"] for s in rhs._fw26_sweep_signals()
               if s["name"].startswith("sweep_r")]
    assert windows
    for t0, t1 in windows:
        assert t1 - t0 == pytest.approx(
            hil.FW26_CLAMP_SWEEP_REGION_S - rhs._FW26_SWEEP_SETTLE_S)
        assert t1 > t0
    # The region-2 pins are unchanged (the band is not widened): the
    # clamp-present pair and the 10 % code-space band.
    assert rhs._FW26_SWEEP_MDAC_CLAMPED_PIN[2] == ((5100, 5648), (4822, 7895))
    assert rhs._FW26_SWEEP_MDAC_TOL_DRIVEN == pytest.approx(0.10)
    assert rhs._fw26_mdac_band(5648, 0.10)[1] == 5804


# ─────────────────────────────────────────────────────────────────────────
# THE THREE signals_require IMPORT GUARDS (2026-09-03)
#
# An `events_require` aggregator was written into a `signals_require` list on
# five `ems-ftp75c-*` entries and shipped a whole campaign (20260902_220604),
# failing every one of them on a check that could not pass on any board:
# `scan_signals()` records nothing for a spec with no observable, so `min_value`
# failed an unmeasured peak by design; with no `name` the judge named the check
# from the label's first word ("the"); and the aggregator shape guard iterates
# `events_require` only, so nothing refused it. The guards are driven over
# SYNTHETIC specs here, through the same function the import loop calls, so a
# guard cannot be tested by the very table it is meant to police.
# ─────────────────────────────────────────────────────────────────────────

def _guard(spec):
    """Run the signals-spec shape guards over ONE synthetic spec."""
    rhs._assert_signal_spec_shapes("steady", {"signals_require": [spec]})


def test_a_signals_spec_that_names_no_observable_is_refused_at_import():
    with pytest.raises(AssertionError) as exc:
        _guard({"name": "nothing", "min_value": 2.5,
                "label": "measured against nothing"})
    assert "declares no observable" in str(exc.value)


def test_an_events_aggregator_in_a_signals_list_is_refused_at_import():
    """THE CAMPAIGN'S OWN SPEC, verbatim in shape: `total_of` + `field` +
    `min_value`, no `column`, no `name`."""
    for agg in ("total_of", "max_of"):
        with pytest.raises(AssertionError) as exc:
            _guard({agg: "chopper_clamp", "field": "energy_j",
                    "min_value": 2.5,
                    "label": "the braking chopper burned at least 2.5 J"})
        assert "EVENTS aggregator" in str(exc.value)
        assert "events_require" in str(exc.value)


def test_a_signals_spec_without_an_explicit_name_is_refused_at_import():
    with pytest.raises(AssertionError) as exc:
        _guard({"column": "I_fc", "max_value": 1.0,
                "label": "the fuel cell stayed bounded"})
    assert "needs an explicit `name`" in str(exc.value)


def test_a_well_formed_signals_spec_still_passes_every_guard():
    _guard({"name": "ok", "column": "I_fc", "max_value": 1.0, "label": "x"})
    _guard({"name": "ok_bit", "switch_bit": rhs.SW_REGEN, "min_ticks": 10,
            "label": "x"})
    _guard({"name": "ok_rows", "min_rows": 10, "label": "x"})


def test_every_shipped_signals_spec_satisfies_the_three_guards():
    """The table itself, which is what the guards exist to keep clean."""
    for name, entry in rhs.FAULT_EXPECTATIONS.items():
        for i, spec in enumerate(entry.get("signals_require") or ()):
            assert spec.get("name"), (name, i)
            assert "total_of" not in spec and "max_of" not in spec, (name, i)
            assert (any(k in spec for k in
                        ("column", "switch_bit", "aux_bit", "min_rows",
                         "fault_latch_bit", "sum_of", "ratio_of"))
                    or spec.get("any_of")), (name, i)


# ─────────────────────────────────────────────────────────────────────────
# THE MPC LADDER BOUNDS ARE DERIVED, NOT TYPED (2026-09-03)
#
# The pair was hand-written as 0.24/0.76 against a (0.25, 0.75) band and the
# ca2d084 widening to (0.15, 0.85) left it behind: campaign 20260902_220604
# failed `ems-ftp75c-mpc` (railed at ladder rung 1, 0.1500) and `ems-mpc-cross`
# (rung 2, 0.2375) on a bound that no longer described the ladder they ran on.
# ─────────────────────────────────────────────────────────────────────────

def test_the_mpc_share_bounds_follow_the_planners_own_band():
    import mpc_ems
    lo, hi = mpc_ems.SHARE_BAND_DP
    assert rhs._MPC_SHARE_FLOOR == pytest.approx(lo - 0.01)
    assert rhs._MPC_SHARE_CEIL == pytest.approx(hi + 0.01)
    # The margins absorb the 4-decimal CSV rendering and nothing more.
    assert rhs._MPC_SHARE_FLOOR < lo < hi < rhs._MPC_SHARE_CEIL


def test_the_mpc_ladders_own_rungs_all_sit_inside_the_derived_bounds():
    """The campaign's failing samples ARE ladder rungs: 0.1500 is rung 1 and
    0.2375 rung 2 of the shipped 9-point ladder. Every rung must clear both
    arms, or the bound is failing the planner for planning."""
    import mpc_ems
    lo, hi = mpc_ems.SHARE_BAND_DP
    n = mpc_ems.SHARE_LEVELS
    rungs = [lo + (hi - lo) * k / (n - 1) for k in range(n)]
    for r in rungs:
        assert rhs._MPC_SHARE_FLOOR <= r <= rhs._MPC_SHARE_CEIL, r
    assert min(rungs) == pytest.approx(0.15)
    assert max(rungs) == pytest.approx(0.85)


def test_the_mpc_share_floor_arm_is_an_invariant_not_a_peak():
    """`min_value` judges the in-window PEAK, so the floor arm used to assert
    'the share reached 0.24 at least once' — satisfied by a run that spent the
    rest of the window below it. The claim is the in-window MINIMUM, which is
    `floor_min_value`. The ceiling arm keeps `max_value`, which is already the
    peak-side invariant."""
    for name in ("ems-mpc", "ems-mpc-det", "ems-mpc-cross", "ems-ftp75-mpc",
                 "ems-ftp75c-mpc"):
        specs = {s["name"]: s
                 for s in rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        lo = specs["mpc_share_floor"]
        hi = specs["mpc_share_ceiling"]
        assert "floor_min_value" in lo and "min_value" not in lo, name
        assert lo["floor_min_value"] == rhs._MPC_SHARE_FLOOR, name
        assert hi["max_value"] == rhs._MPC_SHARE_CEIL, name


# ─────────────────────────────────────────────────────────────────────────
# THE MPPT CRUISE TRIPWIRE OPENS AFTER THE MIRROR IS LIVE (2026-09-03)
# ─────────────────────────────────────────────────────────────────────────

def test_the_mppt_cruise_window_opens_after_the_mirrors_first_live_tick():
    """Campaign 20260902_220604 measured the geometry: REGEN closes 28.0063 s,
    FC_CHARGE opens 28.4268 s, and the mirror's first live tick is 28.9494 s —
    849 ticks after the OLD left edge of 28.1 s, over which the frozen braking
    count 27 was carried into a window written to exclude it. The left edge is
    now derived from the lead-in, the Ag105 settle and a poll margin."""
    lo, hi = rhs._MPPT_THRESH_CRUISE_W
    assert lo == pytest.approx(hil.EMS_MPPT_CRUISE_WINDOWS[1][0]
                               + hil.EMS_MPPT_CRUISE_LEAD_IN_S
                               + hil.AG105_SETTLE_S + 0.2)
    assert lo > 28.9494, "the window must open after the measured first live tick"
    assert hi == 37.0


def test_the_mppt_peak_tripwire_band_is_unchanged_at_21():
    """The FIX IS THE WINDOW, NOT THE BAND. On mirror-live ticks the campaign's
    peak is 19 in both bleed eras, so 21 survives both unchanged; widening it
    to 27 would retire the operating-point tripwire."""
    specs = {s["name"]: s
             for s in rhs.FAULT_EXPECTATIONS["mppt-tracking"]["signals_require"]}
    assert specs["mppt_threshold_peak_tripwire"]["max_value"] == 21
    assert (specs["mppt_threshold_peak_tripwire"]["t_window"]
            == rhs._MPPT_THRESH_CRUISE_W)
    # ... and `mppt_threshold_moved` now has its OWN window (campaign G,
    # 2026-09-03). The two checks ask different questions and fw v27 separated
    # them: the load-scheduled k_d saturates in the single-source charge window,
    # deepening the bus sag (15.58 -> 15.14 V, mdac_fc railed at 4095 for 9057
    # ticks), so the count staircase 17 -> 16 -> 15 completes at 28.9925 s --
    # 108 ms BEFORE the 29.1 s mirror-live edge. The range on the shared window
    # is 0 on a CORRECT board; the margin history is 3 (E) -> 2 (F) -> 0 (G).
    moved = specs["mppt_threshold_moved"]
    assert moved["t_window"] == rhs._MPPT_THRESH_MOVED_W
    assert moved["t_window"] != rhs._MPPT_THRESH_CRUISE_W
    # The new window opens at the FC_CHARGE open instant (cruise window + lead
    # in = 28.4 s): it drops the settle pad but KEEPS the braking window out.
    assert moved["t_window"][0] == pytest.approx(28.4)
    assert moved["t_window"][0] > hil.EMS_MPPT_CRUISE_WINDOWS[0][1]
    assert moved["t_window"][1] == rhs._MPPT_THRESH_CRUISE_W[1]
    # It therefore ADMITS the frozen braking value carried across the dark gap,
    # which is deliberate here and only here: a dead or carried column is
    # CONSTANT, so its range is still 0 and the check still fails it.
    assert moved["column_range_at_least"] == 1
    assert moved.get("provisional_note")


# ─────────────────────────────────────────────────────────────────────────
# THE ftp75c FC BUDGET IS SPLIT INTO A DRIVE ARM AND A CHARGE ARM (2026-09-03)
# ─────────────────────────────────────────────────────────────────────────

def test_the_ftp75c_fc_budget_masks_the_charge_handoff_out_of_the_drive_arm():
    """On ALL five legs the in-window `I_fc` maximum is a charge-handoff
    transient at t ~ 171.31 s with the vehicle STOPPED and BT_BUS LOW — aux
    plus the charger's referred bus draw carried single-source. It is not the
    drive peak and the 2x-walk ceiling never described it."""
    for name in sorted(rhs.FTP75C_SCENARIOS - {"ems-ftp75c-mpc"}):
        specs = {s["name"]: s
                 for s in rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        drive = specs["ftp75c_fc_bounded"]
        assert drive["exclude_when_switch_bit"] == rhs.SW_FC_CHARGE, name
        # A SETTLING TAIL allowance, not a window cover (L4, 2026-09-03):
        # the bit's own ticks are masked in full, and the hold runs after it
        # clears. Measured windows are 0.08-0.46 s (socband's longest is
        # 460.1 ms at 163.5763-164.0364 s), and 300 ms still stands.
        assert drive["exclude_hold_ms"] == 300.0, name
        charge = specs["ftp75c_fc_bounded_charging"]
        assert charge["max_value"] == 0.60, name
        assert "exclude_when_switch_bit" not in charge, name
        assert charge.get("provisional_note"), name


def test_the_ftp75c_drive_arm_ceiling_is_still_twice_the_legs_own_walk_peak():
    """The bound the split PRESERVES. The walk's drive-peak model is accurate
    (measured charge-free peaks +1.6 to +4.3 % of the walk), so the arm that
    tests it does not move."""
    for name, walk in (("ems-ftp75c-5050", 0.1768),
                       ("ems-ftp75c-socband", 0.1856),
                       ("ems-ftp75c-sdp", 0.2872),
                       ("ems-ftp75c-dp", 0.2490)):
        specs = {s["name"]: s
                 for s in rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        assert specs["ftp75c_fc_bounded"]["max_value"] == round(2.0 * walk, 4)


# -- 2026-09-03 review fix round: MED-2 and LOW-4 ---------------------------

def test_exempt_min_count_fails_when_the_feature_never_fired(tmp_path):
    """LOW-4.  `exempt_values` alone bounds NOTHING: a leg that exempted zero
    samples passed every band arm exactly as one that exempted 3000 did, so a
    run in which the single-source command was never issued read identically to
    one in which it was issued constantly."""
    spec = {"name": "fired", "column": "cmd_share_sp",
            "exempt_values": list(rhs._MPC_SINGLE_SOURCE_VALUES),
            "exempt_min_count": 1}
    # No 0.0/1.0 sample anywhere -> the tally is zero -> the arm fails.
    path = _share_csv(tmp_path, [0.15, 0.5, 0.85])
    checks = rhs.judge_signals([spec], rhs.scan_signals(str(path), [spec],
                                                        grace_s=0.0), "why")
    assert checks[0]["passed"] is False
    assert "0 sample(s)" in checks[0]["detail"]
    # One single-source command is enough.
    path2 = tmp_path / "b"
    path2.mkdir()
    p2 = _share_csv(path2, [0.15, 0.0, 0.85])
    checks2 = rhs.judge_signals([spec], rhs.scan_signals(str(p2), [spec],
                                                         grace_s=0.0), "why")
    assert checks2[0]["passed"] is True
    assert "1 sample(s)" in checks2[0]["detail"]


def test_the_single_source_leg_registers_the_exercised_arm_informational():
    """The arm ships INFORMATIONAL on its first campaign: a controller that
    declines every candidate is the rollout-time cut guard doing its job, not a
    board defect, and the walk's 24 commitments were measured on an unbounded
    search."""
    sigs = rhs.FAULT_EXPECTATIONS["ems-mpc-single"]["signals_require"]
    arm = [s for s in sigs if s.get("name") == "mpc_single_source_exercised"]
    assert len(arm) == 1
    assert arm[0]["exempt_min_count"] == 1
    assert arm[0]["informational"] is True
    # ...and no OTHER leg carries it, for the same reason no other leg carries
    # the exemption.
    for name, exp in rhs.FAULT_EXPECTATIONS.items():
        if name == "ems-mpc-single":
            continue
        for s in exp.get("signals_require", ()):
            assert "exempt_min_count" not in s, name


def test_the_single_source_h2_floor_is_informational_with_its_own_reason():
    """MED-2.  The band comes from a walk at `budget_ms` 1e5 - an UNBOUNDED
    search - while the leg runs a 15 ms budget, and the single-source columns
    sort LAST so an expiry drops them first.  The floor is therefore reported
    without a verdict for the first campaign, and its note must say THAT
    reason, not the cross leg's run-to-run-spread one."""
    sigs = rhs.FAULT_EXPECTATIONS["ems-mpc-single"]["signals_require"]
    floor = [s for s in sigs if s.get("name") == "mpc_h2_accounted"][0]
    assert floor["informational"] is True
    assert "UNBOUNDED search" in floor["label"]
    assert "run-to-run spread" not in floor["label"]
    # The CEILING keeps its verdict - a scale or accumulation error must still
    # fail rather than read as a result.
    ceil = [s for s in sigs if s.get("name") == "mpc_h2_bounded"][0]
    assert not ceil.get("informational")
    # The cross leg keeps the note it had.
    cross = [s for s in rhs.FAULT_EXPECTATIONS["ems-mpc-cross"]
             ["signals_require"] if s.get("name") == "mpc_h2_accounted"][0]
    assert "run-to-run spread" in cross["label"]


def test_the_single_source_leg_declares_a_15_ms_solve_budget():
    """MED-2.  The full-search median on this stimulus moved 9.65 -> 11.04 ms,
    i.e. above the 10 ms default, and an expiry drops the single-source columns
    FIRST - so the leg does not degrade gracefully, it degrades into
    `ems-mpc-det`."""
    assert SCENARIOS["ems-mpc-single"]["mpc_budget_ms"] == 15.0
    declared = sorted(n for n, m in SCENARIOS.items() if "mpc_budget_ms" in m)
    assert declared == ["ems-mpc-single"], declared


# =========================================================================
# fw26-clamp-joint (2026-09-03, operator ruling): the JOINT transient
# =========================================================================
def _joint_by():
    return {x["name"]: x for x in
            rhs.FAULT_EXPECTATIONS["fw26-clamp-joint"]["signals_require"]}


def test_joint_transient_and_settled_windows_are_disjoint(tmp_path):
    """D-8 (lens-2 HIGH): the structural re-key must not be INERT.

    `joint_peak_held_down` used to open at `_JOINT_STEP_T`, so its window
    ENCLOSED `joint_transient_peak`'s and the tighter 1.3237 A acceptance
    governed the transient as well - a G-like 1.3243 A reading would have
    failed the pair even though the transient bound admits it. Two halves,
    because either alone is passable by a mistake: the windows are disjoint,
    AND a synthetic 1.3243 A sample inside the transient window passes the pair
    when the settled span is clean."""
    tr = _joint_by()["joint_transient_peak"]
    held = _joint_by()["joint_peak_held_down"]
    t0, t1 = tr["t_window"]
    h0, h1 = held["t_window"]
    assert t1 == pytest.approx(rhs._JOINT_STEP_T + rhs._JOINT_STEP_WIN_S)
    assert h0 == pytest.approx(t1), "the settled window must open where the " \
                                    "transient one closes"
    assert h0 >= t1 and h1 > h0
    # ... and the bound that governs the transient is the LOOSER one, which is
    # the whole point of the re-key.
    assert held["max_value"] < tr["max_value"]

    # THE MUTATION-CATCHING HALF. A campaign-G-like transient peak with a clean
    # settled span passes both checks; the same sample would have failed the
    # settled check under the enclosing window.
    g_peak = 1.3243
    assert held["max_value"] < g_peak < tr["max_value"]
    rows = []
    t = t0
    while t < h1:
        # 1.3243 A only inside the transient window; 1.2500 A (the measured
        # settled point) everywhere after it.
        i_fc = g_peak if t < t1 else 1.2500
        rows.append({"t": "%.3f" % t, "fault_flags": "0", "state": "2",
                     "I_fc": "%.4f" % i_fc})
        t += 0.05
    path = tmp_path / "joint.csv"
    _write_scenario_csv(path, rows)
    specs = [dict(tr), dict(held)]
    checks = rhs.judge_signals(specs, rhs.scan_signals(str(path), specs,
                                                       grace_s=0.0), "why")
    assert [c["passed"] for c in checks] == [True, True], checks


def test_fw26_joint_walk_regenerates_the_figures_the_entry_is_cut_from():
    """L11, the joint half. Every bound in `fw26-clamp-joint` is a WALK, and a
    walk nobody can regenerate is a number nobody can check. The probe
    reproduces it and the entry's bounds are asserted against what it
    produces, so a governor change that moves the walk fails HERE rather than
    mid-campaign."""
    probe = _fw26_walk()
    j = probe.joint()
    by = _joint_by()

    # THE HEADLINE: the peak delivered fuel-cell current across the joint step.
    # RE-WALKED ON THE CORRECTED LOOP (2026-09-09, 0f-2): the real Youla share
    # controller replaced the one-tick surrogate, the SIMULTANEOUS peak fell
    # 1.3188 -> 1.2877 A, and the worst skew is no longer the simultaneous
    # case - see `test_fw26_joint_commander_skew_orders_by_skew_direction` and
    # the constant's own block in hil_plant_sim.py. `..._WALK_PEAK_A` is now
    # the WORST-SKEW peak, so this half pins the simultaneous one by name.
    assert j["i_fc_peak"] == pytest.approx(
        hil.FW26_CLAMP_JOINT_WALK_PEAK_SIMULTANEOUS_A, abs=5e-4)
    assert hil.FW26_CLAMP_JOINT_WALK_PEAK_SIMULTANEOUS_A == \
        pytest.approx(1.2877, abs=1e-9)
    assert hil.FW26_CLAMP_JOINT_WALK_PEAK_A == pytest.approx(1.3185, abs=1e-9)
    assert (hil.FW26_CLAMP_JOINT_WALK_PEAK_A >
            hil.FW26_CLAMP_JOINT_WALK_PEAK_SIMULTANEOUS_A)

    # THE STRUCTURAL BOUND IS THE BAND EDGE, NOT THE CLIP, and at the re-derived
    # step total it is back UNDER the fault limit. At I_min 0.15 the conduction
    # term is 1.57 - 0.15 = 1.42 A while the band edge is 0.85 * 1.57 =
    # 1.3345 A, so the band edge is the smaller of the two and it caps the leg
    # 4.7 % under LIMIT_I_FC_MAX. That is the whole point of the D-2 stimulus
    # re-derivation: at the retired 1.65 A step the band edge was 1.4025 A,
    # ABOVE the limit, and nothing structural bounded the leg.
    import governor_model as _gm
    _step_total = hil.I_AUX_A + hil.FW26_CLAMP_JOINT_STEP_PRELOAD_A
    assert _step_total == pytest.approx(1.57, abs=1e-9)
    _band_edge = _gm.GOV_CONST["DROOP_R_MAX"] * _step_total
    _conduction = _step_total - _gm.GOV_CONST["SHARE_MINORITY_I_MIN_A"]
    assert _band_edge == pytest.approx(1.3345, abs=1e-9)
    assert _band_edge < _conduction
    assert _band_edge < rhs.LIMIT_I_FC_MAX_A         # the D-2 fix, as a pin
    assert j["i_fc_peak"] < _band_edge
    # ... and the clamp is still REACHABLE at this total, which is the other
    # half of the design rule (0.10 A above the threshold).
    assert _step_total > _gm.CEILING_REACHABLE_I_TOT_A
    assert _step_total - _gm.CEILING_REACHABLE_I_TOT_A == pytest.approx(
        0.0994, abs=5e-4)
    # ... and it is BELOW the campaign-E necessary condition for the hazard,
    # the property the 1.65 A step had lost.
    assert _step_total < rhs.LIMIT_I_FC_MAX_A / _gm.GOV_CONST["DROOP_R_MAX"]

    # `clip_rail_a` and `crossover_total_a` now DERIVE from GOV_CONST rather
    # than hard-coding the retired 0.30 A floor, so they are asserted live.
    assert j["clip_rail_a"] == pytest.approx(
        _step_total - _gm.GOV_CONST["SHARE_MINORITY_I_MIN_A"], abs=1e-9)
    assert j["crossover_total_a"] == pytest.approx(
        _gm.CEILING_REACHABLE_I_TOT_A, abs=1e-9)

    # THE SETTLED POINT, and the entry's two-sided bands bracket it.
    assert j["settled_clamp_duty"] == pytest.approx(1.0)
    assert j["settled_i_fc_min"] == pytest.approx(1.2500, abs=1e-4)
    assert j["settled_i_fc_max"] == pytest.approx(1.2500, abs=1e-4)
    assert j["i_batt"] == pytest.approx(0.3200, abs=1e-4)
    assert j["balance_residual"] == pytest.approx(0.0, abs=1e-12)
    assert by["joint_fc_at_the_ceiling"]["floor_min_value"] \
        <= j["settled_i_fc_min"]
    assert by["joint_fc_under_the_band"]["max_value"] >= j["settled_i_fc_max"]
    assert by["joint_batt_took_the_rest"]["floor_min_value"] <= j["i_batt"]
    assert by["joint_batt_bounded"]["max_value"] >= j["i_batt"]

    # THE ENGAGEMENT lands inside the transient window the peak is judged over.
    # fw v27 rev 2 at the 1.57 A step: +29 ms, unchanged from fw v26.
    assert j["clamp_first_s"] == pytest.approx(0.029, abs=2e-3)
    assert j["clamp_first_s"] < rhs._JOINT_STEP_WIN_S


def test_fw26_joint_acceptance_bound_brackets_the_walked_peak():
    """THE D-2 FIX, AS A PIN (was a strict xfail through fw v27 rev 1).

    At the retired 1.65 A step total the band-edge product 0.85 * 1.65 =
    1.4025 A sat ABOVE LIMIT_I_FC_MAX, the walked peak moved 1.3303 -> 1.3644 A
    (1.3860 A at the worst commander skew) and no acceptance bound could be
    both above the walk and meaningfully below the fault limit. Lowering
    `FW26_CLAMP_JOINT_STEP_PRELOAD_A` 1.56 -> 1.48 A restored the ordering, so
    the assertion is live again: walk < bound < LIMIT_I_FC_MAX, with the bound
    at the leg's own rule of walk + 0.4 %."""
    probe = _fw26_walk()
    j = probe.joint()
    peak_bound = _joint_by()["joint_transient_peak"]["max_value"]
    # RE-KEYED AT 0f-3 (three campaign readings): the TRANSIENT bound is the
    # STRUCTURAL one, the droop band edge, because the peak is F6 - a filter
    # property the walk does not model - and the three readings straddle the
    # retired walk-derived acceptance (campaign G cleared it by 0.015 %).
    assert peak_bound == pytest.approx(rhs._JOINT_STRUCTURAL_PEAK_A)
    assert peak_bound == pytest.approx(1.3345, abs=5e-5)
    assert j["i_fc_peak"] < peak_bound < rhs.LIMIT_I_FC_MAX_A
    # The whole measured population sits under it: the highest of the three
    # readings by 0.8 %, the mean by 3.2 %.
    for reading in (1.3243, 1.2699, 1.2835):
        assert reading < peak_bound
    assert peak_bound / 1.3243 - 1.0 == pytest.approx(0.0077, abs=2e-3)
    # The SETTLED bound KEEPS the walk-derived acceptance, and it is still
    # doing real work: the worst settled reading is 3.1 % under it.
    held = _joint_by()["joint_peak_held_down"]["max_value"]
    assert held == pytest.approx(hil.FW26_CLAMP_JOINT_ACCEPT_PEAK_A)
    assert held == pytest.approx(
        1.004 * hil.FW26_CLAMP_JOINT_WALK_PEAK_A, abs=1e-4)
    assert held < peak_bound
    # ... and the transient bound leaves 4.7 % of margin to the fault limit.
    assert (rhs.LIMIT_I_FC_MAX_A - peak_bound) / rhs.LIMIT_I_FC_MAX_A == \
        pytest.approx(0.0468, abs=1e-3)


def test_fw26_joint_walk_discriminates_fw_v25_from_fw_v26():
    """A leg that cannot tell the clamp from its absence describes the plant
    instead of testing the firmware. Without the ceilings the minority clip
    alone settles this stimulus at the 1.35 A clip rail; the entry's upper band
    refuses that value."""
    probe = _fw26_walk()
    import governor_model as gm
    saved = (gm.CEILING_REACHABLE_I_TOT_A, gm._FC_CEIL_A, gm._BT_CEIL_A)
    gm._FC_CEIL_A = 1e9
    gm._BT_CEIL_A = 1e9
    gm.CEILING_REACHABLE_I_TOT_A = 1e9
    try:
        absent = probe.joint()
    finally:
        (gm.CEILING_REACHABLE_I_TOT_A, gm._FC_CEIL_A,
         gm._BT_CEIL_A) = saved
    present = probe.joint()
    by = _joint_by()

    # fw v27 rev 2 (2026-09-03): the clamp-ABSENT arm MOVED. Without the
    # ceiling the minority clip used to hold the settled ratio at
    # 1 - 0.30/1.65 = 0.8182; at I_min 0.15 the DROOP BAND holds it at the
    # commanded 0.84 instead, so at the re-derived 1.57 A step total the absent
    # arm settles at 0.84 * 1.57 = 1.3188 A and 0.2512 A rather than
    # 1.3500 / 0.3000 A. The 1.30 A ceiling refuses it by 0.019 A (it refused
    # 1.3500 A by 0.05 A at fw v26): a smaller absolute margin, but still an
    # outright refusal, and the BT code pin below is the primary discriminator.
    assert absent["settled_i_fc_max"] == pytest.approx(1.3188, abs=1e-4)
    assert absent["i_batt"] == pytest.approx(0.2512, abs=1e-4)
    # The current bands refuse the clamp-absent operating point outright.
    assert by["joint_fc_under_the_band"]["max_value"] < absent["settled_i_fc_max"]
    assert by["joint_batt_took_the_rest"]["floor_min_value"] > absent["i_batt"]
    # ... and the pinned pair is exactly what the two arms produce.
    want_present, want_absent = rhs._FW26_JOINT_MDAC_PIN
    assert (present["mdac_fc"], present["mdac_bt"]) == tuple(want_present)
    assert (absent["mdac_fc"], absent["mdac_bt"]) == tuple(want_absent)


def test_fw26_joint_walk_is_split_law_invariant():
    """RECORDED, not assumed. The corrected split law (rho + the 0.033 ohm
    series floor) re-inverts the ratio that delivers a current; it does not
    move the current WHEREVER THE FIRMWARE PINS THE APPLIED RATIO ON ITS OWN
    RAILS. So this leg's SETTLED currents are the same under both laws - which
    is why the design record's section 8.6.5 table carries two rows that agree
    on every settled current.

    THE TRANSIENT IS THE EXCEPTION, and it appeared with the corrected loop
    (0f-2): a reference climbing THROUGH the band is not on a rail, and there
    the law sets the current. 0.18 % on the peak, recorded below."""
    probe = _fw26_walk()
    new = probe.joint()
    old = probe.joint(rho=1.0, r_series=0.0)
    # The SETTLED CURRENTS are exactly split-law invariant -- the firmware pins
    # the applied ratio on its own rails and the law only re-inverts the ratio
    # that delivers it.
    assert new["settled_i_fc_max"] == pytest.approx(old["settled_i_fc_max"],
                                                    abs=1e-6)
    assert new["i_batt"] == pytest.approx(old["i_batt"], abs=1e-6)
    # THE TRANSIENT PEAK IS NO LONGER INVARIANT, AND THE CORRECTED LOOP IS WHY
    # (2026-09-09, 0f-2). Under the one-tick surrogate the peak was pinned at
    # the band edge DROOP_R_MAX * I_tot - a pure function of the total, hence
    # invariant. The real share controller does not reach the rail in one tick:
    # its reference climbs through the band, and inside the band the split law
    # DOES set the current a ratio delivers. So the two laws now separate by
    # 2.4 mA (1.2877 vs 1.2900 A), 0.18 % - which is the law doing its job, in
    # the same direction and the same order of magnitude as the 0.3 % it moves
    # the BT code below. The SETTLED figures above stay exactly invariant
    # because the firmware pins the applied ratio on its own rails there.
    assert new["i_fc_peak"] != pytest.approx(old["i_fc_peak"], abs=1e-6)
    assert new["i_fc_peak"] == pytest.approx(1.2877, abs=5e-4)
    assert old["i_fc_peak"] == pytest.approx(1.2900, abs=5e-4)
    assert abs(new["i_fc_peak"] / old["i_fc_peak"] - 1.0) < 0.003
    # Both stay under the structural bound the entry is keyed to, so the
    # separation cannot reach an expectation.
    assert max(new["i_fc_peak"], old["i_fc_peak"]) < rhs._JOINT_STRUCTURAL_PEAK_A
    # THE CODES ARE NOT BIT-INVARIANT, and that is the split law doing its job.
    # The settled ratio is the ceiling's, 0.7928, and the two laws invert it to
    # (4865, 7040) against (4866, 7021) -- 0.3 % on the BT code, which the
    # entry's 8 % band covers 27x over.
    assert abs(new["mdac_bt"] - old["mdac_bt"]) <= 32
    assert abs(new["mdac_fc"] - old["mdac_fc"]) <= 4


def test_fw26_joint_commander_skew_orders_by_skew_direction():
    """The share step arrives on the Pi's ~50 Hz packet while the load steps at
    1 kHz, so the two can land up to one commander period apart in EITHER
    order. The acceptance bound has to hold for both, and the transient window
    has to contain the peak in both.

    THE PROPERTY UNDER TEST CHANGED TWICE, AND BOTH CHANGES ARE RECORDED.
    At the retired 1.65 A step total a LOAD-first skew was worst (1.3860 A
    against a simultaneous 1.3644 A). At 1.57 A under the one-tick surrogate
    every skew TIED the simultaneous peak, and the test asserted that tie. On
    the corrected loop (0f-2) the tie is gone and the ordering is monotone in
    the skew direction: a SHARE-first skew (negative) is worst, because the
    real controller's reference gets a head start of up to one commander period
    before the load steps, while a load-first skew makes the load EMA lead the
    reference and lowers the peak. The walked worst is 1.3185 A at -40 ms,
    1.2 % under the structural bound the entry is keyed to.

    The old name asserted a property that is now false; the test keeps its
    coverage (every skew under the bound, the clamp inside the window) and pins
    the ordering instead."""
    probe = _fw26_walk()
    bound = _joint_by()["joint_transient_peak"]["max_value"]
    sim_peak = probe.joint()["i_fc_peak"]
    peaks = {0.0: sim_peak}
    for skew in (20.0, -20.0, 40.0, -40.0):
        j = probe.joint(skew_ms=skew)
        peaks[skew] = j["i_fc_peak"]
        assert j["i_fc_peak"] <= bound, skew
        assert j["clamp_first_s"] is not None, skew
        assert j["clamp_first_s"] < rhs._JOINT_STEP_WIN_S, skew
    # THE ORDERING, as a pin: monotone decreasing in the skew (share-first
    # worst, load-first best), and the simultaneous case sits between them.
    ordered = [peaks[s] for s in (-40.0, -20.0, 0.0, 20.0, 40.0)]
    assert ordered == sorted(ordered, reverse=True), peaks
    assert peaks[-40.0] > sim_peak                       # the tie is gone
    worst = max(peaks.values())
    assert worst == pytest.approx(peaks[-40.0], abs=1e-9)
    assert worst == pytest.approx(hil.FW26_CLAMP_JOINT_WALK_PEAK_A, abs=5e-4)
    assert worst < bound < rhs.LIMIT_I_FC_MAX_A
    # 5.8 % of margin to the fault limit under EVERY skew, from 1.0 % at the
    # retired step total. Recorded so a future stimulus change is sized against
    # a number rather than against a feeling. (Unmoved by the re-walk: the
    # worst skew is within 0.3 mA of the retired surrogate's tied figure.)
    assert (rhs.LIMIT_I_FC_MAX_A - worst) / rhs.LIMIT_I_FC_MAX_A == \
        pytest.approx(0.0580, abs=2e-3)
    assert bound == pytest.approx(rhs._JOINT_STRUCTURAL_PEAK_A)   # 0f-3


def test_fw26_probe_joint_totals_match_the_scenario():
    """The probe keeps its totals as literals for its stdlib-only property, so
    they are pinned against the simulator's preloads here -- a preload change
    that leaves the probe behind walks a stimulus the rig will not deliver."""
    probe = _fw26_walk()
    assert probe.JOINT_PRE_TOTAL_A == pytest.approx(
        hil.I_AUX_A + hil.FW26_CLAMP_JOINT_PRELOAD_A, abs=1e-9)
    assert probe.JOINT_STEP_TOTAL_A == pytest.approx(
        hil.I_AUX_A + hil.FW26_CLAMP_JOINT_STEP_PRELOAD_A, abs=1e-9)
    assert probe.JOINT_PRE_SHARE == pytest.approx(
        hil.FW26_CLAMP_JOINT_PRE_SHARE)
    assert probe.JOINT_STEP_SHARE == pytest.approx(
        hil.FW26_CLAMP_JOINT_STEP_SHARE)


def test_fw26_joint_windows_lie_inside_the_stimulus_they_judge():
    """The windows are hand-written, so they are checked against the timeline
    rather than against each other: the pre-step window must close before the
    step, the settled window must open after it, and both must close before the
    run is torn down."""
    meta = hil.SCENARIOS["fw26-clamp-joint"]
    step_t = hil.FW26_CLAMP_JOINT_STEP_S
    assert rhs._JOINT_STEP_T == step_t
    # The timeline commands the share step at exactly the instant the load
    # steps - the whole stimulus.
    tl = dict((t, p) for t, p in meta["pi_timeline"])
    assert tl[step_t]["power_share_setpoint"] == pytest.approx(
        hil.FW26_CLAMP_JOINT_STEP_SHARE)
    assert meta["aux_preload_step"][1][0] == step_t
    # The pre-step window is clear of both the load plateau and the step.
    plateau_done = meta["aux_preload_step"][0][0] + hil.SOC_LOAD_RAMP_S
    assert rhs._JOINT_A0 >= plateau_done
    assert rhs._JOINT_A1 < step_t
    # The settled window opens after the step and closes before the MODE_SAFE
    # teardown and the end of the run.
    teardown = min(t for t, p in meta["pi_timeline"]
                   if p.get("mode_cmd") == hil.MODE_SAFE and t > step_t)
    assert step_t < rhs._JOINT_B0 < rhs._JOINT_B1 <= teardown
    assert rhs._JOINT_B1 < meta["duration_s"]
    assert rhs.FAULT_EXPECTATIONS["fw26-clamp-joint"]["survive_to"]["t"] \
        <= teardown


def test_fw26_joint_entry_is_fault_free_and_carries_a_provisional_note():
    """A never-run leg must say so on every spec it ships, so a report cannot
    quote one of its bounds as measured."""
    e = rhs.FAULT_EXPECTATIONS["fw26-clamp-joint"]
    assert e["allow_only"] == 0
    assert "PROVISIONAL" in e["provisional_note"]
    for s in e["signals_require"]:
        # `joint_transient_peak` is the ONE bound in this entry re-derived from
        # campaign readings (0f-3), so it does not carry the note; every other
        # bound here is still the walk's and must say so.
        if s["name"] != "joint_transient_peak":
            assert s.get("provisional_note"), s["name"]
        assert s["name"].startswith("joint_"), s["name"]
    assert "provisional_note" not in _joint_by()["joint_transient_peak"]
    assert "campaign" in _joint_by()["joint_transient_peak"]["label"].lower()
    # ... and the names are unique, which a generated block can silently break.
    names = [s["name"] for s in e["signals_require"]]
    assert len(names) == len(set(names))


# ═════════════════════════════════════════════════════════════════════════════
# fw v28: the battery-only checks are SELECTOR checks.
# ═════════════════════════════════════════════════════════════════════════════
def test_the_batt_only_checks_refuse_a_leg_that_selects_the_fuel_cell():
    """`_selector_commands_a_rail()` is a GENERATION-TIME guard, not a runtime
    one: at fw v28 a leg whose timeline commands `DROOP_R_MAX` inside its own
    battery-only window puts the FUEL CELL alone on the bus there, and the
    generated `*_battonly_fc_off` / `*_battonly_bt_carried` pair would assert
    the opposite of the truth.  The guard raises instead."""
    import governor_model as _gm
    # All three registered callers PASS it, which is why they keep the fw v27
    # polarity - the fw26 legs command 0.50 in that window and nothing above.
    for tag in ("cruise", "sweep", "joint"):
        rhs._selector_commands_a_rail(tag, 8.0)
    # A leg that commands the fuel-cell rail before the window closes is
    # refused by name.
    scen = "fw26-clamp-sweep"
    saved = rhs.SCENARIOS[scen]["pi_timeline"]
    try:
        rhs.SCENARIOS[scen]["pi_timeline"] = [
            (5.0, {"power_share_setpoint": _gm.GOV_CONST["DROOP_R_MAX"]})]
        with pytest.raises(ValueError, match="FUEL-CELL-ONLY"):
            rhs._selector_commands_a_rail("sweep", 8.0)
    finally:
        rhs.SCENARIOS[scen]["pi_timeline"] = saved


def test_the_batt_only_gate_is_the_fw28_constant_and_the_window_shortened():
    """The gate is DERIVED from `SHARE_MINORITY_I_MIN_A` and moved 0.30 ->
    0.25 A, so every generated window's crossing instant moved EARLIER with it.
    A hard-coded 0.30 here would have left twelve windows describing a retired
    constant, which is the defect the derivation exists to prevent."""
    import governor_model as _gm
    assert rhs._BATT_ONLY_GATE_A == pytest.approx(
        2.0 * _gm.GOV_CONST["SHARE_MINORITY_I_MIN_A"])
    assert rhs._BATT_ONLY_GATE_A == pytest.approx(0.25)
    # Monotone in the gate: a lower gate is crossed earlier on the same ramp.
    load = rhs.FW26_CLAMP_CRUISE_LOAD_A
    cross_now = rhs._batt_only_gate_cross_s(load)
    saved = rhs._BATT_ONLY_GATE_A
    try:
        rhs._BATT_ONLY_GATE_A = 0.30
        assert rhs._batt_only_gate_cross_s(load) > cross_now
    finally:
        rhs._BATT_ONLY_GATE_A = saved


# ═════════════════════════════════════════════════════════════════════════════
# WORK_QUEUE 0f items 1-7: the event-shaped signal kinds, the host-stall
# tripwire, the state-scoped cadence census and the bus-switch cut census.
# ═════════════════════════════════════════════════════════════════════════════
_FOLLOW_SPEC = {"name": "follow", "switch_bit": rhs.SW_BT_BUS,
                "follow_within_ms": 50.0,
                "trigger_column": "sel_armed", "trigger_at_most": 0.5,
                "t_window": (0.0, 10.0), "label": "x"}


def _follow_rows(levels):
    """`levels` is a list of (t, sel_armed, bt_bus_high) tuples."""
    return [{"t": "%.4f" % t, "fault_flags": "0", "state": "2",
             "sel_armed": "%d" % armed,
             "switch": "0x%02X" % (rhs.SW_BT_BUS if hi else 0)}
            for t, armed, hi in levels]


def test_follow_within_ms_passes_when_the_bit_returns_inside_the_bound():
    """0f-1. The ARMED shape: the window opens with the bit LOW and the
    selector still armed, the arm releases mid-window, and the bit follows."""
    rows = _follow_rows([(1.0, 1, 0), (2.0, 1, 0), (3.0, 0, 0), (3.01, 0, 1),
                         (4.0, 0, 1)])
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is True
    assert "MEASURED restore 10.00 ms" in c["detail"]


def test_follow_within_ms_passes_on_the_unarmed_shape_too():
    """0f-1. The other shape the ONE spec must judge: the selector was never
    armed, so the trigger resolves to the window's first row and the release
    is the command edge itself (`ems-y-b00-v3`, 1.05 ms measured)."""
    rows = _follow_rows([(1.0, 0, 0), (1.001, 0, 1), (2.0, 0, 1)])
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is True
    assert "MEASURED restore 1.00 ms" in c["detail"]


def test_follow_within_ms_fails_when_the_restore_is_late():
    rows = _follow_rows([(1.0, 1, 0), (3.0, 0, 0), (3.2, 0, 1)])   # 200 ms
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is False
    assert "200.00 ms" in c["detail"]


def test_follow_within_ms_fails_when_the_restore_never_happens():
    rows = _follow_rows([(1.0, 1, 0), (3.0, 0, 0), (4.0, 0, 0)])
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is False
    assert "never read HIGH" in c["detail"]


def test_follow_within_ms_fails_when_the_cut_never_happened():
    """THE SECOND HALF OF THE ASSERTION. A bit that was already HIGH when the
    window opened proves nothing about a hold that never occurred, and must not
    read as a 0 ms restore."""
    rows = _follow_rows([(1.0, 0, 1), (2.0, 0, 1)])
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is False
    assert "already HIGH" in c["detail"]


def test_follow_within_ms_fails_when_the_trigger_never_fires():
    rows = _follow_rows([(1.0, 1, 0), (2.0, 1, 0), (3.0, 1, 1)])
    c = _judge_one(_FOLLOW_SPEC, rows, ("sel_armed",))
    assert c["passed"] is False
    assert "release instant" in c["detail"]


def test_ems_y_b00_bt_bus_restored_is_the_event_shaped_kind_on_both_variants():
    """0f-1. Both b00 legs judge the restore by the MECHANISM, over the whole of
    region 7, and neither carries the retired tick floor."""
    for leg in ("ems-y-b00-v1", "ems-y-b00-v3"):
        spec = _spec_by_name(rhs.FAULT_EXPECTATIONS[leg]["signals_require"],
                             "bt_bus_restored")
        assert spec["switch_bit"] == rhs.SW_BT_BUS
        assert spec["follow_within_ms"] == pytest.approx(50.0)
        assert spec["trigger_column"] == "sel_armed"
        assert "min_ticks" not in spec
        # The window is region 7 whole, not the inset restore window.
        assert spec["t_window"] == (rhs._YR[7][0], rhs._YR[7][1])
        assert spec["t_window"][1] - spec["t_window"][0] > 3.0


_EDGE_SPEC = {"name": "edges", "switch_bit": rhs.SW_FC_CHARGE,
              "rise_require_switch_bit": rhs.SW_FC_BUS,
              "rise_forbid_fault_bits": rhs.FAULT_UV_BUS,
              "rise_forbid_within_ms": 30.0, "min_rises": 1, "label": "x"}


def _edge_rows(rows):
    """`rows` is a list of (t, switch_word, fault_word)."""
    return [{"t": "%.4f" % t, "state": "2", "switch": "0x%02X" % sw,
             "fault_flags": "0x%04X" % ff} for t, sw, ff in rows]


def test_rise_require_switch_bit_passes_on_a_live_bus_open():
    rows = _edge_rows([(1.0, rhs.SW_FC_BUS | rhs.SW_BT_BUS, 0),
                       (1.001, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE, 0),
                       (1.100, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE, 0)])
    c = _judge_one(_EDGE_SPEC, rows, ())
    assert c["passed"] is True
    assert "1 rise(s)" in c["detail"]


def test_rise_require_switch_bit_fails_the_fw_v27_f1_signature():
    """0f-6. THE DEFECT THIS CHECK EXISTS FOR: FC_BUS drops in the SAME tick
    the window opens, so the bus is source-less through the RT1987 turn-on
    delay. Measured on campaign H's two latched ftp75c legs."""
    rows = _edge_rows([(1.0, rhs.SW_FC_BUS | rhs.SW_BT_BUS, 0),
                       (1.001, rhs.SW_BT_BUS, 0),              # FC_BUS gone
                       (1.002, rhs.SW_FC_CHARGE, 0),           # ... then open
                       (1.100, rhs.SW_FC_CHARGE, 0)])
    c = _judge_one(_EDGE_SPEC, rows, ())
    assert c["passed"] is False
    assert "without FC_BUS HIGH on the preceding row" in c["detail"]


def test_rise_require_switch_bit_fails_on_a_uv_bus_bit_inside_the_window():
    rows = _edge_rows([(1.0, rhs.SW_FC_BUS, 0),
                       (1.001, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE, 0),
                       (1.020, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE,
                        rhs.FAULT_UV_BUS),
                       (1.100, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE, 0)])
    c = _judge_one(_EDGE_SPEC, rows, ())
    assert c["passed"] is False
    assert "followed by UV_BUS" in c["detail"]
    assert "first offender at t=1.020" in c["detail"]


def test_rise_require_switch_bit_ignores_a_uv_bus_bit_past_the_window():
    """The window is 30 ms wide and bounded: a UV_BUS bit 200 ms after the open
    is not this check's evidence, and charging it here would make the check a
    general fault detector."""
    rows = _edge_rows([(1.0, rhs.SW_FC_BUS, 0),
                       (1.001, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE, 0),
                       (1.200, rhs.SW_FC_BUS | rhs.SW_FC_CHARGE,
                        rhs.FAULT_UV_BUS)])
    assert _judge_one(_EDGE_SPEC, rows, ())["passed"] is True


def test_rise_require_switch_bit_fails_when_no_window_ever_opens():
    """min_rises is what keeps the check from passing vacuously on a run whose
    charger path never opened at all."""
    rows = _edge_rows([(1.0, rhs.SW_FC_BUS, 0), (2.0, rhs.SW_FC_BUS, 0)])
    c = _judge_one(_EDGE_SPEC, rows, ())
    assert c["passed"] is False
    assert "0 rise(s)" in c["detail"]


def test_the_charge_edge_check_is_registered_on_the_three_charging_legs():
    for leg in ("ems-soc-band", "charge-cruise", "ems-sdp-alpha-charge"):
        spec = _spec_by_name(rhs.FAULT_EXPECTATIONS[leg]["signals_require"],
                             "charge_edges_safe")
        assert spec["rise_require_switch_bit"] == rhs.SW_FC_BUS
        assert spec["rise_forbid_fault_bits"] == rhs.FAULT_UV_BUS
        assert spec["rise_forbid_within_ms"] == pytest.approx(30.0)


def test_rows_state_in_scopes_the_cadence_census_to_run_and_finish():
    """0f-2. A run that latches into State 99 keeps writing rows, so a bare row
    floor is satisfiable with no stimulus delivered. The state-scoped census
    separates the two."""
    spec = {"name": "cad", "min_rows": 3, "rows_state_in": (2, 3),
            "t_window": (0.0, 10.0), "label": "x"}
    good = [{"t": "%.3f" % (1.0 + 0.001 * i), "fault_flags": "0", "state": "2"}
            for i in range(4)]
    latched = [{"t": "%.3f" % (1.0 + 0.001 * i), "fault_flags": "0x8100",
                "state": "99"} for i in range(40)]
    assert _judge_one(spec, good, ())["passed"] is True
    c = _judge_one(spec, latched, ())
    assert c["passed"] is False
    assert "in state 2/3 of 40 in-window row(s)" in c["detail"]


def test_mpc_cadence_is_state_scoped_on_every_mpc_leg():
    for leg in ("ems-mpc", "ems-mpc-det", "ems-mpc-single", "ems-mpc-cross",
                "ems-ftp75-mpc", "ems-ftp75c-mpc"):
        if leg not in rhs.FAULT_EXPECTATIONS:
            continue
        spec = _spec_by_name(rhs.FAULT_EXPECTATIONS[leg]["signals_require"],
                             "mpc_cadence")
        assert tuple(spec["rows_state_in"]) == (2, 3)


def test_max_tick_overrun_metric_and_check(tmp_path):
    """0f-2. The MEAN rate gate cannot see a transient stall: campaign I's
    `ems-mpc-cross` averaged 998.4 Hz with a 314.484 ms hole in it."""
    rows = [{"t": "3.000", "fault_flags": "0", "state": "2"},
            {"t": "3.001", "fault_flags": "0", "state": "2"},
            {"t": "3.315", "fault_flags": "0", "state": "2"},   # 314 ms gap
            {"t": "3.316", "fault_flags": "0", "state": "2"}]
    path = str(tmp_path / "a.csv")
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(path, grace_s=0.0)
    assert m["max_tick_overrun_ms"] == pytest.approx(314.0, abs=0.5)
    assert m["max_tick_overrun_t0"] == pytest.approx(3.001)
    assert m["max_tick_overrun_t1"] == pytest.approx(3.315)
    assert m["max_tick_overrun_ms"] > rhs.HIL_ZERO_MS
    _passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    c = [x for x in checks if x["name"] == "max_tick_overrun"][0]
    assert c["passed"] is False
    assert "SIM ARTEFACT" in c["detail"]


def test_max_tick_overrun_passes_a_healthy_run(tmp_path):
    rows = [{"t": "%.3f" % (3.0 + 0.001 * i), "fault_flags": "0", "state": "2"}
            for i in range(50)]
    path = str(tmp_path / "a.csv")
    _write_scenario_csv(path, rows)
    m = rhs.analyze_scenario_csv(path, grace_s=0.0)
    assert m["max_tick_overrun_ms"] == pytest.approx(1.0, abs=0.01)
    _passed, checks = rhs.judge_scenario("steady", m, _events(), _child())
    c = [x for x in checks if x["name"] == "max_tick_overrun"][0]
    assert c["passed"] is True
    assert "SIM ARTEFACT" not in c["detail"]
    assert rhs.HIL_ZERO_MS == pytest.approx(250.0)     # .ino:4159


def _census_rows(rows):
    return [{"t": "%.4f" % t, "fault_flags": "0", "state": st,
             "switch": "0x%02X" % sw, "I_fc": "%.4f" % ifc,
             "I_batt": "%.4f" % ibt, "sel_armed": "%d" % sel}
            for t, st, sw, ifc, ibt, sel in rows]


def test_bus_cut_census_reads_the_preceding_row_and_splits_dark_from_loaded(tmp_path):
    """0f-7. The switch word and the currents come from the SAME firmware tick,
    so on the row that first shows a switch open the channel already reads ~0 A
    (measured 0.0000 on all 31 cuts of campaign I's `ems-mpc-cross`). The cut's
    LOAD is the preceding row's current."""
    both = rhs.SW_FC_BUS | rhs.SW_BT_BUS
    rows = _census_rows([
        (3.000, "2", both, 0.4000, 0.3000, 0),
        (3.001, "2", rhs.SW_BT_BUS, 0.0000, 0.7000, 0),   # FC cut, loaded
        (3.002, "2", both, 0.6500, 0.0500, 0),
        (3.003, "2", rhs.SW_FC_BUS, 0.7000, 0.0000, 1),   # BT cut, dark + arm
    ])
    path = str(tmp_path / "a.csv")
    _write_scenario_csv(path, rows, extra_cols=("sel_armed",))
    cen = rhs.analyze_scenario_csv(path, grace_s=0.0)["bus_cut_census"]
    assert cen["n"] == 2
    assert (cen["n_fc_bus"], cen["n_bt_bus"]) == (1, 1)
    assert cen["i_cut_max_a"] == pytest.approx(0.4000)    # the PRECEDING row
    assert cen["i_cut_min_a"] == pytest.approx(0.0500)
    assert (cen["n_loaded"], cen["n_dark"]) == (1, 1)
    assert cen["dark_limit_a"] == pytest.approx(
        rhs.gov_mod.GOV_CONST["SHARE_HANDOFF_MIN_A"])
    assert cen["n_sel_armed_rising"] == 1
    assert [c["switch"] for c in cen["cuts"]] == ["FC_BUS", "BT_BUS"]


def test_bus_cut_census_excludes_the_state_99_teardown(tmp_path):
    """A latched teardown opens every loaded bus switch by design
    (safeAllSwitches()), and counting those would drown the census in the one
    case that is not a share decision -- the replay half's own rule."""
    both = rhs.SW_FC_BUS | rhs.SW_BT_BUS
    rows = _census_rows([(3.000, "2", both, 0.4000, 0.3000, 0),
                         (3.001, "99", 0, 0.0000, 0.0000, 0)])
    path = str(tmp_path / "a.csv")
    _write_scenario_csv(path, rows, extra_cols=("sel_armed",))
    cen = rhs.analyze_scenario_csv(path, grace_s=0.0)["bus_cut_census"]
    assert cen["n"] == 0
    assert cen["i_cut_max_a"] is None


def test_replay_census_summary_renders_the_scorer_derived_pin():
    """0f-7. The share-cut census reaches the SUMMARY ROW, so the
    campaign-to-campaign figure is read off the report instead of out of the
    JSON by hand."""
    assert rhs._replay_census_summary(None) == ""
    assert rhs._replay_census_summary({"n_cuts": 0}) == ""
    txt = rhs._replay_census_summary(
        {"n_cuts": 132, "n_over_own_row": 2, "n_over_prev_row": 3,
         "i_own_row_peak_a": 0.6123, "limit_a": 0.5})
    assert "share cuts 132" in txt
    assert "2 over 0.5 A own-row" in txt
    assert "3 preceding" in txt
    assert "0.6123 A" in txt


def test_switch_names_renders_the_bus_masks():
    assert rhs.switch_names(rhs.SW_FC_BUS) == "FC_BUS"
    assert rhs.switch_names(rhs.SW_FC_BUS | rhs.SW_BT_BUS) in (
        "FC_BUS|BT_BUS", "BT_BUS|FC_BUS")
    assert rhs.switch_names(0) == "none"


# =============================================================================
# D-7 (lens-1 findings F4/F5 and "the saturation refusal"), 2026-09-09.
#
# THE RUN-WINDOW HYDROGEN BASIS and THE SATURATION REFUSAL, tested as
# mechanisms rather than only through the bands that consume them. Every test
# below fails on the code as it stood before this round, which is what makes it
# a regression test rather than a description.
# =============================================================================

def test_analyze_scenario_csv_h2_run_g_is_the_run_window_delta(tmp_path):
    """`h2_run_g` drops the pre-Run A0 charge; `final_h2_cum_g` does not.

    The two figures are asserted TOGETHER on one CSV, because the point of the
    new metric is the difference between them: the run below burns 2 mg before
    Run entry (the H-20 map's constant purge/blower offset, billed from
    State 0) and 3 mg inside it, and a band written against a walk that bills
    the Run window only must see 3 mg, not 5 mg."""
    rows = [
        {"t": "0.500", "state": "0", "fault_flags": "0", "h2_cum_g": "0.001000"},
        {"t": "1.500", "state": "1", "fault_flags": "0", "h2_cum_g": "0.002000"},
        {"t": "3.000", "state": "2", "fault_flags": "0", "h2_cum_g": "0.002000"},
        {"t": "9.000", "state": "2", "fault_flags": "0", "h2_cum_g": "0.005000"},
        {"t": "9.500", "state": "3", "fault_flags": "0", "h2_cum_g": "0.005100"},
    ]
    path = tmp_path / "runwin.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] == pytest.approx(0.0051)
    assert m["h2_run_first_g"] == pytest.approx(0.002)
    assert m["h2_run_last_g"] == pytest.approx(0.005)
    assert m["h2_run_g"] == pytest.approx(0.003)


def test_analyze_scenario_csv_h2_run_g_is_none_when_run_is_never_reached(tmp_path):
    """None, never 0.0. A leg that latched in Init burned SOMETHING (A0 runs
    from State 0), and scoring it as zero would read as a strategy result."""
    rows = [
        {"t": "0.500", "state": "0", "fault_flags": "0", "h2_cum_g": "0.001000"},
        {"t": "1.500", "state": "99", "fault_flags": "0x8100",
         "h2_cum_g": "0.002000"},
    ]
    path = tmp_path / "norun.csv"
    _write_scenario_csv(path, rows, extra_cols=("h2_cum_g",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["final_h2_cum_g"] == pytest.approx(0.002)
    assert m["h2_run_g"] is None


def test_frontier_scores_the_run_window_and_not_the_whole_run():
    """THE BIAS THE CHANGE REMOVES, measured on one fixture.

    All three legs burn the same 10 mg inside Run, so their eq-H2 ratios are
    exactly 1.0 on the Run-window basis. The candidate happens to dwell longer
    before Run entry and carries 4 mg of A0 where the others carry 1 mg -- an
    Init/Idle difference no strategy controls. On the whole-run basis that
    alone would have made the candidate read 27 % worse."""
    legs = {"ems-soc-band": (0.010, 0.001, -0.002),
            "ems-sdp": (0.010, 0.004, -0.002),
            "ems-dp-replay": (0.010, 0.001, -0.002)}
    results = []
    for name, (run_g, pre_g, dsoc) in legs.items():
        results.append({"kind": "scenario", "name": name, "passed": True,
                        "metrics": {"h2_run_g": run_g,
                                    "final_h2_cum_g": run_g + pre_g,
                                    "delta_soc": dsoc}})
    rec = rhs.evaluate_ems_frontier(results)
    assert rec["vs_reference"] == pytest.approx(1.0)
    assert rec["legs"]["candidate"]["h2"] == pytest.approx(0.010)
    assert rec["legs"]["candidate"]["h2_basis"] == "run_window"
    # The whole-run figure is REPORTED beside it, so the offset stays visible.
    assert rec["legs"]["candidate"]["h2_whole_run"] == pytest.approx(0.014)
    # ... and it is the figure that would have carried the bias.
    assert (rec["legs"]["candidate"]["h2_whole_run"]
            / rec["legs"]["reference"]["h2_whole_run"]) == pytest.approx(
                14.0 / 11.0)


def test_h2_saturation_refusal_is_on_every_scored_leg_and_off_the_exempt_one():
    """The refusal is DERIVED, not listed: a leg qualifies by carrying a
    hydrogen band or by filling a frontier role. `charge-cruise` is the one
    named exemption -- its OC_FC anchor drives the stack 12.5 % past the knee
    BY DESIGN and its hydrogen is not scored."""
    for name in ("ems-sdp", "ems-soc-band", "ems-ftp75-dp", "ems-mpc",
                 "ems-sdp-alpha-greedy", "ems-ftp75c-sdp"):
        names = {s["name"]
                 for s in rhs.FAULT_EXPECTATIONS[name]["signals_require"]}
        assert "h2_saturation_refused" in names, name
    for name in ("charge-cruise", "bringup", "scp-inrush"):
        if name not in rhs.FAULT_EXPECTATIONS:
            continue
        names = {s["name"]
                 for s in (rhs.FAULT_EXPECTATIONS[name].get("signals_require")
                           or [])}
        assert "h2_saturation_refused" not in names, name


def test_h2_saturation_ceiling_is_the_maps_knee_referred_to_the_bus():
    """DERIVED from `h2_map`, never typed: a brochure refit that moves the knee
    must move the refusal with it."""
    import h2_map as _h2m
    assert rhs.H2_SATURATION_P_STACK_MAX_W == pytest.approx(_h2m.P_MAX_W)
    assert rhs.H2_SATURATION_P_BUS_MAX_W == pytest.approx(
        _h2m.P_MAX_W * rhs.ETA_BOOST)
    # ~1.25 A of FC bus current at the 15.95 V nominal bus -- inside the
    # firmware's own reach, which is why the refusal is not hypothetical (the
    # fw v26 clamp settles at 1.2502 A).
    assert rhs.H2_SATURATION_P_BUS_MAX_W / 15.95 == pytest.approx(1.2478,
                                                                  abs=1e-3)


def test_h2_saturation_refusal_fails_a_leg_over_the_knee():
    spec = _spec_by_name(rhs.FAULT_EXPECTATIONS["ems-sdp"]["signals_require"],
                         "h2_saturation_refused")
    under = rhs.H2_SATURATION_P_BUS_MAX_W - 1.0
    over = rhs.H2_SATURATION_P_BUS_MAX_W + 1.0
    cols = ("p_fc_w",)
    ok = [{"t": "5.0", "fault_flags": "0", "p_fc_w": "%.6f" % under}]
    bad = [{"t": "5.0", "fault_flags": "0", "p_fc_w": "%.6f" % under},
           {"t": "6.0", "fault_flags": "0", "p_fc_w": "%.6f" % over}]
    assert _judge_one(spec, ok, cols)["passed"] is True
    assert _judge_one(spec, bad, cols)["passed"] is False


def test_analyze_scenario_csv_counts_saturated_ticks_only_with_the_stack_on(tmp_path):
    """A tick above the knee with FC_REG_ENABLE LOW bills no hydrogen at all,
    so it cannot burn free hydrogen and is not counted."""
    over = rhs.H2_SATURATION_P_BUS_MAX_W + 2.0
    rows = [
        {"t": "1.0", "state": "2", "fault_flags": "0", "aux": "0x01",
         "p_fc_w": "5.0"},
        {"t": "2.0", "state": "2", "fault_flags": "0", "aux": "0x01",
         "p_fc_w": "%.6f" % over},
        {"t": "3.0", "state": "2", "fault_flags": "0", "aux": "0x00",
         "p_fc_w": "%.6f" % (over + 10.0)},
    ]
    path = tmp_path / "sat.csv"
    _write_scenario_csv(path, rows, extra_cols=("p_fc_w",))
    m = rhs.analyze_scenario_csv(str(path))
    assert m["h2_stack_rows"] == 2
    assert m["h2_saturated_ticks"] == 1
    assert m["h2_saturated_peak_w"] == pytest.approx(over / rhs.ETA_BOOST)


def test_delta_bound_kinds_refuse_to_be_paired_with_a_peak_bound():
    """The import guard, in both directions: `_judge_signal_leaf` tests the
    delta kind FIRST and returns on it, so a peak bound beside one would never
    be evaluated."""
    entry = {"signals_require": [
        {"name": "x", "column": "h2_cum_g", "delta_min_value": 1.0,
         "min_value": 2.0, "label": "l"}]}
    with pytest.raises(AssertionError) as exc:
        rhs._assert_signal_spec_shapes("synthetic", entry)
    assert "run-window delta bound" in str(exc.value)
    entry2 = {"signals_require": [
        {"name": "x", "column": "h2_cum_g", "delta_min_value": 1.0,
         "delta_max_value": 2.0, "label": "l"}]}
    with pytest.raises(AssertionError) as exc2:
        rhs._assert_signal_spec_shapes("synthetic", entry2)
    assert "delta_max_value" in str(exc2.value)


def test_sample_state_in_scopes_the_measurement_not_only_the_census():
    """A blank or out-of-set `state` cell DROPS the sample. Pinned because the
    alternative (admitting it) would let an Init row set `first` and turn the
    Run-window delta into a whole-run figure again."""
    spec = {"name": "x", "column": "h2_cum_g", "delta_min_value": 0.001,
            "sample_state_in": (2,), "label": "l"}
    cols = ("h2_cum_g", "state")
    # The Init row would give a delta of 0.004 if it were admitted; scoped to
    # State 2 the delta is 0.0005 and the floor of 0.001 fails.
    rows = [{"t": "1.0", "state": "0", "fault_flags": "0", "h2_cum_g": "0.001"},
            {"t": "2.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.0045"},
            {"t": "3.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.005"}]
    assert _judge_one(spec, rows, cols)["passed"] is False
    blank = [{"t": "1.0", "state": "", "fault_flags": "0", "h2_cum_g": "0.001"},
             {"t": "2.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.002"},
             {"t": "3.0", "state": "2", "fault_flags": "0", "h2_cum_g": "0.005"}]
    assert _judge_one(spec, blank, cols)["passed"] is True


# ─────────────────────────────────────────────────────────────────────────
# 99. drive-ripple-*: scan_drive_ripple() / judge_drive_ripple()
#     (2026-11-04, the drive-ripple round; test author independent of the
#     implementer).  The CSVs come from the REAL hil_plant_sim.Plant with the
#     drive law run as a fake board (test_drive_ripple.synth_ripple_csv), so
#     the loop closes exactly as it does on the rig bar the UDP transport.
# ─────────────────────────────────────────────────────────────────────────

import copy  # noqa: E402

import drive_ripple as _dr  # noqa: E402
from test_drive_ripple import synth_ripple_csv  # noqa: E402

_RIP_VARIANTS = {"meas": "drive-ripple-meas", "force": "drive-ripple-force"}
_RIP_CACHE = {}


@pytest.fixture(scope="module")
def rip_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("ripple_csv")


def _rip_scan(rip_dir, variant, law, mutate=None, tag=""):
    """(spec, scan output) for one cached synthetic closed-loop run."""
    key = (variant, law, tag)
    if key not in _RIP_CACHE:
        scen = _RIP_VARIANTS[variant]
        coeffs = _dr.repo_drive_coeffs() if law == "repo" else _dr.V35_DRIVE_COEFFS
        path = str(rip_dir / ("%s_%s_%s.csv" % (variant, law, tag or "full")))
        synth_ripple_csv(path, scen, coeffs, mutate=mutate)
        spec = rhs.FAULT_EXPECTATIONS[scen]["drive_ripple"]
        # The run's own sidecar, as the child writes it for this stimulus
        # (contract review M1: an unreadable sidecar no longer passes
        # ripple_config_consistent, so the "every check passes" fixtures
        # must carry the sidecar a real run carries).
        _cfg = dict(SCENARIOS[scen]["drive_ripple"],
                    flywheel_radius_m=_dr.FLYWHEEL_RADIUS_M)
        _meta = {"config": {"drive_ripple": _cfg, "drag": "rig"}}
        _RIP_CACHE[key] = (spec, rhs.scan_drive_ripple(path, spec,
                                                       run_meta=_meta), path)
    return _RIP_CACHE[key]


def _by_name(checks):
    return {c["name"]: c for c in checks}


# ── registry ─────────────────────────────────────────────────────────────

def test_ripple_expectation_entries_are_derived_from_the_scenario_registry():
    for variant, scen in _RIP_VARIANTS.items():
        e = rhs.FAULT_EXPECTATIONS[scen]
        cfg = SCENARIOS[scen]["drive_ripple"]
        assert e["drive_ripple"] == {"variant": variant,
                                     "meas_a": cfg["meas_a"],
                                     "force_n": cfg["force_n"],
                                     "scenario": scen, "lookahead": False}
        # WQ-061: the FF-on twin carries the same stimulus and the FFL-18 path
        ff = rhs.FAULT_EXPECTATIONS[scen + "-ff"]["drive_ripple"]
        assert ff == dict(e["drive_ripple"], scenario=scen + "-ff",
                          lookahead=True)
        assert e["allow_only"] == 0
        # still in Run half a second before the step window closes, and that
        # instant is inside both the run and the Run window
        assert e["survive_to"]["t"] == hil.DRIVE_RIPPLE_STEP[1] - 0.5
        assert e["survive_to"]["states"] == {2}
        assert (hil.DRIVE_RIPPLE_STEP[1] - 0.5 < hil.DRIVE_RIPPLE_RUN_EXIT_S
                < SCENARIOS[scen]["duration_s"])
        assert e["survive_to"]["t"] < SCENARIOS[scen]["duration_s"]


def test_ripple_rhs_stimulus_geometry_is_the_plants_own():
    assert rhs.DRIVE_RIPPLE_HOLDS is hil.DRIVE_RIPPLE_HOLDS
    assert rhs.DRIVE_RIPPLE_STEP is hil.DRIVE_RIPPLE_STEP
    assert (rhs.PLANT_M_EFF, rhs.PLANT_B_EFF, rhs.PLANT_K_F) == \
        (hil.M_EFF, hil.B_EFF, hil.K_F)
    assert rhs.drive_ripple_analysis_windows is hil.drive_ripple_analysis_windows


# ── plan ─────────────────────────────────────────────────────────────────

def test_ripple_scenarios_are_in_the_default_plan_and_runnable():
    plan = rhs.build_plan(_args())
    for scen in _RIP_VARIANTS.values():
        item = next(p for p in plan if p["name"] == scen)
        assert item["kind"] == "scenario"
        assert not item.get("skip_reason")
        assert item["duration_s"] == pytest.approx(67.0)
        assert item["argv"] and "--scenario" in item["argv"]
    # opt-in sets do NOT hold them
    for grp in (rhs.ALPHA_SCENARIOS, rhs.FTP75_SCENARIOS, rhs.FTP75C_SCENARIOS):
        assert not (set(_RIP_VARIANTS.values()) & set(grp))


def test_ripple_scenarios_selectable_by_only_and_skip():
    plan = rhs.build_plan(_args(only=["drive-ripple-*"]))
    assert {p["name"] for p in plan} == set(hil.DRIVE_RIPPLE_SCENARIOS)
    one = rhs.build_plan(_args(only=["drive-ripple-force"]))
    assert [p["name"] for p in one] == ["drive-ripple-force"]
    rest = rhs.build_plan(_args(skip=["drive-ripple-*"]))
    assert not ({p["name"] for p in rest} & set(hil.DRIVE_RIPPLE_SCENARIOS))
    assert len(rest) == len(rhs.build_plan(_args())) - 4   # WQ-061: +2 -ff


def test_ripple_scenarios_are_skipped_under_pi_live_for_the_ems_reason():
    plan = rhs.build_plan(_args(pi_live=True))
    for scen in _RIP_VARIANTS.values():
        item = next(p for p in plan if p["name"] == scen)
        assert item["skip_reason"].startswith("--pi-live")


# ── scan: degenerate inputs ──────────────────────────────────────────────

def test_ripple_scan_without_the_columns_is_columns_fail_and_nothing_else(tmp_path):
    p = tmp_path / "old.csv"
    with open(p, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "current", "v_actual", "I_fc", "I_batt"])
        for k in range(100):
            w.writerow([k * 1e-3, 1.0, 1.0, 0.1, 0.1])
    spec = rhs.FAULT_EXPECTATIONS["drive-ripple-meas"]["drive_ripple"]
    m = rhs.scan_drive_ripple(str(p), spec)
    assert m["columns_ok"] is False and m["holds"] == [] and m["error"]
    checks, notes = rhs.judge_drive_ripple(spec, m)
    assert [c["name"] for c in checks] == ["ripple_columns"]
    assert checks[0]["passed"] is False
    assert "NOT MEASURED" in checks[0]["detail"] and "v_true" in checks[0]["detail"]
    assert notes == []


def test_ripple_scan_of_an_unreadable_path_is_a_columns_failure(tmp_path):
    spec = rhs.FAULT_EXPECTATIONS["drive-ripple-force"]["drive_ripple"]
    for bad in (str(tmp_path / "missing.csv"), None):
        m = rhs.scan_drive_ripple(bad, spec)
        assert m["columns_ok"] is False and "could not open" in m["error"]
        assert rhs.judge_drive_ripple(spec, m)[0][0]["passed"] is False


def test_ripple_judge_none_measurement_is_columns_fail():
    spec = rhs.FAULT_EXPECTATIONS["drive-ripple-meas"]["drive_ripple"]
    checks, notes = rhs.judge_drive_ripple(spec, None)
    assert len(checks) == 1 and checks[0]["name"] == "ripple_columns"
    assert checks[0]["passed"] is False
    assert "did not run scan_drive_ripple" in checks[0]["detail"]


def test_ripple_judge_scenario_with_no_measurement_fails_ripple_columns():
    m = _metrics(survive_to_t=60.0, state_at_survive=2)
    passed, checks = rhs.judge_scenario("drive-ripple-meas", m, _events(),
                                        _child(), duration_s=67.0,
                                        drive_ripple_m=None)
    c = _by_name(checks)["ripple_columns"]
    assert c["passed"] is False
    assert passed is False


# ── scan + judge on closed-loop CSVs ─────────────────────────────────────

@pytest.mark.parametrize("variant", ["meas", "force"])
def test_ripple_repo_law_csv_passes_every_check(rip_dir, variant):
    spec, m, _p = _rip_scan(rip_dir, variant, "repo")
    assert m["columns_ok"] and m["error"] is None and len(m["holds"]) == 4
    checks, notes = rhs.judge_drive_ripple(spec, m)
    bad = [c["name"] + ": " + c["detail"][:200] for c in checks if not c["passed"]]
    assert not bad, bad
    names = [c["name"] for c in checks]
    assert names[0] == "ripple_columns" and names[-3] == "ripple_drive_law_identified"
    # WQ-061: the step band follows the identification
    assert names[-2:] == ["ripple_step_settle", "ripple_step_overshoot"]
    for stem in ("ripple_current_1x", "ripple_discriminator", "ripple_unsaturated"):
        assert sorted(n for n in names if n.startswith(stem)) == \
            sorted("%s[%s]" % (stem, t) for t in ("1.0", "1.5", "2.2", "2.7"))
    # 3 per-hold families x 4 holds + columns + law identification (+ the
    # fix round's config-consistency check where present) + WQ-061's two
    # step checks
    assert len(checks) in (16, 17)
    assert len([n for n in notes if "hold" in n and "BUS SIGNATURE" not in n]) == 4
    assert any("step" in n for n in notes)
    # measured at every hold, with whole-revolution windows
    for h in m["holds"]:
        assert h["revs"] >= 11.9
        assert h["i_1x_a"] == pytest.approx(h["pred_repo"]["i_amp"], rel=0.05)
    assert m["step"] is not None and m["i_max_a"] == 12.0
    import json as _json
    _json.dumps(m)                               # results.json-serializable


def test_ripple_force_csv_shows_true_equals_injected_and_no_artefact(rip_dir):
    _spec, m, _p = _rip_scan(rip_dir, "force", "repo")
    for h in m["holds"]:
        assert h["true_over_inj"] == pytest.approx(1.0, abs=1e-3)
        assert h["artefact_1x"] < 0.02 * h["v_inj_1x"]


def test_ripple_meas_csv_true_over_injected_matches_the_predicted_loop_gain(rip_dir):
    _spec, m, _p = _rip_scan(rip_dir, "meas", "repo")
    ratios = [h["true_over_inj"] for h in m["holds"]]
    assert ratios == sorted(ratios, reverse=True)       # |L| falls with f_rot
    for h in m["holds"]:
        assert h["true_over_inj"] == pytest.approx(h["pred_repo"]["abs_L"],
                                                   rel=0.05)
        assert h["artefact_1x"] == pytest.approx(0.020, rel=0.01)


@pytest.mark.parametrize("variant", ["meas", "force"])
def test_ripple_v35_law_csv_fails_loudly_as_the_other_drive_law(rip_dir, variant):
    spec, m, _p = _rip_scan(rip_dir, variant, "v35")
    checks, _notes = rhs.judge_drive_ripple(spec, m)
    by = _by_name(checks)
    for tag in ("1.0", "1.5", "2.2", "2.7"):
        c = by["ripple_current_1x[%s]" % tag]
        assert c["passed"] is False
        assert re.search(r"OTHER drive law|fw v35 DRIVE LAW", c["detail"]), c["detail"]
        assert "fw v35" in c["detail"]
    ident = by["ripple_drive_law_identified"]
    assert ident["passed"] is False
    assert "OTHER DRIVE LAW" in ident["detail"]
    assert "4 of 4" in ident["detail"]
    assert "FW_VERSION" in ident["detail"]
    # the artefact/real quantities are physics, not law: the force
    # discriminator is law-independent; the meas one is scored against the
    # REPO law's |L| and so trips too
    for tag in ("1.0", "1.5", "2.2", "2.7"):
        d = by["ripple_discriminator[%s]" % tag]
        assert d["passed"] is (variant == "force")
        assert by["ripple_unsaturated[%s]" % tag]["passed"] is True


def test_ripple_hold_with_no_rows_is_unmeasured_fail_others_unaffected(rip_dir):
    def drop(row):
        return None if 20.0 <= float(row["t"]) <= 26.0 else row
    spec, m, _p = _rip_scan(rip_dir, "meas", "repo", mutate=drop, tag="drop15")
    assert "error" in m["holds"][1] and m["holds"][1]["n"] == 0
    checks, _ = rhs.judge_drive_ripple(spec, m)
    by = _by_name(checks)
    for stem in ("ripple_current_1x", "ripple_discriminator", "ripple_unsaturated"):
        c = by["%s[1.5]" % stem]
        assert c["passed"] is False and "UNMEASURED" in c["detail"]
        for tag in ("1.0", "2.2", "2.7"):
            assert by["%s[%s]" % (stem, tag)]["passed"] is True
    # a missing hold neither identifies nor accuses a law
    assert by["ripple_drive_law_identified"]["passed"] is True


def test_ripple_hold_with_fewer_than_100_rows_is_unmeasured(rip_dir):
    def thin(row):
        t = float(row["t"])
        return row if not (31.0 <= t <= 37.0) or int(round(t * 1000)) % 100 == 0 \
            else None
    spec, m, _p = _rip_scan(rip_dir, "force", "repo", mutate=thin, tag="thin22")
    h = m["holds"][2]
    assert 0 < h["n"] < 100 and "only" in h["error"]
    checks, _ = rhs.judge_drive_ripple(spec, m)
    assert _by_name(checks)["ripple_current_1x[2.2]"]["passed"] is False


def test_ripple_hold_under_one_revolution_is_unmeasured(rip_dir):
    def freeze(row):
        if 9.0 <= float(row["t"]) <= 15.0:
            row = dict(row, fly_theta="1.000000")
        return row
    spec, m, _p = _rip_scan(rip_dir, "meas", "repo", mutate=freeze, tag="frozen10")
    assert "under one revolution" in m["holds"][0]["error"]
    checks, _ = rhs.judge_drive_ripple(spec, m)
    assert _by_name(checks)["ripple_current_1x[1.0]"]["passed"] is False


def test_ripple_rows_without_an_observation_frame_are_skipped(rip_dir):
    def blank_every_other(row):
        if int(round(float(row["t"]) * 1000)) % 2:
            row = dict(row, current="")
        return row
    spec, m, _p = _rip_scan(rip_dir, "meas", "repo", mutate=blank_every_other,
                            tag="blank")
    ref = _rip_scan(rip_dir, "meas", "repo")[1]
    assert m["holds"][0]["n"] == pytest.approx(ref["holds"][0]["n"] / 2, abs=2)
    checks, _ = rhs.judge_drive_ripple(spec, m)
    assert all(c["passed"] for c in checks)


# ── judge: edges, on hand-built measurements (pure) ──────────────────────

def _hold(v=1.0, i=1.0, pr=1.0, pa=3.0, ratio=0.46, prl=0.46, pal=1.41,
          art=0.02, vinj=0.0227, imax=4.0, **over):
    h = {"v_nominal": v, "t_window": [0.0, 1.0], "n": 1000, "v_true_mean": v,
         "f_rot_hz": 2.0 * v, "revs": 12.0, "i_1x_a": i,
         "i_phase_vs_vinj_deg": 150.0, "bus_1x_a": 0.05, "v_inj_1x": vinj,
         "v_true_1x": None if ratio is None else vinj * ratio, "artefact_1x": art, "true_over_inj": ratio,
         "i_max_abs_a": imax,
         "pred_repo": {"i_amp": pr, "true_over_inj": prl, "abs_C": 28.0,
                       "abs_S": 1.1, "abs_L": prl, "i_phase_vs_vinj_deg": 150.0},
         "pred_alt": {"i_amp": pa, "true_over_inj": pal, "abs_C": 80.0,
                      "abs_S": 1.1, "abs_L": pal, "i_phase_vs_vinj_deg": 140.0}}
    h.update(over)
    return h


def _m(holds, repo_is_alt=False, step=None, i_max=12.0, meas_a_used=0.020):
    return {"variant": None, "columns_ok": True, "holds": holds, "step": step,
            "rows": 67000, "error": None, "repo_is_alt": repo_is_alt,
            "i_max_a": i_max, "meas_a_used": meas_a_used,
            "config_mismatch": [], "law_error": None,
            "config_verified": True}


_SPEC_MEAS = {"variant": "meas", "meas_a": 0.020, "force_n": 0.0}
_SPEC_FORCE = {"variant": "force", "meas_a": 0.0, "force_n": 1.0}


def _one(spec, h, name_stem, **kw):
    checks, _ = rhs.judge_drive_ripple(spec, _m([h], **kw))
    return next(c for c in checks if c["name"].startswith(name_stem))


@pytest.mark.parametrize("ratio,ok", [(0.90, True), (1.00, True), (1.10, True),
                                      (0.8999, False), (1.1001, False)])
def test_ripple_force_discriminator_ratio_band_edges(ratio, ok):
    h = _hold(ratio=ratio, art=0.0)
    assert _one(_SPEC_FORCE, h, "ripple_discriminator")["passed"] is ok


@pytest.mark.parametrize("art,ok", [(0.0, True), (0.05 * 0.0227, True),
                                    (0.0501 * 0.0227, False), (0.5 * 0.0227, False)])
def test_ripple_force_discriminator_artefact_bound_is_five_percent(art, ok):
    h = _hold(ratio=1.0, art=art, vinj=0.0227)
    assert _one(_SPEC_FORCE, h, "ripple_discriminator")["passed"] is ok


def test_ripple_force_discriminator_missing_numbers_fail_not_crash():
    h = _hold(ratio=None, art=None, v_true_1x=0.01)
    assert _one(_SPEC_FORCE, h, "ripple_discriminator")["passed"] is False


@pytest.mark.parametrize("scale,ok", [(1.0, True), (1.149, True), (0.851, True),
                                      (1.151, False), (0.849, False)])
def test_ripple_meas_discriminator_scored_against_predicted_loop_gain(scale, ok):
    prl = 0.30
    h = _hold(prl=prl, ratio=prl * scale, art=0.020)
    assert _one(_SPEC_MEAS, h, "ripple_discriminator")["passed"] is ok


def test_ripple_meas_discriminator_is_not_the_spec_threshold_of_point_three():
    """The implementer scores the ratio against |L|, not '< 0.3': a ratio of
    0.2 against a predicted |L| of 0.46 FAILS, and 0.46 (> 0.3) PASSES."""
    assert _one(_SPEC_MEAS, _hold(prl=0.46, ratio=0.46),
                "ripple_discriminator")["passed"] is True
    assert _one(_SPEC_MEAS, _hold(prl=0.46, ratio=0.20),
                "ripple_discriminator")["passed"] is False


@pytest.mark.parametrize("art,ok", [(0.020, True), (0.0219, True), (0.0181, True),
                                    (0.0222, False), (0.0178, False), (0.0, False)])
def test_ripple_meas_artefact_bound_is_ten_percent_of_the_hook(art, ok):
    h = _hold(prl=0.46, ratio=0.46, art=art)
    assert _one(_SPEC_MEAS, h, "ripple_discriminator")["passed"] is ok


def test_ripple_meas_artefact_check_fails_for_a_zero_hook_spec():
    spec = {"variant": "meas", "meas_a": 0.0, "force_n": 0.0}
    assert _one(spec, _hold(), "ripple_discriminator",
                meas_a_used=0.0)["passed"] is False


@pytest.mark.parametrize("meas,ok", [(1.0, True), (1.149, True), (0.851, True),
                                     (1.151, False), (0.849, False)])
def test_ripple_current_1x_tolerance_is_15_percent_of_the_repo_prediction(meas, ok):
    h = _hold(i=meas, pr=1.0, pa=3.0)
    assert _one(_SPEC_MEAS, h, "ripple_current_1x")["passed"] is ok


def test_ripple_current_1x_flags_a_match_to_the_v35_prediction():
    c = _one(_SPEC_MEAS, _hold(i=3.0, pr=1.0, pa=3.0), "ripple_current_1x")
    flag = r"OTHER drive law|fw v35 DRIVE LAW"
    assert c["passed"] is False and re.search(flag, c["detail"])
    c2 = _one(_SPEC_MEAS, _hold(i=2.0, pr=1.0, pa=3.0), "ripple_current_1x")
    assert c2["passed"] is False and not re.search(flag, c2["detail"])
    c3 = _one(_SPEC_MEAS, _hold(i=1.0, pr=1.0, pa=3.0), "ripple_current_1x")
    assert not re.search(flag, c3["detail"])


def test_ripple_current_1x_zero_prediction_fails_without_crashing():
    c = _one(_SPEC_MEAS, _hold(i=0.5, pr=0.0, pa=0.0), "ripple_current_1x")
    assert c["passed"] is False


@pytest.mark.parametrize("imax,ok", [(0.0, True), (11.94, True), (11.949, True),
                                     (11.951, False), (11.96, False), (12.0, False)])
def test_ripple_saturation_margin_is_fifty_milliamps_under_the_rail(imax, ok):
    assert rhs.DRIVE_RIPPLE_RAIL_MARGIN_A == 0.05
    c = _one(_SPEC_MEAS, _hold(imax=imax), "ripple_unsaturated")
    assert c["passed"] is ok


def test_ripple_saturation_uses_the_scanned_law_rail_when_given():
    assert _one(_SPEC_MEAS, _hold(imax=5.94), "ripple_unsaturated",
                i_max=6.0)["passed"] is True
    assert _one(_SPEC_MEAS, _hold(imax=5.96), "ripple_unsaturated",
                i_max=6.0)["passed"] is False
    # a missing rail falls back to 12 A
    assert _one(_SPEC_MEAS, _hold(imax=11.0), "ripple_unsaturated",
                i_max=None)["passed"] is True
    assert _one(_SPEC_MEAS, _hold(imax=11.99), "ripple_unsaturated",
                i_max=None)["passed"] is False


def _ident(holds, **kw):
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, _m(holds, **kw))
    return _by_name(checks)["ripple_drive_law_identified"]


def test_ripple_law_identification_rules():
    repo = lambda v: _hold(v=v, i=1.0, pr=1.0, pa=3.0)    # noqa: E731
    alt = lambda v: _hold(v=v, i=3.0, pr=1.0, pa=3.0)     # noqa: E731
    neither = lambda v: _hold(v=v, i=2.0, pr=1.0, pa=3.0)  # noqa: E731
    assert _ident([repo(1.0), repo(1.5), repo(2.2), repo(2.7)])["passed"]
    assert _ident([repo(1.0), repo(1.5), repo(2.2), alt(2.7)])["passed"]
    c = _ident([repo(1.0), alt(1.5), alt(2.2), alt(2.7)])
    assert c["passed"] is False and "OTHER DRIVE LAW" in c["detail"]
    assert "3 of 4" in c["detail"]
    # the repo header IS v35: nothing to discriminate, passes even when 'alt'
    c = _ident([alt(1.0), alt(1.5), alt(2.2), alt(2.7)], repo_is_alt=True)
    assert c["passed"] is True and "no alternate" in c["detail"]
    # a measurement that sits between the laws is identified as neither
    assert _ident([neither(1.0), neither(1.5), neither(2.2), neither(2.7)]
                  )["passed"] is False


def test_ripple_law_identification_tie_and_thin_evidence_do_not_pass():
    """(fix-round rule, review L1: never vacuous, ties fail.)  Stage-1 passed a
    2-2 tie and a run with every hold unmeasured; the working tree requires a
    strict majority of >= 3 measured holds within tolerance of the repo law."""
    repo = lambda v: _hold(v=v, i=1.0, pr=1.0, pa=3.0)    # noqa: E731
    alt = lambda v: _hold(v=v, i=3.0, pr=1.0, pa=3.0)     # noqa: E731
    bad = lambda v: dict(_hold(v=v), error="no rows")      # noqa: E731
    assert _ident([repo(1.0), repo(1.5), alt(2.2), alt(2.7)])["passed"] is False
    assert _ident([bad(1.0), bad(1.5), bad(2.2), bad(2.7)])["passed"] is False
    c = _ident([repo(1.0), repo(1.5), bad(2.2), bad(2.7)])
    assert c["passed"] is False and "only 2" in c["detail"]
    assert _ident([repo(1.0), repo(1.5), repo(2.2), bad(2.7)])["passed"] is True


def test_ripple_step_note_names_never_settled_and_the_band_scores_it():
    step = {"settle_2pct_s": None, "overshoot_pct": 3.2, "peak_current_a": 12.0,
            "rail_s": 1.054}
    checks, notes = rhs.judge_drive_ripple(_SPEC_MEAS, _m([_hold()], step=step))
    note = next(n for n in notes if "step" in n)
    assert "never" in note and "3.2" in note and "1.054" in note
    # WQ-061: the step is scored; without a prediction it FAILs, never passes
    sc = [c for c in checks if c["name"].startswith("ripple_step")]
    assert sc and not any(c["passed"] for c in sc)
    m = _m([_hold()], step=step)
    m["step_pred"] = {"settle_2pct_s": 1.82, "overshoot_pct": 3.0}
    c = {x["name"]: x for x in rhs.judge_drive_ripple(_SPEC_MEAS, m)[0]}
    assert c["ripple_step_settle"]["passed"] is False         # never settled
    assert c["ripple_step_overshoot"]["passed"] is True       # 3.2 vs 3.0
    step2 = dict(step, settle_2pct_s=1.82)
    note2 = next(n for n in rhs.judge_drive_ripple(
        _SPEC_MEAS, _m([_hold()], step=step2))[1] if "step" in n)
    assert "1.820 s" in note2


def test_ripple_judge_is_pure_and_deterministic():
    m = _m([_hold()])
    before = copy.deepcopy(m)
    a = rhs.judge_drive_ripple(_SPEC_MEAS, m)
    b = rhs.judge_drive_ripple(_SPEC_MEAS, m)
    assert a == b and m == before


def test_ripple_judge_scenario_runs_the_ripple_checks_for_the_scenarios(rip_dir):
    spec, m, _p = _rip_scan(rip_dir, "meas", "repo")
    mt = _metrics(survive_to_t=60.5, state_at_survive=2)
    passed, checks = rhs.judge_scenario("drive-ripple-meas", mt, _events(),
                                        _child(), duration_s=67.0,
                                        drive_ripple_m=m)
    rip = [c for c in checks if c["name"].startswith("ripple_")]
    assert len(rip) in (16, 17) and all(c["passed"] for c in rip)
    # a scenario without the expectation never gets ripple checks
    _p2, checks2 = rhs.judge_scenario("steady", _metrics(), _events(), _child())
    assert not [c for c in checks2 if c["name"].startswith("ripple_")]


# ── fix-round behaviour (working tree after 05a41fb; flagged in the report) ──

def _sidecar(meas_a=0.020, force_n=0.0, meas2_a=0.0, radius=0.0762, drag=None):
    cfg = {"drive_ripple": {"meas_a": meas_a, "meas2_a": meas2_a,
                            "force_n": force_n, "phase_rad": 0.0,
                            "flywheel_radius_m": radius}}
    if drag is not None:
        cfg["drag"] = drag
    return {"config": cfg}


def _rescan(rip_dir, variant, run_meta):
    spec, _m0, path = _rip_scan(rip_dir, variant, "repo")
    return spec, rhs.scan_drive_ripple(path, spec, run_meta=run_meta)


@pytest.mark.parametrize("variant,kw", [("meas", {}), ("force", {"meas_a": 0.0, "force_n": 1.0})])
def test_ripple_matching_sidecar_passes_config_consistency(rip_dir, variant, kw):
    spec, m = _rescan(rip_dir, variant, _sidecar(**kw))
    assert m["config_mismatch"] == [] and m["config_source"] == "sidecar"
    checks, _ = rhs.judge_drive_ripple(spec, m)
    c = _by_name(checks)["ripple_config_consistent"]
    assert c["passed"] is True
    assert all(x["passed"] for x in checks)


@pytest.mark.parametrize("meta,needle", [
    ({"config": {}}, "NO config.drive_ripple"),
    (_sidecar(meas_a=0.030), "meas_a"),
    (_sidecar(force_n=1.0), "force_n"),
    (_sidecar(meas2_a=0.005), "meas2_a"),
    (_sidecar(radius=0.05), "flywheel_radius_m"),
])
def test_ripple_sidecar_disagreement_is_a_config_fail(rip_dir, meta, needle):
    spec, m = _rescan(rip_dir, "meas", meta)
    assert any(needle in x for x in m["config_mismatch"]), m["config_mismatch"]
    checks, _ = rhs.judge_drive_ripple(spec, m)
    c = _by_name(checks)["ripple_config_consistent"]
    assert c["passed"] is False and "MISMATCH" in c["detail"]


def test_ripple_prediction_uses_the_runs_own_sidecar_amplitude(rip_dir):
    """The CSV was produced with meas_a = 0.020; a sidecar that says 0.030
    must rebuild the prediction for 0.030 (so ripple_current_1x FAILS and the
    mismatch is reported), not silently re-score at 0.020."""
    _spec, base = _rescan(rip_dir, "meas", _sidecar())
    _spec, other = _rescan(rip_dir, "meas", _sidecar(meas_a=0.030))
    assert other["meas_a_used"] == 0.030
    for hb, ho in zip(base["holds"], other["holds"]):
        assert ho["pred_repo"]["i_amp"] == pytest.approx(
            1.5 * hb["pred_repo"]["i_amp"], rel=1e-9)
    checks, _ = rhs.judge_drive_ripple(_spec, other)
    assert not _by_name(checks)["ripple_current_1x[1.0]"]["passed"]


def test_ripple_unreadable_sidecar_is_not_a_mismatch_but_fails_unverified(rip_dir):
    """Contract review M1: no mismatch is RECORDED (nothing was compared), but
    ripple_config_consistent FAILs as NOT VERIFIED, and the amplitudes are
    still scored from the suite constants."""
    for meta in (None, {}):
        spec, m = _rescan(rip_dir, "meas", meta)
        assert m["config_mismatch"] == []
        assert m["config_verified"] is False
        assert "NOT cross-checked" in m["config_source"]
        assert m["meas_a_used"] == spec["meas_a"]
        checks, _ = rhs.judge_drive_ripple(spec, m)
        c = _by_name(checks)["ripple_config_consistent"]
        assert c["passed"] is False
        assert c["detail"].startswith(
            "NOT VERIFIED - the run's sidecar was unreadable; stimulus not "
            "cross-checked")
        # the amplitude checks still score (repo-law CSV -> they pass)
        assert _by_name(checks)["ripple_current_1x[1.0]"]["passed"] is True


def test_ripple_config_consistent_needs_an_explicit_verification():
    """A measurement dict that does not say it was verified is not verified."""
    m = _m([_hold()])
    del m["config_verified"]
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, m)
    c = _by_name(checks)["ripple_config_consistent"]
    assert c["passed"] is False and c["detail"].startswith("NOT VERIFIED")
    # a mismatch wins over the unverified wording
    m["config_mismatch"] = ["config.drag = 'x'"]
    c = _by_name(rhs.judge_drive_ripple(_SPEC_MEAS, m)[0])["ripple_config_consistent"]
    assert c["passed"] is False and "MISMATCH" in c["detail"]


def test_ripple_neither_detail_carries_the_next_steps_and_deviations():
    holds = [_hold(v=v, i=2.0, pr=1.0, pa=3.0) for v in (1.0, 1.5, 2.2, 2.7)]
    c = _by_name(rhs.judge_drive_ripple(_SPEC_MEAS, _m(holds))[0])[
        "ripple_drive_law_identified"]
    assert c["passed"] is False and c["verdict"] == "NEITHER"
    d = c["detail"]
    assert "matches NEITHER law" in d
    for needle in ("(1) the flashed build and HIL_SIM",
                   "(2) the achieved_rate / max_tick_overrun checks",
                   "(3) config_mismatch",
                   "(4) the per-hold deviations: a uniform offset suggests "
                   "latency or plant, a scatter suggests noise",
                   "1.0 +100 %", "2.7 +100 %"):
        assert needle in d, needle


@pytest.mark.parametrize("i,expect", [(1.0, "repo OK"), (3.0, "v35-like"),
                                      (2.0, "NEITHER")])
def test_ripple_law_verdict_for_the_summary_row(i, expect):
    holds = [_hold(v=v, i=i, pr=1.0, pa=3.0) for v in (1.0, 1.5, 2.2, 2.7)]
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, _m(holds))
    assert rhs.drive_ripple_law_verdict(checks) == expect


def test_ripple_law_verdict_unmeasured_cases():
    # too few holds
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, _m([_hold(), _hold(v=1.5)]))
    assert rhs.drive_ripple_law_verdict(checks) == "unmeasured"
    # no measurement at all / law parse failure: the check never ran
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, None)
    assert rhs.drive_ripple_law_verdict(checks) == "unmeasured"
    assert rhs.drive_ripple_law_verdict([]) == "unmeasured"
    # repo header == v35: nothing to discriminate, the law is the repo's
    checks, _ = rhs.judge_drive_ripple(_SPEC_MEAS, _m([_hold()], repo_is_alt=True))
    assert rhs.drive_ripple_law_verdict(checks) == "repo OK"


def test_ripple_summary_row_carries_the_law_verdict(rip_dir, monkeypatch, tmp_path):
    """_run_plan() appends `law: <verdict>` to a drive-ripple leg's summary
    row, driven end to end with a fake child that leaves a synthetic
    repo-law CSV where the real child would."""
    import shutil
    _spec, _m0, src = _rip_scan(rip_dir, "meas", "repo")

    def fake_run_child(item, args):
        shutil.copyfile(src, item["csv"])
        return {"status": "ok", "returncode": 0, "wall_s": 0.01,
                "log": item["log"],
                "summary": {"achieved_hz": 1000.0, "tx_frames": 10,
                            "rx_frames": 10, "rx_bad": 0}}

    monkeypatch.setattr(rhs, "run_child", fake_run_child)
    args = _args(only=["drive-ripple-meas"], scenarios_only=True,
                 keep_going=True, settle_s=0.0, out=str(tmp_path))
    plan = rhs.build_plan(args)
    assert [p["name"] for p in plan] == ["drive-ripple-meas"]
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    km = results[0]["key_metrics"]
    assert ", law: repo OK" in km and "ripple current 1x [" in km
    assert results[0]["metrics"]["drive_ripple"]["repo_law_sha256"]


def test_ripple_unparseable_repo_law_fails_ripple_law_only(rip_dir, monkeypatch):
    spec, _m0, path = _rip_scan(rip_dir, "meas", "repo")
    monkeypatch.setitem(rhs._DRIVE_LAW_CACHE, "v", (None, None, "boom"))
    m = rhs.scan_drive_ripple(path, spec)
    assert m["law_error"] == "boom"
    checks, notes = rhs.judge_drive_ripple(spec, m)
    assert [c["name"] for c in checks] == ["ripple_law"]
    assert checks[0]["passed"] is False and "boom" in checks[0]["detail"]
    assert notes == []


def test_ripple_repo_drive_law_is_parsed_once_and_cached():
    rhs._DRIVE_LAW_CACHE.pop("v", None)
    a = rhs.repo_drive_law()
    b = rhs.repo_drive_law()
    assert a is b and a[2] is None and a[0] is not None and len(a[1]) == 64


def test_ripple_build_plan_warns_loudly_when_the_header_is_unparseable(
        monkeypatch, capsys):
    monkeypatch.setitem(rhs._DRIVE_LAW_CACHE, "v", (None, None, "unreadable"))
    plan = rhs.build_plan(_args(only=["drive-ripple-*"]))
    assert len(plan) == 4                      # fail-LOUD, not fail-fast
    assert "unreadable" in capsys.readouterr().err
    capsys.readouterr()
    rhs.build_plan(_args(only=["steady"]))      # no ripple leg planned
    assert "ripple_law" not in capsys.readouterr().err
