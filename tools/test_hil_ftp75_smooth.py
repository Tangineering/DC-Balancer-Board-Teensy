#!/usr/bin/env python3
"""pytest suite for WQ-067 Fw39 FTP-75 Drive Leg: the smoothed 50 Hz FTP-75
bench cycle (thesis FF handoff section 7.3.1), its generator
tools/gen_ftp75_smooth_profile.py, the committed CSV, the IndexedProfile
bisect in hil_plant_sim.piecewise(), the two legs `ems-ftp75-smooth` and
`ems-ftp75-smooth-ff`, their suite entries and one short offline run per leg.

Stdlib + pytest only. Run: cd tools && python -m pytest test_hil_ftp75_smooth.py -v
"""
import argparse
import hashlib
import os
import random
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gen_ftp75_smooth_profile as gen  # noqa: E402
import hil_plant_sim as hil  # noqa: E402
import run_hil_suite as rhs  # noqa: E402

LEGS = ("ems-ftp75-smooth", "ems-ftp75-smooth-ff")


def _args(**kw):
    base = dict(out="/tmp/hil_report_test", only=[], skip=[],
                replay_only=False, scenarios_only=False,
                electrical_pref="hifi", teensy_ip="192.168.1.50", port=5001,
                settle_s=5.0, keep_going=False)
    base.update(kw)
    return argparse.Namespace(**base)


# ─────────────────────────────────────────────────────────────────────────
# 1. The generator and the committed file
# ─────────────────────────────────────────────────────────────────────────

def test_committed_csv_equals_the_generated_bytes():
    prof = gen.smoothed_profile()
    with open(gen.OUT_PATH, "rb") as fh:
        assert fh.read() == gen.render_csv(prof)


def test_sim_pins_the_sha256_of_the_committed_csv():
    with open(gen.OUT_PATH, "rb") as fh:
        assert hashlib.sha256(fh.read()).hexdigest() == hil.FTP75S_CSV_SHA256


def test_thesis_step_3_end_time_and_max_difference():
    # FF handoff 7.3.1 step 3: end time 333 s, largest difference to
    # UDDS_trimmed_3.5mps.csv at most 0.026 m/s.
    prof = gen.smoothed_profile()
    assert prof[-1][0] == pytest.approx(333.0)
    assert len(prof) == 333 * 50 + 1
    assert gen.max_diff_vs_bench(prof) <= gen.MAX_DIFF_VS_BENCH_MPS
    assert max(v for _, v in prof) == pytest.approx(3.5, abs=1e-6)


def test_moving_average_equals_the_exact_integral_of_the_linear_trace():
    """An independent form of the centred 1 s average: the closed-form integral
    of the piecewise-linear 1 Hz trace over [t - 0.5, t + 0.5] with the first
    and last values held outside the trace."""
    trace = gen.read_trace()
    n = len(trace) - 1

    def v_at(x):
        if x <= 0:
            return trace[0][1]
        if x >= n:
            return trace[n][1]
        k = int(x)
        return trace[k][1] + (trace[k + 1][1] - trace[k][1]) * (x - k)

    def integral(a, b):
        # exact: split at every whole second; trapezoid on each linear piece
        pts = sorted({a, b} | {float(k) for k in range(int(a) + 1, int(b) + 1)
                               if a < k < b})
        return sum(0.5 * (v_at(x0) + v_at(x1)) * (x1 - x0)
                   for x0, x1 in zip(pts, pts[1:]))
    prof = dict((round(t, 2), v) for t, v in gen.smoothed_profile())
    for t in (0.0, 0.3, 11.5, 12.0, 100.02, 240.0, 332.5, 333.0):
        assert prof[round(t, 2)] == pytest.approx(integral(t - 0.5, t + 0.5),
                                                  abs=1e-9)


def test_smoothing_removes_the_acceleration_steps():
    # C1: the largest step of the setpoint acceleration between 20 ms frames
    # is far below the linear trace's step at a corner.
    prof = gen.smoothed_profile()
    v = [x for _, x in prof]
    a = [(v[i + 1] - v[i]) / 0.02 for i in range(len(v) - 1)]
    worst_smooth = max(abs(a[i + 1] - a[i]) for i in range(len(a) - 1))
    trace = gen.read_trace()
    d = [trace[i + 1][1] - trace[i][1] for i in range(len(trace) - 1)]
    worst_linear = max(abs(d[i + 1] - d[i]) for i in range(len(d) - 1))
    assert worst_smooth < 0.05 * worst_linear


