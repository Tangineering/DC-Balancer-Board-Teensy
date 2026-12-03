"""Tests of the laptop Pi emulator (WQ-076 Laptop Pi Emulator).

Runs under pytest (both tools suites) AND as a plain script on a bare Python
3.8 without pytest (the fallback-script requirement):

    py -3.8 tools/test_pi_emulator.py

Tests that need tools/hil_plant_sim.py (the byte-identity comparison against
the HIL simulator's own PiCommander construction) skip when it does not import.
The loopback tests run against the fake Teensy on 127.0.0.1 in real time
(about 1-3 s each); nothing touches the board, the Ethernet adapter or the
network rig.
"""

import hashlib
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pi_command  # noqa: E402
from pi_emulator import profiles as P  # noqa: E402
from pi_emulator import wire, usb, correlate as C, preflight as PF  # noqa: E402
from pi_emulator.selftest import (SHARE_STEP_DIGESTS, stream_digest, loopback_run,  # noqa: E402
                                  loopback_profile, KeyAt)
from pi_emulator.fake_teensy import FakeTeensy  # noqa: E402
from pi_emulator.runner import Link, TelemetryMonitor  # noqa: E402


class Skip(Exception):
    pass


def skip(msg):
    try:
        import pytest
    except ImportError:
        raise Skip(msg)
    pytest.skip(msg)


def _hil():
    try:
        import hil_plant_sim as hil
    except Exception as exc:          # numpy-free 3.8, or a broken import
        skip("hil_plant_sim does not import here: %r" % (exc,))
    return hil


def _hil_stream_digest(hil, name, lookahead, seconds):
    """The HIL simulator's own commander for a hold-5050 or timeline leg, built
    and ticked as hil_plant_sim.main() does (release_late() before tick())."""
    meta = hil.SCENARIOS[name]
    if meta.get("ems"):
        assert meta["ems"] == "hold-5050"
        cmd = hil.PiCommander(None, policy=hil.EMS_STRATEGIES["hold-5050"],
                              policy_name="hold-5050", lookahead=lookahead,
                              v_profile=meta.get("ems_v_profile"),
                              la_faults=meta.get("pi_lookahead_faults") if lookahead else None)
    else:
        cmd = hil.PiCommander(meta.get("pi_timeline"), lookahead=lookahead)
    h, n = hashlib.sha256(), 0
    for ms in range(0, int(seconds * 1000) + 1):
        t = ms / 1000.0
        fb = (lambda t=t: {"t": t, "v_profile": hil.piecewise(meta.get("ems_v_profile"), t),
                           "ems_run_exit_s": meta.get("ems_run_exit_s")})
        if cmd.lookahead:
            late = cmd.release_late(t)
            if late is not None:
                h.update(late)
                n += 1
        p = cmd.tick(t, fb)
        if p is not None:
            h.update(p)
            n += 1
    return n, h.hexdigest()


# ── 1. Byte identity of the stream ──────────────────────────────────────────
def test_share_step_stream_equals_the_captured_hil_digests():
    prof = P.find_profile("hil:share-step")
    for la in (True, False):
        n, dig, bad = stream_digest(P.CommandStream(prof, lookahead=la))
        assert (n, dig) == SHARE_STEP_DIGESTS[la], la
        assert bad == 0


def test_the_captured_digests_are_the_wq068_pins():
    src = io.open(os.path.join(HERE, "test_wq068.py"), encoding="utf-8").read()
    for la, (n, dig) in SHARE_STEP_DIGESTS.items():
        assert '("share-step", %s): (%d, "%s")' % (la, n, dig) in src


def test_hold5050_legs_are_byte_identical_to_the_hil_commander():
    hil = _hil()
    cases = [("hil:drive-ripple-meas-ff", "drive-ripple-meas-ff", True, 67.0),
             ("hil:ems-drive-cycle", "ems-drive-cycle", False, 58.0),
             ("hil:lookahead-fallback", "lookahead-fallback", True, 28.0),
             ("cycle:FTP75_smoothed_50Hz_3.5mps", "ems-ftp75-smooth-ff", True, 60.0)]
    for key, leg, la, secs in cases:
        n, dig, bad = stream_digest(P.CommandStream(P.find_profile(key), lookahead=la), secs)
        assert bad == 0
        assert (n, dig) == _hil_stream_digest(hil, leg, la, secs), key


def test_hil_plant_sim_reexports_the_shared_encoder():
    hil = _hil()
    for name in ("PiCommander", "pack_pi_command", "pack_pi_command_la", "piecewise",
                 "IndexedProfile", "xor_checksum", "validate_la_faults",
                 "POLICY_ALLOWED_FIELDS", "MODE_SAFE", "PI_CMD_LA_SIZE"):
        assert getattr(hil, name) is getattr(pi_command, name), name
    assert "class PiCommander" not in io.open(os.path.join(HERE, "hil_plant_sim.py"),
                                              encoding="utf-8").read()


def test_hil_profiles_json_matches_the_simulator():
    _hil()
    import importlib
    exp = importlib.import_module("pi_emulator.export_hil_profiles")
    with io.open(exp.OUT, encoding="utf-8") as fh:
        assert fh.read() == exp.dumps(exp.build())


# ── 2. Packets ───────────────────────────────────────────────────────────────
def test_every_packet_has_its_length_and_checksum():
    for la in (True, False):
        s = P.CommandStream(P.find_profile("hil:exact-tick"), lookahead=la)
        lens = set()
        for ms in range(0, 26001, 1):
            for pkt in s.step(ms / 1000.0):
                f = P.packet_fields(pkt)
                assert f is not None
                assert pkt[0] == 0xBB
                assert pi_command.xor_checksum(pkt[1:-1]) == pkt[-1]
                lens.add(len(pkt))
                assert f["charge_goal"] == 0.0
        assert lens == ({33} if la else {22})


