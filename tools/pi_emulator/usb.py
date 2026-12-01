"""The Teensy USB serial console for the laptop Pi emulator (WQ-076).

Stdlib only (ctypes on Windows, termios elsewhere) so the fallback script runs
on a bare Python 3.8.  What the emulator reads and sends, all taken from
teensy_controller/teensy_controller.ino fw v39 (read-only here):

  boot banner (setup()):
      "[BOOT] DC balancer firmware v<FW_VERSION_LOGGED> (BENCH_TEST=<0|1>)"
      "*  HIL_SIM=1 - SENSORS ARE SIMULATED ..."           (HIL_SIM 1 only)
      "Teensy FCHEV ready | IP=192.168.1.50 | Listening on port 5001"   (USE_ETHERNET 1)
      "Teensy FCHEV ready | BENCH MODE (no Ethernet/Pi) | USB serial only" (USE_ETHERNET 0)
    FW_VERSION_LOGGED is 39, or 1039 on the USE_DRIVE_FEEDFORWARD 0 build.
  state lines: "State 1 -> State 2 (RUN)", "State 2 -> State 3 (FINISH)",
      "State 3 -> State 1 (IDLE)", "[STATE 99] error_code=0x.."
  Idle key 'L' (WQ-068): "Run log: armed (opens now; 'L' again in Idle closes it)",
      then "[SD] logging -> RLnnnn.BLG"; again in Idle: "Run log: close
      requested (drains, then closes in Idle)", then "[SD] closed: RLnnnn.BLG
      <n> records, <d> dropped"; "[SD] no card - logging disabled" without a card.
  key '#' (WQ-074, States 1-3): "rate: dt=<us>us loops=.. share=.. drive=.. |
      loop=..Hz share=..Hz drive=..Hz".
  key '?' (Idle): "Idle keys: T = State 98 (TEST) | ... | # = ... | ? = this list".
"""

import os
import re
import sys
import threading
import time

try:
    import queue
except ImportError:                     # pragma: no cover
    import Queue as queue               # noqa: N813

TEENSY_VID = "16C0"     # PJRC

RE_BOOT = re.compile(r"\[BOOT\] DC balancer firmware v(\d+) \(BENCH_TEST=(\d)\)")
RE_HIL = re.compile(r"HIL_SIM=1")
RE_READY_ETH = re.compile(r"Teensy FCHEV ready \| IP=([0-9.]+)")
RE_READY_NOETH = re.compile(r"Teensy FCHEV ready \| BENCH MODE")
RE_STATE = re.compile(r"State (\d+) -> State (\d+)")
RE_STATE99 = re.compile(r"\[STATE 99\]")
RE_SD_OPEN = re.compile(r"\[SD\] logging -> ([A-Z]{2}\d{4}\.BLG)")
RE_SD_CLOSED = re.compile(r"\[SD\] closed: ([A-Z]{2}\d{4}\.BLG) (\d+) records, (\d+) dropped")
RE_SD_NOCARD = re.compile(r"\[SD\] no card")
RE_RATE = re.compile(r"^rate: dt=")
RE_RUNLOG = re.compile(r"^Run log: (armed|close requested|disarmed)")
RE_IDLE_KEYS = re.compile(r"^Idle keys:")


class Banner(object):
    """What the boot banner said (None = not seen)."""

    def __init__(self):
        self.fw_version_logged = None
        self.bench_test = None
        self.hil_sim = None
        self.use_ethernet = None
        self.ip = None
        self.lines = []
        self.idle_keys_line = None

    def feed(self, line):
        m = RE_BOOT.search(line)
        if m:
            self.fw_version_logged = int(m.group(1))
            self.bench_test = int(m.group(2))
            self.hil_sim = 0          # until a HIL line follows
            self.lines = [line]
            return
        if self.fw_version_logged is not None and self.use_ethernet is None:
            self.lines.append(line)
            if RE_HIL.search(line):
                self.hil_sim = 1
            m = RE_READY_ETH.search(line)
            if m:
                self.use_ethernet = 1
                self.ip = m.group(1)
            elif RE_READY_NOETH.search(line):
                self.use_ethernet = 0
        if RE_IDLE_KEYS.search(line):
            self.idle_keys_line = line

    @property
    def seen(self):
        return self.fw_version_logged is not None

    @property
    def complete(self):
        return self.seen and self.use_ethernet is not None

    def fw_version(self):
        if self.fw_version_logged is None:
            return None
        return self.fw_version_logged % 1000 if self.fw_version_logged >= 1000 else self.fw_version_logged

    def ff_off_build(self):
        return self.fw_version_logged is not None and self.fw_version_logged >= 1000

    def as_dict(self):
        return {"seen": self.seen, "fw_version_logged": self.fw_version_logged,
                "fw_version": self.fw_version(), "ff_off_build": self.ff_off_build(),
                "bench_test": self.bench_test, "hil_sim": self.hil_sim,
                "use_ethernet": self.use_ethernet, "ip": self.ip,
                "lines": list(self.lines)}


# ── Port discovery (Windows registry, stdlib winreg) ────────────────────────
def list_ports():
    """[(port, is_teensy)] of the COM ports present now."""
    if os.name != "nt":
        import glob
        return [(p, "ACM" in p) for p in sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))]
    import winreg
    present = []
    try:
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
        i = 0
        while True:
            try:
                _name, val, _t = winreg.EnumValue(k, i)
            except OSError:
                break
            present.append(str(val))
            i += 1
    except OSError:
        return []
    teensy = set()
    try:
        usb = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB")
        i = 0
        while True:
            try:
                dev = winreg.EnumKey(usb, i)
            except OSError:
                break
            i += 1
            if not dev.upper().startswith("VID_" + TEENSY_VID):
                continue
            dk = winreg.OpenKey(usb, dev)
            j = 0
            while True:
                try:
                    inst = winreg.EnumKey(dk, j)
                except OSError:
                    break
                j += 1
                try:
                    pk = winreg.OpenKey(dk, inst + r"\Device Parameters")
                    teensy.add(str(winreg.QueryValueEx(pk, "PortName")[0]).upper())
                except OSError:
                    pass
    except OSError:
        pass
    return [(p, p.upper() in teensy) for p in sorted(present)]


