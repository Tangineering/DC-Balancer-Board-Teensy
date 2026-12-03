"""One run of the laptop Pi emulator: the 50 Hz command loop, the emulated
Pi's safety reactions, the live line and the run folder (WQ-076).

Timing.  The command cadence is PiCommander's deadline grid (one frame per
20 ms, re-anchored only after a whole period late).  A dedicated sender
thread sleeps to SPIN_S before the deadline and spins the rest, so a frame
leaves within a few tens of microseconds of its grid time on an idle laptop;
console, file and USB work stay on other threads (RunSession).  The run
reports the measured send spacing against FF section 7.3.3 (20 +/- 0.2 ms,
counter +1) with its percentiles; since WQ-082 the verdict is the send-grid
rule of grid.py (PASS / WARN / FAIL), the percentiles are report-only.

Safety reactions (signal table Rev 2026-11-30B, sheet "Safety & Timeouts"):
  S-11  any telemetry fault_flags bit (latched-only since fw v39, D-142)
        -> SAFE (mode 4, v_sp 0, charge 0) and the run ends.
  S-02  no telemetry for > 200 ms -> the EMS output freezes;
  S-26  frozen EMS fields older than 250 ms -> the bridge sends SAFE; the run
        ends.  (Telemetry back inside 250 ms resumes the EMS.)
  V_batt below the stop margin (7.6 V by default) for 1.0 s -> stop: the pack
        does not charge on this bench.
  operator stop (space bar, Esc, Ctrl+C, closing the window) -> SAFE.
TODO(verify: Pi bridge) S-02 says "freeze EMS output; do not send new cmds";
the emulator models that as the EMS no longer updating its held fields, after
which the D-546 bridge rule (S-26) sends SAFE.  A real chain whose telemetry
comes back after the SAFE would let the EMS command Run again; the emulator
ends the run instead.
TODO(verify: Pi bridge) the stop SAFE uses share 0.5 (the S-26 / watchdog
SAFE); the deployed bridge's shutdown SAFE (destroy_node, bridge L790) sends
share 0.0.  The Teensy ignores the share outside Run.
After a stop the emulator keeps sending SAFE frames until the board reports
Idle on USB (at least 0.5 s) or for 2.0 s, so the Teensy goes Run -> Finish ->
Idle at 0 A before the stream ends; its Pi watchdog (S-01) is armed only in
States 2/3, so silence in Idle is not a fault.

Stdlib only; Python 3.8 compatible.
"""

import csv
import io
import json
import os
import platform
import socket
import sys
import threading
import time
import zlib

try:
    import queue
except ImportError:                     # pragma: no cover
    import Queue as queue               # noqa: N813

from . import wire
from . import grid
from .stalls import StallRecorder
from .profiles import packet_fields, la_valid
from . import __version__

import pi_command  # noqa: E402  (sys.path set by profiles.py)

STOP_HOLD_MIN_S = 0.5
STOP_HOLD_MAX_S = 2.0
VBATT_STOP_V = 7.6
VBATT_STOP_DWELL_S = 1.0
FRAME_S = 0.020
RATE_TOL_S = grid.RATE_TOL_S  # FF 7.3.3 step 6: 20 +/- 0.2 ms (report-only, WQ-082)
LIVE_PERIOD_S = 0.25
LIVE_WIDTH = 119             # one line of a default 120-column console


# ── Timer resolution on Windows ──────────────────────────────────────────────
class HiResTimer(object):
    """timeBeginPeriod(1) for the run (Python < 3.11 sleeps in 15.6 ms steps
    without it); harmless on newer Pythons."""

    def __enter__(self):
        self._on = False
        if os.name == "nt":
            try:
                import ctypes
                self._winmm = ctypes.WinDLL("winmm")
                self._on = self._winmm.timeBeginPeriod(1) == 0
            except Exception:
                self._on = False
        return self

    def __exit__(self, *a):
        if self._on:
            try:
                self._winmm.timeEndPeriod(1)
            except Exception:
                pass


class KeepAwake(object):
    """Review A10: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    for the run, so Windows does not sleep the laptop mid-run (it does not
    stop a lid close: see docs/LAPTOP_PI_EMULATOR.md)."""

    def __enter__(self):
        self._k = None
        if os.name == "nt":
            try:
                import ctypes
                self._k = ctypes.windll.kernel32
                self._k.SetThreadExecutionState(0x80000000 | 0x00000001)
            except Exception:
                self._k = None
        return self

    def __exit__(self, *a):
        if self._k is not None:
            try:
                self._k.SetThreadExecutionState(0x80000000)
            except Exception:
                pass


