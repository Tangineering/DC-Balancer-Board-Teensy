#!/usr/bin/env python3
"""pytest suite for WQ-068 Feedforward Measurement Logging, host side: the 65-byte
observation frame (parse_output / pack_output), the 8-byte HIL control frame,
the run tag, SdLogController, resolve_sd_log, the CSV tail, the three fw39
checks scored from the frame tail, the logging A/B judge, tools/hil_sd_log.py
and the decode_benchlog changes.

Traps this file is written around:
  * byte-identity checks compare to CAPTURED literals (the pre-WQ-068 packing
    and the pre-WQ-068 PiCommander streams / decoder banner, captured at main
    8f071da), never to the code under test;
  * every "mechanism fired" claim is asserted beside its effect (a frame was
    sent, a branch's own detail text appears), so no probe passes vacuously.

Stdlib + pytest only. Run: cd tools && python -m pytest test_wq068.py -v
"""
import csv
import hashlib
import json
import os
import struct
import sys
import zlib

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import decode_benchlog as dec  # noqa: E402
import hil_plant_sim as hil  # noqa: E402
import hil_sd_log as sdl  # noqa: E402
import run_hil_suite as rhs  # noqa: E402
import test_decode_benchlog as tdb  # noqa: E402
import test_hil_plant_sim as tps  # noqa: E402

REPO = os.path.dirname(HERE)
INO = os.path.join(REPO, "teensy_controller", "teensy_controller.ino")

# Captured pre-WQ-068 head of the observation frame (inputs: seq 0x33, state 2,
# switches 0x15, aux 0x0A, current -4.5 A, MDAC 0x1234 / 0xABCD, faults 0x8001,
# mppt count 0x1C, error 0x42) and its old byte-17 checksum 0xE1.
HEAD17 = bytes([0xB6, 0x33, 0x02, 0x15, 0x0A, 0x00, 0x00, 0x90, 0xC0,
                0x34, 0x12, 0xCD, 0xAB, 0x01, 0x80, 0x1C, 0x42])
HEAD_ARGS = (0x33, 2, 0x15, 0x0A, -4.5, 0x1234, 0xABCD, 0x8001)

# The tail offsets of the frame table (docs/HIL_MODE.md, the .ino table).
TAIL_OFFSETS = [("board_us", 17, "<I"), ("loop_period_last_us", 21, "<H"),
                ("loop_period_max_us", 23, "<H"), ("loop_seq", 25, "<B"),
                ("drive_tick_seq", 26, "<B"), ("drive_tick_last_us", 27, "<H"),
                ("ff_ph_err", 29, "<f"), ("ff_x_read", 33, "<f"),
                ("ff_frame", 37, "<H"), ("ff_bits", 39, "<B"),
                ("la_rx_count", 40, "<I"), ("rlog_flags", 44, "<B"),
                ("rlog_err", 45, "<B"), ("rlog_file_idx", 46, "<H"),
                ("rlog_records", 48, "<I"), ("rlog_dropped", 52, "<I"),
                ("rlog_open_ms", 56, "<H"), ("rlog_close_ms", 58, "<H"),
                ("rlog_tag", 60, "<I")]
EXT_VALUES = {"board_us": 0x12345678, "loop_period_last_us": 0x0123,
              "loop_period_max_us": 0x0456, "loop_seq": 0x7E,
              "drive_tick_seq": 0xA5, "drive_tick_last_us": 0x0789,
              "ff_ph_err": -0.25, "ff_x_read": 100.25, "ff_frame": 0x0ABC,
              "ff_bits": 0x1F, "la_rx_count": 0x01020304, "rlog_flags": 0x79,
              "rlog_err": 3, "rlog_file_idx": 0x0BCD,
              "rlog_records": 0xAABBCCDD, "rlog_dropped": 0x11223344,
              "rlog_open_ms": 0x1357, "rlog_close_ms": 0x2468,
              "rlog_tag": 0xDEADBEEF}


def _xor(b):
    c = 0
    for x in b:
        c ^= x
    return c


def _frame65(state=1, **ext):
    e = dict(EXT_VALUES)
    e.update(ext)
    return hil.pack_output(5, state, 0x15, 0x0A, 0.0, 1, 2, 0,
                           mppt_cnt=0x1C, error_code=0, ext=e)


def _obs(state=1, flags=0, tag=0, err=0, idx=0, board_us=1_000_000, open_ms=0):
    return hil.parse_output(_frame65(state=state, rlog_flags=flags,
                                     rlog_tag=tag, rlog_err=err,
                                     rlog_file_idx=idx, board_us=board_us,
                                     rlog_open_ms=open_ms))


# ─────────────────────────────────────────────────────────────────────────
# 1. The 65-byte observation frame
# ─────────────────────────────────────────────────────────────────────────

def test_frame_sizes_and_head_equal_the_captured_pre_wq068_packing():
    assert hil.HIL_OUTPUT_SIZE == 18 and hil.HIL_OUTPUT_SIZE_WQ068 == 65
    assert hil.HIL_OUTPUT_SIZES == (16, 17, 18, 65)
    old = hil.pack_output(*HEAD_ARGS, mppt_cnt=0x1C, error_code=0x42)
    assert old == HEAD17 + bytes([0xE1])           # captured: byte-17 checksum
    assert len(old) == 18
    f = hil.pack_output(*HEAD_ARGS, mppt_cnt=0x1C, error_code=0x42,
                        ext=EXT_VALUES)
    assert len(f) == 65 and f[:17] == HEAD17
    assert f[64] == _xor(f[1:64])


def test_tail_offsets_equal_the_independently_built_layout():
    f = hil.pack_output(*HEAD_ARGS, mppt_cnt=0x1C, error_code=0x42,
                        ext=EXT_VALUES)
    for name, off, fmt in TAIL_OFFSETS:
        want = struct.pack(fmt, EXT_VALUES[name])
        assert f[off:off + len(want)] == want, name
    # contiguous, in order, ending at 64
    end = 17
    for name, off, fmt in TAIL_OFFSETS:
        assert off == end, name
        end += struct.calcsize(fmt)
    assert end == 64
    assert [n for n, _o, _f in TAIL_OFFSETS] == list(hil.OBS_EXT_FIELDS)


def test_tail_table_agrees_with_the_firmware_frame_comment():
    """The .ino frame table (offset | bytes | name) and the Python layout name
    the same fields at the same offsets and widths."""
    import re
    with open(INO, encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    rows = re.findall(r"^//\s+(\d+)\s+\|\s+(\d+)\s+\|\s+([a-z_0-9]+)\b", src,
                      re.M)
    ino = {n: (int(o), int(w)) for o, w, n in rows if int(o) >= 17}
    for name, off, fmt in TAIL_OFFSETS:
        assert ino.get(name) == (off, struct.calcsize(fmt)), name


def test_parse_output_round_trip_65_and_ext_none_on_older_lengths():
    f = _frame65(state=2)
    p = hil.parse_output(f)
    assert p is not None and p["state"] == 2 and p["ext"] is not None
    for k, v in EXT_VALUES.items():
        assert p["ext"][k] == pytest.approx(v), k
    assert p["error_code"] == 0 and p["mppt_cnt"] == 0x1C
    for kw in ({}, {"mppt_cnt": 5}, {"mppt_cnt": 5, "error_code": 0}):
        g = hil.pack_output(*HEAD_ARGS, **kw)
        assert len(g) in (16, 17, 18)
        assert hil.parse_output(g)["ext"] is None, len(g)
    # a bad checksum or an unlisted length is refused
    bad = bytearray(f)
    bad[64] ^= 1
    assert hil.parse_output(bytes(bad)) is None
    assert hil.parse_output(f[:-1]) is None
    assert hil.parse_output(f + b"\x00") is None
    bad = bytearray(f)
    bad[30] ^= 0x10                      # payload flip, stale checksum
    assert hil.parse_output(bytes(bad)) is None


def test_pack_output_ext_validation():
    with pytest.raises(ValueError):
        hil.pack_output(*HEAD_ARGS, ext={})          # needs mppt_cnt + error_code
    with pytest.raises(KeyError):
        hil.pack_output(*HEAD_ARGS, mppt_cnt=1, error_code=0, ext={"nope": 1})
    # a missing name packs 0
    f = hil.pack_output(*HEAD_ARGS, mppt_cnt=1, error_code=0, ext={})
    assert f[17:64] == bytes(47)


# ─────────────────────────────────────────────────────────────────────────
# 2. The control frame and the run tag
# ─────────────────────────────────────────────────────────────────────────

def test_pack_ctl_literals_and_validation():
    assert hil.HIL_SYNC_CTL == 0xB7 and hil.HIL_CTL_SIZE == 8
    assert hil.pack_ctl(1, 0x11223344) == bytes.fromhex("b701443322110045")
    assert hil.pack_ctl(2, 0x12345678) == bytes.fromhex("b70278563412000a")
    f = hil.pack_ctl(hil.HIL_CTL_CMD_ARM, 0x1_1122_3344)    # tag masked to 32 bit
    assert f == hil.pack_ctl(1, 0x11223344) and len(f) == 8
    assert f[7] == _xor(f[1:7])
    for cmd in (0, 3, 255):
        with pytest.raises(ValueError):
            hil.pack_ctl(cmd, 1)


def test_run_label_and_tag_are_csv_folder_and_basename():
    p = os.path.join("HIL Results", "hil_report_20261130_120000",
                     "hil_scenario_sd-log-ab-meas-ff_hifi.csv")
    label = hil.sd_log_run_label(p)
    assert label == "hil_report_20261130_120000/hil_scenario_sd-log-ab-meas-ff_hifi.csv"
    tag = hil.sd_log_run_tag(label)
    assert tag == zlib.crc32(label.encode("utf-8")) & 0xFFFFFFFF
    assert tag == hil.sd_log_run_tag(hil.sd_log_run_label(p))      # stable
    assert tag != hil.sd_log_run_tag(label.replace("120000", "120001"))
    assert hil.sd_log_run_label(None, fallback="steady/20261130_1") == "steady/20261130_1"
    assert hil.sd_log_run_label() == "run"


def test_run_tag_zero_maps_to_one(monkeypatch):
    monkeypatch.setattr(zlib, "crc32", lambda b: 0)
    assert hil.sd_log_run_tag("x/y.csv") == 1


def test_blg_name():
    assert hil.sd_log_blg_name(7) == "HL0007.BLG"
    assert hil.sd_log_blg_name(12, hil=False) == "RL0012.BLG"
    assert hil.sd_log_blg_name(0) is None and hil.sd_log_blg_name(None) is None


def test_hil_sd_log_tag_command_prints_the_run_tag(tmp_path, capsys):
    csv_path = str(tmp_path / "hil_report_X" / "hil_scenario_steady_hifi.csv")
    label = hil.sd_log_run_label(csv_path)
    tag = hil.sd_log_run_tag(label)
    assert label == "hil_report_X/hil_scenario_steady_hifi.csv"
    assert sdl.main(["tag", csv_path]) == 0
    out = capsys.readouterr().out
    assert out.split()[0] == "0x%08X" % tag and str(tag) in out.split()
    assert label in out


# ─────────────────────────────────────────────────────────────────────────
# 3. resolve_sd_log
# ─────────────────────────────────────────────────────────────────────────

def test_resolve_sd_log_precedence():
    r = hil.resolve_sd_log
    assert r(None, None) == (False, "default")
    assert r(None, {}) == (False, "default")
    assert r(None, {"sd_log": True}) == (True, "scenario")
    assert r(None, {"sd_log": False}) == (False, "scenario")
    assert r("on", {"sd_log": False}) == (True, "cli")
    assert r("off", {"sd_log": True}) == (False, "cli")
    assert r("on", None, "steady") == (True, "cli")           # other legs as before
    assert r("off", {"sd_log": True}, "steady") == (False, "cli")
    assert r(None, {"sd_log": True}, "steady") == (True, "scenario")


def test_resolve_sd_log_ab_roles_beat_the_cli(capsys):
    on, off = hil.SD_LOG_AB_SCENARIO, hil.SD_LOG_AB_PARTNER
    assert (on, off) == ("sd-log-ab-meas-ff", "drive-ripple-meas-ff")
    for cli in (None, "on", "off"):
        assert hil.resolve_sd_log(cli, hil.SCENARIOS[on], on) == (True, "ab-role")
        assert hil.resolve_sd_log(cli, hil.SCENARIOS[off], off) == (False, "ab-role")
    err = capsys.readouterr().err
    assert "IGNORED" in err                    # the override that changed nothing says so


def test_ab_scenario_is_the_partner_plus_sd_log_and_stays_out_of_the_ripple_set():
    a = hil.SCENARIOS[hil.SD_LOG_AB_SCENARIO]
    b = hil.SCENARIOS[hil.SD_LOG_AB_PARTNER]
    assert a["sd_log"] is True and "sd_log" not in b
    assert {k: v for k, v in a.items() if k not in ("sd_log", "description")} == \
           {k: v for k, v in b.items() if k != "description"}
    assert hil.SD_LOG_AB_SCENARIO not in hil.DRIVE_RIPPLE_SCENARIOS
    assert rhs.FW39_LEG_CLASS[hil.SD_LOG_AB_SCENARIO][0] == rhs.FW39


# ─────────────────────────────────────────────────────────────────────────
# 4. SdLogController
# ─────────────────────────────────────────────────────────────────────────

class _Sock:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append(bytes(data))
        return len(data)


TAG = 0xCAFEF00D
ACT, PEND, CLOSING, CLOSED = hil.RLOG_F_ACTIVE, hil.RLOG_F_PENDING, hil.RLOG_F_CLOSING, hil.RLOG_F_CLOSED


def _ctl(**kw):
    return hil.SdLogController(TAG, "folder/leg.csv", **kw)


def _tick(c, t, obs, sock, tx=True):
    return c.tick(t, obs, sock, ("127.0.0.1", 5001), tx)


def test_controller_unsupported_on_an_18_byte_board_sends_nothing():
    c, s = _ctl(), _Sock()
    old = hil.parse_output(hil.pack_output(*HEAD_ARGS, mppt_cnt=1, error_code=0))
    assert _tick(c, 0.0, old, s) is None
    assert c.phase == "unsupported" and "pre-WQ-068" in c.error
    assert _tick(c, 1.0, _obs(state=1), s) is None          # terminal
    assert s.sent == []
    assert _tick(c, 0.0, None, _Sock()) is None


def test_controller_arm_retries_every_retry_s_with_the_run_tag():
    c, s = _ctl(retry_s=0.1), _Sock()
    o = _obs(state=1)
    assert _tick(c, 0.00, o, s) == hil.HIL_CTL_CMD_ARM
    assert _tick(c, 0.05, o, s) is None
    assert _tick(c, 0.10, o, s) == hil.HIL_CTL_CMD_ARM
    assert s.sent == [hil.pack_ctl(1, TAG)] * 2 and c.arms_sent == 2
    assert _tick(c, 0.20, o, s, tx=False) is None           # tx disabled: nothing
    assert len(s.sent) == 2


def test_controller_stale_error_in_state_99_waits_then_one_arm_in_idle():
    c, s = _ctl(), _Sock()
    # the first frames of a later leg: the board is latched in State 99 with a
    # stale error and a stale (other) tag on the frame
    stale = _obs(state=99, err=1, tag=0x11111111)
    for t in (0.0, 0.2, 0.4):
        assert _tick(c, t, stale, s) is None
    assert c.phase == "arm" and c.error is None and s.sent == []
    # the warm reset to State 0 (the stale error still on the frame): exactly one ARM
    assert _tick(c, 0.5, _obs(state=0, err=1, tag=0x11111111), s) == hil.HIL_CTL_CMD_ARM
    assert c.arms_sent == 1 and s.sent == [hil.pack_ctl(1, TAG)]
    assert c.phase == "arm" and c.error is None


def test_controller_no_rearm_or_count_while_pending():
    c, s = _ctl(retry_s=0.1), _Sock()
    assert _tick(c, 0.0, _obs(state=0), s) == hil.HIL_CTL_CMD_ARM
    for t in (0.2, 0.5, 1.0, 3.0):
        assert _tick(c, t, _obs(state=0, flags=PEND), s) is None
    assert c.arms_sent == 1 and len(s.sent) == 1 and c.phase == "arm"
    # the pending flag gone and nothing active (and no error): the retry resumes
    assert _tick(c, 3.2, _obs(state=1), s) == hil.HIL_CTL_CMD_ARM
    assert c.arms_sent == 2


def test_controller_error_only_when_state_2_is_seen_without_active():
    c, s = _ctl(), _Sock()
    for st in (3, 98, 99):                       # waiting, never an error
        assert _tick(c, 0.0, _obs(state=st), s) is None
        assert c.phase == "arm" and c.error is None
    assert _tick(c, 0.1, _obs(state=2), s) is None
    assert c.phase == "error" and "Run entered" in c.error and s.sent == []
    # with an ARM sent and a board-reported cause, the cause is named
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1), s)
    _tick(c, 0.02, _obs(state=2, err=2), s)
    assert c.phase == "error" and "no card" in c.error
    # State 2 WITH the log active is not an error
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, tag=TAG, idx=1), s)
    assert c.phase == "open"
    _tick(c, 1.0, _obs(state=2, flags=ACT, tag=TAG, idx=1), s)
    assert c.phase == "open" and c.error is None


