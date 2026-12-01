#!/usr/bin/env python3
"""pytest suite for WQ-061 Fw39 HIL Suite Readiness: the fw v39 leg
classification and `--plan fw39`, the fw v39 legs (exact-tick,
lookahead-fallback, share-step, purge-dip and the FF-on twins), the `fw39`
expectation key (scan_fw39() / judge_fw39()), the scored step band, and the
offline FFL-18 port in tools/drive_ripple.py (simulate_profile()).

Stdlib + pytest only. Run: cd tools && python -m pytest test_hil_fw39.py -v
"""
import argparse
import csv
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import drive_ripple as dr  # noqa: E402
import hil_plant_sim as hil  # noqa: E402
import run_hil_suite as rhs  # noqa: E402

REPO = os.path.dirname(HERE)
INO = os.path.join(REPO, "teensy_controller", "teensy_controller.ino")

NEW_LEGS = ("exact-tick", "lookahead-fallback", "share-step", "purge-dip")
FF_TWINS = {"drive-ripple-meas-ff": "drive-ripple-meas",
            "drive-ripple-force-ff": "drive-ripple-force",
            "ems-drive-cycle-ff": "ems-drive-cycle"}


def _args(**kw):
    base = dict(out="/tmp/hil_report_test", only=[], skip=[],
                replay_only=False, scenarios_only=False,
                electrical_pref="hifi", teensy_ip="192.168.1.50", port=5001,
                settle_s=5.0, keep_going=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _ino():
    with open(INO, encoding="utf-8", errors="replace") as fh:
        return fh.read()


# ─────────────────────────────────────────────────────────────────────────
# 1. Classification and the plan selector
# ─────────────────────────────────────────────────────────────────────────

def test_every_scenario_is_classified_once():
    assert set(rhs.FW39_LEG_CLASS) == set(hil.SCENARIOS)
    for name, (cls, why) in rhs.FW39_LEG_CLASS.items():
        assert cls in (rhs.FW39, rhs.FW40, rhs.DROPPED), name
        assert why, name


def test_fc_charge_allowed_is_still_zero_in_the_firmware():
    # The FW40 class rests on fw v39's FC_CHARGE_ALLOWED 0 (D-143).
    assert re.search(r"#define\s+FC_CHARGE_ALLOWED\s+0\b", _ino())


def test_fw40_legs_are_the_fc_charge_requirers():
    fw40 = {n for n, (c, _) in rhs.FW39_LEG_CLASS.items() if c == rhs.FW40}
    assert fw40 == {"charge-cruise", "charge-fault", "charge-to-full",
                    "ems-soc-band", "ems-ftp75-socband", "ems-ftp75c-socband",
                    "ems-sdp-cross", "ems-sdp-braking"}
    # every FW40 leg's expectation REQUIRES the FC path: an FC_CHARGE switch
    # minimum, an edge census with a non-zero floor, or an I_charge floor
    for n in fw40:
        exp = rhs.FAULT_EXPECTATIONS[n]
        reqs = []
        for s in exp.get("signals_require") or []:
            if s.get("switch_bit") == rhs.SW_FC_CHARGE and (
                    s.get("min_ticks") or (s.get("edge_count_between")
                                           or (0,))[0] or s.get("min_rises")):
                reqs.append(s["name"])
            if s.get("column") == "I_charge" and s.get("min_value"):
                reqs.append(s["name"])
        if n == "charge-cruise":
            reqs.append("require OC_FC in the charge window")
        assert reqs, n


def test_fw39_legs_never_require_the_fc_charge_path():
    for n, (c, _) in rhs.FW39_LEG_CLASS.items():
        if c != rhs.FW39:
            continue
        for s in (rhs.FAULT_EXPECTATIONS.get(n) or {}).get("signals_require") or []:
            if s.get("switch_bit") == rhs.SW_FC_CHARGE:
                assert not s.get("min_ticks"), (n, s["name"])
                lo = (s.get("edge_count_between") or (0, 0))[0]
                assert lo == 0, (n, s["name"])


def test_plan_fw39_skips_fw40_and_dropped_with_reasons_and_no_replays():
    plan = rhs.build_plan(_args(plan="fw39"))
    assert all(p["kind"] == "scenario" for p in plan)
    assert len(plan) == len(hil.SCENARIOS)
    by = {p["name"]: p for p in plan}
    for n, (c, why) in rhs.FW39_LEG_CLASS.items():
        if c == rhs.FW40:
            assert "FW40 LEG" in by[n]["skip_reason"] and why in by[n]["skip_reason"]
        elif c == rhs.DROPPED:
            assert "DROPPED" in by[n]["skip_reason"]
    for n in NEW_LEGS + tuple(FF_TWINS):
        assert not by[n].get("skip_reason"), n


def test_plan_full_is_unchanged_in_kind_and_keeps_the_replay_half():
    plan = rhs.build_plan(_args())
    assert sum(p["kind"] == "replay" for p in plan) == len(rhs.REPLAY_SUITE)
    assert not any("--plan fw39" in (p.get("skip_reason") or "") for p in plan)


def test_plan_fw39_keeps_the_ftp75_opt_in_gates():
    plan = {p["name"]: p for p in rhs.build_plan(_args(plan="fw39"))}
    assert "LONG-CYCLE" in plan["ems-ftp75-sdp"]["skip_reason"]
    plan = {p["name"]: p for p in rhs.build_plan(_args(plan="fw39",
                                                         with_ftp75=True))}
    assert not plan["ems-ftp75-sdp"].get("skip_reason")
    assert "FW40" in plan["ems-ftp75-socband"]["skip_reason"]


@pytest.mark.parametrize("extra", [["--lookahead", "on"], ["--lookahead", "off"],
                                   ["--replay-only"]])
def test_cli_refuses_plan_fw39_combinations(extra):
    with pytest.raises(SystemExit):
        rhs.main(["--plan", "fw39", "--list"] + extra)


# ─────────────────────────────────────────────────────────────────────────
# 2. The legs in the registry
# ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("twin,base", sorted(FF_TWINS.items()))
def test_ff_twins_carry_the_parent_stimulus_unchanged(twin, base):
    a, b = dict(hil.SCENARIOS[twin]), dict(hil.SCENARIOS[base])
    assert a.pop("pi_lookahead") is True and "pi_lookahead" not in b
    a.pop("description"), b.pop("description")
    assert a == b
    # the SAME profile object (thesis W4: identical stimuli)
    assert hil.SCENARIOS[twin]["ems_v_profile"] is hil.SCENARIOS[base]["ems_v_profile"]


def test_new_legs_send_the_look_ahead_frame():
    for n in NEW_LEGS:
        assert hil.SCENARIOS[n]["pi_lookahead"] is True, n


def test_lookahead_fallback_faults_validate_and_never_put_a_late_frame_after_a_drop():
    f = hil.SCENARIOS["lookahead-fallback"]["pi_lookahead_faults"]
    assert hil.validate_la_faults(f, 0.02)
    for k in range(5000):
        dropped = (k + 1) % f["drop_every"] == 0
        nxt_late = ((k + 2) % f["late_every"] == 0
                    and (k + 2) % f["drop_every"] != 0)
        assert not (dropped and nxt_late), k
    # the fallback window lies inside the 1.5 m/s hold
    prof = hil.SCENARIOS["lookahead-fallback"]["ems_v_profile"]
    for t in (hil.LOOKAHEAD_FALLBACK_WINDOW[0] - 0.5,
              hil.LOOKAHEAD_FALLBACK_WINDOW[1] + 0.5):
        assert hil.piecewise(prof, t) == 1.5


def test_share_step_timeline_shape():
    tl = hil.SCENARIOS["share-step"]["pi_timeline"]
    cmd = hil.PiCommander(tl)
    for t in (0.0, 3.0, 5.0, 8.4, 12.0, 13.4, 18.0, 18.4, 21.4):
        cmd.tick(t)
    st = {}
    for t, f in tl:
        if t <= hil.SHARE_STEP_HOLD[0]:
            st.update(f)
    assert st["v_setpoint"] == pytest.approx(hil.SHARE_STEP_V)
    assert st["power_share_setpoint"] == hil.SHARE_STEP_FROM
    vs = [f["v_setpoint"] for t, f in tl if "v_setpoint" in f
          and hil.SHARE_STEP_RAMP[0] < t <= hil.SHARE_STEP_RAMP[1]]
    steps = [b - a for a, b in zip(vs, vs[1:])]
    assert max(steps) == pytest.approx(0.01, abs=1e-6)     # 0.5 m/s^2 x 20 ms
    share = [(t, f["power_share_setpoint"]) for t, f in tl
             if "power_share_setpoint" in f]
    assert share[-1] == (hil.SHARE_STEP_T, hil.SHARE_STEP_TO)
    assert hil.SHARE_STEP_T - hil.SHARE_STEP_HOLD[0] == pytest.approx(5.0)
    assert hil.SHARE_STEP_HOLD[1] - hil.SHARE_STEP_HOLD[0] == pytest.approx(10.0)


def test_purge_dip_override_is_sense_only_and_windowed():
    p = hil.Plant()
    for t, want in ((hil.PURGE_DIP_T - 0.001, None), (hil.PURGE_DIP_T, hil.PURGE_DIP_V),
                    (hil.PURGE_DIP_T + hil.PURGE_DIP_S - 0.001, hil.PURGE_DIP_V),
                    (hil.PURGE_DIP_T + hil.PURGE_DIP_S, None)):
        hil.apply_scenario(p, "purge-dip", t)
        assert p.v_fc_sense_override == want, t
    # the override replaces the reported V_fc and nothing else
    a, b = hil.Plant(), hil.Plant()
    b.v_fc_sense_override = 1.0
    for _ in range(5):
        ra = a.step(1e-3, None)
        rb = b.step(1e-3, None)
    assert rb["V_fc"] == 1.0 and ra["V_fc"] > 10.0
    for k in ("V_bus", "V_batt", "I_fc", "I_batt"):
        assert ra[k] == rb[k], k


def test_purge_dip_bit_band_brackets_the_dip():
    lo, hi = rhs._PURGE_BIT_TICKS
    assert lo < hil.PURGE_DIP_S * 1000.0 < hi
    assert hil.PURGE_DIP_S * 1000.0 < 1000.0          # far under the 1000 ms latch
    assert hil.PURGE_DIP_V < rhs.LIMIT_V_FC_MIN_V
    assert re.search(r"#define\s+LIMIT_V_FC_MIN\s+4\.5f", _ino())
    assert re.search(r"#define\s+UV_FC_DWELL_LATCH_MS\s+1000\.0f", _ino())


# ─────────────────────────────────────────────────────────────────────────
# 3. judge_fw39 / scan_fw39
# ─────────────────────────────────────────────────────────────────────────

def _by(checks):
    return {c["name"]: c for c in checks}


def test_judge_drive_tick_band():
    spec = rhs.FAULT_EXPECTATIONS["exact-tick"]["fw39"]
    good = {"drive_tick": {"n_changes": 6000, "span_s": 12.0,
                           "mean_period_us": 2000.0, "max_abs_current_a": 5.0},
            "lookahead": {"counts": {"frames": 1300, "sent_33": 1300},
                          "mode": True, "duration_s": 26.0}}
    c = _by(rhs.judge_fw39(spec, good))
    assert c["fw39_drive_tick"]["passed"] and c["fw39_lookahead_rate"]["passed"]
    assert c["fw39_drive_tick_wq055"]["passed"] and c["fw39_drive_tick_wq055"]["pending"]
    assert c["fw39_drive_tick_wq055"]["detail"].startswith("PENDING")
    slow = dict(good, drive_tick=dict(good["drive_tick"], mean_period_us=2272.0))
    assert not _by(rhs.judge_fw39(spec, slow))["fw39_drive_tick"]["passed"]
    rail = dict(good, drive_tick=dict(good["drive_tick"], max_abs_current_a=12.0))
    c = _by(rhs.judge_fw39(spec, rail))["fw39_drive_tick"]
    assert not c["passed"] and "REFUSED" in c["detail"]


def test_judge_lookahead_rate_clean_and_faulted():
    spec = {"lookahead_rate": rhs._fw39_la_spec()}
    base = {"mode": True, "duration_s": 20.0}
    ok = dict(base, counts={"frames": 1000, "sent_33": 1000})
    assert rhs.judge_fw39(spec, {"lookahead": ok})[0]["passed"]
    drop = dict(base, counts={"frames": 1000, "sent_33": 990, "dropped": 10})
    assert not rhs.judge_fw39(spec, {"lookahead": drop})[0]["passed"]
    off = {"mode": False, "counts": None, "duration_s": 20.0}
    assert not rhs.judge_fw39(spec, {"lookahead": off})[0]["passed"]
    fspec = {"lookahead_rate": rhs._fw39_la_spec(faulted=True)}
    assert rhs.judge_fw39(fspec, {"lookahead": dict(
        base, counts={"frames": 1000, "sent_33": 790, "sent_22": 200,
                      "dropped": 10, "late": 5})})[0]["passed"]
    slow = dict(base, counts={"frames": 900, "sent_33": 900})
    assert not rhs.judge_fw39(spec, {"lookahead": slow})[0]["passed"]


def test_judge_missing_scan_fails():
    spec = rhs.FAULT_EXPECTATIONS["exact-tick"]["fw39"]
    assert not rhs.judge_fw39(spec, {"error": "x"})[0]["passed"]


def _write_csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "state", "current"])
        for r in rows:
            w.writerow(r)


