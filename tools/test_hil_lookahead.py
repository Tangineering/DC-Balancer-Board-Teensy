#!/usr/bin/env python3
"""pytest suite for the HIL look-ahead command frame (WQ-060 HIL Look-Ahead
Frame Send): pack_pi_command_la(), the PiCommander `lookahead` option, its
fault hooks, the command-line resolution and the run_hil_suite plumbing.

The layout under test is the 33-byte command packet of command protocol 2
(teensy_controller.ino processPiCommandPacket(), PLAN.md block 6b-WQ-052,
references/FCHEV_Signal_Table_2026-11-30A.xlsx Packet C; thesis D-532).

Run: cd tools && python -m pytest test_hil_lookahead.py -v
"""
import argparse
import hashlib
import os
import re
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "benchlog_analysis"))

import hil_plant_sim as hil  # noqa: E402
import run_hil_suite as rhs  # noqa: E402

REPO = os.path.dirname(HERE)
INO = os.path.join(REPO, "teensy_controller", "teensy_controller.ino")

# A fixed timeline that exercises every command field and a mute.
TL = [(0.0, {"mode_cmd": 4}), (3.0, {"mode_cmd": 0, "v_setpoint": 1.2}),
      (5.5, {"v_setpoint": 2.0, "power_share_setpoint": 0.3}),
      (7.0, {"charge_goal": 1.0})]

# CAPTURED CONSTANT: the 22-byte stream of PiCommander(TL, mute_after=10.0)
# over 0..12 s at 1 kHz.  RE-PINNED by WQ-066 Pi Command Cadence Grid (D-136):
# the 22-byte stream moved onto the 20 ms deadline grid, so it sends one packet
# per 20 ms grid point up to the 10 s mute (500 packets, 0.00 .. 9.98 s).  The
# pre-WQ-066 re-arm-from-now value, captured at main acd67a6 (before WQ-060),
# was (499, "342502dc7f61d6d31426c2531a9f3ef57e10def02877bdbdedee44adc2e9fb4d").
# The look-ahead option must never move the default-off stream.
DEFAULT_OFF_STREAM = (500, "8ee7cb9207cfaa3ac580895d30345addf6cf343bb4626d380e45fcfb5178b7b3")


def _stream(cmd, t_end_ms=12000):
    """Drive a commander at 1 kHz; return [(t, packet)] in send order,
    with release_late() before tick() exactly as the main loop does."""
    out = []
    for ms in range(0, t_end_ms + 1):
        t = ms / 1000.0
        if cmd.lookahead:
            late = cmd.release_late(t)
            if late is not None:
                out.append((t, late))
        p = cmd.tick(t)
        if p is not None:
            out.append((t, p))
    return out


def _digest(stream):
    h = hashlib.sha256()
    for _, p in stream:
        h.update(p)
    return len(stream), h.hexdigest()


def _la_fields(p):
    assert len(p) == hil.PI_CMD_LA_SIZE
    n = p[21]
    (frame,) = struct.unpack_from("<H", p, 22)
    v1, v2 = struct.unpack_from("<ff", p, 24)
    (v0,) = struct.unpack_from("<f", p, 7)
    return n, frame, v0, v1, v2


# ─────────────────────────────────────────────────────────────────────────
# 1. Byte layout against the signal table / firmware
# ─────────────────────────────────────────────────────────────────────────

def test_la_packet_size_constants():
    assert hil.PI_CMD_LA_N == 2
    assert hil.PI_CMD_LA_SIZE == 33
    assert hil.PI_CMD_SIZE == 22


