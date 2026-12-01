"""A fake Teensy on localhost for the emulator's tests and self-test (WQ-076).

It models only what the emulator can observe of fw v39 (read from
teensy_controller.ino, never copied as code):
  * processPiCommandPacket(): dispatch by length (22 / 33 B), sync 0xBB, XOR
    span, look-ahead valid when N == 2 and both slots finite
    (driveFfLa_laSeen latched), mode <= 3 in Idle -> Run, mode 4 in Run ->
    Finish; Finish -> Idle on the next tick;
  * checkPiWatchdog(): > 500 ms without a command in States 2/3 latches
    FAULT_PI_TIMEOUT (0x0010 | 0x8000) and State 99;
  * sendTelemetry(): 58 B every 21 ms to the Pi address, fault_flags latched;
  * the USB console lines the emulator parses (state lines, 'L' Run log,
    '#' rate line, the boot banner).
It is NOT a plant model: v_actual follows the setpoint with a 0.3 s lag in Run.
"""

import math
import socket
import struct
import threading
import time

try:
    import queue
except ImportError:                     # pragma: no cover
    import Queue as queue               # noqa: N813

from . import wire

PI_CMD_SIZE, PI_CMD_LA_SIZE = 22, 33


class FakeConsole(object):
    """The transport UsbConsole reads: read() / write() / close()."""

    def __init__(self, teensy):
        self.teensy = teensy
        self.outq = queue.Queue()
        self.closed = False

    def emit(self, line):
        self.outq.put((line + "\r\n").encode("utf-8"))

    def read(self):
        if self.closed:
            raise OSError("closed")
        try:
            return self.outq.get(timeout=0.02)
        except queue.Empty:
            return b""

    def write(self, data):
        for ch in data.decode("ascii", "replace"):
            self.teensy.key(ch)
        return len(data)

    def close(self):
        self.closed = True


