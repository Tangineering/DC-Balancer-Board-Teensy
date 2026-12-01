"""Preflight checks of the laptop Pi emulator (WQ-076).

Each check returns (name, status, detail) with status PASS, WARN or FAIL.  A
FAIL blocks the run; a WARN is shown and the operator may go on.  The checks
run before the menu and again before each run (review A9).

  link        the telemetry socket bound on 192.168.1.100:5000.  The bind
              fails when the address is not on an adapter that is up, which
              is the "Ethernet cable not connected / static address not set"
              case.
  subnet      192.168.1.0/24 on one interface only (review A6): a second one
              (Wi-Fi, a lab LAN) can take the Teensy's traffic.
  telemetry   valid 58-byte telemetry from 192.168.1.50 at about 47.6 Hz
              (the firmware sends one packet per 21 ms or more: loop() gate
              millis() - lastSend > 20; signal table Packet A).
  firmware    PRIMARY: the WQ-078 "[BUILD] fw=.. BENCH_TEST=.. HIL_SIM=..
              USE_ETHERNET=.. USE_DRIVE_FEEDFORWARD=.. FC_CHARGE_ALLOWED=.."
              line that the State-1 '?' reply starts with on the current bench
              image.  Expected: fw=39, BENCH_TEST=1, HIL_SIM=0, USE_ETHERNET=1;
              fw=1039 (the USE_DRIVE_FEEDFORWARD 0 build) is allowed with a WARN.
              SECONDARY: the USB boot banner (seen only when the emulator was
              running before the Teensy booted).  No [BUILD] line -> WARN
              "flash the current main bench build".
  V_batt      at or above the stop margin (7.6 V): the pack does not charge on
              this bench.
  V_bus       at or above V_BUS_CHARGED_THRESH (13.5 V): doState2() refuses
              MOT_PWR from a bus that is not in regulation and latches
              FAULT_MOT_HOTPLUG (.ino assertMotPwrEnable()).  On a BENCH_TEST 1
              board, bring the bus up with the State-98 'G' bring-up first.
  faults      telemetry fault_flags 0 (latched faults only since fw v39).
"""

import socket
import time

from . import wire

TELEMETRY_RATE_MIN_HZ = 40.0
TELEMETRY_RATE_MAX_HZ = 52.0
V_BUS_CHARGED_THRESH = 13.5      # .ino V_BUS_CHARGED_THRESH (signal table S-07)
FW_BENCH = 39
FW_FF_OFF = 1039                 # FW_VERSION_LOGGED of the USE_DRIVE_FEEDFORWARD 0 build
BENCH_SUBNET = "192.168.1."

FIREWALL_HINT = ("If Windows once asked about network access and Cancel was clicked, it "
                 "made a BLOCK rule for this program: run laptop_setup.ps1 again (it "
                 "removes block rules and adds allow rules for PiEmulator.exe and Python).")


def local_ipv4():
    """The laptop's IPv4 addresses (stdlib; one per address, not per adapter)."""
    out = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            out.add(info[4][0])
    except OSError:
        pass
    return sorted(out)


def check_subnet(addrs=None):
    addrs = local_ipv4() if addrs is None else addrs
    on = [a for a in addrs if a.startswith(BENCH_SUBNET)]
    if len(on) > 1:
        return ("subnet", "WARN", "192.168.1.0/24 is on more than one address (%s): "
                "disconnect the other network (Wi-Fi, LAN) during a run" % ", ".join(on))
    return ("subnet", "PASS", ", ".join(on) or "no 192.168.1.x address seen by the resolver")


def collect_telemetry(link, monitor, seconds=2.0, clock=time.perf_counter):
    end = clock() + seconds
    while clock() < end:
        now = clock()
        for data, addr in link.recv_all():
            monitor.feed(data, addr, now)
        time.sleep(0.002)


