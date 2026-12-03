"""An in-process stand-in for the part of ROS 2 the Pi's nodes use (WQ-077
Laptop Live EMS, D-148 Laptop Live EMS Route).

The Pi runs its nodes (tools/pi_ros_nodes/, byte copies of references/EMS/)
under ROS 2 Jazzy, one process per node.  This module lets the same files run
unmodified on the bench laptop with no ROS install: it provides the modules
`rclpy`, `rclpy.node`, `rclpy.qos`, `std_msgs` and `std_msgs.msg` with only the
API those files call (checked by tools/test_pi_live.py against the copies):

  rclpy.init(args) / ok() / spin(node) / shutdown()
  Node: declare_parameter, get_parameter, create_publisher,
        create_subscription, create_timer, get_logger, get_name, destroy_node
  QoSProfile(reliability, history, depth), ReliabilityPolicy, HistoryPolicy
  std_msgs.msg.Float64MultiArray (data, layout)

What it models, and how it differs from ROS 2:
  * Each node's own main() runs on its own thread (a process on the Pi), so
    the nodes run concurrently as they do on the Pi.  spin() is a
    single-threaded executor: subscription callbacks and timers of one node
    run one at a time on that node's thread.
  * Delivery is in-process.  A subscription keeps the last `depth` messages
    (KEEP_LAST); a BEST_EFFORT publisher does not reach a RELIABLE
    subscription (the DDS compatibility rule), and the pair is logged once.
  * Timers keep their phase (next = previous + period) and skip missed
    periods, as rcl timers do; the first call is one period after creation.
    With a Graph.stalls recorder (WQ-081) each timer firing is ticked as
    "<node>/timer<i>", so a timer more than 30 ms late is a stalls.csv row.
  * Parameters: `--ros-args -p name:=value` overrides with the ROS type rules
    (integer, double, bool, string); an override whose type differs from the
    declared default raises InvalidParameterTypeException, as rclpy does
    (fchev_run.sh relies on that rule: "20" for a double parameter kills the
    node).
  * No DDS, no discovery, no QoS durability or deadlines, no /parameter_events.
    Every published message and every log line (/rosout) goes to the Graph's
    recorder, if one is attached (tools/pi_emulator/rosbag_mcap.py).

Stdlib only; Python 3.8 compatible.
"""

import collections
import sys
import threading
import time
import types

def anchored_clock():
    """Wall-clock nanoseconds from ONE epoch anchor plus perf_counter_ns
    deltas (review P5): monotonic, sub-microsecond, and not stepped by a
    Windows clock adjustment during a run."""
    epoch = time.time_ns()
    p0 = time.perf_counter_ns()
    return lambda: epoch + (time.perf_counter_ns() - p0)


# ── module-level graph ────────────────────────────────────────────────────────
_CURRENT = {"graph": None}
_LOCAL = threading.local()


def current_graph():
    g = _CURRENT["graph"]
    if g is None:
        raise RuntimeError("rosshim: no Graph is active (Graph.activate())")
    return g


# ── exceptions (names as in rclpy.exceptions) ────────────────────────────────
class InvalidParameterTypeException(Exception):
    pass


class ParameterNotDeclaredException(Exception):
    pass


class ParameterAlreadyDeclaredException(Exception):
    pass


# ── QoS ───────────────────────────────────────────────────────────────────────
class ReliabilityPolicy(object):
    SYSTEM_DEFAULT = 0
    RELIABLE = 1
    BEST_EFFORT = 2


class HistoryPolicy(object):
    SYSTEM_DEFAULT = 0
    KEEP_LAST = 1
    KEEP_ALL = 2


class DurabilityPolicy(object):
    SYSTEM_DEFAULT = 0
    TRANSIENT_LOCAL = 1
    VOLATILE = 2


class QoSProfile(object):
    def __init__(self, reliability=ReliabilityPolicy.RELIABLE,
                 history=HistoryPolicy.KEEP_LAST, depth=10, durability=None, **kw):
        self.reliability = reliability
        self.history = history
        self.depth = int(depth)
        self.durability = durability


def _qos(q):
    """rclpy accepts an int depth in place of a profile."""
    if isinstance(q, QoSProfile):
        return q
    return QoSProfile(depth=int(q))


