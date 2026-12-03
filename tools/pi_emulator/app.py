"""Command line and launcher screen of the laptop Pi emulator (WQ-076).

  PiEmulator.exe                       the launcher: preflight, menu, run, menu ...
  PiEmulator.exe list                  the fixed profiles
  PiEmulator.exe preflight             the preflight checks only
  PiEmulator.exe run PROFILE [options] one run without the menu
  PiEmulator.exe self-test             offline self-test (no board needed)
  PiEmulator.exe correlate --card E:\\  run folders <-> RLnnnn.BLG
  PiEmulator.exe plan list             the bench test plans (WQ-079)
  PiEmulator.exe plan run ID [--steps 1,3-5] [--yes] [--unlatch yes|no]
  PiEmulator.exe plan resume [FOLDER]  continue a plan that did not finish
  PiEmulator.exe plan-collect --card E:\\ [--plan FOLDER]

The fallback without the executable is the same code as a script:
  py -3 pi_emulator\\run_emulator.py [same arguments]
"""

import argparse
import os
import sys
import threading
import time

from . import __version__
from . import profiles as P
from . import wire
from . import preflight as PF
from .runner import Link, RunSession, TelemetryMonitor, VBATT_STOP_V, QuickEditOff

SHARE_PRESETS = [
    ("hold:0.5", "hold 0.50 (the HIL hold-5050 split)"),
    ("hold:0.3", "hold 0.30"),
    ("hold:0.7", "hold 0.70"),
    ("steps:0=0.3,20=0.5,40=0.7", "steps 0.30 -> 0.50 (20 s) -> 0.70 (40 s)"),
]
VARIANTS = [
    (None, "none"),
    ({"drop_every": 10}, "drop_every 10 (FF 6.6 steps 24-27: every 10th frame lost)"),
    ({"late_every": 5, "late_ms": 8.0}, "late frames: every 5th frame 8 ms late"),
]


def default_runs_dir():
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()
    d = os.path.join(base, "runs")
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write_probe")
        with open(probe, "w") as fh:
            fh.write("x")
        os.remove(probe)
        return d
    except OSError:
        d = os.path.join(os.path.expanduser("~"), "Documents", "PiEmulatorRuns")
        os.makedirs(d, exist_ok=True)
        return d


# ── console close / Ctrl+Break (Windows) ────────────────────────────────────
_ACTIVE = {"session": None}
_HANDLER_REF = []
CTRL_C, CTRL_BREAK, CTRL_CLOSE, CTRL_LOGOFF, CTRL_SHUTDOWN = 0, 1, 2, 5, 6
CLOSE_WAIT_S = 3.0
CLOSE_SAVE_WAIT_S = 1.0       # 3.0 + 1.0 s stays inside the ~5 s Windows allows


def _console_event(event):
    """The console control handler (a ctypes callback on Windows).

    CTRL_C and CTRL_BREAK return False: Python turns Ctrl+C into
    KeyboardInterrupt, and install_console_handler() maps SIGBREAK onto the
    same path (review A3), so both stop the run through the SAFE hold.
    CTRL_CLOSE / LOGOFF / SHUTDOWN (closing the window): mark the session,
    send the SAFE burst at once, then wait for the run loop's SAFE hold
    (at most CLOSE_WAIT_S; Windows ends the process about 5 s after a close).
    The handler runs on a thread Windows creates; the session methods it
    calls are thread-safe (the stream lock and the sent queue)."""
    if event in (CTRL_C, CTRL_BREAK):
        return False
    s = _ACTIVE.get("session")
    if s is not None and not s.done:
        s.close_requested = True
        try:
            s.emergency_safe()
        except Exception:
            pass
        s.hold_done.wait(CLOSE_WAIT_S)
        # then the provisional sidecar (review A4): Windows ends the process
        # as soon as this handler returns.
        s.results_saved.wait(CLOSE_SAVE_WAIT_S)
    return True


