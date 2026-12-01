"""Fixed profiles of the laptop Pi emulator (WQ-076) and the command stream
built from them.

A profile is one of two kinds, the two ways tools/hil_plant_sim.py drives
PiCommander:

  policy    a speed table (v_profile) played as the HIL `hold-5050` strategy
            plays it: MODE_SAFE until the Run entry (3.0 s), MODE_HYBRID until
            the Run exit, MODE_SAFE after it; v_setpoint = the table at t;
            charge_goal 0.0; power_share_setpoint from a share profile.  The
            drive cycles of references/drive_cycles/ and the HIL hold-5050 legs
            are this kind.
  timeline  a HIL pi_timeline (t, fields) with held fields (share-step).

TODO(verify: Pi bridge) the mode sequence follows the HIL legs (SAFE frames
for 3.0 s, HYBRID at the Run entry, SAFE 1 s after the cycle ends).  The
deployed EMS nodes command HYBRID from their first update and the bridge sends
SAFE frames until then (D-546 held-command rule); the drive-cycle node starts
the cycle after start_delay 3.0 s.  Only the Run-entry instant differs.
TODO(verify: Pi bridge) the share, charge and mode fields change on any 20 ms
frame here; on the Pi they change at the EMS rate (control_hz 20) and are held
for 2 or 3 frames (D-546).  A fixed profile changes them rarely, so the
difference is at most 40 ms on a share step.
TODO(verify: Pi bridge) the timestamp field is the run time in ms
(PiCommander); the bridge sends time.monotonic() ms.  The Teensy reads it into
an unused local (signal table, Packet B offset 1).

Both kinds go through tools/pi_command.PiCommander unchanged, so the bytes
equal the HIL simulator's for the same profile (tools/test_pi_emulator.py pins
that).  The safety overlay (stop, S-02 freeze, S-26 SAFE) acts only through
the commander's held state, never through a second encoder.

Stdlib only; Python 3.8 compatible.
"""

import csv
import io
import json
import math
import os
import sys

from . import wire

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.dirname(_HERE)
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import pi_command  # noqa: E402  (tools/pi_command.py, the shared encoder)

# HIL conventions (tools/hil_plant_sim.py): Run entry EMS_RUN_ENTRY_S = 3.0 s;
# a drive-cycle CSV starts at FTP75S_START_S = 5.0 s; MODE_SAFE 1 s after the
# last point (FTP75S_RUN_EXIT_S = end + 1.0); 4 s more for Run -> Finish ->
# Idle (FTP75S_DURATION_S = exit + 4.0).
RUN_ENTRY_S = 3.0
CYCLE_START_S = 5.0
CYCLE_EXIT_AFTER_END_S = 1.0
FINISH_HOLD_S = 4.0

# A drive-cycle CSV is refused when it does not end at rest or peaks above the
# bench's speed: the HIL piecewise() HOLDS the last value past the end, so a
# file that ends at 5 (UDDS_trimmed_to_idle.csv, PROVENANCE.md: "does not end
# at rest despite the name") would hold 5 m/s until the Run exit.
V_SP_ZERO_THRESH = 0.07     # .ino V_SP_ZERO_THRESH: below it the firmware coasts at 0 A
CYCLE_PEAK_MAX_MPS = 4.0    # the bench cycles peak at 3.5 m/s (PROVENANCE.md)

# WQ-064 / FF section 6.6 step 29: "the step 2.0 to 1.2 m/s of
# drive_feedforward_study_params().step" (row 5: from 2.0, to 1.2, dwell 2.0 s,
# duration 6.0 s; thesis modeling/src/params/drive_feedforward_study_params.m
# L190-L193 at dd4f95e2).  The model starts at 2.0 m/s; the bench must first
# reach it, so the emulator ramps 0 -> 2.0 m/s over 2 s and settles 3 s before
# the dwell (an emulator choice, not a model value).
STEP_V_PROFILE = [
    (0.0, 0.0), (5.0, 0.0), (7.0, 2.0),            # ramp up (emulator choice)
    (10.0, 2.0),                                   # settle 3 s (emulator choice)
    (12.0, 2.0), (12.0, 1.2),                      # model dwell 2.0 s at 2.0, step to 1.2
    (16.0, 1.2),                                   # model run ends 4.0 s after the step
    (17.2, 0.0), (18.0, 0.0),                      # ramp down at 1 m/s^2 (emulator choice)
]
STEP_RUN_EXIT_S = 19.0