def test_packet_fields_rejects_a_bad_checksum_and_length():
    pkt = bytearray(pi_command.pack_pi_command(1, 2, 1.0, 0.5, 0.0, 0, 0))
    assert P.packet_fields(bytes(pkt))["v_setpoint"] == 1.0
    pkt[21] ^= 1
    assert P.packet_fields(bytes(pkt)) is None
    assert P.packet_fields(b"\xbb" * 30) is None


# ── 3. Run entry ordering ────────────────────────────────────────────────────
def _first_run_request(stream, seconds):
    seen_la = False
    for ms in range(0, int(seconds * 1000) + 1):
        for pkt in stream.step(ms / 1000.0):
            f = P.packet_fields(pkt)
            if f["len"] == 33 and P.la_valid(f):
                seen_la = True
            if f["mode_cmd"] <= 3:
                return ms / 1000.0, seen_la
    return None, seen_la


def test_a_valid_33_byte_frame_precedes_the_run_request_on_every_profile():
    profs, _ = P.catalog()
    for prof in profs:
        for faults in (None, {"drop_every": 2}, {"late_every": 2, "late_ms": 8.0}):
            if prof.la_faults and faults:
                continue
            s = P.CommandStream(prof, lookahead=True, la_faults=faults)
            t, la = _first_run_request(s, prof.run_entry_s + 1.0 if prof.kind == "policy" else 4.0)
            assert t is not None and la, (prof.key, faults)


def test_a_fallback_window_before_the_run_entry_is_refused():
    prof = P.find_profile("hil:exact-tick")
    for bad in ({"fallback_from_s": 0.0}, {"fallback_from_s": 3.0}):
        try:
            P.CommandStream(prof, lookahead=True, la_faults=bad)
        except ValueError:
            continue
        raise AssertionError("accepted %r" % bad)
    try:
        P.CommandStream(prof, lookahead=False, la_faults={"drop_every": 10})
    except ValueError:
        pass
    else:
        raise AssertionError("faults without the look-ahead accepted")


# ── 4. Share and charge rules ────────────────────────────────────────────────
def test_the_share_command_is_clamped_inside_the_band_unless_overridden():
    assert wire.clamp_share(0.05) == 0.16 and wire.clamp_share(0.95) == 0.84
    assert wire.clamp_share(0.5) == 0.5
    assert wire.clamp_share(0.05, override=True) == 0.05
    assert wire.clamp_share(1.5, override=True) == 1.0
    fn, info = P.parse_share("steps:0=0.05,10=0.5,20=0.9")
    assert (fn(0.0), fn(12.0), fn(25.0)) == (0.16, 0.5, 0.84) and info["clamped"]
    fn, info = P.parse_share("hold:0.10", override=True)
    assert fn(5.0) == 0.10 and not info["clamped"]
    s = P.CommandStream(P.find_profile("hil:ems-drive-cycle"), share="hold:0.0")
    shares = set()
    for ms in range(0, 10001, 20):
        for pkt in s.step(ms / 1000.0):
            shares.add(round(P.packet_fields(pkt)["share"], 6))
    assert shares == {0.16}


def test_a_timeline_profile_refuses_a_share_spec():
    try:
        P.CommandStream(P.find_profile("hil:share-step"), share="hold:0.3")
    except ValueError:
        return
    raise AssertionError("accepted")


def test_a_cycle_that_does_not_end_at_rest_is_refused():
    _profs, refused = P.catalog()
    assert any(f == "UDDS_trimmed_to_idle.csv" for f, _ in refused)


def test_the_wq064_step_profile_is_22_byte_by_default_and_steps_2p0_to_1p2():
    s = P.CommandStream(P.find_profile("step:2p0-1p2"))
    vs = {}
    for ms in range(0, 22001, 1):
        for pkt in s.step(ms / 1000.0):
            f = P.packet_fields(pkt)
            assert f["len"] == 22
            vs[ms] = (f["v_setpoint"], f["mode_cmd"])
    # piecewise() gives a step at exactly t = 12.0 the earlier value (the HIL
    # drive-ripple steps behave the same), so the first 1.2 frame is 12.02 s.
    def at(ms):          # the frame sent at or just before ms (float grid)
        return vs[max(k for k in vs if k <= ms)]
    assert abs(at(12000)[0] - 2.0) < 1e-6 and abs(at(12025)[0] - 1.2) < 1e-6
    assert at(2990)[1] == 4 and at(3010)[1] == 0 and at(19010)[1] == 4


# ── 5. The safety overlay (unit) ─────────────────────────────────────────────
def test_stop_sends_safe_with_zero_speed_and_zero_lookahead_slots():
    s = P.CommandStream(P.find_profile("hil:exact-tick"), lookahead=True)
    for ms in range(0, 8001):
        s.step(ms / 1000.0)
    s.stop(8.0, "test")
    pkts = []
    for ms in range(8001, 8200):
        pkts += [P.packet_fields(p) for p in s.step(ms / 1000.0)]
    assert pkts and all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 and f["v1"] == 0.0
                        and f["v2"] == 0.0 and f["share"] == 0.5 and f["charge_goal"] == 0.0
                        for f in pkts)


