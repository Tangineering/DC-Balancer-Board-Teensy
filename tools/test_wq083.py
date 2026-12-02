#!/usr/bin/env python3
"""pytest suite for WQ-083 Lookahead Fallback Ramp Leg: the
`lookahead-fallback-ramp` stimulus (hil_plant_sim), its registration and
checks (run_hil_suite: `la_fallback_bits`, the no-step bound), the WQ-073
a_ref-hold model in drive_ripple.simulate_profile(), and the card-log
`ff_a_ref` score (hil_sd_log.score_aref_hold()).

The registry and check tests sit beside the `lookahead-fallback` tests of
test_hil_fw39.py and test_hil_lookahead.py. Every check gets a PASS case and
FAIL cases with the negative placed just outside each bound.

Stdlib + pytest only. Run: cd tools && python -m pytest test_wq083.py -v
"""
import argparse
import csv
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import drive_ripple as dr  # noqa: E402
import hil_plant_sim as hil  # noqa: E402
import hil_sd_log as hsl  # noqa: E402
import run_hil_suite as rhs  # noqa: E402

LEG = "lookahead-fallback-ramp"
META = hil.SCENARIOS[LEG]
PROF = META["ems_v_profile"]
W0, W1 = hil.LA_FALLBACK_RAMP_WINDOW
R0, R1 = hil.LA_FALLBACK_RAMP_SPAN
TZ = hil.LA_FALLBACK_RAMP_ZERO_T
SPEC = rhs.FAULT_EXPECTATIONS[LEG]["fw39"]
BITS_SPEC = SPEC["la_fallback_bits"]
NS = SPEC["no_step"][0]


def _args(**kw):
    base = dict(out="/tmp/hil_report_test", only=[], skip=[],
                replay_only=False, scenarios_only=False,
                electrical_pref="hifi", teensy_ip="192.168.1.50", port=5001,
                settle_s=5.0, keep_going=False)
    base.update(kw)
    return argparse.Namespace(**base)


# ─────────────────────────────────────────────────────────────────────────
# 1. The stimulus shape: one assertion per boundary
# ─────────────────────────────────────────────────────────────────────────

def test_ramp_starts_from_standstill_at_the_ramp_start():
    assert hil.piecewise(PROF, R0) == 0.0


def test_ramp_rate_is_half_a_metre_per_second_squared():
    assert (hil.LA_FALLBACK_RAMP_V / (R1 - R0)) == pytest.approx(0.5)


def test_ramp_reaches_the_hold_speed_at_the_ramp_end():
    assert hil.piecewise(PROF, R1) == pytest.approx(hil.LA_FALLBACK_RAMP_V)
    assert hil.LA_FALLBACK_RAMP_V == 2.0


def test_window_starts_mid_ramp():
    assert R0 < W0 < R1
    assert 0.0 < hil.piecewise(PROF, W0) < hil.LA_FALLBACK_RAMP_V


def test_window_ends_after_the_ramp():
    assert W1 > R1
    assert hil.piecewise(PROF, W1) == pytest.approx(hil.LA_FALLBACK_RAMP_V)


def test_hold_lasts_to_the_zero_cutoff():
    assert hil.piecewise(PROF, TZ) == pytest.approx(hil.LA_FALLBACK_RAMP_V)
    assert hil.piecewise(PROF, TZ + 0.001) == 0.0
    assert TZ > W1


def test_run_exit_after_the_cutoff_and_before_the_end():
    assert TZ < META["ems_run_exit_s"] == hil.LA_FALLBACK_RAMP_EXIT_T
    assert META["ems_run_exit_s"] < META["duration_s"]


def test_leg_sends_look_ahead_with_only_the_fallback_fault():
    assert META["pi_lookahead"] is True and META["ems"] == "hold-5050"
    f = META["pi_lookahead_faults"]
    assert f == {"fallback_from_s": W0, "fallback_until_s": W1}
    assert hil.validate_la_faults(f, 0.02) == f