class QuickEditOff(object):
    """Review A1: clear ENABLE_QUICK_EDIT_MODE on the console input so a mouse
    click in the window cannot freeze the program's console output (the
    sender thread does no console I/O anyway); restored on exit."""

    ENABLE_QUICK_EDIT_MODE = 0x0040
    ENABLE_EXTENDED_FLAGS = 0x0080

    def __enter__(self):
        self._old = None
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes
                k = ctypes.windll.kernel32
                h = k.GetStdHandle(-10)            # STD_INPUT_HANDLE
                mode = wintypes.DWORD()
                if k.GetConsoleMode(h, ctypes.byref(mode)):
                    self._k, self._h, self._old = k, h, mode.value
                    new = (mode.value | self.ENABLE_EXTENDED_FLAGS) & ~self.ENABLE_QUICK_EDIT_MODE
                    k.SetConsoleMode(h, new)
            except Exception:
                self._old = None
        return self

    def __exit__(self, *a):
        if self._old is not None:
            try:
                self._k.SetConsoleMode(self._h, self._old)
            except Exception:
                pass


def _console_live(s):
    sys.stdout.write("\r" + s)
    sys.stdout.flush()


SPIN_S = 0.0025


def sleep_until(target, clock=time.perf_counter):
    """Sleep to SPIN_S before `target`, then spin (a Windows sleep can
    overshoot by about 1-2 ms even at a 1 ms timer period)."""
    while True:
        rem = target - clock()
        if rem <= 0:
            return
        if rem > SPIN_S + 0.0005:
            time.sleep(min(rem - SPIN_S, 0.004))


# ── Keyboard ────────────────────────────────────────────────────────────────
class ConsoleKeys(object):
    """Space or Esc -> "stop" (msvcrt on Windows; nothing elsewhere)."""

    def __init__(self):
        try:
            import msvcrt
            self._m = msvcrt
        except ImportError:
            self._m = None

    def poll(self):
        if self._m is None:
            return None
        got = None
        while self._m.kbhit():
            ch = self._m.getwch()
            if ch in ("\x00", "\xe0"):        # arrow / function key prefix
                self._m.getwch()
                continue
            if ch in (" ", "\x1b"):
                got = "stop"
        return got


# ── Link ─────────────────────────────────────────────────────────────────────
class Link(object):
    """The two UDP sockets, as the deployed bridge opens them: telemetry in on
    (bind_ip, telemetry_port), commands out to (teensy_ip, command_port)."""

    def __init__(self, teensy_ip=wire.TEENSY_IP, bind_ip=wire.LAPTOP_IP,
                 telemetry_port=wire.TELEMETRY_PORT, command_port=wire.COMMAND_PORT):
        self.teensy = (teensy_ip, int(command_port))
        self.bind = (bind_ip, int(telemetry_port))
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.rx.bind(self.bind)
        except OSError:
            self.rx.close()
            raise
        self.rx.setblocking(False)
        self.bind = self.rx.getsockname()[:2]     # the real port when 0 was asked
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Review A6: send FROM the bench address, so a second interface on
        # 192.168.1.0/24 (Wi-Fi at home, a lab LAN) cannot carry the commands.
        try:
            self.tx.bind((bind_ip, 0))
        except OSError:
            self.rx.close()
            self.tx.close()
            raise

    def recv_all(self):
        out = []
        while True:
            try:
                data, addr = self.rx.recvfrom(256)
            except (BlockingIOError, InterruptedError):
                return out
            except OSError:          # WSAECONNRESET after an ICMP unreachable
                return out
            out.append((data, addr))

    def send(self, pkt):
        try:
            self.tx.sendto(pkt, self.teensy)
            return True
        except OSError:
            return False

    def close(self):
        for s in (self.rx, self.tx):
            try:
                s.close()
            except OSError:
                pass


# ── Telemetry monitor ────────────────────────────────────────────────────────
class TelemetryMonitor(object):
    def __init__(self, expect_ip=None):
        self.expect_ip = expect_ip
        self.count = 0
        self.bad = 0
        self.foreign = 0
        self.gaps = 0
        self.last = None
        self.last_p = None
        self.first_ts = None
        self.last_ts = None
        self._prev_ctr = None
        self._times = []

    def feed(self, data, addr, p):
        if self.expect_ip and addr[0] != self.expect_ip:
            self.foreign += 1
            return None
        tel = wire.decode_telemetry(data)
        if tel is None:
            self.bad += 1
            return None
        if self._prev_ctr is not None:
            gap = (tel["pkt_counter"] - self._prev_ctr) & 0xFFFF
            if gap > 1:
                self.gaps += gap - 1
        self._prev_ctr = tel["pkt_counter"]
        self.count += 1
        self.last = tel
        self.last_p = p
        if self.first_ts is None:
            self.first_ts = tel["timestamp_ms"]
        self.last_ts = tel["timestamp_ms"]
        self._times.append(p)
        if len(self._times) > 200:
            self._times = self._times[-120:]
        return tel

    def rate_hz(self, now, window=1.0):
        ts = [x for x in self._times if now - x <= window]
        if len(ts) < 2:
            return 0.0
        return (len(ts) - 1) / (ts[-1] - ts[0]) if ts[-1] > ts[0] else 0.0

    def age(self, now):
        return None if self.last_p is None else now - self.last_p