def firmware_check(console, expect_bench_test=1, wait_s=1.5, clock=time.perf_counter):
    """Send '?' and judge the [BUILD] line (primary) or the boot banner."""
    if console is None:
        return ("firmware", "WARN", "no Teensy USB port: firmware version, flags, Idle "
                "state and the Run log are not checked")
    if not console.connected:
        return ("firmware", "WARN", "Teensy USB port %s is gone (%s); it reopens by itself "
                "when the Teensy is back" % (console.port, console.error))
    seen = {"idle": None, "build": None}
    # The reply lines go to console.lines, which the caller may also read; the
    # banner object records the [BUILD] line on the reader thread.
    before = console.banner.build_line
    console.banner.build = None
    console.banner.build_line = None
    console.banner.idle_keys_line = None
    console.send("?")
    end = clock() + wait_s
    while clock() < end:
        b = console.banner
        if b.idle_keys_line is not None:
            seen["idle"] = b.idle_keys_line
            seen["build"] = b.build
            break
        time.sleep(0.02)
    if seen["idle"] is None and before is not None:
        console.banner.build_line = before
    expect = int(expect_bench_test) if expect_bench_test is not None else None

    def judge(fw, bench, hil, eth, src):
        probs, warns = [], []
        if fw == FW_FF_OFF:
            warns.append("fw=1039 is the FF-off build (USE_DRIVE_FEEDFORWARD 0)")
        elif fw != FW_BENCH:
            probs.append("fw=%s (expected 39)" % fw)
        if hil == 1:
            probs.append("HIL_SIM=1 (never on the bench)")
        if eth == 0:
            probs.append("USE_ETHERNET=0 (no Pi link)")
        if expect is not None and bench is not None and bench != expect:
            probs.append("BENCH_TEST=%s (expected %s)" % (bench, expect))
        detail = "%s: fw=%s BENCH_TEST=%s HIL_SIM=%s USE_ETHERNET=%s" % (src, fw, bench, hil, eth)
        if probs:
            return ("firmware", "FAIL", detail + ": " + "; ".join(probs + warns))
        if warns:
            return ("firmware", "WARN", detail + ": " + "; ".join(warns))
        return None, detail

    if seen["build"] is not None:
        b = seen["build"]
        r = judge(b["fw"], b["bench_test"], b["hil_sim"], b["use_ethernet"], "[BUILD] line")
        if r[0] == "firmware":
            return r
        return ("firmware", "PASS", r[1] + " USE_DRIVE_FEEDFORWARD=%d" % b["use_drive_feedforward"])
    bn = console.banner
    if seen["idle"] is None:
        return ("firmware", "WARN",
                "the board did not answer '?' with the State-1 'Idle keys:' line on %s. "
                "Start the emulator first, then power or reset the Teensy; or bring the "
                "board to Idle (State 1), then press R." % console.port)
    if bn.seen:
        r = judge(bn.fw_version_logged, bn.bench_test, bn.hil_sim, bn.use_ethernet, "boot banner")
        if r[0] == "firmware" and r[1] == "FAIL":
            return r
        return ("firmware", "WARN", "no [BUILD] line in the '?' reply: flash the current main "
                "bench build (WQ-078). Boot banner: %s" % (r[1] if r[0] is None else r[2]))
    return ("firmware", "WARN", "no [BUILD] line in the '?' reply: flash the current main bench "
            "build (WQ-078). Boot banner not seen either (start the emulator before you power "
            "or reset the Teensy).")


def run_checks(link, monitor, console=None, expect_bench_test=1,
               vbatt_min=7.6, seconds=2.0, clock=time.perf_counter,
               check_firmware=True, local_addrs=None):
    checks = [check_subnet(local_addrs)]
    collect_telemetry(link, monitor, seconds, clock)
    now = clock()
    rate = monitor.rate_hz(now, window=seconds)
    tel = monitor.last
    if monitor.count == 0:
        hint = (" %d packets from another address were ignored." % monitor.foreign
                if monitor.foreign else "")
        checks.append(("telemetry", "FAIL",
                       "no valid telemetry in %.1f s.%s Check the cable, that the "
                       "board was powered AFTER the cable was connected, the "
                       "firewall (UDP 5000 inbound), and a USE_ETHERNET 1 build. %s"
                       % (seconds, hint, FIREWALL_HINT)))
    elif TELEMETRY_RATE_MIN_HZ <= rate <= TELEMETRY_RATE_MAX_HZ:
        checks.append(("telemetry", "PASS", "%.1f Hz (%d packets, %d bad, %d counter gaps)"
                       % (rate, monitor.count, monitor.bad, monitor.gaps)))
    else:
        checks.append(("telemetry", "WARN", "%.1f Hz, expected about 47.6 Hz" % rate))
    if check_firmware:
        checks.append(firmware_check(console, expect_bench_test, clock=clock))
    if tel is not None:
        vb = tel["V_batt"]
        checks.append(("V_batt", "PASS" if vb >= vbatt_min else "FAIL",
                       "%.2f V (stop margin %.2f V)" % (vb, vbatt_min)))
        vbus = tel["V_bus"]
        checks.append(("V_bus", "PASS" if vbus >= V_BUS_CHARGED_THRESH else "FAIL",
                       "%.2f V%s" % (vbus, "" if vbus >= V_BUS_CHARGED_THRESH else
                                     " (< 13.5 V: Run would latch MOT_HOTPLUG; on a "
                                     "BENCH_TEST 1 board do the State-98 'G' bring-up, "
                                     "then 'Q')")))
        ff = int(tel["fault_flags"])
        checks.append(("faults", "PASS" if ff == 0 else "FAIL",
                       "fault_flags 0x%04X (%s), error_code 0x%02X"
                       % (ff, wire.fault_names(ff), tel["error_code"])))
    return checks


def telemetry_failed(checks):
    return any(c[0] == "telemetry" and c[1] == "FAIL" for c in checks)


def verdict(checks):
    s = [c[1] for c in checks]
    if "FAIL" in s:
        return "FAIL"
    if "WARN" in s:
        return "WARN"
    return "PASS"


def format_checks(checks):
    return "\n".join("  %-10s %-4s  %s" % c for c in checks)
