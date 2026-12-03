"""Tests of the laptop live EMS (WQ-077 Laptop Live EMS, D-148).

Runs under pytest (both tools suites) and as a plain script without pytest:

    py -3.8 tools/test_pi_live.py

The live loopback tests run the Pi's own node files (tools/pi_ros_nodes/)
under tools/pi_emulator/rosshim.py against the fake Teensy on 127.0.0.1 in
real time (about 4-6 s each).  The SDP node needs numpy and scipy, and the
rosbag_analysis read-back needs mcap / mcap-ros2-support / numpy: those tests
skip on the stdlib interpreter and run on the numpy one.  Nothing touches the
board, the Ethernet adapter or a real address.
"""

import io
import json
import math
import os
import re
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from pi_emulator import live as L  # noqa: E402
from pi_emulator import rosshim, rosbag_mcap, wire, app  # noqa: E402
from pi_emulator import profiles as P  # noqa: E402
from pi_emulator.selftest import live_loopback_run, KeyAt, LIVE_TEST_CYCLE  # noqa: E402
from pi_emulator.fake_teensy import FakeTeensy  # noqa: E402


class Skip(Exception):
    pass


def skip(msg):
    try:
        import pytest
    except ImportError:
        raise Skip(msg)
    pytest.skip(msg)


class _Tmp(object):
    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix="test_pi_live_")
        return self.path

    def __exit__(self, *a):
        shutil.rmtree(self.path, ignore_errors=True)


# Two messages of logs/rosbags/rosbag_sdp_2026-10-28_20-46-53 (the Pi's bag),
# raw CDR payloads as read with the mcap package.
PI_BAG_EMS_COMMAND = bytes.fromhex(
    "00010000000000000000000005000000000000000000000000000000333333333333eb3f"
    "00000000000000000000000000000000000000000000f03f")
PI_BAG_VEHICLE_STATE = bytes.fromhex(
    "00010000000000000000000012000000000000000000000000000000000000c047a71f40000000000881903f000000000000000000000000de4b25400000000000000000000000e00bda2f4000000060382d2b400000000000000000000000000000e03f00000000c011d34000000000c011d34000000000000000000000000000804340000000000000000000000000000000000000000000000000ad1cdaebb8d7e83f")


# ── the working copy ──────────────────────────────────────────────────────────
def test_copies_match_sources_json_and_the_references():
    src = L.sources()
    d = L.nodes_dir()
    assert set(src) == set(f for f in os.listdir(d)
                           if f != "SOURCES.json" and os.path.isfile(os.path.join(d, f)))
    for name, info in src.items():
        copy = os.path.join(L.nodes_dir(), name)
        assert L.file_sha256(copy) == info["sha256"], name
        ref = os.path.join(REPO, info["source"])
        assert os.path.exists(ref), ref
        assert L.file_sha256(ref) == info["sha256"], "reference changed: " + info["source"]
    for key, fname in L.NODE_FILES.items():
        assert fname in src, key
    assert all(ok for _n, _s, ok in L.verify_copies())


def test_the_shim_covers_every_ros_call_of_the_node_files():
    rosshim.install_modules()
    import rclpy
    from rclpy.node import Node
    import rclpy.qos as qos
    for fname in L.NODE_FILES.values():
        with io.open(os.path.join(L.nodes_dir(), fname), encoding="utf-8") as fh:
            text = fh.read()
        for imp in re.findall(r"^\s*(?:from|import) (rclpy[\w.]*|std_msgs[\w.]*)", text, re.M):
            assert imp in sys.modules, (fname, imp)
        for name in re.findall(r"from rclpy\.qos import ([\w, ]+)", text):
            for n in name.split(","):
                assert hasattr(qos, n.strip()), (fname, n)
        for fn in re.findall(r"\brclpy\.(\w+)\(", text):
            assert hasattr(rclpy, fn), (fname, fn)
        for fn in re.findall(r"self\.(create_\w+|declare_\w+|get_parameter|destroy_node)\(", text):
            assert hasattr(Node, fn), (fname, fn)
        for fn in re.findall(r"get_logger\(\)\s*\.\s*(\w+)\(", text):
            assert hasattr(rosshim.Logger, fn), (fname, fn)
        for fn in re.findall(r"(\w+Policy)\.(\w+)", text):
            assert hasattr(getattr(qos, fn[0]), fn[1]), (fname, fn)


# ── rosshim semantics ─────────────────────────────────────────────────────────
def test_nodes_see_a_fine_monotonic_clock():
    # fw39-bench step 11, 2026-12-01 and 2026-12-02: drive_cycle_node_newbuild.py
    # dies when its first playback tick reads elapsed == 0.0 exactly, because
    # _get_current()'s t <= 0 exit returns two values to a three-value unpack.
    # The Pi's clock never reads exactly 0.0 there; Python 3.12's Windows
    # monotonic() (15.6 ms steps) did on most runs. The node file stays a byte
    # copy (D-102, D-148): the emulator gives every node perf_counter().
    rosshim.install_modules()
    for key in ("drive_cycle", "simple", "sweep", "bridge"):
        mod = L.load_node_module(key)
        assert mod.time.monotonic is time.perf_counter, key
        assert mod.time.sleep is time.sleep, key
    assert time.monotonic is not time.perf_counter      # the real module is untouched


