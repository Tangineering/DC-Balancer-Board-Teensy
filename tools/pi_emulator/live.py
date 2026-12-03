"""Live EMS on the bench laptop: the Pi's own ROS 2 nodes behind the WQ-076
emulator's sender and stop path (WQ-077 Laptop Live EMS, D-148 Laptop Live
EMS Route).

What runs.  The node files in tools/pi_ros_nodes/ are byte copies of the
Pi package (references/EMS/, read-only under D-102; source paths and SHA-256
in tools/pi_ros_nodes/SOURCES.json).  Each one is loaded unmodified and its
own main() runs on its own thread under tools/pi_emulator/rosshim.py, the
in-process stand-in for rclpy.  The start order and the gaps are those of
fchev_run.sh (Rev 2026-10-19A / 2026-10-26A): the bridge, 3 s, the EMS, 2 s,
(the rosbag), 1 s, the drive cycle, whose own start_delay (3 s) then runs
before the cycle plays.

How the commands reach the board.  The deployed bridge sends one 22-byte
datagram per /ems_command message (and a SAFE one from its 100 ms watchdog
when the EMS is silent for 500 ms).  Here its two UDP sockets are adapters
(BridgeLink): its telemetry socket receives the datagrams the run session
receives from the board, and every datagram its command socket sends becomes
the held command of a LiveCommandStream.  That stream is a WQ-076
CommandStream, so the WQ-076 sender thread and PiCommander still send every
frame on the 20 ms deadline grid from the laptop address, and the WQ-076
overlay still owns every stop:
  * the share stays inside 0.16..0.84 (wire.clamp_share) unless
    --share-override; v_setpoint stays inside 0..LIVE_V_MAX; charge_goal is
    sent as 0.0 (the bench board has no charge path, WQ-076 rule);
  * S-11 (any fault_flags bit), S-02 / S-26 (telemetry loss), the V_batt stop
    margin, the operator stop, the end of the run and an internal error send
    SAFE until the board reports Idle (runner.RunSession);
  * a node thread that dies (its main() returns or raises without a stop
    request) stops the run the same way;
  * a HUNG bridge (no datagram for BRIDGE_SILENT_S = 0.3 s; a healthy one
    sends at least every 100 ms from its watchdog) makes the held command
    SAFE on the next frame and stops the run ("Pi bridge silent").  On the Pi
    a stalled bridge sends nothing and the board's 500 ms watchdog ends Run;
    the laptop must not keep re-sending the last command (review S1);
  * an EMS that stops commanding Run (its /ems_command count stops rising for
    EMS_SILENT_S, or the bridge's command falls back to SAFE after a Run
    request) stops the run with that reason instead of running out the
    clock (review S3).
So every exit, a hung bridge included, ends with SAFE until the board
reports Idle.  The bridge never owns a real socket: nothing in this module
can send to 192.168.1.50 except the run session's Link.

The rosbag.  As fchev_run.sh does, recording starts GAP_BRIDGE + GAP_EMS after
the bridge (the bag pane starts after the EMS) and stops BEFORE the shutdown
SAFE: `--stop` interrupts the bag pane first (fchev_run_2026-10-26A.sh L376,
panes 3 2 1 0), so the laptop closes the bag at the moment the run stops.
The node modules (scipy for the SDP included) are loaded before the first
frame, so a slow cold import cannot shorten the drive cycle (review P3).
A bag left unterminated by a crash is repaired at the next startup
(rosbag_mcap.repair_tree).

Differences from the Pi, each a TODO(verify: Pi bridge):
  * cadence: the deployed bridge sends at the EMS rate (control_hz 20, about
    every 50 ms) and from its watchdog; the laptop re-sends the bridge's
    latest command on the 50 Hz grid (FF 7.3.3, D-546).  The board's Pi
    watchdog (500 ms) sees a valid command either way.
  * the timestamp and counter fields come from PiCommander, not from the
    bridge's time.monotonic() ms and its own counter (the board reads the
    timestamp into an unused local and does not check the counter).
  * the 22-byte packet only: the deployed bridge has no look-ahead, so on
    fw v39 the board runs the fw v38 drive law (WQ-064).
  * the bridge sees telemetry up to one main-loop pass (about 10 ms) later
    than the run session receives it: the run session drains the socket once
    per pass.  At one packet about every 21 ms (the fw39-bench plan measured a
    21.7 ms median receive spacing) a pass hands the bridge one packet or
    none; two arrive together only after a main-loop stall (stalls.csv,
    WQ-081).  The bridge's EKF and H2 integrators take dt from
    time.monotonic() between packets.  The dt = 0 samples of the 1.2.0 runs
    (2.4-2.8 %, skipped by the EKF) came from Windows Python 3.12's 15.6 ms
    monotonic() steps, not from bursts; since 1.2.1 the nodes see
    perf_counter() (pi_time_module) and dt is positive.  The integrated time
    (coulombs, grams) is preserved either way (review F4, WQ-081).

Stdlib only (the SDP node needs numpy and scipy); Python 3.8 compatible.
"""