# ── messages ──────────────────────────────────────────────────────────────────
class MultiArrayDimension(object):
    def __init__(self, label="", size=0, stride=0):
        self.label, self.size, self.stride = label, size, stride


class MultiArrayLayout(object):
    def __init__(self):
        self.dim = []
        self.data_offset = 0


class Float64MultiArray(object):
    _type = "std_msgs/msg/Float64MultiArray"

    def __init__(self, data=None):
        self.layout = MultiArrayLayout()
        self.data = list(data) if data is not None else []

    def copy(self):
        m = Float64MultiArray([float(x) for x in self.data])
        m.layout.data_offset = self.layout.data_offset
        return m


# ── parameters ────────────────────────────────────────────────────────────────
class Parameter(object):
    def __init__(self, name, value):
        self.name = name
        self.value = value


def _ros_type(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "double"
    if isinstance(v, str):
        return "string"
    if v is None:
        return "not_set"
    return type(v).__name__


def parse_override(text):
    """A `-p name:=value` value with the ROS YAML type rules."""
    t = text.strip()
    low = t.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        if t.lstrip("+-").isdigit():
            return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        pass
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        return t[1:-1]
    return t


def parse_ros_args(args):
    """{name: value} from an argv list holding `--ros-args -p name:=value ...`."""
    out = {}
    if not args:
        return out
    args = list(args)
    in_ros = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--ros-args":
            in_ros = True
        elif a == "--":
            in_ros = False
        elif in_ros and a in ("-p", "--param") and i + 1 < len(args):
            name, sep, val = args[i + 1].partition(":=")
            if not sep:
                raise ValueError("bad parameter override %r (use name:=value)" % args[i + 1])
            out[name] = parse_override(val)
            i += 1
        i += 1
    return out


# ── logging ───────────────────────────────────────────────────────────────────
LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40, "FATAL": 50}


class Logger(object):
    def __init__(self, graph, name):
        self._g = graph
        self._name = name
        self._once = set()
        self._last = {}

    def _emit(self, level, msg, once=False, throttle_duration_sec=None, **kw):
        msg = str(msg)
        if once:
            if msg in self._once:
                return False
            self._once.add(msg)
        if throttle_duration_sec:
            now = time.monotonic()
            last = self._last.get(msg)
            if last is not None and now - last < float(throttle_duration_sec):
                return False
            self._last[msg] = now
        caller = sys._getframe(2)
        self._g.log(self._name, level, msg, caller.f_code.co_filename,
                    caller.f_code.co_name, caller.f_lineno)
        return True

    def debug(self, msg, **kw):
        return self._emit("DEBUG", msg, **kw)

    def info(self, msg, **kw):
        return self._emit("INFO", msg, **kw)

    def warn(self, msg, **kw):
        return self._emit("WARN", msg, **kw)

    def warning(self, msg, **kw):
        return self._emit("WARN", msg, **kw)

    def error(self, msg, **kw):
        return self._emit("ERROR", msg, **kw)

    def fatal(self, msg, **kw):
        return self._emit("FATAL", msg, **kw)


# ── entities ──────────────────────────────────────────────────────────────────
class Publisher(object):
    def __init__(self, node, msg_type, topic, qos):
        self.node = node
        self.msg_type = msg_type
        self.topic = topic
        self.qos = qos

    def publish(self, msg):
        self.node._graph.publish(self, msg)


class Subscription(object):
    def __init__(self, node, msg_type, topic, callback, qos):
        self.node = node
        self.msg_type = msg_type
        self.topic = topic
        self.callback = callback
        self.qos = qos
        depth = qos.depth if qos.history == HistoryPolicy.KEEP_LAST else None
        self.queue = collections.deque(maxlen=max(1, depth) if depth else None)


class Timer(object):
    def __init__(self, node, period, callback):
        self.node = node
        self.period = float(period)
        self.callback = callback
        now = time.perf_counter()
        self.next = now + self.period
        self.cancelled = False
        # WQ-081: the run's stall record names each timer <node>/timer<i>.
        self.stall_key = "%s/timer%d" % (node._name, len(node._timers))
        st = getattr(node._graph, "stalls", None)
        if st is not None:
            st.seed(self.stall_key, st.clock())

    def cancel(self):
        self.cancelled = True

    def is_canceled(self):
        return self.cancelled