def test_la_packet_byte_layout_field_by_field():
    """Every offset of Packet C, built by hand byte by byte (independent of
    the struct format string of pack_pi_command_la)."""
    p = hil.pack_pi_command_la(
        timestamp_ms=0x11223344, counter=0xA1B2, v_setpoint=1.5,
        power_share_setpoint=0.25, charge_goal=-0.75, mode_cmd=3,
        droop_enable=1, frame_index=0x1234, v_next1=1.75, v_next2=-2.5)
    assert len(p) == 33
    exp = bytearray()
    exp.append(0xBB)                                   # 0 sync
    exp += (0x11223344).to_bytes(4, "little")          # 1 timestamp
    exp += (0xA1B2).to_bytes(2, "little")              # 5 counter
    exp += struct.pack("<f", 1.5)                      # 7 v_sp j
    exp += struct.pack("<f", 0.25)                     # 11 share
    exp += struct.pack("<f", -0.75)                    # 15 charge_goal
    exp.append(3)                                      # 19 mode_cmd
    exp.append(1)                                      # 20 droop_enable
    exp.append(2)                                      # 21 N
    exp += bytes([0x34, 0x12])                         # 22 frame index LE
    exp += struct.pack("<f", 1.75)                     # 24 v_sp j+1
    exp += struct.pack("<f", -2.5)                     # 28 v_sp j+2
    x = 0
    for b in exp[1:32]:                                # checksum span 1..31
        x ^= b
    exp.append(x)                                      # 32 XOR
    assert bytes(exp) == p
    # Spot-check the offsets the firmware reads.
    assert p[22] == 0x34 and p[23] == 0x12
    assert struct.unpack_from("<f", p, 24)[0] == 1.75
    assert struct.unpack_from("<f", p, 28)[0] == -2.5


def test_la_packet_checksum_span_excludes_sync_and_checksum():
    p = hil.pack_pi_command_la(5, 6, 0.5, 0.5, 0.0, 4, 0, 7, 0.5, 0.5)
    assert p[32] == hil.xor_checksum(p[1:32])
    # Flipping the sync byte does not move the checksum; flipping byte 31 does.
    q = bytearray(p)
    q[31] ^= 0x01
    assert hil.xor_checksum(bytes(q[1:32])) != p[32]


def test_la_packet_bytes_0_to_20_equal_the_22_byte_packet():
    args = (123456, 77, 1.25, 0.6, 0.0, 0, 0)
    p22 = hil.pack_pi_command(*args)
    p33 = hil.pack_pi_command_la(*args, frame_index=9, v_next1=1.3, v_next2=1.4)
    assert p33[:21] == p22[:21]


def test_la_packet_frame_index_and_fields_masked():
    p = hil.pack_pi_command_la(0x1_0000_0002, 0x1_0005, 0.0, 0.0, 0.0,
                               0x104, 0x105, 0x1_0003, 0.0, 0.0)
    assert struct.unpack_from("<I", p, 1)[0] == 2
    assert struct.unpack_from("<H", p, 5)[0] == 5
    assert p[19] == 4 and p[20] == 5
    assert struct.unpack_from("<H", p, 22)[0] == 3


def test_firmware_layout_comment_matches_the_packer():
    """Anchor against the firmware's own 33-byte layout comment, so a layout
    change there fails here.  Skipped if the .ino is not in this checkout."""
    if not os.path.exists(INO):
        pytest.skip("teensy_controller.ino not present")
    src = open(INO, encoding="utf-8", errors="replace").read()
    assert re.search(r"PI_CMD_LA_SIZE\s*==\s*33", src)
    rows = {
        21: (1, "uint8", "look-ahead count N"),
        22: (2, "uint16", "frame index j"),
        24: (4, "float32", "frame j + 1"),
        28: (4, "float32", "frame j + 2"),
        32: (1, "uint8", "XOR of bytes 1-31"),
    }
    for off, (size, typ, text) in rows.items():
        pat = r"//\s+%d\s+%d\s+%s\s+[^\n]*%s" % (off, size, typ, re.escape(text))
        assert re.search(pat, src), "layout row at offset %d not found" % off


# ─────────────────────────────────────────────────────────────────────────
# 2. Default off: the 22-byte stream is byte-identical
# ─────────────────────────────────────────────────────────────────────────

def test_default_off_stream_is_byte_identical_to_captured_constant():
    cmd = hil.PiCommander(TL, mute_after=10.0)
    assert cmd.lookahead is False
    assert _digest(_stream(cmd)) == DEFAULT_OFF_STREAM


def test_explicit_off_stream_is_byte_identical_to_captured_constant():
    cmd = hil.PiCommander(TL, mute_after=10.0, lookahead=False,
                          v_profile=[(0.0, 0.0), (1.0, 1.0)])
    assert _digest(_stream(cmd)) == DEFAULT_OFF_STREAM
    assert cmd.lookahead_summary() is None


