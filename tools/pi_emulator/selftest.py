"""Self-test of the laptop Pi emulator (WQ-076): `PiEmulator.exe self-test`.

Needs no board, no Ethernet adapter and no administrator rights: every
network check runs on 127.0.0.1 against the fake Teensy.  Prints one
PASS/FAIL line per check and returns 0 only when all pass.

  encoder   the HIL share-step stream (20 s, 1 ms host grid, look-ahead on and
            off) hashes to the digests captured from tools/hil_plant_sim.py
            (tools/test_wq068.py CAPTURED_STREAMS); every datagram is 22 or
            33 bytes with a good XOR.
  entry     a valid 33-byte frame precedes the first Run request.
  loopback  a 1.6 s profile against the fake Teensy: Idle -> Run -> Finish ->
            Idle, the Run log armed and closed, the run folder written.
  stop      the same with an operator stop at 0.8 s: SAFE frames (mode 4,
            v_sp 0, look-ahead slots 0) and the board back in Idle.
  timing    the measured send spacing (informational on a loaded host).
  nodes     WQ-077: the Pi node copies match tools/pi_ros_nodes/SOURCES.json.
  live      WQ-077: the Pi's bridge, simple EMS and drive-cycle nodes on a 2 s
            cycle: Idle -> Run -> Finish -> Idle, 22-byte frames only, the
            rosbag written with /vehicle_state, /ems_command, /drive_cycle;
            WQ-081: stalls.csv written, with the sender, the main loop, the
            bridge receive thread and the node timers tracked.
  clock     WQ-081: time.get_clock_info() of monotonic and perf_counter, and
            the nodes' monotonic() is perf_counter().
  plans     WQ-079: the bundled test_plans.json loads (fw39-bench, fw39-bench-wq073,
            fw39-ffoff); WQ-082: fw39-bench has no look-ahead latch conflict.
  plan      WQ-079: a two-step test plan (Idle rates with the Run log, the
            loopback profile) on one fake Teensy: both steps done, and
            plan.json's BLG names and '#' rate lines equal the sidecars'.
"""

import hashlib
import os
import shutil
import sys
import tempfile
import time

from . import profiles as P
from . import wire
from .fake_teensy import FakeTeensy
from .runner import Link, RunSession
from .usb import UsbConsole

import pi_command  # noqa: E402

# Captured with tools/hil_plant_sim.py (tools/test_wq068.py CAPTURED_STREAMS,
# re-pinned by WQ-070): (packets, sha256) of the first 20 s of the share-step
# commander, release_late() before tick(), t = ms / 1000.
SHARE_STEP_DIGESTS = {
    True: (1001, "9acca8f4a67d8bbf51e9f28f92afa220653c1277bfac79adce97e62318579bd2"),
    False: (1001, "b7cf49130358a2a54a57118934ccd9521f3d81b5de5a0f64d1929f685fdb8046"),
}


def stream_digest(stream, seconds=20.0, dt_ms=1):
    h, n, bad = hashlib.sha256(), 0, 0
    for ms in range(0, int(seconds * 1000) + 1, dt_ms):
        for pkt in stream.step(ms / 1000.0):
            h.update(pkt)
            n += 1
            if P.packet_fields(pkt) is None:
                bad += 1
    return n, h.hexdigest(), bad


class KeyAt(object):
    """A key source that presses "stop" once, `at_s` after the first poll."""

    def __init__(self, at_s=None, clock=time.perf_counter):
        self.at_s = at_s
        self.clock = clock
        self.t0 = None
        self.fired = False

    def poll(self):
        if self.at_s is None or self.fired:
            return None
        if self.t0 is None:
            self.t0 = self.clock()
        if self.clock() - self.t0 >= self.at_s:
            self.fired = True
            return "stop"
        return None


