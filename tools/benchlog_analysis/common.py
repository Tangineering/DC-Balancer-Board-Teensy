"""Shared helpers for the bench-log analysis toolkit.

Depends on numpy + stdlib only (the decoder itself, tools/decode_benchlog.py,
is stdlib-only). This module makes tools/decode_benchlog.py importable by
inserting its containing directory onto sys.path -- done lazily inside
_decoder_module() rather than at import time, so importing common.py never
has side effects. (Under the PyInstaller-frozen GUI exe the insert is inert:
decode_benchlog resolves from the bundle via its hidden-import, ahead of any
sys.path entry.)
"""
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

# tools/benchlog_analysis/common.py -> tools/benchlog_analysis -> tools -> repo root
REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = Path(__file__).resolve().parents[1]

DEFAULT_CONFIG = {
    "filters": {
        "share_act_tau_s": 0.020,
        "I_fc_tau_s": 0.010,
        "I_batt_tau_s": 0.010,
    }
}

CSV_COLUMNS = ["t_us", "share_sp", "share_act", "v_sp", "v_act", "I_fc",
               "I_batt", "gFC", "gBT", "V_bus", "I_cmd", "fault_flags",
               "ps_phase", "dc_phase", "trap_phase", "flags"]

# v3 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V3) add four
# source/node voltage channels (V_fc, V_batt, V_chg, V_rgn) after I_cmd.
# load_csv() accepts either layout; the extra columns are simply extra keys
# in the returned dict. figures.charge_regen_and_currents reads two of the
# four (V_chg, V_rgn) and skips itself on pre-v3 data; V_fc/V_batt are still
# unread by any figure. Format v4 changes
# only the .BLG HEADER (adds profileAmp/profileB, surfaced via
# decode_blg().header and the decode_report.txt banner line, not the CSV);
# v4 CSVs are byte-identical in header/layout to v3 CSVs and are matched by
# this same CSV_COLUMNS_V3 branch.
CSV_COLUMNS_V3 = ["t_us", "share_sp", "share_act", "v_sp", "v_act", "I_fc",
                  "I_batt", "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt",
                  "V_chg", "V_rgn", "fault_flags", "ps_phase", "dc_phase",
                  "trap_phase", "flags"]

# v5 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V5, fw v11)
# add u_unsat and drive_x0 after V_rgn (i.e. right before fault_flags).
# load_csv() accepts this layout too; a v5 CSV's returned dict has the
# v3 keys plus these two. Pre-v5 dicts simply lack the keys -- callers that
# want a v5-only figure to skip gracefully on older data should check for
# the keys' presence (see figures.py's version-gated figure).
CSV_COLUMNS_V5 = ["t_us", "share_sp", "share_act", "v_sp", "v_act", "I_fc",
                  "I_batt", "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt",
                  "V_chg", "V_rgn", "u_unsat", "drive_x0", "fault_flags",
                  "ps_phase", "dc_phase", "trap_phase", "flags"]

# v6 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V6, fw v16)
# add encoder_pos, enc_period_ref_us, enc_multi_pitch_count,
# enc_spurious_drop_count after drive_x0 (i.e. still before fault_flags).
# load_csv() accepts this layout too; a v6 CSV's returned dict has the v5
# keys plus these four. Pre-v6 dicts simply lack the keys -- callers that
# want a v6-only figure to skip gracefully on older data should check for
# the keys' presence (see figures.py's version-gated figures).
CSV_COLUMNS_V6 = ["t_us", "share_sp", "share_act", "v_sp", "v_act", "I_fc",
                  "I_batt", "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt",
                  "V_chg", "V_rgn", "u_unsat", "drive_x0", "encoder_pos",
                  "enc_period_ref_us", "enc_multi_pitch_count",
                  "enc_spurious_drop_count", "fault_flags", "ps_phase",
                  "dc_phase", "trap_phase", "flags"]