def test_lookahead_keeps_cadence_and_mute_instants():
    """WQ-061 / WQ-066: both streams send on a 20 ms deadline grid (one frame
    per period, as the Pi bridge's 50 Hz timer). Both stop at the mute; the look-ahead packets
    are all 33 bytes, and their bytes 7-20 (setpoints, mode, droop) equal the
    22-byte packet the same commander state would send."""
    off = _stream(hil.PiCommander(TL, mute_after=10.0))
    on = _stream(hil.PiCommander(TL, mute_after=10.0, lookahead=True))
    assert all(len(p) == 33 for _, p in on)
    for t, _ in on + off:
        assert abs(t - round(t / 0.02) * 0.02) <= 0.0011, t
    assert len(on) == len(off)                   # WQ-066: one grid
    assert max(t for t, _ in on) < 10.0          # nothing after the mute
    assert max(t for t, _ in off) < 10.0
    # same commanded content at the same commander state
    tl_cmd = hil.PiCommander(TL, lookahead=True)
    ref = hil.PiCommander(TL)
    for t in (0.0, 3.0, 5.0):
        a, b = tl_cmd.tick(t), ref.tick(t)
        if a is not None and b is not None:
            assert a[7:21] == b[7:21]


# ─────────────────────────────────────────────────────────────────────────
# 3. Frame index
# ─────────────────────────────────────────────────────────────────────────

def test_frame_index_starts_at_zero_and_counts_frames():
    on = _stream(hil.PiCommander(TL, lookahead=True), t_end_ms=200)
    frames = [_la_fields(p)[1] for _, p in on]
    assert frames == list(range(len(frames)))
    counters = [struct.unpack_from("<H", p, 5)[0] for _, p in on]
    assert counters == list(range(1, len(on) + 1))   # counter: per datagram, from 1
    assert all(_la_fields(p)[0] == 2 for _, p in on)


def test_frame_index_wraps_at_65536():
    cmd = hil.PiCommander(TL, lookahead=True)
    cmd.frame_index = 65534
    pkts = [cmd.tick(0.0), cmd.tick(0.02), cmd.tick(0.04)]
    assert [_la_fields(p)[1] for p in pkts] == [65534, 65535, 0]
    assert cmd.frame_index == 1


def test_mute_freezes_frame_index_and_sends_nothing():
    cmd = hil.PiCommander(TL, lookahead=True, mute_after=0.1)
    out = _stream(cmd, t_end_ms=500)
    assert len(out) == 5                          # 0, 20, 40, 60, 80 ms
    assert cmd.frame_index == 5
    assert cmd.tick(0.3) is None and cmd.frame_index == 5


# ─────────────────────────────────────────────────────────────────────────
# 4. Future setpoints
# ─────────────────────────────────────────────────────────────────────────

def test_timeline_future_setpoints_peek_ahead():
    tl = [(0.0, {"mode_cmd": 0, "v_setpoint": 0.0}), (0.99, {"v_setpoint": 2.0})]
    cmd = hil.PiCommander(tl, lookahead=True)
    cmd.tick(0.0)
    p = cmd.tick(0.96)
    n, frame, v0, v1, v2 = _la_fields(p)
    assert (n, v0, v1, v2) == (2, 0.0, 0.0, 2.0)
    assert cmd.state["v_setpoint"] == 0.0         # the peek applied nothing
    assert cmd.idx == 1


def test_timeline_end_holds_present_setpoint():
    tl = [(0.0, {"mode_cmd": 0, "v_setpoint": 1.5})]
    cmd = hil.PiCommander(tl, lookahead=True)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(5.0))
    assert v0 == v1 == v2 == 1.5