def test_stop_drops_a_delayed_frame_queued_before_it():
    s = P.CommandStream(P.find_profile("hil:exact-tick"), lookahead=True,
                        la_faults={"late_every": 2, "late_ms": 15.0})
    for ms in range(0, 6021):
        s.step(ms / 1000.0)
    assert s.commander._late_queue
    s.stop(6.02, "test")
    for ms in range(6021, 6200):
        for p in s.step(ms / 1000.0):
            assert P.packet_fields(p)["mode_cmd"] == 4


def test_freeze_holds_the_ems_fields_and_s26_stops_after_250_ms():
    s = P.CommandStream(P.find_profile("hil:ems-drive-cycle"), share="steps:0=0.5,6=0.3")
    for ms in range(0, 5001):
        s.step(ms / 1000.0)
    s.freeze(5.0)
    out = []
    for ms in range(5001, 5600):
        t = ms / 1000.0
        s.bridge_tick(t)
        out += [(t, P.packet_fields(p)) for p in s.step(t)]
    before = [f for t, f in out if t <= 5.25]
    after = [f for t, f in out if t > 5.27]
    assert all(f["share"] == 0.5 and f["mode_cmd"] == 0 for f in before)
    assert len({round(f["v_setpoint"], 6) for f in before}) > 1        # the cycle runs on
    assert s.stop_reason == "S-26" and abs(s.stop_t - 5.251) < 0.002
    assert all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for f in after)


def test_unfreeze_inside_250_ms_resumes_the_ems():
    s = P.CommandStream(P.find_profile("hil:ems-drive-cycle"))
    for ms in range(0, 5001):
        s.step(ms / 1000.0)
    s.freeze(5.0)
    for ms in range(5001, 5200):
        s.bridge_tick(ms / 1000.0)
        s.step(ms / 1000.0)
    s.unfreeze(5.2)
    assert not s.stopped and s.commander.policy is s._policy


# ── 6. Loopback runs against the fake Teensy ────────────────────────────────
def _tmp():
    return tempfile.mkdtemp(prefix="pi_emu_test_")


def test_loopback_run_writes_the_folder_and_correlates_the_run_log():
    d = _tmp()
    try:
        res, fake = loopback_run(d, rate_every_s=0.5)
        assert res["end_reason"] == "complete"
        assert [s for _, s in fake.states][:4] == [1, 2, 3, 1]
        assert fake.la_seen_at_run_entry == [True] and fake.bad_packets == 0
        assert res["valid_33_byte_before_run_request"] is True
        assert res["run_log"]["blg_name"] == "RL0007.BLG" and res["run_log"]["closed"]
        assert res["run_log"]["teensy_ms_at_open"] is not None
        assert res["rate_lines"], "no '#' rate line recorded"
        for f in ("commands.csv", "telemetry.csv", "usb.log", "sidecar.json", "stalls.csv"):
            assert os.path.exists(os.path.join(res["folder"], f)), f
        side = json.load(io.open(os.path.join(res["folder"], "sidecar.json"), encoding="utf-8"))
        assert side["run_tag"] and side["firmware_banner"]["fw_version_logged"] == 39
        # WQ-081: the stall record and the clock record
        with io.open(os.path.join(res["folder"], "stalls.csv"), encoding="ascii") as fh:
            assert fh.readline().strip() == ",".join(
                ["perf_s", "run_t_s", "source", "kind", "length_ms", "interval_ms",
                 "expected_ms", "thread", "detail"])
        src = side["stalls"]["sources"]
        assert src["sender"]["ticks"] > 50 and src["main-rx"]["ticks"] > 50, src
        assert side["stalls"]["gap_min_ms"] == 30.0 and side["stalls"]["write_error"] is None
        ci = side["laptop"]["clock_info"]
        assert ci["perf_counter"]["resolution"] > 0 and ci["monotonic"]["implementation"]
        assert "laptop" in side and side["results"]["packet_rate"]["packets"] > 0
        assert os.path.exists(os.path.join(d, "index.csv"))
        # the packets the board got are the packets the folder logged
        logged = io.open(os.path.join(res["folder"], "commands.csv")).read()
        for _p, data in fake.packets[:20]:
            assert data.hex() in logged
        # BLG -> folder and folder -> BLG
        blg_dir = os.path.join(d, "card")
        os.makedirs(blg_dir)
        hdr = bytearray(32)
        hdr[:4] = b"BLG1"
        hdr[4], hdr[5], hdr[6] = 10, 172, 0x10
        struct.pack_into("<I", hdr, 8, res["run_log"]["teensy_ms_at_open"] + 5)
        struct.pack_into("<H", hdr, 18, 39)
        with io.open(os.path.join(blg_dir, "RL0007.BLG"), "wb") as fh:
            fh.write(bytes(hdr))
        a, b = C.correlate(blg_dir, d)
        assert a[0][1] is not None and a[0][2] == "name + millis"
        assert b[0][1] is not None and b[0][2] == "found"
        struct.pack_into("<I", hdr, 8, res["run_log"]["teensy_ms_at_open"] + 60000)
        with io.open(os.path.join(blg_dir, "RL0007.BLG"), "wb") as fh:
            fh.write(bytes(hdr))
        a, b = C.correlate(blg_dir, d)
        assert a[0][2] == "NO MATCH" and b[0][2] == "not on this card"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _assert_safe_after(fake, t_from):
    after = [P.packet_fields(d) for p, d in fake.packets if p >= t_from]
    assert after, "no packet after the reaction"
    assert all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for f in after)