# v7 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V7, fw v20)
# add enc_edge_count_a, enc_edge_count_b, enc_phase_ewma, enc_duty_a_ewma,
# enc_duty_b_ewma after enc_spurious_drop_count (i.e. still before
# fault_flags). load_csv() accepts this layout too; a v7 CSV's returned
# dict has the v6 keys plus these five. THREE-CLASS FIELD CONTRACT for the
# encoder-diagnostic fields:
#   * boot-monotonic counters (enc_edge_count_a/b): diff for a rate; NEVER
#     cleared by encoderVelReset() -- a negative diff means uint32 wrap or
#     an MCU reset, NOT a mid-run counter clear.
#   * reset-cleared counters (enc_multi_pitch_count,
#     enc_spurious_drop_count): diff for a rate; a negative diff means a
#     mid-run encoderVelReset().
#   * levels (enc_period_ref_us, enc_phase_ewma, enc_duty_a_ewma,
#     enc_duty_b_ewma): read directly, NEVER differenced; the three EWMA
#     levels are cleared by encoderVelReset(). The decoder already divides
#     the EWMA columns by 256, so they arrive as direct pitch/period
#     fractions (healthy: phase ~0.25, duty ~0.50).
# Pre-v7 dicts simply lack the keys -- version-gated figures check for
# their presence (see figures.py).
CSV_COLUMNS_V7 = ["t_us", "share_sp", "share_act", "v_sp", "v_act", "I_fc",
                  "I_batt", "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt",
                  "V_chg", "V_rgn", "u_unsat", "drive_x0", "encoder_pos",
                  "enc_period_ref_us", "enc_multi_pitch_count",
                  "enc_spurious_drop_count", "enc_edge_count_a",
                  "enc_edge_count_b", "enc_phase_ewma", "enc_duty_a_ewma",
                  "enc_duty_b_ewma", "fault_flags", "ps_phase",
                  "dc_phase", "trap_phase", "flags"]

# The SAME v7 record layout, decoded by a decoder that also emits the fw v26
# `share_gov_ceiling` helper column (flags bit7, 0x80 -- a source current ceiling
# was binding on that tick) at the END of the row. It is a DERIVED column, not
# a record field, so the record format and BLG format v7 are unchanged and
# every established column index above is unchanged too.
# BOTH lists are accepted, deliberately: a v7 CSV decoded before the helper
# column existed is still on disk in ingested run folders, and re-ingesting
# every historical run is not a precondition for reading one. A 31-column v7
# CSV therefore parses exactly as it always did, and its returned dict simply
# lacks the `share_gov_ceiling` key -- the same "pre-vN dicts lack the keys"
# contract the version-gated figures already rely on.
CSV_COLUMNS_V7_SHARE_CEILING = CSV_COLUMNS_V7 + ["share_gov_ceiling"]

# v8 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V8, fw v27
# rev 2) add g_clamp_count and k_d after enc_duty_b_ewma (i.e. still before
# fault_flags), and carry the derived `share_gov_ceiling` helper at the end
# of the row exactly as a v7 CSV does -- 34 columns. FIELD CONTRACT: k_d is a
# LEVEL in ohms (the LIVE load-scheduled droop scale this row's gFC/gBT were
# computed with, so r = k_d / (RE_MAX * gFC) recovers the applied ratio);
# g_clamp_count is a SATURATING boot-monotonic counter (diff for a rate, but
# it stops at 65535 rather than wrapping). Pre-v8 dicts simply lack the two
# keys -- the same "pre-vN dicts lack the keys" contract as every bump before
# it. NOTE for any consumer that recovered the applied ratio from the header's
# k_droop_ohm: that is correct only through v7. From v8 the header value is
# the schedule's FLOOR and the per-row k_d is the scale in use.
CSV_COLUMNS_V8 = (CSV_COLUMNS_V7[:CSV_COLUMNS_V7.index("fault_flags")]
                  + ["g_clamp_count", "k_d"]
                  + CSV_COLUMNS_V7[CSV_COLUMNS_V7.index("fault_flags"):]
                  + ["share_gov_ceiling"])