def test_scan_fw39_counts_changes_and_steps(tmp_path):
    rows = []
    for k in range(20000):
        t = k * 1e-3
        cur = 3.0 + 0.001 * (k // 2) if t < 15.0 else 3.0   # changes every 2 ms
        if 12.4 < t < 12.6:
            cur += 0.5                                     # a 0.5 A step pair
        rows.append((round(t, 3), 2, cur))
    rows.append((20.0, 2, ""))                              # no frame: skipped
    p = str(tmp_path / "x.csv")
    _write_csv(p, rows)
    spec = {"drive_tick": {"t_window": (2.0, 14.0)},
            "no_step": [{"name": "a", "t_window": (12.0, 13.0),
                         "max_delta_a": 0.1},
                        {"name": "b", "t_window": (5.0, 6.0),
                         "max_delta_a": 0.1}]}
    m = rhs.scan_fw39(p, spec)
    d = m["drive_tick"]
    assert d["mean_period_us"] == pytest.approx(2000.0, rel=1e-3)
    by = {x["name"]: x for x in m["no_step"]}
    assert by["a"]["max_delta_a"] == pytest.approx(0.5, abs=0.002)
    assert by["b"]["max_delta_a"] == pytest.approx(0.001, abs=1e-9)
    c = _by(rhs.judge_fw39(spec, m))
    assert not c["a"]["passed"] and c["b"]["passed"]


# ─────────────────────────────────────────────────────────────────────────
# 4. The FFL-18 port and the step band
# ─────────────────────────────────────────────────────────────────────────

def test_ff_constants_parse_from_the_generated_header():
    ff = dr.load_drive_ff_constants()
    assert ff["A_MAX"] == 2.0 and ff["T_SP_S"] == 0.02 and ff["X_HOLD"] == 2.0
    assert ff["X_INC"] == pytest.approx(0.1) and ff["TAU_REF_S"] == ff["TS_S"]
    assert ff["M_EFF"] == pytest.approx(hil.M_EFF, rel=1e-6)


def test_encoder_constants_match_the_firmware():
    src = _ino()
    assert re.search(r"#define\s+ENC_PERIOD_AVG_N\s+%d\b" % dr.ENC_PERIOD_AVG_N, src)
    assert re.search(r"#define\s+ENCODER_SLOTS_PER_REV\s+90\.0f", src)
    assert re.search(r"constexpr\s+int\s+DRIVE_FF_LA_N\s*=\s*%d;" % dr.DRIVE_FF_LA_N, src)
    ff = dr.load_drive_ff_constants()
    # Td_est 4.0 ms at 2 m/s and 8.0 ms at 1 m/s (.ino comment): 2 and 4 ticks
    assert dr.ff_error_delay_ticks(2.0, ff) == 2
    assert dr.ff_error_delay_ticks(1.0, ff) == 4
    assert dr.ff_error_delay_ticks(0.0, ff) == ff["DELAY_MAX_TICKS"]


def test_feedback_path_matches_simulate_hold():
    c = dr.repo_drive_coeffs()
    a = dr.predict_step(c, lookahead=False, a_meas=0.020)
    prof = lambda t: 0.0 if t < 1.0 else 2.0       # noqa: E731
    o = dr.simulate_hold(c, prof, duration_s=7.0, a_meas=0.020, v0=0.0,
                         seed_dc=False)
    b = dr.step_metrics(o["t"], o["v_true"], o["current"], 1.0, 2.0,
                        c["I_MAX"], t_end=7.0)
    assert a["settle_2pct_s"] == pytest.approx(b["settle_2pct_s"], abs=0.005)
    assert a["overshoot_pct"] == pytest.approx(b["overshoot_pct"], abs=0.1)


def test_step_predictions_pin():
    # WQ-061 record (docs/HIL_SCENARIOS.md section 12): FEEDBACK 1.820 s /
    # 8.67 % (meas), 1.835 s / 9.09 % (force); FFL-18 1.225 s / 1.67 %,
    # 1.235 s / 1.57 %.
    c = dr.repo_drive_coeffs()
    fb_m = dr.predict_step(c, lookahead=False, a_meas=0.020)
    fb_f = dr.predict_step(c, lookahead=False, f_rip=1.0)
    ff_m = dr.predict_step(c, lookahead=True, a_meas=0.020)
    ff_f = dr.predict_step(c, lookahead=True, f_rip=1.0)
    assert fb_m["settle_2pct_s"] == pytest.approx(1.820, abs=0.01)
    assert fb_m["overshoot_pct"] == pytest.approx(8.67, abs=0.1)
    assert fb_f["settle_2pct_s"] == pytest.approx(1.835, abs=0.01)
    assert fb_f["overshoot_pct"] == pytest.approx(9.09, abs=0.1)
    assert ff_m["settle_2pct_s"] == pytest.approx(1.225, abs=0.01)
    assert ff_m["overshoot_pct"] == pytest.approx(1.67, abs=0.1)
    assert ff_f["settle_2pct_s"] == pytest.approx(1.235, abs=0.01)
    assert ff_f["overshoot_pct"] == pytest.approx(1.57, abs=0.1)


def test_ffl18_ramp_tracks_with_zero_phase_error_and_no_hold():
    c = dr.repo_drive_coeffs()
    prof = lambda t: 0.0 if t < 1.0 else min(1.5, 0.5 * (t - 1.0))   # noqa: E731
    o = dr.simulate_profile(c, prof, 6.0, lookahead=True)
    assert max(abs(x) for x in o["ph_err_at_frames"]) < 1e-9
    assert o["ticks_at_hold"] == 0
    assert max(o["i_ff"]) > 0.0


def test_drop_then_late_exhausts_the_look_ahead_horizon():
    # A drop followed by a late frame is a 48 ms gap, past the 40 ms the two
    # look-ahead frames cover: the clock reaches X_HOLD and the feedforward
    # dips by about M_EFF * a / K_F. This is why lookahead-fallback uses
    # late_every 5 with drop_every 10.
    c = dr.repo_drive_coeffs()
    meta = hil.SCENARIOS["lookahead-fallback"]
    prof = lambda t: hil.piecewise(meta["ems_v_profile"], t)          # noqa: E731

    def jump(o, t0, t1):
        best, prev = 0.0, None
        for t, i in zip(o["t"], o["current"]):
            if t0 <= t <= t1:
                if prev is not None:
                    best = max(best, abs(i - prev))
                prev = i
        return best
    bad = dr.simulate_profile(c, prof, 7.0, lookahead=True, drop_every=10,
                              late_every=7, late_ms=8.0)
    good = dr.simulate_profile(c, prof, 7.0, lookahead=True, drop_every=10,
                               late_every=5, late_ms=8.0)
    assert jump(bad, 3.5, 6.0) > 2.0
    assert jump(good, 3.5, 6.0) < rhs._LA_FB_RAMP_MAX_A


def test_lookahead_fallback_bounds_hold_on_the_model():
    c = dr.repo_drive_coeffs()
    meta = hil.SCENARIOS["lookahead-fallback"]
    f = meta["pi_lookahead_faults"]
    prof = lambda t: hil.piecewise(meta["ems_v_profile"], t)          # noqa: E731
    o = dr.simulate_profile(
        c, prof, 22.0, lookahead=True, drop_every=f["drop_every"],
        late_every=f["late_every"], late_ms=f["late_ms"],
        fallback=(f["fallback_from_s"], f["fallback_until_s"]))
    exp = rhs.FAULT_EXPECTATIONS["lookahead-fallback"]["fw39"]["no_step"]
    for ns in exp:
        t0, t1 = ns["t_window"]
        rows = [(t, i) for t, i in zip(o["t"], o["current"]) if t0 <= t <= t1]
        mx = max(abs(b[1] - a[1]) for a, b in zip(rows, rows[1:]))
        assert mx <= 0.5 * ns["max_delta_a"], (ns["name"], mx)


def test_exact_tick_model_changes_every_tick():
    c = dr.repo_drive_coeffs()
    meta = hil.SCENARIOS["exact-tick"]
    prof = lambda t: hil.piecewise(meta["ems_v_profile"], t)          # noqa: E731
    o = dr.simulate_profile(c, prof, 21.0, lookahead=True,
                            a_meas=meta["drive_ripple"]["meas_a"])
    w0, w1 = hil.EXACT_TICK_WINDOW
    n, prev = 0, None
    for t, i in zip(o["t"], o["current"]):
        if w0 <= t <= w1:
            if prev is not None and i != prev:
                n += 1
            prev = i
    assert n == pytest.approx((w1 - w0) / 0.002, abs=2)
    assert max(abs(x) for x in o["current"]) < 11.95


# ─────────────────────────────────────────────────────────────────────────
# 5. The look-ahead frame cadence (deadline grid, WQ-061)
# ─────────────────────────────────────────────────────────────────────────

def _count_frames(cmd, seconds, phase=0.00037):
    n = 0
    for k in range(int(seconds * 1000)):
        # wall-clock host ticks: 1 ms apart with a fixed sub-tick phase
        if cmd.tick(k * 0.001 + phase) is not None:
            n += 1
        cmd.release_late(k * 0.001 + phase)
    return n


def test_lookahead_cadence_is_exactly_50_hz_on_wall_ticks():
    tl = [(0.0, {"mode_cmd": hil.MODE_HYBRID, "v_setpoint": 1.0})]
    n = _count_frames(hil.PiCommander(tl, lookahead=True), 20.0)
    assert abs(n - 1000) <= 1
    # WQ-066: the 22-byte stream is on the same grid
    n22 = _count_frames(hil.PiCommander(tl), 20.0)
    assert abs(n22 - 1000) <= 1


def test_22_byte_cadence_reanchors_after_a_gap():
    """WQ-066: the 22-byte stream re-anchors after a gap (stall / comm-loss)
    without a catch-up burst, like the look-ahead stream."""
    tl = [(0.0, {"mode_cmd": hil.MODE_HYBRID})]
    cmd = hil.PiCommander(tl)
    times = []
    for k in range(3000):
        t = k * 0.001 + 0.00037
        if 1.0 <= t < 2.0:
            continue
        if cmd.tick(t) is not None:
            times.append(t)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert sum(g > 0.5 for g in gaps) == 1
    assert min(gaps) >= 0.0189


def test_lookahead_cadence_reanchors_after_a_gap():
    tl = [(0.0, {"mode_cmd": hil.MODE_HYBRID})]
    cmd = hil.PiCommander(tl, lookahead=True)
    times = []
    for k in range(3000):
        t = k * 0.001
        if 1.0 <= t < 2.0:
            continue                       # the commander is not ticked
        if cmd.tick(t) is not None:
            times.append(t)
    gaps = [b - a for a, b in zip(times, times[1:])]
    # one long gap, no burst afterwards
    assert sum(g > 0.5 for g in gaps) == 1
    assert min(gaps) >= 0.0189


# ─────────────────────────────────────────────────────────────────────────
# WQ-065 Fw39 Pending Check Wiring: the route finding
# ─────────────────────────────────────────────────────────────────────────
# The three checks stay PENDING because no BLG v10 log can cover a Run leg on
# the committed firmware. These tests pin the firmware facts the finding rests
# on, so a firmware change that opens a State-2 log path (or moves FFL-18 into
# State 98) fails here and sends the reader back to the pending records.

_PENDING_NAMES = ("fw39_drive_tick_wq055", "fw39_ff_phase_error",
                  "fw39_lookahead_rx_rate")


def _function_body(src, signature):
    """Text of the top-level function opened by `signature` (column 0) up to
    its closing brace at column 0."""
    i = src.index("\n" + signature) + 1
    j = src.index("\n}\n", i)
    return src[i:j + 2]


def _strip_comments(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def test_wq065_bench_log_is_sampled_only_in_state_98():
    # WQ-068 re-pin (D-136). Old: exactly ONE call site (doState98), counted with
    # r"^\s*logSampleTick\(\);" -- a regex that misses a guarded call such as
    # "if (logRunOwned && logActive) logSampleTick();", so it passed vacuously
    # once runLogTick() gained its call. New: exactly TWO call sites in code
    # (comments stripped, the "void logSampleTick();" prototype excluded): doState98()
    # and runLogTick(), the latter guarded by the Run-log ownership and never
    # reached in State 98.
    src = _strip_comments(_ino())
    calls = [m.start() for m in re.finditer(r"(?<!void )\blogSampleTick\(\)\s*;",
                                            src)]
    assert len(calls) == 2, "logSampleTick() call sites changed: revisit WQ-068"
    body = _function_body(src, "void doState98() {")
    assert "logSampleTick();" in body
    rl_body = _function_body(src, "void runLogTick() {")
    assert len(re.findall(r"\blogSampleTick\(\)\s*;", rl_body)) == 1
    assert re.search(r"if\s*\(\s*logRunOwned\s*&&\s*logActive\s*\)\s*logSampleTick\(\)\s*;",
                     rl_body)
    # runLogTick() leaves State 98 before it can sample (State 98 samples itself)
    assert rl_body.index("mainState == 98") < rl_body.index("logSampleTick();")
    assert "return;" in rl_body[rl_body.index("mainState == 98"):
                                rl_body.index("logSampleTick();")]
    # loop() calls runLogTick() once and never samples itself
    loop_body = _function_body(src, "void loop() {")
    assert "logDrainTick();" in loop_body
    assert loop_body.count("runLogTick();") == 1
    assert "logSampleTick();" not in loop_body
    assert loop_body.index("runLogTick();") < loop_body.index("logDrainTick();")
    for st in ("void doState1() {", "void doState2() {"):
        assert "logSampleTick" not in _function_body(src, st), st


def test_wq065_ffl18_is_off_in_state_98():
    # A State-98 'D'/'Y' log runs the fw v38 law: no D-623 phase error to score.
    assert re.search(r"driveFfLa_laSeen\s*&&\s*mainState\s*!=\s*98;", _ino())


def test_wq065_pending_records_stay_pending_and_name_the_route():
    seen = set()
    for name, spec in rhs.FAULT_EXPECTATIONS.items():
        fw = spec.get("fw39") if isinstance(spec, dict) else None
        if not isinstance(fw, dict):
            continue
        for pd in fw.get("pending", []):
            seen.add(pd["name"])
            # WQ-068 re-pin (D-136). Old: "WQ-065 finding" and "BLG v10 is no
            # route" in the needs text. New: the route text now says the checks
            # are scored from the 65-byte frame and stay PENDING only on the
            # pre-WQ-068 18-byte frame.
            assert "WQ-068" in pd["needs"], (name, pd["name"])
            assert "65-byte observation frame" in pd["needs"]
            assert "18-byte frame" in pd["needs"]
    assert seen == set(_PENDING_NAMES)
    spec = rhs.FAULT_EXPECTATIONS["exact-tick"]["fw39"]
    good = {"drive_tick": {"n_changes": 6000, "span_s": 12.0,
                           "mean_period_us": 2000.0, "max_abs_current_a": 5.0},
            "lookahead": {"counts": {"frames": 1300, "sent_33": 1300},
                          "mode": True, "duration_s": 26.0}}
    for c in rhs.judge_fw39(spec, good):
        if c["name"] in _PENDING_NAMES:
            assert c["passed"] and c["pending"]
            assert c["detail"].startswith("PENDING (not scored)")