def _stream():
    """The simulator's own commander ticked at 1 ms, as main() does."""
    cmd = hil.PiCommander(None, policy=hil.EMS_STRATEGIES["hold-5050"],
                          policy_name="hold-5050", lookahead=True,
                          v_profile=PROF, la_faults=META["pi_lookahead_faults"])
    out = []
    for ms in range(0, int(META["duration_s"] * 1000) + 1):
        t = ms / 1000.0
        fb = (lambda t=t: {"t": t, "v_profile": hil.piecewise(PROF, t),
                           "ems_run_exit_s": META["ems_run_exit_s"]})
        late = cmd.release_late(t)
        if late is not None:
            out.append((t, late))
        p = cmd.tick(t, fb)
        if p is not None:
            out.append((t, p))
    return out


def test_stream_22_byte_frames_are_exactly_the_window():
    out = _stream()
    n22 = [t for t, p in out if len(p) == 22]
    n33 = [t for t, p in out if len(p) == 33]
    assert len(n22) == 200                                  # 4.0 s / 20 ms
    assert min(n22) == pytest.approx(W0)
    assert max(n22) == pytest.approx(W1 - 0.02)
    assert max(t for t in n33 if t < W0) == pytest.approx(W0 - 0.02)
    assert min(t for t in n33 if t > W0) == pytest.approx(W1)
    # no drop and no late frame: one packet per 20 ms frame
    assert len(out) == int(META["duration_s"] / 0.02) + 1


def test_first_22_byte_frame_is_on_the_ramp():
    out = _stream()
    t, p = next((t, p) for t, p in out if len(p) == 22)
    (v0,) = struct.unpack_from("<f", p, 7)
    assert 0.9 < v0 < 1.1


# ─────────────────────────────────────────────────────────────────────────
# 2. Registration
# ─────────────────────────────────────────────────────────────────────────

def test_leg_is_a_fw39_leg_and_runs_in_the_fw39_plan():
    assert rhs.FW39_LEG_CLASS[LEG][0] == rhs.FW39
    plan = {p["name"]: p for p in rhs.build_plan(_args(plan="fw39"))}
    assert not plan[LEG].get("skip_reason")
    assert plan[LEG]["duration_s"] == 20.0


def test_only_selects_the_leg_alone():
    plan = rhs.build_plan(_args(plan="fw39", only=[LEG]))
    run = [p for p in plan if not p.get("skip_reason")]
    assert [p["name"] for p in run] == [LEG]


def test_expectation_is_clean_and_survives_to_the_hold():
    exp = rhs.FAULT_EXPECTATIONS[LEG]
    assert exp["allow_only"] == 0
    assert exp["survive_to"]["states"] == {2}
    assert W1 < exp["survive_to"]["t"] < TZ


def test_expectation_windows_follow_the_stimulus():
    assert BITS_SPEC["window"] == (W0, W1)
    assert BITS_SPEC["path_until_s"] == TZ
    assert BITS_SPEC["clear_within_s"] == pytest.approx(3 * 0.02 + 0.02)
    assert NS["t_window"][0] == pytest.approx(W0 + rhs.LA_FB_RAMP_RECOVER_S)
    assert NS["t_window"][1] == pytest.approx(W1 + 0.5)
    assert NS["provisional_note"]


# ─────────────────────────────────────────────────────────────────────────
# 3. The model: the bound with the WQ-073 hold, and the FINDING A swing
# ─────────────────────────────────────────────────────────────────────────

def _prof(t):
    return hil.piecewise(PROF, t)


def _max_step(o, t0, t1):
    best, prev = 0.0, None
    for t, i in zip(o["t"], o["current"]):
        if t0 <= t <= t1:
            if prev is not None:
                best = max(best, abs(i - prev))
            prev = i
    return best


@pytest.fixture(scope="module")
def model_runs():
    c = dr.repo_drive_coeffs()
    held = dr.simulate_profile(c, _prof, TZ + 1.0, lookahead=True,
                               fallback=(W0, W1), la_fallback_clear=3)
    old = dr.simulate_profile(c, _prof, TZ + 1.0, lookahead=True,
                              fallback=(W0, W1))
    return held, old


def test_model_bound_holds_with_the_a_ref_hold(model_runs):
    held, _ = model_runs
    mx = _max_step(held, *NS["t_window"])
    assert mx <= 0.5 * NS["max_delta_a"], mx


def test_model_finding_a_swing_is_excluded_without_the_clear(model_runs):
    _, old = model_runs
    mx = _max_step(old, *NS["t_window"])
    assert mx > 10.0 * NS["max_delta_a"], mx


