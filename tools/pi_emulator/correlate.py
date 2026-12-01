"""Correlate emulator run folders with the board's RLnnnn.BLG files, both ways
(WQ-076; the bench counterpart of tools/hil_sd_log.py).

A bench Run log carries no run tag (the State-1 'L' route writes tag 0;
.ino runLogArm(LOG_TYPE_RUN, 0u)), so the join uses two keys:
  * the file name the board printed ("[SD] logging -> RLnnnn.BLG"), which the
    run's sidecar records (results.run_log.blg_name), and
  * the BLG header's start_millis (offset 8), which must lie within
    +/- MATCH_WINDOW_MS of the Teensy millis() the emulator read from telemetry
    when that line arrived (results.run_log.teensy_ms_at_open).
The name alone repeats across cards (a card-wide counter); the name plus the
millis window does not, except across a reboot with the same counter value.
Stdlib only; prints ASCII.
"""

import glob
import io
import json
import os
import struct

BLG_MAGIC = b"BLG1"
PROFILE_RUN = 0x10
MATCH_WINDOW_MS = 3000


def read_blg_header(path):
    try:
        with io.open(path, "rb") as fh:
            hdr = fh.read(32)
    except OSError:
        return None
    if len(hdr) < 32 or hdr[:4] != BLG_MAGIC:
        return None
    return {"name": os.path.basename(path), "path": path, "version": hdr[4],
            "profile_type": hdr[6],
            "start_millis": struct.unpack_from("<I", hdr, 8)[0],
            "fw_version": struct.unpack_from("<H", hdr, 18)[0],
            "bench_run": bool(hdr[6] & PROFILE_RUN)}


def load_runs(runs_dir):
    runs = []
    for side in sorted(glob.glob(os.path.join(runs_dir, "*", "sidecar.json"))):
        try:
            with io.open(side, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        res = d.get("results") or {}
        rl = res.get("run_log") or {}
        runs.append({"folder": os.path.dirname(side), "label": d.get("run_label"),
                     "blg_name": rl.get("blg_name"),
                     "teensy_ms_at_open": rl.get("teensy_ms_at_open"),
                     "profile": (d.get("config") or {}).get("profile", {}).get("key")})
    return runs


def match(hdr, run):
    if not run["blg_name"] or run["blg_name"].upper() != hdr["name"].upper():
        return None
    ms = run["teensy_ms_at_open"]
    if ms is None:
        return "name only (no Teensy millis recorded)"
    if abs(int(hdr["start_millis"]) - int(ms)) <= MATCH_WINDOW_MS:
        return "name + millis"
    return None


def card_headers(card_dir):
    """The BLG headers of the card folder's *.BLG files (unreadable files and
    files that are not BLG are left out).  Reads only; never changes the card."""
    files = []
    seen = set()
    for p in sorted(glob.glob(os.path.join(card_dir, "*.BLG")) + glob.glob(os.path.join(card_dir, "*.blg"))):
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k)
            files.append(p)
    return [h for h in (read_blg_header(p) for p in files) if h is not None]


def correlate(card_dir, runs_dir):
    hdrs = card_headers(card_dir)
    runs = load_runs(runs_dir)
    card_to_run = []
    for h in hdrs:
        if not h["bench_run"]:
            card_to_run.append((h, None, "not a bench Run log (RL)"))
            continue
        hits = [(r, m) for r in runs for m in [match(h, r)] if m]
        if len(hits) == 1:
            card_to_run.append((h, hits[0][0], hits[0][1]))
        elif hits:
            card_to_run.append((h, None, "AMBIGUOUS: %d run folders" % len(hits)))
        else:
            card_to_run.append((h, None, "NO MATCH"))
    run_to_card = []
    for r in runs:
        hits = [h for h in hdrs if h["bench_run"] and match(h, r)]
        run_to_card.append((r, hits[0] if len(hits) == 1 else None,
                            "found" if len(hits) == 1 else
                            ("no Run log recorded" if not r["blg_name"] else
                             ("AMBIGUOUS" if hits else "not on this card"))))
    return card_to_run, run_to_card


def print_report(card_to_run, run_to_card, out=print):
    out("Card file -> run folder")
    for h, r, why in card_to_run:
        out("  %-12s start_ms=%-10d fw=%-5d %s%s" % (
            h["name"], h["start_millis"], h["fw_version"],
            (os.path.basename(r["folder"]) + "  ") if r else "", why))
    out("Run folder -> card file")
    for r, h, why in run_to_card:
        out("  %-48s %-12s %s" % (os.path.basename(r["folder"]),
                                  h["name"] if h else (r["blg_name"] or "-"), why))