def test_space_or_esc_stops_the_run_with_safe_and_the_board_returns_to_idle():
    d = _tmp()
    try:
        res, fake = loopback_run(d, stop_at=0.7)
        assert "operator" in res["stop_reason"]
        assert fake.state == 1 and 3 in [s for _, s in fake.states]
        last = [P.packet_fields(x) for _, x in fake.packets[-10:]]
        assert all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 and f["v1"] == 0.0 for f in last)
        assert res["board_idle_after_stop"] is True
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_latched_fault_flag_stops_the_run_s11():
    d = _tmp()
    try:
        res, fake = loopback_run(d, fault_at=0.5)
        assert res["stop_reason"].startswith("S-11"), res["stop_reason"]
        t_fault = [p for p, s in fake.states if s == 99][0]
        # one telemetry period + one frame of reaction
        _assert_safe_after(fake, t_fault + 0.021 + 0.025)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_telemetry_loss_freezes_then_sends_safe_s02_s26():
    d = _tmp()
    try:
        prof = P.Profile("test:long", "long cruise", "policy", 3.0,
                         v_profile=[(0.0, 0.0), (0.3, 0.0), (0.6, 1.0), (3.0, 1.0)],
                         run_entry_s=0.3, run_exit_s=2.8, lookahead=True)
        t0 = time.perf_counter()
        res, fake = loopback_run(d, profile=prof, mute_at=0.5)
        assert res["stop_reason"].startswith("S-02/S-26"), res["stop_reason"]
        assert res["freezes"] == 1
        # SAFE about 0.2 + 0.25 s after the last telemetry, never before 0.4 s
        first_safe = [p for p, x in fake.packets if P.packet_fields(x)["mode_cmd"] == 4
                      and p - t0 > 0.6]
        assert first_safe
        assert fake.state == 1         # Finish -> Idle on the SAFE frames
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_run_without_any_telemetry_stops_on_the_s02_clock():
    d = _tmp()
    try:
        res, fake = loopback_run(d, telemetry=False)
        assert res["stop_reason"].startswith("S-02/S-26"), res["stop_reason"]
        assert 0.40 <= res["stop_t_s"] <= 0.60
        assert fake.state == 1 and 2 not in [s for _, s in fake.states]   # never ran
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_ctrl_c_stops_with_safe():
    d = _tmp()
    try:
        class CtrlC(KeyAt):
            def poll(self):
                if super(CtrlC, self).poll() == "stop":
                    raise KeyboardInterrupt
                return None
        import pi_emulator.selftest as st
        orig = st.KeyAt
        st.KeyAt = CtrlC
        try:
            res, fake = loopback_run(d, stop_at=0.7)
        finally:
            st.KeyAt = orig
        assert res["stop_reason"] == "Ctrl+C"
        assert fake.state == 1
        last = [P.packet_fields(x) for _, x in fake.packets[-5:]]
        assert all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for f in last)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_v_batt_below_the_stop_margin_stops_the_run():
    d = _tmp()
    try:
        prof = P.Profile("test:long", "long cruise", "policy", 3.0,
                         v_profile=[(0.0, 0.0), (3.0, 0.0)], run_entry_s=0.3,
                         run_exit_s=2.9, lookahead=True)
        res, fake = loopback_run(d, profile=prof, v_batt=7.5)
        assert res["stop_reason"].startswith("V_batt"), res["stop_reason"]
        assert 0.9 <= res["stop_t_s"] <= 1.5
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_emergency_burst_is_three_22_byte_safe_packets():
    d = _tmp()
    try:
        link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0, command_port=9)
        sent = []
        link.send = lambda pkt: sent.append(pkt) or True
        from pi_emulator.runner import RunSession
        s = RunSession(P.CommandStream(loopback_profile()), link, d, out=lambda x: None,
                       out_live=lambda x: None)
        s.emergency_safe()
        s.folder.close()
        link.close()
        fs = [P.packet_fields(p) for p in sent]
        assert len(fs) == 3 and all(f["len"] == 22 and f["mode_cmd"] == 4
                                    and f["v_setpoint"] == 0.0 for f in fs)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_cli_preflight_and_run_path_against_the_fake_teensy():
    from pi_emulator import app
    import socket
    d = _tmp()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    tport = s.getsockname()[1]
    s.close()
    fake = FakeTeensy(("127.0.0.1", tport)).start()
    try:
        args = app.build_parser().parse_args(
            ["run", "hil:purge-dip", "--com", "none", "--bind-ip", "127.0.0.1",
             "--teensy-ip", "127.0.0.1", "--telemetry-port", str(tport),
             "--command-port", str(fake.addr[1]), "--runs-dir", d, "--yes",
             "--preflight-s", "0.5", "--drop-every", "10"])
        stream = app.build_stream(args, P.find_profile(args.profile))
        assert stream.commander.la_faults == {"drop_every": 10}
        link = app.make_link(args)
        try:
            v, checks = app.do_preflight(args, link, None, out=lambda s: None)
            assert v == "WARN"            # no USB: firmware not checked
            res = app.do_run(args, P.CommandStream(loopback_profile()), link, None,
                             out=lambda s: None)
        finally:
            link.close()
        assert res["end_reason"] == "complete" and fake.state == 1
        assert res["run_log"]["blg_name"] is None and res["board_state_final"] is None
    finally:
        fake.close()
        shutil.rmtree(d, ignore_errors=True)


# ── 7. Preflight and the banner ──────────────────────────────────────────────
def _preflight(**fake_kw):
    link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0, command_port=0)
    fake = FakeTeensy(("127.0.0.1", link.bind[1]), **fake_kw).start()
    con = usb.UsbConsole(fake.console, "FAKE")
    try:
        return PF.run_checks(link, TelemetryMonitor(), console=con, seconds=0.6), fake
    finally:
        con.close()
        fake.close()
        link.close()