def test_drive_cycle_node_still_dies_at_elapsed_exactly_zero():
    # Pins the Pi-side defect the clock above works around (change request
    # docs/pi_drive_cycle_change_request_20261202.md). When the Pi code is
    # fixed and re-copied, this test fails: drop it and keep the clock.
    rosshim.install_modules()
    mod = L.load_node_module("drive_cycle")

    class _Pub(object):
        def publish(self, msg):
            pass

    class _Self(object):
        _times = [0.0, 1.0, 2.0]
        _speeds = [0.0, 1.0, 0.0]
        _mass = 3.5
        _total_s = 2.0
        _loop = False
        _done = False
        _pub_dc = _Pub()

        def _get_current(self, t):
            return mod.DriveCycleNode._get_current(self, t)
    s = _Self()
    s._start_t = 100.0
    real = mod.time
    try:
        mod.time = types.SimpleNamespace(monotonic=lambda: 100.0)   # elapsed == 0.0
        try:
            mod.DriveCycleNode._publish(s)
            raise AssertionError("the node no longer dies at elapsed 0.0: drop this test")
        except ValueError as exc:
            assert "not enough values to unpack" in str(exc)
        mod.time = types.SimpleNamespace(monotonic=lambda: 100.0 + 1e-6)
        mod.DriveCycleNode._publish(s)                               # 1 us later: fine
    finally:
        mod.time = real


def _drive_cycle_ticks(clock, now, ticks, jitter_s=0.002):
    """WQ-081: build the real DriveCycleNode under rosshim with `clock` as its
    time.monotonic(), then call its 20 Hz publish callback `ticks` times on a
    simulated timeline (creation at now[0], tick k at + 0.05 k + jitter_s, as
    rosshim's timer fires one period after creation).  Returns (published
    data lists, the tick that raised or None, the exception or None)."""
    g = rosshim.Graph().activate()
    mod = L.load_node_module("drive_cycle")
    mod.time = clock
    out = []
    try:
        rosshim._init(["--ros-args", "-p", "start_delay:=3.0"])
        node = mod.DriveCycleNode()                 # no csv_path: the 120 s sine profile

        class _Cap(object):
            def publish(self, msg):
                out.append(list(msg.data))
        node._pub_dc = _Cap()
        t_create = now[0]
        for k in range(1, ticks + 1):
            now[0] = t_create + 0.05 * k + jitter_s
            try:
                node._publish()
            except ValueError as exc:
                return out, k, exc
        node.destroy_node()
        return out, None, None
    finally:
        rosshim._init(None)
        g.deactivate()


def test_drive_cycle_node_passes_its_start_delay_on_the_pi_clock():
    # WQ-081 acceptance.  The 2026-12-02 plan analysis: the drive-cycle node
    # died on 8 of 8 attempts at its 60th tick, because start_delay 3.0 s is
    # exactly 192 steps of Windows Python 3.12's monotonic() (GetTickCount64,
    # 15.625 ms), so a tick a few ms after the start delay reads elapsed 0.0.
    step = 0.015625
    now = [1000.001]                               # 1000.0 = 64000 steps exactly
    coarse = L.pi_time_module(clock=lambda: math.floor(now[0] / step) * step)
    out, k, exc = _drive_cycle_ticks(coarse, now, 80)
    assert k == 60 and "not enough values to unpack" in str(exc), (k, exc)
    # The same timeline and the same node with the emulator's node clock
    # (pi_time_module: monotonic() = a fine clock, here the simulated time
    # itself): the clock lands 2 ms after _start_t, so the node plays.
    now = [1000.001]
    fine = L.pi_time_module(clock=lambda: now[0])
    out, k, exc = _drive_cycle_ticks(fine, now, 100)
    assert k is None and exc is None, (k, exc)
    assert len(out) == 100
    assert all(d == [0.0] * 5 for d in out[:59])           # the start delay
    assert out[59][2] > 0.0 and len(out[59]) == 5            # tick 60: playback, elapsed > 0
    assert all(d[0] > 0.0 for d in out[59:])                  # the sine profile, 3 +/- 2 m/s
    # The default node clock is perf_counter (1e-07 s on Windows): it cannot
    # read the same value 3 s apart, so elapsed is never exactly 0.0.
    assert L.pi_time_module().monotonic is time.perf_counter
    assert time.get_clock_info("perf_counter").resolution <= 1e-6


