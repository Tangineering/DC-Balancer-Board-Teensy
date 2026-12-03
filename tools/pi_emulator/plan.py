"""Bench test plans of the laptop Pi emulator (WQ-079 Bench Test Plans).

A test plan is an ordered list of steps that the emulator runs one after
another, each through the single-run path (app.do_run() / app.start_live()),
so every step keeps the preflight, the Idle check, the SAFE stop path, the
S-11 / S-02 / V_batt stops, the share clamp and charge_goal 0.  Nothing new
reaches the wire: a step is a fixed profile, a live EMS run, or an Idle-rates
dwell (SAFE frames in Idle on the 50 Hz grid, never a Run request).

  data/test_plans.json   the plan definitions (validated at load)
  runs/plan_<id>_<stamp>/
      plan.json          the plan's record, written atomically after each step
      NN_<step id>_<stamp>/  one run folder per step (a retry adds another)
      summary.txt / summary.csv   written by plan-collect

Step kinds and their keys (STEP_KEYS):
  profile      profile (a `list` key), lookahead on|off|null (null = the
               profile's default), share, drop_every, late_every, late_ms,
               run_log, rate_every
  live         ems (simple|sweep|sdp|none), cycle (a drive-cycle name, a CSV
               path, or null), ems_params, cycle_params, bridge_params,
               duration_s (needed without a cycle), gaps_s, tail_s, record,
               run_log, rate_every
  idle-rates   dwell_s, run_log: in Idle, optionally arm the Run log ('L'),
               send '#', dwell, send '#', close the Run log.
  profile and live steps may carry needs_latch_clear (WQ-082): the step is
               meant for the fw v38 law, so the board's look-ahead latch must
               be clear at its Run entry.  Without WQ-073 Look-Ahead Fallback
               Unlatch on the image the latch set by a 33-byte step survives
               Idle until a reboot; a plan that puts such a step after a
               33-byte step prints a warning (latch_conflicts()).

Stdlib only; Python 3.8 compatible; prints ASCII.
"""

import argparse
import csv
import io
import json
import os
import shutil
import sys
import time

from . import __version__
from . import profiles as P
from . import correlate as C
from . import preflight as PF
from . import grid
from .runner import RunSession

STATUSES = ("pending", "done", "stopped", "refused", "skipped")
KINDS = ("profile", "live", "idle-rates")
COMMON_KEYS = {"id", "kind", "purpose", "run_log"}
STEP_KEYS = {
    "profile": COMMON_KEYS | {"profile", "lookahead", "share", "drop_every", "late_every",
                              "late_ms", "rate_every", "needs_latch_clear"},
    "live": COMMON_KEYS | {"ems", "cycle", "ems_params", "cycle_params", "bridge_params",
                           "duration_s", "gaps_s", "tail_s", "record", "rate_every",
                           "needs_latch_clear"},
    "idle-rates": COMMON_KEYS | {"dwell_s"},
}
PLAN_KEYS = {"id", "title", "required_build", "rest_gap_s", "steps"}
BUILD_KEYS = ("fw", "bench_test", "hil_sim", "use_ethernet", "use_drive_feedforward",
              "fc_charge_allowed")
STEP_OVERHEAD_S = 2.0        # pre-run check, Idle check and Run-log arm, per step
IDLE_TAIL_S = 1.0            # after the end '#', before the Idle step ends
IDLE_WAIT_S = 10.0           # between steps: wait this long for the Idle reply
SAFE_ID = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")
# WQ-082: how the emulator tells whether the image has the WQ-073 unlatch.
UNLATCH_RULE = ("FW_VERSION and the [BUILD] line read 39 with and without WQ-073 Look-Ahead "
                "Fallback Unlatch, so the emulator cannot tell them apart; the rule used is "
                "the operator's answer (the prompt, or `plan run --unlatch yes|no`)")
UNLATCH_PROMPT = ("Does the flashed image include WQ-073 Look-Ahead Fallback Unlatch (main since "
                  "round-20261201-2)? [Y] yes  [N] no  [U] not sure: ")


class PlanError(ValueError):
    pass


def plans_path():
    return os.path.join(P.resource_dir(), "data", "test_plans.json")


# ── definitions ─────────────────────────────────────────────────────────────
class Step(object):
    def __init__(self, number, raw, profile=None, cycle_path=None, est_s=0.0):
        self.number = number
        self.raw = raw
        self.id = raw["id"]
        self.kind = raw["kind"]
        self.purpose = raw["purpose"]
        self.profile = profile
        self.cycle_path = cycle_path
        self.est_s = est_s

    def get(self, key, default=None):
        v = self.raw.get(key, default)
        return default if v is None else v

    @property
    def sets_latch(self):
        """WQ-082: the step sends 33-byte look-ahead frames (sets the board's
        look-ahead latch)."""
        if self.kind != "profile":
            return False
        la = self.raw.get("lookahead")
        return self.profile.lookahead if la is None else la == "on"

    @property
    def needs_latch_clear(self):
        return bool(self.raw.get("needs_latch_clear", False))

    def describe(self):
        r = self.raw
        if self.kind == "profile":
            bits = [self.profile.key, "look-ahead %s" % (
                r.get("lookahead") or ("on" if self.profile.lookahead else "off"))]
            if r.get("share"):
                bits.append("share %s" % r["share"])
            if r.get("drop_every"):
                bits.append("drop_every %d" % r["drop_every"])
            if r.get("late_every"):
                bits.append("late_every %d" % r["late_every"])
        elif self.kind == "live":
            bits = ["live %s" % r["ems"],
                    "cycle %s" % (os.path.splitext(os.path.basename(self.cycle_path))[0]
                                  if self.cycle_path else "none")]
            if r.get("ems_params"):
                bits.append(",".join("%s=%s" % kv for kv in sorted(r["ems_params"].items())))
            bits.append("rosbag %s" % ("on" if r.get("record", True) else "OFF"))
            from . import live as L
            ok, why = L.available(r["ems"])
            if not ok:
                bits.append("[unavailable here: %s]" % why)
        else:
            bits = ["Idle %g s" % float(r["dwell_s"])]
        bits.append("Run log %s" % ("on" if r.get("run_log", True) else "off"))
        if r.get("rate_every"):
            bits.append("'#' every %g s" % float(r["rate_every"]))
        if r.get("needs_latch_clear"):
            bits.append("needs the look-ahead latch clear (fw v38 law)")
        return ", ".join(bits)