def _sigbreak(signum, frame):
    raise KeyboardInterrupt


def install_console_handler():
    if os.name != "nt":
        return False
    try:
        import signal
        signal.signal(signal.SIGBREAK, _sigbreak)      # review A3: Ctrl+Break = Ctrl+C
    except (AttributeError, ValueError, OSError):
        pass
    try:
        import ctypes
        from ctypes import wintypes
        HANDLER = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        h = HANDLER(lambda ev: bool(_console_event(ev)))
        _HANDLER_REF.append(h)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(h, True)
        return True
    except Exception:
        return False


def getkey(prompt=""):
    if prompt:
        sys.stdout.write(prompt)
        sys.stdout.flush()
    try:
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            msvcrt.getwch()
            ch = ""
        sys.stdout.write("\n")
        return ch
    except ImportError:
        return (sys.stdin.readline() or "\n")[:1]


def ask(prompt, default=""):
    try:
        v = input(prompt)
    except EOFError:
        return default
    v = v.strip()
    return v if v else default


# ── shared plumbing ─────────────────────────────────────────────────────────
def open_console(args, out=print):
    """The Teensy console, or None with --com none.  The port may be absent
    now: the console then waits and opens it when a Teensy appears (review B1:
    start the emulator first, then power or reset the Teensy)."""
    if args.com and args.com.lower() == "none":
        return None
    from . import usb
    reopen = usb.teensy_reopener(args.com)
    port = args.com or usb.find_teensy_port()
    transport = None
    if port:
        try:
            transport = usb.open_serial(port)
        except OSError as exc:
            out("USB: cannot open %s (%s). Close the Arduino Serial Monitor; the emulator "
                "retries every second." % (port, exc))
    else:
        ports = usb.list_ports()
        out("USB: no single Teensy port yet (%s); waiting for one. Use --com COMn to name "
            "it, or --com none to run without USB."
            % (", ".join(p for p, _ in ports) or "no COM ports"))
    con = usb.UsbConsole(transport, port or "?", reopen=reopen)
    if transport is not None:
        out("USB: %s opened" % port)
    return con


def make_link(args):
    return Link(teensy_ip=args.teensy_ip, bind_ip=args.bind_ip,
                telemetry_port=args.telemetry_port, command_port=args.command_port)


def do_preflight(args, link, console, out=print, seconds=None):
    mon = TelemetryMonitor(args.teensy_ip if args.teensy_ip != "127.0.0.1" else None)
    checks = PF.run_checks(link, mon, console=console,
                           expect_bench_test=args.expect_bench_test,
                           vbatt_min=args.vbatt_stop,
                           seconds=args.preflight_s if seconds is None else seconds)
    checks.insert(0, ("link", "PASS", "listening on %s:%d" % link.bind))
    out("Preflight:")
    out(PF.format_checks(checks))
    v = PF.verdict(checks)
    out("Preflight verdict: %s" % v)
    return v, checks


def build_stream(args, profile):
    la = None if args.lookahead is None else (args.lookahead == "on")
    faults = {}
    if args.drop_every:
        faults["drop_every"] = args.drop_every
    if args.late_every:
        faults["late_every"] = args.late_every
        faults["late_ms"] = args.late_ms
    return P.CommandStream(profile, lookahead=la, la_faults=faults or None,
                           share=args.share, share_override=args.share_override)


def describe_stream(stream):
    c = stream.config()
    return ("profile %s | look-ahead %s | faults %s | share %s%s | charge_goal 0"
            % (c["profile"]["key"], "on" if c["lookahead"] else "off",
               c["la_faults"] or "none", c["share"].get("spec"),
               " (CLAMPED to 0.16..0.84)" if c["share"].get("clamped") else ""))