def test_model_first_two_frames_still_pulse(model_runs):
    held, _ = model_runs
    assert _max_step(held, W0, W0 + rhs.LA_FB_RAMP_RECOVER_S) > 5.0


def test_model_clear_lands_on_the_third_22_byte_frame(model_runs):
    held, _ = model_runs
    assert len(held["la_clear_t"]) == 1
    tc = held["la_clear_t"][0]
    assert W0 + 0.04 <= tc <= W0 + BITS_SPEC["clear_within_s"]


def test_model_a_ref_held_to_the_cutoff_and_ffl18_kept(model_runs):
    held, _ = model_runs
    tc = held["la_clear_t"][0]
    span = [(t, a, p, la) for t, a, p, la in zip(held["t"], held["a_ref"],
                                                  held["path_ff"], held["la_seen"])
            if tc + 0.003 <= t < TZ]
    assert span and all(a == 0.0 for _, a, _, _ in span)
    assert all(p for _, _, p, _ in span)
    # the latch is re-earned by the 33-byte frames after the window
    assert any(la for t, _, _, la in span if t > W1 + 0.01)
    # and a_ref is not trivially zero: the ramp before the window drives it
    pre = [a for t, a in zip(held["t"], held["a_ref"]) if R0 + 1.0 <= t < W0]
    assert max(abs(a) for a in pre) > 0.4


def test_model_default_is_the_pre_wq073_firmware(model_runs):
    _, old = model_runs
    assert "la_seen" not in old and "a_ref" not in old


# ─────────────────────────────────────────────────────────────────────────
# 4. `la_fallback_bits` on synthetic frames
# ─────────────────────────────────────────────────────────────────────────

BITS_ON = 0x1F       # path, enable, seen, laSeen, build FF
BITS_CLR = 0x17      # bit3 (laSeen) clear


def _frames(tc=W0 + 0.042, reearn=W1 + 0.002, set_at=(), path_off_at=(),
            state2=(3.0, 17.0), current=None, tail=True):
    """[(t, state, current, board_us, ff_bits)] at 1 kHz, one frame per row."""
    rows = []
    tc = None if tc is None else round(tc, 3)        # on the 1 ms row grid
    reearn = round(reearn, 3)
    for k in range(0, 20000):
        t = round(k * 1e-3, 3)
        st = 2 if state2[0] <= t < state2[1] else 1
        if tc is not None and tc <= t < reearn:
            bits = BITS_CLR
        else:
            bits = BITS_ON
        if any(abs(t - s) < 5e-4 for s in set_at):
            bits = BITS_ON
        if any(abs(t - s) < 5e-4 for s in path_off_at):
            bits &= ~0x01
        cur = current(t) if current else 1.0 + 0.0001 * k
        rows.append((t, st, cur, 1000 + k * 1000 if tail else None, bits))
    return rows


def _write(path, rows, tail=True):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        if tail:
            w.writerow(["t", "state", "current", "board_us", "ff_bits"])
            for r in rows:
                w.writerow(r)
        else:
            w.writerow(["t", "state", "current"])
            for r in rows:
                w.writerow(r[:3])


def _judge(tmp_path, **kw):
    tail = kw.pop("tail", True)
    p = str(tmp_path / "x.csv")
    _write(p, _frames(**kw), tail=tail)
    m = rhs.scan_fw39(p, {"la_fallback_bits": BITS_SPEC, "no_step": [NS]})
    return {c["name"]: c for c in rhs.judge_fw39(
        {"la_fallback_bits": BITS_SPEC, "no_step": [NS]}, m)}, m


def test_bits_pass_on_the_expected_shape(tmp_path):
    c, m = _judge(tmp_path)
    for n in ("la_fallback_latch_clears", "la_fallback_latch_stays_clear",
              "la_fallback_ffl18_kept", NS["name"]):
        assert c[n]["passed"], (n, c[n]["detail"])
    tr = m["la_fallback_bits"]["transitions"]
    assert tr[0] == (pytest.approx(W0 + 0.042), BITS_ON, BITS_CLR)
    assert tr[1] == (pytest.approx(W1 + 0.002), BITS_CLR, BITS_ON)
    assert "0x1F->0x17" in c["la_fallback_latch_clears"]["detail"]


def test_clear_just_inside_the_clear_bound_passes(tmp_path):
    c, _ = _judge(tmp_path, tc=W0 + 0.080)
    assert c["la_fallback_latch_clears"]["passed"]