class Plan(object):
    def __init__(self, raw, steps):
        self.raw = raw
        self.id = raw["id"]
        self.title = raw["title"]
        self.required_build = dict(raw["required_build"])
        self.rest_gap_s = float(raw["rest_gap_s"])
        self.steps = steps

    def step(self, number):
        return self.steps[number - 1]

    def est_s(self, numbers=None):
        sel = [s for s in self.steps if numbers is None or s.number in numbers]
        return sum(s.est_s for s in sel) + self.rest_gap_s * max(0, len(sel) - 1)

    def build_text(self):
        return " ".join("%s=%s" % (k.upper(), v) for k, v in sorted(self.required_build.items()))


def _num(v, where, key, lo=None, allow_none=False, integer=False):
    if v is None and allow_none:
        return None
    ok = isinstance(v, (int, float)) and not isinstance(v, bool)
    if ok and integer:
        ok = isinstance(v, int)
    if not ok or (lo is not None and v < lo):
        raise PlanError("%s: %s must be %s%s (got %r)" % (
            where, key, "an integer" if integer else "a number",
            "" if lo is None else " >= %g" % lo, v))
    return v


def resolve_cycle(name):
    """A drive-cycle name (with or without .csv) or an existing CSV path ->
    path; None / "none" -> None.  Raises PlanError for an unknown name."""
    if name is None or str(name).lower() == "none":
        return None
    if os.path.isfile(name):
        return name
    from . import live as L
    cycles, refused = L.cycle_files()
    for f, p, _l, _k in cycles:
        if f == name or os.path.splitext(f)[0] == name:
            return p
    why = [w for f, w in refused if f == name or os.path.splitext(f)[0] == name]
    raise PlanError("unknown drive cycle %r%s (see `list`)"
                    % (name, (": " + why[0]) if why else ""))


def _step_args(raw, base=None):
    """The argparse view of a profile step (app.build_stream reads it)."""
    a = argparse.Namespace(**(vars(base) if base is not None else {}))
    a.lookahead = raw.get("lookahead")
    a.share = raw.get("share")
    a.share_override = False                 # a plan never overrides the share clamp
    a.drop_every = raw.get("drop_every")
    a.late_every = raw.get("late_every")
    a.late_ms = float(raw.get("late_ms") if raw.get("late_ms") is not None else 8.0)
    a.rate_every = float(raw.get("rate_every") or 0.0)
    a.no_run_log = not raw.get("run_log", True)
    return a


def node_parameters(ems):
    """The ROS parameter names the EMS node file declares (its
    declare_parameter() calls), or None when the file cannot be read."""
    import re
    from . import live as L
    if ems not in L.NODE_FILES:
        return set()
    try:
        with io.open(os.path.join(L.nodes_dir(), L.NODE_FILES[ems]), encoding="utf-8") as fh:
            src = fh.read()
    except OSError:
        return None
    return set(re.findall(r"declare_parameter\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']", src))


def validate_step(raw, number, plan_id, profs):
    where = "plan %r step %d" % (plan_id, number)
    if not isinstance(raw, dict):
        raise PlanError("%s: a step must be an object" % where)
    sid = raw.get("id")
    if not isinstance(sid, str) or not sid or not set(sid) <= SAFE_ID:
        raise PlanError("%s: id must be a non-empty name of letters, digits, '-', '_', '.' "
                        "(got %r)" % (where, sid))
    where = "plan %r step %d %r" % (plan_id, number, sid)
    kind = raw.get("kind")
    if kind not in KINDS:
        raise PlanError("%s: kind must be one of %s (got %r)" % (where, ", ".join(KINDS), kind))
    extra = set(raw) - STEP_KEYS[kind]
    if extra:
        raise PlanError("%s: unknown key(s) for a %s step: %s"
                        % (where, kind, ", ".join(sorted(extra))))
    if not isinstance(raw.get("purpose"), str) or not raw["purpose"].strip():
        raise PlanError("%s: purpose must name what the step is for" % where)
    if not isinstance(raw.get("run_log", True), bool):
        raise PlanError("%s: run_log must be true or false" % where)
    if "rate_every" in raw:
        _num(raw["rate_every"], where, "rate_every", lo=0.0, allow_none=True)
    if not isinstance(raw.get("needs_latch_clear", False), bool):
        raise PlanError("%s: needs_latch_clear must be true or false" % where)
    if kind == "profile":
        key = raw.get("profile")
        if not isinstance(key, str):
            raise PlanError("%s: profile is missing" % where)
        try:
            prof = P.find_profile(key, profs)
        except KeyError:
            raise PlanError("%s: unknown profile %r (see `list`)" % (where, key))
        if prof.key != key:
            raise PlanError("%s: write the full profile key %r, not %r" % (where, prof.key, key))
        if raw.get("lookahead") not in (None, "on", "off"):
            raise PlanError("%s: lookahead must be on, off or null" % where)
        for k in ("drop_every", "late_every"):
            if k in raw:
                _num(raw[k], where, k, lo=1, allow_none=True, integer=True)
        if "late_ms" in raw:
            _num(raw["late_ms"], where, "late_ms", lo=0.0, allow_none=True)
        from . import app as A
        try:
            A.build_stream(_step_args(raw), prof)    # the same checks as a single run
        except ValueError as exc:
            raise PlanError("%s: %s" % (where, exc))
        st = Step(number, raw, profile=prof, est_s=prof.duration_s + STEP_OVERHEAD_S)
        if st.needs_latch_clear and st.sets_latch:
            raise PlanError("%s: needs_latch_clear on a step that sends 33-byte look-ahead "
                            "frames (it sets the latch itself)" % where)
        return st
    if kind == "idle-rates":
        dwell = _num(raw.get("dwell_s"), where, "dwell_s", lo=1.0)
        return Step(number, raw, est_s=dwell + IDLE_TAIL_S + STEP_OVERHEAD_S)
    # live
    from . import live as L
    if raw.get("ems") not in L.EMS_CHOICES:
        raise PlanError("%s: ems must be one of %s (got %r)"
                        % (where, ", ".join(L.EMS_CHOICES), raw.get("ems")))
    for k in ("ems_params", "cycle_params", "bridge_params"):
        if raw.get(k) is not None and not isinstance(raw[k], dict):
            raise PlanError("%s: %s must be an object" % (where, k))
    if not isinstance(raw.get("record", True), bool):
        raise PlanError("%s: record must be true or false" % where)
    try:
        cycle = resolve_cycle(raw.get("cycle"))
    except PlanError as exc:
        raise PlanError("%s: %s" % (where, exc))
    dur = _num(raw.get("duration_s"), where, "duration_s", lo=1.0, allow_none=True)
    gaps = raw.get("gaps_s")
    if gaps is not None:
        if not (isinstance(gaps, list) and len(gaps) == 3):
            raise PlanError("%s: gaps_s must be three seconds [bridge->EMS, EMS->bag, "
                            "bag->cycle]" % where)
        for g in gaps:
            _num(g, where, "gaps_s", lo=0.0)
    tail = _num(raw.get("tail_s"), where, "tail_s", lo=0.0, allow_none=True)
    if cycle is None and dur is None:
        raise PlanError("%s: a live step without a drive cycle needs duration_s" % where)
    ep = raw.get("ems_params") or {}
    known = node_parameters(raw["ems"])
    if known is not None:
        bad = sorted(k for k in ep if k not in known)
        if bad:
            raise PlanError("%s: ems_params %s are not parameters of the %s EMS node (%s)"
                            % (where, ", ".join(bad), raw["ems"], ", ".join(sorted(known))))
    elif ep:
        print("WARNING: %s: the %s node file cannot be read; ems_params are not checked"
              % (where, raw["ems"]))
    # Review L6: the doubles the live menu asks for, with the menu's bounds.
    # A ROS double given as an integer stops the node at startup, so coerce.
    lim = {"period_s": (2.0, 300.0), "i_min": (0.05, 0.50), "v_hold": (0.0, L.LIVE_V_MAX)}
    for k, (lo, hi) in sorted(lim.items()):
        if k in ep:
            v = _num(ep[k], where, "ems_params." + k)
            if not lo <= v <= hi:
                raise PlanError("%s: ems_params.%s %g is outside %g..%g" % (where, k, v, lo, hi))
            ep[k] = float(v)
    if ep:
        raw["ems_params"] = ep
    if dur is None:
        pts = P.load_cycle_csv(cycle)
        g = gaps if gaps is not None else L.GAPS_S
        sd = float((raw.get("cycle_params") or {}).get("start_delay", L.DRIVE_CYCLE_START_DELAY_S))
        dur = sum(g) + sd + pts[-1][0] + (L.TAIL_S if tail is None else tail)
    return Step(number, raw, cycle_path=cycle, est_s=float(dur) + STEP_OVERHEAD_S)