def do_run(args, stream, link, console, out=print, banner=None, session_cls=RunSession,
           session_kw=None):
    """One run.  `session_cls` is RunSession for a fixed profile and
    live.LiveRunSession for a live EMS run (WQ-077); nothing else differs.
    `session_kw` (WQ-079 test plans): extra session arguments, for example
    the step's folder name."""
    runs_dir = args.runs_dir or default_runs_dir()
    if console is not None and not console.connected:
        out("USB not connected: this run has no state lines and no Run log.")
        console = None
    # Review A9: the telemetry / firmware / V_batt / V_bus / faults checks again,
    # right before the run (the board may have changed since the menu opened).
    v, checks = do_preflight(args, link, console, out=out, seconds=1.0)
    if v == "FAIL" and not args.force:
        out("Pre-run check FAILED: not starting (use --force to override).")
        return {"end_reason": "refused: pre-run check FAILED", "checks": checks,
                "packet_rate": {}, "run_log": {"blg_name": None, "closed": None},
                "valid_33_byte_before_run_request": None, "board_state_final": None,
                "folder": None}
    for _ in range(3):
        link.recv_all()          # drop telemetry queued before the run
    sess = session_cls(stream, link, runs_dir, console=console,
                      run_log=not args.no_run_log, rate_every_s=args.rate_every,
                      vbatt_stop_v=args.vbatt_stop,
                      expect_ip=args.teensy_ip if args.teensy_ip != "127.0.0.1" else None,
                      options={k: v for k, v in vars(args).items() if k != "func"},
                      banner=banner, out=out, require_idle=not args.force,
                      **(session_kw or {}))
    _ACTIVE["session"] = sess
    try:
        res = sess.run()
    finally:
        _ACTIVE["session"] = None
    pr = res["packet_rate"]
    out("Run ended: %s" % res["end_reason"])
    if pr.get("spacings"):
        from . import grid
        out("Packet rate (WQ-082 send grid): %s" % grid.detail(pr))
        out("  spacing (report only, FF 7.3.3): mean %.3f ms, p50 %.3f, p99 %.3f, p99.9 %.3f, "
            "min %.3f, max %.3f; %d of %d spacings (%.2f %%) outside 20 +/- 0.2 ms; "
            "counter breaks %d; lengths %s"
            % (pr["mean_ms"], pr["p50_ms"], pr["p99_ms"], pr["p999_ms"],
               pr["min_ms"], pr["max_ms"], pr["outside_20pm0p2"], pr["spacings"],
               100.0 * pr["outside_fraction"], pr["counter_breaks"], pr["lengths"]))
        out("  Teensy side: %s." % grid.TEENSY_CHECK)
    out("33-byte frame before the Run request: %s" % res["valid_33_byte_before_run_request"])
    rl = res["run_log"]
    if rl.get("blg_name"):
        out("Run log: %s%s" % (rl["blg_name"], " (closed: %d records)" % rl["closed"]["records"]
                              if rl["closed"] else " (close not confirmed)"))
    out("Board state at the end: %s" % ("unknown (no USB)" if res["board_state_final"] is None
                                         else res["board_state_final"]))
    live = res.get("live")
    if live:
        out("Rosbag: %s" % (live["rosbag"] or "not recorded"))
        if live["node_errors"] or live["load_errors"]:
            out("Pi node errors: %s (details in ros_nodes.log and sidecar.json)"
                % ", ".join(live["load_errors"] + live["node_errors"]))
    out("Run folder: %s" % res["folder"])
    return res


# ── live EMS (WQ-077) ───────────────────────────────────────────────────────
def repair_bags(runs_dir, out=print):
    """Review P1: terminate the rosbags a crashed or killed run left open
    (mcap_ros2 reads no message of an unterminated file)."""
    from . import rosbag_mcap
    try:
        fixed = rosbag_mcap.repair_tree(runs_dir)
    except Exception as exc:
        out("Rosbag repair skipped: %r" % (exc,))
        return []
    for path, n in fixed:
        out("Rosbag repaired (the run did not close it): %s, %d messages kept" % (path, n))
    return fixed


