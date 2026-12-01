"""Preflight checks of the laptop Pi emulator (WQ-076).

Each check returns (name, status, detail) with status PASS, WARN or FAIL.  A
FAIL blocks the run; a WARN is shown and the operator may go on.

  link        the telemetry socket bound on 192.168.1.100:5000.  The bind
              fails when the address is not on an adapter that is up, which
              is the "Ethernet cable not connected / static address not set"
              case.
  telemetry   valid 58-byte telemetry from 192.168.1.50 at about 47.6 Hz
              (the firmware sends one packet per 21 ms or more: loop() gate
              millis() - lastSend > 20; signal table Packet A).
  firmware    the USB boot banner: FW_VERSION_LOGGED 39 (1039 = the
              USE_DRIVE_FEEDFORWARD 0 build), HIL_SIM 0, USE_ETHERNET 1 and the
              expected BENCH_TEST.  A wrong flash shows here before any run.
  V_batt      at or above the stop margin (7.6 V): the pack does not charge on
              this bench.
  V_bus       at or above V_BUS_CHARGED_THRESH (13.5 V): doState2() refuses
              MOT_PWR from a bus that is not in regulation and latches
              FAULT_MOT_HOTPLUG (.ino assertMotPwrEnable()).  On a BENCH_TEST 1
              board, bring the bus up with the State-98 'G' bring-up first.
  faults      telemetry fault_flags 0 (latched faults only since fw v39).
"""

import time

from . import wire

TELEMETRY_RATE_MIN_HZ = 40.0
TELEMETRY_RATE_MAX_HZ = 52.0
V_BUS_CHARGED_THRESH = 13.5      # .ino V_BUS_CHARGED_THRESH (signal table S-07)
VALID_FW = (39, 1039)


def check_link(link_factory):
    """(link or None, check)."""
    try:
        link = link_factory()
    except OSError as exc:
        return None, ("link", "FAIL",
                      "cannot bind the telemetry port (%s). Connect the Ethernet "
                      "cable, check that the adapter has the static address "
                      "192.168.1.100 (run the setup script once), and close any "
                      "other program on UDP 5000." % exc)
    return link, ("link", "PASS", "listening on %s:%d" % link.bind)


def collect_telemetry(link, monitor, seconds=2.0, clock=time.perf_counter):
    end = clock() + seconds
    while clock() < end:
        now = clock()
        for data, addr in link.recv_all():
            monitor.feed(data, addr, now)
        time.sleep(0.002)


def run_checks(link, monitor, console=None, expect_bench_test=1,
               vbatt_min=7.6, seconds=2.0, clock=time.perf_counter,
               banner_wait_s=1.0):
    checks = []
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
                       "firewall rule for UDP 5000, and a USE_ETHERNET 1 build."
                       % (seconds, hint)))
    elif TELEMETRY_RATE_MIN_HZ <= rate <= TELEMETRY_RATE_MAX_HZ:
        checks.append(("telemetry", "PASS", "%.1f Hz (%d packets, %d bad, %d counter gaps)"
                       % (rate, monitor.count, monitor.bad, monitor.gaps)))
    else:
        checks.append(("telemetry", "WARN", "%.1f Hz, expected about 47.6 Hz" % rate))

    # firmware banner
    if console is None:
        checks.append(("firmware", "WARN", "no Teensy USB port: firmware version, flags "
                       "and the Run log are not checked"))
    else:
        b = console.banner
        end = clock() + banner_wait_s
        while not b.complete and clock() < end:
            time.sleep(0.02)
        if not b.seen:
            console.send("?")
            time.sleep(0.3)
            alive = " The board answered '?' in Idle." if b.idle_keys_line else ""
            checks.append(("firmware", "WARN",
                           "boot banner not seen on %s.%s Unplug and replug the Teensy "
                           "USB cable while this screen waits, then press R."
                           % (console.port, alive)))
        else:
            probs = []
            if b.fw_version_logged not in VALID_FW:
                probs.append("FW_VERSION_LOGGED %s (expected 39, or 1039 for the FF-off build)"
                             % b.fw_version_logged)
            if b.hil_sim == 1:
                probs.append("HIL_SIM=1 build (never on the bench)")
            if b.use_ethernet == 0:
                probs.append("USE_ETHERNET=0 build (no Pi link)")
            if expect_bench_test is not None and b.bench_test != int(expect_bench_test):
                probs.append("BENCH_TEST=%s (expected %s)" % (b.bench_test, expect_bench_test))
            detail = "v%s%s BENCH_TEST=%s HIL_SIM=%s USE_ETHERNET=%s" % (
                b.fw_version_logged, " (FF-off build)" if b.ff_off_build() else "",
                b.bench_test, b.hil_sim, b.use_ethernet)
            if probs:
                checks.append(("firmware", "FAIL", detail + ": " + "; ".join(probs)))
            elif b.use_ethernet is None:
                checks.append(("firmware", "WARN", detail + " (banner incomplete)"))
            else:
                checks.append(("firmware", "PASS", detail))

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


def verdict(checks):
    s = [c[1] for c in checks]
    if "FAIL" in s:
        return "FAIL"
    if "WARN" in s:
        return "WARN"
    return "PASS"


def format_checks(checks):
    return "\n".join("  %-10s %-4s  %s" % c for c in checks)