def validate_plan(raw, profs, where="test_plans.json"):
    if not isinstance(raw, dict):
        raise PlanError("%s: a plan must be an object" % where)
    pid = raw.get("id")
    if not isinstance(pid, str) or not pid or not set(pid) <= SAFE_ID:
        raise PlanError("%s: plan id must be a name of letters, digits, '-', '_', '.' (got %r)"
                        % (where, pid))
    extra = set(raw) - PLAN_KEYS
    if extra:
        raise PlanError("plan %r: unknown key(s): %s" % (pid, ", ".join(sorted(extra))))
    if not isinstance(raw.get("title"), str) or not raw["title"].strip():
        raise PlanError("plan %r: title is missing" % pid)
    rb = raw.get("required_build")
    if not isinstance(rb, dict) or not rb:
        raise PlanError("plan %r: required_build must name at least one [BUILD] field" % pid)
    for k, v in rb.items():
        if k not in BUILD_KEYS:
            raise PlanError("plan %r: required_build key %r is not a [BUILD] field (%s)"
                            % (pid, k, ", ".join(BUILD_KEYS)))
        if not isinstance(v, int) or isinstance(v, bool):
            raise PlanError("plan %r: required_build %s must be an integer" % (pid, k))
    _num(raw.get("rest_gap_s"), "plan %r" % pid, "rest_gap_s", lo=0.0)
    steps = raw.get("steps")
    if not isinstance(steps, list) or not steps:
        raise PlanError("plan %r: steps must be a non-empty list" % pid)
    out, seen = [], set()
    for i, s in enumerate(steps, 1):
        st = validate_step(s, i, pid, profs)
        if st.id in seen:
            raise PlanError("plan %r step %d: id %r is used twice" % (pid, i, st.id))
        seen.add(st.id)
        out.append(st)
    return Plan(raw, out)


def load_plans(path=None, profs=None):
    """[Plan] from test_plans.json; PlanError (naming the plan and step) when
    the file is malformed."""
    path = path or plans_path()
    try:
        with io.open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise PlanError("%s: cannot read: %s" % (os.path.basename(path), exc))
    if not isinstance(data, dict) or data.get("format") != 1 or not isinstance(data.get("plans"), list):
        raise PlanError("%s: expected {\"format\": 1, \"plans\": [...]}" % os.path.basename(path))
    profs = profs if profs is not None else P.catalog()[0]
    plans, ids = [], set()
    for i, raw in enumerate(data["plans"], 1):
        pl = validate_plan(raw, profs, where="%s plan %d" % (os.path.basename(path), i))
        if pl.id in ids:
            raise PlanError("plan %r is defined twice" % pl.id)
        ids.add(pl.id)
        plans.append(pl)
    return plans


def find_plan(plans, pid):
    for p in plans:
        if p.id == pid:
            return p
    raise PlanError("no plan %r (see `plan list`)" % pid)


def parse_steps(text, n):
    """"1,3-5" -> [1, 3, 4, 5] (sorted, inside 1..n)."""
    if not text:
        return list(range(1, n + 1))
    out = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                rng = range(int(a), int(b) + 1)
            else:
                rng = [int(part)]
        except ValueError:
            raise PlanError("--steps %r: use numbers and ranges, e.g. 1,3-5" % text)
        for k in rng:
            if not 1 <= k <= n:
                raise PlanError("--steps %r: step %d is outside 1..%d" % (text, k, n))
            out.add(k)
    if not out:
        raise PlanError("--steps %r selects no step" % text)
    return sorted(out)