def ask_num(prompt, default, lo=None, hi=None, cast=float):
    while True:
        s = ask("%s [%s]: " % (prompt, default), str(default))
        try:
            v = cast(s)
        except ValueError:
            print("  %r is not a number." % s)
            continue
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            print("  enter a value from %s to %s." % (lo, hi))
            continue
        return v


def live_entries():
    from . import live as L
    return [(k, txt, L.available(k)) for k, txt in L.EMS_CHOICES.items()]


def live_menu(args, link, console, ems):
    """The fchev_run.sh questions for one live run; returns the result or None."""
    from . import live as L
    ok, why = L.available(ems)
    if not ok:
        print("Live EMS %s is not available here: %s" % (ems, why))
        return None
    cycles, refused = L.cycle_files()
    print("")
    print("Drive cycle?")
    for i, (f, _p, ln, pk) in enumerate(cycles, 1):
        print("  %d  %s (%.0f s, peak %.2f m/s)" % (i, f, ln, pk))
    print("  %d  none: no drive cycle" % (len(cycles) + 1))
    for f, w in refused:
        print("      (not playable: %s - %s)" % (f, w))
    n = ask_num("Choice", 1, 1, len(cycles) + 1, int)
    cycle = cycles[n - 1][1] if n <= len(cycles) else None
    params = {}
    if ems == "sweep":
        print("  Waveform:  1) staircase (per-step response)   2) triangle (continuous ramp)")
        params["waveform"] = "triangle" if ask("  Choice [1]: ", "1") == "2" else "staircase"
        params["period_s"] = ask_num("  Sweep period in seconds", 20.0, 2.0, 300.0)
        if cycle is None:
            params["v_hold"] = ask_num("  Hold speed in m/s", 1.0, 0.0, L.LIVE_V_MAX)
        else:
            params["use_drive_cycle"] = True
        if ask("  Clip the command to the governor's feasible band? [Y/n]: ", "y").lower().startswith("n"):
            params["clip_feasible"] = False
        else:
            params["clip_feasible"] = True
            params["i_min"] = ask_num("  SHARE_MINORITY_I_MIN_A ('S' dump prints I_min=)", 0.125, 0.05, 0.50)
        print("  NOTE: the sweep ignores SOC. Watch V_batt on the live line.")
    elif ems == "sdp":
        for i, t in enumerate(L.SDP_TABLES, 1):
            print("  %d  %s" % (i, t))
        k = ask_num("  Cost-to-go table", 1, 1, len(L.SDP_TABLES), int)
        params["cost_j_path"] = os.path.join(L.nodes_dir(), L.SDP_TABLES[k - 1])
        print("  NOTE: SDP band 0.25-0.90, guards at 0.30 and 0.88. Start the SOC above 0.30.")
    duration = None
    if cycle is None:
        duration = ask_num("Run length in seconds", 120.0, 5.0, 3600.0)
    record = not ask("Record a rosbag? [Y/n]: ", "y").lower().startswith("n")
    try:
        spec = L.LiveSpec(ems=ems, cycle=cycle, ems_params=params, duration_s=duration,
                          record=record)
    except ValueError as exc:
        print("Cannot build this run: %s" % exc)
        return None
    return start_live(args, spec, link, console, confirm=True)