def test_preflight_passes_on_a_good_board_and_fails_each_bad_one():
    checks, _ = _preflight()
    assert PF.verdict(checks) == "PASS", checks
    d = dict((c[0], c[1]) for c in _preflight(v_batt=7.4)[0])
    assert d["V_batt"] == "FAIL"
    d = dict((c[0], c[1]) for c in _preflight(v_bus=6.0)[0])
    assert d["V_bus"] == "FAIL"
    d = dict((c[0], c[1]) for c in _preflight(fw=38)[0])
    assert d["firmware"] == "FAIL"
    d = dict((c[0], c[1]) for c in _preflight(bench_test=0)[0])
    assert d["firmware"] == "FAIL"
    d = dict((c[0], c[1]) for c in _preflight(telemetry=False)[0])
    assert d["telemetry"] == "FAIL"


def test_the_banner_parser_reads_fw_flags_and_the_ff_off_build():
    b = usb.Banner()
    for line in ("[BOOT] DC balancer firmware v1039 (BENCH_TEST=1)",
                 "[BOOT] FC_CHARGE_ALLOWED=0  (regen only: motor -> battery)",
                 "Teensy FCHEV ready | IP=192.168.1.50 | Listening on port 5001"):
        b.feed(line)
    assert b.complete and b.fw_version() == 39 and b.ff_off_build()
    assert (b.bench_test, b.hil_sim, b.use_ethernet) == (1, 0, 1)
    b = usb.Banner()
    for line in ("[BOOT] DC balancer firmware v39 (BENCH_TEST=0)",
                 "*  HIL_SIM=1 — SENSORS ARE SIMULATED (injected over UDP).      *",
                 "Teensy FCHEV ready | BENCH MODE (no Ethernet/Pi) | USB serial only"):
        b.feed(line)
    assert (b.hil_sim, b.use_ethernet) == (1, 0)


def test_the_banner_strings_match_the_firmware_source():
    ino = os.path.join(os.path.dirname(HERE), "teensy_controller", "teensy_controller.ino")
    if not os.path.exists(ino):
        skip("no .ino here")
    src = io.open(ino, encoding="utf-8", errors="replace").read()
    for s in ('"[BOOT] DC balancer firmware v"', '" (BENCH_TEST="',
              '"Teensy FCHEV ready | IP=192.168.1.50 | Listening on port 5001"',
              '"Teensy FCHEV ready | BENCH MODE (no Ethernet/Pi) | USB serial only"',
              '"State 1 -> State 2 (RUN)"', '"State 2 -> State 3 (FINISH)"',
              '"State 3 -> State 1 (IDLE)"', '"[SD] logging -> "', '"[SD] closed: "',
              '"rate: dt="', "IPAddress pi_ip(192, 168, 1, 100);",
              "const int      pi_port    = 5000;", "const int      local_port = 5001;",
              "const uint32_t PI_TIMEOUT_MS = 500;", "for (int i = 1; i < 57; i++) checksum ^= packet[i];"):
        assert s in src, s


def test_telemetry_round_trip():
    raw = wire.encode_telemetry({"timestamp_ms": 123, "V_batt": 8.0, "fault_flags": 0x8001})
    assert len(raw) == 58
    t = wire.decode_telemetry(raw)
    assert t["timestamp_ms"] == 123 and t["fault_flags"] == 0x8001
    assert math.isclose(t["V_batt"], 8.0)
    assert wire.decode_telemetry(raw[:-1] + bytes([raw[-1] ^ 1])) is None


# ── 8. Review fixes (WQ-076 review round) ───────────────────────────────────
def _last_safe(fake, n=5):
    last = [P.packet_fields(x) for _, x in fake.packets[-n:]]
    return bool(last) and all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for f in last)


class _SlowLive(object):
    """A live-line writer that blocks 60 ms per call (a QuickEdit-frozen or
    slow console)."""

    def __init__(self):
        self.calls = 0

    def __call__(self, s):
        self.calls += 1
        time.sleep(0.06)


def test_a1_a_blocking_console_write_does_not_delay_a_frame():
    d = _tmp()
    try:
        slow = _SlowLive()
        res, fake = loopback_run(d, out_live=slow)
        assert slow.calls >= 3 and res["end_reason"] == "complete"
        pr = res["packet_rate"]
        # Without the sender thread each 60 ms write would hold a frame back
        # by up to 60 ms.  A loaded test host still jitters, hence 5 ms.
        assert pr["max_ms"] < 25.0, pr
    finally:
        shutil.rmtree(d, ignore_errors=True)


class _RaiseAt(KeyAt):
    def __init__(self, at_s, exc):
        KeyAt.__init__(self, at_s)
        self.exc = exc

    def poll(self):
        if KeyAt.poll(self) == "stop":
            raise self.exc
        return None