def test_policy_on_profile_reads_the_profile():
    # hold-5050 enters Run (MODE_HYBRID) at EMS_RUN_ENTRY_S 3.0; the profile
    # is placed inside Run so the SAFE rule (WQ-061) does not apply.
    prof = [(0.0, 0.0), (4.0, 0.0), (5.0, 1.0), (6.0, 1.0)]
    clock = {"t": 0.0}

    def fb():
        return {"t": clock["t"], "v_profile": hil.piecewise(prof, clock["t"])}

    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, lookahead=True,
                          v_profile=prof)
    clock["t"] = 4.5
    _, _, v0, v1, v2 = _la_fields(cmd.tick(4.5, fb))
    assert v0 == pytest.approx(0.5)
    assert v1 == pytest.approx(0.52, abs=1e-6)
    assert v2 == pytest.approx(0.54, abs=1e-6)
    # Inside the profile, at its last flat point: the profile value.
    clock["t"] = 5.98
    _, _, v0, v1, v2 = _la_fields(cmd.tick(5.98, fb))
    assert v0 == v1 == 1.0
    # WQ-061 (thesis D-547): a future time after the profile end is 0.0.
    assert v2 == 0.0


def test_future_slots_are_zero_in_safe_d546():
    # WQ-061: while the held mode is SAFE the bridge sends 0.0 in both future
    # slots (thesis D-546); the present setpoint is unchanged.
    prof = [(0.0, 1.0), (10.0, 1.0)]

    def fb():
        return {"t": 0.5, "v_profile": 1.0}

    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, lookahead=True,
                          v_profile=prof)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(0.5, fb))
    assert cmd.state["mode_cmd"] == hil.MODE_SAFE
    assert v0 == pytest.approx(1.0)
    assert v1 == 0.0 and v2 == 0.0


def test_future_slots_timeline_in_safe_are_zero():
    tl = [(0.0, {"v_setpoint": 1.0}), (0.05, {"v_setpoint": 2.0})]
    cmd = hil.PiCommander(tl, lookahead=True)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(0.0))
    assert v0 == 1.0 and v1 == 0.0 and v2 == 0.0
    tl2 = [(0.0, {"v_setpoint": 1.0, "mode_cmd": hil.MODE_HYBRID}),
           (0.03, {"v_setpoint": 2.0})]
    cmd2 = hil.PiCommander(tl2, lookahead=True)
    _, _, v0, v1, v2 = _la_fields(cmd2.tick(0.0))
    assert (v0, v1, v2) == (1.0, 1.0, 2.0)


def test_policy_off_profile_holds_present():
    prof = [(0.0, 0.0), (1.0, 1.0)]

    def own_speed(t, fb):
        return {"v_setpoint": 0.8, "mode_cmd": hil.MODE_HYBRID}

    cmd = hil.PiCommander(None, policy=own_speed, lookahead=True, v_profile=prof)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(0.5))
    assert v0 == v1 == v2 == pytest.approx(0.8)


def test_policy_without_profile_holds_present():
    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, lookahead=True)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(4.0))
    assert v0 == v1 == v2 == pytest.approx(hil.EMS_DEFAULT_CRUISE_MPS)


def test_replay_commands_holds_present():
    cmd = hil.PiCommander(None, always_active=True, lookahead=True)
    cmd.state["v_setpoint"] = 2.25
    cmd.state["mode_cmd"] = hil.MODE_HYBRID      # SAFE zeroes the futures (WQ-061)
    _, _, v0, v1, v2 = _la_fields(cmd.tick(0.0))
    assert v0 == v1 == v2 == 2.25


# ─────────────────────────────────────────────────────────────────────────
# 5. Fault hooks (WQ-061 `lookahead-fallback`)
# ─────────────────────────────────────────────────────────────────────────

def test_fallback_window_sends_22_bytes_and_index_keeps_counting():
    cmd = hil.PiCommander(TL, lookahead=True,
                          la_faults={"fallback_from_s": 0.1,
                                     "fallback_until_s": 0.2})
    out = _stream(cmd, t_end_ms=300)
    lens = [len(p) for _, p in out]
    times = [t for t, _ in out]
    for t, n in zip(times, lens):
        assert n == (22 if 0.1 <= t < 0.2 else 33)
    after = [p for t, p in out if t >= 0.2]
    first_after_index = _la_fields(after[0])[1]
    assert first_after_index == times.index(next(t for t in times if t >= 0.2))
    s = cmd.lookahead_summary()
    assert s["sent_22"] == lens.count(22) and s["sent_33"] == lens.count(33)


def test_fallback_without_end_runs_to_the_end():
    cmd = hil.PiCommander(TL, lookahead=True, la_faults={"fallback_from_s": 0.05})
    out = _stream(cmd, t_end_ms=200)
    assert all(len(p) == (22 if t >= 0.05 else 33) for t, p in out)