def fmt_dur(s):
    s = int(round(s))
    return "%d min %02d s" % (s // 60, s % 60) if s >= 60 else "%d s" % s


# ── the look-ahead latch (WQ-082) ───────────────────────────────────────────
def latch_conflicts(plan, numbers=None):
    """[(step, setter)]: each selected step that needs the look-ahead latch
    clear but runs after a selected 33-byte step (`setter`, the first one).
    Empty on a plan whose required build has the feedforward compiled out."""
    if plan.required_build.get("use_drive_feedforward", 1) == 0:
        return []
    sel = [s for s in plan.steps if numbers is None or s.number in numbers]
    setter, out = None, []
    for s in sel:
        if s.needs_latch_clear and setter is not None:
            out.append((s, setter))
        if setter is None and s.sets_latch:
            setter = s
    return out


def latch_steps(plan, numbers=None):
    if plan.required_build.get("use_drive_feedforward", 1) == 0:
        return []
    return [s for s in plan.steps
            if (numbers is None or s.number in numbers) and s.needs_latch_clear]


def latch_warning(plan, numbers, unlatch, pending=None):
    """The warning lines for `unlatch` (True: the operator says the image
    has WQ-073; False: it has not; None: not known).  Empty when nothing
    needs the latch clear or the image has the unlatch.  `pending` (a
    resume): report only these steps; a 33-byte step that is already done
    still counts as the step that set the latch."""
    keep = (lambda s: True) if pending is None else (lambda s: s.number in pending)
    need = [s for s in latch_steps(plan, numbers) if keep(s)]
    if unlatch is True or not need:
        return []
    known = "the image has no WQ-073 unlatch" if unlatch is False else "WQ-073 is not confirmed"
    lines = []
    conf = [(s, x) for s, x in latch_conflicts(plan, numbers) if keep(s)]
    if conf:
        lines.append("WARNING: look-ahead latch (%s): these steps are meant for the fw v38 law but "
                     "run after the 33-byte step %d %s, so they would run FFL-18 under the hold "
                     "rule:" % (known, conf[0][1].number, conf[0][1].id))
        for s, _setter in conf:
            lines.append("  step %d %s" % (s.number, s.id))
        lines.append("  Use a plan order that runs them before the first 33-byte step (fw39-bench), "
                     "or reboot the Teensy before them.")
    lines.append("NOTE: steps %s need the look-ahead latch clear. Unless the image has WQ-073, "
                 "power-cycle the Teensy before the plan if a 33-byte run has happened since "
                 "boot." % ", ".join("%d" % s.number for s in need))
    lines.append("Rule used: %s." % UNLATCH_RULE)
    return lines


def ask_unlatch(choose):
    k = choose(UNLATCH_PROMPT, "ynu")
    return True if k == "y" else False if k == "n" else None


def unlatch_word(v):
    return "yes" if v is True else "no" if v is False else "unknown"


def format_plan(plan, selected=None, out=print, marks=False):
    sel = selected if selected is not None else [s.number for s in plan.steps]
    out("%s  %s" % (plan.id, plan.title))
    out("    requires [BUILD] %s; rest gap %g s; %d of %d steps, about %s"
        % (plan.build_text(), plan.rest_gap_s, len(sel), len(plan.steps),
           fmt_dur(plan.est_s(sel))))
    for s in plan.steps:
        on = s.number in sel
        out("  %s%2d  %-18s %-10s %9s  %s" % ("[x] " if (marks and on) else "[ ] " if marks else "",
                                             s.number, s.id, s.kind, fmt_dur(s.est_s), s.purpose))
        out("  %s    %s" % ("    " if marks else "", s.describe()))
    conf = latch_conflicts(plan, sel)
    if conf:
        out("  NOTE: on an image without WQ-073 Look-Ahead Fallback Unlatch, step(s) %s run "
            "after the 33-byte step %d and run FFL-18 under the hold rule, not the fw v38 law."
            % (", ".join("%d" % s.number for s, _ in conf), conf[0][1].number))


# ── build check ─────────────────────────────────────────────────────────────
def check_build(console, required, expect_bench_test=1):
    """(ok, detail): the '?' reply's [BUILD] line against the plan's
    required build.  No USB or no [BUILD] line is a mismatch."""
    if console is None or not console.connected:
        return False, "no Teensy USB console: the [BUILD] line cannot be read"
    PF.firmware_check(console, expect_bench_test)       # sends '?'; records the [BUILD] line
    b = console.banner.build
    if b is None:
        return False, ("no [BUILD] line in the '?' reply (board not in Idle, or not the "
                       "current main bench build, WQ-078)")
    bad = ["%s=%s (plan needs %s)" % (k.upper(), b.get(k), v)
           for k, v in sorted(required.items()) if b.get(k) != v]
    seen = " ".join("%s=%s" % (k.upper(), b[k]) for k in BUILD_KEYS if k in b)
    if bad:
        return False, "[BUILD] %s: %s" % (seen, "; ".join(bad))
    return True, "[BUILD] %s" % seen


# ── the Idle-rates step ─────────────────────────────────────────────────────
def idle_profile(dwell_s):
    """SAFE frames (mode 4, v_sp 0) on the 50 Hz grid, as every profile sends
    before its Run entry; the Run entry is never reached."""
    end = float(dwell_s) + IDLE_TAIL_S
    never = 1.0e9
    return P.Profile("idle:rates", "Idle rates: %g s dwell, '#' at start and end" % dwell_s,
                     "policy", end, v_profile=[(0.0, 0.0), (end, 0.0)],
                     run_entry_s=never, run_exit_s=never, lookahead=False,
                     source="WQ-079 idle-rates step")


class IdleRatesSession(RunSession):
    """A RunSession that stays in Idle: '#' at the first pass and again at
    dwell_s; the Run log (if armed) is armed before and closed after by the
    RunSession itself.  rate_every_s must be 0 (the base '#' cadence needs Run)."""

    def __init__(self, stream, link, runs_dir, dwell_s=30.0, **kw):
        RunSession.__init__(self, stream, link, runs_dir, **kw)
        self.dwell_s = float(dwell_s)
        self.hash_sent_t = []

    def check_idle(self, timeout=1.5):
        ok = RunSession.check_idle(self, timeout)
        if ok and self.board_state is None:
            self.board_state = 1        # the '?' reply is State-1 only
        return ok

    def _tick(self, now, t):
        if self.console is None or self.stream.stopped:
            return
        if not self.hash_sent_t or (len(self.hash_sent_t) == 1 and t >= self.dwell_s):
            self.console.send("#")
            self.hash_sent_t.append(t)

    def _results(self):
        r = RunSession._results(self)
        r["idle_rates"] = {"dwell_s": self.dwell_s, "hash_sent_t_s": list(self.hash_sent_t)}
        return r


# ── the plan record ─────────────────────────────────────────────────────────
def new_record(plan, numbers, build_detail):
    return {
        "format": 1, "tool": "pi_emulator", "version": __version__,
        "plan_id": plan.id, "title": plan.title, "required_build": plan.required_build,
        "build_seen": build_detail, "rest_gap_s": plan.rest_gap_s,
        "created_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "created_time": time.time(),
        "steps_selected": list(numbers), "status": "pending", "sessions": [],
        "latch_check": None,
        "definition": plan.raw,
        "steps": [{"number": s.number, "id": s.id, "purpose": s.purpose, "kind": s.kind,
                   "status": "pending" if s.number in numbers else "skipped",
                   "end_reason": None if s.number in numbers else "not selected",
                   "run_folder": None, "blg_name": None, "teensy_ms_at_open": None,
                   "blg_closed": None, "rosbag": None, "packet_rate_verdict": None,
                   "packet_rate_detail": None,
                   "rate_lines": [], "board_state_final": None, "attempts": []}
                  for s in plan.steps],
    }


def write_record(plan_dir, rec):
    tmp = os.path.join(plan_dir, "plan.json.tmp")
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, indent=1, sort_keys=True, default=str))
    dest = os.path.join(plan_dir, "plan.json")
    for i in range(5):
        try:
            os.replace(tmp, dest)
            return
        except PermissionError:
            # Review L4: a virus scanner or an editor can hold plan.json briefly.
            if i == 4:
                raise
            time.sleep(0.05)