# v9 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V9, fw v28
# rev 5) add selector_bits, enc_dir_sign and enc_dir_flips after k_d, i.e.
# still before fault_flags, and keep the derived `share_gov_ceiling` helper at
# the end of the row -- 37 columns. Every v8 column index is unchanged.
# FIELD CONTRACT (the v6/v7 three-class contract, extended):
#   selector_bits  LEVEL, a bit field -- bit0 selector armed, bit1 fuel cell
#                  selected (0 = battery), bit2 this arm came from the fw v28
#                  rev 5 RE-ENTRY rule rather than a profile start, bit3 an
#                  encoder-sense EEPROM commit is queued, bit4 (fw v28 rev 6) a
#                  SAFETY disarm is refusing a re-arm. Read per row, never
#                  differenced.
#   enc_dir_sign   LEVEL, +1 as wired or -1 after the runaway detector flipped
#                  the sense. SIGNED on the wire: a flipped run reads -1, not
#                  255. v_act in the SAME row already carries the factor, so
#                  this column explains a velocity trace, it does not correct
#                  one.
#   enc_dir_flips  BOOT-MONOTONIC SATURATING counter, clamped at 255.
# Pre-v9 dicts simply lack the three keys -- the same contract as every bump
# before it.
CSV_COLUMNS_V9 = (CSV_COLUMNS_V8[:CSV_COLUMNS_V8.index("fault_flags")]
                  + ["selector_bits", "enc_dir_sign", "enc_dir_flips"]
                  + CSV_COLUMNS_V8[CSV_COLUMNS_V8.index("fault_flags"):])

# v10 decode_benchlog CSVs (tools/decode_benchlog.py CSV_HEADER_V10, fw v39,
# WQ-005) APPEND 27 columns at the very END of the row, after the derived
# `share_gov_ceiling` helper, so every v9 column index is unchanged -- 64
# columns. The tail must equal decode_benchlog.CSV_COLUMNS_V10_TAIL (the
# decoder is the source; this literal follows the module's convention of
# literal column lists). FIELD CONTRACT (the three-class contract, extended):
#   ff_* floats, ff_la_frame, ff_frame, enc_pos_at_last_edge,
#   enc_period_last_us, enc_last_pitches, switch_state, ff_bits and the six
#   ff_* bit columns, loop_period_last_us, drive_tick_last_us  LEVELS;
#   ff_la_micros, enc_last_edge_us  micros() STAMPS (difference modulo 2^32);
#   loop_seq, drive_tick_seq  u8 SEQUENCE counters (difference modulo 256);
#   loop_period_max_us  WINDOWED MAXIMUM since the previous stored record;
#   drive_tick_inherited  DERIVED 0/1: 1 while fewer than two drive-law
#   executions have occurred since record 1 (the value, or the interval it
#   ends, starts before the log), and whenever drive_tick_last_us is 0 --
#   exclude those rows from any drive-tick statistic.
# As float64 arrays the two u32 stamps are exact (< 2^53). Pre-v10 dicts
# simply lack the keys -- the same contract as every bump before it.
CSV_COLUMNS_V10 = CSV_COLUMNS_V9 + [
    "ff_i_ff", "ff_v_err_ref", "ff_v_ref", "ff_a_ref", "ff_x_read",
    "ff_ph_err", "ff_la_micros", "enc_last_edge_us", "enc_pos_at_last_edge",
    "enc_period_last_us", "ff_la_frame", "ff_frame", "loop_period_last_us",
    "loop_period_max_us", "drive_tick_last_us", "loop_seq", "drive_tick_seq",
    "switch_state", "enc_last_pitches", "ff_bits", "ff_path_ffl18",
    "ff_enable", "ff_la_seen", "ff_la_lookahead_seen", "ff_build_ff",
    "ff_build_prototype", "drive_tick_inherited"]

_decoder = None


def _decoder_module():
    """Import tools/decode_benchlog.py as a plain module, on first use.

    sys.path is extended (not restored) so repeated calls are cheap and the
    module identity stays stable across the process -- matches how the
    decoder is imported everywhere else in this package.
    """
    global _decoder
    if _decoder is None:
        tools_dir = str(TOOLS_DIR)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import decode_benchlog
        _decoder = decode_benchlog
    return _decoder


def decode_benchlog_module():
    """Public accessor for the lazily-imported decode_benchlog module."""
    return _decoder_module()


def _deep_fill(dst, defaults):
    """Recursively fill missing keys in dst from defaults, in place.

    Only fills keys absent from dst; never overwrites a key the user (or a
    prior run) already set, even to a value that looks like a default.
    """
    for key, default_val in defaults.items():
        if key not in dst:
            dst[key] = json.loads(json.dumps(default_val))  # deep copy
        elif isinstance(default_val, dict) and isinstance(dst[key], dict):
            _deep_fill(dst[key], default_val)
    return dst