def start_live(args, spec, link, console, confirm=True, out=print, session_kw=None):
    from . import live as L
    bridge = L.BridgeLink()
    stream = L.LiveCommandStream(spec, bridge, share_override=args.share_override)
    out("")
    out("Live EMS %s | drive cycle %s | run %.1f s | rosbag %s | 22-byte packets on the "
        "50 Hz grid | share %s | charge_goal 0"
        % (spec.ems, "none" if spec.cycle is None else os.path.basename(spec.cycle),
           spec.duration_s, "on" if spec.record else "OFF",
           "unclamped (--share-override)" if args.share_override else "clamped to 0.16..0.84"))
    for delay, key, a in spec.launch_plan():
        out("  t=%4.1f s  %-11s %s %s" % (delay, key, L.NODE_FILES[key], " ".join(a)))
    bad = [n for n, _s, ok in L.verify_copies() if not ok]
    if bad:
        out("WARNING: these node copies differ from SOURCES.json: %s" % ", ".join(bad))
    out("Space bar or Esc stops the run at any time (SAFE, v_sp 0).")
    if confirm and getkey("Press S to START, any other key to go back: ").lower() != "s":
        return None
    return do_run(args, stream, link, console, out=out,
                  banner=console.banner if console else None, session_cls=L.LiveRunSession,
                  session_kw=session_kw)


def _gaps(text):
    """--gaps "3,2,1" (fchev_run.sh GAP_BRIDGE, GAP_EMS, GAP_BAG)."""
    from . import live as L
    if not text:
        return L.GAPS_S
    vals = [float(x) for x in text.split(",")]
    if len(vals) != 3 or any(v < 0 for v in vals):
        raise ValueError("--gaps needs three non-negative seconds, e.g. 3,2,1")
    return tuple(vals)


def live_spec_from_args(args):
    from . import live as L
    cycle = None
    if args.cycle and args.cycle.lower() != "none":
        if os.path.isfile(args.cycle):
            cycle = args.cycle
        else:
            cycles, refused = L.cycle_files()
            hits = [p for f, p, _l, _k in cycles
                    if f == args.cycle or os.path.splitext(f)[0] == args.cycle]
            if not hits:
                raise ValueError("no playable drive cycle %r (see `live --help` and `list`)"
                                 % args.cycle)
            cycle = hits[0]
    return L.LiveSpec(ems=args.ems, cycle=cycle,
                      ems_params=L.parse_param_list(args.ems_param),
                      cycle_params=L.parse_param_list(args.cycle_param),
                      bridge_params=L.parse_param_list(args.bridge_param),
                      duration_s=args.duration, record=not args.no_bag,
                      gaps_s=_gaps(args.gaps))


# ── the launcher screen ─────────────────────────────────────────────────────
def interactive(args):
    out = print
    out("Pi emulator %s (WQ-076) - Python %s - %s" % (
        __version__, sys.version.split()[0],
        "executable" if getattr(sys, "frozen", False) else "script"))
    out("Keep this window focused during a run: the space bar and Esc stop it only here.")
    repair_bags(args.runs_dir or default_runs_dir(), out)
    install_console_handler()
    console = open_console(args)
    link = None
    try:
        while True:
            if link is None:
                try:
                    link = make_link(args)
                except OSError as exc:
                    out("  link       FAIL  cannot bind %s:%d (%s). Connect the Ethernet cable "
                        "and check the static address 192.168.1.100." %
                        (args.bind_ip, args.telemetry_port, exc))
                    k = getkey("[R] retry  [Q] quit: ").lower()
                    if k == "q":
                        return 1
                    continue
            v, checks = do_preflight(args, link, console)
            if PF.telemetry_failed(checks):
                # Review B5: re-bind on the next try (the adapter may have
                # come up, or its address changed, since the bind).
                link.close()
                link = None
            k = getkey("[Enter] menu  [R] repeat preflight  [Q] quit: ").lower()
            if k == "q":
                return 0
            if k == "r" or link is None:
                continue
            if v == "FAIL" and not args.force:
                out("Preflight FAILED: fix the FAIL lines, then press R. (--force skips this.)")
                continue
            res = menu(args, link, console)
            if res == "quit":
                return 0
    finally:
        if console is not None:
            console.close()
        if link is not None:
            link.close()