def loopback_profile(lookahead=True):
    return P.Profile("selftest:loopback", "self-test loopback", "policy", 1.6,
                     v_profile=[(0.0, 0.0), (0.3, 0.0), (0.8, 1.0), (1.0, 1.0), (1.1, 0.0)],
                     run_entry_s=0.3, run_exit_s=1.2, lookahead=lookahead)


def loopback_run(runs_dir, profile=None, stop_at=None, fault_at=None, mute_at=None,
                 v_batt=8.0, quiet=True, rate_every_s=0.0, telemetry=True,
                 keys=None, out_live=None, before_run=None, fake_kw=None, **stream_kw):
    """Run one profile against a fresh fake Teensy; (result, fake).

    `keys` replaces the stop-at key source; `out_live` the live-line writer;
    `before_run(sess, fake)` is called just before sess.run()."""
    link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0,
                command_port=0)
    fake = FakeTeensy(("127.0.0.1", link.bind[1]), v_batt=v_batt, telemetry=telemetry,
                      **(fake_kw or {}))
    link.teensy = ("127.0.0.1", fake.addr[1])
    fake.start()
    console = UsbConsole(fake.console, "FAKE")
    try:
        time.sleep(0.15)
        stream = P.CommandStream(profile or loopback_profile(), **stream_kw)
        lines = []
        sess = RunSession(stream, link, runs_dir, console=console,
                          keys=keys if keys is not None else KeyAt(stop_at),
                          out=(lambda s: None) if quiet else print,
                          out_live=out_live if out_live is not None else
                          ((lambda s: None) if quiet else None),
                          rate_every_s=rate_every_s, banner=console.banner,
                          expect_ip="127.0.0.1")
        if before_run is not None:
            before_run(sess, fake)
        if fault_at is not None or mute_at is not None:
            import threading

            def later():
                time.sleep(0.3 + (fault_at if fault_at is not None else mute_at))
                if fault_at is not None:
                    fake.inject_fault()
                else:
                    fake.telemetry_on = False
            th = threading.Thread(target=later)
            th.daemon = True
            th.start()
        res = sess.run()
        time.sleep(0.1)
        res["_lines"] = lines
        return res, fake
    finally:
        console.close()
        fake.close()
        link.close()


LIVE_TEST_CYCLE = "time_s,v_mps\n0.0,0.0\n0.5,0.8\n1.5,0.8\n2.0,0.0\n"


def live_loopback_run(runs_dir, ems="simple", cycle_text=LIVE_TEST_CYCLE,
                      gaps=(0.3, 0.2, 0.1), start_delay=0.3, ems_params=None,
                      duration_s=None, stop_at=None, fault_at=None, v_batt=8.0,
                      quiet=True, keys=None, share_override=False, record=True, tail_s=0.8,
                      fake_kw=None, before_run=None):
    """WQ-077: one live-EMS run (the Pi's nodes under rosshim) against a fresh
    fake Teensy, with short startup gaps; (result, fake, session)."""
    from . import live as L
    cyc = None
    if cycle_text is not None:
        cyc = os.path.join(runs_dir, "live_test_cycle.csv")
        with open(cyc, "w") as fh:
            fh.write(cycle_text)
    spec = L.LiveSpec(ems=ems, cycle=cyc, ems_params=ems_params,
                      cycle_params={"start_delay": float(start_delay)} if cyc else None,
                      duration_s=duration_s, gaps_s=gaps, record=record, tail_s=tail_s)
    link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0,
                command_port=0)
    fake = FakeTeensy(("127.0.0.1", link.bind[1]), v_batt=v_batt, **(fake_kw or {}))
    link.teensy = ("127.0.0.1", fake.addr[1])
    fake.start()
    console = UsbConsole(fake.console, "FAKE")
    try:
        time.sleep(0.15)
        bridge = L.BridgeLink()
        stream = L.LiveCommandStream(spec, bridge, share_override=share_override)
        sess = L.LiveRunSession(stream, link, runs_dir, console=console,
                                keys=keys if keys is not None else KeyAt(stop_at),
                                out=(lambda s: None) if quiet else print,
                                out_live=(lambda s: None) if quiet else None,
                                banner=console.banner, expect_ip="127.0.0.1")
        if before_run is not None:
            before_run(sess, fake)
        if fault_at is not None:
            import threading

            def later():
                time.sleep(0.3 + fault_at)
                fake.inject_fault()
            th = threading.Thread(target=later)
            th.daemon = True
            th.start()
        res = sess.run()
        time.sleep(0.1)
        return res, fake, sess
    finally:
        console.close()
        fake.close()
        link.close()