def load_or_create_config(run_dir):
    """Load run_dir/analysis_config.json, creating it from defaults if absent.

    If the file exists, it is loaded as-is and any keys missing relative to
    DEFAULT_CONFIG are filled in IN MEMORY ONLY -- the file on disk is never
    rewritten by this function. This is a hard idempotency requirement: the
    user hand-edits taus in the file and re-runs ingestion, and their edits
    must never be clobbered.

    If the file does not exist, DEFAULT_CONFIG is written to it (indent=2,
    trailing newline) and a copy is returned.
    """
    run_dir = Path(run_dir)
    cfg_path = run_dir / "analysis_config.json"
    if cfg_path.exists():
        try:
            with open(cfg_path, "r") as f:
                cfg = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(
                f"{cfg_path} is not valid JSON ({e}) -- fix or delete the "
                f"file to regenerate it with defaults") from e
        _deep_fill(cfg, DEFAULT_CONFIG)
        return cfg

    # Atomic create: a crash / full disk mid-write must not leave a truncated
    # file behind -- the never-clobber rule above would then refuse to repair
    # it and every later run would fail parsing it.
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    tmp_path = cfg_path.with_suffix(".json.tmp")
    with open(tmp_path, "w") as f:
        json.dump(DEFAULT_CONFIG, f, indent=2)
        f.write("\n")
    os.replace(tmp_path, cfg_path)
    return cfg