import collections
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import socket as _socket
import sys
import threading
import time
import types

try:
    import queue
except ImportError:                     # pragma: no cover
    import Queue as queue               # noqa: N813

from . import profiles as P
from . import wire
from . import rosshim
from . import rosbag_mcap
from .runner import RunSession

import pi_command  # noqa: E402  (sys.path set by profiles.py)

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.dirname(_HERE)

# fchev_run.sh startup gaps (GAP_BRIDGE, GAP_EMS, GAP_BAG) [s]
GAPS_S = (3.0, 2.0, 1.0)
DRIVE_CYCLE_START_DELAY_S = 3.0      # drive_cycle_node_newbuild.py start_delay default
TAIL_S = 3.0                         # standstill after the cycle before the stop
LIVE_V_MAX = P.CYCLE_PEAK_MAX_MPS    # 4.0 m/s, the WQ-076 drive-cycle ceiling
NODE_STOP_GAP_S = 0.3                # between node stops (fchev_run.sh --stop uses 1 s)
BRIDGE_SILENT_S = 0.3                # no bridge datagram for this long = a hung bridge
BRIDGE_FIRST_S = 2.0                 # the bridge's first datagram is due by then
BRIDGE_RX_SOURCE = "bridge-rx"           # WQ-081 stall record: the bridge's receive thread
EMS_SILENT_S = 0.6                   # /ems_command count flat this long = a hung EMS
EMS_GRACE_S = 1.5                    # after the EMS starts, before EMS_SILENT_S applies

# The node files, as fchev_run.sh starts them (`ros2 run fchev_ems <exe>`).
NODE_FILES = collections.OrderedDict([
    ("bridge", "teensy_bridge_node_2026-11-03A.py"),
    ("simple", "simple_ems_node_2026-10-20A.py"),
    ("sweep", "sweep_ems_node.py"),
    ("sdp", "sdp_ems_node_newbuild.py"),
    ("drive_cycle", "drive_cycle_node_newbuild.py"),
])
EMS_CHOICES = collections.OrderedDict([
    ("simple", "simple   rule-based on SOC (the baseline)"),
    ("sweep", "sweep    sweeps the power share on a timer, ignores SOC (diagnostic)"),
    ("sdp", "sdp      stochastic dynamic programming (needs numpy and scipy)"),
    ("none", "none     bridge only, no EMS (the board stays in Idle)"),
])
# fchev_run_2026-10-26A.sh passes this table; the others are the dated ones.
SDP_TABLES = ["CostToGo_J_scaled_2026-10-26A.mat", "CostToGo_J_hybrid_2026-10-27B.mat",
              "CostToGo_J_nocharge_2026-10-28A.mat", "CostToGo_J_charge_2026-10-28B.mat"]


# ── where the node copies live ────────────────────────────────────────────────
def nodes_dir():
    """tools/pi_ros_nodes, or the copy bundled in the executable / the
    release folder's fallback."""
    cand = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        cand.append(os.path.join(base, "pi_ros_nodes"))
    cand.append(os.path.join(_TOOLS, "pi_ros_nodes"))
    for c in cand:
        if os.path.isdir(c):
            return c
    return cand[-1]


def sources():
    """SOURCES.json: {file: {"source": repo path, "sha256": hex, "hash_of": ...}}."""
    path = os.path.join(nodes_dir(), "SOURCES.json")
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)["files"]


