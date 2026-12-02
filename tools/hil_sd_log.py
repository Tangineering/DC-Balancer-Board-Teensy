#!/usr/bin/env python3
"""Correlate the board's HIL Run logs (HLnnnn.BLG) with HIL report legs, both ways.

WQ-068 Feedforward Measurement Logging (fw v39 revision). With `--sd-log` (or a
scenario's `sd_log` key) hil_plant_sim arms the board's HIL Run log before Run
entry and closes it after Run exit. The run tag it sends is

    tag = CRC-32("<CSV folder basename>/<CSV basename>")   (0 -> 1)

(hil_plant_sim.sd_log_run_tag()), the firmware writes it to header bytes 28-31
of the HLnnnn.BLG it opens, and the leg's CSV sidecar records it
(`config.sd_log.tag`) together with the file name the board reported
(`results.sd_log.blg_name`). This tool joins the two sides:

  card    python tools/hil_sd_log.py card <card dir> --results "HIL Results"
          every *.BLG on a pulled card -> its report folder and leg (by tag);
          RL / ML / profile files are listed as not HIL Run logs.
  leg     python tools/hil_sd_log.py leg <report dir> <leg> [--card <card dir>]
          a report leg -> its run tag and BLG name (and, with --card, the file
          on the card whose header carries that tag).
  tag     python tools/hil_sd_log.py tag <leg CSV path>
          the run tag of the run that writes that CSV (no files read).

Matching is by the TAG, never by the file index alone: the index is the
board's card-wide counter and repeats across cards. A tag that two legs share
(a CRC collision, or the same folder name reused) is reported as ambiguous.
Stdlib only; prints ASCII.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BLG_MAGIC = b"BLG1"
PROFILE_RUN = 0x10      # bench Run log, RLnnnn.BLG
PROFILE_HILRUN = 0x20   # HIL Run log, HLnnnn.BLG (tag in header bytes 28-31)


def run_label(csv_path):
    """The run label of the run that writes `csv_path`."""
    from hil_plant_sim import sd_log_run_label
    return sd_log_run_label(csv_path)


def run_tag(csv_path):
    """The run tag of the run that writes `csv_path` (hil_plant_sim)."""
    from hil_plant_sim import sd_log_run_tag
    return sd_log_run_tag(run_label(csv_path))


def card_blg_paths(card_dir):
    """The .BLG files of a card folder, once each (the glob is case-blind on
    Windows, so *.BLG and *.blg would list a file twice there)."""
    seen, out = set(), []
    for p in sorted(glob.glob(os.path.join(card_dir, "*.BLG"))
                    + glob.glob(os.path.join(card_dir, "*.blg"))):
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def read_blg_header(path):
    """The 32-byte header of a .BLG: dict, or None when it is not a BLG."""
    try:
        with open(path, "rb") as fh:
            hdr = fh.read(32)
    except OSError:
        return None
    if len(hdr) < 32 or hdr[:4] != BLG_MAGIC:
        return None
    version, rec_size, ptype = hdr[4], hdr[5], hdr[6]
    fw = struct.unpack_from("<H", hdr, 18)[0]
    tag = struct.unpack_from("<I", hdr, 28)[0] if (ptype & PROFILE_HILRUN) else None
    return {"path": path, "name": os.path.basename(path), "version": version,
            "record_size": rec_size, "profile_type": ptype, "fw_version": fw,
            "hil_run": bool(ptype & PROFILE_HILRUN),
            "bench_run": bool(ptype & PROFILE_RUN), "tag": tag}


def iter_logged_legs(results_root):
    """Every leg under `results_root` whose sidecar records an SD Run log.

    Yields dicts {report_dir, leg, csv, tag, blg_name, phase, error}. A
    `results_root` that is itself a report folder is searched too."""
    pats = [os.path.join(results_root, "*.csv.meta.json"),
            os.path.join(results_root, "*", "*.csv.meta.json")]
    seen = set()
    for pat in pats:
        for meta_path in sorted(glob.glob(pat)):
            if meta_path in seen:
                continue
            seen.add(meta_path)
            try:
                with open(meta_path, encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                continue
            cfg = (meta.get("config") or {}).get("sd_log") or {}
            if not cfg.get("enabled"):
                continue
            res = (meta.get("results") or {}).get("sd_log") or {}
            label = cfg.get("label") or ""
            leg = cfg.get("leg") or (label.split("/", 1)[1] if "/" in label else label)
            yield {"report_dir": os.path.dirname(meta_path), "leg": leg,
                   "csv": meta_path[:-len(".meta.json")],
                   "tag": cfg.get("tag"), "blg_name": res.get("blg_name"),
                   "phase": res.get("phase"), "error": res.get("error")}


def map_card(card_dir, results_root):
    """[(header, [matching legs])] for every .BLG in `card_dir`."""
    legs = list(iter_logged_legs(results_root))
    by_tag = {}
    for lg in legs:
        by_tag.setdefault(lg["tag"], []).append(lg)
    out = []
    for path in card_blg_paths(card_dir):
        h = read_blg_header(path)
        if h is None:
            continue
        out.append((h, by_tag.get(h["tag"], []) if h["hil_run"] else []))
    return out


def leg_record(report_dir, leg):
    """The sidecar record of one leg (dict) or None."""
    for lg in iter_logged_legs(report_dir):
        if lg["leg"] == leg and os.path.normpath(lg["report_dir"]) == \
                os.path.normpath(report_dir):
            return lg
    return None


def find_blg_by_tag(card_dir, tag):
    """The .BLG files in `card_dir` whose header carries `tag`."""
    return [h for h in (read_blg_header(p) for p in card_blg_paths(card_dir))
            if h is not None and h["hil_run"] and h["tag"] == tag]


# ─────────────────────────────────────────────────────────────────────────────
# WQ-083 Lookahead Fallback Ramp Leg: the a_ref hold from the card log.
#
# The observation frame carries no a_ref, so the D-149 hold (driveFf_aRef held
# at 0 from the WQ-073 clear to the next drive-loop reset) is scored from the
# leg's HLnnnn.BLG (BLG v10 `ff_a_ref`), self-contained in the log:
#   start  the first record whose `ff_la_lookahead_seen` (ff_bits bit3) is 0
#          after a record where it was 1, with |v_sp| >= the zero cutoff: the
#          third 22-byte packet arrived. The scored span begins at the first
#          record after it whose `drive_tick_seq` has moved: the record taken
#          between the packet and the next drive tick still carries the a_ref
#          that tick computed before the clear.
#   end    the first later record with |v_sp| < V_SP_ZERO_THRESH (0.07 m/s,
#          the zero cutoff that ends the hold), exclusive.
# PASS when every record in the span has ff_a_ref == 0.0 exactly, the span
# has at least AREF_HOLD_MIN_RECORDS records, and v_sp moved by at least
# AREF_HOLD_MIN_DV over it (a span on a constant setpoint has a_ref 0 without
# the hold, so it proves nothing).
# ─────────────────────────────────────────────────────────────────────────────
V_SP_ZERO_THRESH = 0.07       # teensy_controller.ino V_SP_ZERO_THRESH
AREF_HOLD_MIN_RECORDS = 100
AREF_HOLD_MIN_DV = 0.1        # m/s of setpoint movement inside the span


def score_aref_hold(records):
    """`records`: an iterable of dicts with float/int `v_sp`,
    `ff_la_lookahead_seen`, `drive_tick_seq` and `ff_a_ref` (the decoded BLG v10
    columns). Returns a dict with `passed`, `detail` and the measured span."""
    recs = list(records)
    i_clr = None
    for i in range(1, len(recs)):
        if (int(recs[i - 1]["ff_la_lookahead_seen"]) == 1
                and int(recs[i]["ff_la_lookahead_seen"]) == 0
                and abs(float(recs[i]["v_sp"])) >= V_SP_ZERO_THRESH):
            i_clr = i
            break
    if i_clr is None:
        return {"passed": False, "span": None,
                "detail": ("no latch clear in motion: no record where "
                           "ff_la_lookahead_seen goes 1 -> 0 with |v_sp| >= "
                           "%.2f m/s" % V_SP_ZERO_THRESH)}
    seq0 = int(recs[i_clr]["drive_tick_seq"])
    i0 = i_clr
    while i0 < len(recs) and int(recs[i0]["drive_tick_seq"]) == seq0:
        i0 += 1
    i1 = i0
    while i1 < len(recs) and abs(float(recs[i1]["v_sp"])) >= V_SP_ZERO_THRESH:
        i1 += 1
    span = recs[i0:i1]
    bad = [k for k, r in enumerate(span) if float(r["ff_a_ref"]) != 0.0]
    vs = [float(r["v_sp"]) for r in span]
    dv = (max(vs) - min(vs)) if vs else 0.0
    ok = (not bad and len(span) >= AREF_HOLD_MIN_RECORDS
          and dv >= AREF_HOLD_MIN_DV and i1 < len(recs))
    detail = ("records %d..%d (clear at record %d, first drive tick after it "
              "at %d; zero cutoff at %s): %d records, v_sp %.3f..%.3f m/s, "
              "%d with ff_a_ref != 0%s"
              % (i0, i1 - 1, i_clr, i0,
                 ("record %d" % i1) if i1 < len(recs) else "NOT REACHED",
                 len(span), min(vs) if vs else 0.0, max(vs) if vs else 0.0,
                 len(bad),
                 ("; first at record %d (ff_a_ref %s)"
                  % (i0 + bad[0], span[bad[0]]["ff_a_ref"])) if bad else ""))
    if not ok and not bad:
        detail += ("; REFUSED: needs >= %d records, v_sp movement >= %.2f m/s "
                   "and the zero cutoff inside the log"
                   % (AREF_HOLD_MIN_RECORDS, AREF_HOLD_MIN_DV))
    return {"passed": ok, "detail": detail, "span": (i0, i1),
            "n_records": len(span), "n_nonzero": len(bad)}


def decoded_records(path):
    """The decoded rows of a BLG v10 file as dicts (decode_benchlog)."""
    import decode_benchlog as dbl
    with open(path, "rb") as fh:
        res = dbl.decode_blg(fh.read())
    cols = res.csv_header.split(",")
    for needed in ("v_sp", "ff_a_ref", "ff_la_lookahead_seen", "drive_tick_seq"):
        if needed not in cols:
            raise ValueError("%s: no %s column (BLG v%s; WQ-083 needs v10)"
                             % (os.path.basename(path), needed,
                                res.header.get("version")))
    return [dict(zip(cols, line.split(","))) for line in res.csv_rows]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("card", help="map every BLG on a card to its HIL leg")
    c.add_argument("card_dir")
    c.add_argument("--results", default="HIL Results",
                   help="the HIL results root (or one report folder)")
    lg = sub.add_parser("leg", help="map one report leg to its BLG")
    lg.add_argument("report_dir")
    lg.add_argument("leg")
    lg.add_argument("--card", default=None, help="a card folder to search")
    tg = sub.add_parser("tag", help="print the run tag of a leg CSV path")
    tg.add_argument("csv_path")
    ah = sub.add_parser("aref-hold",
                        help="WQ-083: score ff_a_ref == 0 from the WQ-073 "
                             "clear to the zero cutoff in a leg's HL log")
    ah.add_argument("report_dir")
    ah.add_argument("leg", nargs="?", default="lookahead-fallback-ramp")
    ah.add_argument("--card", required=True, help="the pulled card folder")
    args = ap.parse_args(argv)

    if args.cmd == "aref-hold":
        rec = leg_record(args.report_dir, args.leg)
        if rec is None:
            print("no SD Run log recorded for leg %r in %s (run it with "
                  "--sd-log on)" % (args.leg, args.report_dir))
            return 1
        hits = find_blg_by_tag(args.card, rec["tag"])
        if len(hits) != 1:
            print("leg %s: tag 0x%08X matches %d files on %s (need exactly 1)"
                  % (args.leg, rec["tag"], len(hits), args.card))
            return 1
        try:
            rows = decoded_records(hits[0]["path"])
        except (OSError, ValueError) as exc:
            print("leg %s: %s" % (args.leg, exc))
            return 1
        res = score_aref_hold(rows)
        print("la_fallback_aref_hold %s: %s (%s)"
              % ("PASS" if res["passed"] else "FAIL", res["detail"],
                 hits[0]["name"]))
        return 0 if res["passed"] else 1

    if args.cmd == "tag":
        t = run_tag(args.csv_path)
        print("0x%08X  %d  %s" % (t, t, run_label(args.csv_path)))
        return 0
    if args.cmd == "leg":
        rec = leg_record(args.report_dir, args.leg)
        if rec is None:
            print("no SD Run log recorded for leg %r in %s (the leg ran without "
                  "--sd-log, or its sidecar is missing)" % (args.leg, args.report_dir))
            return 1
        print("leg %s: tag 0x%08X, BLG %s (phase %s%s)"
              % (args.leg, rec["tag"], rec["blg_name"], rec["phase"],
                 (", error: %s" % rec["error"]) if rec["error"] else ""))
        if args.card:
            hits = find_blg_by_tag(args.card, rec["tag"])
            if not hits:
                print("  no file on %s carries that tag" % args.card)
                return 1
            for h in hits:
                print("  on the card: %s (format v%d, fw %d)"
                      % (h["name"], h["version"], h["fw_version"]))
        return 0
    rows = map_card(args.card_dir, args.results)
    if not rows:
        print("no BLG files in %s" % args.card_dir)
        return 1
    rc = 0
    for h, legs in rows:
        if not h["hil_run"]:
            print("%-12s not a HIL Run log (profile_type 0x%02X)"
                  % (h["name"], h["profile_type"]))
            continue
        if not legs:
            print("%-12s tag 0x%08X -> NO MATCH under %s" % (h["name"], h["tag"], args.results))
            rc = 1
        elif len(legs) > 1:
            print("%-12s tag 0x%08X -> AMBIGUOUS: %s" % (
                h["name"], h["tag"], ", ".join("%s/%s" % (os.path.basename(x["report_dir"]),
                                                          x["leg"]) for x in legs)))
            rc = 1
        else:
            x = legs[0]
            note = "" if x["blg_name"] == h["name"] else (
                " (the sidecar recorded %s: the file was renamed or the card "
                "differs)" % x["blg_name"])
            print("%-12s tag 0x%08X -> %s / %s%s" % (
                h["name"], h["tag"], os.path.basename(x["report_dir"]), x["leg"], note))
    return rc


if __name__ == "__main__":
    sys.exit(main())
