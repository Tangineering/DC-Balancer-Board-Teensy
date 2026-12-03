"""Send-grid verdict of the emulator's 50 Hz command stream (WQ-082 Bench Plan
Validity).

The strict FF section 7.3.3 step 6 check (every send spacing 20 +/- 0.2 ms)
read FAIL on every bench step of the fw39-bench plans: it judged laptop
send-time jitter, which the Teensy cannot resolve either (its loop-pass
quantisation puts 19-22 % of the ARRIVAL spacings outside +/- 0.2 ms), and
thesis D-623 replaced the spacing bound by the phase criterion.  This module
judges the stream on the send grid instead.

The rule (defaults proposed from the fw39-bench data of 2026-12-01 and
2026-12-02; the owner confirms them, D-152):

  grid      PiCommander's deadline grid advances one 20 ms period per frame
            and re-anchors only after a send more than one period late.  The
            frames are cut into SEGMENTS at every gap over STALL_GAP_S; each
            segment's grid anchor is the median of (t_k - k * 20 ms) over the
            segment, which is the sender's own grid for a deadline-locked
            sender and is not moved by one late first frame.
  stall     a gap over STALL_GAP_S (30 ms) whose next frame continues the
            counter; it loses round(gap / 20 ms) - 1 slots.  A gap across a
            counter break is a designed drop (look-ahead fault hooks), not a
            stall.
  FAIL      any counter break, frame-index break or second frame length; or
            lost slots over LOST_MAX_FRACTION (0.1 %) of the slots (frames
            sent + lost slots); or a single gap over GAP_FAIL_S (250 ms, the
            S-26 frozen-field age at which the Pi bridge sends SAFE).
  WARN      otherwise, any stall; or the grid deviation p99 over GRID_P99_MAX_S
            (0.5 ms); or more than OFF_GRID_MAX_FRACTION (0.5 %) of the frames
            more than OFF_GRID_S (2 ms) off the grid; or a gap over GAP_WARN_S
            (100 ms).
  PASS      otherwise.
  N/A       a step with look-ahead fault hooks (drop / late / 22-byte
            fall-back): the faults break the counter, the length and the grid
            on purpose.  The numbers are still reported.

The spacing mean and percentiles and the +/- 0.2 ms count stay in the result
as report-only values.  The Teensy-side check (the D-623 phase error and the
ticks at the hold, from the Run log) is post-hoc: the pi-emulator-plan-analysis
skill scores it.

Stdlib only; Python 3.8 compatible; prints ASCII.
"""

import csv
import io
import json
import os
import sys

FRAME_S = 0.020
STALL_GAP_S = 0.030
LOST_MAX_FRACTION = 0.001
GRID_P99_MAX_S = 0.0005
OFF_GRID_S = 0.002
OFF_GRID_MAX_FRACTION = 0.005
GAP_WARN_S = 0.100
GAP_FAIL_S = 0.250
RATE_TOL_S = 0.0002              # FF 7.3.3 step 6, report-only since WQ-082
NA_FAULTS = "N/A (look-ahead faults change the spacing on purpose)"
RULE = ("WQ-082 send-grid rule: FAIL on a counter/length/frame break, lost slots > 0.1 %% or a "
        "gap > %g ms; WARN on any stall (gap > %g ms), grid p99 > %g ms, > %g %% of frames "
        "> %g ms off grid, or a gap > %g ms"
        % (GAP_FAIL_S * 1e3, STALL_GAP_S * 1e3, GRID_P99_MAX_S * 1e3,
           OFF_GRID_MAX_FRACTION * 100.0, OFF_GRID_S * 1e3, GAP_WARN_S * 1e3))
TEENSY_CHECK = ("post-hoc: the D-623 phase error and the ticks at the hold (33-byte steps) "
                "and the drive law (ff_bits) come from the Run log and are scored by the "
                "pi-emulator-plan-analysis skill, not by the emulator")


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def _pct(sorted_xs, q):
    return sorted_xs[min(len(sorted_xs) - 1, int(round(q * (len(sorted_xs) - 1))))]