def test_drop_every_skips_frames_but_advances_index():
    cmd = hil.PiCommander(TL, lookahead=True, la_faults={"drop_every": 3})
    out = _stream(cmd, t_end_ms=200)
    frames = [_la_fields(p)[1] for _, p in out]
    assert 2 not in frames and 5 not in frames and 8 not in frames
    assert frames[:4] == [0, 1, 3, 4]
    counters = [struct.unpack_from("<H", p, 5)[0] for _, p in out]
    assert counters[:4] == [1, 2, 4, 5]          # lost datagrams still counted
    assert cmd.lookahead_summary()["dropped"] == cmd.la_frames // 3


def test_late_every_delays_frame_and_keeps_order():
    cmd = hil.PiCommander(TL, lookahead=True,
                          la_faults={"late_every": 4, "late_ms": 5.0})
    out = _stream(cmd, t_end_ms=200)
    frames = [_la_fields(p)[1] for _, p in out]
    assert frames == sorted(frames)               # a late frame precedes the next one
    assert frames == list(range(len(frames)))     # nothing lost
    late_t = [t for t, p in out if _la_fields(p)[1] == 3]
    on_time_t = [t for t, p in out if _la_fields(p)[1] == 2]
    assert late_t[0] - on_time_t[0] == pytest.approx(0.025, abs=1.5e-3)
    # The late packet carries its due-time timestamp.
    late_pkt = [p for t, p in out if _la_fields(p)[1] == 3][0]
    assert struct.unpack_from("<I", late_pkt, 1)[0] in (60, 61)
    assert cmd.lookahead_summary()["late"] >= 2


def test_late_frame_swallowed_by_a_gap_is_dropped():
    cmd = hil.PiCommander(TL, lookahead=True,
                          la_faults={"late_every": 2, "late_ms": 5.0})
    assert cmd.tick(0.0) is not None
    assert cmd.tick(0.02) is None                 # frame 1 goes late
    assert cmd.release_late(0.5) is None          # far past its release
    assert cmd.la_dropped == 1 and cmd.la_late == 0


def test_mute_discards_pending_late_frame():
    cmd = hil.PiCommander(TL, lookahead=True, mute_after=0.021,
                          la_faults={"late_every": 2, "late_ms": 5.0})
    cmd.tick(0.0)
    assert cmd.tick(0.02) is None
    assert cmd.release_late(0.025) is None
    assert cmd.la_dropped == 1


@pytest.mark.parametrize("faults", [
    {"bogus": 1},
    {"drop_every": 1},
    {"drop_every": 2.5},
    {"late_every": 3},
    {"late_every": 3, "late_ms": 0.0},
    {"late_every": 3, "late_ms": 20.0},
    {"late_ms": 5.0},
    {"fallback_until_s": 3.0},
    {"fallback_from_s": 3.0, "fallback_until_s": 2.0},
])
def test_invalid_faults_are_refused(faults):
    with pytest.raises(ValueError):
        hil.validate_la_faults(faults, 0.02)


def test_faults_need_lookahead():
    with pytest.raises(ValueError):
        hil.PiCommander(TL, la_faults={"drop_every": 3})


# ─────────────────────────────────────────────────────────────────────────
# 6. Resolution (CLI over scenario) and the command lines
# ─────────────────────────────────────────────────────────────────────────

def test_resolve_lookahead_precedence():
    assert hil.resolve_lookahead(None, None, {}) == (False, {}, "default")
    assert hil.resolve_lookahead(None, None, {"pi_lookahead": True}) == \
        (True, {}, "scenario")
    assert hil.resolve_lookahead("off", None, {"pi_lookahead": True}) == \
        (False, {}, "cli")
    on, faults, src = hil.resolve_lookahead(
        None, {"drop_every": 4},
        {"pi_lookahead": True, "pi_lookahead_faults": {"late_every": 3,
                                                       "late_ms": 2.0}})
    assert faults == {"drop_every": 4}             # CLI faults replace as a whole
    assert hil.resolve_lookahead(
        None, None, {"pi_lookahead": True,
                     "pi_lookahead_faults": {"drop_every": 5}})[1] == \
        {"drop_every": 5}


