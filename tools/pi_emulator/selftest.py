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


def run_selftest(out=print):
    results = []

    def rec(name, ok, detail):
        results.append(ok)
        out("  %-9s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    out("Pi emulator self-test (Python %s, %s)" % (
        sys.version.split()[0], "executable" if getattr(sys, "frozen", False) else "script"))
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
            rec("timing", True, "mean %.3f ms, min %.3f, max %.3f, %d of %d outside 20 +/- 0.2 ms "
                "(informational)" % (pr["mean_ms"], pr["min_ms"], pr["max_ms"],
                                     pr["outside_20pm0p2"], pr["spacings"]))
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
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(results)
    out("SELF-TEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1
