"""Stage-0 scout for a Pi-emulator test-plan folder (WQ-079 `plan_<id>_<stamp>`).

One row per run folder (every attempt, not only the attempt plan.json kept), built from
the laptop-side files only: plan.json, sidecar.json, commands.csv, telemetry.csv, usb.log,
ros_nodes.log and the rosbag folder. The BLG Run logs are scouted separately with
tools/benchlog_analysis/scout_batch.py.

Usage (any Python 3.8+, stdlib only):
  python tools/pi_emulator_analysis/scout_plan.py logs/plan_fw39-bench_<stamp>
  python tools/pi_emulator_analysis/scout_plan.py <plan dir> --json out.json --csv out.csv

Columns:
  step / id / kind     plan step number (from plan.json; '-' for an attempt plan.json did not keep)
  la                   look-ahead on (33-byte frames) / off; 'mix' when both lengths were sent
  end                  end reason from index.csv
  blg / recs / drop    Run log name, records, dropped records (from sidecar results.run_log)
  pkt mean/p99/p999/max  laptop SEND spacing of the command stream [ms] (commands.csv perf_s;
                       not the Teensy arrival time - see the skill's conventions file)
  out                  spacings outside 20 +/- 0.2 ms (FF 7.3.3 step 6)
  cbrk                 command counter breaks (non-zero is intended only under la_faults)
  tel n / gap          telemetry rows and largest receive gap [ms]
  states               board state transitions seen in usb.log ('1>2>3>1')
  run_loop/share/drive median '#' rates over the windows where drive > 400 Hz (Run windows)
  faults               non-zero fault_flags / error_code values seen in telemetry
  Vb0>Vb1              battery voltage at the first / last telemetry row
  ros                  FATAL/ERROR lines in ros_nodes.log (live steps)
  ff_bits              distinct ff_bits values in record order, from the decoded Run log
                       (31 = FFL-18 path in use with the look-ahead latch set; 22 = no frame yet)
"""
import argparse
import csv
import glob
import json
import os
import re
import statistics
import sys

RATE_RE = re.compile(r"rate: dt=(\d+)us loops=(\d+) share=(\d+) drive=(\d+) \| "
                     r"loop=([\d.]+)Hz share=([\d.]+)Hz drive=([\d.]+)Hz")
STATE_RE = re.compile(r"State (\d+) -> State (\d+)")


def _pct(srt, q):
    return srt[min(len(srt) - 1, int(round(q * (len(srt) - 1))))]


def command_stats(path):
    t, lengths, ctr = [], set(), []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            t.append(float(r["perf_s"]))
            lengths.add(int(r["len"]))
            try:
                ctr.append(int(r["counter"]))
            except (KeyError, ValueError):
                pass
    d = sorted(1000.0 * (b - a) for a, b in zip(t, t[1:]))
    if not d:
        return {"packets": len(t)}
    brk = sum(1 for a, b in zip(ctr, ctr[1:]) if (b - a) % 65536 != 1)
    return {"packets": len(t), "mean_ms": sum(d) / len(d), "p50_ms": _pct(d, 0.5),
            "p99_ms": _pct(d, 0.99), "p999_ms": _pct(d, 0.999), "max_ms": d[-1],
            "min_ms": d[0], "outside": sum(1 for x in d if abs(x - 20.0) > 0.2),
            "lengths": sorted(lengths), "counter_breaks": brk}


def telemetry_stats(path):
    rows = 0
    t, faults, errs, vb = [], set(), set(), []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows += 1
            t.append(float(r["perf_s"]))
            if r.get("fault_flags") not in (None, "", "0"):
                faults.add(r["fault_flags"])
            if r.get("error_code") not in (None, "", "0"):
                errs.add(r["error_code"])
            try:
                vb.append(float(r["V_batt"]))
            except (KeyError, ValueError):
                pass
    gap = max((1000.0 * (b - a) for a, b in zip(t, t[1:])), default=0.0)
    return {"rows": rows, "max_gap_ms": gap, "fault_flags": sorted(faults),
            "error_codes": sorted(errs), "v_batt_first": vb[0] if vb else None,
            "v_batt_last": vb[-1] if vb else None}