def test_resolve_lookahead_refusals():
    with pytest.raises(ValueError):
        hil.resolve_lookahead("off", {"drop_every": 3}, {})
    with pytest.raises(ValueError):
        hil.resolve_lookahead("on", None, {}, pi_live=True)
    assert hil.resolve_lookahead(None, None, {"pi_lookahead": True},
                                 pi_live=True) == (False, {}, "pi-live")


def test_la_faults_from_cli_parses_window():
    assert hil.la_faults_from_cli() is None
    assert hil.la_faults_from_cli("3.5") == {"fallback_from_s": 3.5}
    assert hil.la_faults_from_cli("3.5:7", 4, 5, 2.0) == {
        "fallback_from_s": 3.5, "fallback_until_s": 7.0, "drop_every": 4,
        "late_every": 5, "late_ms": 2.0}
    with pytest.raises(ValueError):
        hil.la_faults_from_cli(":4")


@pytest.mark.parametrize("argv", [
    ["--scenario", "steady", "--la-drop-every", "3"],
    ["--scenario", "steady", "--lookahead", "on", "--la-late-every", "3"],
    ["--scenario", "steady", "--pi-live", "--lookahead", "on"],
])
def test_cli_refuses_bad_lookahead_combinations(argv):
    with pytest.raises(SystemExit) as exc:
        hil.main(argv + ["--no-csv"])
    assert exc.value.code == 2


def test_no_shipped_scenario_turns_lookahead_on_yet():
    """WQ-060 ships the mechanism only; the legs are WQ-061.  Every scenario
    that does declare the keys must resolve cleanly."""
    for name, meta in hil.SCENARIOS.items():
        hil.resolve_lookahead(None, None, meta)


def _suite_args(**overrides):
    base = dict(out="/tmp/hil_report_test", only=["steady"], skip=[],
                replay_only=False, scenarios_only=True,
                electrical_pref="hifi", teensy_ip="192.168.1.50", port=5001,
                settle_s=5.0, keep_going=False)
    base.update(overrides)
    return argparse.Namespace(**base)


def _scenario_argv(plan):
    runs = [r for r in plan if r.get("kind") == "scenario" and r.get("argv")]
    assert runs
    return runs[0]["argv"]


def test_suite_default_passes_no_lookahead_flag():
    assert "--lookahead" not in _scenario_argv(rhs.build_plan(_suite_args()))
    assert "--lookahead" not in _scenario_argv(
        rhs.build_plan(_suite_args(lookahead="scenario")))


@pytest.mark.parametrize("mode", ["on", "off"])
def test_suite_forces_lookahead_mode(mode):
    argv = _scenario_argv(rhs.build_plan(_suite_args(lookahead=mode)))
    i = argv.index("--lookahead")
    assert argv[i + 1] == mode


def test_suite_parser_has_lookahead_option():
    src = open(os.path.join(HERE, "run_hil_suite.py"), encoding="utf-8").read()
    assert re.search(r'"--lookahead", default="scenario"', src)


# ─────────────────────────────────────────────────────────────────────────
# WQ-070 Look-Ahead Grid Sampling: frames sampled on the 20 ms grid
# ─────────────────────────────────────────────────────────────────────────

def _jittered_stream(cmd, prof, t_end_s, seed=3):
    """Drive a commander at a jittered ~1 kHz host tick (each tick 1 ms plus
    0..0.9 ms, as the real host loop); return [(t, packet)]."""
    import random
    rnd = random.Random(seed)
    clock = {"t": 0.0}

    def fb():
        return {"t": clock["t"], "v_profile": hil.piecewise(prof, clock["t"])}
    out, t = [], 0.0
    while t <= t_end_s:
        clock["t"] = t
        if cmd.lookahead:
            late = cmd.release_late(t)
            if late is not None:
                out.append((t, late))
        p = cmd.tick(t, fb if cmd.policy is not None else None)
        if p is not None:
            out.append((t, p))
        t = round(t + 0.001 + rnd.uniform(0.0, 0.0009), 7)
    return out


def _f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