def read_record(plan_dir):
    with io.open(os.path.join(plan_dir, "plan.json"), encoding="utf-8") as fh:
        return json.load(fh)


def is_incomplete(rec):
    return any(s["status"] not in ("done", "skipped") for s in rec.get("steps", []))


def plan_dirs(runs_dir):
    """[(created_time, folder, record)] of the plan folders, oldest first."""
    out = []
    if not runs_dir or not os.path.isdir(runs_dir):
        return out
    for name in os.listdir(runs_dir):
        d = os.path.join(runs_dir, name)
        if name.startswith("plan_") and os.path.isfile(os.path.join(d, "plan.json")):
            try:
                rec = read_record(d)
            except (OSError, ValueError):
                continue
            out.append((rec.get("created_time") or os.path.getmtime(d), d, rec))
    out.sort(key=lambda x: (x[0], x[1]))
    return out


def newest_incomplete(runs_dir):
    cand = [(d, r) for _t, d, r in plan_dirs(runs_dir) if is_incomplete(r)]
    return cand[-1] if cand else (None, None)


def newest_plan(runs_dir):
    cand = plan_dirs(runs_dir)
    return cand[-1][1] if cand else None


def next_step(rec):
    for s in rec["steps"]:
        if s["status"] not in ("done", "skipped"):
            return s
    return None


# ── the runner ──────────────────────────────────────────────────────────────
def default_choose(prompt, valid):
    from .app import getkey
    for _ in range(50):
        k = (getkey(prompt) or "").lower()
        if k in valid:
            return k
    return valid[-1]                  # no usable answer (closed input): the last choice


