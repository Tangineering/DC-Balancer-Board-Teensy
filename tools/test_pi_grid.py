"""Tests of the laptop Pi emulator's send-grid verdict (WQ-082 Bench Plan
Validity, tools/pi_emulator/grid.py).

Runs under pytest (both tools suites) AND as a plain script on a bare Python
3.8 without pytest:

    py -3.8 tools/test_pi_grid.py

The bench-data tests read the fw39-bench plan folders' commands.csv files in
place (logs/ is not committed).  They look for the folders in logs/ of this
checkout and of every parent folder (a worktree under .claude/worktrees/ finds
the main checkout's logs), or in the folder named by PI_EMU_PLAN_LOGS.  When
the folders are absent the bench-data tests SKIP (with the reason); the
synthetic tests always run.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pi_emulator import grid as G  # noqa: E402
from pi_emulator.runner import PacketStats  # noqa: E402


class Skip(Exception):
    pass


def _skip(why):
    if "pytest" not in sys.modules:          # the plain-script runner
        raise Skip(why)
    import pytest
    pytest.skip(why)


PLAN_0112 = "plan_fw39-bench_20261201_203437"
PLAN_0212 = "plan_fw39-bench_20261202_134354"


def _logs_dir(plan):
    env = os.environ.get("PI_EMU_PLAN_LOGS")
    cands = [env] if env else []
    d = HERE
    for _ in range(8):
        cands.append(os.path.join(d, "logs"))
        d = os.path.dirname(d)
    for c in cands:
        if c and os.path.isdir(os.path.join(c, plan)):
            return os.path.join(c, plan)
    _skip("bench plan folder %s not found (logs/ is not committed; set PI_EMU_PLAN_LOGS)" % plan)


def _scores(plan):
    d = _logs_dir(plan)
    out = {}
    for name in sorted(os.listdir(d)):
        f = os.path.join(d, name)
        if os.path.isfile(os.path.join(f, "commands.csv")):
            out[name] = G.score_folder(f)
    return out


def _label(scores):
    """Folder name -> short label: the step number, plus a / b / ... for a
    step that has several attempts (in folder order)."""
    by_step = {}
    for name in sorted(scores):
        by_step.setdefault(name[:2], []).append(name)
    lab = {}
    for step, names in by_step.items():
        if len(names) == 1:
            lab[names[0]] = step
        else:
            for i, n in enumerate(names):
                lab[n] = step + "abcdefghij"[i]
    return dict((lab[n], s) for n, s in scores.items())


def _short(v):
    return "N/A" if v.startswith("N/A") else v


# ── the fw39-bench classifications ──────────────────────────────────────────
def test_fw39_bench_20261201_reproduces_the_item_classification():
    """WQ-082: PASS on 01-06, 09, 11a; WARN on 07, 11b, 12; FAIL on 13; the
    look-ahead fault steps 08 and 10 are N/A."""
    s = _label(_scores(PLAN_0112))
    got = dict((k, _short(v["verdict"])) for k, v in s.items())
    want = {"01": "PASS", "02": "PASS", "03": "PASS", "04": "PASS", "05": "PASS", "06": "PASS",
            "07": "WARN", "08": "N/A", "09": "PASS", "10": "N/A", "11a": "PASS",
            "11b": "WARN", "12": "WARN", "13": "FAIL"}
    assert got == want, got
    # the numbers behind the verdicts (PLAN_FINDINGS.md section 1.6)
    assert s["07"]["stalls"] == 1 and abs(s["07"]["stall_max_ms"] - 84.3) < 0.1
    assert s["11b"]["stalls"] == 7 and abs(s["11b"]["max_ms"] - 102.8) < 0.1
    assert s["11b"]["lost_fraction"] <= G.LOST_MAX_FRACTION
    assert s["12"]["stalls"] == 4 and s["12"]["lost_slots"] == 4
    assert s["12"]["lost_fraction"] <= G.LOST_MAX_FRACTION
    # review M1: only the sender's re-anchors lose slots (45 -> 40 on 13)
    assert s["13"]["stalls"] == 20 and s["13"]["lost_slots"] == 40
    assert s["13"]["reanchors"] < s["13"]["stalls"]
    assert abs(s["13"]["stall_max_ms"] - 219.8) < 0.1
    assert s["13"]["fail_reasons"] == ["lost slots 0.232 % > 0.1 %"], s["13"]["fail_reasons"]
    for k in ("01", "02", "03", "04", "05", "06", "09", "11a"):
        assert s[k]["grid_p99_ms"] < 0.2 and s[k]["stalls"] == 0, (k, s[k])
    for k in got:
        if got[k] != "N/A":
            # the old strict FF 7.3.3 step 6 check failed every one of them
            assert s[k]["outside_20pm0p2"] > 0 and s[k]["counter_breaks"] == 0, k
    # designed drops are not stalls: 1717 counter breaks, no stall
    assert s["08"]["counter_breaks"] == 1717 and s["08"]["stalls"] == 0
    assert s["08"]["designed_gaps"] > 0


def test_fw39_bench_20261202_classification_is_pinned():
    """The 2026-12-02 plan under the same rule (WQ-082 report table)."""
    s = _label(_scores(PLAN_0212))
    got = dict((k, _short(v["verdict"])) for k, v in s.items())
    want = {"01": "PASS", "02": "FAIL", "03": "PASS", "04": "PASS", "05": "PASS", "06": "PASS",
            "07": "FAIL", "08": "N/A", "09": "PASS", "10": "N/A",
            "11a": "PASS", "11b": "FAIL", "11c": "WARN", "11d": "FAIL", "11e": "WARN",
            "11f": "PASS", "11g": "PASS", "11h": "WARN", "11i": "WARN",
            "12": "WARN", "13": "WARN"}
    assert got == want, got
    # the 375 ms Idle stall before Run entry on 07 is over the hard gap cap
    assert abs(s["07"]["max_ms"] - 375.4) < 0.1
    assert any("gap 375.4 ms" in r for r in s["07"]["fail_reasons"])
    assert s["13"]["stalls"] == 1 and abs(s["13"]["max_ms"] - 93.9) < 0.1
    # review M1: 11i's three 30-40 ms gaps caught up on the old grid
    assert s["11i"]["stalls"] == 3 and s["11i"]["lost_slots"] == 0
    # review M2: one to three lost slots on a 9.6 s attempt WARN, more FAIL
    assert s["11c"]["lost_slots"] == 1 and s["11e"]["lost_slots"] == 3
    assert s["11d"]["lost_slots"] == 6 and s["11d"]["verdict"] == "FAIL"


# ── synthetic streams ───────────────────────────────────────────────────────
def _stream(n, start=100.0, jitter=None, gaps=None, breaks=(), length=33):
    """n frames on a 20 ms grid.  jitter: {index: seconds late};
    gaps: {index: extra seconds before frame index (a stall that re-anchors)};
    breaks: indices whose counter does not follow."""
    jitter = jitter or {}
    gaps = gaps or {}
    t, anchor, out = [], start, []
    for i in range(n):
        if i in gaps:
            anchor += gaps[i]
        t.append(anchor + 0.020 * i + jitter.get(i, 0.0))
    cont = [i not in breaks for i in range(n)]
    return t, cont, {length}


def _eval(n, faults=None, lengths=None, cb=None, **kw):
    t, cont, lens = _stream(n, **kw)
    return G.evaluate(t, cont, lengths or lens,
                      cb if cb is not None else sum(1 for c in cont[1:] if not c), 0, faults)


def test_a_clean_deadline_locked_stream_passes():
    s = _eval(3000)
    assert s["verdict"] == "PASS" and s["stalls"] == 0 and s["grid_p99_ms"] < 1e-6
    # late-then-early pairs (the deadline-locked sender): the spacing check
    # sees two outliers per pair, the grid sees one frame 0.15 ms late
    jit = dict((i, 0.00015) for i in range(50, 3000, 100))
    s = _eval(3000, jitter=jit)
    assert s["verdict"] == "PASS", s
    assert s["outside_20pm0p2"] == 0 and s["grid_max_ms"] > 0.14
    jit = dict((i, 0.0003) for i in range(50, 3000, 100))
    s = _eval(3000, jitter=jit)
    assert s["verdict"] == "PASS" and s["outside_20pm0p2"] == 60, s


def test_one_stall_warns_and_counts_its_lost_slots():
    s = _eval(17000, gaps={9000: 0.0643})        # an 84.3 ms gap
    assert s["verdict"] == "WARN" and s["stalls"] == 1 and s["lost_slots"] == 3, s
    assert s["segments"] == 2 and s["grid_p99_ms"] < 1e-6
    assert s["warn_reasons"] == ["1 stall(s), max 84.3 ms"], s["warn_reasons"]


def test_a_30_to_40_ms_gap_catches_up_and_loses_no_slot():
    """Review M1: PiCommander re-anchors only one whole period late; a frame
    15 ms late (a 35 ms gap) is followed by a catch-up frame 5 ms later."""
    t = [100.0 + 0.020 * i for i in range(2000)]
    t[1000] += 0.015
    s = G.evaluate(t, [True] * 2000, {22})
    d = [round(1000 * (b - a), 3) for a, b in zip(t[999:1002], t[1000:1003])]
    assert d == [35.0, 5.0, 20.0], d
    assert s["stalls"] == 1 and s["lost_slots"] == 0 and s["reanchors"] == 0, s
    assert s["segments"] == 1 and s["off_grid_2ms"] == 1
    assert s["verdict"] == "WARN" and s["warn_reasons"] == ["1 stall(s), max 35.0 ms"]
    # one whole period late: the sender re-anchors and one slot is lost
    t = [100.0 + 0.020 * i for i in range(2000)]
    for i in range(1000, 2000):
        t[i] += 0.020
    s = G.evaluate(t, [True] * 2000, {22})
    assert s["reanchors"] == 1 and s["lost_slots"] == 1 and s["segments"] == 2, s


def test_the_lost_slot_floor_keeps_a_short_run_at_warn():
    """Review M2: FAIL needs more than max(0.1 % of the slots, 3) lost slots."""
    s = _eval(480, gaps={240: 0.020})                     # 1 of 481
    assert s["lost_slots"] == 1 and s["verdict"] == "WARN", s
    assert "not over the 3-slot floor" in s["warn_reasons"][0]
    s = _eval(480, gaps={240: 0.060})                     # 3 of 483
    assert s["lost_slots"] == 3 and s["verdict"] == "WARN" and not s["fail_reasons"]
    s = _eval(480, gaps={240: 0.080})                     # 4 of 484
    assert s["lost_slots"] == 4 and s["verdict"] == "FAIL", s


def test_lost_slots_over_one_per_mille_fail():
    gaps = dict((1000 * k, 0.100) for k in range(1, 9))     # 8 x 120 ms = 40 slots of 9040
    s = _eval(9000, gaps=gaps)
    assert s["lost_slots"] == 40 and s["verdict"] == "FAIL", s
    gaps = dict((1000 * k, 0.100) for k in range(1, 3))     # 10 of 9010: 0.11 %
    s = _eval(9000, gaps=gaps)
    assert s["verdict"] == "FAIL"
    s = _eval(20000, gaps={5000: 0.100, 15000: 0.100})     # 10 of 20010: 0.05 %
    assert s["verdict"] == "WARN" and any("gap 120.0 ms > 100 ms" in r
                                          for r in s["warn_reasons"]), s


def test_a_gap_over_the_freeze_age_fails_even_in_a_long_run():
    s = _eval(50000, gaps={20000: 0.280})        # 300 ms: 14 slots of 50014
    assert s["lost_fraction"] < G.LOST_MAX_FRACTION
    assert s["verdict"] == "FAIL" and s["fail_reasons"] == ["gap 300.0 ms > 250 ms"], s


def test_continuity_breaks_fail_and_faults_are_na():
    s = _eval(2000, breaks=(700,))
    assert s["verdict"] == "FAIL" and s["counter_breaks"] == 1
    s = _eval(2000, lengths={22, 33})
    assert s["verdict"] == "FAIL" and "frame lengths [22, 33]" in s["fail_reasons"]
    s = G.evaluate(*_stream(2000), counter_breaks=0, frame_breaks=2)
    assert s["verdict"] == "FAIL"
    # designed drops: a 40 ms gap across a counter break is not a stall
    gaps = dict((i, 0.020) for i in range(10, 2000, 10))
    t, cont, lens = _stream(2000, gaps=gaps, breaks=tuple(range(10, 2000, 10)))
    s = G.evaluate(t, cont, lens, 199, 0, {"drop_every": 10})
    assert s["verdict"] == G.NA_FAULTS and s["stalls"] == 0 and s["designed_gaps"] == 199
    assert s["lost_slots"] == 0 and "grid_p99_ms" in s


def test_grid_drift_and_off_grid_frames_warn():
    # a sender whose period is 20.01 ms drifts 0.5 ms every 50 frames
    t = [100.0 + 0.02001 * i for i in range(3000)]
    s = G.evaluate(t, [True] * 3000, {22})
    assert s["verdict"] == "WARN" and any(r.startswith("grid p99") for r in s["warn_reasons"])
    jit = dict((i, 0.003) for i in range(0, 3000, 150))           # 20 of 3000 = 0.67 %
    s = _eval(3000, jitter=jit)
    assert s["off_grid_2ms"] == 20 and s["verdict"] == "WARN", s
    assert any("off grid" in r for r in s["warn_reasons"])


def test_the_median_anchor_is_not_moved_by_a_late_first_frame():
    s = _eval(500, jitter={0: 0.003})
    assert s["off_grid_2ms"] == 1 and s["grid_p50_ms"] < 1e-6 and s["verdict"] == "PASS", s


def test_packet_stats_summary_is_the_grid_rule():
    st = PacketStats()
    t, cont, _l = _stream(1200, gaps={600: 0.100})
    for i, p in enumerate(t):
        st.add(p, {"len": 22, "counter": (i + 1) & 0xFFFF, "frame": None})
    s = st.summary(None)
    assert s == G.evaluate(t, [True] * 1200, {22}, 0, 0, None)
    assert s["verdict"] == "FAIL" and s["lost_slots"] == 5           # 5 of 1205 = 0.41 %
    line = G.detail(s)
    assert line.startswith("FAIL - 1200 frames, 1 stall(s) (max 120.0 ms), lost 5 slots")
    assert all(ord(c) < 128 for c in line)
    assert G.evaluate([1.0], [True], {22})["verdict"] == "NO DATA"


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