class Node(object):
    """rclpy.node.Node, the subset the Pi nodes call."""

    def __init__(self, node_name, *a, **kw):
        g = current_graph()
        self._graph = g
        self._name = node_name
        self._params = {}
        self._overrides = dict(getattr(_LOCAL, "overrides", {}) or {})
        self._pubs = []
        self._subs = []
        self._timers = []
        self._cv = threading.Condition()
        self._stop = threading.Event()
        self._destroyed = False
        self._seq = 0
        self._ready = collections.deque()      # (seq, sub) in arrival order
        self._logger = Logger(g, node_name)
        g.add_node(self)

    # -- identity / logging ------------------------------------------------
    def get_name(self):
        return self._name

    def get_logger(self):
        return self._logger

    # -- parameters ----------------------------------------------------------
    def declare_parameter(self, name, value=None, descriptor=None, ignore_override=False):
        if name in self._params:
            raise ParameterAlreadyDeclaredException(name)
        v = value
        if name in self._overrides and not ignore_override:
            ov = self._overrides[name]
            if value is not None and _ros_type(ov) != _ros_type(value):
                raise InvalidParameterTypeException(
                    "Trying to set parameter '%s' to '%r' of type '%s', expecting type '%s'"
                    % (name, ov, _ros_type(ov).upper(), _ros_type(value).upper()))
            v = ov
        p = Parameter(name, v)
        self._params[name] = p
        self._graph.note_param(self._name, name, v)
        return p

    def get_parameter(self, name):
        if name not in self._params:
            raise ParameterNotDeclaredException(name)
        return self._params[name]

    def has_parameter(self, name):
        return name in self._params

    # -- entities ------------------------------------------------------------
    def create_publisher(self, msg_type, topic, qos_profile, **kw):
        p = Publisher(self, msg_type, topic, _qos(qos_profile))
        self._pubs.append(p)
        self._graph.add_publisher(p)
        return p

    def create_subscription(self, msg_type, topic, callback, qos_profile, **kw):
        s = Subscription(self, msg_type, topic, callback, _qos(qos_profile))
        self._subs.append(s)
        self._graph.add_subscription(s)
        return s

    def create_timer(self, timer_period_sec, callback, **kw):
        t = Timer(self, timer_period_sec, callback)
        with self._cv:
            self._timers.append(t)
            self._cv.notify()
        return t

    def destroy_node(self):
        self._destroyed = True
        self._graph.remove_node(self)
        with self._cv:
            self._cv.notify()
        return True

    # -- executor side ---------------------------------------------------------
    def _deliver(self, sub, msg):
        with self._cv:
            if self._destroyed:
                return
            full = sub.queue.maxlen is not None and len(sub.queue) == sub.queue.maxlen
            sub.queue.append(msg)
            if not full:
                self._seq += 1
                self._ready.append(sub)
            self._cv.notify()

    def _spin_once(self, timeout):
        """Run every ready callback and due timer once; wait up to `timeout`
        when nothing is ready."""
        work = []
        with self._cv:
            now = time.perf_counter()
            due = [t for t in self._timers if not t.cancelled and t.next <= now]
            if not self._ready and not due:
                nxt = min([t.next for t in self._timers if not t.cancelled] or [now + timeout])
                wait = max(0.0, min(timeout, nxt - now))
                if wait > 0 and not self._stop.is_set():
                    self._cv.wait(wait)
                now = time.perf_counter()
                due = [t for t in self._timers if not t.cancelled and t.next <= now]
            while self._ready:
                sub = self._ready.popleft()
                if sub.queue:
                    work.append((sub.callback, sub.queue.popleft(), None))
            for t in due:
                t.next += t.period
                if t.next <= now:                       # skip missed periods, keep the phase
                    t.next += (int((now - t.next) / t.period) + 1) * t.period
                work.append((t.callback, None, t))
        st = getattr(self._graph, "stalls", None)      # WQ-081 stall record
        for cb, msg, timer in work:
            if self._stop.is_set():
                return
            if timer is not None:
                if st is not None:
                    st.tick(timer.stall_key, expected_s=timer.period)
                cb()
            else:
                cb(msg)