def test_a2_an_exception_in_the_run_loop_stops_through_the_safe_hold():
    d = _tmp()
    try:
        res, fake = loopback_run(d, keys=_RaiseAt(0.7, RuntimeError("boom")))
        assert res["stop_reason"].startswith("internal error"), res["stop_reason"]
        assert res["errors"] and fake.state == 1 and _last_safe(fake)
        assert res["board_idle_after_stop"] is True
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a2_a_sender_thread_error_sends_the_safe_burst():
    d = _tmp()
    try:
        def break_sender(sess, fake):
            orig = sess.stream.step

            def step(t):
                if t > 0.7:
                    raise RuntimeError("sender boom")
                return orig(t)
            sess.stream.step = step
        res, fake = loopback_run(d, before_run=break_sender)
        assert "sender thread" in res["end_reason"], res["end_reason"]
        assert res["emergency_safe_sent"] >= 3
        assert any(P.packet_fields(x)["len"] == 22 and P.packet_fields(x)["mode_cmd"] == 4
                   for _, x in fake.packets)
        assert fake.wait_state(1, 1.0)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a2_repeated_ctrl_c_ends_with_the_safe_burst_and_never_escapes():
    d = _tmp()
    try:
        class TwiceCtrlC(KeyAt):
            n = 0

            def poll(self):
                if KeyAt.poll(self) == "stop" or (self.fired and self.n < 3):
                    self.n += 1
                    raise KeyboardInterrupt
                return None
        res, fake = loopback_run(d, keys=TwiceCtrlC(0.7))
        assert "Ctrl+C" in res["end_reason"] and res["emergency_safe_sent"] >= 3
        assert fake.wait_state(1, 1.0)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a4_the_console_close_handler_stops_with_safe_and_waits_for_the_hold():
    from pi_emulator import app
    import threading
    d = _tmp()
    took = {}
    try:
        def arm(sess, fake):
            app._ACTIVE["session"] = sess

            def close_later():
                time.sleep(0.9)
                t0 = time.perf_counter()
                took["ret"] = app._console_event(app.CTRL_CLOSE)
                took["s"] = time.perf_counter() - t0
                took["hold_done"] = sess.hold_done.is_set()
                took["saved"] = sess.results_saved.is_set()
            th = threading.Thread(target=close_later)
            th.daemon = True
            th.start()
        try:
            res, fake = loopback_run(d, before_run=arm)
        finally:
            app._ACTIVE["session"] = None
        time.sleep(0.2)
        assert res["stop_reason"] == "console window closed"
        assert res["emergency_safe_sent"] >= 3
        assert took["ret"] is True and took["hold_done"] and took["saved"]
        assert took["s"] < app.CLOSE_WAIT_S + app.CLOSE_SAVE_WAIT_S
        assert fake.state == 1 and _last_safe(fake)
        # Ctrl+C and Ctrl+Break are left to Python
        assert app._console_event(app.CTRL_C) is False
        assert app._console_event(app.CTRL_BREAK) is False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _child_cmd(kind):
    if kind == "script":
        return [sys.executable, os.path.join(HERE, "pi_emulator", "run_emulator.py")]
    exe = os.environ.get("PI_EMULATOR_EXE") or os.path.join(
        HERE, "pi_emulator", "dist", "PiEmulator", "PiEmulator.exe")
    if not os.path.exists(exe):
        skip("no built PiEmulator.exe (tools/pi_emulator/build_exe.ps1)")
    return [exe]


def _ctrl_break_child(kind):
    if os.name != "nt":
        skip("Windows only")
    import signal
    import socket
    import subprocess
    d = _tmp()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    tport = s.getsockname()[1]
    s.close()
    fake = FakeTeensy(("127.0.0.1", tport)).start()
    try:
        cmd = _child_cmd(kind) + [
            "run", "hil:purge-dip", "--com", "none", "--bind-ip", "127.0.0.1",
            "--teensy-ip", "127.0.0.1", "--telemetry-port", str(tport),
            "--command-port", str(fake.addr[1]), "--runs-dir", d, "--yes",
            "--preflight-s", "0.5"]
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,
                             creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            assert fake.wait_state(2, 15.0), "the child never entered Run"
            time.sleep(1.0)
            os.kill(p.pid, signal.CTRL_BREAK_EVENT)
            out = p.communicate(timeout=20)[0].decode("utf-8", "replace")
        finally:
            if p.poll() is None:
                p.kill()
        assert "Ctrl+C" in out, out[-2000:]
        assert p.returncode == 3, (p.returncode, out[-2000:])
        assert fake.wait_state(1, 1.0) and _last_safe(fake)
        sides = [os.path.join(d, x, "sidecar.json") for x in os.listdir(d) if
                 os.path.isdir(os.path.join(d, x))]
        side = json.load(io.open(sides[0], encoding="utf-8"))
        assert side["results"]["stop_reason"] == "Ctrl+C"
    finally:
        fake.close()
        shutil.rmtree(d, ignore_errors=True)


def test_a3_ctrl_break_stops_the_fallback_script_through_the_safe_hold():
    _ctrl_break_child("script")


def test_a3_ctrl_break_stops_the_built_executable_through_the_safe_hold():
    _ctrl_break_child("exe")


_CLOSE_HELPER = r'''
import ctypes, sys
k = ctypes.windll.kernel32
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])):
    sys.exit(2)
h = k.GetConsoleWindow()
sys.exit(0 if (h and ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)) else 3)
'''