def test_clear_just_outside_the_clear_bound_fails(tmp_path):
    c, _ = _judge(tmp_path, tc=W0 + 0.081)
    assert not c["la_fallback_latch_clears"]["passed"]


def test_clear_before_the_window_fails(tmp_path):
    # the latch was already clear on the last frame before the window
    c, _ = _judge(tmp_path, tc=W0 - 0.001)
    assert not c["la_fallback_latch_clears"]["passed"]
    assert "NOT set" in c["la_fallback_latch_clears"]["detail"]


def test_no_clear_fails_both_latch_checks(tmp_path):
    c, _ = _judge(tmp_path, tc=None)
    assert not c["la_fallback_latch_clears"]["passed"]
    assert not c["la_fallback_latch_stays_clear"]["passed"]


def test_latch_set_just_inside_the_window_end_fails(tmp_path):
    c, _ = _judge(tmp_path, set_at=(W1 - 0.001,))
    assert not c["la_fallback_latch_stays_clear"]["passed"]
    assert "first set again" in c["la_fallback_latch_stays_clear"]["detail"]


def test_latch_set_at_the_window_end_passes(tmp_path):
    # the 33-byte frame due at W1 re-earns it: outside the scored span
    c, _ = _judge(tmp_path, reearn=W1)
    assert c["la_fallback_latch_stays_clear"]["passed"]


def test_path_off_just_before_the_cutoff_fails(tmp_path):
    c, _ = _judge(tmp_path, path_off_at=(TZ - 0.001,))
    assert not c["la_fallback_ffl18_kept"]["passed"]


def test_path_off_at_the_cutoff_passes(tmp_path):
    c, _ = _judge(tmp_path, path_off_at=(TZ,))
    assert c["la_fallback_ffl18_kept"]["passed"]


def test_path_off_just_inside_the_window_start_fails(tmp_path):
    c, _ = _judge(tmp_path, path_off_at=(W0,))
    assert not c["la_fallback_ffl18_kept"]["passed"]


def test_path_off_just_before_the_window_start_passes(tmp_path):
    c, _ = _judge(tmp_path, path_off_at=(W0 - 0.001,))
    assert c["la_fallback_ffl18_kept"]["passed"]


def test_bits_without_a_frame_tail_are_not_measured(tmp_path):
    c, _ = _judge(tmp_path, tail=False)
    for n in ("la_fallback_latch_clears", "la_fallback_latch_stays_clear",
              "la_fallback_ffl18_kept"):
        assert not c[n]["passed"] and c[n]["detail"].startswith("NOT MEASURED")


# ─────────────────────────────────────────────────────────────────────────
# 5. The no-step bound on synthetic frames
# ─────────────────────────────────────────────────────────────────────────

def _step_current(t_step, amp):
    return lambda t: 2.0 + (amp if t >= t_step else 0.0)


def test_pulse_just_before_the_scored_span_passes_and_is_reported(tmp_path):
    t0 = NS["t_window"][0]
    c, m = _judge(tmp_path, current=lambda t: 2.0 + (9.0 if W0 + 0.02 <= t < t0 - 0.001 else 0.0))
    assert c[NS["name"]]["passed"]
    assert m["la_fallback_bits"]["pulse_max_delta_a"] == pytest.approx(9.0)
    assert "9.0000 A" in c["la_fallback_latch_clears"]["detail"]


def test_step_just_above_the_bound_inside_the_span_fails(tmp_path):
    c, _ = _judge(tmp_path, current=_step_current(7.0, NS["max_delta_a"] + 0.01))
    assert not c[NS["name"]]["passed"]


def test_step_just_below_the_bound_inside_the_span_passes(tmp_path):
    c, _ = _judge(tmp_path, current=_step_current(7.0, NS["max_delta_a"] - 0.01))
    assert c[NS["name"]]["passed"]


def test_step_just_after_the_span_passes(tmp_path):
    c, _ = _judge(tmp_path, current=_step_current(NS["t_window"][1] + 0.002, 5.0))
    assert c[NS["name"]]["passed"]


def test_step_at_the_span_end_fails(tmp_path):
    c, _ = _judge(tmp_path, current=_step_current(NS["t_window"][1], 5.0))
    assert not c[NS["name"]]["passed"]