def test_controller_idle_refusal_is_not_read_within_50_ms_of_the_last_arm():
    c, s = _ctl(retry_s=0.1), _Sock()
    assert _tick(c, 1.00, _obs(state=1, err=2), s) == hil.HIL_CTL_CMD_ARM   # err is stale at this instant
    assert _tick(c, 1.04, _obs(state=1, err=2), s) is None
    assert c.phase == "arm" and c.error is None                  # too soon to be the answer
    assert _tick(c, 1.06, _obs(state=1, err=2), s) is None
    # RE-PIN (round 2): old - an error 50 ms after the ARM was the refusal (error at t=1.06);
    # new - the error equals the one on the frame BEFORE the ARM, so it is read only after it has
    # persisted 2 x retry_s with 2 ARMs sent (see the round-2 test for the full timing).
    assert c.phase == "arm" and c.error is None
    # a pending flag or an active log is never a refusal
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1), s)
    _tick(c, 0.5, _obs(state=1, err=3, flags=PEND), s)
    assert c.phase == "arm" and c.error is None


def test_controller_other_tag_active_is_not_ours():
    c, s = _ctl(retry_s=0.1), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, tag=0x22222222, idx=9), s)
    assert c.phase == "arm" and c.blg_name is None


def test_controller_open_to_run_and_run_near_open_at_the_first_state_2_frame():
    # open at board 1.000000 s with a 300 ms open stall; Run 250 ms later: near
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, tag=TAG, idx=3, board_us=1_000_000, open_ms=300), s)
    assert c.phase == "open" and c.blg_name == "HL0003.BLG" and c.open_ms == 300
    _tick(c, 0.1, _obs(state=1, flags=ACT, tag=TAG, idx=3, board_us=1_100_000, open_ms=300), s)
    assert c.open_to_run_ms is None                        # computed only at State 2
    _tick(c, 0.25, _obs(state=2, flags=ACT, tag=TAG, idx=3, board_us=1_250_000, open_ms=300), s)
    assert c.open_to_run_ms == pytest.approx(250.0) and c.run_near_open is True
    # a later State-2 frame does not recompute
    _tick(c, 9.0, _obs(state=2, flags=ACT, tag=TAG, idx=3, board_us=9_000_000, open_ms=300), s)
    assert c.open_to_run_ms == pytest.approx(250.0)
    sm = c.summary()
    assert sm["open_to_run_ms"] == pytest.approx(250.0) and sm["run_near_open"] is True
    assert sm["run_near_open_margin_ms"] == 100
    # exactly open_ms + 100 ms is NOT near (strict less-than); one ms less is
    for run_us, near in ((1_400_000, False), (1_399_000, True)):
        c, s = _ctl(), _Sock()
        _tick(c, 0.0, _obs(state=1, flags=ACT, tag=TAG, idx=1, board_us=1_000_000, open_ms=300), s)
        _tick(c, 0.4, _obs(state=2, flags=ACT, tag=TAG, idx=1, board_us=run_us, open_ms=300), s)
        assert c.run_near_open is near, run_us
    # the board clock wraps at 2**32 us
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, tag=TAG, idx=1, board_us=0xFFFFF000, open_ms=0), s)
    _tick(c, 0.1, _obs(state=2, flags=ACT, tag=TAG, idx=1, board_us=0x1000, open_ms=0), s)
    assert c.open_to_run_ms == pytest.approx(8.192) and c.run_near_open is True


def test_controller_closes_after_run_exit_plus_delay_then_finishes():
    c, s = _ctl(retry_s=0.1, close_delay_s=0.5), _Sock()
    live = dict(flags=ACT, tag=TAG, idx=2)
    _tick(c, 0.0, _obs(state=1, board_us=1_000_000, **live), s)
    _tick(c, 1.0, _obs(state=2, board_us=2_000_000, **live), s)
    assert c.seen_run and c.run_exit_t is None
    _tick(c, 5.0, _obs(state=1, board_us=6_000_000, **live), s)
    assert c.run_exit_t == 5.0 and c.phase == "open"
    assert _tick(c, 5.4, _obs(state=1, **live), s) is None and s.sent == []
    assert _tick(c, 5.5, _obs(state=1, **live), s) == hil.HIL_CTL_CMD_CLOSE
    assert c.phase == "close" and s.sent == [hil.pack_ctl(2, TAG)]
    assert _tick(c, 5.55, _obs(state=1, **live), s) is None          # retry spacing
    assert _tick(c, 5.6, _obs(state=1, **live), s) == hil.HIL_CTL_CMD_CLOSE
    # closing, then closed: no more sends
    assert _tick(c, 5.7, _obs(state=1, flags=CLOSING, tag=TAG, idx=2), s) is None
    n = len(s.sent)
    assert _tick(c, 5.8, _obs(state=1, flags=CLOSED | hil.RLOG_F_HIL, tag=TAG, idx=2), s) is None
    assert c.phase == "closed" and len(s.sent) == n
    assert _tick(c, 9.0, _obs(state=1), s) is None and len(s.sent) == n


def test_controller_finish_sends_one_close_only_while_open():
    s = _Sock()
    c = _ctl()
    c.finish(s, ("x", 1))
    assert s.sent == []                                       # wait / arm: nothing
    c.phase = "open"
    c.finish(s, ("x", 1))
    assert s.sent == [hil.pack_ctl(2, TAG)] and c.closes_sent == 1
    for ph in ("closed", "error", "unsupported"):
        c, s2 = _ctl(), _Sock()
        c.phase = ph
        c.finish(s2, ("x", 1))
        assert s2.sent == []


def test_controller_gives_up_after_max_arms():
    c, s = _ctl(retry_s=0.0), _Sock()
    for k in range(hil.SdLogController.MAX_ARMS):
        assert _tick(c, float(k), _obs(state=1), s) == hil.HIL_CTL_CMD_ARM
    assert _tick(c, 99.0, _obs(state=1), s) is None
    assert c.phase == "error" and "no Run log after" in c.error


# ─────────────────────────────────────────────────────────────────────────
# 5. main(): wire streams, the CSV tail and the sidecar (scripted board)
# ─────────────────────────────────────────────────────────────────────────