def menu(args, link, console):
    out = print
    profs, refused = P.catalog()
    while True:
        out("")
        out("Profiles:")
        for i, p in enumerate(profs, 1):
            out("  %2d  %-34s %s" % (i, p.key, p.title))
        for f, why in refused:
            out("      (not playable: %s - %s)" % (f, why))
        # WQ-077: the live EMS entries continue the numbering.
        lives = live_entries()
        out("Live EMS (the Pi's own ROS 2 nodes, rosbag recorded):")
        for i, (k, txt, (ok, why)) in enumerate(lives, len(profs) + 1):
            out("  %2d  %-34s %s%s" % (i, "live:" + k, txt, "" if ok else "  [unavailable: %s]" % why))
        sel = ask("Profile number ([T] test plans, [P] preflight, [Q] quit): ").lower()
        if sel == "q":
            return "quit"
        if sel == "t":
            from . import plan as PL
            PL.plan_menu(args, link, console)
            continue
        if sel == "p":
            return "preflight"
        try:
            n = int(sel)
        except ValueError:
            continue
        if len(profs) < n <= len(profs) + len(lives):
            if live_menu(args, link, console, lives[n - len(profs) - 1][0]) is not None:
                getkey("Press any key for the menu: ")
            continue
        try:
            if n < 1:
                raise IndexError
            prof = profs[n - 1]
        except IndexError:
            continue
        la = ask("Look-ahead on/off [%s]: " % ("on" if prof.lookahead else "off"),
                 "on" if prof.lookahead else "off").lower()
        args.lookahead = "on" if la.startswith("on") else "off"
        args.share = None
        if prof.kind == "policy":
            for i, (spec, txt) in enumerate(SHARE_PRESETS, 1):
                out("  %d  %s" % (i, txt))
            out("  %d  custom (hold:X or steps:T=X,...; 0.16..0.84 unless --share-override)"
                % (len(SHARE_PRESETS) + 1))
            s = ask("Share [1]: ", "1")
            try:
                n = int(s)
                args.share = SHARE_PRESETS[n - 1][0] if n <= len(SHARE_PRESETS) else ask("Share spec: ", "hold:0.5")
            except (ValueError, IndexError):
                args.share = s
        args.drop_every = args.late_every = None
        if args.lookahead == "on" and not prof.la_faults:
            for i, (_f, txt) in enumerate(VARIANTS, 1):
                out("  %d  %s" % (i, txt))
            s = ask("Variant [1]: ", "1")
            try:
                f = VARIANTS[int(s) - 1][0] or {}
            except (ValueError, IndexError):
                f = {}
            args.drop_every = f.get("drop_every")
            args.late_every = f.get("late_every")
            args.late_ms = f.get("late_ms", args.late_ms)
        if console is not None:
            r = ask("'#' rate line every N s during the run (0 = off) [%g]: " % args.rate_every,
                    str(args.rate_every))
            try:
                args.rate_every = float(r)
            except ValueError:
                pass
        try:
            stream = build_stream(args, prof)
        except ValueError as exc:
            out("Cannot build this run: %s" % exc)
            continue
        out("")
        out(describe_stream(stream))
        out("Run log: %s" % ("armed with 'L' before the run" if console is not None and not args.no_run_log
                             else "OFF (no USB)" if console is None else "OFF"))
        out("Duration %.1f s. Space bar or Esc stops the run at any time (SAFE, v_sp 0)." % prof.duration_s)
        k = getkey("Press S to START, any other key to go back: ").lower()
        if k != "s":
            continue
        do_run(args, stream, link, console, banner=console.banner if console else None)
        getkey("Press any key for the menu: ")