def usb_stats(path):
    rates, states, lines = [], [], []
    with open(path, errors="replace") as f:
        for line in f:
            m = RATE_RE.search(line)
            if m:
                rates.append([float(x) for x in m.groups()])
                continue
            m = STATE_RE.search(line)
            if m:
                if not states:
                    states.append(m.group(1))
                states.append(m.group(2))
            if any(k in line for k in ("[SD]", "Run log", "FAULT", "ERR", "fault", "[BUILD]")):
                lines.append(line.rstrip("\n").split(" ", 1)[-1])
    run = [r for r in rates if r[6] > 400.0]
    idle = [r for r in rates if r[6] < 1.0 and r[0] > 1e6]
    out = {"rate_lines": len(rates), "states": ">".join(states) or "-", "notes": lines}
    if run:
        out["run_loop_hz"] = statistics.median(r[4] for r in run)
        out["run_share_hz"] = statistics.median(r[5] for r in run)
        out["run_drive_hz"] = statistics.median(r[6] for r in run)
        out["run_windows"] = len(run)
    if idle:
        out["idle_loop_hz"] = statistics.median(r[4] for r in idle)
    return out


def ros_stats(path):
    bad = []
    with open(path, errors="replace") as f:
        for line in f:
            if "[FATAL]" in line or "[ERROR]" in line:
                bad.append(line.strip())
    return {"fatal_error_lines": len(bad), "first": bad[:3]}


def ff_bits_census(fdir, blg_files):
    """Distinct ff_bits values of a decoded v10 Run log (RLnnnn/RLnnnn.csv), in order of appearance.

    The drive law in use is read from ff_bits, never from the frame length: on fw v39 the look-ahead
    latch survives Idle, so a 22-byte step after a 33-byte step runs FFL-18 (31), not the fw v38 law.
    """
    for b in blg_files:
        name = os.path.splitext(b)[0]
        p = os.path.join(fdir, name, name + ".csv")
        if not os.path.exists(p):
            continue
        seen = []
        with open(p, newline="") as f:
            r = csv.reader(f)
            h = next(r)
            if "ff_bits" not in h:
                return None
            i = h.index("ff_bits")
            for row in r:
                if not seen or row[i] != seen[-1]:
                    seen.append(row[i])
        return seen
    return None


def scout(plan_dir):
    plan_dir = os.path.abspath(plan_dir)
    with open(os.path.join(plan_dir, "plan.json")) as f:
        plan = json.load(f)
    by_folder = {}
    for s in plan.get("steps", []):
        for a in s.get("attempts", []):
            by_folder[a["run_folder"]] = s
    index = {}
    ip = os.path.join(plan_dir, "index.csv")
    if os.path.exists(ip):
        with open(ip, newline="") as f:
            for r in csv.DictReader(f):
                index[r["folder"]] = r
    rows = []
    for d in sorted(glob.glob(os.path.join(plan_dir, "*", "sidecar.json"))):
        folder = os.path.basename(os.path.dirname(d))
        fdir = os.path.dirname(d)
        with open(d) as f:
            side = json.load(f)
        step = by_folder.get(folder, {})
        kept = step.get("run_folder") == folder
        cfg = side.get("config", {})
        res = side.get("results", {})
        row = {"folder": folder, "step": step.get("number") if kept else "-",
               "id": step.get("id", folder.split("_", 1)[-1]),
               "kind": step.get("kind"), "purpose": step.get("purpose"),
               "profile": (cfg.get("profile") or {}).get("key"),
               "lookahead_cfg": cfg.get("lookahead"), "la_faults": cfg.get("la_faults"),
               "share_spec": (cfg.get("share") or {}).get("spec"),
               "end_reason": (index.get(folder) or {}).get("end_reason"),
               "run_tag_hex": side.get("run_tag_hex"),
               "build_line": side.get("firmware_build_line"),
               "run_log": res.get("run_log"),
               "tool_packet_verdict": (res.get("packet_rate") or {}).get("verdict")}
        cp = os.path.join(fdir, "commands.csv")
        if os.path.exists(cp):
            row["commands"] = command_stats(cp)
        tp = os.path.join(fdir, "telemetry.csv")
        if os.path.exists(tp):
            row["telemetry"] = telemetry_stats(tp)
        up = os.path.join(fdir, "usb.log")
        if os.path.exists(up):
            row["usb"] = usb_stats(up)
        rp = os.path.join(fdir, "ros_nodes.log")
        if os.path.exists(rp):
            row["ros"] = ros_stats(rp)
        bags = glob.glob(os.path.join(fdir, "rosbag_*", "*.mcap"))
        row["rosbag"] = [os.path.relpath(b, plan_dir) for b in bags]
        row["blg_files"] = [os.path.basename(b) for b in glob.glob(os.path.join(fdir, "*.BLG"))]
        row["ff_bits"] = ff_bits_census(fdir, row["blg_files"])
        rows.append(row)
    return plan, rows


