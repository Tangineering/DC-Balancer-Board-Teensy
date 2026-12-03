"""Tests of the laptop Pi emulator's bench test plans (WQ-079 Bench Test Plans).

Runs under pytest (both tools suites) AND as a plain script on a bare Python
3.8 without pytest:

    py -3.8 tools/test_pi_plan.py

The plan runs use the fake Teensy on 127.0.0.1 in real time (about 5-15 s
each); nothing touches the board, the Ethernet adapter or an SD card.
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pi_emulator import plan as PL, profiles as P, app as A  # noqa: E402
from pi_emulator.selftest import (loopback_plan, loopback_plan_def, loopback_profile,  # noqa: E402
                                  LIVE_TEST_CYCLE)


class Skip(Exception):
    pass


def _profs():
    return P.catalog()[0] + [loopback_profile()]


def _tmp():
    return tempfile.mkdtemp(prefix="pi_plan_test_")


def _sidecar(plan_dir, srec):
    with io.open(os.path.join(plan_dir, srec["run_folder"], "sidecar.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _on_disk(plan_dir):
    return PL.read_record(plan_dir)


class FaultInRun(object):
    """A session key source that latches a fault in the fake once, `delay_s`
    after the board first enters Run (never presses a key)."""

    def __init__(self, fake, delay_s=0.4):
        self.fake = fake
        self.delay_s = delay_s
        self.t_run = None
        self.fired = False

    def poll(self):
        if not self.fired and self.fake.state == 2:
            if self.t_run is None:
                self.t_run = time.perf_counter()
            elif time.perf_counter() - self.t_run >= self.delay_s:
                self.fired = True
                self.fake.inject_fault()
        return None


class Script(object):
    """Scripted answers to the plan prompts; `before` runs a side effect
    (the operator's reboot) before an answer is returned."""

    def __init__(self, answers, before=None):
        self.answers = list(answers)
        self.before = before or {}
        self.asked = []

    def __call__(self, prompt, valid):
        a = self.answers.pop(0)
        self.asked.append((prompt, a))
        assert a in valid, (prompt, a)
        if a in self.before:
            self.before[a]()
        return a


class PressOnce(object):
    def __init__(self):
        self.done = False

    def poll(self):
        if not self.done:
            self.done = True
            return "stop"
        return None


def _three_step_def(tmp):
    cyc = os.path.join(tmp, "plan_test_cycle.csv")
    with open(cyc, "w") as fh:
        fh.write(LIVE_TEST_CYCLE)
    d = loopback_plan_def()
    d["steps"].append({"id": "live", "kind": "live", "purpose": "test: live simple",
                       "ems": "simple", "cycle": cyc, "gaps_s": [0.3, 0.2, 0.1],
                       "cycle_params": {"start_delay": 0.3}, "tail_s": 0.8,
                       "record": True, "run_log": True})
    return d


# ── definitions ─────────────────────────────────────────────────────────────
def test_shipped_plans_load_with_their_steps():
    plans = PL.load_plans()
    by = dict((p.id, p) for p in plans)
    assert sorted(by) == ["fw39-bench", "fw39-bench-wq073", "fw39-ffoff"]
    b, w, f = by["fw39-bench"], by["fw39-bench-wq073"], by["fw39-ffoff"]
    assert len(b.steps) == 14 and len(w.steps) == 14 and len(f.steps) == 4
    # WQ-082: the latch-safe order runs every fw v38-law step before the
    # first 33-byte step; fw39-bench-wq073 keeps the WQ-079 order
    assert [s.id for s in b.steps] == [
        "idle-rates-nolog", "idle-rates-log", "vesc-warmup", "ripple-fb", "step-22",
        "live-simple-ftp75", "live-sweep", "live-sdp-ftp75",
        "exact-tick-log", "exact-tick-nolog", "ripple-ff", "ftp75-ff", "ftp75-drop10",
        "la-fallback"]
    assert [s.id for s in w.steps] == [
        "idle-rates-nolog", "idle-rates-log", "vesc-warmup", "exact-tick-log", "exact-tick-nolog",
        "ripple-ff", "ripple-fb", "ftp75-ff", "ftp75-drop10", "step-22", "la-fallback",
        "live-simple-ftp75", "live-sweep", "live-sdp-ftp75"]
    assert sorted(s.id for s in b.steps) == sorted(s.id for s in w.steps)
    for s in b.steps:                          # the same step definitions
        assert s.raw == w.step([x.id for x in w.steps].index(s.id) + 1).raw
    assert [s.id for s in f.steps] == ["vesc-warmup", "ripple-ffoff", "ftp75-ffoff", "step-22-ffoff"]
    assert b.required_build == {"fw": 39, "use_drive_feedforward": 1, "bench_test": 1}
    assert w.required_build == b.required_build
    assert f.required_build == {"fw": 1039, "use_drive_feedforward": 0}
    assert [s.kind for s in b.steps[:2]] == ["idle-rates"] * 2
    need = ["vesc-warmup", "ripple-fb", "step-22", "live-simple-ftp75", "live-sweep",
            "live-sdp-ftp75"]
    # review M3: the first Run of a boot is the unscored 22-byte VESC warm-up
    for p in (b, w):
        first_run = [s for s in p.steps if s.kind != "idle-rates"][0]
        assert first_run.id == "vesc-warmup" and first_run.number == 3
        assert not first_run.sets_latch and first_run.raw["run_log"] is False
        assert "unscored" in first_run.purpose and "VESC" in first_run.purpose
    assert [s.id for s in b.steps if s.needs_latch_clear] == need
    assert [s.id for s in b.steps if s.sets_latch] == [
        "exact-tick-log", "exact-tick-nolog", "ripple-ff", "ftp75-ff", "ftp75-drop10",
        "la-fallback"]
    first33 = min(s.number for s in b.steps if s.sets_latch)
    assert all(s.number < first33 for s in b.steps if s.needs_latch_clear)
    assert not any(s.needs_latch_clear for s in f.steps)
    bs = dict((s.id, s) for s in b.steps)
    assert bs["ftp75-drop10"].raw["drop_every"] == 10 and bs["ripple-fb"].raw["lookahead"] == "off"
    assert bs["exact-tick-nolog"].raw["run_log"] is False
    assert bs["idle-rates-nolog"].raw["run_log"] is False
    assert bs["live-sweep"].raw["duration_s"] == 120.0
    for p in plans:
        assert p.est_s() > sum(s.est_s for s in p.steps)      # plus the gaps
        for s in p.steps:
            assert s.purpose.strip() and s.est_s > 0


def test_plan_list_command_prints_both_plans_with_durations():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = A.main(["plan", "list"])
    text = buf.getvalue()
    assert rc == 0
    assert "fw39-bench" in text and "fw39-ffoff" in text and "fw39-bench-wq073" in text
    assert "14 of 14 steps, about" in text and "4 of 4 steps, about" in text
    # WQ-082: only the original order carries the latch note
    assert text.count("NOTE: on an image without WQ-073") == 1
    assert "step(s) 7, 10, 12, 13, 14 run after the 33-byte step 4" in text


def _bad(tmp, mutate):
    with io.open(PL.plans_path(), encoding="utf-8") as fh:
        data = json.load(fh)
    mutate(data)
    p = os.path.join(tmp, "plans.json")
    with io.open(p, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    try:
        PL.load_plans(p)
    except PL.PlanError as exc:
        return str(exc)
    raise AssertionError("malformed plan file loaded")


def test_malformed_plan_file_fails_at_load_naming_plan_and_step():
    tmp = _tmp()
    try:
        def unknown_profile(d):
            d["plans"][1]["steps"][3]["profile"] = "hil:no-such-leg"
        msg = _bad(tmp, unknown_profile)
        assert "plan 'fw39-bench-wq073' step 4 'exact-tick-log'" in msg
        assert "unknown profile" in msg

        def unknown_cycle(d):
            d["plans"][2]["steps"][2]["profile"] = "cycle:NoSuchCycle"
        msg = _bad(tmp, unknown_cycle)
        assert "plan 'fw39-ffoff' step 3 'ftp75-ffoff'" in msg

        def unknown_live_cycle(d):
            d["plans"][0]["steps"][5]["cycle"] = "NoSuchCycle"
        msg = _bad(tmp, unknown_live_cycle)
        assert "step 6 'live-simple-ftp75'" in msg and "unknown drive cycle" in msg

        def typo_key(d):
            d["plans"][0]["steps"][10]["rate_evry"] = 5
        msg = _bad(tmp, typo_key)
        assert "step 11 'ripple-ff'" in msg and "rate_evry" in msg

        def faults_without_lookahead(d):
            d["plans"][0]["steps"][12]["lookahead"] = "off"
        msg = _bad(tmp, faults_without_lookahead)
        assert "step 13 'ftp75-drop10'" in msg and "look-ahead" in msg

        def no_purpose(d):
            del d["plans"][0]["steps"][0]["purpose"]
        assert "step 1 'idle-rates-nolog'" in _bad(tmp, no_purpose)

        def bad_build(d):
            d["plans"][2]["required_build"]["usedriveff"] = 0
        assert "plan 'fw39-ffoff'" in _bad(tmp, bad_build)

        # WQ-082: needs_latch_clear is a boolean, and never on a 33-byte step
        def latch_not_bool(d):
            d["plans"][0]["steps"][3]["needs_latch_clear"] = "yes"
        msg = _bad(tmp, latch_not_bool)
        assert "step 4 'ripple-fb'" in msg and "needs_latch_clear" in msg

        def latch_on_33(d):
            d["plans"][0]["steps"][10]["needs_latch_clear"] = True
        msg = _bad(tmp, latch_on_33)
        assert "step 11 'ripple-ff'" in msg and "sets the latch itself" in msg

        def latch_on_idle(d):
            d["plans"][0]["steps"][0]["needs_latch_clear"] = True
        assert "unknown key(s) for a idle-rates step: needs_latch_clear" in _bad(tmp, latch_on_idle)

        def dup_id(d):
            d["plans"][0]["steps"][1]["id"] = "idle-rates-nolog"
        assert "used twice" in _bad(tmp, dup_id)
        # the command line refuses the same file with exit code 2
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = A.main(["plan", "list", "--plans-file", os.path.join(tmp, "plans.json")])
        assert rc == 2 and "used twice" in buf.getvalue()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_parse_steps():
    assert PL.parse_steps("1,3-5", 13) == [1, 3, 4, 5]
    assert PL.parse_steps(None, 3) == [1, 2, 3]
    for bad in ("0", "14", "a", "3-x"):
        try:
            PL.parse_steps(bad, 13)
        except PL.PlanError:
            continue
        raise AssertionError(bad)


# ── loopback plan ───────────────────────────────────────────────────────────
def test_loopback_plan_completes_and_records_match_the_sidecars():
    tmp = _tmp()
    try:
        rec, d, fake = loopback_plan(tmp, plan_def=_three_step_def(tmp))
        assert rec["status"] == "complete"
        disk = _on_disk(d)
        assert disk == json.loads(json.dumps(rec, default=str))
        assert os.path.basename(d).startswith("plan_selftest-plan_")
        folders = sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)))
        assert [f[:3] for f in folders] == ["01_", "02_", "03_"]
        assert folders[0].startswith("01_idle_") and folders[1].startswith("02_loop_")
        for s in disk["steps"]:
            r = _sidecar(d, s)["results"]
            assert s["status"] == "done" and r["end_reason"] == "complete"
            assert s["blg_name"] == r["run_log"]["blg_name"] is not None
            assert s["teensy_ms_at_open"] == r["run_log"]["teensy_ms_at_open"]
            assert s["rate_lines"] == [ln for _p, ln in r["rate_lines"]]
            assert len(s["attempts"]) == 1
        names = [s["blg_name"] for s in disk["steps"]]
        assert names == ["RL0007.BLG", "RL0008.BLG", "RL0009.BLG"]
        idle, loop, live = disk["steps"]
        # Idle rates: '#' at start and end, the Run log closed, never a Run request
        assert len(idle["rate_lines"]) == 2 and idle["blg_closed"] is not None
        side = _sidecar(d, idle)["results"]
        assert side["board_entered_run"] is False
        with io.open(os.path.join(d, idle["run_folder"], "commands.csv")) as fh:
            modes = set(line.split(",")[5] for line in list(fh)[1:])
        assert modes == {"4"}
        assert len(loop["rate_lines"]) >= 3
        assert live["rosbag"] and os.path.isdir(os.path.join(d, live["rosbag"]))
        assert live["rosbag"].startswith(live["run_folder"])
        assert fake.states[-1][1] == 1
        # the plan's index.csv lives in the plan folder (one row per step)
        with io.open(os.path.join(d, "index.csv")) as fh:
            assert len(list(fh)) == 4
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_stopped_step_retry_after_reboot_completes():
    tmp = _tmp()
    try:
        box = {}

        def hook(fake):
            box["keys"].fake = fake
            box["choose"].before = {"r": fake.reboot}
        box["keys"] = FaultInRun(None)
        box["choose"] = Script(["r"])
        rec, d, fake = loopback_plan(tmp, choose=box["choose"], session_keys=box["keys"],
                                     fake_hook=hook)
        disk = _on_disk(d)
        assert disk["status"] == "complete"
        loop = disk["steps"][1]
        assert loop["status"] == "done" and len(loop["attempts"]) == 2
        assert loop["attempts"][0]["end_reason"].startswith("stopped: S-11")
        assert loop["attempts"][1]["end_reason"] == "complete"
        assert loop["attempts"][0]["run_folder"] != loop["attempts"][1]["run_folder"]
        assert box["choose"].asked[0][0].startswith("[R] retry")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_stopped_step_skip_goes_on_and_gap_pause_continues():
    tmp = _tmp()
    try:
        box = {"keys": FaultInRun(None), "choose": Script(["c", "s"])}

        def hook(fake):
            box["keys"].fake = fake
            box["choose"].before = {"s": fake.reboot}
        d3 = loopback_plan_def()
        d3["steps"].append({"id": "idle2", "kind": "idle-rates", "purpose": "test: after skip",
                            "dwell_s": 1.0, "run_log": False})
        rec, d, fake = loopback_plan(tmp, plan_def=d3, choose=box["choose"],
                                     session_keys=box["keys"], gap_keys=PressOnce(),
                                     fake_hook=hook)
        disk = _on_disk(d)
        assert [s["status"] for s in disk["steps"]] == ["done", "skipped", "done"]
        assert disk["steps"][1]["end_reason"].startswith("stopped: S-11")
        assert disk["status"] == "complete"
        # the pause in the first rest gap, then the R/S/A prompt of step 2
        assert [a for _p, a in box["choose"].asked] == ["c", "s"]
        assert box["choose"].asked[0][0].startswith("[C] continue")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_abort_then_resume_starts_at_the_first_step_not_done():
    tmp = _tmp()
    try:
        box = {"keys": FaultInRun(None), "choose": Script(["a"])}

        def hook(fake):
            box["keys"].fake = fake
        rec, d, _fake = loopback_plan(tmp, plan_def=_three_step_def(tmp), choose=box["choose"],
                                      session_keys=box["keys"], fake_hook=hook)
        disk = _on_disk(d)
        assert disk["status"] == "aborted"
        assert [s["status"] for s in disk["steps"]] == ["done", "stopped", "pending"]
        assert PL.newest_incomplete(tmp)[0] == d
        assert PL.next_step(disk)["number"] == 2
        first_folder = disk["steps"][0]["run_folder"]
        # resume on a freshly booted board
        rec2, d2, _f2 = loopback_plan(tmp, resume_dir=d, fake_kw={"blg_index": 20})
        disk = _on_disk(d)
        assert d2 == d and disk["status"] == "complete"
        assert [s["status"] for s in disk["steps"]] == ["done", "done", "done"]
        assert disk["steps"][0]["run_folder"] == first_folder
        assert len(disk["steps"][0]["attempts"]) == 1
        assert len(disk["steps"][1]["attempts"]) == 2
        assert disk["steps"][1]["blg_name"] == "RL0020.BLG"
        assert len(disk["sessions"]) == 2
        assert PL.newest_incomplete(tmp)[0] is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_build_mismatch_refuses_before_the_first_frame():
    tmp = _tmp()
    try:
        rec, d, fake = loopback_plan(tmp, fake_kw={"fw": 1039, "use_drive_feedforward": 0})
        assert rec is None and d is None
        assert fake.packets == []
        assert not [x for x in os.listdir(tmp) if x.startswith("plan_")]
        # the FF-off plan accepts the same board
        plan_def = loopback_plan_def(plan_id="ffoff", required_build={
            "fw": 1039, "use_drive_feedforward": 0})
        plan_def["steps"] = plan_def["steps"][:1]
        rec, d, fake = loopback_plan(tmp, plan_def=plan_def,
                                     fake_kw={"fw": 1039, "use_drive_feedforward": 0})
        assert rec["status"] == "complete"
        assert "FW=1039" in rec["build_seen"] and "USE_DRIVE_FEEDFORWARD=0" in rec["build_seen"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ── plan-collect ────────────────────────────────────────────────────────────
def _blg(path, start_ms, fw=39, run=True):
    hdr = bytearray(64)
    hdr[0:4] = b"BLG1"
    hdr[4] = 10
    hdr[6] = 0x10 if run else 0x01
    struct.pack_into("<I", hdr, 8, start_ms)
    struct.pack_into("<H", hdr, 18, fw)
    with io.open(path, "wb") as fh:
        fh.write(bytes(hdr) + os.urandom(200))


def _snapshot(folder):
    out = {}
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        with io.open(p, "rb") as fh:
            out[f] = (hashlib.sha256(fh.read()).hexdigest(), os.path.getmtime(p))
    return out


def test_plan_collect_copies_matched_logs_and_leaves_the_card_unchanged():
    tmp = _tmp()
    try:
        plan = PL.validate_plan(_three_step_def(tmp), _profs())
        d = os.path.join(tmp, "runs", "plan_selftest-plan_20261201_120000")
        os.makedirs(d)
        rec = PL.new_record(plan, [1, 2, 3], "[BUILD] FW=39")
        specs = [("RL0007.BLG", 10000), (None, None), ("RL0009.BLG", 90000)]
        for s, (name, ms) in zip(rec["steps"], specs):
            folder = "%02d_%s_20261201_120000" % (s["number"], s["id"])
            os.makedirs(os.path.join(d, folder))
            side = {"run_label": folder, "config": {"profile": {"key": "k"}},
                    "results": {"run_log": {"blg_name": name, "teensy_ms_at_open": ms},
                                "rate_lines": []}}
            with io.open(os.path.join(d, folder, "sidecar.json"), "w", encoding="utf-8") as fh:
                json.dump(side, fh)
            s.update(status="done", end_reason="complete", run_folder=folder, blg_name=name,
                     teensy_ms_at_open=ms, packet_rate_verdict="PASS",
                     rate_lines=["rate: dt=1 a", "rate: dt=2 b"] if name else [])
        rec["steps"][2]["rosbag"] = os.path.join(rec["steps"][2]["run_folder"], "rosbag_simple_x")
        PL.write_record(d, rec)
        card = os.path.join(tmp, "card")
        os.makedirs(card)
        _blg(os.path.join(card, "RL0007.BLG"), 10500)      # step 1 (inside the window)
        _blg(os.path.join(card, "RL0009.BLG"), 200000)     # step 3 name, wrong millis
        _blg(os.path.join(card, "RL0010.BLG"), 5000)       # no step
        _blg(os.path.join(card, "ML0001.BLG"), 5000, run=False)
        before = _snapshot(card)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = A.main(["plan-collect", "--card", card, "--runs-dir", os.path.join(tmp, "runs")])
        assert rc == 0
        assert _snapshot(card) == before
        s1 = os.path.join(d, rec["steps"][0]["run_folder"], "RL0007.BLG")
        with io.open(s1, "rb") as a, io.open(os.path.join(card, "RL0007.BLG"), "rb") as b:
            assert a.read() == b.read()
        assert not os.path.exists(os.path.join(d, rec["steps"][2]["run_folder"], "RL0009.BLG"))
        with io.open(os.path.join(d, "summary.csv"), encoding="utf-8") as fh:
            import csv
            rows = list(csv.reader(fh))
        assert rows[0] == PL.SUMMARY_COLS
        assert [r[5] for r in rows[1:]] == ["RL0007.BLG", "no Run log", "RL0009.BLG not found on card"]
        assert rows[1][9] == "rate: dt=1 a" and rows[1][10] == "rate: dt=2 b"
        assert rows[3][7].endswith("rosbag_simple_x")
        with io.open(os.path.join(d, "summary.txt"), encoding="utf-8") as fh:
            txt = fh.read()
        assert "Card files that match no step: 3" in txt
        # WQ-082: the grid rule, its detail and the post-hoc Teensy-side check
        assert PL.SUMMARY_COLS[-2:] == ["packet_rate_detail", "teensy_check"]
        assert rows[1][11] == "PASS" and rows[1][12].startswith("post-hoc: the D-623 phase error")
        assert txt.count("  Teensy side: post-hoc: the D-623 phase error") == 3
        assert "Packet rate: WQ-082 send-grid rule" in txt
        for n in ("RL0009.BLG", "RL0010.BLG", "ML0001.BLG"):
            assert n in txt
        assert "RL0010.BLG" in buf.getvalue()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ── review fixes (d8bb749 review) ───────────────────────────────────────────
class _NoBoardLink(object):
    teensy = ("127.0.0.1", 9)
    bind = ("127.0.0.1", 0)
    sent = 0

    def recv_all(self):
        return []

    def send(self, pkt):
        self.sent += 1
        return True

    def close(self):
        pass


class _Console(object):
    connected = True

    class banner(object):
        build = None


def _runner(tmp, plan_def=None, console=None, link=None, choose=None, **args_kw):
    from pi_emulator.selftest import plan_args
    plan = PL.validate_plan(plan_def or loopback_plan_def(), _profs())
    d = os.path.join(tmp, "plan_x")
    os.makedirs(d)
    rec = PL.new_record(plan, [s.number for s in plan.steps], "test")
    return PL.PlanRunner(plan, plan_args(tmp, **args_kw), link or _NoBoardLink(), console, d, rec,
                         out=lambda s: None, out_live=lambda s: None,
                         choose=choose or Script(["a"]), rest_gap_s=0.0), plan


def test_m1_every_step_kind_is_refused_without_usb_and_force_does_not_bypass():
    tmp = _tmp()
    try:
        link = _NoBoardLink()
        r, plan = _runner(tmp, plan_def=_three_step_def(tmp), console=None, link=link, force=True)
        for st in plan.steps:
            assert r.run_step(st) == {"end_reason": "refused: USB console not connected"}, st.kind
        rec = r.run()
        assert rec["status"] == "aborted" and rec["steps"][0]["status"] == "refused"
        assert link.sent == 0
        # disconnected console: the same refusal
        c = _Console()
        c.connected = False
        tmp_b = os.path.join(tmp, "b")
        os.makedirs(tmp_b)
        r2, plan2 = _runner(tmp_b, console=c)
        assert r2.run_step(plan2.step(2))["end_reason"] == "refused: USB console not connected"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_m2_plan_force_overrides_only_the_build_check():
    tmp = _tmp()
    try:
        r, plan = _runner(tmp, force=True)
        for st in plan.steps:
            assert r.step_args(st).force is False
        assert r.args.force is True
        # a forced plan on the FF-off fake: runs, the record says FORCED, and
        # each step's session kept the Idle check (options.force False)
        runs = os.path.join(tmp, "runs")
        os.makedirs(runs)
        rec, d, fake = loopback_plan(
            runs, fake_kw={"fw": 1039, "use_drive_feedforward": 0}, args_kw={"force": True})
        assert rec["status"] == "complete"
        assert rec["build_seen"].startswith("FORCED (--force) past a mismatch")
        for s in rec["steps"]:
            side = _sidecar(d, s)
            assert side["options"]["force"] is False
            assert side["results"]["idle_reply"] is not None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_l1_no_run_log_or_missing_rate_lines_stop_the_step():
    tmp = _tmp()
    try:
        ch = Script(["s", "a"])
        rec, d, fake = loopback_plan(tmp, fake_kw={"sd_card": False}, choose=ch)
        idle = rec["steps"][0]
        assert idle["status"] == "skipped"
        assert idle["end_reason"].startswith("stopped: the Run log did not open (")
        assert "no card" in idle["end_reason"]
        assert rec["steps"][1]["status"] == "stopped" and rec["status"] == "aborted"
        tmp2 = os.path.join(tmp, "b")
        os.makedirs(tmp2)
        pdef = loopback_plan_def()
        pdef["steps"][0]["run_log"] = False
        pdef["steps"] = pdef["steps"][:1]
        rec, d, fake = loopback_plan(tmp2, plan_def=pdef, fake_kw={"rate_key": False},
                                     choose=Script(["a"]))
        assert rec["steps"][0]["status"] == "stopped"
        assert rec["steps"][0]["end_reason"] == "stopped: 0 of 2 '#' rate lines received"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_l2_an_internal_error_in_a_step_stops_it():
    tmp = _tmp()
    try:
        r, plan = _runner(tmp, console=_Console())
        orig = A.build_stream

        def boom(a, prof):
            raise RuntimeError("boom")
        A.build_stream = boom
        try:
            res = r.run_step(plan.step(2))
        finally:
            A.build_stream = orig
        assert res == {"end_reason": "stopped: internal error RuntimeError('boom')"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_l3_resume_of_an_unreadable_plan_folder_is_refused():
    tmp = _tmp()
    try:
        d = os.path.join(tmp, "plan_bad_20261201_000000")
        os.makedirs(d)
        with io.open(os.path.join(d, "plan.json"), "w") as fh:
            fh.write("{not json")
        msgs = []
        assert PL.resume(d, None, None, None, out=msgs.append) == "unreadable"
        assert "cannot be resumed" in msgs[0]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = A.main(["plan", "resume", d, "--com", "none"])
        assert rc == 2 and "cannot be resumed" in buf.getvalue()
        # a definition that no longer validates
        rec = PL.new_record(PL.validate_plan(loopback_plan_def(), _profs()), [1, 2], "x")
        rec["definition"]["steps"][1]["profile"] = "hil:no-such-leg"
        PL.write_record(d, rec)
        msgs = []
        assert PL.resume(d, None, None, None, out=msgs.append) == "unreadable"
        assert "unknown profile" in msgs[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_l4_write_record_retries_a_held_file():
    tmp = _tmp()
    try:
        calls = []
        orig = os.replace

        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("held")
            return orig(a, b)
        PL.os.replace = flaky
        try:
            PL.write_record(tmp, {"x": 1})
        finally:
            PL.os.replace = orig
        assert len(calls) == 3 and PL.read_record(tmp) == {"x": 1}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_l5_plan_menu_rejects_zero_and_negative_numbers():
    answers = ["0", "-1", "4", "b"]
    seen = []
    orig_ask, orig_start = A.ask, PL.start_new
    A.ask = lambda prompt, default="": answers.pop(0)
    PL.start_new = lambda *a, **k: seen.append("started")
    tmp = _tmp()
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            from pi_emulator.selftest import plan_args
            PL.plan_menu(plan_args(tmp), None, None)
        assert not answers and not seen
        assert buf.getvalue().count("Type a plan number from 1 to 3.") == 3
    finally:
        A.ask, PL.start_new = orig_ask, orig_start
        shutil.rmtree(tmp, ignore_errors=True)


def test_l6_live_ems_params_are_checked_and_doubles_coerced():
    tmp = _tmp()
    try:
        def live(ep):
            d = loopback_plan_def()
            d["steps"] = [{"id": "sw", "kind": "live", "purpose": "t", "ems": "sweep",
                           "duration_s": 10.0, "ems_params": ep}]
            return d
        pl = PL.validate_plan(live({"period_s": 20, "v_hold": 1, "i_min": 0.125,
                                    "waveform": "staircase"}), _profs())
        ep = pl.step(1).raw["ems_params"]
        assert isinstance(ep["period_s"], float) and isinstance(ep["v_hold"], float)
        for bad, word in (({"period_s": 1.0}, "period_s"), ({"i_min": 0.6}, "i_min"),
                          ({"v_hold": 5.0}, "v_hold"), ({"perod_s": 20.0}, "perod_s")):
            try:
                PL.validate_plan(live(bad), _profs())
            except PL.PlanError as exc:
                assert "step 1 'sw'" in str(exc) and word in str(exc), exc
            else:
                raise AssertionError(bad)
        assert "cost_j_path" in PL.node_parameters("sdp")
        assert {"soc_low", "soc_high"} <= PL.node_parameters("simple")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ── WQ-082 Bench Plan Validity: the look-ahead latch ───────────────────────
def test_wq082_latch_conflicts_and_warning_lines():
    by = dict((p.id, p) for p in PL.load_plans())
    b, w, f = by["fw39-bench"], by["fw39-bench-wq073"], by["fw39-ffoff"]
    assert PL.latch_conflicts(b) == [] and PL.latch_conflicts(f) == []
    conf = PL.latch_conflicts(w)
    assert [(s.number, s.id, x.number) for s, x in conf] == [
        (7, "ripple-fb", 4), (10, "step-22", 4), (12, "live-simple-ftp75", 4),
        (13, "live-sweep", 4), (14, "live-sdp-ftp75", 4)]
    # a selection without the 33-byte steps has no conflict
    assert PL.latch_conflicts(w, [1, 2, 3, 7, 10]) == []
    assert [s.number for s, _x in PL.latch_conflicts(w, [6, 10])] == [10]
    # the image has the unlatch: no warning at all
    assert PL.latch_warning(w, None, True) == []
    for ans, word in ((False, "the image has no WQ-073 unlatch"),
                      (None, "WQ-073 is not confirmed")):
        lines = PL.latch_warning(w, None, ans)
        assert lines[0].startswith("WARNING: look-ahead latch (%s)" % word), lines
        assert "  step 7 ripple-fb" in lines and "  step 14 live-sdp-ftp75" in lines
        assert "  step 3 vesc-warmup" not in lines        # before the first 33-byte step
        assert lines[-1] == "Rule used: %s." % PL.UNLATCH_RULE
        assert "cannot tell them apart" in lines[-1] and "operator's answer" in lines[-1]
        assert all(ord(c) < 128 for ln in lines for c in ln)
    # the latch-safe order: no WARNING, only the power-cycle note
    lines = PL.latch_warning(b, None, None)
    assert not any(ln.startswith("WARNING") for ln in lines)
    assert lines[0].startswith("NOTE: steps 3, 4, 5, 6, 7, 8 need the look-ahead latch clear")
    assert PL.latch_warning(f, None, None) == []             # FF compiled out
    assert PL.latch_warning(b, [1, 2, 9], None) == []        # nothing needs it clear
    # a resume: the done 33-byte step 3 still set the latch; only pending steps are listed
    lines = PL.latch_warning(w, list(range(1, 15)), None, pending=[10, 11, 12])
    assert lines[0].endswith("run after the 33-byte step 4 exact-tick-log, so they would run "
                             "FFL-18 under the hold rule:"), lines[0]
    assert [ln for ln in lines if ln.startswith("  step ")] == ["  step 10 step-22",
                                                               "  step 12 live-simple-ftp75"]
    assert PL.latch_warning(w, list(range(1, 15)), None, pending=[11]) == []


def _latch_def():
    d = loopback_plan_def()
    d["steps"][0] = {"id": "loop22", "kind": "profile", "purpose": "test: 22-byte, latch clear",
                     "profile": "selftest:loopback", "lookahead": "off", "run_log": True,
                     "rate_every": 0.5, "needs_latch_clear": True}
    d["steps"].reverse()            # the 33-byte loopback first, then the 22-byte step
    return d


class _NoPrompt(object):
    def __call__(self, prompt, valid):
        raise AssertionError("unexpected prompt %r" % prompt)


def test_wq082_start_asks_and_the_operator_can_abort_before_a_folder():
    tmp = _tmp()
    try:
        sc = Script(["n", "a"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rec, d, _fake = loopback_plan(tmp, plan_def=_latch_def(), choose=sc, quiet=False)
        assert rec is None and d is None
        assert [p for p, _a in sc.asked] == [PL.UNLATCH_PROMPT, "[C] continue anyway  [A] abort: "]
        text = buf.getvalue()
        assert "WARNING: look-ahead latch (the image has no WQ-073 unlatch)" in text
        assert "  step 2 loop22" in text and "Rule used: " in text
        assert "NOT STARTED (look-ahead latch)" in text
        assert not any(x.startswith("plan_") for x in os.listdir(tmp))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_wq082_unlatch_yes_runs_without_a_warning_and_records_the_answer():
    tmp = _tmp()
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rec, d, fake = loopback_plan(tmp, plan_def=_latch_def(), choose=_NoPrompt(),
                                         quiet=False, args_kw={"unlatch": "yes"})
        assert rec["status"] == "complete", rec["status"]
        assert "WARNING: look-ahead latch" not in buf.getvalue()
        lc = _on_disk(d)["latch_check"]
        assert lc["answer"] == "yes" and lc["needs_latch_clear"] == [2]
        assert lc["conflicts"] == [[2, 1]] and lc["rule"] == PL.UNLATCH_RULE
        # the fake saw a 33-byte frame before step 1's Run
        assert fake.la_seen_at_run_entry[0] is True
        for s in _on_disk(d)["steps"]:
            v = s["packet_rate_verdict"]
            assert v in ("PASS", "WARN", "FAIL"), v            # a verdict of the grid rule
            assert s["packet_rate_detail"].startswith(v + " - "), s["packet_rate_detail"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_wq082_unattended_run_warns_without_asking():
    tmp = _tmp()
    try:
        plan = PL.validate_plan(_latch_def(), _profs())
        from pi_emulator.selftest import plan_args
        args = plan_args(tmp, yes=True)
        lines = []
        lc = PL.latch_check(plan, args, [1, 2], out=lines.append, choose=_NoPrompt())
        assert lc["answer"] == "unknown" and lc["conflicts"] == [[2, 1]]
        assert lines[0].startswith("WARNING: look-ahead latch (WQ-073 is not confirmed)")
        args = plan_args(tmp, unlatch="no")
        lines = []
        lc = PL.latch_check(plan, args, [1, 2], out=lines.append, choose=Script(["c"]))
        assert lc["answer"] == "no" and lines[0].startswith("WARNING")
        # no step needs the latch clear: no question, no line
        lines = []
        lc = PL.latch_check(plan, plan_args(tmp), [1], out=lines.append, choose=_NoPrompt())
        assert lc["answer"] is None and lc["needs_latch_clear"] == [] and lines == []
        # the command line takes --unlatch
        a = A.build_parser().parse_args(["plan", "run", "fw39-bench", "--unlatch", "no"])
        assert a.unlatch == "no"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