def find_teensy_port():
    ports = list_ports()
    t = [p for p, is_t in ports if is_t]
    if len(t) == 1:
        return t[0]
    return None


# ── Serial transports ────────────────────────────────────────────────────────
class WinSerial(object):
    """Minimal Win32 serial port: CreateFileW + DCB + COMMTIMEOUTS (ctypes)."""

    def __init__(self, port, read_timeout_ms=100):
        import ctypes
        from ctypes import wintypes
        self._ct = ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32 = k32
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.HANDLE]
        path = port if port.startswith("\\\\.\\") else "\\\\.\\" + port
        GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING = 0x80000000, 0x40000000, 3
        h = k32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 0, None, OPEN_EXISTING, 0, None)
        if h is None or h == wintypes.HANDLE(-1).value:
            raise OSError("cannot open %s (WinError %d)" % (port, ctypes.get_last_error()))
        self._h = h

        class DCB(ctypes.Structure):
            _fields_ = [("DCBlength", wintypes.DWORD), ("BaudRate", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("wReserved", wintypes.WORD),
                        ("XonLim", wintypes.WORD), ("XoffLim", wintypes.WORD),
                        ("ByteSize", ctypes.c_ubyte), ("Parity", ctypes.c_ubyte),
                        ("StopBits", ctypes.c_ubyte), ("XonChar", ctypes.c_char),
                        ("XoffChar", ctypes.c_char), ("ErrorChar", ctypes.c_char),
                        ("EofChar", ctypes.c_char), ("EvtChar", ctypes.c_char),
                        ("wReserved1", wintypes.WORD)]

        class COMMTIMEOUTS(ctypes.Structure):
            _fields_ = [("ReadIntervalTimeout", wintypes.DWORD),
                        ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
                        ("ReadTotalTimeoutConstant", wintypes.DWORD),
                        ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
                        ("WriteTotalTimeoutConstant", wintypes.DWORD)]
        dcb = DCB()
        dcb.DCBlength = ctypes.sizeof(DCB)
        k32.GetCommState(h, ctypes.byref(dcb))
        # USB CDC ignores the rate; DTR on is what the Teensy reads as "port open".
        k32.BuildCommDCBW("baud=115200 parity=N data=8 stop=1 dtr=on rts=on", ctypes.byref(dcb))
        k32.SetCommState(h, ctypes.byref(dcb))
        to = COMMTIMEOUTS(0xFFFFFFFF, 0xFFFFFFFF, int(read_timeout_ms), 0, 500)
        k32.SetCommTimeouts(h, ctypes.byref(to))
        k32.EscapeCommFunction(h, 5)     # SETDTR
        self._buf = ctypes.create_string_buffer(4096)
        self._n = wintypes.DWORD()

    def read(self):
        """Bytes available within the read timeout (b"" on a timeout)."""
        ok = self._k32.ReadFile(self._h, self._buf, 4096, self._ct.byref(self._n), None)
        if not ok:
            raise OSError("serial read failed (WinError %d)" % self._ct.get_last_error())
        return self._buf.raw[:self._n.value]

    def write(self, data):
        n = self._ct.c_ulong()
        ok = self._k32.WriteFile(self._h, data, len(data), self._ct.byref(n), None)
        if not ok:
            raise OSError("serial write failed (WinError %d)" % self._ct.get_last_error())
        return n.value

    def close(self):
        if self._h is not None:
            self._k32.CloseHandle(self._h)
            self._h = None


class PosixSerial(object):                                  # pragma: no cover
    def __init__(self, port, read_timeout_ms=100):
        import termios
        import tty
        self._fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self._fd)
        attrs = termios.tcgetattr(self._fd)
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = max(1, int(read_timeout_ms / 100))
        termios.tcsetattr(self._fd, termios.TCSANOW, attrs)

    def read(self):
        return os.read(self._fd, 4096)

    def write(self, data):
        return os.write(self._fd, data)

    def close(self):
        os.close(self._fd)


def open_serial(port):
    return WinSerial(port) if os.name == "nt" else PosixSerial(port)


class UsbConsole(object):
    """Reads the Teensy console on a thread; lines arrive in `lines` as
    (time.perf_counter(), text).  `transport` has read() / write() / close()."""

    def __init__(self, transport, port_name="?"):
        self.transport = transport
        self.port = port_name
        self.lines = queue.Queue()
        self.banner = Banner()
        self.error = None
        self._stop = threading.Event()
        self._wlock = threading.Lock()
        self._thread = threading.Thread(target=self._reader, name="usb-reader")
        self._thread.daemon = True
        self._thread.start()

    def _reader(self):
        buf = b""
        while not self._stop.is_set():
            try:
                data = self.transport.read()
            except Exception as exc:          # the cable was pulled
                self.error = str(exc)
                return
            if not data:
                continue
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.rstrip(b"\r").decode("utf-8", "replace")
                self.banner.feed(line)
                self.lines.put((time.perf_counter(), line))

    def send(self, text):
        data = text.encode("ascii") if isinstance(text, str) else text
        with self._wlock:
            self.transport.write(data)

    def drain(self):
        out = []
        while True:
            try:
                out.append(self.lines.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self._stop.set()
        try:
            self.transport.close()
        except Exception:
            pass
        self._thread.join(0.5)