def test_stall_recorder_gap_rows_gc_rows_and_summary():
    import csv
    import gc
    from pi_emulator.stalls import StallRecorder, HEADER
    with _Tmp() as d:
        r = StallRecorder(d)
        assert not os.path.exists(r.path)                  # opened at start()
        r.start(100.0)
        r.tick("sender", now=100.000)
        r.tick("sender", now=100.005)
        r.tick("sender", now=100.0861)                    # 81.1 ms: a stall
        r.tick("sender", now=100.1151)                    # 29.0 ms: under 30 ms
        r.seed("n/timer0", 100.0)
        r.tick("n/timer0", expected_s=0.05, now=100.05)   # on time
        r.tick("n/timer0", expected_s=0.05, now=100.19)   # 90 ms late
        r.tick("n/timer0", expected_s=0.05, now=100.24)   # on time
        assert r._on_gc in gc.callbacks
        gc.collect()                                       # a generation-2 collection: a row
        r.close()
        assert r._on_gc not in gc.callbacks
        with io.open(r.path, encoding="ascii") as fh:
            rows = list(csv.DictReader(fh))
            fh.seek(0)
            assert fh.readline().strip() == ",".join(HEADER)
        gaps = [(x["source"], x["length_ms"], x["expected_ms"], x["run_t_s"])
                for x in rows if x["kind"] == "gap"]
        assert gaps == [("sender", "81.100", "0.000", "0.086100"),
                        ("n/timer0", "90.000", "50.000", "0.190000")], gaps
        gcr = [x for x in rows if x["kind"] == "gc"]
        assert any(x["detail"].startswith("generation 2 ") for x in gcr), gcr
        s = r.summary()
        assert s["sources"]["sender"] == {"ticks": 4, "gaps_over_min": 1, "max_gap_ms": 81.1}
        assert s["sources"]["n/timer0"]["gaps_over_min"] == 1
        assert s["gc"]["2"]["count"] >= 1 and s["write_error"] is None


def test_a_late_node_timer_is_a_stall_row():
    # WQ-081: rosshim reports each node timer that fires more than 30 ms after
    # its period (a callback that blocked the node's thread for 100 ms).
    from pi_emulator.stalls import StallRecorder
    with _Tmp() as d:
        rec = StallRecorder(d)
        rec.start(time.perf_counter())
        g = rosshim.Graph().activate()
        g.stalls = rec
        n_calls = {"n": 0}
        try:
            def main(args):
                import rclpy
                from rclpy.node import Node
                rclpy.init(args=args)
                n = Node("slow")

                def tick():
                    n_calls["n"] += 1
                    if n_calls["n"] == 3:
                        time.sleep(0.1)
                n.create_timer(0.02, tick)
                rclpy.spin(n)
                n.destroy_node()
            g.start_node("slow", main, [])
            time.sleep(0.4)
            g.stop_node("slow")
        finally:
            g.deactivate()
            rec.close()
        s = rec.summary()["sources"]["slow/timer0"]
        assert s["gaps_over_min"] >= 1 and s["max_gap_ms"] >= 60.0, s
        with io.open(rec.path, encoding="ascii") as fh:
            assert "slow/timer0,gap," in fh.read()


def test_ros_args_and_the_parameter_type_rule():
    assert rosshim.parse_ros_args(["--ros-args", "-p", "a:=20", "-p", "b:=20.0", "-p",
                                   "c:=true", "-p", "d:=staircase", "-p", "e:=1e-9"]) == {
        "a": 20, "b": 20.0, "c": True, "d": "staircase", "e": 1e-9}
    for v in (20.0, 0.125, True, False, 14, "triangle"):
        assert rosshim.parse_override(L.ros_value(v)) == v
        assert type(rosshim.parse_override(L.ros_value(v))) is type(v)
    g = rosshim.Graph().activate()
    try:
        out = {}

        def main(args):
            import rclpy
            from rclpy.node import Node
            rclpy.init(args=args)
            n = Node("t")
            out["p"] = n.declare_parameter("period_s", 20.0).value
            out["q"] = n.declare_parameter("n_steps", 7).value
        th = g.start_node("t", main, L.ros_args({"period_s": 5.0}))
        th.join(2.0)
        assert out == {"p": 5.0, "q": 7}
        # fchev_run.sh: "20" for a double parameter kills the node at declare.
        th = g.start_node("t2", main, ["--ros-args", "-p", "period_s:=20"])
        th.join(2.0)
        assert th.finished and "InvalidParameterTypeException" in th.error
        assert ("t2", th.error) in g.dead_nodes()
    finally:
        g.deactivate()