# ── Packet-rate statistics (WQ-082 send-grid rule, grid.py) ────────────────
class PacketStats(object):
    def __init__(self):
        self.times = []
        self.continues = []
        self.lengths = set()
        self.counter_breaks = 0
        self.frame_breaks = 0
        self._prev_ctr = None
        self._prev_frame = None

    def add(self, p, fields):
        self.times.append(p)
        self.lengths.add(fields["len"])
        ok = True
        if self._prev_ctr is not None and fields["counter"] != (self._prev_ctr + 1) & 0xFFFF:
            self.counter_breaks += 1
            ok = False
        self._prev_ctr = fields["counter"]
        if fields["frame"] is not None:
            if self._prev_frame is not None and fields["frame"] != (self._prev_frame + 1) & 0xFFFF:
                self.frame_breaks += 1
                ok = False
            self._prev_frame = fields["frame"]
        self.continues.append(ok)

    def window(self, now, span=1.0):
        ts = [x for x in self.times[-80:] if now - x <= span]
        d = [b - a for a, b in zip(ts, ts[1:])]
        if not d:
            return None
        return sum(d) / len(d), min(d), max(d)

    def summary(self, faults):
        """WQ-082: the send-grid verdict (PASS / WARN / FAIL / N/A, grid.py);
        the FF 7.3.3 spacing percentiles and the +/- 0.2 ms count are kept as
        report-only values."""
        return grid.evaluate(self.times, self.continues, self.lengths,
                             self.counter_breaks, self.frame_breaks, faults)


# ── Run folder ───────────────────────────────────────────────────────────────
def run_tag(label):
    """CRC-32 of the run label, 0 -> 1 (the HIL convention of
    hil_plant_sim.sd_log_run_tag())."""
    t = zlib.crc32(label.encode("utf-8")) & 0xFFFFFFFF
    return t or 1


def safe_name(s):
    return "".join(c if (c.isalnum() or c in "-_.") else "-" for c in s)


class RunFolder(object):
    CMD_HEADER = ["perf_s", "t_s", "len", "timestamp_ms", "counter", "mode_cmd",
                  "v_setpoint", "share", "charge_goal", "la_n", "frame", "v1",
                  "v2", "kind", "hex"]

    def __init__(self, runs_dir, profile_key, name=None):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        # `name` (WQ-079 test plans): the folder name in place of
        # "<stamp>_<profile key>", e.g. "03_exact-tick-log_<stamp>".
        base = safe_name(name) if name else "%s_%s" % (stamp, safe_name(profile_key))
        path = os.path.join(runs_dir, base)
        n = 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(runs_dir, "%s_%d" % (base, n))
        os.makedirs(path)
        self.path = path
        self.label = os.path.basename(path)
        self.tag = run_tag(self.label)
        self._cmd_fh = io.open(os.path.join(path, "commands.csv"), "w", newline="", encoding="ascii")
        self._cmd = csv.writer(self._cmd_fh)
        self._cmd.writerow(self.CMD_HEADER)
        self._tel_fh = io.open(os.path.join(path, "telemetry.csv"), "w", newline="", encoding="ascii")
        self._tel = csv.writer(self._tel_fh)
        self._tel.writerow(["perf_s", "t_s"] + list(wire.TELEM_FIELDS[1:-1]) + ["hex"])
        self._usb_fh = io.open(os.path.join(path, "usb.log"), "w", encoding="utf-8")
        self._last_flush = 0.0

    def command(self, p, t, pkt, fields, kind="frame"):
        f = fields or {}
        self._cmd.writerow(["%.6f" % p, "%.6f" % t, len(pkt), f.get("timestamp_ms"),
                            f.get("counter"), f.get("mode_cmd"),
                            _num(f.get("v_setpoint")), _num(f.get("share")),
                            _num(f.get("charge_goal")), f.get("la_n"), f.get("frame"),
                            _num(f.get("v1")), _num(f.get("v2")), kind, pkt.hex()])

    def telemetry(self, p, t, tel, raw):
        self._tel.writerow(["%.6f" % p, "%.6f" % t]
                           + [_num(tel[k]) for k in wire.TELEM_FIELDS[1:-1]] + [raw.hex()])

    def usb(self, p, line):
        self._usb_fh.write("%.6f %s\n" % (p, line))

    def maybe_flush(self, now):
        if now - self._last_flush >= 1.0:
            self.flush()
            self._last_flush = now

    def flush(self):
        for fh in (self._cmd_fh, self._tel_fh, self._usb_fh):
            try:
                fh.flush()
            except (OSError, ValueError):
                pass

    def write_sidecar(self, data):
        tmp = os.path.join(self.path, "sidecar.json.tmp")
        with io.open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=1, sort_keys=True, default=str))
        os.replace(tmp, os.path.join(self.path, "sidecar.json"))

    def close(self):
        for fh in (self._cmd_fh, self._tel_fh, self._usb_fh):
            try:
                fh.close()
            except (OSError, ValueError):
                pass