# ── the graph ─────────────────────────────────────────────────────────────────
class Graph(object):
    """One run's ROS graph: topics, nodes, threads, log, recorder.

    `recorder` (optional) has record(topic, type_name, msg, log_time_ns) and
    log(...).  `log_sink(line)` receives every formatted log line."""

    def __init__(self, recorder=None, log_sink=None, clock=None):
        self.recorder = recorder
        if clock is None:
            clock = anchored_clock()
        self.log_sink = log_sink
        self.clock = clock
        self._lock = threading.RLock()
        self.pubs = collections.defaultdict(list)
        self.subs = collections.defaultdict(list)
        self.nodes = []
        self.threads = {}           # name -> NodeThread
        self.params = collections.OrderedDict()
        self.counts = collections.Counter()
        self.qos_mismatch = set()
        self.errors = []            # (node thread name, text)
        self.shutting_down = False
        self.stalls = None          # WQ-081: a stalls.StallRecorder, or None

    def activate(self):
        install_modules()
        _CURRENT["graph"] = self
        return self

    def deactivate(self):
        if _CURRENT["graph"] is self:
            _CURRENT["graph"] = None

    # -- registry --------------------------------------------------------------
    def add_node(self, node):
        with self._lock:
            self.nodes.append(node)
        th = getattr(_LOCAL, "thread", None)
        if th is not None:
            th.nodes.append(node)

    def remove_node(self, node):
        with self._lock:
            for s in node._subs:
                if s in self.subs[s.topic]:
                    self.subs[s.topic].remove(s)

    def add_publisher(self, p):
        with self._lock:
            self.pubs[p.topic].append(p)

    def add_subscription(self, s):
        with self._lock:
            self.subs[s.topic].append(s)

    def note_param(self, node, name, value):
        self.params.setdefault(node, collections.OrderedDict())[name] = value

    # -- traffic -----------------------------------------------------------------
    def publish(self, pub, msg):
        t = self.clock()
        if self.recorder is not None:
            try:
                self.recorder.record(pub.topic, getattr(msg, "_type", type(msg).__name__),
                                     msg, t, pub.qos)
            except Exception as exc:          # the recorder never stops a node
                self._note_error("recorder", repr(exc))
        with self._lock:
            subs = list(self.subs.get(pub.topic, ()))
            self.counts[pub.topic] += 1
        for s in subs:
            if (pub.qos.reliability == ReliabilityPolicy.BEST_EFFORT
                    and s.qos.reliability == ReliabilityPolicy.RELIABLE):
                key = (pub.node._name, s.node._name, pub.topic)
                if key not in self.qos_mismatch:
                    self.qos_mismatch.add(key)
                    self.log("rosshim", "WARN",
                             "QoS incompatible on %s: BEST_EFFORT %s -> RELIABLE %s (not delivered)"
                             % (pub.topic, pub.node._name, s.node._name), "", "", 0)
                continue
            s.node._deliver(s, msg.copy() if hasattr(msg, "copy") else msg)

    def log(self, name, level, msg, file="", function="", line=0):
        t = self.clock()
        text = "[%s] [%.6f] [%s]: %s" % (level, t / 1e9, name, msg)
        if self.recorder is not None:
            try:
                self.recorder.rosout(t, LEVELS.get(level, 20), name, msg, file, function, line)
            except Exception:
                pass
        if self.log_sink is not None:
            try:
                self.log_sink(level, name, text)
            except Exception:
                pass

    def _note_error(self, who, text):
        with self._lock:
            self.errors.append((who, text))

    # -- node threads --------------------------------------------------------------
    def start_node(self, name, main, args):
        th = NodeThread(self, name, main, args)
        with self._lock:                        # review S2
            self.threads[name] = th
        th.start()
        return th

    def thread_items(self):
        with self._lock:
            return list(self.threads.items())

    def stop_node(self, name, timeout=2.0):
        with self._lock:
            th = self.threads.get(name)
        if th is None:
            return True
        th.request_stop()
        th.join(timeout)
        return not th.is_alive()

    def dead_nodes(self):
        """Node threads that ended without a stop request: [(name, reason)]."""
        out = []
        for name, th in self.thread_items():       # review S2: a snapshot
            if th.finished and not th.stop_requested:
                out.append((name, th.error or "main() returned"))
        return out