def test_keep_last_qos_rule_and_timers():
    g = rosshim.Graph().activate()
    got = {"rel": [], "be": [], "ticks": 0}
    stop = threading.Event()
    try:
        def main(args):
            import rclpy
            from rclpy.node import Node
            from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
            from std_msgs.msg import Float64MultiArray
            rclpy.init(args=args)
            n = Node("sub")
            be = QoSProfile(reliability=ReliabilityPolicy.BEST_EFFORT,
                            history=HistoryPolicy.KEEP_LAST, depth=1)
            rel = QoSProfile(reliability=ReliabilityPolicy.RELIABLE,
                             history=HistoryPolicy.KEEP_LAST, depth=10)
            n.create_subscription(Float64MultiArray, "/x", lambda m: got["rel"].append(m.data[0]), rel)
            n.create_subscription(Float64MultiArray, "/y", lambda m: got["be"].append(m.data[0]), be)
            pub_be = n.create_publisher(Float64MultiArray, "/x", be)   # BE -> RELIABLE: dropped
            pub_y = n.create_publisher(Float64MultiArray, "/y", rel)

            def tick():
                got["ticks"] += 1
                if got["ticks"] == 1:
                    for i in range(5):
                        m = Float64MultiArray()
                        m.data = [float(i)]
                        pub_be.publish(m)
                        pub_y.publish(m)            # depth 1: only the last survives
            n.create_timer(0.02, tick)
            rclpy.spin(n)
            n.destroy_node()
        g.start_node("sub", main, [])
        time.sleep(0.5)
        g.stop_node("sub")
        assert got["rel"] == []
        assert got["be"] == [4.0]
        assert 10 <= got["ticks"] <= 30, got["ticks"]
        assert any(k[2] == "/x" for k in g.qos_mismatch)
        assert g.dead_nodes() == []
    finally:
        g.deactivate()
        stop.set()


# ── CDR / MCAP ────────────────────────────────────────────────────────────────
def test_cdr_is_byte_identical_to_the_pi_bag():
    for raw, n in ((PI_BAG_EMS_COMMAND, 5), (PI_BAG_VEHICLE_STATE, 18)):
        vals = rosbag_mcap.decode_float64_multiarray(raw)
        assert len(vals) == n
        assert rosbag_mcap.cdr_float64_multiarray(vals) == raw
    assert rosbag_mcap.decode_float64_multiarray(PI_BAG_EMS_COMMAND) == [0.0, 0.85, 0.0, 0.0, 1.0]
    empty = rosbag_mcap.cdr_float64_multiarray([])
    assert rosbag_mcap.decode_float64_multiarray(empty) == []


def _write_small_bag(d):
    b = rosbag_mcap.BagWriter(d, "rosbag_test_x")
    m = rosshim.Float64MultiArray([1.5, -2.0, 3.25])
    t0 = 1793245735813226240
    b.record("/vehicle_state", rosbag_mcap.F64MA, m, t0, rosshim.QoSProfile(reliability=2))
    b.record("/ems_command", rosbag_mcap.F64MA, rosshim.Float64MultiArray([0.5, 0.3, 0.0, 0.0, 1.0]),
             t0 - 5, None)                        # earlier stamp: kept non-decreasing
    b.rosout(t0 + 10, 30, "teensy_bridge_node", "hello", "f.py", "fn", 12)
    b.close()
    return b


def test_bag_folder_layout_and_stdlib_read_back():
    with _Tmp() as d:
        b = _write_small_bag(d)
        assert sorted(os.listdir(b.dir)) == ["metadata.yaml", "rosbag_test_x_0.mcap"]
        msgs = rosbag_mcap.read_messages(b.path)
        assert [m[0] for m in msgs] == ["/vehicle_state", "/ems_command", "/rosout"]
        assert rosbag_mcap.decode_float64_multiarray(msgs[0][3]) == [1.5, -2.0, 3.25]
        times = [m[2] for m in msgs]
        assert times == sorted(times)
        with io.open(b.path, "rb") as fh:
            raw = fh.read()
        assert raw.startswith(rosbag_mcap.MAGIC) and raw.endswith(rosbag_mcap.MAGIC)
        meta = io.open(os.path.join(b.dir, "metadata.yaml"), encoding="utf-8").read()
        assert "message_count: 3" in meta and "storage_identifier: mcap" in meta


def _mcap_ros2():
    try:
        from mcap_ros2.reader import read_ros2_messages
    except Exception as exc:
        skip("mcap_ros2 not installed here: %r" % (exc,))
    return read_ros2_messages


def test_bag_reads_with_mcap_ros2():
    read_ros2_messages = _mcap_ros2()
    with _Tmp() as d:
        b = _write_small_bag(d)
        got = [(m.channel.topic, m.ros_msg) for m in read_ros2_messages(b.path)]
        assert list(got[0][1].data) == [1.5, -2.0, 3.25]
        assert list(got[1][1].data) == [0.5, 0.3, 0.0, 0.0, 1.0]
        log = got[2][1]
        assert (log.level, log.name, log.msg, log.file, log.function, log.line) == (
            30, "teensy_bridge_node", "hello", "f.py", "fn", 12)


# ── the command stream ────────────────────────────────────────────────────────
def _pkt(v=1.0, share=0.5, chg=0.0, mode=0):
    import pi_command
    return pi_command.pack_pi_command(123, 7, v, share, chg, mode, 0)