def test_a4_a_real_window_close_of_the_built_executable_sends_safe_and_saves_the_sidecar():
    """The executable in its own hidden console; WM_CLOSE to that console
    window, which Windows delivers as CTRL_CLOSE_EVENT."""
    if os.name != "nt":
        skip("Windows only")
    import socket
    import subprocess
    exe = _child_cmd("exe")
    d = _tmp()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    tport = s.getsockname()[1]
    s.close()
    fake = FakeTeensy(("127.0.0.1", tport)).start()
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    p = subprocess.Popen(exe + ["run", "hil:purge-dip", "--com", "none", "--bind-ip", "127.0.0.1",
                                "--teensy-ip", "127.0.0.1", "--telemetry-port", str(tport),
                                "--command-port", str(fake.addr[1]), "--runs-dir", d, "--yes",
                                "--preflight-s", "0.5"],
                         creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si)
    try:
        assert fake.wait_state(2, 15.0), "the child never entered Run"
        time.sleep(1.0)
        t_close = time.perf_counter()
        helper = os.path.join(d, "close_helper.py")
        with io.open(helper, "w") as fh:
            fh.write(_CLOSE_HELPER)
        r = subprocess.run([sys.executable, helper, str(p.pid)], timeout=10)
        # 0xC000013A (STATUS_CONTROL_C_EXIT): the helper is attached to the
        # closing console too, so the close ends it after the post.
        if r.returncode not in (0, 0xC000013A, -1073741510):
            skip("could not post WM_CLOSE to the child console (helper exit %d)" % r.returncode)
        p.wait(timeout=10)
        after = [P.packet_fields(x) for pp, x in fake.packets if pp >= t_close]
        assert after and after[-1]["mode_cmd"] == 4
        assert sum(1 for f in after if f["len"] == 22 and f["mode_cmd"] == 4) >= 3
        assert fake.wait_state(1, 1.0)
        sides = [os.path.join(d, x, "sidecar.json") for x in os.listdir(d)
                 if os.path.isdir(os.path.join(d, x))]
        res = json.load(io.open(sides[0], encoding="utf-8"))["results"]
        assert res["stop_reason"] == "console window closed"
    finally:
        if p.poll() is None:
            p.kill()
        fake.close()
        shutil.rmtree(d, ignore_errors=True)


def test_a5_send_never_blocks_and_writes_on_the_reader_thread():
    import threading

    class SlowPort(object):
        def __init__(self):
            self.writes = []

        def read(self):
            time.sleep(0.02)
            return b""

        def write(self, data):
            self.writes.append((threading.current_thread().name, data))
            time.sleep(0.5)
            return len(data)

        def close(self):
            pass
    port = SlowPort()
    con = usb.UsbConsole(port, "SLOW")
    try:
        t0 = time.perf_counter()
        for _ in range(5):
            assert con.send("#") is True
        assert time.perf_counter() - t0 < 0.05
        deadline = time.perf_counter() + 2.0
        while not port.writes and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert port.writes and port.writes[0][0] == "usb-reader"
    finally:
        con.close()


def test_a6_commands_leave_from_the_bench_address_and_a_second_subnet_warns():
    link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0, command_port=9)
    try:
        assert link.tx.getsockname()[0] == "127.0.0.1"
    finally:
        link.close()
    assert PF.check_subnet(["192.168.1.100", "10.0.0.5"])[1] == "PASS"
    c = PF.check_subnet(["192.168.1.100", "192.168.1.23"])
    assert c[1] == "WARN" and "192.168.1.23" in c[2]


def test_a7_a_timeline_stopped_before_its_first_entry_keeps_sending_safe():
    s = P.CommandStream(P.find_profile("hil:share-step"), lookahead=True)
    for ms in range(0, 1001):
        s.step(ms / 1000.0)
    s.stop(1.0, "test")
    pkts = []
    for ms in range(1001, 1500):
        pkts += [P.packet_fields(p) for p in s.step(ms / 1000.0)]
    assert len(pkts) >= 20 and all(f["mode_cmd"] == 4 for f in pkts)
    s = P.CommandStream(P.find_profile("hil:share-step"), lookahead=False)
    for ms in range(0, 1001):
        s.step(ms / 1000.0)
    s.freeze(1.0)
    pkts = [p for ms in range(1001, 1200) for p in s.step(ms / 1000.0)]
    assert len(pkts) >= 8


def test_a8_a_completed_run_ends_through_the_safe_hold():
    d = _tmp()
    try:
        res, fake = loopback_run(d)
        assert res["stop_reason"] == "complete" and res["end_reason"] == "complete"
        assert res["board_idle_after_stop"] is True and _last_safe(fake)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a9_a_board_that_does_not_answer_idle_is_refused_before_any_frame():
    d = _tmp()
    try:
        def not_idle(sess, fake):
            fake._set_state(98)
        res, fake = loopback_run(d, before_run=not_idle)
        assert res["end_reason"].startswith("refused"), res["end_reason"]
        assert fake.packets == []
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a9_the_build_line_is_the_primary_firmware_check():
    checks, _ = _preflight()
    fw = [c for c in checks if c[0] == "firmware"][0]
    assert fw[1] == "PASS" and "[BUILD] line" in fw[2], fw
    fw = [c for c in _preflight(fw=1039)[0] if c[0] == "firmware"][0]
    assert fw[1] == "WARN" and "FF-off" in fw[2], fw
    fw = [c for c in _preflight(build_line=False)[0] if c[0] == "firmware"][0]
    assert fw[1] == "WARN" and "flash the current main bench build" in fw[2], fw
    fw = [c for c in _preflight(build_line=False, fw=38)[0] if c[0] == "firmware"][0]
    assert fw[1] == "FAIL", fw                 # the boot banner still catches a wrong image
    fw = [c for c in _preflight(bench_test=0)[0] if c[0] == "firmware"][0]
    assert fw[1] == "FAIL" and "[BUILD]" in fw[2], fw
    b = usb.parse_build_line("[BUILD] fw=39 BENCH_TEST=1 HIL_SIM=0 USE_ETHERNET=1 "
                             "USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0")
    assert b == {"fw": 39, "bench_test": 1, "hil_sim": 0, "use_ethernet": 1,
                 "use_drive_feedforward": 1, "fc_charge_allowed": 0}


def test_a10_keep_awake_and_quickedit_contexts_are_harmless():
    from pi_emulator.runner import KeepAwake, QuickEditOff
    with KeepAwake(), QuickEditOff():
        pass