# ── argument parsing ───────────────────────────────────────────────────────
def build_parser():
    ap = argparse.ArgumentParser(prog="PiEmulator",
                                 description="Laptop Pi emulator (WQ-076). No subcommand = the launcher screen.")
    ap.add_argument("--version", action="version", version="pi_emulator " + __version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--teensy-ip", default=wire.TEENSY_IP)
    common.add_argument("--bind-ip", default=wire.LAPTOP_IP,
                        help="address the telemetry socket binds (default 192.168.1.100)")
    common.add_argument("--telemetry-port", type=int, default=wire.TELEMETRY_PORT)
    common.add_argument("--command-port", type=int, default=wire.COMMAND_PORT)
    common.add_argument("--com", default=None, help="Teensy USB port (COMn), or 'none'")
    common.add_argument("--runs-dir", default=None)
    common.add_argument("--expect-bench-test", type=int, default=1, choices=(0, 1))
    common.add_argument("--vbatt-stop", type=float, default=VBATT_STOP_V)
    common.add_argument("--preflight-s", type=float, default=2.0)
    common.add_argument("--force", action="store_true", help="run after a preflight FAIL")
    run_opts = argparse.ArgumentParser(add_help=False)
    run_opts.add_argument("--lookahead", choices=("on", "off"), default=None)
    run_opts.add_argument("--share", default=None, help="hold:X or steps:T=X,... (policy profiles)")
    run_opts.add_argument("--share-override", action="store_true",
                          help="bench override: allow a share outside 0.16..0.84")
    run_opts.add_argument("--drop-every", type=int, default=None)
    run_opts.add_argument("--late-every", type=int, default=None)
    run_opts.add_argument("--late-ms", type=float, default=8.0)
    run_opts.add_argument("--rate-every", type=float, default=0.0,
                          help="send the WQ-074 '#' key every N s during the run")
    run_opts.add_argument("--no-run-log", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list", parents=[common])
    sub.add_parser("preflight", parents=[common])
    r = sub.add_parser("run", parents=[common, run_opts])
    r.add_argument("profile")
    r.add_argument("--yes", action="store_true", help="start without the S key")
    r.add_argument("--skip-preflight", action="store_true")
    lv = sub.add_parser("live", parents=[common],
                        help="WQ-077: run the Pi's own EMS nodes live (D-148)")
    lv.add_argument("ems", choices=("simple", "sweep", "sdp", "none"))
    lv.add_argument("--cycle", default=None,
                    help="drive-cycle file name (see `list`), a CSV path, or none")
    lv.add_argument("--duration", type=float, default=None,
                    help="run length [s]; needed without a drive cycle")
    lv.add_argument("--ems-param", action="append", default=[], metavar="NAME:=VALUE",
                    help="ROS parameter override of the EMS node (repeatable)")
    lv.add_argument("--cycle-param", action="append", default=[], metavar="NAME:=VALUE")
    lv.add_argument("--bridge-param", action="append", default=[], metavar="NAME:=VALUE")
    lv.add_argument("--no-bag", action="store_true", help="do not record the rosbag")
    lv.add_argument("--gaps", default=None,
                    help="node start gaps bridge->EMS, EMS->bag, bag->drive cycle [s] "
                         "(default 3,2,1 as fchev_run.sh)")
    lv.add_argument("--share-override", action="store_true",
                    help="bench override: allow a share outside 0.16..0.84")
    lv.add_argument("--rate-every", type=float, default=0.0)
    lv.add_argument("--no-run-log", action="store_true")
    lv.add_argument("--yes", action="store_true", help="start without the S key")
    lv.add_argument("--skip-preflight", action="store_true")
    sub.add_parser("self-test")
    c = sub.add_parser("correlate")
    c.add_argument("--card", required=True, help="folder with the card's .BLG files")
    c.add_argument("--runs-dir", default=None)
    # WQ-079 Bench Test Plans
    pl = sub.add_parser("plan", help="WQ-079: run a bench test plan step by step")
    psub = pl.add_subparsers(dest="plan_cmd")
    plist = psub.add_parser("list", parents=[common])
    plist.add_argument("--plans-file", default=None, help=argparse.SUPPRESS)
    pr = psub.add_parser("run", parents=[common])
    pr.add_argument("plan_id")
    pr.add_argument("--steps", default=None, help="step numbers, e.g. 1,3-5 (default: all)")
    pr.add_argument("--yes", action="store_true", help="start without the S key")
    pr.add_argument("--unlatch", choices=("yes", "no"), default=None,
                    help="WQ-082: whether the image has WQ-073 Look-Ahead Fallback Unlatch "
                         "(default: ask; with --yes and no answer: unknown, warn)")
    pr.add_argument("--plans-file", default=None, help=argparse.SUPPRESS)
    pz = psub.add_parser("resume", parents=[common])
    pz.add_argument("plan_dir", nargs="?", default=None,
                    help="the plan folder (default: the newest plan that did not finish)")
    pz.add_argument("--yes", action="store_true", help="start without the S key")
    pc = sub.add_parser("plan-collect")
    pc.add_argument("--card", required=True, help="folder with the card's .BLG files")
    pc.add_argument("--plan", default=None, help="the plan folder (default: the newest plan)")
    pc.add_argument("--runs-dir", default=None)
    ap.set_defaults(**{k: v for k, v in vars(common.parse_args([])).items()})
    ap.set_defaults(**{k: v for k, v in vars(run_opts.parse_args([])).items()})
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    with QuickEditOff():          # review A1: a click in the window must not freeze output
        return _main(args)


def _main(args):
    if args.cmd == "self-test":
        from .selftest import run_selftest
        return run_selftest()
    if args.cmd == "list":
        profs, refused = P.catalog()
        for p in profs:
            d = p.describe()
            print("%-34s %-8s %6.1f s  look-ahead %-3s  %s" % (
                p.key, p.kind, p.duration_s, "on" if p.lookahead else "off", p.title))
        for f, why in refused:
            print("(not playable) %s: %s" % (f, why))
        for k, txt, (ok, why) in live_entries():
            print("%-34s %-8s %s%s" % ("live:" + k, "live", txt, "" if ok else
                                       "  [unavailable: %s]" % why))
        return 0
    if args.cmd == "correlate":
        from . import correlate as C
        repair_bags(args.runs_dir or default_runs_dir())
        a, b = C.correlate(args.card, args.runs_dir or default_runs_dir())
        C.print_report(a, b)
        return 0
    if args.cmd in ("plan", "plan-collect"):
        from . import plan as PL
        return PL.main_cli(args)
    if args.cmd is None:
        return interactive(args)
    if args.cmd == "live":
        repair_bags(args.runs_dir or default_runs_dir())
    install_console_handler()
    console = open_console(args)
    try:
        link = make_link(args)
    except OSError as exc:
        print("link FAIL: cannot bind %s:%d (%s)" % (args.bind_ip, args.telemetry_port, exc))
        if console:
            console.close()
        return 2
    try:
        if args.cmd == "preflight":
            v, _ = do_preflight(args, link, console)
            return 0 if v != "FAIL" else 1
        if args.cmd == "live":
            try:
                spec = live_spec_from_args(args)
            except ValueError as exc:
                print("Cannot build this run: %s" % exc)
                return 2
            if not args.skip_preflight:
                v, _ = do_preflight(args, link, console)
                if v == "FAIL" and not args.force:
                    print("Preflight FAILED: not starting (use --force to override).")
                    return 1
            res = start_live(args, spec, link, console, confirm=not args.yes)
            if res is None:
                return 0
            return 0 if res["end_reason"] == "complete" else 3
        prof = P.find_profile(args.profile)
        stream = build_stream(args, prof)
        if not args.skip_preflight:
            v, _ = do_preflight(args, link, console)
            if v == "FAIL" and not args.force:
                print("Preflight FAILED: not starting (use --force to override).")
                return 1
        print(describe_stream(stream))
        if not args.yes:
            if getkey("Press S to START, any other key to quit: ").lower() != "s":
                return 0
        res = do_run(args, stream, link, console,
                     banner=console.banner if console else None)
        return 0 if res["end_reason"] == "complete" else 3
    finally:
        if console is not None:
            console.close()
        link.close()