def test_live_stream_clamps_holds_and_stops():
    with _Tmp() as d:
        cyc = os.path.join(d, "c.csv")
        with open(cyc, "w") as fh:
            fh.write(LIVE_TEST_CYCLE)
        spec = L.LiveSpec("simple", cyc, gaps_s=(0.1, 0.1, 0.1), record=False)
        br = L.BridgeLink()
        s = L.LiveCommandStream(spec, br)
        p = P.packet_fields(s.step(0.0)[0])
        assert p["mode_cmd"] == 4 and p["v_setpoint"] == 0.0       # nothing from the bridge yet
        br.on_send(_pkt(9.0, 1.0, 1.0, 1), ("192.168.1.50", 5001))
        p = P.packet_fields(s.step(0.02)[0])
        assert p["len"] == 22 and p["mode_cmd"] == 1
        assert p["v_setpoint"] == L.LIVE_V_MAX
        assert abs(p["share"] - wire.SHARE_CMD_MAX) < 1e-6 and p["charge_goal"] == 0.0
        br.on_send(_pkt(float("nan"), 0.3, 0.0, 0), ("192.168.1.50", 5001))
        p = P.packet_fields(s.step(0.04)[0])
        assert p["v_setpoint"] == L.LIVE_V_MAX and abs(p["share"] - 0.3) < 1e-6   # NaN holds
        br.on_send(b"\xbb" + b"\x00" * 20 + b"\x01", ("x", 1))            # bad checksum
        assert br.invalid == 1
        s.freeze(0.05)
        br.on_send(_pkt(0.5, 0.6, 0.0, 0), ("192.168.1.50", 5001))
        p = P.packet_fields(s.step(0.06)[0])
        assert p["v_setpoint"] == L.LIVE_V_MAX and abs(p["share"] - 0.3) < 1e-6   # S-02 hold
        s.unfreeze(0.07)
        p = P.packet_fields(s.step(0.08)[0])
        assert abs(p["v_setpoint"] - 0.5) < 1e-6
        s.stop(0.09, "test")
        br.on_send(_pkt(2.0, 0.6, 0.0, 0), ("192.168.1.50", 5001))
        p = P.packet_fields(s.step(0.10)[0])
        assert p["mode_cmd"] == 4 and p["v_setpoint"] == 0.0 and p["share"] == 0.5
        s2 = L.LiveCommandStream(spec, br, share_override=True)
        br.on_send(_pkt(1.0, 1.0, 0.0, 1), ("192.168.1.50", 5001))
        assert P.packet_fields(s2.step(0.0)[0])["share"] == 1.0


def test_live_spec_rules():
    with _Tmp() as d:
        def raises(fn):
            try:
                fn()
            except ValueError:
                return True
            return False
        assert raises(lambda: L.LiveSpec("simple", None))                 # no cycle, no duration
        assert raises(lambda: L.LiveSpec("sweep", None, {"v_hold": 5.0}, duration_s=10))
        bad = os.path.join(d, "bad.csv")
        with open(bad, "w") as fh:
            fh.write("time_s,v_mps\n0,0\n1,2\n")                        # not at rest
        assert raises(lambda: L.LiveSpec("simple", bad))
        ok = os.path.join(d, "ok.csv")
        with open(ok, "w") as fh:
            fh.write(LIVE_TEST_CYCLE)
        s = L.LiveSpec("simple", ok)
        assert abs(s.duration_s - (6.0 + 3.0 + 2.0 + L.TAIL_S)) < 1e-9
        plan = s.launch_plan()
        assert [(d_, k) for d_, k, _a in plan] == [(0.0, "bridge"), (3.0, "simple"),
                                                  (6.0, "drive_cycle")]
        assert plan[2][2][:3] == ["--ros-args", "-p", "csv_path:=" + os.path.abspath(ok)]
        n = L.LiveSpec("none", ok)
        assert [k for _d, k, _a in n.launch_plan()] == ["bridge", "drive_cycle"]
        assert L.LiveSpec("sweep", None, {"clip_feasible": False}, duration_s=5).bag_label() \
            .startswith("rosbag_sweep-noclip_")


# ── live loopback runs ────────────────────────────────────────────────────────
def _bag_topics(res):
    bag = res["live"]["rosbag"]
    mc = os.path.join(bag, os.path.basename(bag) + "_0.mcap")
    return bag, mc, rosbag_mcap.read_messages(mc)