def test_b1_the_console_reopens_a_lost_port_and_send_never_raises():
    class Dead(object):
        def read(self):
            raise OSError("device gone")

        def write(self, d):
            raise OSError("device gone")

        def close(self):
            pass

    class Live(object):
        def __init__(self):
            self.sent = False

        def read(self):
            time.sleep(0.02)
            if not self.sent:
                self.sent = True
                return b"[BOOT] DC balancer firmware v39 (BENCH_TEST=1)\r\n"
            return b""

        def write(self, d):
            return len(d)

        def close(self):
            pass
    tries = {"n": 0}

    def reopen():
        tries["n"] += 1
        return (Live(), "COM9") if tries["n"] >= 2 else None
    con = usb.UsbConsole(Dead(), "COM9", reopen=reopen, reconnect_s=0.05)
    try:
        deadline = time.perf_counter() + 3.0
        while (not con.banner.seen) and time.perf_counter() < deadline:
            time.sleep(0.02)
        lines = [l for _, l in con.drain()]
        assert any("lost" in l for l in lines) and any("reconnected" in l for l in lines)
        assert con.banner.fw_version_logged == 39 and con.reconnects == 1 and con.connected
    finally:
        con.close()
    con = usb.UsbConsole(None, "?", reopen=None)
    try:
        assert con.send("?") is False          # dropped, noted, no exception
    finally:
        con.close()


def test_b6_the_rate_summary_reports_percentiles_and_the_outlier_fraction():
    from pi_emulator.runner import PacketStats
    st = PacketStats()
    t = 0.0
    for i in range(1001):
        t += 0.020 if i % 100 else 0.0205
        st.add(t, {"len": 33, "counter": i & 0xFFFF, "frame": i & 0xFFFF})
    s = st.summary(None)
    # WQ-082: the spacing count is report-only; the verdict is the send-grid
    # rule, and a sender that slips 0.5 ms every 100 frames drifts off grid.
    assert s["verdict"] == "WARN" and s["outside_20pm0p2"] == 10
    assert any(r.startswith("grid p99") for r in s["warn_reasons"]), s
    assert abs(s["outside_fraction"] - 0.01) < 1e-9
    assert abs(s["p50_ms"] - 20.0) < 1e-6 and s["p999_ms"] >= s["p99_ms"] >= s["p50_ms"]


def test_b7_console_lines_from_before_the_session_are_discarded():
    d = _tmp()
    try:
        def stale(sess, fake):
            pass
        link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0, command_port=9)
        con = usb.UsbConsole(None, "X")
        con.lines.put((0.0, "State 1 -> State 2 (RUN)"))
        from pi_emulator.runner import RunSession
        s = RunSession(P.CommandStream(loopback_profile()), link, d, console=con,
                       out=lambda x: None, out_live=lambda x: None)
        s._poll_console(time.perf_counter())
        assert s.board_state is None
        s.folder.close()
        con.close()
        link.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_c_telemetry_format_matches_the_firmware_offsets():
    """TELEM_FMT against the sendTelemetry() layout comment of the .ino
    ("Offset | Bytes | Field", protocol v4, 58 bytes), not against the
    emulator's own encoder.  Hard-coded copy of that table (fw v39) when the
    .ino is not present."""
    import re
    table = [(0, 1, "SYNC"), (1, 4, "timestamp"), (5, 2, "pkt_counter_T"), (7, 4, "v_actual"),
             (11, 4, "V_batt"), (15, 4, "I_batt"), (19, 4, "I_charge"), (23, 4, "V_fc"),
             (27, 4, "I_fc"), (31, 4, "V_bus"), (35, 4, "V_rgn"), (39, 4, "V_chg"),
             (43, 4, "power_share_actual"), (47, 2, "fc_u16"), (49, 2, "bt_u16"),
             (51, 1, "charger_status"), (52, 1, "switch_state"), (53, 2, "fault_flags"),
             (55, 1, "error_code"), (56, 1, "error_source_state"), (57, 1, "checksum")]
    ino = os.path.join(os.path.dirname(HERE), "teensy_controller", "teensy_controller.ino")
    if os.path.exists(ino):
        src = io.open(ino, encoding="utf-8", errors="replace").read()
        i = src.index("Telemetry packet layout")
        blk = src[i:src.index("void sendTelemetry() {", i)]
        rows = re.findall(r"^\s\*\s+(\d+)\s+\|\s+(\d+)\s+\|\s+(\w+)", blk, re.M)
        assert [(int(a), int(b)) for a, b, _ in rows] == [(a, b) for a, b, _ in table]
    codes = wire.TELEM_FMT[1:]
    off = 0
    for (o, size, _name), code in zip(table, codes):
        assert off == o and struct.calcsize("<" + code) == size, (_name, off, o)
        off += size
    assert off == 58 == wire.TELEM_SIZE


# ── plain-script runner (Python 3.8 without pytest) ─────────────────────────
if __name__ == "__main__":
    names = sorted(n for n in dir() if n.startswith("test_"))
    passed = failed = skipped = 0
    for n in names:
        try:
            globals()[n]()
        except Skip as exc:
            skipped += 1
            print("SKIP %s: %s" % (n, exc))
        except Exception as exc:
            failed += 1
            import traceback
            traceback.print_exc()
            print("FAIL %s: %r" % (n, exc))
        else:
            passed += 1
            print("ok   %s" % n)
    print("%d passed, %d failed, %d skipped (Python %s)"
          % (passed, failed, skipped, sys.version.split()[0]))
    sys.exit(1 if failed else 0)