class PlanRunner(object):
    """Runs a plan's pending steps in order (see the module docstring).

    choose(prompt, valid) -> one of `valid` (the R/S/A and C/A prompts);
    gap_keys has poll() -> "stop" or None (the pause key in the rest gap);
    session_kw is passed to every session (tests: keys, out_live)."""

    def __init__(self, plan, args, link, console, plan_dir, record, out=print,
                 out_live=None, choose=None, gap_keys=None, session_kw=None,
                 idle_wait_s=IDLE_WAIT_S, rest_gap_s=None):
        from .runner import ConsoleKeys, _console_live
        self.plan = plan
        self.args = args
        self.link = link
        self.console = console
        self.plan_dir = plan_dir
        self.record = record
        self.out = out
        self.out_live = out_live or _console_live
        self.choose = choose or default_choose
        self.gap_keys = gap_keys or ConsoleKeys()
        self.session_kw = session_kw or {}
        self.idle_wait_s = float(idle_wait_s)
        self.rest_gap_s = plan.rest_gap_s if rest_gap_s is None else float(rest_gap_s)

    def write(self):
        write_record(self.plan_dir, self.record)

    # -- between steps -------------------------------------------------------
    def wait_idle(self):
        """Send '?' until the State-1 'Idle keys:' reply (or idle_wait_s)."""
        con = self.console
        if con is None or not con.connected:
            return None
        end = time.perf_counter() + self.idle_wait_s
        while time.perf_counter() < end:
            con.drain()
            con.banner.idle_keys_line = None
            con.send("?")
            t1 = min(end, time.perf_counter() + 1.5)
            while time.perf_counter() < t1:
                if con.banner.idle_keys_line is not None:
                    return True
                time.sleep(0.02)
        self.out("WARNING: the board did not report Idle in %.0f s; the next step's Idle "
                 "check decides." % self.idle_wait_s)
        return False

    def rest_gap(self, nxt):
        """The countdown; True to go on, False to abort the plan."""
        end = time.perf_counter() + self.rest_gap_s
        while True:
            rem = end - time.perf_counter()
            if rem <= 0:
                break
            self.out_live(("Rest gap: step %d %s starts in %4.1f s (space bar or Esc pauses the "
                           "plan)" % (nxt.number, nxt.id, rem)).ljust(100))
            if self.gap_keys.poll() == "stop":
                self.out("")
                self.out("Plan paused before step %d %s." % (nxt.number, nxt.id))
                if self.choose("[C] continue  [A] abort plan: ", "ca") == "a":
                    return False
                end = time.perf_counter() + min(self.rest_gap_s, 3.0)
            time.sleep(0.1)
        self.out_live("Rest gap over.".ljust(100))
        self.out("")
        return True

    # -- one step ------------------------------------------------------------
    def step_args(self, step):
        a = _step_args(step.raw, self.args)
        # Review M2: a plan's --force overrides the [BUILD] check only.  Every
        # step (and every retry and resume) keeps the pre-run FAIL gate and
        # the Idle check (do_run: require_idle = not args.force).
        a.force = False
        a.runs_dir = self.plan_dir
        a.plan_step = "%s/%02d %s" % (self.plan.id, step.number, step.id)
        if step.kind == "idle-rates":
            a.rate_every = 0.0
            a.lookahead = "off"
        return a

    def run_step(self, step):
        from . import app as A
        a = self.step_args(step)
        kw = dict(self.session_kw)
        kw["folder_name"] = "%02d_%s_%s" % (step.number, step.id, time.strftime("%Y%m%d_%H%M%S"))
        banner = self.console.banner if self.console is not None else None
        self.out("")
        self.out("=== Plan %s step %d of %d: %s ===" % (self.plan.id, step.number,
                                                       len(self.plan.steps), step.id))
        self.out("Purpose: %s" % step.purpose)
        self.out("Setup:   %s" % step.describe())
        if self.console is None or not self.console.connected:
            # Review M1: no state lines, no Idle check, no Run log, no '#':
            # refuse every kind, so the R/S/A prompt allows a retry after the
            # USB cable is back.
            self.out("Step refused: the Teensy USB console is not connected.")
            return {"end_reason": "refused: USB console not connected"}
        try:
            if step.kind == "profile":
                stream = A.build_stream(a, step.profile)
                self.out(A.describe_stream(stream))
                return A.do_run(a, stream, self.link, self.console, out=self.out,
                                banner=banner, session_kw=kw)
            if step.kind == "idle-rates":
                kw["dwell_s"] = float(step.raw["dwell_s"])
                stream = P.CommandStream(idle_profile(kw["dwell_s"]), lookahead=False)
                return A.do_run(a, stream, self.link, self.console, out=self.out, banner=banner,
                                session_cls=IdleRatesSession, session_kw=kw)
            from . import live as L
            r = step.raw
            spec = L.LiveSpec(ems=r["ems"], cycle=step.cycle_path,
                              ems_params=r.get("ems_params"), cycle_params=r.get("cycle_params"),
                              bridge_params=r.get("bridge_params"),
                              duration_s=r.get("duration_s"),
                              gaps_s=tuple(r["gaps_s"]) if r.get("gaps_s") else L.GAPS_S,
                              tail_s=L.TAIL_S if r.get("tail_s") is None else r["tail_s"],
                              record=r.get("record", True))
            return A.start_live(a, spec, self.link, self.console, confirm=False, out=self.out,
                                session_kw=kw)
        except ValueError as exc:
            self.out("Step refused: %s" % exc)
            return {"end_reason": "refused: %s" % exc}
        except Exception as exc:          # review L2 (KeyboardInterrupt is not an Exception)
            self.out("Step stopped: internal error %r" % (exc,))
            return {"end_reason": "stopped: internal error %r" % (exc,)}

    def store(self, srec, res, step=None):
        er = res.get("end_reason") or "unknown"
        if er == "complete" and step is not None:
            # Review L1: a step is done only when it produced what it is for.
            rl0 = res.get("run_log") or {}
            n_rate = len(res.get("rate_lines") or [])
            if step.raw.get("run_log", True) and not rl0.get("blg_name"):
                er = "stopped: the Run log did not open (%s)" % (
                    "; ".join(rl0.get("notes") or []) or "no '[SD] logging' line")
            elif step.kind == "idle-rates" and n_rate < 2:
                er = "stopped: %d of 2 '#' rate lines received" % n_rate
        srec["end_reason"] = er
        srec["status"] = ("done" if er == "complete" else
                          "refused" if er.startswith("refused") else "stopped")
        folder = res.get("folder")
        srec["run_folder"] = os.path.relpath(folder, self.plan_dir) if folder else None
        rl = res.get("run_log") or {}
        srec["blg_name"] = rl.get("blg_name")
        srec["teensy_ms_at_open"] = rl.get("teensy_ms_at_open")
        srec["blg_closed"] = rl.get("closed")
        live = res.get("live") or {}
        srec["rosbag"] = (os.path.relpath(live["rosbag"], self.plan_dir)
                          if live.get("rosbag") else None)
        pr = res.get("packet_rate") or {}
        srec["packet_rate_verdict"] = pr.get("verdict")
        srec["packet_rate_detail"] = grid.detail(pr) if pr.get("spacings") else pr.get("verdict")
        srec["rate_lines"] = [ln for _p, ln in (res.get("rate_lines") or [])]
        srec["board_state_final"] = res.get("board_state_final")
        srec["attempts"].append({"run_folder": srec["run_folder"], "end_reason": er,
                                 "blg_name": srec["blg_name"],
                                 "ended_local": time.strftime("%Y-%m-%dT%H:%M:%S%z")})

    def explain(self, srec):
        self.out("")
        self.out("Step %d %s did not complete: %s" % (srec["number"], srec["id"], srec["end_reason"]))
        if srec["board_state_final"] == 99 or "S-11" in (srec["end_reason"] or ""):
            self.out("The board is in State 99 (latched fault). Before a retry: reboot the Teensy, "
                     "do the State-98 'G' bring-up, then 'Q' to Idle.")
        self.out("A retry runs the pre-run check again.")

    # -- the plan --------------------------------------------------------------
    def run(self):
        rec = self.record
        rec["status"] = "running"
        rec["sessions"].append({"started_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                "version": __version__})
        self.write()
        ran = False
        try:
            for srec in rec["steps"]:
                if srec["status"] in ("done", "skipped"):
                    continue
                step = self.plan.step(srec["number"])
                if ran:
                    self.wait_idle()
                    if not self.rest_gap(step):
                        rec["status"] = "aborted"
                        self.out("Plan aborted before step %d %s." % (step.number, step.id))
                        return rec
                ran = True
                while True:
                    res = self.run_step(step)
                    self.store(srec, res, step)
                    self.write()
                    if srec["status"] == "done":
                        break
                    self.explain(srec)
                    c = self.choose("[R] retry  [S] skip  [A] abort plan: ", "rsa")
                    if c == "r":
                        self.out("Retrying step %d %s." % (step.number, step.id))
                        self.wait_idle()
                        continue
                    if c == "s":
                        srec["status"] = "skipped"
                        self.write()
                        break
                    rec["status"] = "aborted"
                    self.out("Plan aborted at step %d %s. Resume it later with `plan resume`."
                             % (step.number, step.id))
                    return rec
            rec["status"] = "complete"
            self.out("")
            self.out("Plan %s complete: %s" % (self.plan.id, self.plan_dir))
            return rec
        except KeyboardInterrupt:
            rec["status"] = "interrupted"
            raise
        finally:
            rec["ended_local"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            self.write()


def start_new(plan, args, link, console, numbers, out=print, runs_dir=None, **runner_kw):
    """Build check, then a new plan folder and its run.  (record, folder), or
    (None, None) when the build check refuses (no folder is made)."""
    from .app import default_runs_dir
    ok, detail = check_build(console, plan.required_build, getattr(args, "expect_bench_test", 1))
    out("Build check: %s - %s" % ("PASS" if ok else "MISMATCH", detail))
    if not ok:
        if not getattr(args, "force", False):
            out("Plan %s NOT STARTED: the board's build is not the one the plan needs "
                "(%s). Use --force to override." % (plan.id, plan.build_text()))
            return None, None
        out("--force: the [BUILD] check is overridden; every step still keeps the pre-run "
            "check and the Idle check.")
        detail = "FORCED (--force) past a mismatch: " + detail
    latch = latch_check(plan, args, numbers, out, runner_kw.get("choose"))
    if latch is None:
        return None, None
    runs_dir = runs_dir or args.runs_dir or default_runs_dir()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    d = os.path.join(runs_dir, "plan_%s_%s" % (plan.id, stamp))
    n = 1
    while os.path.exists(d):
        n += 1
        d = os.path.join(runs_dir, "plan_%s_%s_%d" % (plan.id, stamp, n))
    os.makedirs(d)
    rec = new_record(plan, numbers, detail)
    rec["latch_check"] = latch
    write_record(d, rec)
    out("Plan folder: %s" % d)
    PlanRunner(plan, args, link, console, d, rec, out=out, **runner_kw).run()
    return rec, d


def latch_check(plan, args, numbers, out=print, choose=None):
    """WQ-082: ask (or read --unlatch) whether the image has the WQ-073
    unlatch when a selected step needs the latch clear; print the warning.
    The record's latch_check dict, or None when the operator aborts."""
    need = latch_steps(plan, numbers)
    rec = {"rule": UNLATCH_RULE, "answer": None,
           "needs_latch_clear": [s.number for s in need],
           "conflicts": [[s.number, setter.number] for s, setter in latch_conflicts(plan, numbers)]}
    if not need:
        return rec
    given = getattr(args, "unlatch", None)
    if given in ("yes", "no"):
        ans = given == "yes"
    elif getattr(args, "yes", False):
        ans = None                     # unattended: not known
    else:
        ans = ask_unlatch(choose or default_choose)
    rec["answer"] = unlatch_word(ans)
    for ln in latch_warning(plan, numbers, ans):
        out(ln)
    if rec["conflicts"] and ans is not True and not getattr(args, "yes", False):
        if (choose or default_choose)("[C] continue anyway  [A] abort: ", "ca") == "a":
            out("Plan %s NOT STARTED (look-ahead latch)." % plan.id)
            return None
    return rec


def plan_from_record(rec, profs=None):
    profs = profs if profs is not None else P.catalog()[0]
    return validate_plan(rec["definition"], profs, where="plan.json")


def resume(plan_dir, args, link, console, out=print, profs=None, **runner_kw):
    """Continue a plan from its first step that is not done or skipped.
    The record, or None when the build check refuses or nothing is left."""
    try:
        rec = read_record(plan_dir)
        plan = plan_from_record(rec, profs)
    except (PlanError, ValueError, OSError, KeyError, TypeError) as exc:
        # Review L3: a missing, damaged or out-of-date plan.json.
        out("Plan folder %s cannot be resumed: %s" % (plan_dir, exc))
        return "unreadable"
    nxt = next_step(rec)
    if nxt is None:
        out("Plan %s in %s has no step left to run." % (rec["plan_id"], plan_dir))
        return None
    ok, detail = check_build(console, plan.required_build, getattr(args, "expect_bench_test", 1))
    out("Build check: %s - %s" % ("PASS" if ok else "MISMATCH", detail))
    if not ok and not getattr(args, "force", False):
        out("Plan %s NOT RESUMED: build mismatch. Use --force to override." % plan.id)
        return None
    if not ok:
        out("--force: the [BUILD] check is overridden; every step still keeps the pre-run "
            "check and the Idle check.")
        rec.setdefault("build_forced", []).append(detail)
    lc = rec.get("latch_check") or {}
    ans = {"yes": True, "no": False}.get(lc.get("answer"))
    pending = [s["number"] for s in rec["steps"] if s["status"] not in ("done", "skipped")]
    kept = [s["number"] for s in rec["steps"] if s["status"] != "skipped"]
    for ln in latch_warning(plan, kept, ans, pending=pending):
        out(ln)
    out("Resuming plan %s at step %d %s (%s)." % (plan.id, nxt["number"], nxt["id"], plan_dir))
    PlanRunner(plan, args, link, console, plan_dir, rec, out=out, **runner_kw).run()
    return rec


# ── collect ─────────────────────────────────────────────────────────────────
SUMMARY_COLS = ["step", "id", "purpose", "status", "end_reason", "blg", "run_folder",
                "rosbag", "packet_rate_verdict", "first_rate_line", "last_rate_line",
                "packet_rate_detail", "teensy_check"]


def collect(card_dir, plan_dir, out=print):
    """Copy each step's matched RLnnnn.BLG from the card into its run folder
    (never moves or deletes a card file); write summary.txt / summary.csv.
    Returns (rows, unmatched card headers)."""
    rec = read_record(plan_dir)
    hdrs = C.card_headers(card_dir)
    runs = C.load_runs(plan_dir)
    key = lambda p: os.path.normcase(os.path.abspath(p))      # noqa: E731
    by_folder = dict((key(r["folder"]), r) for r in runs)
    used = set()
    rows = []
    for s in rec["steps"]:
        blg = "no Run log"
        folder = os.path.join(plan_dir, s["run_folder"]) if s.get("run_folder") else None
        r = by_folder.get(key(folder)) if folder else None
        if folder is None:
            blg = "no run folder"
        elif r is not None and r["blg_name"]:
            hits = [h for h in hdrs if h["bench_run"] and C.match(h, r)]
            if len(hits) == 1:
                h = hits[0]
                dest = os.path.join(folder, h["name"])
                shutil.copy2(h["path"], dest)
                used.add(key(h["path"]))
                blg = h["name"]
            elif hits:
                blg = "AMBIGUOUS on card (%d files)" % len(hits)
            else:
                blg = "%s not found on card" % r["blg_name"]
        rl = s.get("rate_lines") or []
        rows.append([s["number"], s["id"], s["purpose"], s["status"], s.get("end_reason") or "",
                     blg, s.get("run_folder") or "", s.get("rosbag") or "",
                     s.get("packet_rate_verdict") or "", rl[0] if rl else "",
                     rl[-1] if rl else "",
                     s.get("packet_rate_detail") or s.get("packet_rate_verdict") or "",
                     grid.TEENSY_CHECK])
    unmatched = []
    for h in hdrs:
        if key(h["path"]) in used:
            continue
        other = [r for r in runs if h["bench_run"] and C.match(h, r)]
        note = ("matches %s (an earlier attempt)" % os.path.basename(other[0]["folder"])
                if len(other) == 1 else "matches no step")
        unmatched.append((h, note))
    with io.open(os.path.join(plan_dir, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(SUMMARY_COLS)
        for row in rows:
            w.writerow(row)
    lines = ["Plan %s (%s)" % (rec["plan_id"], rec.get("title", "")),
             "Plan folder: %s" % plan_dir, "Card: %s" % card_dir,
             "Plan status: %s" % rec.get("status")]
    lc = rec.get("latch_check")
    if lc and lc.get("needs_latch_clear"):
        lines.append("Look-ahead latch: steps %s need it clear; WQ-073 on the image: %s "
                     "(operator's answer); conflicts (step, after 33-byte step): %s"
                     % (lc["needs_latch_clear"], lc.get("answer"), lc.get("conflicts") or "none"))
    lines.append("Packet rate: %s." % grid.RULE)
    lines.append("")
    for row in rows:
        lines.append("Step %2d %s [%s]" % (row[0], row[1], row[3]))
        lines.append("  purpose:     %s" % row[2])
        lines.append("  end reason:  %s" % (row[4] or "-"))
        lines.append("  Run log:     %s" % row[5])
        lines.append("  run folder:  %s" % (row[6] or "-"))
        lines.append("  rosbag:      %s" % (row[7] or "-"))
        lines.append("  packet rate: %s" % (row[11] or "-"))
        lines.append("  Teensy side: %s" % row[12])
        lines.append("  first '#':   %s" % (row[9] or "-"))
        lines.append("  last '#':    %s" % (row[10] or "-"))
    lines.append("")
    lines.append("Card files that match no step: %s" % ("none" if not unmatched else len(unmatched)))
    for h, note in unmatched:
        lines.append("  %-12s start_ms=%-10d fw=%-5d %s" % (h["name"], h["start_millis"],
                                                          h["fw_version"], note))
    text = "\n".join(lines) + "\n"
    with io.open(os.path.join(plan_dir, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    for ln in lines:
        out(ln)
    return rows, unmatched


# ── launcher and command line ───────────────────────────────────────────────
def _guarded(fn, out):
    """Ctrl+C between two steps (a step handles its own Ctrl+C as a stop):
    plan.json is already marked `interrupted`; say how to go on."""
    try:
        return fn()
    except KeyboardInterrupt:
        out("")
        out("Plan interrupted (Ctrl+C) between steps. Resume it with [T] then [N], or "
            "`plan resume`.")
        return None


def plan_menu(args, link, console):
    """The [T] test plans screen of the launcher."""
    from .app import ask, getkey, default_runs_dir
    out = print
    try:
        plans = load_plans()
    except PlanError as exc:
        out("Test plans cannot load: %s" % exc)
        return None
    runs_dir = args.runs_dir or default_runs_dir()
    while True:
        out("")
        out("Test plans:")
        for i, p in enumerate(plans, 1):
            out("  %d  %-12s %2d steps, about %-12s %s" % (i, p.id, len(p.steps),
                                                         fmt_dur(p.est_s()), p.title))
        d, rec = newest_incomplete(runs_dir)
        if d is not None:
            nx = next_step(rec)
            out("  [N] resume %s at step %d %s" % (os.path.basename(d), nx["number"], nx["id"]))
        sel = ask("Plan number (%s[B] back): " % ("[N] resume, " if d else "")).lower()
        if sel == "b" or sel == "":
            return None
        if sel == "n" and d is not None:
            if getkey("Press S to RESUME %s, any other key to go back: "
                      % os.path.basename(d)).lower() == "s":
                _guarded(lambda: resume(d, args, link, console, out=out), out)
                getkey("Press any key for the menu: ")
            continue
        try:
            k = int(sel)
        except ValueError:
            continue
        if not 1 <= k <= len(plans):          # review L5: 0 or negative is not a plan
            out("Type a plan number from 1 to %d." % len(plans))
            continue
        plan = plans[k - 1]
        chosen = set(s.number for s in plan.steps)
        while True:
            out("")
            format_plan(plan, sorted(chosen), out=out, marks=True)
            cmd = ask("Number toggles a step, F<n> starts at step n, S starts, B goes back: ").strip().lower()
            if cmd == "b":
                break
            if cmd == "s":
                if not chosen:
                    out("No step is selected.")
                    continue
                for n in sorted(chosen):
                    st = plan.step(n)
                    if st.kind == "live":
                        from . import live as L
                        ok, why = L.available(st.raw["ems"])
                        if not ok:
                            out("NOTE: step %d %s (live %s) is unavailable here: %s; it will be "
                                "refused when it comes up." % (n, st.id, st.raw["ems"], why))
                _guarded(lambda: start_new(plan, args, link, console, sorted(chosen), out=out), out)
                getkey("Press any key for the menu: ")
                break
            if cmd.startswith("f"):
                try:
                    first = int(cmd[1:])
                except ValueError:
                    continue
                if 1 <= first <= len(plan.steps):
                    chosen = set(n for n in chosen if n >= first) | {first}
                continue
            try:
                n = int(cmd)
            except ValueError:
                continue
            if 1 <= n <= len(plan.steps):
                chosen ^= {n}


def main_cli(args):
    from . import app as A
    out = print
    if args.cmd == "plan-collect":
        runs_dir = args.runs_dir or A.default_runs_dir()
        plan_dir = args.plan or newest_plan(runs_dir)
        if not plan_dir:
            out("No plan folder in %s." % runs_dir)
            return 2
        if not os.path.isdir(args.card):
            out("Card folder %s does not exist." % args.card)
            return 2
        A.repair_bags(plan_dir)
        collect(args.card, plan_dir, out=out)
        out("Wrote %s and %s." % (os.path.join(plan_dir, "summary.txt"),
                                  os.path.join(plan_dir, "summary.csv")))
        return 0
    pcmd = getattr(args, "plan_cmd", None) or "list"
    if pcmd in ("list", "run"):
        try:
            plans = load_plans(getattr(args, "plans_file", None))
        except PlanError as exc:
            out("Test plans cannot load: %s" % exc)
            return 2
    if pcmd == "list":
        for p in plans:
            out("")
            format_plan(p, out=out)
        return 0
    if pcmd == "run":
        try:
            plan = find_plan(plans, args.plan_id)
            numbers = parse_steps(args.steps, len(plan.steps))
        except PlanError as exc:
            out(str(exc))
            return 2
    else:
        runs_dir = args.runs_dir or A.default_runs_dir()
        plan_dir = args.plan_dir
        if plan_dir is None:
            plan_dir, _rec = newest_incomplete(runs_dir)
            if plan_dir is None:
                out("No plan in %s is waiting to be resumed." % runs_dir)
                return 0
        try:                                  # review L3: before the board is touched
            plan_from_record(read_record(plan_dir))
        except (PlanError, ValueError, OSError, KeyError, TypeError) as exc:
            out("Plan folder %s cannot be resumed: %s" % (plan_dir, exc))
            return 2
        A.repair_bags(plan_dir)
    A.install_console_handler()
    console = A.open_console(args)
    try:
        link = A.make_link(args)
    except OSError as exc:
        out("link FAIL: cannot bind %s:%d (%s)" % (args.bind_ip, args.telemetry_port, exc))
        if console:
            console.close()
        return 2
    try:
        v, _ = A.do_preflight(args, link, console)
        if v == "FAIL" and not args.force:
            out("Preflight FAILED: not starting (use --force to override).")
            return 1
        if pcmd == "run":
            out("")
            format_plan(plan, numbers, out=out)
            if not args.yes and A.getkey("Press S to START the plan, any other key to quit: ").lower() != "s":
                return 0
            got = _guarded(lambda: start_new(plan, args, link, console, numbers, out=out), out)
            rec = got[0] if got else None
        else:
            if not args.yes and A.getkey("Press S to RESUME %s, any other key to quit: "
                                         % os.path.basename(plan_dir)).lower() != "s":
                return 0
            rec = _guarded(lambda: resume(plan_dir, args, link, console, out=out), out)
            if rec == "unreadable":
                return 2
        if rec is None:
            return 1
        return 0 if rec["status"] == "complete" else 3
    finally:
        if console is not None:
            console.close()
        link.close()