def resource_dir():
    """Where the bundled data lives: the PyInstaller extraction folder in the
    executable, else this package's folder."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "pi_emulator")
    return _HERE


def drive_cycle_dir():
    """references/drive_cycles of the repository, or the copy bundled in the
    executable / the release folder."""
    cand = [os.path.join(resource_dir(), "drive_cycles"),
            os.path.join(os.path.dirname(_TOOLS), "references", "drive_cycles")]
    for c in cand:
        if os.path.isdir(c):
            return c
    return cand[-1]


class Profile(object):
    """One fixed profile.  Times are emulator run time [s] from the first frame."""

    def __init__(self, key, title, kind, duration_s, v_profile=None,
                 timeline=None, run_entry_s=RUN_ENTRY_S, run_exit_s=None,
                 lookahead=False, la_faults=None, share=0.5, source="",
                 notes=""):
        if kind not in ("policy", "timeline"):
            raise ValueError("kind must be policy or timeline")
        self.key = key
        self.title = title
        self.kind = kind
        self.duration_s = float(duration_s)
        self.v_profile = v_profile
        self.timeline = timeline
        self.run_entry_s = float(run_entry_s)
        self.run_exit_s = None if run_exit_s is None else float(run_exit_s)
        self.lookahead = bool(lookahead)
        self.la_faults = la_faults or None
        self.share = share
        self.source = source
        self.notes = notes

    def describe(self):
        return {"key": self.key, "title": self.title, "kind": self.kind,
                "duration_s": self.duration_s, "run_entry_s": self.run_entry_s,
                "run_exit_s": self.run_exit_s,
                "lookahead_default": self.lookahead,
                "la_faults_default": self.la_faults, "source": self.source,
                "points": len(self.v_profile or self.timeline or [])}


def load_cycle_csv(path):
    """A references/drive_cycles CSV (header time_s,v_mps) as [(t, v)].

    Parsed exactly as tools/hil_plant_sim.load_ftp75_smoothed() parses the
    smoothed cycle (float(a), float(b) per line), so the points are equal."""
    with io.open(path, "rb") as fh:
        raw = fh.read()
    lines = raw.decode("ascii").splitlines()
    if not lines or lines[0].strip() != "time_s,v_mps":
        raise ValueError("%s: header is not 'time_s,v_mps'" % os.path.basename(path))
    pts = []
    for line in lines[1:]:
        if not line.strip():
            continue
        a, b = line.split(",")
        pts.append((float(a), float(b)))
    return pts


def cycle_profile(path, lookahead=True):
    """A drive-cycle CSV as a policy profile on the HIL ems-ftp75-smooth
    conventions (start at 5.0 s, exit 1 s after the end, 4 s to finish)."""
    pts = load_cycle_csv(path)
    name = os.path.splitext(os.path.basename(path))[0]
    peak = max(v for _, v in pts)
    if pts[-1][1] > V_SP_ZERO_THRESH:
        raise ValueError("%s ends at %g m/s, not at rest" % (name, pts[-1][1]))
    if peak > CYCLE_PEAK_MAX_MPS:
        raise ValueError("%s peaks at %g m/s (> %g)" % (name, peak, CYCLE_PEAK_MAX_MPS))
    vp = pi_command.IndexedProfile([(CYCLE_START_S + t, v) for t, v in pts])
    exit_s = vp[-1][0] + CYCLE_EXIT_AFTER_END_S
    return Profile("cycle:" + name, "%s (%.0f s, peak %.2f m/s)" % (name, pts[-1][0], peak),
                   "policy", exit_s + FINISH_HOLD_S, v_profile=vp,
                   run_exit_s=exit_s, lookahead=lookahead,
                   source="references/drive_cycles/%s" % os.path.basename(path))


def step_profile():
    return Profile("step:2p0-1p2", "WQ-064 22-byte step 2.0 -> 1.2 m/s (FF 6.6 step 29)",
                   "policy", STEP_RUN_EXIT_S + 3.0, v_profile=list(STEP_V_PROFILE),
                   run_exit_s=STEP_RUN_EXIT_S, lookahead=False,
                   source="FF_RIPPLE_FIRMWARE_HANDOFF.md 6.6 step 29; "
                          "drive_feedforward_study_params.m step row 5",
                   notes="look-ahead off by default: on fw v39 a 22-byte-only "
                         "link runs the fw v38 law (WQ-064)")


def hil_profiles():
    path = os.path.join(resource_dir(), "data", "hil_profiles.json")
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    out = []
    entry = float(data.get("run_entry_s", RUN_ENTRY_S))
    for name in sorted(data["legs"]):
        leg = data["legs"][name]
        common = dict(lookahead=leg.get("lookahead", False),
                      la_faults=leg.get("la_faults"),
                      source="tools/hil_plant_sim.py SCENARIOS[%r]" % name)
        if leg["kind"] == "policy":
            out.append(Profile("hil:" + name, leg["title"], "policy",
                               leg["duration_s"],
                               v_profile=[(float(t), float(v)) for t, v in leg["v_profile"]],
                               run_entry_s=entry, run_exit_s=leg["run_exit_s"],
                               share=leg.get("share", 0.5), **common))
        else:
            out.append(Profile("hil:" + name, leg["title"], "timeline",
                               leg["duration_s"],
                               timeline=[(float(t), dict(f)) for t, f in leg["timeline"]],
                               **common))
    return out


def catalog():
    """Every fixed profile, in menu order: (profiles, refused) where refused is
    [(file name, reason)] for drive-cycle files that cannot be played."""
    profs, refused = [], []
    d = drive_cycle_dir()
    names = sorted(f for f in os.listdir(d) if f.lower().endswith(".csv")) if os.path.isdir(d) else []
    # The FF bench cycle first (FF section 7.3.1; WQ-064).
    names.sort(key=lambda f: (not f.startswith("FTP75_smoothed"), f))
    for f in names:
        try:
            profs.append(cycle_profile(os.path.join(d, f)))
        except (ValueError, OSError) as exc:
            refused.append((f, str(exc)))
    profs.append(step_profile())
    profs.extend(hil_profiles())
    return profs, refused


def find_profile(key, profs=None):
    profs = profs if profs is not None else catalog()[0]
    for p in profs:
        if p.key == key or p.key.split(":", 1)[-1] == key:
            return p
    raise KeyError("no profile %r (see `list`)" % key)


# ── Share profiles ──────────────────────────────────────────────────────────
def parse_share(spec, override=False):
    """A share spec as (function of t, description).

    "hold:X"           constant X (default "hold:0.5")
    "steps:T1=X1,T2=X2"  X1 from T1, X2 from T2, ... (piecewise constant; the
                         first value also holds before T1)
    Every value passes wire.clamp_share() (the fw v30 rule) unless override."""
    spec = (spec or "hold:0.5").strip()
    kind, _, rest = spec.partition(":")
    if kind == "hold":
        raw = float(rest)
        val = wire.clamp_share(raw, override)

        def share_hold(t):
            return val
        return share_hold, {"spec": spec, "values": [val], "raw": [raw],
                            "clamped": val != raw}
    if kind == "steps":
        pts = []
        for item in rest.split(","):
            a, _, b = item.partition("=")
            pts.append((float(a), float(b)))
        if not pts:
            raise ValueError("steps: needs T=X pairs")
        pts.sort()
        vals = [(t, wire.clamp_share(v, override)) for t, v in pts]

        def share_steps(t):
            cur = vals[0][1]
            for tt, v in vals:
                if t >= tt:
                    cur = v
            return cur
        return share_steps, {"spec": spec, "values": [v for _, v in vals],
                             "raw": [v for _, v in pts],
                             "clamped": any(a[1] != b[1] for a, b in zip(vals, pts))}
    raise ValueError("share spec %r: use hold:X or steps:T=X,..." % spec)


# ── The command stream ──────────────────────────────────────────────────────
class CommandStream(object):
    """PiCommander plus the emulated Pi's safety overlay.

    step(t) returns the datagrams due at run time t (a delayed look-ahead frame
    first, as hil_plant_sim's main loop orders them).  The overlay methods:

      stop(t, reason)  the stop command: the held fields become the bridge
                       SAFE command (wire.SAFE_FIELDS: v_sp 0, share 0.5,
                       charge 0, MODE_SAFE) from the next frame on; the
                       look-ahead slots are 0.0 under SAFE (PiCommander,
                       D-546).
      freeze(t)        S-02: telemetry lost > 200 ms.  The EMS fields (share,
                       charge, mode) hold; a policy profile's speed keeps
                       following the drive cycle (the drive-cycle node runs
                       on), a timeline holds every field.
      unfreeze(t)      telemetry is back within the S-26 age: the EMS resumes.
      bridge_tick(t)   applies S-26: frozen for > 250 ms -> stop(t, "S-26").
    """

    def __init__(self, profile, lookahead=None, la_faults=None, share=None,
                 share_override=False):
        self.profile = profile
        la = profile.lookahead if lookahead is None else bool(lookahead)
        faults = profile.la_faults if la_faults is None else (la_faults or None)
        if faults and not la:
            raise ValueError("look-ahead faults need the look-ahead on")
        if faults and faults.get("fallback_from_s") is not None:
            if float(faults["fallback_from_s"]) <= profile.run_entry_s:
                raise ValueError("a 22-byte fall-back window must start after the "
                                 "Run entry (a valid 33-byte frame goes first)")
        self.lookahead = la
        self.share_override = bool(share_override)
        self.stop_reason = None
        self.stop_t = None
        self.frozen_since = None
        self.freeze_count = 0
        self.packets = 0
        if profile.kind == "policy":
            share_spec = share if share is not None else "hold:%r" % float(profile.share)
            self.share_fn, self.share_info = parse_share(share_spec, share_override)
            self._vp = profile.v_profile
            entry, exit_ = profile.run_entry_s, profile.run_exit_s
            share_fn = self.share_fn

            def fixed_profile_policy(t, fb):
                # tools/hil_plant_sim.ems_hold_5050, with the share from the
                # share profile (hold-5050: 0.50 constant).
                in_run = entry <= t < exit_
                return {
                    "mode_cmd": pi_command.MODE_HYBRID if in_run else pi_command.MODE_SAFE,
                    "power_share_setpoint": share_fn(t),
                    "v_setpoint": fb["v_profile"],
                    "charge_goal": 0.0,
                }
            self._policy = fixed_profile_policy
            self.commander = pi_command.PiCommander(
                None, policy=fixed_profile_policy, policy_name=profile.key,
                lookahead=la, v_profile=self._vp, la_faults=faults)
        else:
            if share is not None:
                raise ValueError("a timeline profile carries its own share; "
                                 "--share does not apply")
            tl = []
            clamped = False
            for t, fields in profile.timeline:
                f = dict(fields)
                if "charge_goal" in f:
                    f["charge_goal"] = 0.0
                if "power_share_setpoint" in f:
                    v = wire.clamp_share(f["power_share_setpoint"], share_override)
                    clamped = clamped or (v != f["power_share_setpoint"])
                    f["power_share_setpoint"] = v
                tl.append((t, f))
            self.share_info = {"spec": "timeline", "clamped": clamped}
            self._policy = None
            self.commander = pi_command.PiCommander(
                tl, lookahead=la, la_faults=faults)
        self._timeline_tail = None

    # -- feedback view: exactly the keys hil_plant_sim's hold-5050 reads ------
    def _fb(self, t):
        return {"t": t, "v_profile": pi_command.piecewise(self._vp, t)}

    def next_due(self):
        """Run time of the next datagram (frame grid or a delayed frame)."""
        nxt = self.commander.next_tx
        late = getattr(self.commander, "_late_queue", None)
        if late:
            nxt = min(nxt, late[0][0])
        return nxt

    def step(self, t):
        out = []
        if self.lookahead:
            late = self.commander.release_late(t)
            if late is not None:
                out.append(late)
        if self._policy is not None:
            pkt = self.commander.tick(t, lambda: self._fb(t))
        else:
            pkt = self.commander.tick(t)
        if pkt is not None:
            out.append(pkt)
        self.packets += len(out)
        return out

    # -- overlay ------------------------------------------------------------
    @property
    def stopped(self):
        return self.stop_reason is not None

    def stop(self, t, reason):
        if self.stopped:
            return
        self.stop_reason = reason
        self.stop_t = t
        c = self.commander
        if self._policy is not None:
            def safe_policy(tt, fb):
                return dict(wire.SAFE_FIELDS)
            c.policy = safe_policy
            # No re-sample onto the profile (PiCommander re-samples a policy
            # frame that equals the profile at t): under SAFE v_sp is 0.0.
            c.v_profile = None
        else:
            c.timeline = c.timeline[:c.idx]
            # Review A7: a commander stopped (or frozen) before its first
            # timeline entry has an empty timeline and would go silent.
            c.always_active = True
        c.state.update(wire.SAFE_FIELDS)
        # A delayed frame queued before the stop carries the old command: drop it.
        if getattr(c, "_late_queue", None):
            c.la_dropped += len(c._late_queue)
            c._late_queue = []

    def freeze(self, t):
        if self.stopped or self.frozen_since is not None:
            return
        self.frozen_since = t
        self.freeze_count += 1
        c = self.commander
        if self._policy is not None:
            vp = self._vp

            def frozen_policy(tt, fb):
                # S-02: the EMS output freezes; the drive-cycle frames go on.
                return {"v_setpoint": pi_command.piecewise(vp, tt)}
            c.policy = frozen_policy
        else:
            self._timeline_tail = c.timeline[c.idx:]
            c.timeline = c.timeline[:c.idx]
            # Review A7: a commander stopped (or frozen) before its first
            # timeline entry has an empty timeline and would go silent.
            c.always_active = True

    def unfreeze(self, t):
        if self.stopped or self.frozen_since is None:
            return
        self.frozen_since = None
        c = self.commander
        if self._policy is not None:
            c.policy = self._policy
        else:
            c.timeline = c.timeline + (self._timeline_tail or [])
            self._timeline_tail = None

    def bridge_tick(self, t):
        if (self.frozen_since is not None and not self.stopped
                and t - self.frozen_since > wire.BRIDGE_SAFE_AGE_S):
            self.stop(t, "S-26")

    def config(self):
        return {"profile": self.profile.describe(), "lookahead": self.lookahead,
                "la_faults": self.commander.la_faults or None,
                "share": self.share_info, "share_override": self.share_override,
                "charge_goal": 0.0}


def packet_fields(pkt):
    """Decode one command datagram (22 or 33 B) for the log; None if invalid."""
    import struct
    n = len(pkt)
    if n not in (pi_command.PI_CMD_SIZE, pi_command.PI_CMD_LA_SIZE):
        return None
    if pkt[0] != pi_command.SYNC_BYTE_RX:
        return None
    if pi_command.xor_checksum(pkt[1:-1]) != pkt[-1]:
        return None
    if n == pi_command.PI_CMD_SIZE:
        ts, ctr, v, sh, ch, mode, droop = struct.unpack("<IHfffBB", pkt[1:21])
        return {"len": n, "timestamp_ms": ts, "counter": ctr, "v_setpoint": v,
                "share": sh, "charge_goal": ch, "mode_cmd": mode,
                "droop": droop, "la_n": None, "frame": None, "v1": None, "v2": None}
    ts, ctr, v, sh, ch, mode, droop, la_n, frame, v1, v2 = struct.unpack(
        "<IHfffBBBHff", pkt[1:32])
    return {"len": n, "timestamp_ms": ts, "counter": ctr, "v_setpoint": v,
            "share": sh, "charge_goal": ch, "mode_cmd": mode, "droop": droop,
            "la_n": la_n, "frame": frame, "v1": v1, "v2": v2}


def la_valid(fields):
    """True when a decoded 33-byte packet carries a valid look-ahead (N = 2,
    both slots finite): the firmware's driveFfLa_laSeen condition."""
    return (fields is not None and fields["la_n"] == pi_command.PI_CMD_LA_N
            and math.isfinite(fields["v1"]) and math.isfinite(fields["v2"]))