def _num(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    return v


def laptop_clock():
    return {"local_iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "utc_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "time_time": time.time(), "perf_counter": time.perf_counter(),
            "tz": time.tzname}


def clock_info():
    """time.get_clock_info() of monotonic and perf_counter (WQ-081): Windows
    Python before 3.13 has monotonic() = GetTickCount64(), 15.625 ms steps;
    the Pi nodes see perf_counter() (live.pi_time_module)."""
    out = {}
    for name in ("monotonic", "perf_counter"):
        try:
            ci = time.get_clock_info(name)
            out[name] = {"implementation": ci.implementation, "resolution": ci.resolution,
                         "monotonic": ci.monotonic, "adjustable": ci.adjustable}
        except Exception as exc:              # pragma: no cover
            out[name] = {"error": repr(exc)}
    return out


def append_index(runs_dir, row):
    """runs/index.csv: one row per run (folder, tag, BLG name, Teensy ms)."""
    path = os.path.join(runs_dir, "index.csv")
    new = not os.path.exists(path)
    with io.open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["folder", "tag_hex", "profile", "blg_name",
                        "teensy_ms_log_open", "teensy_ms_first", "teensy_ms_last",
                        "end_reason", "laptop_start_local"])
        w.writerow(row)


# ── The session ──────────────────────────────────────────────────────────────
class RunSession(object):
    """Runs one CommandStream against the board.

    THREADS (review A1).  The 50 Hz sender is its own thread
    (_sender_loop): it does only stream.step() and link.send() under the
    stream lock, and hands each datagram to the main thread through a queue.
    The main thread does everything that can block - console output (a
    QuickEdit selection in the console window freezes every write), file
    writes, the USB console, the telemetry socket, the keyboard and the safety
    decisions - so none of it can delay a frame.  The safety decisions act on
    the stream under the same lock.  The USB console does all its serial I/O
    on its own reader thread (usb.UsbConsole), so a '#' or 'L' never blocks.

    `link` is a Link; `console` a usb.UsbConsole or None; `keys` has poll()
    returning "stop" or None; `out` prints one line (live updates use
    out_live).  run() returns the result dict and writes the run folder."""

    def __init__(self, stream, link, runs_dir, console=None, keys=None,
                 out=None, out_live=None, run_log=True, rate_every_s=0.0,
                 vbatt_stop_v=VBATT_STOP_V, expect_ip=None, options=None,
                 banner=None, clock=time.perf_counter, require_idle=True,
                 folder_name=None):
        self.stream = stream
        self.link = link
        self.console = console
        self.keys = keys or ConsoleKeys()
        self.out = out or (lambda s: print(s))
        self.out_live = out_live or _console_live
        self.run_log = bool(run_log) and console is not None
        self.rate_every_s = float(rate_every_s or 0.0)
        self.vbatt_stop_v = float(vbatt_stop_v)
        self.options = options or {}
        self.banner = banner
        self.clock = clock
        self.require_idle = bool(require_idle)
        self.tm = TelemetryMonitor(expect_ip)
        self.stats = PacketStats()
        self.folder = RunFolder(runs_dir, stream.profile.key, name=folder_name)
        # WQ-081: stalls.csv (loop and timer gaps over 30 ms, GC collections).
        self.stalls = StallRecorder(self.folder.path, clock=clock)
        self.board_state = None
        self.state_lines = []
        self.rate_lines = []
        self.blg_name = None
        self.blg_closed = None
        self.log_open_teensy_ms = None
        self.sd_notes = []
        self.usb_notes = []
        self.errors = []
        self.idle_reply = None            # the "Idle keys:" line of the pre-run '?'
        self.build_line = None            # the "[BUILD] ..." line of the pre-run '?'
        self.close_requested = False      # set by the console-close handler
        self.done = False
        self.hold_done = threading.Event()   # the SAFE hold has finished (or no run)
        self.results_saved = threading.Event()  # the provisional sidecar is on disk
        self.end_reason = None
        self.t0 = None
        self._lock = threading.RLock()
        self._sent = queue.Queue()
        self._sender_stop = threading.Event()
        self._sender_error = None
        self._vbatt_low_since = None
        self._entered_run = False
        self._idle_after_stop = False
        self._la_before_run = None
        self._first_run_request_t = None
        self._la_valid_seen = False
        self._clock_start = laptop_clock()
        self.emergency_sent = 0
        # Review B7: lines queued before this session belong to no run.
        if console is not None:
            console.drain()

    # -- USB ------------------------------------------------------------------
    def _poll_console(self, now):
        if self.console is None:
            return
        for p, line in self.console.drain():
            self.folder.usb(p, line)
            self._on_line(p, line)
        err = getattr(self.console, "error", None)
        if err and (not self.usb_notes or self.usb_notes[-1] != err):
            self.usb_notes.append(err)        # surfaced, never fatal (review B1)

    def _on_line(self, p, line):
        from . import usb
        m = usb.RE_STATE.search(line)
        if m:
            self.board_state = int(m.group(2))
            self.state_lines.append((p, line))
            if self.board_state == 2:
                self._entered_run = True
            if self.stream.stopped and self.board_state == 1:
                self._idle_after_stop = True
        elif usb.RE_STATE99.search(line):
            if self.board_state != 99:
                self.state_lines.append((p, line))
            self.board_state = 99
        if usb.RE_IDLE_KEYS.search(line):
            self.idle_reply = line
        if usb.RE_BUILD.search(line):
            self.build_line = line
        m = usb.RE_SD_OPEN.search(line)
        if m:
            self.blg_name = m.group(1)
            if self.tm.last is not None:
                self.log_open_teensy_ms = self.tm.last["timestamp_ms"]
        m = usb.RE_SD_CLOSED.search(line)
        if m:
            self.blg_closed = {"name": m.group(1), "records": int(m.group(2)),
                               "dropped": int(m.group(3))}
        if usb.RE_SD_NOCARD.search(line):
            self.sd_notes.append(line)
        if usb.RE_RATE.search(line):
            self.rate_lines.append((p, line))

    def _wait_console(self, pred, timeout):
        end = self.clock() + timeout
        while self.clock() < end:
            self._poll_link(self.clock())
            self._poll_console(self.clock())
            if pred():
                return True
            time.sleep(0.01)
        return pred()

    def check_idle(self, timeout=1.5):
        """Review A9: send '?' and wait for the State-1 "Idle keys:" reply.
        A board in Run, Finish, State 98 or 99 does not print it."""
        self.idle_reply = None
        self.console.send("?")
        return self._wait_console(lambda: self.idle_reply is not None, timeout)

    def _arm_run_log(self):
        """Send 'L' in Idle and wait for "[SD] logging -> RLnnnn.BLG"."""
        self.console.send("L")
        ok = self._wait_console(lambda: self.blg_name is not None or self.sd_notes, 3.0)
        if self.blg_name is None and not self.sd_notes:
            # 'L' closed a Run log left open by an earlier session: re-arm once.
            self._wait_console(lambda: self.blg_closed is not None, 5.0)
            self.blg_closed = None
            self.console.send("L")
            ok = self._wait_console(lambda: self.blg_name is not None or self.sd_notes, 3.0)
        return ok and self.blg_name is not None

    def _close_run_log(self):
        if self.blg_name is None or self.board_state == 99:
            return
        self.console.send("L")
        self._wait_console(lambda: self.blg_closed is not None, 6.0)

    # -- link -----------------------------------------------------------------
    def _poll_link(self, now):
        for data, addr in self.link.recv_all():
            tel = self.tm.feed(data, addr, now)
            if tel is not None and self.t0 is not None:
                self.folder.telemetry(now, now - self.t0, tel, data)

    def _sender_loop(self):
        """The sender thread: frames only.  No console, file or USB I/O."""
        try:
            while not self._sender_stop.is_set():
                self.stalls.tick("sender")
                with self._lock:
                    nxt = self.t0 + self.stream.next_due()
                sleep_until(min(nxt, self.clock() + 0.005), self.clock)
                now = self.clock()
                t = now - self.t0
                with self._lock:
                    pkts = self.stream.step(t)
                for pkt in pkts:
                    ok = self.link.send(pkt)
                    self._sent.put((now, t, pkt, "frame" if ok else "frame-send-failed"))
        except Exception as exc:            # review A2: never die silently
            self._sender_error = "sender thread: %r" % (exc,)
            try:
                self.emergency_safe()
            except Exception:
                pass

    def _drain_sent(self):
        while True:
            try:
                p, t, pkt, kind = self._sent.get_nowait()
            except queue.Empty:
                return
            f = packet_fields(pkt)
            self.folder.command(p, t, pkt, f, kind)
            if kind == "frame" and f is not None:
                self.stats.add(p, f)
                if f["len"] == pi_command.PI_CMD_LA_SIZE and la_valid(f):
                    self._la_valid_seen = True
                if f["mode_cmd"] <= 3 and self._first_run_request_t is None:
                    self._first_run_request_t = t
                    self._la_before_run = self._la_valid_seen

    def emergency_safe(self, count=3):
        """Three 22-byte SAFE datagrams now (Ctrl+C twice, console close, an
        internal error, a run loop that left before its SAFE hold ended).
        Safe to call from any thread: it logs through the sent queue."""
        with self._lock:
            c = self.stream.commander
            pkts = []
            for _ in range(count):
                c.counter = (c.counter + 1) & 0xFFFF
                t = self.clock() - (self.t0 if self.t0 is not None else self.clock())
                pkts.append((t, pi_command.pack_pi_command(
                    int(max(t, 0.0) * 1000.0), c.counter, 0.0, 0.5, 0.0,
                    pi_command.MODE_SAFE, 0)))
        for t, pkt in pkts:
            self.link.send(pkt)
            self.emergency_sent += 1
            self._sent.put((self.clock(), t, pkt, "emergency"))

    def stop(self, t, reason):
        with self._lock:
            self.stream.stop(t, reason)

    def _tick(self, now, t):
        """Called once per main-loop pass (WQ-079: the Idle-rates step's '#'
        keys).  Nothing here for a single run."""
        return None

    # -- live line --------------------------------------------------------------
    def live_text(self, now, t):
        tel = self.tm.last
        st = self.stream.commander.state
        # One console line (<= LIVE_WIDTH characters): v4 telemetry has no
        # motor-current field, so Isrc is the bus-side SOURCE current
        # I_fc + I_batt (the two boost outputs), not the motor current; the
        # state comes from the USB state lines ("?" without USB).
        if tel is None:
            board = "no telemetry"
        else:
            board = ("v=%5.2f Isrc=%4.2fA sh=%4.2f Vb=%4.2f flt=%s"
                     % (tel["v_actual"], tel["I_fc"] + tel["I_batt"],
                        tel["power_share_actual"], tel["V_batt"],
                        wire.fault_names(tel["fault_flags"])))
        w = self.stats.window(now)
        rate = ("%.2fms[%.2f..%.2f]" % (1000 * w[0], 1000 * w[1], 1000 * w[2])) if w else "-"
        state = "?" if self.board_state is None else str(self.board_state)
        cmd = "%s %.2f %.2f" % (wire.MODE_NAMES.get(int(st["mode_cmd"]), "?")[:4],
                                float(st["v_setpoint"]), float(st["power_share_setpoint"]))
        text = ("t=%6.1f st=%s %s | cmd %s | %s tel=%.1fHz%s"
                % (t, state, board, cmd, rate, self.tm.rate_hz(now),
                   " STOP" if self.stream.stopped else ""))
        return text[:LIVE_WIDTH].ljust(LIVE_WIDTH)

    # -- main -------------------------------------------------------------------
    def sidecar(self, results=None):
        prof = self.stream.profile
        return {"format": 1, "tool": "pi_emulator", "version": __version__,
                "run_label": self.folder.label, "run_tag": self.folder.tag,
                "run_tag_hex": "0x%08X" % self.folder.tag,
                "config": self.stream.config(), "options": self.options,
                "firmware_banner": self.banner.as_dict() if self.banner else None,
                "firmware_build_line": self.build_line,
                "laptop": {"clock_at_start": self._clock_start,
                           "python": sys.version, "platform": platform.platform(),
                           "clock_info": clock_info(),
                           "frozen_exe": bool(getattr(sys, "frozen", False))},
                "link": {"teensy": list(self.link.teensy), "bind": list(self.link.bind)},
                "usb": {"connected": self.console is not None,
                        "port": getattr(self.console, "port", None)},
                "profile_title": prof.title,
                "stalls": self.stalls.summary(),
                "results": results}

    def _refuse(self, why):
        self.end_reason = "refused: " + why
        self.out("NOT STARTED: " + why)
        res = {"end_reason": self.end_reason, "stop_reason": None, "packets_sent": 0,
               "packet_rate": {"packets": 0, "verdict": "NO DATA"},
               "valid_33_byte_before_run_request": None, "board_state_final": self.board_state,
               "run_log": {"armed": False, "blg_name": None, "closed": None, "notes": []},
               "rate_lines": [], "folder": self.folder.path}
        self.stalls.close()
        self.folder.write_sidecar(self.sidecar(res))
        self.folder.close()
        self.hold_done.set()
        self.results_saved.set()
        self.done = True
        return res

    def run(self):
        self.folder.write_sidecar(self.sidecar())
        if self.console is not None:
            self._poll_console(self.clock())
            if self.require_idle and not self.check_idle():
                return self._refuse("the board did not answer '?' with the State-1 "
                                    "'Idle keys:' line (not in Idle, or USB not working)")
            if self.run_log:
                if self._arm_run_log():
                    self.out("Run log armed: %s" % self.blg_name)
                else:
                    self.out("WARNING: no Run log opened (%s)"
                             % ("; ".join(self.sd_notes) or "no '[SD] logging' line in 3 s"))
        next_rate = None
        last_live = 0.0
        interrupts = 0
        announced = False
        old_switch = sys.getswitchinterval()
        sender = threading.Thread(target=self._sender_loop, name="pi-emulator-sender")
        sender.daemon = True
        with HiResTimer(), KeepAwake():
            # A short GIL switch interval so the sender gets the interpreter
            # back within 0.5 ms when the main thread runs Python code.
            sys.setswitchinterval(0.0005)
            self.t0 = self.clock()
            self.stalls.start(self.t0)
            sender.start()
            stop_deadline = None
            try:
                while True:
                    try:
                        now = self.clock()
                        self.stalls.tick("main-rx", now=now)
                        t = now - self.t0
                        self._drain_sent()
                        self._poll_link(now)
                        self._poll_console(now)
                        if self.keys.poll() == "stop":
                            self.stop(t, "operator (space/Esc)")
                        if self.close_requested:
                            self.stop(t, "console window closed")
                        if self._sender_error:
                            self.errors.append(self._sender_error)
                            self.end_reason = "stopped: " + self._sender_error
                            break
                        if not self.stream.stopped:
                            with self._lock:
                                self._safety(now, t)
                        if not self.stream.stopped and t >= self.stream.profile.duration_s:
                            self.stop(t, "complete")            # review A8
                        if self.stream.stopped and not announced:
                            announced = True
                            if self.stream.stop_reason != "complete":
                                self.out("\nSTOP at t=%.2f s: %s - sending SAFE (mode 4, v_sp 0)"
                                         % (self.stream.stop_t, self.stream.stop_reason))
                        if self.console is not None and self.rate_every_s > 0:
                            if next_rate is None and self._entered_run:
                                next_rate = now
                            if next_rate is not None and now >= next_rate:
                                self.console.send("#")
                                next_rate = now + self.rate_every_s
                        self._tick(now, t)
                        if self.stream.stopped:
                            if stop_deadline is None:
                                stop_deadline = self.t0 + self.stream.stop_t + STOP_HOLD_MAX_S
                            held = t - self.stream.stop_t
                            if self.board_state == 1:
                                # Already back in Idle (a profile's own SAFE
                                # before its end): the hold has nothing to wait for.
                                self._idle_after_stop = True
                            if now >= stop_deadline or (self._idle_after_stop
                                                        and held >= STOP_HOLD_MIN_S):
                                r = self.stream.stop_reason
                                self.end_reason = "complete" if r == "complete" else "stopped: " + r
                                self.hold_done.set()
                                break
                        if now - last_live >= LIVE_PERIOD_S:
                            last_live = now
                            self.out_live(self.live_text(now, t))
                        self.folder.maybe_flush(now)
                        self.stalls.maybe_flush(now)
                        time.sleep(0.01)
                    except KeyboardInterrupt:
                        try:
                            interrupts += 1
                            t = self.clock() - self.t0
                            if interrupts == 1 and not self.stream.stopped:
                                self.stop(t, "Ctrl+C")
                                self.out("\nCtrl+C: stopping (SAFE frames for up to %.1f s; "
                                         "Ctrl+C again to quit at once)" % STOP_HOLD_MAX_S)
                            else:
                                self.emergency_safe()
                                self.end_reason = "stopped: Ctrl+C twice (SAFE burst sent)"
                                break
                        except KeyboardInterrupt:      # review A2: a third one mid-handler
                            self.emergency_safe()
                            self.end_reason = "stopped: Ctrl+C (SAFE burst sent)"
                            break
                    except Exception as exc:            # review A2
                        self.errors.append(repr(exc))
                        t = self.clock() - self.t0
                        self.stop(t, "internal error: %r" % (exc,))
                        if len(self.errors) > 50:
                            self.end_reason = "stopped: repeated internal errors"
                            break
                        time.sleep(0.01)
            finally:
                self._sender_stop.set()
                try:
                    sender.join(1.0)
                except BaseException:
                    pass
                if not self.hold_done.is_set():
                    try:
                        self.emergency_safe()
                    except BaseException:
                        pass
                    self.hold_done.set()
                sys.setswitchinterval(old_switch)
        try:
            self._drain_sent()
            self.out_live(self.live_text(self.clock(), self.clock() - self.t0))
            self.out("")
            results = self._finish()
        finally:
            self.done = True
        return results

    def _safety(self, now, t):
        tel = self.tm.last
        if tel is not None and int(tel["fault_flags"]) != 0:
            self.stream.stop(t, "S-11 fault_flags=0x%04X (%s)"
                             % (tel["fault_flags"], wire.fault_names(tel["fault_flags"])))
            return
        age = self.tm.age(now)
        if age is None:
            # No telemetry since the run started (a --force or --skip-preflight
            # run): the same S-02 clock, counted from the first frame.
            age = now - self.t0
        if age > wire.TELEMETRY_LOSS_S:
            self.stream.freeze(t)
        elif self.stream.frozen_since is not None:
            self.stream.unfreeze(t)
        self.stream.bridge_tick(t)
        if self.stream.stopped:
            self.stream.stop_reason = "S-02/S-26 telemetry lost > %.0f ms" % (
                1000 * (wire.TELEMETRY_LOSS_S + wire.BRIDGE_SAFE_AGE_S))
            return
        if tel is not None and age <= wire.TELEMETRY_LOSS_S:
            if tel["V_batt"] < self.vbatt_stop_v:
                if self._vbatt_low_since is None:
                    self._vbatt_low_since = now
                elif now - self._vbatt_low_since >= VBATT_STOP_DWELL_S:
                    self.stream.stop(t, "V_batt %.2f V below the %.2f V stop margin"
                                     % (tel["V_batt"], self.vbatt_stop_v))
            else:
                self._vbatt_low_since = None

    def _results(self):
        faults = self.stream.commander.la_faults
        return {
            "end_reason": self.end_reason,
            "stop_reason": self.stream.stop_reason,
            "stop_t_s": self.stream.stop_t,
            "duration_s": self.clock() - self.t0,
            "packets_sent": self.stream.packets,
            "emergency_safe_sent": self.emergency_sent,
            "packet_rate": self.stats.summary(faults),
            "lookahead_summary": self.stream.commander.lookahead_summary(),
            "first_run_request_t_s": self._first_run_request_t,
            "valid_33_byte_before_run_request": self._la_before_run,
            "telemetry": {"packets": self.tm.count, "bad": self.tm.bad,
                          "foreign": self.tm.foreign, "counter_gaps": self.tm.gaps,
                          "teensy_ms_first": self.tm.first_ts,
                          "teensy_ms_last": self.tm.last_ts,
                          "last": self.tm.last},
            "freezes": self.stream.freeze_count,
            "board_state_final": self.board_state,
            "board_entered_run": self._entered_run if self.console is not None else None,
            "board_idle_after_stop": self._idle_after_stop if self.console is not None else None,
            "state_lines": [[p, l] for p, l in self.state_lines],
            "run_log": {"armed": self.run_log, "blg_name": self.blg_name,
                        "teensy_ms_at_open": self.log_open_teensy_ms,
                        "closed": self.blg_closed, "notes": self.sd_notes},
            "rate_lines": [[p, l] for p, l in self.rate_lines],
            "idle_reply": self.idle_reply,
            "usb_notes": self.usb_notes,
            "errors": self.errors,
            "laptop_clock_at_end": laptop_clock(),
        }

    def _finish(self):
        # Review A4: a provisional sidecar first, so a window close during the
        # Run-log close still leaves the run's results on disk.
        self.folder.write_sidecar(self.sidecar(self._results()))
        self.folder.flush()
        self.stalls.flush()
        self.results_saved.set()
        if self.console is not None:
            self._wait_console(lambda: self.board_state in (1, 99), 2.0)
            if self.run_log:
                self._close_run_log()
            if self.rate_every_s > 0 and self.board_state == 1:
                self.console.send("#")
                self._wait_console(lambda: False, 0.3)
            self._poll_console(self.clock())
        self._drain_sent()
        self.stalls.close()
        res = self._results()
        self.folder.write_sidecar(self.sidecar(res))
        self.folder.flush()
        self.folder.close()
        try:
            append_index(os.path.dirname(self.folder.path),
                         [self.folder.label, "0x%08X" % self.folder.tag,
                          self.stream.profile.key, self.blg_name or "",
                          self.log_open_teensy_ms if self.log_open_teensy_ms is not None else "",
                          self.tm.first_ts if self.tm.first_ts is not None else "",
                          self.tm.last_ts if self.tm.last_ts is not None else "",
                          self.end_reason, self._clock_start["local_iso"]])
        except OSError:
            pass
        res["folder"] = self.folder.path
        return res