def evaluate(times, continues, lengths, counter_breaks=0, frame_breaks=0, faults=None):
    """The send-grid summary of one run.

    times      send times in seconds, in send order (frames only);
    continues  per frame, True when its counter (and frame index, if any)
               follows the previous frame's (the first value is ignored);
    lengths    the set of frame lengths sent;
    faults     the stream's look-ahead fault hooks (truthy -> verdict N/A).
    """
    n = len(times)
    if n < 2:
        return {"packets": n, "verdict": "NO DATA", "rule": RULE}
    d = [b - a for a, b in zip(times, times[1:])]
    srt = sorted(d)
    outside = sum(1 for x in d if abs(x - FRAME_S) > RATE_TOL_S)
    # segments and stalls
    segs = [[0]]
    stalls = []
    designed = 0
    for i, g in enumerate(d):
        if g > STALL_GAP_S:
            segs.append([i + 1])
            if continues[i + 1]:
                stalls.append((i + 1, g))
            else:
                designed += 1
        else:
            segs[-1].append(i + 1)
    lost = sum(max(0, int(round(g / FRAME_S)) - 1) for _i, g in stalls)
    slots = n + lost
    dev = []
    for s in segs:
        t0 = times[s[0]]
        off = [times[j] - t0 - FRAME_S * k for k, j in enumerate(s)]
        a = _median(off)
        dev.extend(abs(o - a) for o in off)
    dev.sort()
    off_grid = sum(1 for x in dev if x > OFF_GRID_S)
    out = {
        "packets": n, "spacings": len(d),
        # report-only spacing statistics (FF 7.3.3 steps 4-6)
        "mean_ms": 1000.0 * sum(d) / len(d),
        "min_ms": 1000.0 * srt[0], "max_ms": 1000.0 * srt[-1],
        "p50_ms": 1000.0 * _pct(srt, 0.50), "p99_ms": 1000.0 * _pct(srt, 0.99),
        "p999_ms": 1000.0 * _pct(srt, 0.999),
        "outside_20pm0p2": outside, "outside_fraction": outside / float(len(d)),
        "lengths": sorted(lengths),
        "counter_breaks": counter_breaks, "frame_breaks": frame_breaks,
        # the send-grid rule
        "segments": len(segs),
        "stalls": len(stalls),
        "stall_max_ms": 1000.0 * max([g for _i, g in stalls] or [0.0]),
        "stall_gaps_ms": [round(1000.0 * g, 1) for _i, g in
                          sorted(stalls, key=lambda x: -x[1])[:10]],
        "designed_gaps": designed,
        "lost_slots": lost, "slots": slots, "lost_fraction": lost / float(slots),
        "grid_p50_ms": 1000.0 * _pct(dev, 0.50), "grid_p99_ms": 1000.0 * _pct(dev, 0.99),
        "grid_max_ms": 1000.0 * dev[-1],
        "off_grid_2ms": off_grid, "off_grid_fraction": off_grid / float(n),
        "rule": RULE,
    }
    fail, warn = [], []
    if counter_breaks:
        fail.append("%d counter break(s)" % counter_breaks)
    if frame_breaks:
        fail.append("%d frame-index break(s)" % frame_breaks)
    if len(lengths) > 1:
        fail.append("frame lengths %s" % sorted(lengths))
    if out["lost_fraction"] > LOST_MAX_FRACTION:
        fail.append("lost slots %.3f %% > %.1f %%" % (100.0 * out["lost_fraction"],
                                                       100.0 * LOST_MAX_FRACTION))
    if out["max_ms"] > 1000.0 * GAP_FAIL_S:
        fail.append("gap %.1f ms > %g ms" % (out["max_ms"], 1000.0 * GAP_FAIL_S))
    if stalls:
        warn.append("%d stall(s), max %.1f ms" % (len(stalls), out["stall_max_ms"]))
    if out["grid_p99_ms"] > 1000.0 * GRID_P99_MAX_S:
        warn.append("grid p99 %.3f ms > %g ms" % (out["grid_p99_ms"], 1000.0 * GRID_P99_MAX_S))
    if out["off_grid_fraction"] > OFF_GRID_MAX_FRACTION:
        warn.append("%.2f %% of frames > %g ms off grid" % (100.0 * out["off_grid_fraction"],
                                                            1000.0 * OFF_GRID_S))
    if GAP_FAIL_S * 1000.0 >= out["max_ms"] > 1000.0 * GAP_WARN_S:
        warn.append("gap %.1f ms > %g ms" % (out["max_ms"], 1000.0 * GAP_WARN_S))
    out["fail_reasons"] = fail
    out["warn_reasons"] = warn
    if faults:
        out["verdict"] = NA_FAULTS
    elif fail:
        out["verdict"] = "FAIL"
    elif warn:
        out["verdict"] = "WARN"
    else:
        out["verdict"] = "PASS"
    return out