class FakeTeensy(object):
    def __init__(self, telemetry_dest, bind=("127.0.0.1", 0), v_batt=8.0,
                 v_bus=15.9, fw=39, bench_test=1, telemetry=True,
                 blg_index=7, build_line=True, use_drive_feedforward=1, sd_card=True,
                 rate_key=True):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(bind)
        self.sock.setblocking(False)
        self.addr = self.sock.getsockname()
        self.dest = telemetry_dest
        self.v_batt = v_batt
        self.v_bus = v_bus
        self.fw = fw
        self.bench_test = bench_test
        self.telemetry_on = telemetry
        self.build_line = build_line
        self.use_drive_feedforward = use_drive_feedforward
        self.sd_card = sd_card          # False: 'L' answers "[SD] no card"
        self.rate_key = rate_key        # False: a build without the WQ-074 '#' key
        self.state = 1
        self.v_setpoint = 0.0
        self.share = 0.5
        self.mode = 4
        self.v_actual = 0.0
        self.la_seen = False
        self.la_seen_at_run_entry = []
        self.ever = False
        self.last_rx = None
        self.fault_latched = 0
        self.error_code = 0
        self.error_source = 0
        self.change_to_run = False
        self.change_to_fin = False
        self.packets = []           # (perf, bytes)
        self.bad_packets = 0
        self.states = [(time.perf_counter(), 1)]
        self.run_log_open = False
        self.run_log_close_pending = False
        self.blg_index = blg_index
        self.blg_open_ms = None
        self.console = FakeConsole(self)
        self._t_boot = time.perf_counter()
        self._ctr = 0
        self._last_send = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="fake-teensy")
        self._thread.daemon = True

    # -- lifecycle ---------------------------------------------------------
    def start(self, banner=True):
        if banner:
            self.boot_banner()
        self._thread.start()
        return self

    def close(self):
        self._stop.set()
        self._thread.join(1.0)
        self.sock.close()

    def millis(self):
        return int((time.perf_counter() - self._t_boot) * 1000.0)

    def boot_banner(self):
        self.console.emit("[BOOT] DC balancer firmware v%d (BENCH_TEST=%d)" % (self.fw, self.bench_test))
        self.console.emit("[BOOT] FC_CHARGE_ALLOWED=0  (regen only: motor -> battery)")
        self.console.emit("Teensy FCHEV ready | IP=192.168.1.50 | Listening on port 5001")

    # -- fault injection ---------------------------------------------------
    def inject_fault(self, bit=0x0001, code=0x01):
        self.fault_latched = (bit | 0x8000) & 0xFFFF
        self.error_code = code
        self.error_source = self.state
        self._set_state(99)
        self.console.emit("[STATE 99] error_code=0x%X (FAKE)  fault_flags=0x%X" % (code, bit))

    def reboot(self):
        """The operator's reboot after a latched fault (WQ-079 plan retry): a
        power cycle clears the latch and returns to State 1 (Idle); an open
        Run log is lost with the power (fw v39 has no close on reset), and the
        card's next file name follows."""
        self.fault_latched = 0
        self.error_code = 0
        self.error_source = 0
        self.change_to_run = self.change_to_fin = False
        if self.run_log_open:
            self.blg_index += 1
        self.run_log_open = False
        self.run_log_close_pending = False
        self.la_seen = False
        self.ever = False
        self.v_setpoint = 0.0
        self._t_boot = time.perf_counter()
        self._set_state(1)
        self.boot_banner()

    # -- console keys --------------------------------------------------------
    def key(self, ch):
        if ch in ("L", "l") and self.state in (2, 3) and self.run_log_open:
            self.console.emit("Run log: close requested (drains, then closes in Idle)")
            self.run_log_close_pending = True
        elif ch in ("L", "l") and self.state == 1 and not self.sd_card:
            self.console.emit("[SD] no card - logging disabled")
        elif ch in ("L", "l") and self.state == 1:
            if self.run_log_open:
                self.console.emit("Run log: close requested (drains, then closes in Idle)")
                self._close_log()
            else:
                self.console.emit("Run log: armed (opens now; 'L' again in Idle closes it)")
                self.run_log_open = True
                self.blg_open_ms = self.millis()
                self.console.emit("[SD] logging -> RL%04d.BLG" % self.blg_index)
        elif ch == "#" and self.state in (1, 2, 3) and self.rate_key:
            self.console.emit("rate: dt=1000000us loops=336700 share=1000 drive=500 | "
                              "loop=336700.00Hz share=1000.00Hz drive=500.00Hz")
        elif ch == "?" and self.state == 1:
            if self.build_line:       # WQ-078 Build Line Key (the current bench image)
                self.console.emit("[BUILD] fw=%d BENCH_TEST=%d HIL_SIM=0 USE_ETHERNET=1 "
                                  "USE_DRIVE_FEEDFORWARD=%d FC_CHARGE_ALLOWED=0"
                                  % (self.fw, self.bench_test, self.use_drive_feedforward))
            self.console.emit("Idle keys: T = State 98 (TEST) | S = 1 Hz sensor stream on/off | "
                              "L = Run log on/off (RLnnnn.BLG, samples Idle/Run/Finish) | "
                              "# = loop/share/drive rates since the last # (also in Run) | ? = this list")

    def _close_log(self):
        self.run_log_open = False
        self.console.emit("[SD] closed: RL%04d.BLG 12345 records, 0 dropped" % self.blg_index)
        self.blg_index += 1          # the next open takes the card's next free name

    # -- the firmware's packet parse -----------------------------------------
    def _process(self, data):
        n = len(data)
        if n not in (PI_CMD_SIZE, PI_CMD_LA_SIZE) or data[0] != 0xBB:
            self.bad_packets += 1
            return
        if wire.xor_span(data[1:n - 1]) != data[n - 1]:
            self.bad_packets += 1
            return
        v, sh, ch = struct.unpack_from("<fff", data, 7)
        if math.isfinite(v):
            self.v_setpoint = max(-20.0, min(20.0, v))
        if math.isfinite(sh):
            self.share = max(0.0, min(1.0, sh))
        self.mode = data[19]
        if n == PI_CMD_LA_SIZE:
            la_n = data[21]
            v1, v2 = struct.unpack_from("<ff", data, 24)
            if la_n == 2 and math.isfinite(v1) and math.isfinite(v2):
                self.la_seen = True
        self.last_rx = time.perf_counter()
        self.ever = True
        if self.mode <= 3 and self.state == 1:
            self.change_to_run = True
        if self.mode == 4 and self.state == 2:
            self.change_to_fin = True

    def _set_state(self, s):
        self.state = s
        self.states.append((time.perf_counter(), s))

    def _loop(self):
        while not self._stop.is_set():
            now = time.perf_counter()
            while True:
                try:
                    data, _ = self.sock.recvfrom(256)
                except (BlockingIOError, InterruptedError, OSError):
                    break
                self.packets.append((now, data))
                self._process(data)
            # watchdog (States 2/3, after the first packet)
            if self.state in (2, 3) and self.ever and now - self.last_rx > 0.5:
                self.fault_latched = 0x8010
                self.error_code = 0x05
                self.error_source = self.state
                self._set_state(99)
                self.console.emit("Pi timeout - entering error state")
            if self.state == 1 and self.change_to_run:
                self.change_to_run = False
                self.v_setpoint = 0.0
                self.la_seen_at_run_entry.append(self.la_seen)
                self.console.emit("State 1 -> State 2 (RUN)")
                self._set_state(2)
            elif self.state == 2 and self.change_to_fin:
                self.change_to_fin = False
                self.console.emit("State 2 -> State 3 (FINISH)")
                self._set_state(3)
            elif self.state == 3:
                self.console.emit("State 3 -> State 1 (IDLE)")
                self._set_state(1)
                if self.run_log_close_pending:
                    self.run_log_close_pending = False
                    self._close_log()
            target = self.v_setpoint if self.state == 2 else 0.0
            self.v_actual += (target - self.v_actual) * (0.001 / 0.3)
            if self.telemetry_on and now - self._last_send >= 0.021:
                self._last_send = now
                self._send_telemetry()
            time.sleep(0.001)

    def _send_telemetry(self):
        i_src = abs(self.v_actual) * 0.4 if self.state == 2 else 0.05
        fields = {"timestamp_ms": self.millis() & 0xFFFFFFFF, "pkt_counter": self._ctr & 0xFFFF,
                  "v_actual": self.v_actual, "V_batt": self.v_batt, "I_batt": i_src * 0.5,
                  "I_charge": 0.0, "V_fc": 11.0, "I_fc": i_src * 0.5, "V_bus": self.v_bus,
                  "V_rgn": self.v_bus, "V_chg": 0.0, "power_share_actual": 0.5,
                  "droop_fc_q16": 0, "droop_bt_q16": 0, "charger_status": 0,
                  "switch_state": 0x27 if self.state != 99 else 0,
                  "fault_flags": self.fault_latched, "error_code": self.error_code,
                  "error_source_state": self.error_source}
        self._ctr += 1
        try:
            self.sock.sendto(wire.encode_telemetry(fields), self.dest)
        except OSError:
            pass

    # -- test helpers ----------------------------------------------------------
    def wait_state(self, s, timeout=3.0):
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            if self.state == s:
                return True
            time.sleep(0.005)
        return self.state == s