# ─────────────────────────────────────────────────────────────────────────
# 2. IndexedProfile and piecewise()
# ─────────────────────────────────────────────────────────────────────────

def test_indexed_profile_gives_the_same_value_as_the_linear_scan():
    pts = [(0.0, 0.0), (2.0, 1.0), (2.0, 3.0), (5.0, 3.0), (6.5, 0.5), (9.0, 0.0)]
    plain, fast = list(pts), hil.IndexedProfile(pts)
    rng = random.Random(7)
    ts = [-1.0, 0.0, 2.0, 5.0, 9.0, 10.0] + [rng.uniform(-0.5, 9.5) for _ in range(500)]
    for t in ts:
        assert hil.piecewise(fast, t) == hil.piecewise(plain, t), t


def test_indexed_profile_matches_the_scan_on_the_real_profile():
    prof = hil.FTP75S_PROFILE
    plain = list(prof)
    rng = random.Random(11)
    for t in [rng.uniform(0.0, 345.0) for _ in range(200)] + [5.0, 245.0, 338.0]:
        assert hil.piecewise(prof, t) == hil.piecewise(plain, t), t


def test_plain_lists_do_not_take_the_indexed_path():
    assert not hasattr(hil.SCENARIOS["ems-ftp75-5050"]["ems_v_profile"], "times")


# ─────────────────────────────────────────────────────────────────────────
# 3. The registry
# ─────────────────────────────────────────────────────────────────────────

def test_profile_start_end_and_peak():
    p = hil.FTP75S_PROFILE
    assert p[0] == (5.0, 0.0)
    assert p[-1][0] == pytest.approx(338.0)
    assert hil.piecewise(p, 245.0) == pytest.approx(3.5, abs=1e-3)
    assert max(v for _, v in p) == pytest.approx(3.5, abs=1e-6)
    # the centred average leaves 0.0108 m/s at t = 333 s, under V_SP_ZERO_THRESH
    assert 0.0 < p[-1][1] < 0.07


def test_the_two_legs_differ_only_in_the_look_ahead_key():
    off, on = (hil.SCENARIOS[n] for n in LEGS)
    assert off.get("pi_lookahead") is None and on["pi_lookahead"] is True
    for k in set(off) | set(on):
        if k in ("description", "pi_lookahead"):
            continue
        assert off[k] == on[k], k
    assert off["ems_v_profile"] is on["ems_v_profile"] is hil.FTP75S_PROFILE
    assert "FF OFF" in off["description"] and "FF ON" in on["description"]


def test_leg_timing_and_strategy():
    for n in LEGS:
        m = hil.SCENARIOS[n]
        assert m["ems"] == "hold-5050"
        assert m["ems_run_exit_s"] == pytest.approx(339.0)
        assert m["duration_s"] == pytest.approx(343.0)
        assert m["aux_preload_a"] == hil.FTP75_PRELOAD_A
        assert m["electrical"] == "any"


def test_resolve_lookahead_follows_the_scenario_key():
    assert hil.resolve_lookahead(None, None, hil.SCENARIOS[LEGS[0]])[0] is False
    assert hil.resolve_lookahead(None, None, hil.SCENARIOS[LEGS[1]])[0] is True


# ─────────────────────────────────────────────────────────────────────────
# 4. The suite entries
# ─────────────────────────────────────────────────────────────────────────

def test_legs_are_fw39_and_in_the_ftp75_gate():
    for n in LEGS:
        assert rhs.FW39_LEG_CLASS[n][0] == rhs.FW39
        assert n in rhs.FTP75_SCENARIOS
        assert n not in rhs.FTP75C_SCENARIOS


@pytest.mark.parametrize("plan", ["full", "fw39"])
def test_legs_are_skipped_by_default_and_run_with_the_flag(plan):
    off = {p["name"]: p for p in rhs.build_plan(_args(plan=plan))
           if p["kind"] == "scenario"}
    on = {p["name"]: p for p in rhs.build_plan(_args(plan=plan, with_ftp75=True))
          if p["kind"] == "scenario"}
    for n in LEGS:
        assert "LONG-CYCLE" in off[n]["skip_reason"]
        assert not on[n].get("skip_reason")
        assert on[n]["duration_s"] == pytest.approx(343.0)