def loopback_plan_def(steps=None, plan_id="selftest-plan", rest_gap_s=0.2,
                      required_build=None):
    """WQ-079: a short plan for the loopback: an Idle-rates step (1 s, Run log
    armed) and the 1.6 s loopback profile ('#' every 0.5 s, Run log on)."""
    return {"id": plan_id, "title": "self-test loopback plan",
            "required_build": required_build or {"fw": 39, "use_drive_feedforward": 1,
                                                 "bench_test": 1},
            "rest_gap_s": rest_gap_s,
            "steps": steps or [
                {"id": "idle", "kind": "idle-rates", "purpose": "self-test: Idle rates",
                 "dwell_s": 1.0, "run_log": True},
                {"id": "loop", "kind": "profile", "purpose": "self-test: loopback profile",
                 "profile": "selftest:loopback", "run_log": True, "rate_every": 0.5}]}


def plan_args(runs_dir, **kw):
    from . import app as A
    a = A.build_parser().parse_args([])
    a.teensy_ip = "127.0.0.1"
    a.bind_ip = "127.0.0.1"
    a.runs_dir = runs_dir
    a.preflight_s = 0.5
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def loopback_plan(runs_dir, plan_def=None, fake_kw=None, choose=None, gap_keys=None,
                  session_keys=None, numbers=None, resume_dir=None, quiet=True, args_kw=None,
                  fake_hook=None):
    """WQ-079: run a plan (or resume one) against ONE fake Teensy, as on the
    bench; (record, plan folder, fake).  `fake_hook(fake)` runs after the fake
    starts (for example to build the choose / key sources around it)."""
    from . import plan as PL
    link = Link(teensy_ip="127.0.0.1", bind_ip="127.0.0.1", telemetry_port=0,
                command_port=0)
    fake = FakeTeensy(("127.0.0.1", link.bind[1]), **(fake_kw or {}))
    link.teensy = ("127.0.0.1", fake.addr[1])
    fake.start()
    console = UsbConsole(fake.console, "FAKE")
    noop = (lambda s: None)
    try:
        time.sleep(0.15)
        if fake_hook is not None:
            fake_hook(fake)
        profs = P.catalog()[0] + [loopback_profile()]
        args = plan_args(runs_dir, **(args_kw or {}))
        kw = dict(out=noop if quiet else print, out_live=noop if quiet else None,
                  choose=choose, gap_keys=gap_keys or KeyAt(None),
                  session_kw={"keys": session_keys or KeyAt(None),
                              "out_live": noop if quiet else (lambda s: None)})
        if resume_dir is not None:
            rec = PL.resume(resume_dir, args, link, console, profs=profs, **kw)
            d = resume_dir
        else:
            plan = PL.validate_plan(plan_def or loopback_plan_def(), profs)
            rec, d = PL.start_new(plan, args, link, console,
                                  numbers or [s.number for s in plan.steps], **kw)
        time.sleep(0.1)
        return rec, d, fake
    finally:
        console.close()
        fake.close()
        link.close()