def test_live_simple_run_end_to_end():
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d)
        assert res["end_reason"] == "complete", res["end_reason"]
        assert [s for _, s in fake.states][:4] == [1, 2, 3, 1]
        fields = [P.packet_fields(p) for _, p in fake.packets]
        assert all(f is not None and f["len"] == 22 for f in fields)
        assert all(f["charge_goal"] == 0.0 for f in fields)
        assert all(wire.SHARE_CMD_MIN - 1e-6 <= f["share"] <= wire.SHARE_CMD_MAX + 1e-6
                   or f["mode_cmd"] == 4 for f in fields)
        assert max(f["v_setpoint"] for f in fields) > 0.5           # the cycle reached the board
        assert fields[-1]["mode_cmd"] == 4 and fields[-1]["v_setpoint"] == 0.0
        sc = json.load(io.open(os.path.join(res["folder"], "sidecar.json"), encoding="utf-8"))
        live = sc["live"]
        assert set(live["node_files"]) == {"bridge", "simple", "drive_cycle"}
        assert all(v["matches_source"] for v in live["node_files"].values())
        assert live["bridge"]["bridge_destinations"] == {"192.168.1.50:5001": live["bridge"]["datagrams_from_bridge"]}
        assert live["node_errors"] == [] and live["load_errors"] == []
        assert sc["config"]["live"]["share_clamped_frames"] >= 0
        bag, mc, msgs = _bag_topics(res)
        topics = set(m[0] for m in msgs)
        assert {"/vehicle_state", "/ems_command", "/ems_diagnostics", "/drive_cycle",
                "/drive_cycle_status", "/comms_status", "/soc_diagnostics", "/h2_usage",
                "/rosout"} <= topics
        vs = [rosbag_mcap.decode_float64_multiarray(m[3]) for m in msgs if m[0] == "/vehicle_state"]
        assert all(len(v) == 18 for v in vs)
        assert max(v[0] for v in vs) > 0.3                        # v_actual from the board
        assert all(v[14] == 0 for v in vs)                         # no fault, no stale mark
        assert os.path.exists(os.path.join(res["folder"], "ros_nodes.log"))
        assert all(not th.is_alive() for th in sess.graph.threads.values())
        # WQ-081: a loopback live run writes stalls.csv; the sender, the main
        # loop, the bridge's receive thread and every node timer are tracked.
        assert os.path.exists(os.path.join(res["folder"], "stalls.csv"))
        src = sc["stalls"]["sources"]
        assert {"sender", "main-rx", "bridge-rx"} <= set(src), sorted(src)
        timers = [k for k in src if "/timer" in k]
        assert any(k.startswith("drive_cycle_node/") for k in timers), timers
        assert len(timers) >= 5, timers          # bridge 3, simple 1, drive cycle 2
        assert src["bridge-rx"]["ticks"] > 10


def test_live_operator_stop_sends_safe_until_idle():
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d, stop_at=1.4)
        assert "operator" in res["stop_reason"]
        assert fake.state == 1
        tail = [P.packet_fields(p) for _, p in fake.packets][-5:]
        assert all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for f in tail)
        assert sess.bag.closed


def test_live_window_close_stops_the_nodes_fast():
    """A console close (Windows ends the process about 5 s later) stops the run
    through the SAFE hold and then stops the nodes without the graceful gaps."""
    with _Tmp() as d:
        box = {}

        class CloseAt(object):
            def __init__(self):
                self.t0 = None

            def poll(self):
                if self.t0 is None:
                    self.t0 = time.perf_counter()
                if time.perf_counter() - self.t0 >= 1.4:
                    box["sess"].close_requested = True
                return None

        def before(sess, fake):
            box["sess"] = sess
        res, fake, sess = live_loopback_run(d, keys=CloseAt(), before_run=before)
        assert res["stop_reason"] == "console window closed"
        assert sess.bag.closed and fake.state == 1
        assert all(not th.is_alive() for th in sess.graph.threads.values())


# ── review fixes (S1, S3, P1, P2, P3, P5, F2) ──────────────────────────────────
class HookAt(object):
    """A key source that runs `fn(sess)` once, `at_s` after the first poll."""

    def __init__(self, at_s, fn, box):
        self.at_s, self.fn, self.box = at_s, fn, box
        self.t0 = None
        self.done = False

    def poll(self):
        if self.t0 is None:
            self.t0 = time.perf_counter()
        if not self.done and time.perf_counter() - self.t0 >= self.at_s:
            self.done = True
            self.box["hang_t"] = time.perf_counter()
            self.fn(self.box["sess"])
        return None


def _hang_node(name, release):
    """Block a node's executor thread (its timers and callbacks) until
    `release` is set: a hung process on the Pi."""
    def fn(sess):
        for n in list(sess.graph.nodes):
            if n.get_name() == name:
                n.create_timer(0.001, lambda: release.wait(10.0))
    return fn