def _run_leg(tmp_path, monkeypatch, frame, extra, duration=0.35, port=58731,
             frames_at=(0,), scenario="steady"):
    clock = tps._FakeClock()
    monkeypatch.setattr(hil.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(hil.time, "sleep", clock.sleep)
    sock = tps._ScriptedRecvSocket(clock, 0.001, {k: frame for k in frames_at})
    monkeypatch.setattr(hil.socket, "socket", lambda *a, **k: sock)
    folder = tmp_path / "hil_report_T"
    folder.mkdir()
    csv_path = str(folder / ("hil_scenario_%s_simple.csv" % scenario))
    rc = hil.main(["--teensy-ip", "127.0.0.1", "--port", str(port), "--bind-port", "0",
                   "--rate", "1000", "--csv", csv_path, "--scenario", scenario,
                   "--electrical", "simple", "--duration", str(duration)] + list(extra))
    assert rc == 0
    with open(csv_path, newline="") as fh:
        rd = csv.reader(fh)
        header = next(rd)
        rows = list(rd)
    with open(hil.meta_path_for(csv_path)) as fh:
        meta = json.load(fh)
    return sock, header, rows, meta, csv_path


def test_sd_log_off_sends_no_control_frame_and_records_the_tail(tmp_path, monkeypatch):
    sock, header, rows, meta, _p = _run_leg(tmp_path, monkeypatch,
                                            _frame65(state=1), [], port=58731,
                                            frames_at=(5,))
    assert sock.sent, "sanity: injection frames were sent"
    assert {len(d) for d in sock.sent} == {40}                # only injection frames
    assert not any(d[0] == hil.HIL_SYNC_CTL for d in sock.sent)
    assert meta["config"]["sd_log"]["enabled"] is False
    assert meta["results"]["sd_log"] is None
    # the tail: last 20 columns, populated once the frame landed, host count blank
    tail = header[-20:]
    assert tail == list(hil.OBS_EXT_FIELDS) + ["host_la_sent_33"]
    bu = header.index("board_us")
    assert rows[0][bu] == "" and rows[-1][bu] == str(EXT_VALUES["board_us"])
    assert rows[-1][header.index("rlog_tag")] == str(EXT_VALUES["rlog_tag"])
    assert rows[-1][header.index("host_la_sent_33")] == ""    # no look-ahead commander


def test_csv_tail_is_blank_on_an_18_byte_board_and_sd_log_reports_unsupported(tmp_path, monkeypatch):
    old = tps._make_output_frame(state=1, mppt_cnt=19, error_code=0)
    assert len(old) == 18
    sock, header, rows, meta, _p = _run_leg(tmp_path, monkeypatch, old,
                                            ["--sd-log", "on"], port=58732)
    assert {len(d) for d in sock.sent} == {40}                # unsupported: nothing sent
    for name in list(hil.OBS_EXT_FIELDS) + ["host_la_sent_33"]:
        j = header.index(name)
        assert all(r[j] == "" for r in rows), name
    assert meta["config"]["sd_log"]["enabled"] is True
    assert meta["results"]["sd_log"]["phase"] == "unsupported"


def test_sd_log_on_sends_arm_frames_with_the_csv_run_tag_and_records_the_sidecar(tmp_path, monkeypatch):
    sock, header, rows, meta, csv_path = _run_leg(
        tmp_path, monkeypatch, _frame65(state=1, rlog_flags=0, rlog_err=0, rlog_tag=0),
        ["--sd-log", "on"], port=58733, frames_at=range(0, 400))
    label = hil.sd_log_run_label(csv_path)
    tag = hil.sd_log_run_tag(label)
    ctl = [d for d in sock.sent if len(d) == 8]
    assert ctl, "the arm frame was never sent (mechanism did not fire)"
    assert all(d == hil.pack_ctl(hil.HIL_CTL_CMD_ARM, tag) for d in ctl)
    assert len(ctl) >= 2                                       # retried
    cfg = meta["config"]["sd_log"]
    assert cfg["enabled"] is True and cfg["tag"] == tag and cfg["label"] == label
    assert cfg["leg"] == "steady" and cfg["tag_hex"] == "0x%08X" % tag
    assert cfg["source"] == "cli"
    assert meta["results"]["sd_log"]["arms_sent"] == len(ctl)
    # the injection stream is the same 40-byte frames as the off run
    assert {len(d) for d in sock.sent} == {8, 40}


# ─────────────────────────────────────────────────────────────────────────
# 6. PiCommander streams are unchanged (captured pre-WQ-068 digests)
# ─────────────────────────────────────────────────────────────────────────

# Captured with the pre-WQ-068 hil_plant_sim.py (main 8f071da): the first 20 s
# of the commander of each scenario, release_late() before tick() as main()
# does: (packets, sha256 over the packets in send order).
# RE-PINNED by WQ-070 Look-Ahead Grid Sampling (D-136): ("share-step", True)
# moved because the timeline look-ahead peeks the next grid points rounded to
# 1 ns (4.02 + 0.02 = 4.039999999999999 missed the 4.04 ramp entry on 98
# frames).  Old value (1001,
# "4e309220fb943572a99b585f02bfda48c5116a1f33b6e63c506d5b4e762057a0").  The
# three other streams (both 22-byte ones included) are unchanged.
CAPTURED_STREAMS = {
    ("share-step", True): (1001, "9acca8f4a67d8bbf51e9f28f92afa220653c1277bfac79adce97e62318579bd2"),
    ("share-step", False): (1001, "b7cf49130358a2a54a57118934ccd9521f3d81b5de5a0f64d1929f685fdb8046"),
    ("charge-cruise", False): (1001, "241a55b13912c8a45efa8ff810442794c6fb7395f889f6cd048f0c3cd8ae17e5"),
    ("charge-cruise", True): (1001, "2f532b27997bfc7d807c89bcae1f8bf36e5865616da3d845919bbdfe47d9be26"),
}


@pytest.mark.parametrize("name,la", sorted(CAPTURED_STREAMS))
def test_command_stream_equals_the_captured_pre_wq068_digest(name, la):
    meta = hil.SCENARIOS[name]
    cmd = hil.PiCommander(meta.get("pi_timeline"), mute_after=meta.get("pi_mute_after_s"),
                          lookahead=la, la_faults=None)
    h, n = hashlib.sha256(), 0
    for ms in range(0, 20001):
        t = ms / 1000.0
        if cmd.lookahead:
            late = cmd.release_late(t)
            if late is not None:
                h.update(late)
                n += 1
        p = cmd.tick(t)
        if p is not None:
            h.update(p)
            n += 1
    assert n > 0
    assert (n, h.hexdigest()) == CAPTURED_STREAMS[(name, la)]


def test_constants_hash_is_the_captured_main_value():
    # Captured on main (WQ-068 must not move a plant model value): the
    # protocol constants of the control frame, the tail and the Run log are
    # excluded from the hash.
    got = hil.constants_hash(hil.collect_model_constants())
    assert got == "0a5803037b14a7a92cb6f1fd36dff2a9380e4578d00cee99640ac7e7fe3cd8d2"


# ─────────────────────────────────────────────────────────────────────────
# 7. The fw39 checks scored from the frame tail, and the logging A/B judge
# ─────────────────────────────────────────────────────────────────────────

CSV_COLS = ["t", "state", "current", "board_us", "loop_seq", "drive_tick_seq",
            "drive_tick_last_us", "loop_period_max_us", "ff_bits", "ff_frame",
            "ff_ph_err", "ff_x_read", "la_rx_count", "rlog_flags",
            "host_la_sent_33"]


def _write_csv(path, n_run=12000, n_idle=500, active=True, drive_us=2000.0,
               bad_phase_at=None, x_at=None, la_extra=0, host_col=True,
               tail=True, active_frac=1.0, idle_la=0, active_from_idle=True, active_last=0):
    """One frame per row, 1 ms apart. State 1 for n_idle rows, then State 2.
    The drive tick fires every `drive_us` us; the host and board 33-byte counts
    advance every 20 rows (50 Hz) and the board counts `idle_la` extra
    packets during Idle (which only a whole-run comparison sees)."""
    cols = [c for c in CSV_COLS if host_col or c != "host_la_sent_33"]
    if not tail:
        cols = ["t", "state", "current"]
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for k in range(n_idle + n_run):
            st = 1 if k < n_idle else 2
            kr = max(0, k - n_idle)
            la_host = kr // 20
            la_board = la_host + (idle_la if k >= 1 else 0) + (la_extra if k >= n_idle + n_run - 1 else 0)
            ph = 0.2 if k % 2 else -0.2
            if bad_phase_at is not None and k == n_idle + bad_phase_at:
                ph = 0.75
            x = 1.0
            if x_at is not None and k >= n_idle + x_at:
                x = 2.0
            run_idx = k - n_idle
            act = (active and ((st == 1 and active_from_idle)
                               or (st == 2 and run_idx < n_run * active_frac)))                 or (st == 2 and run_idx >= n_run - active_last)
            row = {"t": "%.6f" % (k / 1000.0), "state": st, "current": 0.0,
                   "board_us": 1_000_000 + k * 1000, "loop_seq": k & 255,
                   "drive_tick_seq": int(k * 1000 / drive_us) & 255,
                   "drive_tick_last_us": int(drive_us), "loop_period_max_us": 1100,
                   "ff_bits": 0x1F, "ff_frame": (kr // 20) & 0xFFFF, "ff_ph_err": ph,
                   "ff_x_read": x, "la_rx_count": la_board,
                   "rlog_flags": (hil.RLOG_F_ACTIVE if act else 0) | hil.RLOG_F_CARD,
                   "host_la_sent_33": (la_host if st == 2 else 0) + 7}
            w.writerow([row[c] for c in cols])


def _spec_pending():
    return {"lookahead_rate": rhs._fw39_la_spec(),
            "pending": [rhs._FW39_PENDING_WQ055, rhs._FW39_PENDING_PHASE,
                        rhs._FW39_PENDING_LA_RX]}


def _checks(path, spec=None, sent_33=None, duration=14.0):
    spec = spec or _spec_pending()
    n_run_rows = 12000
    meta = {"results": {"pi_lookahead_counts": {"sent_33": sent_33 if sent_33 is not None else n_run_rows // 20,
                                                "frames": n_run_rows // 20}},
            "config": {"pi_lookahead": True}}
    m = rhs.scan_fw39(path, spec, meta, duration)
    return {c["name"]: c for c in rhs.judge_fw39(spec, m)}


def test_the_three_fw39_checks_score_from_a_synthetic_65_byte_csv(tmp_path):
    p = str(tmp_path / "x.csv")
    _write_csv(p)
    c = _checks(p)
    for n in ("fw39_drive_tick_wq055", "fw39_ff_phase_error", "fw39_lookahead_rx_rate"):
        assert c[n]["passed"], (n, c[n]["detail"])
        assert not c[n].get("pending"), n                 # scored, not PENDING
    assert "State-2 span" in c["fw39_lookahead_rx_rate"]["detail"]
    assert "n_new" not in c["fw39_ff_phase_error"]["detail"]
    assert "599 new" in c["fw39_ff_phase_error"]["detail"]


def test_the_three_fw39_checks_stay_pending_on_an_18_byte_csv(tmp_path):
    p = str(tmp_path / "old.csv")
    _write_csv(p, tail=False)                             # no tail columns at all
    c = _checks(p)
    for n in ("fw39_drive_tick_wq055", "fw39_ff_phase_error", "fw39_lookahead_rx_rate"):
        assert c[n]["passed"] and c[n]["pending"], n
        assert c[n]["detail"].startswith("PENDING (not scored)")
        assert "18-byte frame" in c[n]["detail"]
    # a CSV that has the tail columns but only blank cells (an 18-byte board)
    p2 = str(tmp_path / "blank.csv")
    with open(p2, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLS)
        for k in range(300):
            w.writerow(["%.3f" % (k / 1000.0), 2, 0.0] + [""] * (len(CSV_COLS) - 3))
    c = _checks(p2)
    assert all(c[n].get("pending") for n in ("fw39_drive_tick_wq055", "fw39_ff_phase_error",
                                             "fw39_lookahead_rx_rate"))


def test_each_broken_bound_fails_its_own_check(tmp_path):
    base = _checks_for(tmp_path, "ok")
    three = ("fw39_drive_tick_wq055", "fw39_ff_phase_error", "fw39_lookahead_rx_rate")
    assert all(base[n]["passed"] and not base[n].get("pending") for n in three)
    # D-623: one frame with |phase error| > 0.5
    c = _checks_for(tmp_path, "ph", bad_phase_at=5000)
    assert not c["fw39_ff_phase_error"]["passed"] and "1 over" in c["fw39_ff_phase_error"]["detail"]
    assert c["fw39_drive_tick_wq055"]["passed"] and c["fw39_lookahead_rx_rate"]["passed"]
    # the read position at DRIVE_FF_X_HOLD (2.0)
    c = _checks_for(tmp_path, "x", x_at=3000)
    assert not c["fw39_ff_phase_error"]["passed"] and "at the hold" in c["fw39_ff_phase_error"]["detail"]
    assert c["fw39_drive_tick_wq055"]["passed"]
    # the board count off the host count by 10
    c = _checks_for(tmp_path, "la", la_extra=10)
    assert not c["fw39_lookahead_rx_rate"]["passed"]
    assert c["fw39_ff_phase_error"]["passed"]
    # drive tick 2400 us
    c = _checks_for(tmp_path, "dt", drive_us=2400.0)
    assert not c["fw39_drive_tick_wq055"]["passed"]
    assert c["fw39_ff_phase_error"]["passed"] and c["fw39_lookahead_rx_rate"]["passed"]


def _checks_for(tmp_path, tag, **kw):
    p = str(tmp_path / ("c_%s.csv" % tag))
    _write_csv(p, **kw)
    return _checks(p)


def test_lookahead_rx_uses_the_state_2_host_delta_and_falls_back_without_the_column(tmp_path):
    # The board counted 25 extra packets during Idle; the run-only sidecar count is exact.
    with_col = str(tmp_path / "with.csv")
    _write_csv(with_col, idle_la=25)
    c = _checks(with_col, sent_33=600)
    d = c["fw39_lookahead_rx_rate"]
    # branch 1: the State-2 span of the CSV's own columns (the Idle packets drop out)
    assert d["passed"], d["detail"]
    assert "the State-2 span" in d["detail"] and "no host_la_sent_33 column" not in d["detail"]
    # branch 2: no host column -> whole-run counts from the sidecar; the Idle packets now count
    no_col = str(tmp_path / "nocol.csv")
    _write_csv(no_col, idle_la=25, host_col=False)
    c = _checks(no_col, sent_33=600)
    d = c["fw39_lookahead_rx_rate"]
    assert "no host_la_sent_33 column" in d["detail"] and "the State-2 span" not in d["detail"]
    assert not d["passed"]                                 # 625 board vs 600 sent
    c = _checks(no_col, sent_33=625)
    assert c["fw39_lookahead_rx_rate"]["passed"]           # the fallback compares whole-run counts


def test_scan_obs_tail_reports_the_active_fraction(tmp_path):
    p = str(tmp_path / "a.csv")
    _write_csv(p, active=True)
    ra = rhs._scan_obs_tail(p)["rlog_active"]
    assert ra["n_scored"] > 10000 and ra["frac"] == pytest.approx(1.0)
    _write_csv(p, active=False)
    ra = rhs._scan_obs_tail(p)["rlog_active"]
    assert ra["n_active"] == 0 and ra["frac"] == 0.0


# --- the logging A/B judge -----------------------------------------------

AB = hil.SD_LOG_AB_SCENARIO
PARTNER = hil.SD_LOG_AB_PARTNER


def _ab(tmp_path, tag, on_kw=None, off_kw=None, res=None):
    d = tmp_path / ("ab_" + tag)
    d.mkdir()
    on = str(d / ("hil_scenario_%s_hifi.csv" % AB))
    off = str(d / ("hil_scenario_%s_hifi.csv" % PARTNER))
    _write_csv(on, **(on_kw or {}))
    _write_csv(off, **dict({"active": False}, **(off_kw or {})))
    sd = {"blg_name": "HL0004.BLG", "phase": "closed", "records": 14000, "dropped": 0,
          "open_ms": 80, "close_ms": 40, "tag_hex": "0xCAFEF00D", "error": None,
          "open_to_run_ms": 900.0, "run_near_open": False, "run_near_open_margin_ms": 100}
    sd.update(res or {})
    spec = rhs.FAULT_EXPECTATIONS[AB]["fw39"]
    meta = {"results": {"sd_log": sd, "pi_lookahead_counts": {"sent_33": 600, "frames": 600}},
            "config": {"pi_lookahead": True}}
    m = rhs.scan_fw39(on, spec, meta, 14.0)
    return {c["name"]: c for c in rhs.judge_fw39(spec, m)}


def test_ab_judge_passes_a_clean_pair_and_reports_the_difference(tmp_path):
    c = _ab(tmp_path, "ok")
    assert c["sd_log_opened"]["passed"], c["sd_log_opened"]["detail"]
    t = c["sd_log_ab_loop_timing"]
    assert t["passed"], t["detail"]
    assert "logging ON vs OFF" in t["detail"] and "diff" in t["detail"]


def test_ab_judge_fails_not_measured_when_the_logging_leg_is_under_99_percent_active(tmp_path):
    c = _ab(tmp_path, "low", on_kw={"active_frac": 0.9, "active_from_idle": True})
    t = c["sd_log_ab_loop_timing"]
    assert not t["passed"] and "A/B not measured" in t["detail"]
    # at 99.5 % the pair still counts
    c = _ab(tmp_path, "edge", on_kw={"active_frac": 0.995})
    assert c["sd_log_ab_loop_timing"]["passed"], c["sd_log_ab_loop_timing"]["detail"]
    # a leg whose log never became active
    c = _ab(tmp_path, "none", on_kw={"active": False})
    assert not c["sd_log_ab_loop_timing"]["passed"]
    assert "A/B not measured" in c["sd_log_ab_loop_timing"]["detail"]


def test_ab_judge_fails_not_measured_when_the_partner_has_any_active_frame(tmp_path):
    c = _ab(tmp_path, "partner", off_kw={"active": False, "active_last": 5})
    t = c["sd_log_ab_loop_timing"]
    assert not t["passed"] and "A/B not measured" in t["detail"]
    assert "need 0" in t["detail"]


def test_ab_judge_sd_log_opened_fails_when_the_run_started_too_near_the_open(tmp_path):
    c = _ab(tmp_path, "near", res={"run_near_open": True, "open_to_run_ms": 120.0})
    o = c["sd_log_opened"]
    assert not o["passed"] and "RUN TOO CLOSE TO THE OPEN" in o["detail"]
    assert c["sd_log_ab_loop_timing"]["passed"]            # the timing itself is separate
    c = _ab(tmp_path, "err", res={"error": "no card", "blg_name": None})
    assert not c["sd_log_opened"]["passed"] and "NOT OPENED" in c["sd_log_opened"]["detail"]


def test_ab_judge_partner_csv_missing_fails_not_measured(tmp_path):
    d = tmp_path / "ab_missing"
    d.mkdir()
    on = str(d / ("hil_scenario_%s_hifi.csv" % AB))
    _write_csv(on)
    spec = rhs.FAULT_EXPECTATIONS[AB]["fw39"]
    m = rhs.scan_fw39(on, spec, {"results": {"sd_log": {"blg_name": "HL0001.BLG"}}}, 14.0)
    t = {c["name"]: c for c in rhs.judge_fw39(spec, m)}["sd_log_ab_loop_timing"]
    assert not t["passed"] and "A/B NOT MEASURED" in t["detail"]


def test_ab_judge_no_sd_log_record_fails_opened(tmp_path):
    d = tmp_path / "ab_norec"
    d.mkdir()
    on = str(d / ("hil_scenario_%s_hifi.csv" % AB))
    _write_csv(on)
    _write_csv(str(d / ("hil_scenario_%s_hifi.csv" % PARTNER)), active=False)
    spec = rhs.FAULT_EXPECTATIONS[AB]["fw39"]
    m = rhs.scan_fw39(on, spec, {"results": {}}, 14.0)
    o = {c["name"]: c for c in rhs.judge_fw39(spec, m)}["sd_log_opened"]
    assert not o["passed"] and "no sd_log record in the sidecar" in o["detail"]


# --- suite argv ----------------------------------------------------------

def _args(**kw):
    import argparse
    base = dict(out="/tmp/hil_report_test", only=[], skip=[], replay_only=False,
                scenarios_only=True, electrical_pref="hifi", teensy_ip="192.168.1.50",
                port=5001, settle_s=5.0, keep_going=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_suite_sd_log_flag_is_passed_through_only_when_on_or_off():
    def argv_of(name, **kw):
        plan = rhs.build_plan(_args(only=[name], **kw))
        return next(p for p in plan if p["name"] == name)["argv"]
    assert "--sd-log" not in argv_of("steady")
    assert "--sd-log" not in argv_of("steady", sd_log="scenario")
    a = argv_of("steady", sd_log="on")
    assert a[a.index("--sd-log") + 1] == "on"
    a = argv_of("steady", sd_log="off")
    assert a[a.index("--sd-log") + 1] == "off"


# ─────────────────────────────────────────────────────────────────────────
# 8. hil_sd_log.py
# ─────────────────────────────────────────────────────────────────────────

def _blg(path, ptype, tag=None):
    data = bytearray(tdb.pack_header_v10(profile_type=ptype))
    if tag is not None:
        struct.pack_into("<I", data, 28, tag)
    with open(path, "wb") as fh:
        fh.write(bytes(data))


def _sidecar(folder, leg, tag, blg, enabled=True, phase="closed", error=None):
    folder.mkdir(parents=True, exist_ok=True)
    csv_path = folder / ("hil_scenario_%s_hifi.csv" % leg)
    csv_path.write_text("t\n")
    meta = {"config": {"sd_log": {"enabled": enabled, "tag": tag, "leg": leg,
                                  "label": "%s/%s" % (folder.name, csv_path.name)}},
            "results": {"sd_log": {"blg_name": blg, "phase": phase, "error": error}}}
    with open(str(csv_path) + ".meta.json", "w") as fh:
        json.dump(meta, fh)
    return str(csv_path)


def test_hil_sd_log_card_leg_and_ambiguity(tmp_path, capsys):
    card = tmp_path / "card"
    card.mkdir()
    _blg(str(card / "HL0001.BLG"), 0x20, 0xAAAA0001)
    _blg(str(card / "HL0002.BLG"), 0x20, 0xBBBB0002)
    _blg(str(card / "HL0003.BLG"), 0x20, 0xDDDD0004)       # no sidecar
    _blg(str(card / "RL0004.BLG"), 0x10)
    _blg(str(card / "TP0005.BLG"), 0x02)
    (card / "notes.txt").write_text("x")
    root = tmp_path / "res"
    _sidecar(root / "hil_report_A", "sd-log-ab-meas-ff", 0xAAAA0001, "HL0001.BLG")
    _sidecar(root / "hil_report_A", "other", 0xBBBB0002, "HL0009.BLG")   # renamed file
    _sidecar(root / "hil_report_B", "off-leg", 0xEEEE0005, None, enabled=False)
    rc = sdl.main(["card", str(card), "--results", str(root)])
    out = capsys.readouterr().out
    assert rc == 1                                          # one NO MATCH
    assert "HL0001.BLG" in out and "hil_report_A / sd-log-ab-meas-ff" in out
    assert "HL0002.BLG" in out and "the sidecar recorded HL0009.BLG" in out
    assert "HL0003.BLG" in out and "NO MATCH" in out
    assert "RL0004.BLG" in out and "not a HIL Run log" in out
    assert "TP0005.BLG" in out and "not a HIL Run log" in out
    assert "notes.txt" not in out
    # a leg back to its file on the card
    rc = sdl.main(["leg", str(root / "hil_report_A"), "sd-log-ab-meas-ff", "--card", str(card)])
    out = capsys.readouterr().out
    assert rc == 0 and "0xAAAA0001" in out and "on the card: HL0001.BLG" in out
    assert sdl.main(["leg", str(root / "hil_report_A"), "no-such-leg"]) == 1
    # an ambiguous tag: two legs share it
    _sidecar(root / "hil_report_C", "twin", 0xAAAA0001, "HL0001.BLG")
    rc = sdl.main(["card", str(card), "--results", str(root)])
    out = capsys.readouterr().out
    assert rc == 1 and "AMBIGUOUS" in out
    assert "hil_report_A/sd-log-ab-meas-ff" in out and "hil_report_C/twin" in out


def test_hil_sd_log_empty_card_and_non_blg(tmp_path, capsys):
    card = tmp_path / "empty"
    card.mkdir()
    (card / "BAD.BLG").write_bytes(b"not a blg file at all, no magic here........")
    assert sdl.main(["card", str(card), "--results", str(tmp_path)]) == 1
    assert "no BLG files" in capsys.readouterr().out
    assert sdl.read_blg_header(str(card / "BAD.BLG")) is None


# ─────────────────────────────────────────────────────────────────────────
# 9. decode_benchlog: prefix, run tag, close reasons 7 / 8
# ─────────────────────────────────────────────────────────────────────────

def _v10(ptype, reason, tag=None):
    data = bytearray(tdb.pack_header_v10(profile_type=ptype))
    if tag is not None:
        struct.pack_into("<I", data, 28, tag)
    data = bytes(data)
    for i in range(3):
        data += tdb.pack_record_v10(i * 1000)
    data += tdb.pack_trailer(records_written=3, dropped=0, close_reason=reason,
                             record_size=tdb.RECORD_SIZE_V10)
    return data


def test_decode_run_logs_report_prefix_tag_and_close_reasons():
    r = dec.decode_blg(_v10(0x20, 8, tag=0xCAFEF00D))
    assert r.prefix == "HL" and r.run_tag == 0xCAFEF00D
    assert r.report_lines[0].endswith(" run_log=HL run_tag=0xCAFEF00D")
    assert r.trailer["close_reason"] == 8 and r.trailer["close_reason_str"] == "test_entry"
    assert any("close_reason=test_entry" in ln for ln in r.report_lines)
    r = dec.decode_blg(_v10(0x10, 7))
    assert r.prefix == "RL" and r.run_tag is None
    assert r.report_lines[0].endswith(" run_log=RL")
    assert "run_tag" not in r.report_lines[0]
    assert r.trailer["close_reason"] == 7 and r.trailer["close_reason_str"] == "disarm"
    assert dec.CLOSE_REASONS[7] == "disarm" and dec.CLOSE_REASONS[8] == "test_entry"
    assert r.warnings == [] or not any("trailer" in w for w in r.warnings)


def test_decode_run_log_capped_at_the_preallocation_has_a_trailer():
    # WQ-080 (D-150): close reason 9 = the log reached its preallocation. Without the table
    # entry the trailer is not recognised and decodes as a data record.
    assert dec.CLOSE_REASONS[9] == "prealloc_full"
    r = dec.decode_blg(_v10(0x10, 9))
    assert r.trailer is not None and r.trailer["close_reason"] == 9
    assert r.trailer["close_reason_str"] == "prealloc_full"
    assert r.trailer["records_written"] == 3
    assert any("close_reason=prealloc_full" in ln for ln in r.report_lines)


def test_decode_prefix_chain_matches_the_firmware_name_chain():
    f = dec.profile_prefix
    assert (f(0x01), f(0x02), f(0x04), f(0x08)) == ("PS", "TP", "DC", "ML")
    assert f(0x05) == "YP" and f(0x03) == "WP"
    assert f(0x10) == "RL" and f(0x20) == "HL" and f(0x30) == "HL"
    assert f(0x00) == "DC"


def test_decode_banner_of_a_non_run_log_is_the_captured_pre_wq068_line():
    # Captured with the pre-WQ-068 decoder (main 8f071da) on the same synthetic file.
    want = ("[decode_benchlog] version=10 fw_version=39 profile_type=2 start_millis=0 "
            "start_micros=0 K_DROOP=0.300 ohm profile_amp=6.000 profile_b=0.150")
    r = dec.decode_blg(_v10(0x02, 2))
    assert r.report_lines[0] == want
    assert r.prefix == "TP" and r.run_tag is None
    want_q = ("[decode_benchlog] version=10 fw_version=39 profile_type=8 start_millis=0 "
              "start_micros=0 K_DROOP=0.300 ohm profile_amp=6.000 profile_b=0.150")
    assert dec.decode_blg(_v10(0x08, 4)).report_lines[0] == want_q


# ─────────────────────────────────────────────────────────────────────────
# 10. Round 2: boundary tests for the scored bounds (MED-2)
# ─────────────────────────────────────────────────────────────────────────

M32 = 0xFFFFFFFF
THREE = ("fw39_drive_tick_wq055", "fw39_ff_phase_error", "fw39_lookahead_rx_rate")


def _gen_csv(path, n_idle=300, n_run=12000, row_us=1000, bu0=1_000_000,
             la_fn=None, host_fn=None, ph_fn=None, x_fn=None, lmax_fn=None,
             act_fn=None, gap_at=None, gap_us=0, ff_fn=None, loop_seq0=0,
             tick_rows=2):
    """One frame per row `row_us` apart (board clock), State 1 for `n_idle` rows
    then State 2 for `n_run`. The drive tick advances every `tick_rows` rows (so
    its period is exactly tick_rows * row_us). `gap_at` (a run index) inserts
    `gap_us` extra board microseconds BEFORE that row. Board time wraps at 2**32.
    Callables take the run index (-1 in Idle)."""
    la_fn = la_fn or (lambda i: max(i, 0) // 20)
    host_fn = host_fn or la_fn
    ph_fn = ph_fn or (lambda i: 0.2 if i % 2 else -0.2)
    x_fn = x_fn or (lambda i: 1.0)
    lmax_fn = lmax_fn or (lambda i: 1100)
    act_fn = act_fn or (lambda i: True)
    ff_fn = ff_fn or (lambda i: max(i, 0) // 20)
    bu = bu0
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLS)
        for k in range(n_idle + n_run):
            i = k - n_idle
            st = 1 if i < 0 else 2
            if gap_at is not None and i == gap_at:
                bu += gap_us
            w.writerow(["%.6f" % ((k * row_us) / 1e6), st, 0.0, bu & M32,
                        (loop_seq0 + k) & 255, (k // tick_rows) & 255,
                        tick_rows * row_us, lmax_fn(i), 0x1F, ff_fn(i) & 0xFFFF,
                        repr(float(ph_fn(i))), repr(float(x_fn(i))), la_fn(i) & M32,
                        hil.RLOG_F_CARD | (hil.RLOG_F_ACTIVE if act_fn(i) else 0),
                        host_fn(i) if st == 2 else 0])
            bu += row_us


def _scan(path):
    return rhs._scan_obs_tail(path)


def _judged(path, la_faulted=False, sent_33=None):
    spec = {"lookahead_rate": rhs._fw39_la_spec(faulted=la_faulted),
            "pending": [rhs._FW39_PENDING_WQ055, rhs._FW39_PENDING_PHASE,
                        rhs._FW39_PENDING_LA_RX]}
    meta = {"results": {"pi_lookahead_counts": {"sent_33": sent_33 or 0, "frames": 1}},
            "config": {"pi_lookahead": True}}
    m = rhs.scan_fw39(path, spec, meta, 14.0)
    return {c["name"]: c for c in rhs.judge_fw39(spec, m)}, m


def test_frame_gap_exclusion_is_inclusive_at_50_ms(tmp_path):
    base = str(tmp_path / "g0.csv")
    _gen_csv(base)
    s0 = _scan(base)
    assert s0["gaps_excluded"] == 0 and s0["loop"]["mean_us"] == pytest.approx(1000.0)
    # one interval of exactly 50000 us (the extra gap is 49000 on top of the 1000 row step)
    at = str(tmp_path / "g50.csv")
    _gen_csv(at, gap_at=5000, gap_us=49_000)
    s = _scan(at)
    assert s["gaps_excluded"] == 0, "an interval of exactly 50 ms is NOT a gap (inclusive bound)"
    assert s["loop"]["span_us"] == s0["loop"]["span_us"] + 49_000
    over = str(tmp_path / "g50p.csv")
    _gen_csv(over, gap_at=5000, gap_us=49_001)
    s = _scan(over)
    assert s["gaps_excluded"] == 1, "50 ms + 1 us is a gap"
    assert s["loop"]["span_us"] == s0["loop"]["span_us"] - 1000      # the interval is out of the means


def test_gap_frame_lmax_enters_the_max_but_the_interval_leaves_the_mean(tmp_path):
    p = str(tmp_path / "gap60.csv")
    _gen_csv(p, gap_at=4000, gap_us=59_000,
             lmax_fn=lambda i: 9000 if i == 4000 else 1100)
    s = _scan(p)
    assert s["gaps_excluded"] == 1
    assert s["loop"]["mean_us"] == pytest.approx(1000.0)          # the 60 ms interval is excluded
    assert s["loop"]["max_us"] == 9000                            # ...but its frame's lmax is in the max
    # the same lmax on a frame BEFORE the settle window (first 1 s of Run) is not scored
    q = str(tmp_path / "early.csv")
    _gen_csv(q, lmax_fn=lambda i: 9000 if i == 10 else 1100)
    assert _scan(q)["loop"]["max_us"] == 1100
    # an A/B detail names the gap count
    d = str(tmp_path / "ab_gap")
    os.makedirs(d)
    on = os.path.join(d, "hil_scenario_%s_hifi.csv" % hil.SD_LOG_AB_SCENARIO)
    off = os.path.join(d, "hil_scenario_%s_hifi.csv" % hil.SD_LOG_AB_PARTNER)
    _gen_csv(on, gap_at=4000, gap_us=59_000)
    _gen_csv(off, act_fn=lambda i: False)
    spec = rhs.FAULT_EXPECTATIONS[hil.SD_LOG_AB_SCENARIO]["fw39"]
    m = rhs.scan_fw39(on, spec, {"results": {"sd_log": {"blg_name": "HL0001.BLG"}}}, 14.0)
    t = {c["name"]: c for c in rhs.judge_fw39(spec, m)}["sd_log_ab_loop_timing"]
    assert "excluded from the means: 1 vs 0" in t["detail"]


def test_phase_bound_is_inclusive_at_half_a_frame(tmp_path):
    at, over = str(tmp_path / "p05.csv"), str(tmp_path / "p05e.csv")
    _gen_csv(at, ph_fn=lambda i: 0.5 if i == 3000 else 0.2)
    _gen_csv(over, ph_fn=lambda i: 0.5000001 if i == 3000 else 0.2)
    c, _m = _judged(at)
    assert c["fw39_ff_phase_error"]["passed"], c["fw39_ff_phase_error"]["detail"]
    c, _m = _judged(over)
    assert not c["fw39_ff_phase_error"]["passed"] and "1 over" in c["fw39_ff_phase_error"]["detail"]
    neg = str(tmp_path / "p05n.csv")
    _gen_csv(neg, ph_fn=lambda i: -0.5000001 if i == 3000 else 0.2)
    assert not _judged(neg)[0]["fw39_ff_phase_error"]["passed"]       # the bound is on |err|


def test_phase_needs_50_new_frames(tmp_path):
    # ff_frame changes every row for the first n rows of Run, then holds: n_new = n - 1 changes
    # are counted after the first FFL-18 frame of Run
    def run_with(frames_new):
        p = str(tmp_path / ("f%d.csv" % frames_new))
        _gen_csv(p, n_run=1600, ff_fn=lambda i: min(max(i, 0), frames_new))
        return _judged(p)
    c, m = run_with(50)
    assert m["frame"]["phase"]["n_new"] == 50
    assert c["fw39_ff_phase_error"]["passed"] and not c["fw39_ff_phase_error"].get("pending")
    c, m = run_with(49)
    assert m["frame"]["phase"]["n_new"] == 49
    ph = c["fw39_ff_phase_error"]
    assert not ph["passed"] and not ph.get("pending") and "49 new" in ph["detail"]


def test_read_position_bound_is_strictly_below_x_hold(tmp_path):
    just_below = str(tmp_path / "xb.csv")
    _gen_csv(just_below, x_fn=lambda i: 1.9999999 if i > 3000 else 1.0)
    assert _judged(just_below)[0]["fw39_ff_phase_error"]["passed"]
    at_hold = str(tmp_path / "xh.csv")
    _gen_csv(at_hold, x_fn=lambda i: 2.0 if i == 3000 else 1.0)
    c = _judged(at_hold)[0]["fw39_ff_phase_error"]
    assert not c["passed"] and "(1 frames at the hold)" in c["detail"]


def test_ab_active_fraction_bound_at_99_percent(tmp_path):
    # scored span: n_run - 1000 settle rows = 10000 frames; active_n of them have the log ACTIVE
    def verdict(active_n):
        d = tmp_path / ("ab%d" % active_n)
        d.mkdir()
        on = str(d / ("hil_scenario_%s_hifi.csv" % AB))
        off = str(d / ("hil_scenario_%s_hifi.csv" % PARTNER))
        _gen_csv(on, n_run=11000, act_fn=lambda i: i < 1000 + active_n)
        _gen_csv(off, n_run=11000, act_fn=lambda i: False)
        spec = rhs.FAULT_EXPECTATIONS[AB]["fw39"]
        meta = {"results": {"sd_log": {"blg_name": "HL0004.BLG", "run_near_open": False}}}
        m = rhs.scan_fw39(on, spec, meta, 14.0)
        assert m["frame"]["rlog_active"]["n_scored"] == 10000
        return {c["name"]: c for c in rhs.judge_fw39(spec, m)}["sd_log_ab_loop_timing"]
    v = verdict(9890)                                                                       # 98.9 %
    assert not v["passed"] and "A/B not measured" in v["detail"]
    assert not verdict(9899)["passed"]                                                      # bound - 1 frame
    v = verdict(9900)                                                                       # exactly 99.0 %
    assert v["passed"] and "A/B not measured" not in v["detail"]
    assert verdict(9910)["passed"]                                                          # 99.1 %


def _la_count_case(tmp_path, tag, extra, scale):
    p = str(tmp_path / ("la_%s.csv" % tag))
    _gen_csv(p, la_fn=lambda i: (max(i, 0) // 20) * scale + (extra if i == 11999 else 0),
             host_fn=lambda i: (max(i, 0) // 20) * scale)
    c, m = _judged(p, la_faulted=True, sent_33=1)        # faulted: the rate is not scored here
    return c["fw39_lookahead_rx_rate"], m["frame"]["la_rx"]


def test_count_tolerance_constant_and_proportional_terms(tmp_path):
    for scale, label in ((1, "constant"), (200, "proportional")):
        d0, la = _la_count_case(tmp_path, "z%d" % scale, 0, scale)
        assert d0["passed"] and "the State-2 span" in d0["detail"]
        sent = la["run_host_delta"]
        bound = 3 + 0.002 * sent
        ok_extra = int(bound)                    # largest integer difference inside the bound
        if scale == 1:
            assert sent < 1000 and ok_extra == 4          # the constant term decides (600 sent: 3 + 1.2)
        else:
            assert sent > 50000 and ok_extra > 100        # the proportional term decides
        d, _ = _la_count_case(tmp_path, "i%d" % scale, ok_extra, scale)
        assert d["passed"], (label, d["detail"])
        d, _ = _la_count_case(tmp_path, "o%d" % scale, ok_extra + 1, scale)
        assert not d["passed"], (label, d["detail"])
    # the other direction: the board count BELOW the host count by more than the bound fails too
    p = str(tmp_path / "la_neg.csv")
    _gen_csv(p, la_fn=lambda i: max(i, 0) // 20 - (6 if i == 11999 else 0),
             host_fn=lambda i: max(i, 0) // 20)
    assert not _judged(p, la_faulted=True)[0]["fw39_lookahead_rx_rate"]["passed"]


def test_drive_tick_bound_is_2_percent_of_2000_us(tmp_path):
    def verdict(row_us):
        p = str(tmp_path / ("dt%d.csv" % row_us))
        _gen_csv(p, row_us=row_us, tick_rows=1)          # one drive tick per frame: the mean is exactly row_us
        return _judged(p)[0]["fw39_drive_tick_wq055"]
    for row_us in (2000, 2039, 2040, 1961, 1960):        # 2040 = +2 %, 1960 = -2 % (inclusive)
        assert verdict(row_us)["passed"], row_us
    for row_us in (2041, 1959, 2200, 1800):              # just outside, and well outside
        assert not verdict(row_us)["passed"], row_us


def test_rx_rate_bound_is_1_percent_of_50_hz(tmp_path):
    def verdict(hz):
        p = str(tmp_path / ("hz%d.csv" % round(hz * 10)))
        fn = lambda i: int(max(i, 0) * 1000 * hz / 1e6)
        _gen_csv(p, la_fn=fn, host_fn=fn)
        c, m = _judged(p)
        return c["fw39_lookahead_rx_rate"], m["frame"]["la_rx"]["run_rate_hz"]
    for hz in (50.0, 50.3, 49.7):
        v, rate = verdict(hz)
        assert v["passed"], (hz, rate, v["detail"])
    for hz in (50.7, 49.3):
        v, rate = verdict(hz)
        assert not v["passed"] and "rate" not in "" and "State-2 receive rate" in v["detail"], (hz, rate)


def test_wraps_of_board_clock_u8_sequences_and_u32_count_are_masked(tmp_path):
    p = str(tmp_path / "wrap.csv")
    # board time crosses 2**32 early in Run; la_rx_count crosses 2**32 as well
    _gen_csv(p, bu0=(1 << 32) - 3_000_000,
             la_fn=lambda i: (1 << 32) - 100 + max(i, 0) // 20,
             host_fn=lambda i: max(i, 0) // 20)
    rows = list(csv.DictReader(open(p, newline="")))
    bus = [int(r["board_us"]) for r in rows]
    assert min(bus[:-1]) < 1_000_000 < max(bus[:3000]) and bus[0] > (1 << 31)      # the clock wrapped in the file
    las = [int(r["la_rx_count"]) for r in rows[500:]]
    assert max(las) == (1 << 32) - 1 or las[0] > las[-1]                            # the count wrapped too
    s = _scan(p)
    assert s["gaps_excluded"] == 0                       # u32 mask on d_us: the wrap is not a gap
    assert s["loop"]["n_loops"] == 12000 - 300 - 1000 - 1 + 1 or s["loop"]["n_loops"] > 10000
    assert s["loop"]["mean_us"] == pytest.approx(1000.0)
    assert s["drive"]["mean_us"] == pytest.approx(2000.0)   # the u8 drive_tick_seq mask (and u32 clock)
    assert s["la_rx"]["run_board_delta"] == s["la_rx"]["run_host_delta"]     # the u32 count mask
    c, _m = _judged(p)
    assert all(c[n]["passed"] and not c[n].get("pending") for n in THREE)
    # the loop_seq u8 mask: start near 255
    q = str(tmp_path / "seq.csv")
    _gen_csv(q, loop_seq0=250)
    sq = _scan(q)
    assert sq["loop"]["n_loops"] == sq["loop"]["span_us"] // 1000 and sq["loop"]["mean_us"] == pytest.approx(1000.0)


# ─────────────────────────────────────────────────────────────────────────
# 11. Round 2: controller refusal / lost-log rules
# ─────────────────────────────────────────────────────────────────────────

def test_controller_same_error_as_before_the_arm_needs_two_arms_and_two_retry_intervals():
    # RE-PIN of test_controller_idle_refusal_is_not_read_within_50_ms_of_the_last_arm:
    # old rule: a nonzero rlog_err >= 50 ms after the last ARM was a refusal (error at t=1.06);
    # new rule: an error EQUAL to the pre-arm value becomes a refusal only after it has persisted
    # >= 2 x retry_s with >= 2 arms sent (error at t=1.20 here; nothing at 1.06 or 1.19).
    # binary-exact times (retry 0.125 s) so the 2 x retry_s boundary has no float noise
    c, s = _ctl(retry_s=0.125), _Sock()
    assert _tick(c, 2.000, _obs(state=1, err=2), s) == hil.HIL_CTL_CMD_ARM       # err 2 was already there
    assert _tick(c, 2.060, _obs(state=1, err=2), s) is None
    assert c.phase == "arm" and c.error is None                                  # old rule: error here
    assert _tick(c, 2.125, _obs(state=1, err=2), s) == hil.HIL_CTL_CMD_ARM       # second ARM
    assert _tick(c, 2.234, _obs(state=1, err=2), s) is None
    assert c.phase == "arm" and c.arms_sent == 2
    assert _tick(c, 2.250, _obs(state=1, err=2), s) is None                      # exactly 2 x retry_s
    assert c.phase == "error" and "no card" in c.error
    # one ARM only: never a persisted refusal, however long the same error stands
    c, s = _ctl(retry_s=10.0), _Sock()
    _tick(c, 0.0, _obs(state=1, err=2), s)
    for t in (1.0, 5.0, 9.0):
        _tick(c, t, _obs(state=1, err=2), s)
    assert c.phase == "arm" and c.arms_sent == 1


def test_controller_a_different_error_counts_after_50_ms():
    c, s = _ctl(retry_s=0.1), _Sock()
    _tick(c, 2.00, _obs(state=1, err=1), s)                  # stale err 1 on the frame before the ARM
    assert c.err_before_arm == 1
    _tick(c, 2.04, _obs(state=1, err=2), s)
    assert c.phase == "arm"                                  # < 50 ms after the ARM
    _tick(c, 2.05, _obs(state=1, err=2), s)
    assert c.phase == "error" and "no card" in c.error       # a DIFFERENT error, >= 50 ms (inclusive)
    # a clean pre-arm frame (err 0) then any error is different too
    c, s = _ctl(retry_s=0.1), _Sock()
    _tick(c, 0.0, _obs(state=1), s)
    _tick(c, 0.049, _obs(state=1, err=3), s)
    assert c.phase == "arm"
    _tick(c, 0.06, _obs(state=1, err=3), s)
    assert c.phase == "error" and "open failed" in c.error


@pytest.mark.parametrize("reset_flags,reset_err", [(0, 0), (PEND, 2)])
def test_controller_refusal_timer_resets_when_the_error_clears_or_the_frame_shows_pending(reset_flags, reset_err):
    c, s = _ctl(retry_s=0.125), _Sock()
    _tick(c, 2.000, _obs(state=1, err=2), s)                  # ARM 1, err 2 stands (timer starts)
    _tick(c, 2.125, _obs(state=1, err=2), s)                  # ARM 2
    assert c.err_since_t == 2.0
    _tick(c, 2.1875, _obs(state=1, err=reset_err, flags=reset_flags), s)   # the error clears / PENDING
    assert c.phase == "arm" and c.err_since_t is None
    # the error is back at 2.25: without the reset it would have persisted 0.25 s from 2.0 and fired
    _tick(c, 2.250, _obs(state=1, err=2), s)
    assert c.phase == "arm" and c.error is None and c.err_since_t == 2.25
    _tick(c, 2.375, _obs(state=1, err=2), s)
    assert c.phase == "arm"
    _tick(c, 2.500, _obs(state=1, err=2), s)
    assert c.phase == "error"                                 # 0.25 s after the timer restarted at 2.25


def test_controller_refusal_timer_is_dropped_when_the_log_opens():
    c, s = _ctl(retry_s=0.125), _Sock()
    _tick(c, 2.000, _obs(state=1, err=2), s)
    _tick(c, 2.125, _obs(state=1, err=2), s)
    _tick(c, 2.1875, _obs(state=1, err=2, flags=ACT, tag=TAG, idx=1), s)
    assert c.phase == "open"


def test_controller_lost_log_in_open_and_close_phases():
    live = dict(tag=TAG, idx=2)
    # open phase: nothing ACTIVE / CLOSING / CLOSED for 0.5 s -> error; 0.49 s -> not yet
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    assert c.phase == "open"
    _tick(c, 1.00, _obs(state=1, flags=0, **live), s)
    _tick(c, 1.49, _obs(state=1, flags=0, **live), s)
    assert c.phase == "open"
    _tick(c, 1.50, _obs(state=1, flags=0, **live), s)
    assert c.phase == "error" and "dropped the Run log" in c.error and c.blg_name in c.error
    # the timer restarts when the log is seen again
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 1.00, _obs(state=1, flags=0, **live), s)
    _tick(c, 1.40, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 1.45, _obs(state=1, flags=0, **live), s)
    _tick(c, 1.90, _obs(state=1, flags=0, **live), s)
    assert c.phase == "open"
    # CLOSING never counts as lost (a held-off finish lasts until Run exit)
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    for t in (1.0, 5.0, 20.0, 60.0):
        _tick(c, t, _obs(state=2, flags=CLOSING, **live), s)
    assert c.phase == "open" and c.error is None
    # close phase: ACTIVE gone without CLOSING / CLOSED for 0.5 s -> error
    c, s = _ctl(retry_s=0.1, close_delay_s=0.0), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 0.5, _obs(state=2, flags=ACT, **live), s)
    _tick(c, 1.0, _obs(state=1, flags=ACT, **live), s)       # run exit, delay 0 -> close phase
    assert c.phase == "close"
    _tick(c, 1.1, _obs(state=1, flags=0, **live), s)
    _tick(c, 1.5, _obs(state=1, flags=0, **live), s)
    assert c.phase == "close"
    _tick(c, 1.6, _obs(state=1, flags=0, **live), s)
    assert c.phase == "error"
    c, s = _ctl(retry_s=0.1, close_delay_s=0.0), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 0.5, _obs(state=2, flags=ACT, **live), s)
    _tick(c, 1.0, _obs(state=1, flags=ACT, **live), s)
    for t in (1.1, 5.0, 30.0):
        _tick(c, t, _obs(state=1, flags=CLOSING, **live), s)
    assert c.phase == "close" and c.error is None


def test_controller_open_phase_in_state_99():
    live = dict(tag=TAG, idx=2)
    # a fault closed the log through state99Phase 3: CLOSED -> "closed by the board"
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 0.5, _obs(state=2, flags=ACT, **live), s)
    _tick(c, 0.6, _obs(state=99, flags=CLOSED | hil.RLOG_F_HIL, **live), s)
    assert c.phase == "closed" and c.t_closed == 0.6
    # still draining in State 99 (CLOSING): stays open, no error
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 0.6, _obs(state=99, flags=CLOSING, **live), s)
    assert c.phase == "open"
    # the log vanishes in State 99 without CLOSED: error after the lost timeout, not before
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 0.6, _obs(state=99, flags=0, **live), s)
    _tick(c, 1.0, _obs(state=99, flags=0, **live), s)
    assert c.phase == "open"
    _tick(c, 1.2, _obs(state=99, flags=0, **live), s)
    assert c.phase == "error" and "dropped the Run log" in c.error


# ─────────────────────────────────────────────────────────────────────────
# 12. Round 2: sd_log_opened on every logged leg
# ─────────────────────────────────────────────────────────────────────────

GOOD_SD = {"blg_name": "HL0004.BLG", "phase": "closed", "records": 100, "dropped": 0, "open_ms": 80,
           "close_ms": 40, "tag_hex": "0x1", "error": None, "open_to_run_ms": 900.0,
           "run_near_open": False, "run_near_open_margin_ms": 100}


def test_sd_log_opened_check_verdicts():
    f = rhs.sd_log_opened_check
    assert f(dict(GOOD_SD))["passed"] and f(dict(GOOD_SD))["name"] == "sd_log_opened"
    for res in (None, {}):
        c = f(res)
        assert not c["passed"] and "no sd_log record in the sidecar" in c["detail"]
    assert not f(dict(GOOD_SD, blg_name=None))["passed"]
    assert not f(dict(GOOD_SD, blg_name=""))["passed"]
    c = f(dict(GOOD_SD, error="board refused the Run log: no card"))
    assert not c["passed"] and "NOT OPENED" in c["detail"]
    c = f(dict(GOOD_SD, run_near_open=True))
    assert not c["passed"] and "RUN TOO CLOSE TO THE OPEN" in c["detail"]


def _run_one_scenario(monkeypatch, tmp_path, name, sd_config, sd_result, base_checks, fw_spec=None):
    """_run_plan() over ONE scenario with the child and the CSV analysis stubbed, and the run's
    sidecar carrying the given sd_log config / results. Returns the result record."""
    meta = {"config": {"sd_log": sd_config}, "results": {"sd_log": sd_result}}
    metrics = {"n_obs": 5, "rows": 5}
    monkeypatch.setattr(rhs, "run_child", lambda item, args: {
        "status": "ok", "returncode": 0, "wall_s": 0.01, "log": item["log"], "summary": {}})
    monkeypatch.setattr(rhs, "warm_reset_count", lambda csv_path, child: ({}, "x"))
    monkeypatch.setattr(rhs, "judge_warm_resets",
                        lambda *a, **k: ({"name": "warm_resets", "passed": True, "detail": ""}, None, None))
    monkeypatch.setattr(rhs, "analyze_scenario_csv", lambda csv_path, survive_to_t=None: dict(metrics))
    monkeypatch.setattr(rhs, "analyze_events", lambda p: {})
    monkeypatch.setattr(rhs, "read_run_meta", lambda csv_path, launched: meta)
    monkeypatch.setattr(rhs, "child_launched_at", lambda child: 0.0)
    monkeypatch.setattr(rhs, "run_ems_strategy", lambda csv_path, child: None)
    monkeypatch.setattr(rhs, "run_eta_chg", lambda csv_path, child: None)
    monkeypatch.setattr(rhs, "judge_scenario", lambda *a, **k: (
        all(c["passed"] for c in base_checks), list(base_checks)))
    if fw_spec is not None:
        monkeypatch.setitem(rhs.FAULT_EXPECTATIONS, name, {"fw39": fw_spec})
        monkeypatch.setattr(rhs, "scan_fw39", lambda *a, **k: {"frame": {}})
    args = _args(only=[name], keep_going=True, settle_s=0.0, out=str(tmp_path), scenarios_only=True)
    plan = rhs.build_plan(args)
    results, _aborted = rhs._run_plan(plan, args, [], [], lambda m, r: None)
    return results[0]


BASE_OK = [{"name": "base", "passed": True, "detail": ""}]


def test_every_logged_leg_gets_sd_log_opened_and_it_is_anded_in(monkeypatch, tmp_path):
    on = {"enabled": True, "tag": 1}
    r = _run_one_scenario(monkeypatch, tmp_path, "steady", on, dict(GOOD_SD), BASE_OK)
    got = [c for c in r["checks"] if c["name"] == "sd_log_opened"]
    assert len(got) == 1 and got[0]["passed"] and r["passed"]
    for bad in (dict(GOOD_SD, blg_name=None), dict(GOOD_SD, error="x"), dict(GOOD_SD, run_near_open=True), None):
        r = _run_one_scenario(monkeypatch, tmp_path, "steady", on, bad, BASE_OK)
        got = [c for c in r["checks"] if c["name"] == "sd_log_opened"]
        assert len(got) == 1 and not got[0]["passed"], bad
        assert r["passed"] is False                          # ANDed into the leg verdict
    # a leg already failing stays failing; a leg with the log OFF gets no such check
    r = _run_one_scenario(monkeypatch, tmp_path, "steady", on, dict(GOOD_SD),
                          [{"name": "base", "passed": False, "detail": ""}])
    assert r["passed"] is False
    r = _run_one_scenario(monkeypatch, tmp_path, "steady", {"enabled": False}, None, BASE_OK)
    assert not any(c["name"] == "sd_log_opened" for c in r["checks"]) and r["passed"]
    r = _run_one_scenario(monkeypatch, tmp_path, "steady", {}, None, BASE_OK)
    assert not any(c["name"] == "sd_log_opened" for c in r["checks"])


def test_sd_log_opened_is_not_duplicated_on_the_ab_leg(monkeypatch, tmp_path):
    base = BASE_OK + [rhs.sd_log_opened_check(dict(GOOD_SD, blg_name=None))]     # the A/B judge already added one
    r = _run_one_scenario(monkeypatch, tmp_path, "steady", {"enabled": True}, dict(GOOD_SD, blg_name=None),
                          base)
    assert len([c for c in r["checks"] if c["name"] == "sd_log_opened"]) == 1


def test_rx_rate_bound_is_inclusive_at_exactly_1_percent(tmp_path):
    """The scored span is exactly 10.000000 s (State-2 frames 1.0 s .. 11.0 s after Run entry), so the
    counts give exact rates: 505 -> 50.5 Hz (+1.0 %), 495 -> 49.5 Hz (-1.0 %), 506 / 494 just outside."""
    def verdict(n):
        p = str(tmp_path / ("exact%d.csv" % n))
        fn = lambda i: 0 if i < 1000 else (n if i >= 11000 else (i - 1000) * n // 10000)
        _gen_csv(p, n_run=11001, la_fn=fn, host_fn=fn)
        c, m = _judged(p)
        assert m["frame"]["la_rx"]["run_rate_hz"] == pytest.approx(n / 10.0, abs=1e-9)
        return c["fw39_lookahead_rx_rate"]
    assert verdict(505)["passed"] and verdict(495)["passed"]
    assert not verdict(506)["passed"] and not verdict(494)["passed"]


def test_controller_one_arm_never_makes_a_persisted_refusal():
    c, s = _ctl(retry_s=0.125), _Sock()
    assert _tick(c, 2.0, _obs(state=1, err=2), s) == hil.HIL_CTL_CMD_ARM
    for t in (2.25, 2.5, 3.0, 9.0):                     # the same error, far past 2 x retry_s, tx disabled
        assert _tick(c, t, _obs(state=1, err=2), s, tx=False) is None
    assert c.arms_sent == 1 and c.phase == "arm" and c.error is None


def test_controller_closed_flag_after_a_gap_is_a_close_not_a_lost_log():
    live = dict(tag=TAG, idx=2)
    c, s = _ctl(), _Sock()
    _tick(c, 0.0, _obs(state=1, flags=ACT, **live), s)
    _tick(c, 1.0, _obs(state=1, flags=0, **live), s)             # the lost timer starts
    _tick(c, 1.6, _obs(state=1, flags=CLOSED, **live), s)        # 0.6 s later: CLOSED is a sign of life
    assert c.phase == "closed" and c.error is None


# ─────────────────────────────────────────────────────────────────────────
# 11. WQ-070 Look-Ahead Grid Sampling: the phase-error scope and ff_path_clean
# ─────────────────────────────────────────────────────────────────────────

def _judged_faults(path, faults):
    spec = {"lookahead_rate": rhs._fw39_la_spec(faulted=True),
            "pending": [rhs._FW39_PENDING_PHASE]}
    meta = {"results": {"pi_lookahead_counts": {"sent_33": 0, "frames": 1}},
            "config": {"pi_lookahead": True, "pi_lookahead_faults": faults}}
    m = rhs.scan_fw39(path, spec, meta, 14.0)
    return {c["name"]: c for c in rhs.judge_fw39(spec, m)}["fw39_ff_phase_error"], m


def test_wq070_phase_scope_from_faults():
    assert rhs._fw39_phase_scope(None) == ([], 0.5)
    assert rhs._fw39_phase_scope({"drop_every": 10}) == ([], 0.5)
    win, b = rhs._fw39_phase_scope({"fallback_from_s": 12.0, "fallback_until_s": 16.0,
                                    "late_every": 5, "late_ms": 8.0})
    assert win == [(12.0, 16.0)] and b == pytest.approx(0.5)    # 8/20 + 0.1
    assert rhs._fw39_phase_scope({"late_every": 5, "late_ms": 12.0})[1] == pytest.approx(0.7)
    assert rhs._fw39_phase_scope({"late_every": 5, "late_ms": 2.0})[1] == 0.5   # never below D-623
    win, _ = rhs._fw39_phase_scope({"fallback_from_s": 3.0})
    assert win == [(3.0, float("inf"))]


def test_wq070_fallback_window_is_not_scored(tmp_path):
    # Run starts at row 300 (t = 0.300 s); frames change every 20 rows; ph -1 for
    # t in [5.0, 7.0) only (the 22-byte window's dropped-packet signature).
    p = str(tmp_path / "fb.csv")
    _gen_csv(p, ph_fn=lambda i: -1.0 if 4700 <= i < 6700 else 0.2)
    c, m = _judged_faults(p, None)
    assert not c["passed"] and m["frame"]["phase"]["n_over"] > 0
    c, m = _judged_faults(p, {"fallback_from_s": 5.0, "fallback_until_s": 7.0})
    assert c["passed"], c["detail"]
    assert m["frame"]["phase"]["n_excluded"] == 100 and "22-byte window" in c["detail"]
    # a window that misses the bad frames does not hide them
    c, _m = _judged_faults(p, {"fallback_from_s": 5.5, "fallback_until_s": 7.0})
    assert not c["passed"]


def test_wq070_read_position_skips_rows_before_a_d2_arrival(tmp_path):
    # Frames step by 1 every 20 rows, except one step by 2 at run row 3020;
    # x reaches the hold (2.0) on the rows just before it.
    def ff(i):
        i = max(i, 0)
        return i // 20 + (1 if i >= 3020 else 0)
    p = str(tmp_path / "d2.csv")
    _gen_csv(p, ff_fn=ff, x_fn=lambda i: 2.0 if 3010 <= i < 3020 else 1.0)
    c, m = _judged_faults(p, None)
    assert c["passed"], c["detail"]
    assert m["frame"]["phase"]["n_x_d2_excluded"] == 20
    assert m["frame"]["phase"]["x_max"] == 1.0
    # the same rows before a d = 1 arrival still fail
    q = str(tmp_path / "d1.csv")
    _gen_csv(q, x_fn=lambda i: 2.0 if 3010 <= i < 3020 else 1.0)
    c, m = _judged_faults(q, None)
    assert not c["passed"] and m["frame"]["phase"]["n_x_hold"] == 10


def test_wq070_late_frame_bound_applies_on_a_delayed_leg(tmp_path):
    p = str(tmp_path / "late.csv")
    _gen_csv(p, ph_fn=lambda i: 0.65 if i == 3000 else 0.2)
    assert not _judged_faults(p, None)[0]["passed"]                       # D-623 0.5
    c, _m = _judged_faults(p, {"late_every": 5, "late_ms": 12.0})         # 0.7 frame
    assert c["passed"] and "bound 0.7 frame" in c["detail"]


def _ffp_csv(path, bits, n_run=500, n_idle=50, tail=True):
    cols = ["t", "state", "current"] + (["board_us", "ff_bits"] if tail else [])
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for k in range(n_idle + n_run):
            st = 1 if k < n_idle else 2
            row = ["%.3f" % (k / 1000.0), st, 0.0]
            if tail:
                row += [1000 + k * 1000, bits(k - n_idle) if st == 2 else 22]
            w.writerow(row)


def test_wq070_ff_path_clean_three_cases(tmp_path):
    clear, setb, old = (str(tmp_path / n) for n in ("c.csv", "s.csv", "o.csv"))
    _ffp_csv(clear, lambda i: 22)
    _ffp_csv(setb, lambda i: 31 if i >= 100 else 22)
    _ffp_csv(old, None, tail=False)
    c = rhs.ff_path_clean_check(rhs.scan_ff_path_clean(clear))
    assert c["name"] == "ff_path_clean" and c["passed"]
    c = rhs.ff_path_clean_check(rhs.scan_ff_path_clean(setb))
    assert not c["passed"]
    assert "400 of 500 State-2 frames" in c["detail"] and "t = 0.150 s" in c["detail"]
    assert rhs.ff_path_clean_check(rhs.scan_ff_path_clean(old)) is None      # 18-byte board
    # a CSV with the columns but blank tail cells (an 18-byte board) is absent too
    blank = str(tmp_path / "b.csv")
    with open(blank, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "state", "current", "board_us", "ff_bits"])
        w.writerow(["0.001", 2, 0.0, "", ""])
    assert rhs.ff_path_clean_check(rhs.scan_ff_path_clean(blank)) is None


def test_wq070_ff_path_clean_applies_to_22_byte_legs_only():
    f = rhs.ff_path_clean_applies
    assert f({"config": {"pi_lookahead": False, "pi_lookahead_source": "default"}})
    assert not f({"config": {"pi_lookahead": True, "pi_lookahead_source": "scenario"}})
    assert not f({"config": {"pi_lookahead": False, "pi_lookahead_source": "pi-live"}})
    assert not f({"config": {}}) and not f(None)


# ─────────────────────────────────────────────────────────────────────────
# WQ-072 Loop Counter Unwrap: the u8 loop_seq unwrapped over long intervals
# ─────────────────────────────────────────────────────────────────────────
# Every frame interval holds an exact pass count n at a constant p us per pass,
# so the true loop mean is exactly p. The old mod-256 sum (n & 255 per
# interval) undercounts every interval of >= 256 passes; each case asserts
# that the old sum is wrong for the CSV before asserting the scanner is exact.

WQ072_COLS = CSV_COLS + ["loop_period_last_us"]


def _wq072_csv(path, p_us, ds_us, last_col=True, lmax=60, active=False,
               odd=None, run_s=4.0):
    """State 1 for 50 frames 1 ms apart, then State 2 for `run_s` s cycling
    the frame intervals `ds_us` (each rounded to n = round(d / p) passes and
    d = n * p, so the mean is exactly p). `odd` = (run index, d_us, n): one
    interval with an explicit pass count. Returns the scored intervals as
    (d_us, n) (those after the 1 s settle), for the old-sum check."""
    cols = WQ072_COLS if last_col else CSV_COLS
    bu, seq, t_run0 = 1_000_000, 0, None
    scored = []
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        k = i = 0
        while True:
            st = 1 if k < 50 else 2
            if st == 2:
                if odd is not None and i == odd[0]:
                    d, n = odd[1], odd[2]
                else:
                    n = int(round(ds_us[i % len(ds_us)] / float(p_us)))
                    d = int(round(n * p_us))
                i += 1
            else:
                d, n = 1000, int(round(1000 / float(p_us)))
            if k > 0:
                bu += d
                seq += n
            t = (bu - 1_000_000) / 1e6
            if st == 2 and t_run0 is None:
                t_run0 = t
            if st == 2 and t_run0 is not None and t > t_run0 + run_s:
                break
            if st == 2 and k > 50 and t >= t_run0 + 1.0:
                scored.append((d, n))
            row = {"t": "%.6f" % t, "state": st, "current": 0.0,
                   "board_us": bu, "loop_seq": seq & 255, "drive_tick_seq": 0,
                   "drive_tick_last_us": 2000, "loop_period_max_us": lmax,
                   "ff_bits": 0, "ff_frame": 0, "ff_ph_err": 0.0, "ff_x_read": 0.0,
                   "la_rx_count": 0,
                   "rlog_flags": (hil.RLOG_F_ACTIVE if active else 0) | hil.RLOG_F_CARD,
                   "host_la_sent_33": 0, "loop_period_last_us": p_us}
            w.writerow([row[c] for c in cols])
            k += 1
    return scored


def _old_mod256_mean(scored):
    return sum(d for d, _n in scored) / float(sum(n & 255 for _d, n in scored))


WQ072_DS = [900, 1000, 1200, 1500, 2000, 2500, 3000, 3500, 4000]


@pytest.mark.parametrize("p_us,ds", [(8, WQ072_DS), (12, WQ072_DS),
                                     (22, WQ072_DS + [6000, 8000])])
@pytest.mark.parametrize("last_col", [True, False])
def test_wq072_loop_mean_is_exact_where_the_mod_256_sum_is_wrong(tmp_path, p_us, ds, last_col):
    p = str(tmp_path / ("u%d_%d.csv" % (p_us, last_col)))
    scored = _wq072_csv(p, p_us, ds, last_col=last_col)
    old = _old_mod256_mean(scored)
    assert abs(old - p_us) > 0.05 * p_us, "the case must alias under the old sum"
    lo = rhs._scan_obs_tail(p)["loop"]
    assert lo["mean_us"] == pytest.approx(float(p_us), rel=1e-12), (old, lo)
    assert lo.get("n_ambiguous") == 0 and lo.get("provisional") is False
    assert lo.get("n_intervals") == len(scored)
    assert lo.get("n_unwrapped") == sum(1 for _d, n in scored if n >= 256) > 0
    assert lo["n_loops"] == sum(n for _d, n in scored)
    assert lo.get("seed") == ("loop_period_last_us" if last_col else "short intervals")


def test_wq072_ambiguous_interval_is_skipped_and_keeps_provisional(tmp_path):
    # 3000 us at 8 us/pass is x = 375 passes; 247 passes puts the candidates
    # 247 and 503 exactly 128 either side: ambiguous, skipped from both sums.
    p = str(tmp_path / "amb.csv")
    scored = _wq072_csv(p, 8, WQ072_DS, odd=(1000, 3000, 247))
    assert (3000, 247) in scored
    lo = rhs._scan_obs_tail(p)["loop"]
    assert lo.get("n_ambiguous") == 1 and lo.get("provisional") is True
    assert lo["mean_us"] == pytest.approx(8.0, rel=1e-12)
    assert lo["span_us"] == sum(d for d, _n in scored) - 3000
    # the 25 % band edge at x = 375: 261 passes -> e1 = 114, e2 = 142 <= 142.5
    # (ambiguous); 262 passes -> e1 = 113, e2 = 143 > 141.25 (taken, k = 0)
    for n_odd, n_amb in ((261, 1), (262, 0)):
        q = str(tmp_path / ("edge%d.csv" % n_odd))
        _wq072_csv(q, 8, WQ072_DS, odd=(1000, 3000, n_odd))
        lo = rhs._scan_obs_tail(q)["loop"]
        assert lo.get("n_ambiguous") == n_amb, n_odd
        assert lo.get("provisional") is bool(n_amb)


def test_wq072_loop_max_bound_removes_infeasible_candidates():
    # 1000 us, dseq 80, every pass <= 10 us: 80 passes (+1 partial) cover at
    # most 810 us, so k = 0 is infeasible whatever m0 says (the fw v39 alias).
    assert rhs._unwrap_one(1000, 80, 10, 12.5) == (1, False, 1)
    assert rhs._unwrap_one(1000, 80, 0, 12.5) == (0, False, 0)      # lmax 0 = no bound
    assert rhs._unwrap_one(1000, 80, 38, 12.5)[0] == 0               # the bound admits 80
    assert rhs._unwrap_one(1000, 80, 38, 2.98)[0] == 1               # ...the seed picks 336


def test_wq072_no_seed_falls_back_to_mod_256_and_provisional():
    uw = rhs._unwrap_loop_intervals([(3000, 10, 0), (4000, 20, 0)])
    assert uw["seed"] is None and uw["provisional"] is True
    assert uw["n_ambiguous"] == 2 and uw["n_loops"] == 30
    assert rhs._unwrap_loop_intervals([])["provisional"] is False


def test_wq072_ab_detail_names_the_unwrap_and_the_provisional_label(tmp_path):
    spec = rhs.FAULT_EXPECTATIONS[hil.SD_LOG_AB_SCENARIO]["fw39"]
    on, off, amb = (str(tmp_path / n) for n in ("on.csv", "off.csv", "amb.csv"))
    _wq072_csv(on, 22, WQ072_DS + [6000, 8000], active=True)
    _wq072_csv(off, 12, WQ072_DS)
    _wq072_csv(amb, 12, WQ072_DS, odd=(1000, 3000, 122))    # x = 250: 122 / 378
    res = {"results": {"sd_log": {"blg_name": "HL0001.BLG", "phase": "closed"}}}

    def detail(a, b):
        m = {"frame": rhs._scan_obs_tail(a), "partner_frame": rhs._scan_obs_tail(b)}
        return {c["name"]: c for c in rhs._judge_sd_log_ab(spec, m, res)}[
            "sd_log_ab_loop_timing"]["detail"]
    d = detail(on, off)
    assert "loop mean 22.00 vs 12.00 us (diff +10.00 us)" in d, d
    assert "the loop mean is exact (no ambiguous interval)" in d
    assert "PROVISIONAL" not in d
    assert "seeded from loop_period_last_us" in d
    d = detail(on, amb)
    assert "1 skipped as ambiguous" in d
    assert "the loop mean is PROVISIONAL (an unwrap was ambiguous)" in d