def load_csv(csv_path):
    """Parse a decode_benchlog CSV into a dict of float64 numpy arrays.

    Accepts the v1/v2 (16-column, CSV_COLUMNS), v3/v4 (20-column,
    CSV_COLUMNS_V3 -- adds V_fc, V_batt, V_chg, V_rgn after I_cmd), v5
    (22-column, CSV_COLUMNS_V5 -- further adds u_unsat, drive_x0 after
    V_rgn), or v6 (26-column, CSV_COLUMNS_V6 -- further adds encoder_pos,
    enc_period_ref_us, enc_multi_pitch_count, enc_spurious_drop_count after
    drive_x0), or v7 (31-column, CSV_COLUMNS_V7 -- further adds
    enc_edge_count_a, enc_edge_count_b, enc_phase_ewma, enc_duty_a_ewma,
    enc_duty_b_ewma after enc_spurious_drop_count), or v7 decoded with the
    fw v26 helper column (32-column, CSV_COLUMNS_V7_SHARE_CEILING -- appends
    the derived `share_gov_ceiling` after `flags`), or v8 (34-column,
    CSV_COLUMNS_V8 -- further adds g_clamp_count, k_d after
    enc_duty_b_ewma, plus the same trailing share_gov_ceiling helper), or
    v9 (37-column, CSV_COLUMNS_V9 -- further adds selector_bits,
    enc_dir_sign, enc_dir_flips after k_d), or v10 (64-column,
    CSV_COLUMNS_V10 -- appends the fw v39 feedforward, encoder pitch-map,
    loop-period, switch-state and ff_bits columns after share_gov_ceiling)
    header; the matching column list is used to parse the rest of
    the file, so a v1/v2 CSV's returned dict has exactly the same 16 keys
    it always has, a v3/v4 CSV's dict additionally has the four voltage
    keys, a v5 CSV's dict additionally has u_unsat/drive_x0, a v6 CSV's
    dict additionally has the four encoder-diagnostic keys, and a v7 CSV's
    dict additionally has the two per-channel edge-counter keys and the
    three phase/duty EWMA level keys. Blank cells
    (v_sp, v_act, ps_phase, dc_phase, trap_phase can all be blank per the
    decoder's CSV format) become NaN. A derived key
    t_s = (t_us - t_us[0]) / 1e6 (seconds since the first sample) is added.
    """
    with open(csv_path, "r", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    if header == CSV_COLUMNS:
        columns = CSV_COLUMNS
    elif header == CSV_COLUMNS_V3:
        columns = CSV_COLUMNS_V3
    elif header == CSV_COLUMNS_V5:
        columns = CSV_COLUMNS_V5
    elif header == CSV_COLUMNS_V6:
        columns = CSV_COLUMNS_V6
    elif header == CSV_COLUMNS_V7:
        columns = CSV_COLUMNS_V7
    elif header == CSV_COLUMNS_V7_SHARE_CEILING:
        columns = CSV_COLUMNS_V7_SHARE_CEILING
    elif header == CSV_COLUMNS_V8:
        columns = CSV_COLUMNS_V8
    elif header == CSV_COLUMNS_V9:
        columns = CSV_COLUMNS_V9
    elif header == CSV_COLUMNS_V10:
        columns = CSV_COLUMNS_V10
    else:
        raise ValueError(
            f"unexpected CSV header in {csv_path}: {header!r}, "
            f"expected {CSV_COLUMNS!r} (v1/v2), {CSV_COLUMNS_V3!r} (v3/v4), "
            f"{CSV_COLUMNS_V5!r} (v5), {CSV_COLUMNS_V6!r} (v6), "
            f"{CSV_COLUMNS_V7!r} (v7), "
            f"{CSV_COLUMNS_V7_SHARE_CEILING!r} (v7 + fw v26 share_gov_ceiling), "
            f"{CSV_COLUMNS_V8!r} (v8), "
            f"{CSV_COLUMNS_V9!r} (v9), "
            f"or {CSV_COLUMNS_V10!r} (v10)")

    n = len(rows)
    data = {col: np.full(n, np.nan, dtype=np.float64) for col in columns}
    for i, row in enumerate(rows):
        if len(row) != len(columns):
            # A short row means a partially-written CSV (e.g. ingest was
            # interrupted mid-write); silently zipping it would leave the
            # missing columns as garbage that plots as real data.
            raise ValueError(
                f"{csv_path}: row {i + 2} has {len(row)} cells, expected "
                f"{len(columns)} -- partial/corrupt CSV, re-ingest the .BLG")
        for col, cell in zip(columns, row):
            data[col][i] = float(cell) if cell != "" else np.nan

    if n > 0:
        # t_us is micros() and wraps every 2^32 us (~71.6 min); the decoder is
        # deliberately wrap-safe, so a run CAN straddle a wrap. Rebuild elapsed
        # time from the modular per-sample steps rather than raw differences.
        t_us = data["t_us"]
        steps = np.diff(t_us) % 2.0**32
        data["t_s"] = np.concatenate(([0.0], np.cumsum(steps))) / 1.0e6
    else:
        data["t_s"] = np.empty(0, dtype=np.float64)

    return data


def lowpass(x, t_s, tau_s):
    """Single-pole causal IIR low-pass filter, per-sample dt from t_s.

    y[n] = y[n-1] + (1 - exp(-dt_n / tau)) * (x[n] - y[n-1])

    - tau_s <= 0 returns an unfiltered copy of x.
    - dt_n <= 0 (non-increasing timestamp) holds the previous output.
    - NaN input holds the filter state (does not reset it) and produces a
      NaN output at that sample; the first valid (non-NaN) sample
      initializes y to x at that sample. dt is measured from the last VALID
      sample, so the filter advances by the full elapsed time across a NaN
      gap instead of a single nominal sample period.
    """
    x = np.asarray(x, dtype=np.float64)
    t_s = np.asarray(t_s, dtype=np.float64)
    if x.shape != t_s.shape:
        raise ValueError(
            f"lowpass: x and t_s must have the same shape "
            f"({x.shape} vs {t_s.shape})")
    n = x.shape[0]
    y = np.empty(n, dtype=np.float64)

    if tau_s <= 0:
        y[:] = x
        return y

    have_state = False
    state = np.nan
    t_last_valid = np.nan
    for i in range(n):
        xi = x[i]
        if np.isnan(xi):
            y[i] = np.nan
            continue
        if not have_state:
            state = xi
            have_state = True
            t_last_valid = t_s[i]
            y[i] = state
            continue
        dt = t_s[i] - t_last_valid
        if dt <= 0:
            y[i] = state
            continue
        alpha = 1.0 - np.exp(-dt / tau_s)
        state = state + alpha * (xi - state)
        t_last_valid = t_s[i]
        y[i] = state

    return y