def test_stale_bridge_command_is_never_resent():
    """S1, the reviewer's probe: one datagram, then nothing.  Before the fix
    the stream re-sent it at 50 Hz forever."""
    spec = L.LiveSpec(ems="none", duration_s=60.0, record=False)
    br = L.BridgeLink()
    st = L.LiveCommandStream(spec, br)
    br.on_send(_pkt(2.0, 0.5, 0.0, 0), ("192.168.1.50", 5001))
    f = P.packet_fields(st.step(0.0)[0])
    assert f["mode_cmd"] == 0 and f["v_setpoint"] == 2.0
    br.latest_t -= L.BRIDGE_SILENT_S + 0.05            # the bridge went quiet
    f = P.packet_fields(st.step(0.02)[0])
    assert f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0
    assert st.bridge_silent_t == 0.02
    br.on_send(_pkt(2.0, 0.5, 0.0, 0), ("192.168.1.50", 5001))  # back: still SAFE (latched)
    f = P.packet_fields(st.step(0.04)[0])
    assert f["mode_cmd"] == 4


def test_a_hung_bridge_sends_safe_within_350_ms_and_stops_the_run():
    release = threading.Event()
    box = {}
    try:
        with _Tmp() as d:
            res, fake, sess = live_loopback_run(
                d, keys=HookAt(1.5, _hang_node("teensy_bridge_node", release), box),
                before_run=lambda s, f: box.__setitem__("sess", s))
            release.set()
            assert res["stop_reason"].startswith("Pi bridge silent"), res["stop_reason"]
            assert fake.state == 1
            after = [(p, P.packet_fields(x)) for p, x in fake.packets if p >= box["hang_t"] + 0.35]
            assert after and all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0 for _p, f in after)
            before = [f for p, f in ((p, P.packet_fields(x)) for p, x in fake.packets)
                      if p < box["hang_t"]]
            assert any(f["mode_cmd"] != 4 for f in before)          # it was in Run first
    finally:
        release.set()


def test_a_hung_ems_stops_the_run_with_its_reason():
    release = threading.Event()
    box = {}
    try:
        with _Tmp() as d:
            res, fake, sess = live_loopback_run(
                d, keys=HookAt(1.5, _hang_node("simple_ems_node", release), box),
                before_run=lambda s, f: box.__setitem__("sess", s))
            release.set()
            assert res["stop_reason"].startswith("Pi EMS"), res["stop_reason"]
            assert res["stop_reason"] != "complete" and fake.state == 1
    finally:
        release.set()


def test_unterminated_bag_is_repaired():
    with _Tmp() as d:
        b = rosbag_mcap.BagWriter(d, "rosbag_crash_x")
        for i in range(50):
            b.record("/vehicle_state", rosbag_mcap.F64MA, rosshim.Float64MultiArray([float(i)]),
                     10 ** 18 + i * 20000000, None)
        # a crash: the writer drains, nothing terminates the file
        b._q.put(rosbag_mcap._STOP)
        b._thread.join(5.0)
        b._fh.close()
        with io.open(b.path, "ab") as fh:
            fh.write(b"\x05\xff\x00")                       # half a record
        assert not rosbag_mcap.is_terminated(b.path)
        fixed = rosbag_mcap.repair_tree(d)
        assert fixed == [(b.path, 50)]
        assert rosbag_mcap.is_terminated(b.path)
        assert len(rosbag_mcap.read_messages(b.path)) == 50
        meta = io.open(os.path.join(b.dir, "metadata.yaml"), encoding="utf-8").read()
        assert "message_count: 50" in meta
        assert rosbag_mcap.repair_tree(d) == []            # idempotent
        assert app.repair_bags(d, out=lambda s: None) == []
        try:
            from mcap_ros2.reader import read_ros2_messages
        except Exception:
            return
        assert sum(1 for _ in read_ros2_messages(b.path)) == 50


def test_anchored_clock_is_monotonic_wall_time():
    c = rosshim.anchored_clock()
    a = c()
    assert abs(a - time.time_ns()) < 50000000
    vals = [c() for _ in range(1000)]
    assert vals == sorted(vals)


def test_bag_window_and_preload():
    """F2: the bag starts GAP_BRIDGE + GAP_EMS after the bridge and closes when
    the run stops (before the SAFE hold); P3: the modules load before t0."""
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d)
        assert sess._mains is not None and "simple" in sess._mains
        assert sess.launched[0][0] < 0.1                     # bridge at once
        assert abs(sess.bag_started_t - 0.5) < 0.1           # gaps 0.3 + 0.2
        assert abs(sess.bag_stopped_t - sess.stream.stop_t) < 0.1
        bag, mc, msgs = _bag_topics(res)
        ems = [rosbag_mcap.decode_float64_multiarray(m[3]) for m in msgs if m[0] == "/ems_command"]
        assert ems and all(e[3] != 4 for e in ems)          # no shutdown SAFE in the bag


def test_provisional_sidecar_is_written_before_the_nodes_stop():
    seen = {}

    def before(sess, fake):
        orig = sess._stop_graph

        def spy(fast=False):
            sc = json.load(io.open(os.path.join(sess.folder.path, "sidecar.json"),
                                   encoding="utf-8"))
            seen["results"] = sc.get("results")
            return orig(fast)
        sess._stop_graph = spy
    with _Tmp() as d:
        live_loopback_run(d, before_run=before)
    assert seen["results"] is not None and seen["results"]["stop_reason"] == "complete"