def run_selftest(out=print):
    results = []

    def rec(name, ok, detail):
        results.append(ok)
        out("  %-9s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    out("Pi emulator self-test (Python %s, %s)" % (
        sys.version.split()[0], "executable" if getattr(sys, "frozen", False) else "script"))
    try:
        # WQ-081: the clock record.  Windows Python before 3.13 has
        # monotonic() = GetTickCount64() (15.625 ms); the Pi nodes see
        # perf_counter() instead (live.pi_time_module).
        from . import live as L
        mono = time.get_clock_info("monotonic")
        perf = time.get_clock_info("perf_counter")
        node_clock = L.pi_time_module().monotonic
        ok = node_clock is time.perf_counter and perf.resolution <= 1e-3
        rec("clock", ok, "monotonic %s %.7f s; perf_counter %s %.7f s; the nodes' "
            "monotonic() is perf_counter: %s" % (mono.implementation, mono.resolution,
                                                 perf.implementation, perf.resolution,
                                                 node_clock is time.perf_counter))
    except Exception as exc:
        rec("clock", False, "error: %r" % (exc,))
    try:
        share = P.find_profile("hil:share-step")
        for la in (True, False):
            n, dig, bad = stream_digest(P.CommandStream(share, lookahead=la))
            exp = SHARE_STEP_DIGESTS[la]
            rec("encoder", (n, dig) == exp and bad == 0,
                "share-step look-ahead %s: %d packets, sha256 %s..., %d invalid"
                % ("on" if la else "off", n, dig[:12], bad))
    except Exception as exc:
        rec("encoder", False, "error: %r" % (exc,))

    tmp = tempfile.mkdtemp(prefix="pi_emulator_selftest_")
    try:
        try:
            res, fake = loopback_run(tmp)
            ok = (res["end_reason"] == "complete" and fake.la_seen_at_run_entry == [True]
                  and res["valid_33_byte_before_run_request"] is True)
            rec("entry", ok, "33-byte frame before the Run request: %s; board saw look-ahead "
                "at Run entry: %s" % (res["valid_33_byte_before_run_request"],
                                      fake.la_seen_at_run_entry))
            states = [s for _, s in fake.states]
            ok = (states[:4] == [1, 2, 3, 1] and res["run_log"]["blg_name"] == "RL0007.BLG"
                  and res["run_log"]["closed"] is not None
                  and os.path.exists(os.path.join(res["folder"], "sidecar.json")))
            rec("loopback", ok, "board states %s, Run log %s, folder %s"
                % (states, res["run_log"]["blg_name"], os.path.basename(res["folder"])))
            pr = res["packet_rate"]
            rec("timing", True, "send grid %s: grid p99 %.3f ms, %d stall(s), max gap %.3f ms; "
                "mean %.3f ms, %d of %d outside 20 +/- 0.2 ms (informational)"
                % (pr["verdict"], pr["grid_p99_ms"], pr["stalls"], pr["max_ms"],
                   pr["mean_ms"], pr["outside_20pm0p2"], pr["spacings"]))
        except Exception as exc:
            rec("loopback", False, "error: %r" % (exc,))
        try:
            res, fake = loopback_run(tmp, stop_at=0.8)
            after = [P.packet_fields(d) for p, d in fake.packets]
            stop_ok = res["stop_reason"] is not None and "operator" in res["stop_reason"]
            tail = after[-5:]
            safe = all(f["mode_cmd"] == 4 and f["v_setpoint"] == 0.0
                       and (f["v1"] in (None, 0.0)) and (f["v2"] in (None, 0.0)) for f in tail)
            rec("stop", stop_ok and safe and fake.state == 1,
                "stop reason %r, last frames SAFE with v_sp 0: %s, board state %d"
                % (res["stop_reason"], safe, fake.state))
        except Exception as exc:
            rec("stop", False, "error: %r" % (exc,))
        try:
            # WQ-077: the Pi's bridge + simple EMS + drive-cycle nodes under
            # rosshim, a short cycle, the rosbag written and readable.
            from . import live as L
            from . import rosbag_mcap
            copies = L.verify_copies()
            rec("nodes", all(ok for _n, _s, ok in copies),
                "%d node files match SOURCES.json: %s" % (
                    sum(ok for _n, _s, ok in copies),
                    "yes" if all(ok for _n, _s, ok in copies) else
                    "NO (%s)" % ", ".join(n for n, _s, ok in copies if not ok)))
            res, fake, sess = live_loopback_run(tmp)
            states = [s for _, s in fake.states]
            bag = res["live"]["rosbag"]
            topics = set()
            if bag:
                mc = os.path.join(bag, os.path.basename(bag) + "_0.mcap")
                topics = set(m[0] for m in rosbag_mcap.read_messages(mc))
            lens = set(len(d) for _, d in fake.packets)
            # WQ-081: stalls.csv in the run folder, with the sender, the main
            # loop, the bridge receive thread and the node timers tracked.
            srcs = set(sess.stalls.summary()["sources"])
            stalls_ok = (os.path.exists(os.path.join(res["folder"], "stalls.csv"))
                         and {"sender", "main-rx", "bridge-rx"} <= srcs
                         and any("/timer" in s for s in srcs))
            ok = (res["end_reason"] == "complete" and states[:4] == [1, 2, 3, 1]
                  and not res["live"]["node_errors"] and lens == {22}
                  and {"/vehicle_state", "/ems_command", "/drive_cycle"} <= topics
                  and stalls_ok)
            rec("live", ok, "simple EMS: end %s, board states %s, packet lengths %s, bag topics %d, "
                "stalls.csv %s (%d sources)"
                % (res["end_reason"], states, sorted(lens), len(topics),
                   "written" if stalls_ok else "MISSING", len(srcs)))
        except Exception as exc:
            rec("live", False, "error: %r" % (exc,))
        try:
            from . import plan as PL
            plans = PL.load_plans()
            ids = [pl.id for pl in plans]
            by = dict((pl.id, pl) for pl in plans)
            ok = {"fw39-bench", "fw39-bench-wq073", "fw39-ffoff"} <= set(ids)
            # WQ-082: the latch-safe order has no latch conflict; the original
            # order (fw39-bench-wq073) has one per fw v38-law step after step 3.
            nb = len(PL.latch_conflicts(by["fw39-bench"])) if ok else -1
            nw = len(PL.latch_conflicts(by["fw39-bench-wq073"])) if ok else -1
            rec("plans", ok and nb == 0 and nw == 5,
                "bundled test_plans.json loads: %s; look-ahead latch conflicts: fw39-bench %d, "
                "fw39-bench-wq073 %d" % (", ".join(ids), nb, nw))
        except Exception as exc:
            rec("plans", False, "error: %r" % (exc,))
        try:
            # WQ-079: a two-step plan (Idle rates, loopback profile) on one fake.
            import json as _json
            prec, pdir, fake = loopback_plan(tmp)
            ok = prec is not None and prec["status"] == "complete"
            detail = []
            for s in (prec or {}).get("steps", []):
                side = os.path.join(pdir, s["run_folder"] or "-", "sidecar.json")
                try:
                    with open(side) as fh:
                        r = _json.load(fh)["results"]
                except (OSError, ValueError, KeyError, TypeError):
                    ok = False
                    detail.append("step %d: no sidecar" % s["number"])
                    continue
                same = (s["status"] == "done" and r["end_reason"] == "complete"
                        and s["blg_name"] == r["run_log"]["blg_name"]
                        and s["rate_lines"] == [ln for _p, ln in r["rate_lines"]]
                        and len(s["rate_lines"]) >= 2)
                ok = ok and same
                detail.append("step %d %s %s %s, %d '#' lines" % (
                    s["number"], s["id"], s["status"], s["blg_name"], len(s["rate_lines"])))
            rec("plan", ok, "; ".join(detail) or "no plan record")
        except Exception as exc:
            rec("plan", False, "error: %r" % (exc,))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(results)
    out("SELF-TEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1