class NodeThread(threading.Thread):
    """Runs one node file's main(args) the way `ros2 run` runs its process."""

    def __init__(self, graph, name, main, args):
        threading.Thread.__init__(self, name="pi-node-" + name)
        self.daemon = True
        self.graph = graph
        self.node_name = name
        self.main_fn = main
        self.args = list(args or [])
        self.nodes = []
        self.stop_requested = False
        self.finished = False
        self.error = None

    def request_stop(self):
        self.stop_requested = True
        for n in list(self.nodes):
            n._stop.set()
            with n._cv:
                n._cv.notify()

    def run(self):
        _LOCAL.thread = self
        _LOCAL.overrides = {}
        try:
            self.main_fn(self.args)
        except BaseException as exc:            # the node "process" died
            import traceback
            self.error = "%s: %s" % (type(exc).__name__, exc)
            self.graph._note_error(self.node_name, traceback.format_exc())
            self.graph.log(self.node_name, "FATAL", "node died: " + self.error)
        finally:
            self.finished = True


# ── the rclpy / std_msgs module surface ───────────────────────────────────────
def _init(args=None, **kw):
    _LOCAL.overrides = parse_ros_args(args)


def _ok(*a, **kw):
    g = _CURRENT["graph"]
    return g is not None and not g.shutting_down


def _shutdown(*a, **kw):
    return None


def _spin(node, executor=None):
    """rclpy.spin(): run the node's callbacks until its thread is asked to
    stop (the Ctrl+C of `fchev_run.sh --stop`) or the node is destroyed.
    A callback that raises ends spin(), as in rclpy."""
    while not node._stop.is_set() and not node._destroyed:
        node._spin_once(0.05)


def _spin_once(node, executor=None, timeout_sec=None):
    node._spin_once(0.05 if timeout_sec is None else float(timeout_sec))


_MODULES = {}


def install_modules():
    """Register rclpy, rclpy.node, rclpy.qos, rclpy.exceptions, std_msgs and
    std_msgs.msg in sys.modules (idempotent)."""
    if _MODULES:
        for k, m in _MODULES.items():
            sys.modules[k] = m
        return
    rclpy = types.ModuleType("rclpy")
    rclpy.__doc__ = "rosshim stand-in for rclpy (WQ-077)"
    rclpy.init, rclpy.ok, rclpy.shutdown = _init, _ok, _shutdown
    rclpy.spin, rclpy.spin_once = _spin, _spin_once
    node_m = types.ModuleType("rclpy.node")
    node_m.Node = Node
    qos_m = types.ModuleType("rclpy.qos")
    qos_m.QoSProfile = QoSProfile
    qos_m.ReliabilityPolicy = ReliabilityPolicy
    qos_m.HistoryPolicy = HistoryPolicy
    qos_m.DurabilityPolicy = DurabilityPolicy
    exc_m = types.ModuleType("rclpy.exceptions")
    exc_m.InvalidParameterTypeException = InvalidParameterTypeException
    exc_m.ParameterNotDeclaredException = ParameterNotDeclaredException
    exc_m.ParameterAlreadyDeclaredException = ParameterAlreadyDeclaredException
    rclpy.node, rclpy.qos, rclpy.exceptions = node_m, qos_m, exc_m
    std = types.ModuleType("std_msgs")
    msg_m = types.ModuleType("std_msgs.msg")
    msg_m.Float64MultiArray = Float64MultiArray
    msg_m.MultiArrayLayout = MultiArrayLayout
    msg_m.MultiArrayDimension = MultiArrayDimension
    std.msg = msg_m
    _MODULES.update({"rclpy": rclpy, "rclpy.node": node_m, "rclpy.qos": qos_m,
                     "rclpy.exceptions": exc_m, "std_msgs": std, "std_msgs.msg": msg_m})
    for k, m in _MODULES.items():
        sys.modules[k] = m