def test_live_latched_fault_stops_the_run():
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d, fault_at=1.2)
        assert res["stop_reason"].startswith("S-11"), res["stop_reason"]


def test_a_dead_node_stops_the_run():
    with _Tmp() as d:
        # fchev_run.sh's own trap: "20" for the double period_s kills the node.
        res, fake, sess = live_loopback_run(
            d, ems="sweep", cycle_text=None, duration_s=6.0,
            ems_params={"period_s": 20, "v_hold": 0.5})
        assert res["stop_reason"].startswith("Pi node stopped: sweep"), res["stop_reason"]
        assert "InvalidParameterTypeException" in res["stop_reason"]
        assert fake.state == 1


def test_live_sweep_holds_speed_and_sweeps_share():
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(
            d, ems="sweep", cycle_text=None, duration_s=4.0,
            ems_params={"waveform": "staircase", "period_s": 2.0, "v_hold": 0.5,
                        "settle_s": 0.3})
        assert res["end_reason"] == "complete"
        run = [P.packet_fields(p) for _, p in fake.packets]
        run = [f for f in run if f["mode_cmd"] != 4]
        assert run and all(abs(f["v_setpoint"] - 0.5) < 1e-6 for f in run)


def test_live_sdp_runs_and_charge_goal_stays_zero():
    try:
        import numpy  # noqa: F401
        import scipy.io  # noqa: F401
    except Exception as exc:
        skip("SDP node needs numpy and scipy: %r" % (exc,))
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d, ems="sdp")
        assert res["end_reason"] == "complete", res["end_reason"]
        assert all(P.packet_fields(p)["charge_goal"] == 0.0 for _, p in fake.packets)
        cfg = json.load(io.open(os.path.join(res["folder"], "sidecar.json"),
                                encoding="utf-8"))["config"]["live"]
        assert cfg["charge_goal_zeroed_frames"] > 0        # the regen arm asked for charge 1.0


def test_live_bag_reads_in_rosbag_analysis():
    _mcap_ros2()
    try:
        import numpy  # noqa: F401
    except Exception as exc:
        skip("numpy missing: %r" % (exc,))
    sys.path.insert(0, os.path.join(HERE, "rosbag_analysis"))
    import scout_bags
    import fchev_plot
    with _Tmp() as d:
        res, fake, sess = live_loopback_run(d)
        bag = res["live"]["rosbag"]
        r, b = scout_bags.scout(bag)
        assert r["n_vs"] > 50 and r["n_ec"] > 20 and abs(r["vs_hz"] - 50.0) < 5.0
        assert r["fault_flags_or"] == 0
        data = fchev_plot.read_bag(fchev_plot.find_mcap(bag))
        assert "/vehicle_state" in data and "/ems_command" in data


def test_cli_live_end_to_end_on_localhost():
    with _Tmp() as d:
        cyc = os.path.join(d, "c.csv")
        with open(cyc, "w") as fh:
            fh.write(LIVE_TEST_CYCLE)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        tport = s.getsockname()[1]
        s.close()
        fake = FakeTeensy(("127.0.0.1", tport)).start()
        try:
            rc = app.main(["live", "simple", "--cycle", cyc, "--teensy-ip", "127.0.0.1",
                           "--bind-ip", "127.0.0.1", "--telemetry-port", str(tport),
                           "--command-port", str(fake.addr[1]), "--com", "none",
                           "--runs-dir", d, "--gaps", "0.2,0.1,0.1",
                           "--cycle-param", "start_delay:=0.2", "--yes", "--force",
                           "--preflight-s", "0.3"])
        finally:
            fake.close()
        assert rc == 0
        assert [s_ for _, s_ in fake.states][:4] == [1, 2, 3, 1]
        runs = [x for x in os.listdir(d) if x.startswith("2") and os.path.isdir(os.path.join(d, x))]
        assert len(runs) == 1
        assert any(x.startswith("rosbag_simple_") for x in os.listdir(os.path.join(d, runs[0])))


def test_fixed_profile_session_is_unchanged():
    import inspect
    assert inspect.signature(app.do_run).parameters["session_cls"].default is app.RunSession


if __name__ == "__main__":
    names = [n for n in sorted(globals()) if n.startswith("test_")]
    failed = skipped = 0
    for n in names:
        try:
            globals()[n]()
            print("PASS", n)
        except BaseException as exc:
            if not (isinstance(exc, Skip) or type(exc).__name__ == "Skipped"):
                if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    raise
                failed += 1
                import traceback
                print("FAIL", n)
                traceback.print_exc()
                continue
            skipped += 1
            print("SKIP", n, exc)
    print("%d passed, %d skipped, %d failed" % (len(names) - failed - skipped, skipped, failed))
    sys.exit(1 if failed else 0)