def test_no_step_detail_carries_the_provisional_note(tmp_path):
    c, _ = _judge(tmp_path)
    assert "[PROVISIONAL: first registration (WQ-083)" in c[NS["name"]]["detail"]
    assert c[NS["name"]]["detail"].count("PROVISIONAL") == 1


def test_no_step_without_a_note_keeps_the_generic_qualifier():
    spec = {"no_step": [dict(NS, provisional_note=None)]}
    m = {"no_step": [{"name": NS["name"], "n_rows": 500, "max_delta_a": 0.01}]}
    d = rhs.judge_fw39(spec, m)[0]["detail"]
    assert d.endswith("(PROVISIONAL)") and d.count("PROVISIONAL") == 1


# ─────────────────────────────────────────────────────────────────────────
# 6. The card-log ff_a_ref score (hil_sd_log.score_aref_hold)
# ─────────────────────────────────────────────────────────────────────────

def _recs(clr=500, cut=2500, a_ref=None, v_sp=None, n=3000):
    """1 kHz BLG-like records; drive_tick_seq moves every 2 records."""
    out = []
    for k in range(n):
        out.append({
            "v_sp": (v_sp(k) if v_sp else (0.0 if k >= cut else 1.0 + 0.0005 * k)),
            "ff_la_lookahead_seen": 1 if k < clr else 0,
            "drive_tick_seq": (k // 2) & 0xFF,
            "ff_a_ref": a_ref(k) if a_ref else (0.5 if k < clr else 0.0)})
    return out


def test_aref_hold_passes_on_the_expected_shape():
    r = hsl.score_aref_hold(_recs())
    assert r["passed"], r["detail"]
    assert r["span"] == (502, 2500)


def test_aref_stale_record_before_the_first_tick_is_not_scored():
    # record 500 (the clear) and 501 share drive_tick_seq 250: stale a_ref
    r = hsl.score_aref_hold(_recs(a_ref=lambda k: 0.5 if k < 502 else 0.0))
    assert r["passed"], r["detail"]


def test_aref_nonzero_on_the_first_scored_record_fails():
    r = hsl.score_aref_hold(_recs(a_ref=lambda k: 0.5 if k < 503 else 0.0))
    assert not r["passed"] and r["n_nonzero"] == 1


def test_aref_nonzero_just_before_the_cutoff_fails():
    r = hsl.score_aref_hold(_recs(a_ref=lambda k: 0.5 if (k < 500 or k == 2499) else 0.0))
    assert not r["passed"]


def test_aref_nonzero_at_the_cutoff_record_passes():
    r = hsl.score_aref_hold(_recs(a_ref=lambda k: 0.5 if (k < 500 or k == 2500) else 0.0))
    assert r["passed"], r["detail"]


def test_aref_constant_setpoint_span_is_refused():
    r = hsl.score_aref_hold(_recs(v_sp=lambda k: 2.0 if k < 2500 else 0.0))
    assert not r["passed"] and "REFUSED" in r["detail"]


def test_aref_setpoint_movement_just_above_the_minimum_passes():
    # v_sp moves 0.1002 m/s over records 502..2499
    r = hsl.score_aref_hold(_recs(v_sp=lambda k: 0.0 if k >= 2500
                                  else 1.0 + 0.1002 * max(0, k - 502) / 1997.0))
    assert r["passed"], r["detail"]


def test_aref_cutoff_not_in_the_log_is_refused():
    r = hsl.score_aref_hold(_recs(cut=10 ** 9))
    assert not r["passed"] and "NOT REACHED" in r["detail"]


def test_aref_no_clear_in_motion_fails():
    r = hsl.score_aref_hold(_recs(clr=10 ** 9))
    assert not r["passed"] and "no latch clear" in r["detail"]


def test_aref_clear_at_standstill_is_not_the_clear():
    # a 1 -> 0 edge with |v_sp| under the cutoff threshold is not scored
    recs = _recs(v_sp=lambda k: 0.0 if (k < 600 or k >= 2500) else 1.0 + 0.0005 * k)
    r = hsl.score_aref_hold(recs)
    assert not r["passed"] and "no latch clear" in r["detail"]


def test_aref_hold_cli_is_registered():
    with pytest.raises(SystemExit) as exc:
        hsl.main(["aref-hold", "--help"])
    assert exc.value.code == 0