def detail(s):
    """One ASCII line: the verdict with its numbers."""
    if not s or not s.get("spacings"):
        return (s or {}).get("verdict") or "NO DATA"
    why = "; ".join((s.get("fail_reasons") or []) + (s.get("warn_reasons") or []))
    return ("%s - %d frames, %d stall(s) (max %.1f ms), lost %d slots (%.3f %%), grid p99 "
            "%.3f ms, %d frames > 2 ms off grid (%.2f %%), max gap %.1f ms%s"
            % (s["verdict"], s["packets"], s["stalls"], s["stall_max_ms"], s["lost_slots"],
               100.0 * s["lost_fraction"], s["grid_p99_ms"], s["off_grid_2ms"],
               100.0 * s["off_grid_fraction"], s["max_ms"], (" [%s]" % why) if why else ""))


# ── offline: a run folder's commands.csv ─────────────────────────────────────
def _int(v):
    return None if v in ("", None) else int(v)


def from_commands_csv(path, faults=None):
    """The summary of a run folder's commands.csv (frames only: emergency SAFE
    datagrams and failed sends are not grid frames)."""
    times, cont, lengths = [], [], set()
    cb = fb = 0
    pc = pf = None
    with io.open(path, encoding="ascii", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("kind") != "frame":
                continue
            c, f = _int(r["counter"]), _int(r["frame"])
            ok = True
            if pc is not None and c != (pc + 1) & 0xFFFF:
                cb += 1
                ok = False
            if f is not None:
                if pf is not None and f != (pf + 1) & 0xFFFF:
                    fb += 1
                    ok = False
                pf = f
            pc = c
            times.append(float(r["perf_s"]))
            cont.append(ok)
            lengths.add(int(r["len"]))
    return evaluate(times, cont, lengths, cb, fb, faults)


def folder_faults(folder):
    """The look-ahead fault hooks a run folder's sidecar.json records (None
    when there are none or the sidecar cannot be read)."""
    try:
        with io.open(os.path.join(folder, "sidecar.json"), encoding="utf-8") as fh:
            return (json.load(fh).get("config") or {}).get("la_faults") or None
    except (OSError, ValueError, AttributeError):
        return None


def score_folder(folder):
    return from_commands_csv(os.path.join(folder, "commands.csv"), folder_faults(folder))


def main(argv=None):
    """python -m pi_emulator.grid FOLDER...: the verdict of each run folder
    (a plan folder is expanded to its step folders)."""
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("usage: python -m pi_emulator.grid RUN_OR_PLAN_FOLDER...")
        return 2
    rc = 0
    for arg in argv:
        if os.path.isfile(os.path.join(arg, "commands.csv")):
            folders = [arg]
        else:
            folders = sorted(os.path.join(arg, x) for x in os.listdir(arg)
                             if os.path.isfile(os.path.join(arg, x, "commands.csv")))
        for f in folders:
            try:
                print("%-40s %s" % (os.path.basename(f)[:40], detail(score_folder(f))))
            except (OSError, ValueError, KeyError) as exc:
                print("%-40s cannot score: %s" % (os.path.basename(f)[:40], exc))
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