def _f(x, fmt="%.2f"):
    return "-" if x is None else fmt % x


def table(rows):
    hdr = ("step id                  la   end        blg     recs   drop pkt-mean p99   p999  max    "
           "out  cbrk tel   gap    states     runloop share drive faults Vb0>Vb1     ros ff_bits")
    out = [hdr]
    for r in rows:
        c = r.get("commands", {})
        t = r.get("telemetry", {})
        u = r.get("usb", {})
        rl = r.get("run_log") or {}
        closed = rl.get("closed") or {}
        lens = c.get("lengths") or []
        la = "mix" if len(lens) > 1 else ("on" if lens == [33] else "off")
        faults = ",".join(t.get("fault_flags", []) + ["e" + e for e in t.get("error_codes", [])]) or "0"
        end = (r.get("end_reason") or "-")
        end = "complete" if end == "complete" else "STOPPED"
        out.append("%-4s %-22s %-4s %-10s %-7s %-6s %-4s %-8s %-5s %-5s %-6s %-4s %-4s %-5s %-6s %-10s %-7s %-5s %-5s %-6s %-11s %-3s %s" % (
            r["step"], r["id"][:22], la, end, (rl.get("blg_name") or "-")[:7],
            closed.get("records", "-"), closed.get("dropped", "-"),
            _f(c.get("mean_ms"), "%.3f"), _f(c.get("p99_ms")), _f(c.get("p999_ms")), _f(c.get("max_ms"), "%.1f"),
            c.get("outside", "-"), c.get("counter_breaks", "-"), t.get("rows", "-"),
            _f(t.get("max_gap_ms"), "%.0f"), u.get("states", "-")[:10],
            _f(u.get("run_loop_hz"), "%.0f"), _f(u.get("run_share_hz"), "%.0f"), _f(u.get("run_drive_hz"), "%.1f"),
            faults, "%s>%s" % (_f(t.get("v_batt_first")), _f(t.get("v_batt_last"))),
            (r.get("ros") or {}).get("fatal_error_lines", "-"),
            ">".join(r.get("ff_bits") or ["-"])))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("plan_dir")
    ap.add_argument("--json", help="write the full per-folder record to this file")
    ap.add_argument("--csv", help="write the table rows (flat) to this file")
    a = ap.parse_args(argv)
    plan, rows = scout(a.plan_dir)
    print("Plan %s (%s), status %s, build: %s" % (plan.get("plan_id"), (plan.get("definition") or {}).get("title"),
                                                 plan.get("status"), plan.get("build_seen")))
    print(table(rows))
    for r in rows:
        bad = (r.get("ros") or {}).get("first")
        if bad:
            print("ros_nodes.log %s: %s" % (r["folder"], " | ".join(bad)))
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"plan": plan, "rows": rows}, f, indent=1)
    if a.csv:
        flat_keys = ["folder", "step", "id", "kind", "profile", "lookahead_cfg", "end_reason", "tool_packet_verdict"]
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(flat_keys + ["pkt_mean_ms", "pkt_p99_ms", "pkt_max_ms", "pkt_outside", "counter_breaks",
                                    "tel_rows", "tel_max_gap_ms", "run_loop_hz", "run_share_hz", "run_drive_hz"])
            for r in rows:
                c, t, u = r.get("commands", {}), r.get("telemetry", {}), r.get("usb", {})
                w.writerow([r.get(k) for k in flat_keys] + [c.get("mean_ms"), c.get("p99_ms"), c.get("max_ms"),
                           c.get("outside"), c.get("counter_breaks"), t.get("rows"), t.get("max_gap_ms"),
                           u.get("run_loop_hz"), u.get("run_share_hz"), u.get("run_drive_hz")])
    return 0


if __name__ == "__main__":
    sys.exit(main())
