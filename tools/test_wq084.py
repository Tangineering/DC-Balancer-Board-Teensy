#!/usr/bin/env python3
"""pytest suite for WQ-084 No-Run Leg Scoring: the applicability of
`ff_path_clean` (WQ-070) and `sd_log_opened` (WQ-068), decided from the
scenario registry (hil_plant_sim.scenario_requests_run /
scenario_reaches_idle), and the `--sd-log on` arming of a leg that never
reaches Idle (hil_plant_sim.resolve_sd_log).

Each rule has a positive case and a negative just outside it: a no-Run leg
gets no failing check, a Run leg with zero State-2 frames still FAILS
`ff_path_clean`, a logged leg that reaches Idle and whose log does not open
still FAILS `sd_log_opened`, and `scp-inrush` is not armed.

Stdlib + pytest only. Run: cd tools && python -m pytest test_wq084.py -v
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import hil_plant_sim as hil  # noqa: E402
import run_hil_suite as rhs  # noqa: E402
from test_wq068 import GOOD_SD, BASE_OK, _args  # noqa: E402

NO_RUN = {"steady", "step-load", "sag", "v-bus-sense-offset", "comm-loss",
          "drive", "bringup", "scp-inrush"}
LA_OFF = {"pi_lookahead": False, "pi_lookahead_source": "default"}
NOT_OPENED = dict(GOOD_SD, blg_name=None, error="no HL file reported")


def _scan(n_run, n_ffl18=0):
    return lambda csv_path: {"available": True, "n_frames": 100,
                             "n_run_frames": n_run, "n_ffl18": n_ffl18,
                             "first_t": 1.0 if n_ffl18 else None}


def _meta(sd_enabled=False, sd_result=None, la=True):
    cfg = dict(LA_OFF) if la else {}
    cfg["sd_log"] = {"enabled": sd_enabled}
    return {"config": cfg, "results": {"sd_log": sd_result}}


# ─────────────────────────────────────────────────────────────────────────
# 1. The registry rules
# ─────────────────────────────────────────────────────────────────────────

def test_requests_run_partitions_the_registry_exactly():
    got = {n for n, m in hil.SCENARIOS.items() if not hil.scenario_requests_run(m)}
    assert got == NO_RUN


def test_requests_run_rule_on_synthetic_metas():
    f = hil.scenario_requests_run
    assert not f(None) and not f({}) and not f({"pi_timeline": []})
    safe = [(0.5, {"mode_cmd": hil.MODE_SAFE}), (2.0, {"v_setpoint": 1.0})]
    assert not f({"pi_timeline": safe})                       # SAFE only: no Run
    assert f({"pi_timeline": safe + [(3.0, {"mode_cmd": hil.MODE_HYBRID})]})
    for mode in (hil.MODE_FC_ONLY, hil.MODE_BATT, hil.MODE_CHARGE):
        assert f({"pi_timeline": [(1.0, {"mode_cmd": mode})]})
    assert f({"ems": "simple"})
    assert not f({"ems": None, "pi_timeline": safe})


def test_reaches_idle_marks_only_scp_inrush():
    got = {n for n, m in hil.SCENARIOS.items() if not hil.scenario_reaches_idle(m)}
    assert got == {"scp-inrush"}
    assert hil.scenario_reaches_idle(None) and hil.scenario_reaches_idle({})
    assert hil.scenario_reaches_idle({"reaches_idle": True})
    assert not hil.scenario_reaches_idle({"reaches_idle": False})


# ─────────────────────────────────────────────────────────────────────────
# 2. --sd-log on arming
# ─────────────────────────────────────────────────────────────────────────

def test_scp_inrush_is_not_armed_under_sd_log_on():
    m = hil.SCENARIOS["scp-inrush"]
    for cli in ("on", "off", "scenario"):
        assert hil.resolve_sd_log(cli, m, "scp-inrush") == (False, "never-idle")
    # a scenario key asking for the log is not honoured either
    assert hil.resolve_sd_log("scenario", dict(m, sd_log=True), "scp-inrush") \
        == (False, "never-idle")


def test_legs_that_reach_idle_are_still_armed():
    # just outside the rule: no-Run legs that DO reach Idle (bringup, steady)
    for name in ("bringup", "steady", "comm-loss"):
        assert hil.resolve_sd_log("on", hil.SCENARIOS[name], name) == (True, "cli")
        assert hil.resolve_sd_log("scenario", hil.SCENARIOS[name], name) == (False, "default")


def test_ab_pair_and_scenario_mode_unchanged():
    on, off = hil.SD_LOG_AB_SCENARIO, hil.SD_LOG_AB_PARTNER
    for cli in ("on", "off", "scenario"):
        assert hil.resolve_sd_log(cli, hil.SCENARIOS[on], on) == (True, "ab-role")
        assert hil.resolve_sd_log(cli, hil.SCENARIOS[off], off) == (False, "ab-role")
    assert hil.resolve_sd_log("scenario", {"sd_log": True}, "x") == (True, "scenario")
    assert hil.resolve_sd_log("scenario", None, None) == (False, "default")


def test_suite_still_passes_sd_log_on_to_scp_inrush_child():
    """The suite forwards the flag unchanged; the child resolves the leg as not
    armed (above), so the arming rule has one home."""
    plan = rhs.build_plan(_args(only=["scp-inrush"], sd_log="on"))
    a = next(p for p in plan if p["name"] == "scp-inrush")["argv"]
    assert a[a.index("--sd-log") + 1] == "on"


# ─────────────────────────────────────────────────────────────────────────
# 3. leg_log_and_path_checks(): applicability
# ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", sorted(NO_RUN - {"drive"}))
def test_no_run_leg_gets_no_ff_path_clean(name):
    new, notes = rhs.leg_log_and_path_checks(name, _meta(), "x.csv", [],
                                             scan=_scan(0))
    assert not any(c["name"] == "ff_path_clean" for c in new)
    assert any("ff_path_clean not scored" in n for n in notes)


def test_run_leg_with_zero_state2_frames_still_fails():
    new, notes = rhs.leg_log_and_path_checks("ems-drive-cycle", _meta(), "x.csv",
                                             [], scan=_scan(0))
    c = {c["name"]: c for c in new}["ff_path_clean"]
    assert not c["passed"] and "no State-2 frame" in c["detail"]
    assert notes == []


def test_run_leg_clean_and_leaked_verdicts_unchanged():
    new, _ = rhs.leg_log_and_path_checks("ems-drive-cycle", _meta(), "x.csv", [],
                                         scan=_scan(500))
    assert new[0]["name"] == "ff_path_clean" and new[0]["passed"]
    new, _ = rhs.leg_log_and_path_checks("ems-drive-cycle", _meta(), "x.csv", [],
                                         scan=_scan(500, 3))
    assert not new[0]["passed"]


def test_ff_path_clean_absent_on_lookahead_and_pi_live_legs():
    for kw in ({"la": False},):
        new, notes = rhs.leg_log_and_path_checks("ems-drive-cycle", _meta(**kw),
                                                 "x.csv", [], scan=_scan(0))
        assert new == [] and notes == []
    new, notes = rhs.leg_log_and_path_checks("steady", _meta(), "x.csv", [],
                                             pi_live=True, scan=_scan(0))
    assert new == [] and notes == []


def test_scp_inrush_old_armed_sidecar_gets_no_sd_log_opened():
    new, notes = rhs.leg_log_and_path_checks(
        "scp-inrush", _meta(True, NOT_OPENED), "x.csv", [], scan=_scan(0))
    assert new == []
    assert any("sd_log_opened not scored" in n for n in notes)
    assert any("ff_path_clean not scored" in n for n in notes)


@pytest.mark.parametrize("name", ["bringup", "steady", "ems-drive-cycle"])
def test_logged_leg_that_reaches_idle_still_fails_when_not_opened(name):
    new, _ = rhs.leg_log_and_path_checks(name, _meta(True, NOT_OPENED, la=False),
                                         "x.csv", [])
    c = {c["name"]: c for c in new}["sd_log_opened"]
    assert not c["passed"] and "NOT OPENED" in c["detail"]
    new, _ = rhs.leg_log_and_path_checks(name, _meta(True, dict(GOOD_SD), la=False),
                                         "x.csv", [])
    assert {c["name"]: c for c in new}["sd_log_opened"]["passed"]


def test_sd_log_opened_not_duplicated():
    have = [rhs.sd_log_opened_check(dict(GOOD_SD))]
    new, _ = rhs.leg_log_and_path_checks("steady", _meta(True, NOT_OPENED, la=False),
                                         "x.csv", have)
    assert new == []


# ─────────────────────────────────────────────────────────────────────────
# 4. Through _run_plan(): verdict and notes
# ─────────────────────────────────────────────────────────────────────────

def _run_one(monkeypatch, tmp_path, name, meta, scan):
    monkeypatch.setattr(rhs, "run_child", lambda item, args: {
        "status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"], "summary": {}})
    monkeypatch.setattr(rhs, "warm_reset_count", lambda csv_path, child: ({}, "x"))
    monkeypatch.setattr(rhs, "judge_warm_resets",
                        lambda *a, **k: ({"name": "warm_resets", "passed": True, "detail": ""},
                                         None, None))
    monkeypatch.setattr(rhs, "analyze_scenario_csv",
                        lambda csv_path, survive_to_t=None: {"n_obs": 5, "rows": 5})
    monkeypatch.setattr(rhs, "analyze_events", lambda p: {})
    monkeypatch.setattr(rhs, "scan_signals", lambda *a, **k: None)
    monkeypatch.setattr(rhs, "scan_fw39", lambda *a, **k: None)
    monkeypatch.setattr(rhs, "scan_drive_ripple", lambda *a, **k: None)
    monkeypatch.setattr(rhs, "read_run_meta", lambda csv_path, launched: meta)
    monkeypatch.setattr(rhs, "child_launched_at", lambda child: 0.0)
    monkeypatch.setattr(rhs, "run_ems_strategy", lambda csv_path, child: None)
    monkeypatch.setattr(rhs, "run_eta_chg", lambda csv_path, child: None)
    monkeypatch.setattr(rhs, "scan_ff_path_clean", scan)
    monkeypatch.setattr(rhs, "judge_scenario", lambda *a, **k: (True, list(BASE_OK)))
    args = _args(only=[name], keep_going=True, settle_s=0.0, out=str(tmp_path),
                 scenarios_only=True)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    return results[0]


def test_run_plan_scp_inrush_passes_with_two_notes(monkeypatch, tmp_path):
    r = _run_one(monkeypatch, tmp_path, "scp-inrush", _meta(True, NOT_OPENED), _scan(0))
    names = [c["name"] for c in r["checks"]]
    assert "ff_path_clean" not in names and "sd_log_opened" not in names
    assert r["passed"] is True
    assert sum("WQ-084" in n for n in r["notes"]) == 2


def test_run_plan_run_leg_without_state2_still_fails(monkeypatch, tmp_path):
    r = _run_one(monkeypatch, tmp_path, "ems-drive-cycle", _meta(), _scan(0))
    c = {c["name"]: c for c in r["checks"]}["ff_path_clean"]
    assert not c["passed"] and r["passed"] is False
    assert not any("WQ-084" in n for n in r["notes"])