def file_sha256(path):
    """SHA-256 of a node file as git stores it: a .py with CRLF turned into LF
    (a Windows checkout converts line endings), any other file raw."""
    with io.open(path, "rb") as fh:
        raw = fh.read()
    if path.endswith(".py"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def verify_copies():
    """[(file, source, ok)] for every file of SOURCES.json."""
    out = []
    d = nodes_dir()
    for name, info in sorted(sources().items()):
        p = os.path.join(d, name)
        ok = os.path.exists(p) and file_sha256(p) == info["sha256"]
        out.append((name, info["source"], ok))
    return out


def available(ems):
    """(True, "") or (False, reason) for an EMS choice."""
    if ems == "sdp":
        try:
            import numpy  # noqa: F401
            import scipy.io  # noqa: F401
        except Exception as exc:
            return False, ("needs numpy and scipy (%s); run the script form with a Python "
                           "that has them" % (exc.__class__.__name__,))
    return True, ""


def load_node_module(key):
    """Load one node file as a fresh module (rosshim must be installed)."""
    fname = NODE_FILES[key]
    path = os.path.join(nodes_dir(), fname)
    mod_name = "pi_ros_nodes_" + re.sub(r"[^0-9A-Za-z_]", "_", os.path.splitext(fname)[0])
    spec = importlib.util.spec_from_file_location(mod_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if isinstance(getattr(mod, "time", None), types.ModuleType):
        mod.time = pi_time_module()
    return mod


def pi_time_module(clock=None, clock_ns=None):
    """The `time` module a node file sees: the real one, except that
    monotonic() is perf_counter() (sub-microsecond, like the Pi's Linux clock).

    Before Python 3.13, time.monotonic() on Windows is GetTickCount64 and
    advances in ~15.6 ms steps. drive_cycle_node_newbuild.py sets
    `_start_t = monotonic() + 3.0` and its 20 Hz timer's 60th tick falls a few
    ms after that, inside the same clock step, so `elapsed` read exactly 0.0 and
    reached `_get_current()`'s `t <= 0` exit, which returns two values to a
    three-value unpack: the node died at playback start (fw39-bench step 11,
    2026-12-01 and 2026-12-02; Pi change request
    docs/pi_drive_cycle_change_request_20261202.md). On the Pi `elapsed` is a
    few microseconds positive and the exit is never reached. The node files stay
    byte copies (D-102, D-148); the emulator supplies the Pi's clock resolution.
    perf_counter() is monotonic on every platform, and each node keeps its own
    epoch, so no node compares it with another clock.

    WQ-081 (clock record): the 1.2.0 build interpreter (uv CPython 3.12.13)
    reports get_clock_info("monotonic") = GetTickCount64(), resolution
    0.015625 s; perf_counter = QueryPerformanceCounter(), 1e-07 s.  The exe
    records both in self-test and in sidecar.json (laptop.clock_info).
    `clock` / `clock_ns` replace perf_counter in a test (a simulated clock)."""
    m = types.ModuleType("time")
    m.__dict__.update(time.__dict__)
    m.monotonic = time.perf_counter if clock is None else clock
    if clock_ns is not None:
        m.monotonic_ns = clock_ns
    elif clock is None:
        m.monotonic_ns = time.perf_counter_ns
    else:
        m.monotonic_ns = lambda: int(round(clock() * 1e9))
    return m


# ── parameters ────────────────────────────────────────────────────────────────
def ros_value(v):
    """A parameter value spelled so the ROS type rules read it back as the
    same type (fchev_run.sh: a double must carry a decimal point)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return repr(float(v))
    return str(v)


def ros_args(params):
    if not params:
        return []
    out = ["--ros-args"]
    for k, v in params.items():
        out += ["-p", "%s:=%s" % (k, ros_value(v))]
    return out


def parse_param_list(items):
    """["name:=value", ...] -> OrderedDict with the ROS type rules."""
    out = collections.OrderedDict()
    for it in items or []:
        name, sep, val = it.partition(":=")
        if not sep or not name:
            raise ValueError("parameter %r: use name:=value" % it)
        out[name] = rosshim.parse_override(val)
    return out


# ── the run specification ─────────────────────────────────────────────────────
class LiveSpec(object):
    """What one live run starts.

    ems         "simple" | "sweep" | "sdp" | "none"
    cycle       a drive-cycle CSV path, or None (no drive-cycle node)
    ems_params / cycle_params / bridge_params   ROS parameter overrides
    duration_s  the run length; None = derived from the cycle
    gaps_s      (bridge -> EMS, EMS -> bag, bag -> drive cycle)
    tail_s      standstill after the cycle end before the stop (cycle runs)
    record      write the rosbag"""

    def __init__(self, ems="simple", cycle=None, ems_params=None, cycle_params=None,
                 bridge_params=None, duration_s=None, gaps_s=GAPS_S, record=True,
                 tail_s=TAIL_S):
        if ems not in EMS_CHOICES:
            raise ValueError("EMS %r: choose one of %s" % (ems, ", ".join(EMS_CHOICES)))
        self.ems = ems
        self.cycle = cycle
        self.ems_params = collections.OrderedDict(ems_params or {})
        self.cycle_params = collections.OrderedDict(cycle_params or {})
        self.bridge_params = collections.OrderedDict(bridge_params or {})
        self.gaps_s = tuple(float(g) for g in gaps_s)
        self.record = bool(record)
        self.cycle_len_s = None
        self.cycle_peak = None
        if cycle is not None:
            # The WQ-076 playability rules (ends at rest, peak <= 4.0 m/s).
            prof = P.cycle_profile(cycle)
            pts = P.load_cycle_csv(cycle)
            self.cycle_len_s = pts[-1][0]
            self.cycle_peak = max(v for _, v in pts)
            del prof
            self.cycle_params.setdefault("csv_path", os.path.abspath(cycle))
        if ems == "sdp" and "cost_j_path" not in self.ems_params:
            # fchev_run_2026-10-26A.sh: the node's own default is a bare relative
            # path to the March table, and loadmat fails on it.
            self.ems_params["cost_j_path"] = os.path.join(nodes_dir(), SDP_TABLES[0])
        if ems == "sweep" and not self.ems_params.get("use_drive_cycle", False):
            vh = float(self.ems_params.get("v_hold", 1.0))
            if not (0.0 <= vh <= LIVE_V_MAX):
                raise ValueError("v_hold %g m/s is outside 0..%g" % (vh, LIVE_V_MAX))
        if duration_s is None:
            if cycle is None:
                raise ValueError("a run without a drive cycle needs a duration")
            start_delay = float(self.cycle_params.get("start_delay", DRIVE_CYCLE_START_DELAY_S))
            duration_s = sum(self.gaps_s) + start_delay + self.cycle_len_s + float(tail_s)
        self.duration_s = float(duration_s)
        if self.duration_s <= 0:
            raise ValueError("duration must be positive")
        ok, why = available(ems)
        if not ok:
            raise ValueError("EMS %s: %s" % (ems, why))

    @property
    def key(self):
        c = "none" if self.cycle is None else os.path.splitext(os.path.basename(self.cycle))[0]
        return "live:%s+%s" % (self.ems, c)

    def bag_label(self):
        """The Pi's bag naming (rosbag_<ems name>_<stamp>, fchev_run.sh)."""
        name = self.ems
        if self.ems == "sweep":
            name = "sweep-clip" if self.ems_params.get("clip_feasible", True) else "sweep-noclip"
        elif self.ems == "sdp" and self.ems_params.get("regen_enable", True) is False:
            name = "sdp-noregen"
        return "rosbag_%s_%s" % (name, time.strftime("%Y-%m-%d_%H-%M-%S"))

    def describe(self):
        return {"ems": self.ems, "cycle": None if self.cycle is None else os.path.basename(self.cycle),
                "cycle_len_s": self.cycle_len_s, "cycle_peak_mps": self.cycle_peak,
                "ems_params": dict(self.ems_params), "cycle_params": dict(self.cycle_params),
                "bridge_params": dict(self.bridge_params), "duration_s": self.duration_s,
                "gaps_s": list(self.gaps_s), "record": self.record}

    def launch_plan(self):
        """[(start time from the first frame [s], node key, args)] in
        fchev_run.sh order: bridge at 0, EMS after GAP_BRIDGE, drive cycle
        after GAP_BRIDGE + GAP_EMS + GAP_BAG (the bag pane starts between)."""
        g_br, g_ems, g_bag = self.gaps_s
        plan = [(0.0, "bridge", ros_args(self.bridge_params))]
        if self.ems != "none":
            plan.append((g_br, self.ems, ros_args(self.ems_params)))
        if self.cycle is not None:
            plan.append((g_br + g_ems + g_bag, "drive_cycle", ros_args(self.cycle_params)))
        return plan


# ── the bridge's sockets ──────────────────────────────────────────────────────
class _FakeUdp(object):
    def __init__(self, link):
        self._link = link
        self._timeout = None
        self.bound = None
        self.closed = False

    def bind(self, addr):
        self.bound = addr
        self._link.rx_bound = addr

    def settimeout(self, t):
        self._timeout = t

    def setblocking(self, flag):
        self._timeout = None if flag else 0.0

    def recvfrom(self, n):
        if self.closed:
            raise OSError("socket closed")
        # WQ-081: the bridge's receive thread, from one return to the next call.
        st = self._link.stalls
        if st is not None:
            st.tick(BRIDGE_RX_SOURCE)
        try:
            data = self._link.rxq.get(timeout=self._timeout) if self._timeout else \
                self._link.rxq.get_nowait()
        except queue.Empty:
            if st is not None:
                st.seed(BRIDGE_RX_SOURCE, st.clock())
            raise _socket.timeout("timed out")
        if st is not None:
            st.seed(BRIDGE_RX_SOURCE, st.clock())
        return data[:n], (wire.TEENSY_IP, wire.TELEMETRY_PORT)

    def sendto(self, data, addr):
        if self.closed:
            raise OSError("socket closed")
        self._link.on_send(bytes(data), addr)
        return len(data)

    def close(self):
        self.closed = True


class _FakeSocketModule(object):
    """What the bridge module sees as `socket`."""
    AF_INET = _socket.AF_INET
    SOCK_DGRAM = _socket.SOCK_DGRAM
    timeout = _socket.timeout
    error = OSError

    def __init__(self, link):
        self._link = link

    def socket(self, *a, **kw):
        return _FakeUdp(self._link)


class BridgeLink(object):
    """The deployed bridge's view of the network: telemetry in from the run
    session, its command datagrams out to the live command stream."""

    def __init__(self):
        self.rxq = queue.Queue(maxsize=512)
        self.rx_bound = None
        self._lock = threading.Lock()
        self.latest = None              # decoded fields of the last valid datagram
        self.latest_t = None
        self.sent = 0
        self.invalid = 0
        self.fed = 0
        self.dropped_rx = 0
        self.dest = collections.Counter()
        self.modes = collections.Counter()
        self.stalls = None              # WQ-081: the session's StallRecorder (live runs)

    def feed(self, data):
        self.fed += 1
        try:
            self.rxq.put_nowait(data)
        except queue.Full:
            self.dropped_rx += 1

    def on_send(self, pkt, addr):
        f = P.packet_fields(pkt)
        with self._lock:
            self.sent += 1
            self.dest["%s:%s" % (addr[0], addr[1])] += 1
            if f is None or f["len"] != pi_command.PI_CMD_SIZE:
                self.invalid += 1
                return
            self.latest = f
            self.latest_t = time.perf_counter()
            self.modes[int(f["mode_cmd"])] += 1

    def command(self):
        with self._lock:
            return None if self.latest is None else dict(self.latest)

    def command_and_age(self, now=None):
        """(fields of the last valid datagram or None, its age [s] or None)."""
        with self._lock:
            if self.latest is None:
                return None, None
            now = time.perf_counter() if now is None else now
            return dict(self.latest), now - self.latest_t

    def socket_module(self):
        return _FakeSocketModule(self)

    def summary(self):
        with self._lock:
            return {"datagrams_from_bridge": self.sent, "invalid": self.invalid,
                    "telemetry_fed": self.fed, "telemetry_dropped": self.dropped_rx,
                    "bridge_destinations": dict(self.dest),
                    "modes": {wire.MODE_NAMES.get(k, str(k)): v for k, v in self.modes.items()}}


# ── the command stream ────────────────────────────────────────────────────────
class LiveCommandStream(P.CommandStream):
    """A WQ-076 CommandStream whose held command is the bridge's latest
    datagram.  stop(), the S-02 freeze and the S-26 SAFE act exactly as for a
    fixed profile (they replace the policy); freeze() holds every field."""

    def __init__(self, spec, bridge, share_override=False):
        prof = P.Profile(spec.key, "live EMS %s, drive cycle %s"
                         % (spec.ems, "none" if spec.cycle is None else os.path.basename(spec.cycle)),
                         "policy", spec.duration_s, v_profile=None, run_entry_s=0.0,
                         run_exit_s=spec.duration_s, lookahead=False,
                         source="tools/pi_ros_nodes (D-148)")
        P.CommandStream.__init__(self, prof, lookahead=False, share_override=share_override)
        self.spec = spec
        self.bridge = bridge
        self.share_clamped = 0
        self.v_clamped = 0
        self.charge_zeroed = 0
        self.mode_rejected = 0
        self.frames_from_bridge = 0
        self.bridge_silent_t = None     # run time the bridge went silent (review S1)
        self.bridge_silent_age = None
        self._policy = self._live_policy
        self.commander.policy = self._live_policy
        self.commander.policy_name = spec.key

    def _live_policy(self, t, fb):
        if self.bridge_silent_t is not None:
            return dict(wire.SAFE_FIELDS)          # latched until the stop
        f, age = self.bridge.command_and_age()
        if f is None:
            return dict(wire.SAFE_FIELDS)
        if age > BRIDGE_SILENT_S:
            # Review S1: a hung bridge sends nothing on the Pi, and the board's
            # 500 ms watchdog then ends Run.  Never re-send a stale command:
            # SAFE now, and the run session stops the run on the main thread.
            if self.bridge_silent_t is None:
                self.bridge_silent_t = t
                self.bridge_silent_age = age
            return dict(wire.SAFE_FIELDS)
        self.frames_from_bridge += 1
        out = {}
        mode = int(f["mode_cmd"])
        if mode not in wire.MODE_NAMES:
            self.mode_rejected += 1
            return dict(wire.SAFE_FIELDS)
        out["mode_cmd"] = mode
        v = f["v_setpoint"]
        if math.isfinite(v):           # a non-finite field holds, as the firmware does
            vc = min(LIVE_V_MAX, max(0.0, float(v)))
            if vc != v:
                self.v_clamped += 1
            out["v_setpoint"] = vc
        sh = f["share"]
        if math.isfinite(sh):
            sc = wire.clamp_share(sh, self.share_override)
            if sc != sh:
                self.share_clamped += 1
            out["power_share_setpoint"] = sc
        if f["charge_goal"] != 0.0:
            self.charge_zeroed += 1
        out["charge_goal"] = 0.0
        return out

    def freeze(self, t):
        if self.stopped or self.frozen_since is not None:
            return
        self.frozen_since = t
        self.freeze_count += 1

        def frozen_live(tt, fb):
            return {}                   # S-02: every field holds
        self.commander.policy = frozen_live

    def unfreeze(self, t):
        if self.stopped or self.frozen_since is None:
            return
        self.frozen_since = None
        self.commander.policy = self._policy

    def config(self):
        return {"profile": self.profile.describe(), "lookahead": False, "la_faults": None,
                "share": {"spec": "live (the bridge's command)",
                          "clamped": self.share_clamped > 0},
                "share_override": self.share_override, "charge_goal": 0.0,
                "live": dict(self.spec.describe(),
                             frames_from_bridge=self.frames_from_bridge,
                             share_clamped_frames=self.share_clamped,
                             v_clamped_frames=self.v_clamped,
                             charge_goal_zeroed_frames=self.charge_zeroed,
                             mode_rejected_frames=self.mode_rejected,
                             v_max=LIVE_V_MAX)}


# ── the run session ──────────────────────────────────────────────────────────
class _LineWriter(object):
    """ros_nodes.log on its own writer thread (review S1: a node's log call
    never waits on the disk)."""

    def __init__(self, path):
        self._fh = io.open(path, "w", encoding="utf-8")
        self._q = queue.Queue(maxsize=20000)
        self.dropped = 0
        self.closed = False
        self._lock = threading.Lock()
        self._th = threading.Thread(target=self._run, name="ros-log-writer")
        self._th.daemon = True
        self._th.start()

    def put(self, line):
        with self._lock:
            if self.closed:
                return
            try:
                self._q.put_nowait(line)
            except queue.Full:
                self.dropped += 1

    def _run(self):
        last = time.monotonic()
        while True:
            try:
                line = self._q.get(timeout=0.5)
            except queue.Empty:
                line = None
            if line is _LINE_STOP:
                break
            try:
                if line is not None:
                    self._fh.write(line + "\n")
                if time.monotonic() - last >= 1.0:
                    last = time.monotonic()
                    self._fh.flush()
            except (OSError, ValueError):
                pass

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
        self._q.put(_LINE_STOP)
        self._th.join(5.0)
        try:
            self._fh.close()
        except (OSError, ValueError):
            pass


_LINE_STOP = object()


class LiveRunSession(RunSession):
    """A RunSession that also runs the Pi's nodes for the length of the run."""

    def __init__(self, stream, link, runs_dir, **kw):
        RunSession.__init__(self, stream, link, runs_dir, **kw)
        self.spec = stream.spec
        self.bridge = stream.bridge
        self.graph = None
        self.bag = None
        self.bag_started_t = None
        self.bag_stopped_t = None
        self.node_lines = queue.Queue()
        self.launched = []
        self.load_errors = []
        self._closing = threading.Event()
        self._launcher = None
        self._launch_t = None
        self._log = _LineWriter(os.path.join(self.folder.path, "ros_nodes.log"))
        self._node_files = {}
        self._mains = None
        self._ems_count_seen = (None, None)    # (count, perf time it last rose)
        self._run_requested = False
        self.bridge.stalls = self.stalls       # WQ-081: the bridge-rx gaps

    # -- node logs --------------------------------------------------------------
    def _log_sink(self, level, name, text):
        self._log.put(text)
        if level in ("ERROR", "FATAL"):
            self.node_lines.put(text)

    def _print_node_lines(self):
        n = 0
        while n < 5:
            try:
                line = self.node_lines.get_nowait()
            except queue.Empty:
                return
            self.out("\n" + line)
            n += 1

    # -- the graph --------------------------------------------------------------
    def _load_modules(self):
        """Review P3: load every node module (numpy/scipy for the SDP) before
        the first frame, so a cold import cannot eat into the run."""
        rosshim.install_modules()
        mains = {}
        for _delay, key, _args in self.spec.launch_plan():
            try:
                mod = load_node_module(key)
                if key == "bridge":
                    mod.socket = self.bridge.socket_module()   # the only change: the sockets
                mains[key] = mod.main
                path = os.path.join(nodes_dir(), NODE_FILES[key])
                self._node_files[key] = {"file": NODE_FILES[key], "sha256": file_sha256(path)}
            except Exception as exc:
                self.load_errors.append("%s: %r" % (key, exc))
        self._mains = mains

    def run(self):
        self._load_modules()
        return RunSession.run(self)

    def _start_graph(self):
        if self._mains is None:
            self._load_modules()
        self.graph = rosshim.Graph(recorder=None, log_sink=self._log_sink).activate()
        self.graph.stalls = self.stalls          # WQ-081: the node timer gaps
        for e in self.load_errors:
            self.graph._note_error(e.split(":", 1)[0], e)
        self._launch_t = time.perf_counter()
        self._launcher = threading.Thread(target=self._launch, args=(self._mains,),
                                          name="pi-live-launcher")
        self._launcher.daemon = True
        self._launcher.start()

    def _launch(self, mains):
        """fchev_run.sh order.  Review F2: the bag starts GAP_BRIDGE + GAP_EMS
        after the bridge, where fchev_run.sh starts its recorder pane."""
        t_start = self._launch_t
        events = [(d, "node", k, a) for d, k, a in self.spec.launch_plan()]
        if self.spec.record:
            events.append((self.spec.gaps_s[0] + self.spec.gaps_s[1], "bag", None, None))
        events.sort(key=lambda e: (e[0], e[1] != "node"))
        for delay, kind, key, args in events:
            wait = t_start + delay - time.perf_counter()
            if wait > 0 and self._closing.wait(wait):
                return
            if self._closing.is_set():
                return
            if kind == "bag":
                try:
                    self.bag = rosbag_mcap.BagWriter(self.folder.path, self.spec.bag_label())
                    self.graph.recorder = self.bag
                    self.bag_started_t = round(time.perf_counter() - t_start, 3)
                except OSError as exc:
                    self.graph._note_error("rosbag", repr(exc))
                continue
            if key not in mains:
                continue
            self.graph.start_node(key, mains[key], args)
            self.launched.append((round(time.perf_counter() - t_start, 3), key, list(args)))

    def _close_bag(self):
        """Review F2: fchev_run.sh --stop interrupts the bag pane first, so the
        Pi bag ends before the nodes' shutdown SAFE."""
        if self.graph is not None:
            self.graph.recorder = None
        if self.bag is not None and not self.bag.closed:
            self.bag.close()
            if self.t0 is not None:
                self.bag_stopped_t = round(self.clock() - self.t0, 3)

    def _stop_graph(self, fast=False):
        """Stop the nodes in fchev_run.sh --stop order.  `fast` (the console
        window is closing: Windows ends the process about 5 s after the close)
        asks every node to stop at once and waits at most 0.2 s for each.
        Review P1/P2: the close request is re-checked between nodes, and the
        bag and the log are closed in `finally`, so a second Ctrl+C cannot
        leave the bag unterminated."""
        self._closing.set()
        try:
            self._close_bag()
            if self._launcher is not None:
                self._launcher.join(0.2 if fast else 1.0)
            if self.graph is not None:
                # The telemetry keeps flowing to the bridge meanwhile (_wait_console
                # polls the link), so it does not report the board stale.
                order = ["drive_cycle", self.spec.ems, "bridge"]
                for key in order:
                    fast = fast or self.close_requested
                    if fast:
                        for _k, th in self.graph.thread_items():
                            th.request_stop()
                    if key in dict(self.graph.thread_items()):
                        try:
                            self.graph.stop_node(key, 0.2 if fast else 2.0)
                            if not fast:
                                self._wait_console(lambda: False, NODE_STOP_GAP_S)
                        except KeyboardInterrupt:
                            fast = True
                            for _k, th in self.graph.thread_items():
                                th.request_stop()
        finally:
            if self.graph is not None:
                self.graph.shutting_down = True
                self.graph.deactivate()
            self._close_bag()
            self._log.close()

    # -- RunSession hooks ----------------------------------------------------------
    def _poll_link(self, now):
        if self.t0 is not None and self.graph is None and not self._closing.is_set():
            self._start_graph()
        if self.stream.stopped and self.bag is not None and not self.bag.closed:
            self._close_bag()                       # review F2: before the shutdown SAFE
        for data, addr in self.link.recv_all():
            tel = self.tm.feed(data, addr, now)
            if tel is not None:
                if self.t0 is not None:
                    self.folder.telemetry(now, now - self.t0, tel, data)
                if self.graph is not None:
                    self.bridge.feed(data)

    def _safety(self, now, t):
        RunSession._safety(self, now, t)
        if self.stream.stopped or self.graph is None:
            return
        if self.load_errors:
            self.stream.stop(t, "Pi node not loaded: " + "; ".join(self.load_errors))
            return
        dead = self.graph.dead_nodes()
        if dead:
            self.stream.stop(t, "Pi node stopped: " + "; ".join("%s (%s)" % d for d in dead))
            return
        # Review S3 bookkeeping: when did /ems_command last rise?
        ems_on = (self.spec.ems != "none"
                  and dict(self.graph.thread_items()).get(self.spec.ems) is not None)
        with self.graph._lock:
            n = self.graph.counts.get("/ems_command", 0)
        cnt, since_rise = self._ems_count_seen
        if cnt is None or n != cnt:
            self._ems_count_seen = (n, now)
            since_rise = now
        ems_flat = now - since_rise
        # Review S1: no bridge datagram for BRIDGE_SILENT_S.  A silent EMS
        # silences a healthy bridge too (its own watchdog speaks only after
        # 500 ms), so the reason names the EMS when its output stopped first.
        # On the Pi that silence reaches the board, whose 500 ms watchdog
        # latches PI_TIMEOUT; the laptop sends SAFE after 300 ms instead.
        if self.stream.bridge_silent_t is not None:
            if ems_on and n > 0 and ems_flat >= self.stream.bridge_silent_age - 0.05:
                self.stream.stop(t, "Pi EMS silent (/ems_command count flat at %d for %.0f ms; "
                                    "the bridge has nothing to send)" % (n, 1000.0 * ems_flat))
            else:
                self.stream.stop(t, "Pi bridge silent (no datagram for %.0f ms)"
                                 % (1000.0 * self.stream.bridge_silent_age))
            return
        since = now - self._launch_t if self._launch_t is not None else 0.0
        f, _age = self.bridge.command_and_age(now)
        if f is None and since > BRIDGE_FIRST_S:
            self.stream.stop(t, "Pi bridge silent (no datagram %.1f s after its start)" % since)
            return
        # Review S3: an EMS that stops commanding Run.
        if not ems_on:
            return
        if (now - self._launch_t > self.spec.gaps_s[0] + EMS_GRACE_S
                and ems_flat > EMS_SILENT_S):
            self.stream.stop(t, "Pi EMS silent (/ems_command count flat at %d for %.0f ms)"
                             % (n, 1000.0 * ems_flat))
            return
        if f is not None and int(f["mode_cmd"]) <= 3:
            self._run_requested = True
        elif f is not None and self._run_requested and int(f["mode_cmd"]) == 4:
            self.stream.stop(t, "Pi EMS stopped commanding Run (the bridge sends SAFE; "
                                "/ems_command count %d)" % n)

    def live_text(self, now, t):
        self._print_node_lines()
        return RunSession.live_text(self, now, t)

    def sidecar(self, results=None):
        d = RunSession.sidecar(self, results)
        live = {"spec": self.spec.describe(),
                "route": "D-148 (rosshim, no ROS 2)",
                "launched": self.launched, "load_errors": self.load_errors,
                "node_files": self._node_files, "bridge": self.bridge.summary(),
                "bridge_silent_t_s": self.stream.bridge_silent_t,
                "log_lines_dropped": self._log.dropped}
        try:
            src = sources()
            for k, v in self._node_files.items():
                info = src.get(v["file"], {})
                v["source"] = info.get("source")
                v["matches_source"] = info.get("sha256") == v["sha256"]
        except Exception as exc:
            live["sources_error"] = repr(exc)
        if self.graph is not None:
            live["parameters"] = {k: dict(v) for k, v in self.graph.params.items()}
            with self.graph._lock:
                live["topic_counts"] = dict(self.graph.counts)
                live["node_errors"] = list(self.graph.errors)
            live["qos_mismatch"] = sorted("%s %s->%s" % (c, a, b)
                                          for a, b, c in self.graph.qos_mismatch)
        if self.bag is not None:
            live["rosbag"] = {"folder": os.path.relpath(self.bag.dir, self.folder.path),
                              "messages": self.bag.messages, "closed": self.bag.closed,
                              "dropped": self.bag.dropped, "write_error": self.bag.write_error,
                              "started_after_launch_s": self.bag_started_t,
                              "stopped_run_t_s": self.bag_stopped_t}
        d["live"] = live
        return d

    def _finish(self):
        # Review P2: the provisional sidecar first (a window close gives the
        # process about 5 s), then the nodes.
        try:
            self.folder.write_sidecar(self.sidecar(self._results()))
        except Exception:
            pass
        self._stop_graph(fast=self.close_requested)
        self._print_node_lines()
        res = RunSession._finish(self)
        res["live"] = {"rosbag": self.bag.dir if self.bag is not None else None,
                       "node_errors": [e[0] for e in (self.graph.errors if self.graph else [])],
                       "load_errors": self.load_errors}
        return res

    def _refuse(self, why):
        self._closing.set()
        self._log.close()
        return RunSession._refuse(self, why)


def cycle_files():
    """[(name, path, length s, peak m/s)] playable, and [(name, reason)] refused."""
    d = P.drive_cycle_dir()
    ok, bad = [], []
    if not os.path.isdir(d):
        return ok, bad
    names = sorted(f for f in os.listdir(d) if f.lower().endswith(".csv"))
    names.sort(key=lambda f: (not f.startswith("FTP75_smoothed"), f))
    for f in names:
        p = os.path.join(d, f)
        try:
            P.cycle_profile(p)
            pts = P.load_cycle_csv(p)
            ok.append((f, p, pts[-1][0], max(v for _, v in pts)))
        except (ValueError, OSError) as exc:
            bad.append((f, str(exc)))
    return ok, bad