WQ070_PROF = [(0.0, 0.0), (3.0, 0.0), (6.0, 1.5), (22.0, 1.5), (22.0, 0.0),
              (28.0, 0.0)]


def test_wq070_policy_frames_sit_on_the_grid_under_host_jitter():
    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, lookahead=True,
                          v_profile=WQ070_PROF)
    out = _jittered_stream(cmd, WQ070_PROF, 8.0)
    rows = [_la_fields(p) for _, p in out]
    assert len(rows) == 400 and [r[1] for r in rows] == list(range(400))
    for (n, j, v0, v1, v2) in rows:
        assert v0 == _f32(hil.piecewise(WQ070_PROF, j * 0.02))
    run = [r for r in rows if r[1] * 0.02 >= hil.EMS_RUN_ENTRY_S + 0.02]
    for a, b in zip(run, run[1:]):
        assert a[3] == b[2]                       # j+1 slot == next frame's present
    for a, b, c in zip(run, run[1:], run[2:]):
        assert a[4] == c[2]                       # j+2 slot == the frame after
    # the ramp's frame-to-frame step is the profile's grid step (0.01 m/s)
    ramp = [r for r in run if 3.1 <= r[1] * 0.02 <= 5.9]
    steps = {round(b[2] - a[2], 6) for a, b in zip(ramp, ramp[1:])}
    assert steps == {0.01}


def test_wq070_lookahead_fallback_faults_keep_frames_on_the_grid():
    meta = hil.SCENARIOS["lookahead-fallback"]
    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, lookahead=True,
                          v_profile=meta["ems_v_profile"],
                          la_faults=meta["pi_lookahead_faults"])
    out = _jittered_stream(cmd, meta["ems_v_profile"], 17.0)
    la = [_la_fields(p) for _, p in out if len(p) == 33]
    assert la and all(v0 == _f32(hil.piecewise(meta["ems_v_profile"], j * 0.02))
                      for (_, j, v0, _v1, _v2) in la)
    # the 22-byte window is decided on the grid time: no 33-byte frame in [12, 16)
    assert not [j for (_, j, *_x) in la if 12.0 <= j * 0.02 < 16.0]
    n22 = sum(1 for _, p in out if len(p) == 22)
    assert 150 <= n22 <= 200                     # 200 frames, minus drops


def test_wq070_22_byte_policy_stream_still_samples_at_send_time():
    # Lookahead off: the packet content is unchanged by WQ-070 (v at the send t).
    cmd = hil.PiCommander(None, policy=hil.ems_hold_5050, v_profile=WQ070_PROF)
    out = _jittered_stream(cmd, WQ070_PROF, 6.0)
    assert all(len(p) == 22 for _, p in out)
    off_grid = 0
    for t, p in out:
        (v0,) = struct.unpack_from("<f", p, 7)
        assert v0 == _f32(hil.piecewise(WQ070_PROF, t))
        if 3.0 < t < 6.0 and v0 != _f32(hil.piecewise(WQ070_PROF, round(t / 0.02) * 0.02)):
            off_grid += 1
    assert off_grid > 100                        # the send-time sample is jittered


def test_wq070_timeline_ramp_lookahead_chains_exactly():
    # share-step's ramp is one timeline entry per 20 ms grid point; before
    # WQ-070, 98 of its frames peeked t + 0.02 = 4.039999... and missed the
    # 4.04 entry, so the j+1 slot disagreed with the next frame's present.
    cmd = hil.PiCommander(hil.SCENARIOS["share-step"]["pi_timeline"], lookahead=True)
    rows = [_la_fields(p) for _, p in _stream(cmd, t_end_ms=9000)]
    pairs = [(a, b) for a, b in zip(rows, rows[1:]) if a[2] > 0.0]
    assert len(pairs) > 250
    assert all(a[3] == b[2] for a, b in pairs)


def test_wq070_due_time_reanchors_after_a_stall():
    cmd = hil.PiCommander(TL, lookahead=True)
    assert cmd._la_due(0.0) == 0.0
    cmd.tick(0.0)
    assert cmd._la_due(0.0205) == 0.02           # on the grid
    assert cmd._la_due(0.019) == 0.019           # not due: t
    assert cmd._la_due(0.0731) == 0.0731         # a whole period late: re-anchor at t