def test_fault_expectations_are_clean_and_ff_leg_scores_the_frame_rate():
    for n in LEGS:
        e = rhs.FAULT_EXPECTATIONS[n]
        assert e["allow_only"] == 0
        assert e["survive_to"]["t"] < hil.SCENARIOS[n]["ems_run_exit_s"]
        assert any(s["name"] == "ftps_peak_commanded" for s in e["signals_require"])
    assert "fw39" not in rhs.FAULT_EXPECTATIONS[LEGS[0]]
    assert "lookahead_rate" in rhs.FAULT_EXPECTATIONS[LEGS[1]]["fw39"]


# ─────────────────────────────────────────────────────────────────────────
# 5. A short offline run per leg (fake clock, capturing socket, no board)
# ─────────────────────────────────────────────────────────────────────────

class _Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        if s > 0:
            self.t += s


class _Sock:
    def __init__(self, *a, **k):
        self.sent = []

    def setblocking(self, flag):
        pass

    def bind(self, addr):
        pass

    def sendto(self, data, addr):
        self.sent.append(bytes(data))
        return len(data)

    def recvfrom(self, bufsize):
        raise BlockingIOError()

    def close(self):
        pass


def _offline_run(monkeypatch, tmp_path, scenario, duration, port):
    clock, holder = _Clock(), {}
    monkeypatch.setattr(hil.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(hil.time, "sleep", clock.sleep)

    def mk(*a, **k):
        holder["s"] = _Sock()
        return holder["s"]
    monkeypatch.setattr(hil.socket, "socket", mk)
    rc = hil.main(["--teensy-ip", "127.0.0.1", "--port", str(port),
                   "--bind-port", "0", "--rate", "1000", "--scenario", scenario,
                   "--electrical", "simple", "--duration", str(duration),
                   "--csv", str(tmp_path / "run.csv")])
    assert rc == 0
    return holder["s"].sent


def _commands(sent, size):
    out = []
    for d in sent:
        if len(d) == size:
            ts = struct.unpack("<I", d[1:5])[0] / 1000.0
            v = struct.unpack("<f", d[7:11])[0]
            out.append((ts, v, d[19], d))
    return out


def test_offline_run_ff_off_streams_the_profile_in_22_byte_packets(monkeypatch, tmp_path):
    sent = _offline_run(monkeypatch, tmp_path, "ems-ftp75-smooth", 40.0, 58971)
    assert not any(len(d) == 33 for d in sent)
    cmds = [c for c in _commands(sent, 22) if c[2] == hil.MODE_HYBRID]
    assert cmds and cmds[0][0] == pytest.approx(3.0, abs=0.05)
    assert max(c[1] for c in cmds) > 0.5          # the cycle has moved by t = 40 s
    for ts, v, _m, _d in cmds:
        assert v == pytest.approx(hil.piecewise(hil.FTP75S_PROFILE, ts), abs=2e-3)


def test_offline_run_ff_on_streams_33_byte_frames_with_the_next_two_setpoints(
        monkeypatch, tmp_path):
    sent = _offline_run(monkeypatch, tmp_path, "ems-ftp75-smooth-ff", 40.0, 58972)
    assert not any(len(d) == 22 for d in sent)
    cmds = [c for c in _commands(sent, 33) if c[2] == hil.MODE_HYBRID]
    assert cmds and max(c[1] for c in cmds) > 0.5
    for ts, v, _m, d in cmds:
        n1 = struct.unpack("<f", d[24:28])[0]
        n2 = struct.unpack("<f", d[28:32])[0]
        assert v == pytest.approx(hil.piecewise(hil.FTP75S_PROFILE, ts), abs=2e-3)
        assert n1 == pytest.approx(hil.piecewise(hil.FTP75S_PROFILE, ts + 0.02), abs=2e-3)
        assert n2 == pytest.approx(hil.piecewise(hil.FTP75S_PROFILE, ts + 0.04), abs=2e-3)
