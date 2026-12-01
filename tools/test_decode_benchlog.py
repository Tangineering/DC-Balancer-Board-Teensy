#!/usr/bin/env python3
"""Stdlib-only self-test for decode_benchlog.py.

Generates synthetic .BLG files in a temp dir and runs the real decoder
against them as a subprocess (exactly how a user invokes it), asserting on
its stdout (CSV) and stderr (diagnostics). No pytest/unittest dependency,
in the spirit of the C++ host-native suite (test/test_main.cpp): plain
assert() + a PASS/FAIL counter (plus a separate SKIP counter for checks
that need an optional real checked-in log file that may be absent in a
sparse checkout -- see (t) below).

Run: python tools/test_decode_benchlog.py
Exit code 0 on all-pass, 1 on any failure.

Covers (per docs/reviews/firmware/run-001-2026-08-10.md FW-R1-F2 / N2):
  (a) a synthetic valid 40 s run whose t_us STRADDLES the uint32 micros()
      wrap -- must decode every record and find the trailer, no warnings.
  (b) a brownout file (real records followed by stale/garbage bytes, no
      trailer) -- must stop exactly at the true end and warn about it.
  (c) close_reason 6 decodes as "io_error".
  (d) gap statistics (max_interval_us / missed_periods) for a file with
      one 50 ms gap.

Format-v3 coverage (fw v5 round, adds V_fc/V_batt/V_chg/V_rgn):
  (f) v3 header parse (record_size=68, fw_version).
  (g) v3 record decode, including the four new voltage fields, and CSV
      column count/order.
  (h) v3 trailer detection (same sentinel mechanism, now inside a 68 B
      record).
  (i) v3 truncated-file handling (brownout path, mirrors (b)).
  (j) regression: v1/v2 decoding is byte-for-byte unchanged after adding
      v3 support.

Format-v4 coverage (fw v6 round, adds header-only profileAmp/profileB;
RECORD format unchanged from v3):
  (k) header parse with both param-valid bits set: profile_amp/profile_b
      decoded and reported in the banner, at both the API and CLI level.
  (l) amp-only valid (bit0 set, bit1 clear): profile_b reports None and is
      absent from the banner even though its raw float bytes are non-zero.
  (m) neither valid (both bits clear): both params None, banner has no
      profile_amp/profile_b text, version=4 still reported.
  (n) record decode equivalence: a v4 file's records decode to the exact
      same csv_rows/csv_header as an equivalent v3 file (record format is
      byte-identical between v3 and v4).
  (o) v4 record_size/version self-consistency hard error, mirroring (h)
      for v3.
  v1/v2/v3 regression: byte-identical CLI output (CSV + stderr report) was
  verified separately against a real checked-in log per version
  (logs/PS0001.BLG v1, logs/TP0041.BLG v2, logs/TP0074.BLG v3) via filecmp
  against the pre-v4 decoder -- not re-checked here since that comparison
  needs the pre-change decoder binary, not just this test file.

Format-v6 coverage (fw v16 round, adds encoder_pos, enc_period_ref_us,
enc_multi_pitch_count, enc_spurious_drop_count -- 92 B record; header
unchanged from v4/v5):
  (p) header parse: record_size=92, version=6, fw_version, profileAmp/
      profileB carried through the same v4 header path unmodified.
  (q) record decode: the four new fields at their documented CSV positions
      (indices 17-20, right after u_unsat/drive_x0), and the 26-column
      CSV_HEADER_V6.
  (r) v6 record_size/version self-consistency hard error, mirroring (o)
      for v4.
  (s) v5 regression: v5 decode (header + 22-column CSV) is byte-for-byte
      unchanged after adding v6 support.
  (t) v5 real-log regression: logs/ML0146.BLG (a real checked-in fw v14
      capture) decodes to CSV content byte-for-byte identical to the
      committed logs/ML0146/ML0146.csv -- catches a future v5 regression
      that a synthetic-only round-trip (s) would not, since (s) packs and
      decodes with the SAME test file's assumptions about the v5 layout.
      SKIPPED (not failed) if either file is absent, e.g. a sparse
      checkout without logs/.

Format-v7 coverage (fw v20 round, adds enc_edge_count_a, enc_edge_count_b
(u32 boot-monotonic counters) and enc_phase_ewma, enc_duty_a_ewma,
enc_duty_b_ewma (u16 1/256 fixed-point LEVELS) -- 106 B record; header
unchanged from v4/v5/v6):
  (u) header parse: record_size=106, version=7, fw_version/profileAmp/
      profileB carried through the same v4 header path unmodified.
  (v) record decode: the five new fields at their documented CSV positions
      (indices 21-25, right after enc_spurious_drop_count), the 32-column
      CSV_HEADER_V7, and the fixed-point /256 exactness of the three EWMA
      level columns (fp 64 -> 0.25, fp 128 -> 0.5).
  (w) near-wrap u32 values (e.g. 0xFFFFFFF0) decode as large unsigned
      values, not negatives -- the counters are boot-monotonic u32s and a
      negative DIFF across the wrap is a consumer-side concern, not a
      decode transform.
  (x) v7 record_size/version self-consistency hard error, mirroring (r).
  (aa) fw v26 flags bit7 (0x80): the derived `share_gov_ceiling` tail column
      on v7 rows -- set and clear records, per-record independence,
      coexistence with bits 0-6, pre-v26 v7 logs reading 0, and v5/v6
      keeping their own layouts.
  (y) v6 regression: v6 decode (header + 26-column CSV) is unchanged after
      adding v7 support.
"""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DECODER = HERE / "decode_benchlog.py"
# tools/test_decode_benchlog.py -> tools -> repo root
REPO_ROOT = HERE.parent

MAGIC = b"BLG1"
HEADER_FMT = "<4sBBBBIIH"
HEADER_SIZE = 32
RECORD_FMT = "<I10fHBBBB2x"
RECORD_SIZE = 52
RECORD_FMT_V3 = "<I14fHBBBB2x"
RECORD_SIZE_V3 = 68
RECORD_FMT_V5 = "<I14fHBBBB2xff"
RECORD_SIZE_V5 = 76
RECORD_FMT_V6 = "<I14fHBBBB2xffiIII"
RECORD_SIZE_V6 = 92
RECORD_FMT_V7 = "<I14fHBBBB2xffiIIIIIHHH"
RECORD_SIZE_V7 = 106
TRAILER_FMT = "<IIIBBI"
CSV_HEADER_V3 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,fault_flags,ps_phase,"
                  "dc_phase,trap_phase,flags")
CSV_HEADER_V5 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "fault_flags,ps_phase,dc_phase,trap_phase,flags")
CSV_HEADER_V6 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                  "enc_spurious_drop_count,fault_flags,ps_phase,dc_phase,"
                  "trap_phase,flags")
CSV_HEADER_V7 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                  "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                  "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                  "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                  "share_gov_ceiling")
RECORD_FMT_V8 = "<I14fHBBBB2xffiIIIIIHHHHf"
RECORD_SIZE_V8 = 112
RECORD_FMT_V9 = "<I14fHBBBB2xffiIIIIIHHHHfBbBB"
RECORD_SIZE_V9 = 116
CSV_HEADER_V8 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                 "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                 "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                 "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                 "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                 "g_clamp_count,k_d,"
                 "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                 "share_gov_ceiling")

_passed = 0
_failed = 0
_skipped = 0


def check(name, cond, detail=""):
    global _passed, _failed
    if cond:
        _passed += 1
        print(f"PASS: {name}")
    else:
        _failed += 1
        print(f"FAIL: {name}" + (f" -- {detail}" if detail else ""))


def skip(name, reason):
    """Report a test (or check) as SKIPPED -- counted separately from both
    PASS and FAIL, so a sparse checkout without logs/ doesn't fail the
    suite, but the skip is still visible (not silently absorbed into the
    pass count)."""
    global _skipped
    _skipped += 1
    print(f"SKIP: {name} -- {reason}")


def pack_header(profile_type=1, start_millis=0, start_micros=0,
                 k_droop_x1000=300):
    hdr = struct.pack(HEADER_FMT, MAGIC, 1, RECORD_SIZE, profile_type, 0,
                       start_millis, start_micros, k_droop_x1000)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    assert len(hdr) == HEADER_SIZE
    return hdr


def pack_record(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                 i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                 i_cmd=0.0, fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                 trap_phase=0xFF, flags=0):
    rec = struct.pack(RECORD_FMT, t_us & 0xFFFFFFFF, share_sp, share_act,
                       v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                       fault_flags, ps_phase, dc_phase, trap_phase, flags)
    assert len(rec) == RECORD_SIZE
    return rec


def pack_trailer(records_written, dropped, close_reason, error_code=0,
                  abandoned=0, record_size=RECORD_SIZE):
    body = struct.pack(TRAILER_FMT, 0xFFFFFFFF, records_written, dropped,
                        close_reason, error_code, abandoned)
    body += b"\x00" * (record_size - len(body))
    assert len(body) == record_size
    return body


def pack_header_v3(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=1):
    hdr = struct.pack(HEADER_FMT, MAGIC, 3, RECORD_SIZE_V3, profile_type, 0,
                       start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    assert len(hdr) == HEADER_SIZE
    return hdr


def pack_record_v3(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                    i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                    i_cmd=0.0, v_fc=12.5, v_batt=8.0, v_chg=12.0, v_rgn=0.5,
                    fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                    trap_phase=0xFF, flags=0):
    rec = struct.pack(RECORD_FMT_V3, t_us & 0xFFFFFFFF, share_sp, share_act,
                       v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                       v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
                       dc_phase, trap_phase, flags)
    assert len(rec) == RECORD_SIZE_V3
    return rec


def pack_header_v4(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=1, param_flags=0x03,
                    profile_amp=6.0, profile_b=0.15):
    """v4 header: byte 7 (pad in v1-v3) becomes param_flags (bit0=amp
    valid, bit1=b valid); bytes 20-23/24-27 carry the two LE f32 params.
    Record format/size is unchanged from v3 (RECORD_SIZE_V3)."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 4, RECORD_SIZE_V3, profile_type,
                       param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_header_v5(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=1, param_flags=0x03,
                    profile_amp=6.0, profile_b=0.15):
    """v5 header: byte-identical to v4 (see pack_header_v4) except
    record_size=76 (v5's own record layout)."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 5, RECORD_SIZE_V5, profile_type,
                       param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v5(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                    i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                    i_cmd=0.0, v_fc=12.5, v_batt=8.0, v_chg=12.0, v_rgn=0.5,
                    fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                    trap_phase=0xFF, flags=0, u_unsat=0.0, drive_x0=0.0):
    rec = struct.pack(RECORD_FMT_V5, t_us & 0xFFFFFFFF, share_sp, share_act,
                       v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                       v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
                       dc_phase, trap_phase, flags, u_unsat, drive_x0)
    assert len(rec) == RECORD_SIZE_V5
    return rec


def pack_header_v6(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=1, param_flags=0x03,
                    profile_amp=6.0, profile_b=0.15):
    """v6 header: byte-identical to v4/v5 (see pack_header_v4/v5) except
    record_size=92 (v6's own record layout)."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 6, RECORD_SIZE_V6, profile_type,
                       param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v6(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                    i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                    i_cmd=0.0, v_fc=12.5, v_batt=8.0, v_chg=12.0, v_rgn=0.5,
                    fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                    trap_phase=0xFF, flags=0, u_unsat=0.0, drive_x0=0.0,
                    encoder_pos=0, enc_period_ref_us=0,
                    enc_multi_pitch_count=0, enc_spurious_drop_count=0):
    rec = struct.pack(RECORD_FMT_V6, t_us & 0xFFFFFFFF, share_sp, share_act,
                       v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                       v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
                       dc_phase, trap_phase, flags, u_unsat, drive_x0,
                       encoder_pos, enc_period_ref_us & 0xFFFFFFFF,
                       enc_multi_pitch_count & 0xFFFFFFFF,
                       enc_spurious_drop_count & 0xFFFFFFFF)
    assert len(rec) == RECORD_SIZE_V6
    return rec


def pack_header_v7(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=1, param_flags=0x03,
                    profile_amp=6.0, profile_b=0.15):
    """v7 header: byte-identical to v4/v5/v6 (see pack_header_v4) except
    record_size=106 (v7's own record layout)."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 7, RECORD_SIZE_V7, profile_type,
                       param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v7(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                    i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                    i_cmd=0.0, v_fc=12.5, v_batt=8.0, v_chg=12.0, v_rgn=0.5,
                    fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                    trap_phase=0xFF, flags=0, u_unsat=0.0, drive_x0=0.0,
                    encoder_pos=0, enc_period_ref_us=0,
                    enc_multi_pitch_count=0, enc_spurious_drop_count=0,
                    enc_edge_count_a=0, enc_edge_count_b=0,
                    enc_phase_ewma=64, enc_duty_a_ewma=128,
                    enc_duty_b_ewma=128):
    rec = struct.pack(RECORD_FMT_V7, t_us & 0xFFFFFFFF, share_sp, share_act,
                       v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                       v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
                       dc_phase, trap_phase, flags, u_unsat, drive_x0,
                       encoder_pos, enc_period_ref_us & 0xFFFFFFFF,
                       enc_multi_pitch_count & 0xFFFFFFFF,
                       enc_spurious_drop_count & 0xFFFFFFFF,
                       enc_edge_count_a & 0xFFFFFFFF,
                       enc_edge_count_b & 0xFFFFFFFF,
                       enc_phase_ewma & 0xFFFF,
                       enc_duty_a_ewma & 0xFFFF,
                       enc_duty_b_ewma & 0xFFFF)
    assert len(rec) == RECORD_SIZE_V7
    return rec


CSV_HEADER_V9 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                 "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                 "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                 "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                 "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                 "g_clamp_count,k_d,selector_bits,enc_dir_sign,enc_dir_flips,"
                 "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                 "share_gov_ceiling")


def pack_header_v9(profile_type=1, start_millis=0, start_micros=0,
                   k_droop_x1000=300, fw_version=28, param_flags=0x03,
                   profile_amp=6.0, profile_b=0.15):
    """v9 header: byte-identical to v4 through v8 except record_size=116."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 9, RECORD_SIZE_V9, profile_type,
                      param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v9(t_us, selector_bits=0, enc_dir_sign=1, enc_dir_flips=0,
                   spare=0, **kw):
    """The v8 record with the four fw v28 rev 5 bytes appended. Built by
    re-packing the v8 body so a divergence between the two layouts in this
    test file is impossible by construction."""
    body = pack_record_v8(t_us, **kw)
    rec = body + struct.pack("<BbBB", selector_bits & 0xFF, enc_dir_sign,
                             enc_dir_flips & 0xFF, spare & 0xFF)
    assert len(rec) == RECORD_SIZE_V9
    return rec


def pack_header_v8(profile_type=1, start_millis=0, start_micros=0,
                   k_droop_x1000=300, fw_version=27, param_flags=0x03,
                   profile_amp=6.0, profile_b=0.15):
    """v8 header: byte-identical to v4/v5/v6/v7 (see pack_header_v4) except
    record_size=112 (v8's own record layout). k_droop_x1000 keeps its offset
    and its units; from fw v27 rev 2 it means the load schedule's FLOOR
    rather than the scale in use, which is per-record."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 8, RECORD_SIZE_V8, profile_type,
                      param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v8(t_us, share_sp=0.5, share_act=0.5, v_sp=0.0, v_act=0.0,
                   i_fc=0.0, i_batt=0.0, gfc=0.0, gbt=0.0, v_bus=17.5,
                   i_cmd=0.0, v_fc=12.5, v_batt=8.0, v_chg=12.0, v_rgn=0.5,
                   fault_flags=0, ps_phase=0xFF, dc_phase=0xFF,
                   trap_phase=0xFF, flags=0, u_unsat=0.0, drive_x0=0.0,
                   encoder_pos=0, enc_period_ref_us=0,
                   enc_multi_pitch_count=0, enc_spurious_drop_count=0,
                   enc_edge_count_a=0, enc_edge_count_b=0,
                   enc_phase_ewma=64, enc_duty_a_ewma=128,
                   enc_duty_b_ewma=128, g_clamp_count=0, k_d=0.30):
    rec = struct.pack(RECORD_FMT_V8, t_us & 0xFFFFFFFF, share_sp, share_act,
                      v_sp, v_act, i_fc, i_batt, gfc, gbt, v_bus, i_cmd,
                      v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
                      dc_phase, trap_phase, flags, u_unsat, drive_x0,
                      encoder_pos, enc_period_ref_us & 0xFFFFFFFF,
                      enc_multi_pitch_count & 0xFFFFFFFF,
                      enc_spurious_drop_count & 0xFFFFFFFF,
                      enc_edge_count_a & 0xFFFFFFFF,
                      enc_edge_count_b & 0xFFFFFFFF,
                      enc_phase_ewma & 0xFFFF,
                      enc_duty_a_ewma & 0xFFFF,
                      enc_duty_b_ewma & 0xFFFF,
                      g_clamp_count & 0xFFFF, k_d)
    assert len(rec) == RECORD_SIZE_V8
    return rec


def run_decoder(blg_path):
    proc = subprocess.run(
        [sys.executable, str(DECODER), str(blg_path)],
        capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def write_blg(tmpdir, name, data):
    path = Path(tmpdir) / name
    path.write_bytes(data)
    return path


def test_wrap_straddle(tmpdir):
    """(a) A clean 40 s / 1 kHz run whose t_us straddles the uint32 wrap
    must decode ALL records and find the trailer, with no warnings."""
    n = 40_000  # 40 s at 1 kHz
    start = (2**32) - 20_000_000
    data = pack_header(profile_type=4)
    for i in range(n):
        t_us = (start + i * 1000) & 0xFFFFFFFF
        assert t_us != 0xFFFFFFFF  # never land on the sentinel by construction
        data += pack_record(t_us)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1)

    path = write_blg(tmpdir, "wrap.BLG", data)
    rc, out, err = run_decoder(path)

    lines = [l for l in out.splitlines() if l]
    check("wrap: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("wrap: emits all records", len(lines) - 1 == n,
          f"csv data rows={len(lines) - 1}, expected {n}")
    check("wrap: records read == n", f"records read: {n}" in err, err)
    check("wrap: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)
    check("wrap: no truncation warning", "WARNING: no trailer" not in err, err)
    check("wrap: no stale-content warning", "stopped at record" not in err, err)
    check("wrap: no records_written mismatch warning",
          "!= records actually read" not in err, err)
    check("wrap: max_interval_us=1000 (steady 1 kHz, no false gap)",
          "max_interval_us=1000" in err, err)
    check("wrap: missed_periods=0", "missed_periods=0" in err, err)


def test_brownout(tmpdir):
    """(b) Real records followed by garbage/stale tail, no trailer: decoder
    must stop at the true end and warn about truncation."""
    m = 100
    data = pack_header(profile_type=1)
    for i in range(m):
        data += pack_record(i * 1000)
    # Stale/garbage tail: two record-sized chunks of 0xAA bytes. Interpreted
    # as t_us this is a huge value, far outside MAX_GAP_US from the last
    # real record's t_us (99000), so the decoder must reject it as garbage.
    data += b"\xAA" * (2 * RECORD_SIZE)
    # No trailer appended -- simulates a brownout mid-run.

    path = write_blg(tmpdir, "brownout.BLG", data)
    rc, out, err = run_decoder(path)

    lines = [l for l in out.splitlines() if l]
    check("brownout: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("brownout: stops at true end (m records, not m+2 garbage rows)",
          len(lines) - 1 == m, f"csv data rows={len(lines) - 1}, expected {m}")
    check("brownout: records read == m", f"records read: {m}" in err, err)
    check("brownout: truncation warning present",
          "WARNING: no trailer found" in err, err)
    check("brownout: stopped-at-record warning present",
          f"stopped at record {m}" in err, err)


def test_io_error_close_reason(tmpdir):
    """(c) close_reason 6 decodes as io_error."""
    data = pack_header(profile_type=2)
    data += pack_trailer(records_written=0, dropped=0, close_reason=6,
                          error_code=3)
    path = write_blg(tmpdir, "io_error.BLG", data)
    rc, out, err = run_decoder(path)
    check("io_error: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("io_error: close_reason=io_error in trailer summary",
          "close_reason=io_error" in err, err)


def test_gap_statistics(tmpdir):
    """(d) A file with one 50 ms gap reports max_interval_us=50000 and
    missed_periods=49 (49 missed 1 kHz control ticks)."""
    data = pack_header(profile_type=1)
    t = 0
    times = [0, 1000, 2000, 3000, 4000]  # steady 1 kHz run-in
    t = times[-1] + 50_000               # the one 50 ms gap
    times.append(t)
    for extra in (1000, 2000):           # resume steady 1 kHz
        t += 1000
        times.append(t)
    for t_us in times:
        data += pack_record(t_us)
    data += pack_trailer(records_written=len(times), dropped=0,
                          close_reason=1)

    path = write_blg(tmpdir, "gap.BLG", data)
    rc, out, err = run_decoder(path)
    check("gap: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("gap: max_interval_us=50000", "max_interval_us=50000" in err, err)
    check("gap: missed_periods=49", "missed_periods=49" in err, err)


def test_decode_blg_api(tmpdir):
    """(e) The importable decode_blg() API (used by tools/benchlog_analysis)
    must expose the same decode as the CLI: header fields, trailer dict,
    csv_rows matching the CLI's stdout, report_lines matching the CLI's
    stderr byte-for-byte, un-prefixed warnings, and ValueError (not
    sys.exit) on a bad file."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 100
    data = pack_header(profile_type=2, start_millis=42, start_micros=4242,
                        k_droop_x1000=305)
    for i in range(n):
        data += pack_record(1000 + i * 1000)
    data += pack_trailer(records_written=n + 1, dropped=3, close_reason=2)
    path = write_blg(tmpdir, "api.BLG", data)

    res = db.decode_blg(data)
    check("api: header fields", res.header == {
        "version": 1, "record_size": RECORD_SIZE, "profile_type": 2,
        "start_millis": 42, "start_micros": 4242, "k_droop_ohm": 0.305,
        "fw_version": None, "profile_amp": None, "profile_b": None,
        "hil_build": False},
        repr(res.header))

    # Format v2: fw_version parsed from offset 18 and reported.
    data_v2 = bytearray(data)
    data_v2[4] = 2
    struct.pack_into("<H", data_v2, 18, 7)
    res_v2 = db.decode_blg(bytes(data_v2))
    check("api: v2 header parses fw_version",
          res_v2.header["version"] == 2 and res_v2.header["fw_version"] == 7,
          repr(res_v2.header))
    check("api: v2 report line carries fw_version",
          any("fw_version=7" in l for l in res_v2.report_lines),
          repr(res_v2.report_lines[:1]))
    check("api: v1 report line marks pre-versioning",
          any("fw_version=pre-versioning" in l for l in res.report_lines),
          repr(res.report_lines[:1]))
    # An unknown future version still hard-errors (v3 is now supported --
    # see test_v3_* below -- so this probes an actually-unsupported version).
    data_v99 = bytearray(data)
    data_v99[4] = 99
    try:
        db.decode_blg(bytes(data_v99))
        check("api: v99 raises ValueError", False, "no exception")
    except ValueError as e:
        check("api: v99 raises ValueError", "unsupported version 99" in str(e))
    check("api: records_read", res.records_read == n)
    check("api: csv_rows count", len(res.csv_rows) == n)
    check("api: trailer dict", res.trailer == {
        "records_written": n + 1, "dropped": 3, "close_reason": 2,
        "close_reason_str": "stop", "error_code": 0, "abandoned": 0},
        repr(res.trailer))
    check("api: mismatch warning present, un-prefixed",
          len(res.warnings) == 1
          and res.warnings[0].startswith("WARNING: trailer records_written")
          and "[decode_benchlog]" not in res.warnings[0],
          repr(res.warnings))

    # report_lines must be exactly what the CLI prints to stderr.
    rc, out, err = run_decoder(path)
    check("api: report_lines == CLI stderr",
          "\n".join(res.report_lines) + "\n" == err,
          f"api={res.report_lines!r} cli={err!r}")
    csv_body = [l for l in out.splitlines()[1:] if l]
    check("api: csv_rows == CLI stdout rows", res.csv_rows == csv_body)

    # Hard errors raise ValueError from the API (the CLI wraps them).
    try:
        db.decode_blg(b"XXXX" + data[4:])
        check("api: bad magic raises ValueError", False, "no exception")
    except ValueError as e:
        check("api: bad magic raises ValueError", "bad magic" in str(e))


def test_v3_basic(tmpdir):
    """(f)(g) v3 header + record decode: record_size=68, fw_version, the
    four new voltage fields at their documented CSV positions, and the
    20-column v3 CSV header."""
    n = 50
    data = pack_header_v3(profile_type=4, fw_version=5)
    for i in range(n):
        data += pack_record_v3(t_us=i * 1000, share_sp=0.4, share_act=0.42,
                                i_fc=1.1, i_batt=0.9, v_fc=12.345,
                                v_batt=8.05, v_chg=12.1, v_rgn=0.55)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V3)

    path = write_blg(tmpdir, "v3.BLG", data)
    rc, out, err = run_decoder(path)
    lines = out.splitlines()

    check("v3: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v3: csv header is the 20-column v3 header",
          lines[0] == CSV_HEADER_V3, lines[0])
    data_rows = lines[1:]
    check("v3: emits all records", len(data_rows) == n,
          f"csv data rows={len(data_rows)}, expected {n}")

    first_fields = data_rows[0].split(",")
    check("v3: row has 20 fields", len(first_fields) == 20,
          repr(first_fields))
    # Column order: t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,
    # V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,fault_flags,ps_phase,dc_phase,
    # trap_phase,flags -- V_fc/V_batt/V_chg/V_rgn are indices 11-14.
    check("v3: V_fc at index 11", abs(float(first_fields[11]) - 12.345) < 1e-4,
          first_fields[11])
    check("v3: V_batt at index 12", abs(float(first_fields[12]) - 8.05) < 1e-4,
          first_fields[12])
    check("v3: V_chg at index 13", abs(float(first_fields[13]) - 12.1) < 1e-4,
          first_fields[13])
    check("v3: V_rgn at index 14", abs(float(first_fields[14]) - 0.55) < 1e-4,
          first_fields[14])

    check("v3: version=3 reported", "version=3" in err, err)
    check("v3: fw_version=5 reported", "fw_version=5" in err, err)
    check("v3: records read == n", f"records read: {n}" in err, err)
    check("v3: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)
    check("v3: no truncation warning", "WARNING: no trailer" not in err, err)


def test_v3_truncated(tmpdir):
    """(i) v3 brownout: real records followed by garbage/stale tail, no
    trailer -- decoder must stop at the true end and warn about it, using
    the 68 B v3 record stride (mirrors test_brownout for v1/v2)."""
    m = 80
    data = pack_header_v3(profile_type=1)
    for i in range(m):
        data += pack_record_v3(i * 1000)
    data += b"\xAA" * (2 * RECORD_SIZE_V3)
    # No trailer -- simulates a brownout mid-run.

    path = write_blg(tmpdir, "v3_brownout.BLG", data)
    rc, out, err = run_decoder(path)

    lines = [l for l in out.splitlines() if l]
    check("v3 brownout: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v3 brownout: stops at true end (m records, not m+2 garbage rows)",
          len(lines) - 1 == m, f"csv data rows={len(lines) - 1}, expected {m}")
    check("v3 brownout: records read == m", f"records read: {m}" in err, err)
    check("v3 brownout: truncation warning present",
          "WARNING: no trailer found" in err, err)
    check("v3 brownout: stopped-at-record warning present",
          f"stopped at record {m}" in err, err)


def test_v3_record_size_mismatch(tmpdir):
    """A v3 header claiming the v1/v2 record_size (52, self-inconsistent
    with version=3) is a hard error, not silently misparsed."""
    data = bytearray(pack_header_v3())
    data[5] = RECORD_SIZE  # corrupt record_size byte: 68 -> 52
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                       close_reason=1,
                                       record_size=RECORD_SIZE_V3)

    path = write_blg(tmpdir, "v3_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v3 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v3 bad record_size: error names both values",
          "unexpected record_size 52" in err and "expected 68" in err, err)


def test_v4_header_both_valid(tmpdir):
    """v4 header parse: both param-valid bits set -- profile_amp/profile_b
    are decoded and reported in the banner line; record decode is the same
    68 B v3 layout (records reuse pack_record_v3)."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 20
    data = pack_header_v4(profile_type=2, fw_version=6, param_flags=0x03,
                           profile_amp=6.0, profile_b=0.15)
    for i in range(n):
        data += pack_record_v3(t_us=i * 1000, v_fc=12.5, v_batt=8.1)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V3)

    res = db.decode_blg(data)
    check("v4 both-valid: version=4", res.header["version"] == 4,
          repr(res.header))
    check("v4 both-valid: profile_amp decoded",
          abs(res.header["profile_amp"] - 6.0) < 1e-5, repr(res.header))
    check("v4 both-valid: profile_b decoded",
          abs(res.header["profile_b"] - 0.15) < 1e-5, repr(res.header))
    check("v4 both-valid: banner has both fields",
          any("profile_amp=6.000" in l and "profile_b=0.150" in l
              for l in res.report_lines),
          repr(res.report_lines[:1]))
    check("v4 both-valid: record decode equals v3 (20 fields, 68 B stride)",
          len(res.csv_rows) == n and len(res.csv_rows[0].split(",")) == 20,
          repr(res.csv_rows[:1]))
    check("v4 both-valid: csv_header is the v3 20-column header",
          res.csv_header == CSV_HEADER_V3, res.csv_header)

    # CLI-level check too, mirroring the API check.
    path = write_blg(tmpdir, "v4_both.BLG", data)
    rc, out, err = run_decoder(path)
    check("v4 both-valid CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v4 both-valid CLI: banner has both fields",
          "profile_amp=6.000" in err and "profile_b=0.150" in err, err)
    check("v4 both-valid CLI: version=4 reported", "version=4" in err, err)


def test_v4_header_amp_only(tmpdir):
    """v4 header parse: only profile_amp valid (bit0 set, bit1 clear) --
    profile_b must be None and absent from the banner even though its raw
    float bytes are non-zero garbage."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v4(fw_version=6, param_flags=0x01, profile_amp=3.5,
                           profile_b=0.99)  # profile_b bytes present but bit clear
    data += pack_trailer(records_written=0, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V3)

    res = db.decode_blg(data)
    check("v4 amp-only: profile_amp decoded",
          res.header["profile_amp"] is not None
          and abs(res.header["profile_amp"] - 3.5) < 1e-5, repr(res.header))
    check("v4 amp-only: profile_b is None despite non-zero bytes",
          res.header["profile_b"] is None, repr(res.header))
    check("v4 amp-only: banner has amp but not b",
          any("profile_amp=3.500" in l for l in res.report_lines)
          and not any("profile_b=" in l for l in res.report_lines),
          repr(res.report_lines[:1]))


def test_v4_header_neither_valid(tmpdir):
    """v4 header parse: both bits clear -- both params report None and the
    banner carries no profile_amp/profile_b text at all (byte-identical in
    shape to the pre-v4 banner, just with version=4)."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v4(fw_version=6, param_flags=0x00, profile_amp=1.23,
                           profile_b=4.56)
    data += pack_trailer(records_written=0, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V3)

    res = db.decode_blg(data)
    check("v4 neither-valid: profile_amp is None",
          res.header["profile_amp"] is None, repr(res.header))
    check("v4 neither-valid: profile_b is None",
          res.header["profile_b"] is None, repr(res.header))
    check("v4 neither-valid: banner has no profile_amp/profile_b text",
          not any("profile_amp=" in l or "profile_b=" in l
                  for l in res.report_lines),
          repr(res.report_lines[:1]))
    check("v4 neither-valid: version=4 still reported",
          any("version=4" in l for l in res.report_lines),
          repr(res.report_lines[:1]))


def test_v4_record_decode_matches_v3(tmpdir):
    """v4 records decode identically to v3 records (same field values at
    the same CSV positions) -- the record format did not change in v4."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    kwargs = dict(t_us=0, share_sp=0.4, share_act=0.42, i_fc=1.1, i_batt=0.9,
                  v_fc=12.345, v_batt=8.05, v_chg=12.1, v_rgn=0.55)

    data_v3 = pack_header_v3(fw_version=5)
    data_v3 += pack_record_v3(**kwargs)
    data_v3 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V3)

    data_v4 = pack_header_v4(fw_version=5, param_flags=0x00)
    data_v4 += pack_record_v3(**kwargs)
    data_v4 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V3)

    res_v3 = db.decode_blg(data_v3)
    res_v4 = db.decode_blg(data_v4)
    check("v4 record decode == v3 record decode (same row content)",
          res_v3.csv_rows == res_v4.csv_rows,
          f"v3={res_v3.csv_rows!r} v4={res_v4.csv_rows!r}")
    check("v4 csv_header == v3 csv_header",
          res_v3.csv_header == res_v4.csv_header)


def test_v4_record_size_mismatch(tmpdir):
    """A v4 header claiming the v1/v2 record_size (52, self-inconsistent
    with version=4) is a hard error, mirroring test_v3_record_size_mismatch."""
    data = bytearray(pack_header_v4())
    data[5] = RECORD_SIZE  # corrupt record_size byte: 68 -> 52
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                       close_reason=1,
                                       record_size=RECORD_SIZE_V3)

    path = write_blg(tmpdir, "v4_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v4 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v4 bad record_size: error names both values",
          "unexpected record_size 52" in err and "expected 68" in err, err)


def test_v1v2_regression(tmpdir):
    """(j) Regression: v1 and v2 CSV output is byte-for-byte unchanged by
    adding v3 support -- the 16-column header, field order, and field count
    are exactly what they were before v3 existed."""
    # Spelled out literally (not imported from decode_benchlog.CSV_HEADER)
    # so this test does not depend on the module under test to define its
    # own expectation.
    expected_header = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,"
                        "gBT,V_bus,I_cmd,fault_flags,ps_phase,dc_phase,"
                        "trap_phase,flags")

    # v1
    data_v1 = pack_header(profile_type=2)
    for i in range(10):
        data_v1 += pack_record(i * 1000)
    data_v1 += pack_trailer(records_written=10, dropped=0, close_reason=1)
    path = write_blg(tmpdir, "v1_regress.BLG", data_v1)
    rc, out, err = run_decoder(path)
    lines = out.splitlines()
    check("v1 regression: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v1 regression: 16-column header unchanged",
          lines[0] == expected_header, lines[0])
    check("v1 regression: row field count is 16",
          len(lines[1].split(",")) == 16, lines[1])
    check("v1 regression: fw_version pre-versioning",
          "fw_version=pre-versioning" in err, err)

    # v2 (mutate a v1 buffer's version byte + stamp fw_version, matching
    # test_decode_blg_api's construction).
    data_v2 = bytearray(data_v1)
    data_v2[4] = 2
    struct.pack_into("<H", data_v2, 18, 9)
    path = write_blg(tmpdir, "v2_regress.BLG", bytes(data_v2))
    rc, out, err = run_decoder(path)
    lines = out.splitlines()
    check("v2 regression: decoder exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v2 regression: 16-column header unchanged",
          lines[0] == expected_header, lines[0])
    check("v2 regression: row field count is 16",
          len(lines[1].split(",")) == 16, lines[1])
    check("v2 regression: fw_version=9 reported", "fw_version=9" in err, err)


def test_v6_header_and_record(tmpdir):
    """(p)(q) v6 header + record decode: record_size=92, version=6,
    fw_version/profileAmp/profileB carried through the v4 header path
    unmodified, the four new fields at their documented CSV positions
    (indices 17-20, right after u_unsat/drive_x0), and the 26-column v6
    CSV header."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 30
    data = pack_header_v6(profile_type=8, fw_version=16, param_flags=0x03,
                           profile_amp=2.0, profile_b=0.30)
    for i in range(n):
        data += pack_record_v6(t_us=i * 1000, v_fc=12.345, v_batt=8.05,
                                u_unsat=3.5, drive_x0=0.25,
                                encoder_pos=1000 + i * 2,
                                enc_period_ref_us=4200,
                                enc_multi_pitch_count=7,
                                enc_spurious_drop_count=12)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V6)

    res = db.decode_blg(data)
    check("v6: header version=6", res.header["version"] == 6,
          repr(res.header))
    check("v6: header record_size=92", res.header["record_size"] == 92,
          repr(res.header))
    check("v6: fw_version=16 carried through v4 header path",
          res.header["fw_version"] == 16, repr(res.header))
    check("v6: profile_amp/profile_b decoded (v4 header path unmodified)",
          abs(res.header["profile_amp"] - 2.0) < 1e-5
          and abs(res.header["profile_b"] - 0.30) < 1e-5, repr(res.header))
    check("v6: csv_header is the 26-column v6 header",
          res.csv_header == CSV_HEADER_V6, res.csv_header)
    check("v6: emits all records", len(res.csv_rows) == n,
          f"csv data rows={len(res.csv_rows)}, expected {n}")

    first_fields = res.csv_rows[0].split(",")
    check("v6: row has 26 fields", len(first_fields) == 26,
          repr(first_fields))
    # Column order: ...V_rgn(14),u_unsat(15),drive_x0(16),encoder_pos(17),
    # enc_period_ref_us(18),enc_multi_pitch_count(19),
    # enc_spurious_drop_count(20),fault_flags(21),...
    check("v6: encoder_pos at index 17",
          first_fields[17] == "1000", first_fields[17])
    check("v6: enc_period_ref_us at index 18",
          first_fields[18] == "4200", first_fields[18])
    check("v6: enc_multi_pitch_count at index 19",
          first_fields[19] == "7", first_fields[19])
    check("v6: enc_spurious_drop_count at index 20",
          first_fields[20] == "12", first_fields[20])

    last_fields = res.csv_rows[-1].split(",")
    check("v6: encoder_pos advances across records (signed count)",
          last_fields[17] == str(1000 + 2 * (n - 1)), last_fields[17])

    # CLI-level check too, mirroring the v4 both-valid CLI check.
    path = write_blg(tmpdir, "v6.BLG", data)
    rc, out, err = run_decoder(path)
    check("v6 CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v6 CLI: version=6 reported", "version=6" in err, err)
    check("v6 CLI: records read == n", f"records read: {n}" in err, err)
    check("v6 CLI: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)


def test_v6_negative_encoder_pos(tmpdir):
    """encoder_pos is a SIGNED i32 -- a reverse-direction run must decode
    a negative value correctly, not wrap to a huge unsigned number."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v6(fw_version=16)
    data += pack_record_v6(t_us=0, encoder_pos=-4200)
    data += pack_trailer(records_written=1, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V6)

    res = db.decode_blg(data)
    fields = res.csv_rows[0].split(",")
    check("v6: negative encoder_pos decodes as signed",
          fields[17] == "-4200", fields[17])


def test_v6_record_size_mismatch(tmpdir):
    """A v6 header claiming the v5 record_size (76, self-inconsistent with
    version=6) is a hard error, mirroring (o)/test_v4_record_size_mismatch
    for v4."""
    data = bytearray(pack_header_v6())
    data[5] = RECORD_SIZE_V5  # corrupt record_size byte: 92 -> 76
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                       close_reason=1,
                                       record_size=RECORD_SIZE_V6)

    path = write_blg(tmpdir, "v6_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v6 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v6 bad record_size: error names both values",
          "unexpected record_size 76" in err and "expected 92" in err, err)


def test_v7_header_and_record(tmpdir):
    """(u)(v) v7 header + record decode: record_size=106, version=7,
    fw_version/profileAmp/profileB carried through the v4 header path
    unmodified, the five new fields at their documented CSV positions
    (indices 21-25, right after enc_spurious_drop_count), the /256
    fixed-point exactness of the three EWMA level columns, and the
    32-column v7 CSV header (31 record-derived columns plus the derived
    fw v26 `share_gov_ceiling` tail column)."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 30
    data = pack_header_v7(profile_type=8, fw_version=20, param_flags=0x03,
                           profile_amp=2.0, profile_b=0.30)
    for i in range(n):
        data += pack_record_v7(t_us=i * 1000, encoder_pos=1000 + i * 2,
                                enc_period_ref_us=4200,
                                enc_multi_pitch_count=7,
                                enc_spurious_drop_count=12,
                                enc_edge_count_a=100_000 + i * 4,
                                enc_edge_count_b=100_150 + i * 4,
                                enc_phase_ewma=64, enc_duty_a_ewma=128,
                                enc_duty_b_ewma=131)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)

    res = db.decode_blg(data)
    check("v7: header version=7", res.header["version"] == 7,
          repr(res.header))
    check("v7: header record_size=106", res.header["record_size"] == 106,
          repr(res.header))
    check("v7: fw_version=20 carried through v4 header path",
          res.header["fw_version"] == 20, repr(res.header))
    check("v7: profile_amp/profile_b decoded (v4 header path unmodified)",
          abs(res.header["profile_amp"] - 2.0) < 1e-5
          and abs(res.header["profile_b"] - 0.30) < 1e-5, repr(res.header))
    check("v7: csv_header is the 32-column v7 header",
          res.csv_header == CSV_HEADER_V7, res.csv_header)
    check("v7: emits all records", len(res.csv_rows) == n,
          f"csv data rows={len(res.csv_rows)}, expected {n}")

    first_fields = res.csv_rows[0].split(",")
    check("v7: row has 32 fields", len(first_fields) == 32,
          repr(first_fields))
    # Column order: ...enc_spurious_drop_count(20),enc_edge_count_a(21),
    # enc_edge_count_b(22),enc_phase_ewma(23),enc_duty_a_ewma(24),
    # enc_duty_b_ewma(25),fault_flags(26),...
    check("v7: v6 fields keep their positions (encoder_pos at 17, "
          "enc_spurious_drop_count at 20)",
          first_fields[17] == "1000" and first_fields[20] == "12",
          repr(first_fields[17:21]))
    check("v7: enc_edge_count_a at index 21",
          first_fields[21] == "100000", first_fields[21])
    check("v7: enc_edge_count_b at index 22",
          first_fields[22] == "100150", first_fields[22])
    check("v7: enc_phase_ewma at index 23 is fp64/256 = 0.25 EXACTLY",
          first_fields[23] == "0.25", first_fields[23])
    check("v7: enc_duty_a_ewma at index 24 is fp128/256 = 0.5 EXACTLY",
          first_fields[24] == "0.5", first_fields[24])
    check("v7: enc_duty_b_ewma at index 25 is fp131/256 = 0.51171875",
          first_fields[25] == "0.51171875", first_fields[25])

    last_fields = res.csv_rows[-1].split(",")
    check("v7: edge counters advance across records (cumulative)",
          last_fields[21] == str(100_000 + 4 * (n - 1))
          and last_fields[22] == str(100_150 + 4 * (n - 1)),
          repr(last_fields[21:23]))

    # CLI-level check too, mirroring the v6 CLI check.
    path = write_blg(tmpdir, "v7.BLG", data)
    rc, out, err = run_decoder(path)
    check("v7 CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v7 CLI: version=7 reported", "version=7" in err, err)
    check("v7 CLI: records read == n", f"records read: {n}" in err, err)
    check("v7 CLI: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)


def test_v7_near_wrap_edge_counters(tmpdir):
    """(w) The edge counters are boot-monotonic u32s -- a value near the
    uint32 wrap must decode as a large UNSIGNED value (a later negative
    DIFF is the consumer's wrap/reset signal, not a decode transform)."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v7(fw_version=20)
    data += pack_record_v7(t_us=0, enc_edge_count_a=0xFFFFFFF0,
                            enc_edge_count_b=0xFFFFFFFF)
    # A post-wrap second record: counters numerically SMALLER than the
    # first -- must still decode verbatim (no unwrap correction).
    data += pack_record_v7(t_us=1000, enc_edge_count_a=5,
                            enc_edge_count_b=2)
    data += pack_trailer(records_written=2, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)

    res = db.decode_blg(data)
    f0 = res.csv_rows[0].split(",")
    f1 = res.csv_rows[1].split(",")
    check("v7: near-wrap enc_edge_count_a decodes unsigned",
          f0[21] == str(0xFFFFFFF0), f0[21])
    check("v7: max-u32 enc_edge_count_b decodes unsigned",
          f0[22] == str(0xFFFFFFFF), f0[22])
    check("v7: post-wrap smaller values decode verbatim (no unwrap)",
          f1[21] == "5" and f1[22] == "2", repr(f1[21:23]))


def test_v7_record_size_mismatch(tmpdir):
    """(x) A v7 header claiming the v6 record_size (92, self-inconsistent
    with version=7) is a hard error, mirroring test_v6_record_size_mismatch."""
    data = bytearray(pack_header_v7())
    data[5] = RECORD_SIZE_V6  # corrupt record_size byte: 106 -> 92
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                       close_reason=1,
                                       record_size=RECORD_SIZE_V7)

    path = write_blg(tmpdir, "v7_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v7 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v7 bad record_size: error names both values",
          "unexpected record_size 92" in err and "expected 106" in err, err)


def test_v8_header_and_record(tmpdir):
    """fw v27 rev 2 v8 header + record decode: record_size=112, version=8,
    the v4 header path carried through unmodified, the two new fields at
    their documented CSV positions (indices 26/27, right after
    enc_duty_b_ewma and still BEFORE fault_flags), every established v7
    column index unchanged, and the derived `share_gov_ceiling` helper
    still last -- 34 columns."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 30
    data = pack_header_v8(profile_type=8, fw_version=27, param_flags=0x03,
                          profile_amp=2.0, profile_b=0.30)
    for i in range(n):
        data += pack_record_v8(t_us=i * 1000, encoder_pos=1000 + i * 2,
                               enc_period_ref_us=4200,
                               enc_multi_pitch_count=7,
                               enc_spurious_drop_count=12,
                               enc_edge_count_a=100_000 + i * 4,
                               enc_edge_count_b=100_150 + i * 4,
                               enc_phase_ewma=64, enc_duty_a_ewma=128,
                               enc_duty_b_ewma=131,
                               g_clamp_count=i, k_d=0.5)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V8)

    res = db.decode_blg(data)
    check("v8: header version=8", res.header["version"] == 8,
          repr(res.header))
    check("v8: header record_size=112", res.header["record_size"] == 112,
          repr(res.header))
    check("v8: fw_version=27 carried through v4 header path",
          res.header["fw_version"] == 27, repr(res.header))
    check("v8: k_droop_ohm still decoded from header offset 16 (now the "
          "schedule's floor)", abs(res.header["k_droop_ohm"] - 0.30) < 1e-9,
          repr(res.header))
    check("v8: profile_amp/profile_b decoded (v4 header path unmodified)",
          abs(res.header["profile_amp"] - 2.0) < 1e-5
          and abs(res.header["profile_b"] - 0.30) < 1e-5, repr(res.header))
    check("v8: csv_header is the 34-column v8 header",
          res.csv_header == CSV_HEADER_V8, res.csv_header)
    check("v8: emits all records", len(res.csv_rows) == n,
          f"csv data rows={len(res.csv_rows)}, expected {n}")

    first_fields = res.csv_rows[0].split(",")
    check("v8: row has 34 fields", len(first_fields) == 34,
          repr(first_fields))
    # Every v7 index is unchanged: encoder_pos(17)...enc_duty_b_ewma(25),
    # then the two v8 fields g_clamp_count(26)/k_d(27), then fault_flags(28).
    check("v8: v6/v7 fields keep their positions (encoder_pos at 17, "
          "enc_duty_b_ewma at 25)",
          first_fields[17] == "1000" and first_fields[25] == "0.51171875",
          repr(first_fields[17:26]))
    check("v8: g_clamp_count at index 26", first_fields[26] == "0",
          first_fields[26])
    check("v8: k_d at index 27 is the plain float channel value",
          first_fields[27] == "0.5", first_fields[27])
    check("v8: fault_flags follows the two new fields, at index 28",
          first_fields[28] == "0", first_fields[28])
    check("v8: share_gov_ceiling is still the LAST column and reads 0 with "
          "flags bit7 clear", first_fields[33] == "0", first_fields[33])

    last_fields = res.csv_rows[-1].split(",")
    check("v8: g_clamp_count advances across records (cumulative)",
          last_fields[26] == str(n - 1), last_fields[26])

    # CLI-level check too, mirroring the v6/v7 CLI checks.
    path = write_blg(tmpdir, "v8.BLG", data)
    rc, out, err = run_decoder(path)
    check("v8 CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v8 CLI: version=8 reported", "version=8" in err, err)
    check("v8 CLI: records read == n", f"records read: {n}" in err, err)
    check("v8 CLI: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)


def test_v8_saturating_count_kd_level_and_ceiling_bit(tmpdir):
    """The v8 field contract: g_clamp_count is a SATURATING u16 (the max
    value decodes verbatim, with no unwrap transform), k_d is a LEVEL that
    varies record to record, and flags bit7 still drives the derived
    `share_gov_ceiling` helper on a v8 row exactly as it does on a v7 one."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v8(fw_version=27)
    data += pack_record_v8(t_us=0, g_clamp_count=0xFFFF, k_d=0.90625,
                           flags=0x80)
    data += pack_record_v8(t_us=1000, g_clamp_count=0xFFFF, k_d=0.25,
                           flags=0x00)
    data += pack_trailer(records_written=2, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V8)

    res = db.decode_blg(data)
    f0 = res.csv_rows[0].split(",")
    f1 = res.csv_rows[1].split(",")
    check("v8: saturated g_clamp_count decodes as 65535 verbatim",
          f0[26] == "65535" and f1[26] == "65535", repr([f0[26], f1[26]]))
    check("v8: k_d is a per-record LEVEL, not a header constant",
          f0[27] == "0.90625" and f1[27] == "0.25", repr([f0[27], f1[27]]))
    check("v8: flags bit7 still sets share_gov_ceiling on a v8 row",
          f0[33] == "1" and f1[33] == "0", repr([f0[33], f1[33]]))
    check("v8: the raw flags byte is still emitted beside the helper",
          f0[32] == "128" and f1[32] == "0", repr([f0[32], f1[32]]))


def test_v8_record_size_mismatch(tmpdir):
    """A v8 header claiming the v7 record_size (106, self-inconsistent with
    version=8) is a hard error, mirroring test_v7_record_size_mismatch."""
    data = bytearray(pack_header_v8())
    data[5] = RECORD_SIZE_V7  # corrupt record_size byte: 112 -> 106
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                      close_reason=1,
                                      record_size=RECORD_SIZE_V8)

    path = write_blg(tmpdir, "v8_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v8 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v8 bad record_size: error names both values",
          "unexpected record_size 106" in err and "expected 112" in err, err)


def test_v7_unchanged_by_the_v8_bump(tmpdir):
    """A v7 file must decode EXACTLY as it did before format v8 existed:
    same 32-column header, same row width, same trailing
    `share_gov_ceiling` helper. Pinned separately from
    test_v7_header_and_record because the v8 branch touches the shared row
    builder, where an over-broad `version in (...)` edit would silently
    widen every older layout."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v7(fw_version=26)
    data += pack_record_v7(t_us=0, flags=0x80)
    data += pack_trailer(records_written=1, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V7)

    res = db.decode_blg(data)
    fields = res.csv_rows[0].split(",")
    check("v7 after the v8 bump: csv_header is still the 32-column v7 header",
          res.csv_header == CSV_HEADER_V7, res.csv_header)
    check("v7 after the v8 bump: the row is still 32 fields wide",
          len(fields) == 32, repr(fields))
    check("v7 after the v8 bump: no g_clamp_count/k_d columns leaked in "
          "(fault_flags is still at index 26)",
          fields[26] == "0", repr(fields[24:28]))
    check("v7 after the v8 bump: share_gov_ceiling is still the last column",
          fields[31] == "1", fields[31])
    check("v7 record size is still 106", res.header["record_size"] == 106,
          repr(res.header))


def test_v9_header_and_record(tmpdir):
    """fw v28 rev 5 v9 header + record decode: record_size=116, version=9,
    the v4 header path carried through unmodified, the three new fields at
    their documented CSV positions (indices 28/29/30, right after k_d and
    still BEFORE fault_flags), every established v8 column index unchanged,
    and the derived `share_gov_ceiling` helper still last -- 37 columns.

    The `spare` byte at record offset 115 is reserved and is deliberately
    NOT a column, so a 37-column row is the whole record."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 30
    data = pack_header_v9(profile_type=8, fw_version=28, param_flags=0x03,
                          profile_amp=2.0, profile_b=0.30)
    for i in range(n):
        data += pack_record_v9(t_us=i * 1000, encoder_pos=1000 + i * 2,
                               enc_period_ref_us=4200,
                               enc_multi_pitch_count=7,
                               enc_spurious_drop_count=12,
                               enc_edge_count_a=100_000 + i * 4,
                               enc_edge_count_b=100_150 + i * 4,
                               enc_phase_ewma=64, enc_duty_a_ewma=128,
                               enc_duty_b_ewma=131,
                               g_clamp_count=i, k_d=0.5,
                               selector_bits=0x05, enc_dir_sign=1,
                               enc_dir_flips=i)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V9)

    res = db.decode_blg(data)
    check("v9: header version=9", res.header["version"] == 9,
          repr(res.header))
    check("v9: header record_size=116", res.header["record_size"] == 116,
          repr(res.header))
    check("v9: fw_version=28 carried through the v4 header path",
          res.header["fw_version"] == 28, repr(res.header))
    check("v9: profile_amp/profile_b decoded (v4 header path unmodified)",
          abs(res.header["profile_amp"] - 2.0) < 1e-5
          and abs(res.header["profile_b"] - 0.30) < 1e-5, repr(res.header))
    check("v9: csv_header is the 37-column v9 header",
          res.csv_header == CSV_HEADER_V9, res.csv_header)
    check("v9: emits all records", len(res.csv_rows) == n,
          f"csv data rows={len(res.csv_rows)}, expected {n}")

    f = res.csv_rows[0].split(",")
    check("v9: row has 37 fields", len(f) == 37, repr(f))
    check("v9: v6/v7 fields keep their positions (encoder_pos at 17, "
          "enc_duty_b_ewma at 25)",
          f[17] == "1000" and f[25] == "0.51171875", repr(f[17:26]))
    check("v9: the v8 pair keeps its positions (g_clamp_count 26, k_d 27)",
          f[26] == "0" and f[27] == "0.5", repr(f[26:28]))
    check("v9: selector_bits at index 28", f[28] == "5", f[28])
    check("v9: enc_dir_sign at index 29", f[29] == "1", f[29])
    check("v9: enc_dir_flips at index 30", f[30] == "0", f[30])
    check("v9: fault_flags follows the three new fields, at index 31",
          f[31] == "0", f[31])
    check("v9: share_gov_ceiling is still the LAST column",
          f[36] == "0", f[36])

    last = res.csv_rows[-1].split(",")
    check("v9: enc_dir_flips advances across records (boot-monotonic)",
          last[30] == str(n - 1), last[30])

    path = write_blg(tmpdir, "v9.BLG", data)
    rc, out, err = run_decoder(path)
    check("v9 CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v9 CLI: version=9 reported", "version=9" in err, err)
    check("v9 CLI: records read == n", f"records read: {n}" in err, err)
    check("v9 CLI: trailer found (close_reason=complete)",
          "close_reason=complete" in err, err)


def test_v9_field_contract(tmpdir):
    """The v9 field contract, one check per class.

    enc_dir_sign is SIGNED on the wire: a run whose sense the fw v28 rev 2
    runaway detector flipped must decode as -1, NOT 255. That is the single
    most consequential byte in the append -- a decoder that reads it
    unsigned would silently mis-explain every velocity trace in the run.
    selector_bits is a LEVEL bit field, and all four defined bits must
    survive verbatim. enc_dir_flips is a SATURATING counter, so 255 decodes
    verbatim with no unwrap transform."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v9(fw_version=28)
    data += pack_record_v9(t_us=0, selector_bits=0x0F, enc_dir_sign=-1,
                           enc_dir_flips=255, spare=0, flags=0x80)
    data += pack_record_v9(t_us=1000, selector_bits=0x00, enc_dir_sign=1,
                           enc_dir_flips=255, spare=0, flags=0x00)
    data += pack_trailer(records_written=2, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V9)

    res = db.decode_blg(data)
    f0 = res.csv_rows[0].split(",")
    f1 = res.csv_rows[1].split(",")
    check("v9: a flipped encoder sense decodes as -1, not 255",
          f0[29] == "-1", f0[29])
    check("v9: an unflipped sense decodes as +1", f1[29] == "1", f1[29])
    check("v9: all four defined selector bits survive verbatim",
          f0[28] == "15" and f1[28] == "0", repr([f0[28], f1[28]]))
    # fw v28 rev 6 took bit 4 out of the reserved range. It must survive too,
    # and taking it must NOT have moved the record size or any offset.
    assert db.SELECTOR_RE_ARM_INHIBIT == 0x10
    data_i = pack_header_v9(fw_version=28)
    data_i += pack_record_v9(t_us=0, selector_bits=0x1F, enc_dir_sign=1,
                             enc_dir_flips=0)
    data_i += pack_trailer(records_written=1, dropped=0, close_reason=1,
                           record_size=RECORD_SIZE_V9)
    res_i = db.decode_blg(data_i)
    fi = res_i.csv_rows[0].split(",")
    check("v9: the rev 6 re-arm-inhibit bit decodes with the other four",
          fi[28] == "31", fi[28])
    check("v9: taking bit 4 did not move the record size",
          res_i.header["record_size"] == 116, repr(res_i.header))
    check("v9: taking bit 4 did not move any column",
          len(fi) == 37 and fi[31] == "0", repr(fi))
    check("v9: saturated enc_dir_flips decodes as 255 verbatim",
          f0[30] == "255" and f1[30] == "255", repr([f0[30], f1[30]]))
    check("v9: flags bit7 still sets share_gov_ceiling on a v9 row",
          f0[36] == "1" and f1[36] == "0", repr([f0[36], f1[36]]))


def test_v9_record_size_mismatch(tmpdir):
    """A v9 header claiming the v8 record_size (112, self-inconsistent with
    version=9) is a hard error, mirroring test_v8_record_size_mismatch. This
    is the property section 30.4 of the design record relies on: a v9 log
    read by a v8-only decoder fails LOUDLY as a stride mismatch, because
    every decoder reads the stride from the header rather than assuming
    it."""
    data = bytearray(pack_header_v9())
    data[5] = RECORD_SIZE_V8  # corrupt record_size byte: 116 -> 112
    data = bytes(data) + pack_trailer(records_written=0, dropped=0,
                                      close_reason=1,
                                      record_size=RECORD_SIZE_V9)

    path = write_blg(tmpdir, "v9_badsize.BLG", data)
    rc, out, err = run_decoder(path)
    check("v9 bad record_size: decoder exits nonzero", rc != 0, f"rc={rc}")
    check("v9 bad record_size: error names both values",
          "unexpected record_size 112" in err and "expected 116" in err, err)


def test_v9_is_not_block_aligned(tmpdir):
    """116 DOES NOT DIVIDE 512. Format v8's record size happened to, and a
    decoder written against that coincidence would walk a v9 file wrong.
    Decode a record count whose byte total is not a multiple of 512, from a
    file whose length is likewise not one, and check every record is
    recovered -- the decoder must walk the stream by the header's stride and
    never by a card block."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    check("v9: 116 is not a divisor of 512 (the premise of this test)",
          512 % RECORD_SIZE_V9 != 0, RECORD_SIZE_V9)

    n = 37  # 37 * 116 = 4292 bytes, not a multiple of 512
    data = pack_header_v9(fw_version=28)
    for i in range(n):
        data += pack_record_v9(t_us=i * 1000, enc_dir_flips=i)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V9)
    check("v9: the fixture length is not a multiple of 512 either",
          len(data) % 512 != 0, len(data))

    res = db.decode_blg(data)
    check("v9: every record recovered from an unaligned stream",
          len(res.csv_rows) == n, len(res.csv_rows))
    check("v9: the last record is intact (stride never drifted)",
          res.csv_rows[-1].split(",")[30] == str(n - 1),
          res.csv_rows[-1])


def test_v8_unchanged_by_the_v9_bump(tmpdir):
    """A v8 file must decode EXACTLY as it did before format v9 existed:
    same 34-column header, same row width, same trailing
    `share_gov_ceiling` helper, fault_flags still at index 28. Pinned
    separately for the same reason test_v7_unchanged_by_the_v8_bump is: the
    v9 branch touches the shared row builder, where an over-broad
    `version in (...)` edit would silently widen every older layout."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v8(fw_version=27)
    data += pack_record_v8(t_us=0, g_clamp_count=3, k_d=0.5, flags=0x80)
    data += pack_trailer(records_written=1, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V8)

    res = db.decode_blg(data)
    f = res.csv_rows[0].split(",")
    check("v8 after the v9 bump: csv_header is still the 34-column v8 header",
          res.csv_header == CSV_HEADER_V8, res.csv_header)
    check("v8 after the v9 bump: the row is still 34 fields wide",
          len(f) == 34, repr(f))
    check("v8 after the v9 bump: no selector/encoder-sense columns leaked in "
          "(g_clamp_count 26, k_d 27, fault_flags 28)",
          f[26] == "3" and f[27] == "0.5" and f[28] == "0", repr(f[26:29]))
    check("v8 after the v9 bump: share_gov_ceiling is still the last column",
          f[33] == "1", f[33])
    check("v8 record size is still 112", res.header["record_size"] == 112,
          repr(res.header))


def test_v7_unchanged_by_the_v9_bump(tmpdir):
    """And the same for v7, two bumps back -- the layout with the narrowest
    row that still carries the derived helper column."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = pack_header_v7(fw_version=26)
    data += pack_record_v7(t_us=0, flags=0x80)
    data += pack_trailer(records_written=1, dropped=0, close_reason=1,
                         record_size=RECORD_SIZE_V7)

    res = db.decode_blg(data)
    f = res.csv_rows[0].split(",")
    check("v7 after the v9 bump: csv_header is still the 32-column v7 header",
          res.csv_header == CSV_HEADER_V7, res.csv_header)
    check("v7 after the v9 bump: the row is still 32 fields wide",
          len(f) == 32, repr(f))
    check("v7 after the v9 bump: fault_flags is still at index 26",
          f[26] == "0", repr(f[24:28]))
    check("v7 record size is still 106", res.header["record_size"] == 106,
          repr(res.header))


def test_hil_build_flag(tmpdir):
    """(z) flags bit6 (0x40, fw v21 HIL_SIM build) is surfaced as
    header["hil_build"] -- true if ANY record has the bit set, false if
    none do -- plus a WARNING line/banner note when true, mirroring how
    bit4/bit5 are simply passed through raw in the CSV `flags` column
    (verified here too: bit6 does not disturb bit0-bit5 in the same
    byte). Exercised on v5/v6/v7 (the only formats with a flags byte that
    can plausibly be fw v21+)."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    # (1) bit6 clear on every record: hil_build False, no warning, CSV
    # flags column carries the untouched byte through (0x03: fault/
    # velocity-valid bits only, no drive/share/hil bits).
    data = pack_header_v7(fw_version=20)
    for i in range(5):
        data += pack_record_v7(t_us=i * 1000, flags=0x03)
    data += pack_trailer(records_written=5, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)
    res = db.decode_blg(data)
    check("hil_build: false when no record has bit6 set",
          res.header["hil_build"] is False, repr(res.header))
    check("hil_build: no HIL warning when bit6 clear",
          not any("HIL_SIM" in w for w in res.warnings), repr(res.warnings))
    check("hil_build: CSV flags column untouched (0x03) when bit6 clear",
          res.csv_rows[0].split(",")[-2] == "3", res.csv_rows[0])

    # (2) bit6 set on every record, combined with bit4/bit5 (0x40|0x10|0x20
    # = 0x70) -- hil_build True, warning present, and the CSV flags column
    # carries the FULL byte through raw (bit6 coexists with bit4/bit5
    # exactly like it coexists with bit0-bit3).
    data = pack_header_v7(fw_version=21)
    for i in range(5):
        data += pack_record_v7(t_us=i * 1000, flags=0x70)
    data += pack_trailer(records_written=5, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)
    res = db.decode_blg(data)
    check("hil_build: true when every record has bit6 set",
          res.header["hil_build"] is True, repr(res.header))
    check("hil_build: HIL warning present when bit6 set",
          any("HIL_SIM" in w and "WARNING" in w for w in res.warnings),
          repr(res.warnings))
    check("hil_build: warning also flows through report_lines (CLI stderr)",
          any("HIL_SIM" in l for l in res.report_lines),
          repr(res.report_lines))
    check("hil_build: CSV flags column carries the full byte (0x70) through",
          res.csv_rows[0].split(",")[-2] == str(0x70), res.csv_rows[0])

    # (3) bit6 set on only ONE of several records: still detected (the
    # header-level flag is an ANY-record OR, not an all-records AND).
    data = pack_header_v7(fw_version=21)
    for i in range(5):
        data += pack_record_v7(t_us=i * 1000,
                                flags=(0x40 if i == 3 else 0x00))
    data += pack_trailer(records_written=5, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)
    res = db.decode_blg(data)
    check("hil_build: true when only ONE record has bit6 set",
          res.header["hil_build"] is True, repr(res.header))

    # (4) v5 and v6 (not just v7) surface the same header field -- the flags
    # byte lives at the same offset in every record format that has one.
    data_v5 = pack_header_v5(fw_version=21)
    data_v5 += pack_record_v5(t_us=0, flags=0x40)
    data_v5 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V5)
    res_v5 = db.decode_blg(data_v5)
    check("hil_build: v5 surfaces hil_build too",
          res_v5.header["hil_build"] is True, repr(res_v5.header))

    data_v6 = pack_header_v6(fw_version=21)
    data_v6 += pack_record_v6(t_us=0, flags=0x40)
    data_v6 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V6)
    res_v6 = db.decode_blg(data_v6)
    check("hil_build: v6 surfaces hil_build too",
          res_v6.header["hil_build"] is True, repr(res_v6.header))


def test_share_ceiling_column(tmpdir):
    """(aa) fw v26 flags bit7 (0x80, a source current ceiling was binding on
    this tick) is decoded into the v7 CSV tail column `share_gov_ceiling` as a
    0/1 integer, while the raw `flags` byte continues to pass through
    unchanged beside it. Covers a record with the bit set and one without,
    per-record independence, coexistence with bits 0-6 in the same byte, and
    the v5/v6 layouts staying free of the column."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    check("share_gov_ceiling: FLAGS_SHARE_CEILING is bit7 (0x80)",
          db.FLAGS_SHARE_CEILING == 0x80, hex(db.FLAGS_SHARE_CEILING))
    check("share_gov_ceiling: v7 header names the column last",
          db.CSV_HEADER_V7.split(",")[-1] == "share_gov_ceiling",
          db.CSV_HEADER_V7)
    check("share_gov_ceiling: `flags` keeps its index (now second-from-last)",
          db.CSV_HEADER_V7.split(",")[-2] == "flags", db.CSV_HEADER_V7)

    # Alternate set/clear records in ONE file, so the column is proven to be
    # per-record rather than a file-level OR (the mistake hil_build's own
    # semantics would invite). Bit7 is combined with bits 0-6 on the set
    # records (0xF3 = 0x80|0x70|0x03) to show it neither disturbs nor is
    # disturbed by the drive/share/HIL bits sharing the byte.
    n = 6
    data = pack_header_v7(fw_version=26)
    for i in range(n):
        data += pack_record_v7(t_us=i * 1000,
                                flags=(0xF3 if i % 2 else 0x03))
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)
    res = db.decode_blg(data)

    check("share_gov_ceiling: csv_header matches the 32-column v7 header",
          res.csv_header == CSV_HEADER_V7, res.csv_header)
    check("share_gov_ceiling: every row has 32 fields",
          all(len(r.split(",")) == 32 for r in res.csv_rows),
          repr(res.csv_rows[0]))

    ceil_col = [r.split(",")[-1] for r in res.csv_rows]
    flags_col = [r.split(",")[-2] for r in res.csv_rows]
    check("share_gov_ceiling: bit7 clear decodes to 0",
          ceil_col[0] == "0", ceil_col[0])
    check("share_gov_ceiling: bit7 set decodes to 1",
          ceil_col[1] == "1", ceil_col[1])
    check("share_gov_ceiling: column follows the per-record bit, not a file OR",
          ceil_col == ["0", "1"] * (n // 2), repr(ceil_col))
    check("share_gov_ceiling: raw flags byte still passes through unchanged",
          flags_col == [str(0x03), str(0xF3)] * (n // 2), repr(flags_col))
    check("share_gov_ceiling: bit7 does not disturb the bit6 hil_build decode",
          res.header["hil_build"] is True, repr(res.header))

    # A v7 log from a pre-v26 flash never sets the bit: the column is present
    # and reads 0 throughout, rather than being absent or blank.
    data = pack_header_v7(fw_version=25)
    for i in range(3):
        data += pack_record_v7(t_us=i * 1000, flags=0x33)
    data += pack_trailer(records_written=3, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V7)
    res = db.decode_blg(data)
    check("share_gov_ceiling: pre-v26 v7 log reads 0 on every row",
          [r.split(",")[-1] for r in res.csv_rows] == ["0", "0", "0"],
          repr(res.csv_rows))

    # v5/v6 keep their own layouts: the derived column is v7-only, so their
    # last CSV field is still the raw flags byte even with bit7 set.
    data_v5 = pack_header_v5(fw_version=26)
    data_v5 += pack_record_v5(t_us=0, flags=0x80)
    data_v5 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V5)
    res_v5 = db.decode_blg(data_v5)
    check("share_gov_ceiling: v5 gains no column (last field is raw flags)",
          res_v5.csv_header == CSV_HEADER_V5
          and res_v5.csv_rows[0].split(",")[-1] == str(0x80),
          res_v5.csv_rows[0])

    data_v6 = pack_header_v6(fw_version=26)
    data_v6 += pack_record_v6(t_us=0, flags=0x80)
    data_v6 += pack_trailer(records_written=1, dropped=0, close_reason=1,
                             record_size=RECORD_SIZE_V6)
    res_v6 = db.decode_blg(data_v6)
    check("share_gov_ceiling: v6 gains no column (last field is raw flags)",
          res_v6.csv_header == CSV_HEADER_V6
          and res_v6.csv_rows[0].split(",")[-1] == str(0x80),
          res_v6.csv_rows[0])

    # CLI level: the header line the tool actually prints carries the column.
    path = write_blg(tmpdir, "v7_ceiling.BLG", data)
    rc, out, err = run_decoder(path)
    check("share_gov_ceiling CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("share_gov_ceiling CLI: stdout header ends with share_gov_ceiling",
          bool(out) and out.splitlines()[0].endswith(",share_gov_ceiling"),
          out.splitlines()[0] if out else "")


def test_v6_regression(tmpdir):
    """(y) Regression: v6 header + 26-column CSV decode is unchanged after
    adding v7 support -- same header path, same RECORD_FMT_V6/
    RECORD_SIZE_V6/CSV_HEADER_V6 as before v7 existed."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 25
    data = pack_header_v6(profile_type=4, fw_version=16, param_flags=0x03,
                           profile_amp=1.5, profile_b=0.20)
    for i in range(n):
        data += pack_record_v6(t_us=i * 1000, encoder_pos=42,
                                enc_period_ref_us=5000,
                                enc_multi_pitch_count=1,
                                enc_spurious_drop_count=2)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V6)

    res = db.decode_blg(data)
    check("v6 regression: version=6", res.header["version"] == 6,
          repr(res.header))
    check("v6 regression: record_size=92", res.header["record_size"] == 92,
          repr(res.header))
    check("v6 regression: csv_header is the 26-column v6 header",
          res.csv_header == CSV_HEADER_V6, res.csv_header)
    check("v6 regression: row has 26 fields (no v7 columns leaked in)",
          len(res.csv_rows[0].split(",")) == 26,
          repr(res.csv_rows[0].split(",")))


def test_v5_regression(tmpdir):
    """(s) Regression: v5 header + 22-column CSV decode is byte-for-byte
    unchanged after adding v6 support -- same header path, same
    RECORD_FMT_V5/RECORD_SIZE_V5/CSV_HEADER_V5 as before v6 existed."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 25
    data = pack_header_v5(profile_type=4, fw_version=11, param_flags=0x03,
                           profile_amp=1.5, profile_b=0.20)
    for i in range(n):
        data += pack_record_v5(t_us=i * 1000, v_fc=12.5, v_batt=8.1,
                                u_unsat=5.0, drive_x0=0.1)
    data += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V5)

    res = db.decode_blg(data)
    check("v5 regression: version=5", res.header["version"] == 5,
          repr(res.header))
    check("v5 regression: record_size=76", res.header["record_size"] == 76,
          repr(res.header))
    check("v5 regression: csv_header is the 22-column v5 header",
          res.csv_header == CSV_HEADER_V5, res.csv_header)
    check("v5 regression: emits all records", len(res.csv_rows) == n,
          f"csv data rows={len(res.csv_rows)}, expected {n}")
    check("v5 regression: row has 22 fields (no v6 columns leaked in)",
          len(res.csv_rows[0].split(",")) == 22,
          repr(res.csv_rows[0].split(",")))

    path = write_blg(tmpdir, "v5_regress.BLG", data)
    rc, out, err = run_decoder(path)
    check("v5 regression CLI: exits 0", rc == 0, f"rc={rc} stderr={err}")
    check("v5 regression CLI: version=5 reported", "version=5" in err, err)


def test_v5_real_log_regression(tmpdir):
    """(t) logs/ML0146.BLG (a real checked-in fw v14 capture) decodes to
    CSV content byte-for-byte identical to the committed
    logs/ML0146/ML0146.csv. Unlike test_v5_regression (s), which packs and
    decodes synthetic vectors built from this SAME test file's assumptions
    about the v5 layout, this exercises the actual firmware-written bytes
    against the actual previously-committed decoder output -- a v6-round
    regression that flips a v5 field order or column position would be
    caught here even if it happened to keep (s) self-consistent.

    SKIPPED (not FAILED) if either file is absent -- the tooling must not
    require logs/ to exist, e.g. in a sparse checkout."""
    blg_path = REPO_ROOT / "logs" / "ML0146.BLG"
    csv_path = REPO_ROOT / "logs" / "ML0146" / "ML0146.csv"
    if not blg_path.is_file():
        skip("v5 real-log regression", f"{blg_path} not present (sparse checkout?)")
        return
    if not csv_path.is_file():
        skip("v5 real-log regression", f"{csv_path} not present (sparse checkout?)")
        return

    rc, out, err = run_decoder(blg_path)
    check("v5 real-log regression: decoder exits 0", rc == 0,
          f"rc={rc} stderr={err}")

    with open(csv_path, "r", newline="") as f:
        expected_csv = f.read()

    check("v5 real-log regression: CSV content byte-for-byte identical "
          "to logs/ML0146/ML0146.csv",
          out == expected_csv,
          f"produced {len(out)} bytes, expected {len(expected_csv)} bytes "
          f"(first mismatch context omitted -- compare files directly)")
    check("v5 real-log regression: header line is the 22-column v5 header",
          out.splitlines()[0] == CSV_HEADER_V5 if out else False,
          out.splitlines()[0] if out else "<empty>")


def test_fw_version_parts_and_ff_off_variant(tmpdir):
    """WQ-008: the FF-off reference build logs fw_version 1039 (FW_VERSION +
    1000). fw_version_parts() splits it into (39, variant name); the banner
    names the variant, keeps "fw_version=<n>" as its first token, and the
    header dict gains no key."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    check("fw_version_parts(None) == (None, None)",
          db.fw_version_parts(None) == (None, None), repr(db.fw_version_parts(None)))
    check("fw_version_parts(38) == (38, None)",
          db.fw_version_parts(38) == (38, None), repr(db.fw_version_parts(38)))
    check("fw_version_parts(39) == (39, None)",
          db.fw_version_parts(39) == (39, None), repr(db.fw_version_parts(39)))
    check("fw_version_parts(1039) == (39, 'USE_DRIVE_FEEDFORWARD 0')",
          db.fw_version_parts(1039) == (39, "USE_DRIVE_FEEDFORWARD 0"),
          repr(db.fw_version_parts(1039)))
    check("fw_version_parts(999) is below the variant offset: (999, None)",
          db.fw_version_parts(999) == (999, None), repr(db.fw_version_parts(999)))
    check("fw_version_parts(1000) == (0, variant) at the offset itself",
          db.fw_version_parts(1000) == (0, "USE_DRIVE_FEEDFORWARD 0"),
          repr(db.fw_version_parts(1000)))

    keys = {"version", "record_size", "profile_type", "start_millis",
            "start_micros", "k_droop_ohm", "fw_version", "profile_amp",
            "profile_b", "hil_build"}
    n = 5
    # v1 header: pre-versioning.
    d1 = pack_header(profile_type=2)
    for i in range(n):
        d1 += pack_record(i * 1000)
    d1 += pack_trailer(records_written=n, dropped=0, close_reason=1)
    r1 = db.decode_blg(d1)
    check("v1 header: fw_base_version / fw_variant are None",
          r1.fw_base_version is None and r1.fw_variant is None,
          repr((r1.fw_base_version, r1.fw_variant)))
    check("v1 header: banner says pre-versioning",
          any("fw_version=pre-versioning " in l for l in r1.report_lines), repr(r1.report_lines))
    check("v1 header dict keeps exactly its keys", set(r1.header) == keys, repr(sorted(r1.header)))

    d = b""
    for fw, base, var, frag in ((39, 39, None, "fw_version=39 profile_type="),
                                (1039, 39, "USE_DRIVE_FEEDFORWARD 0",
                                 "fw_version=1039 (v39, USE_DRIVE_FEEDFORWARD 0 variant) profile_type=")):
        d = pack_header_v9(profile_type=8, fw_version=fw, param_flags=0x00)
        for i in range(n):
            d += pack_record_v9(t_us=i * 1000)
        d += pack_trailer(records_written=n, dropped=0, close_reason=1,
                          record_size=RECORD_SIZE_V9)
        r = db.decode_blg(d)
        check(f"fw {fw}: header fw_version carried unchanged",
              r.header["fw_version"] == fw, repr(r.header))
        check(f"fw {fw}: DecodeResult fw_base_version {base}, fw_variant {var!r}",
              r.fw_base_version == base and r.fw_variant == var,
              repr((r.fw_base_version, r.fw_variant)))
        check(f"fw {fw}: banner contains {frag!r}",
              any(frag in l for l in r.report_lines), repr(r.report_lines))
        check(f"fw {fw}: banner starts fw_version={fw}",
              any(l.startswith("[decode_benchlog] version=9 fw_version=%d" % fw) for l in r.report_lines),
              repr(r.report_lines))
        check(f"fw {fw}: header dict gained no key", set(r.header) == keys, repr(sorted(r.header)))
    path = write_blg(tmpdir, "ffoff.BLG", d)
    rc, out, err = run_decoder(path)
    check("fw 1039 CLI: exits 0 and names the variant on stderr",
          rc == 0 and "fw_version=1039 (v39, USE_DRIVE_FEEDFORWARD 0 variant)" in err, err)


# ---------------------------------------------------------------------------
# WQ-005 (fw v39): BLG format v10 -- 172 B record, 56 B tail appended to v9.
# ---------------------------------------------------------------------------
RECORD_FMT_V10_TAIL = "<ffffffIIiIHHHHHBBBBBB"
RECORD_SIZE_V10 = 172
V10_TAIL_COLUMNS = [
    "ff_i_ff", "ff_v_err_ref", "ff_v_ref", "ff_a_ref", "ff_x_read",
    "ff_ph_err", "ff_la_micros", "enc_last_edge_us", "enc_pos_at_last_edge",
    "enc_period_last_us", "ff_la_frame", "ff_frame", "loop_period_last_us",
    "loop_period_max_us", "drive_tick_last_us", "loop_seq", "drive_tick_seq",
    "switch_state", "enc_last_pitches", "ff_bits", "ff_path_ffl18",
    "ff_enable", "ff_la_seen", "ff_la_lookahead_seen", "ff_build_ff",
    "ff_build_prototype", "drive_tick_inherited"]
# Spelled out literally (not imported from the decoder) so the test does not
# depend on the module under test to define its own expectation.
CSV_HEADER_V10 = CSV_HEADER_V9 + "," + ",".join(V10_TAIL_COLUMNS)


def pack_header_v10(profile_type=1, start_millis=0, start_micros=0,
                    k_droop_x1000=300, fw_version=39, param_flags=0x03,
                    profile_amp=6.0, profile_b=0.15):
    """v10 header: byte-identical to v4 through v9 except record_size=172."""
    hdr = struct.pack(HEADER_FMT, MAGIC, 10, RECORD_SIZE_V10, profile_type,
                      param_flags, start_millis, start_micros, k_droop_x1000)
    hdr += struct.pack("<H", fw_version)
    hdr += b"\x00" * (HEADER_SIZE - len(hdr))
    hdr = bytearray(hdr)
    struct.pack_into("<ff", hdr, 20, profile_amp, profile_b)
    assert len(hdr) == HEADER_SIZE
    return bytes(hdr)


def pack_record_v10(t_us, ff_i_ff=1.25, ff_v_err_ref=2.5, ff_v_ref=3.75,
                    ff_a_ref=-0.625, ff_x_read=10.25, ff_ph_err=-0.125,
                    ff_la_micros=3_000_000_001, enc_last_edge_us=2_500_000_003,
                    enc_pos_at_last_edge=-777, enc_period_last_us=4_000_000_009,
                    ff_la_frame=51234, ff_frame=40321, loop_period_last_us=1136,
                    loop_period_max_us=2272, drive_tick_last_us=2001,
                    loop_seq=200, drive_tick_seq=165, switch_state=0x29,
                    enc_last_pitches=3, ff_bits=0x15, spare10=0, **kw):
    """The v9 record with the 56 B WQ-005 tail appended (re-packs the v9 body
    so the two layouts cannot diverge in this test file)."""
    body = pack_record_v9(t_us, **kw)
    rec = body + struct.pack(
        RECORD_FMT_V10_TAIL, ff_i_ff, ff_v_err_ref, ff_v_ref, ff_a_ref,
        ff_x_read, ff_ph_err, ff_la_micros, enc_last_edge_us,
        enc_pos_at_last_edge, enc_period_last_us, ff_la_frame, ff_frame,
        loop_period_last_us, loop_period_max_us, drive_tick_last_us,
        loop_seq, drive_tick_seq, switch_state, enc_last_pitches, ff_bits,
        spare10)
    assert len(rec) == RECORD_SIZE_V10
    return rec


def _v10_log(records, **hdr_kw):
    data = pack_header_v10(**hdr_kw)
    for r in records:
        data += r
    data += pack_trailer(records_written=len(records), dropped=0,
                         close_reason=1, record_size=RECORD_SIZE_V10)
    return data


def test_v10_header_and_record(tmpdir):
    """WQ-005: v10 header + record decode. record_size=172, version=10, the
    56 B tail at CSV indices 37..63 (appended AFTER share_gov_ceiling), every
    v9 index unchanged, and the CLI agrees with the API."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    n = 10
    data = _v10_log([pack_record_v10(i * 1000, encoder_pos=500 + i,
                                     selector_bits=0x05, enc_dir_flips=i,
                                     loop_seq=(250 + i) & 0xFF,
                                     drive_tick_seq=(7 + i) & 0xFF)
                     for i in range(n)], fw_version=39)
    res = db.decode_blg(data)
    check("v10: header version=10, record_size=172",
          res.header["version"] == 10 and res.header["record_size"] == 172,
          repr(res.header))
    check("v10: fw_version=39 carried through the v4 header path",
          res.header["fw_version"] == 39, repr(res.header))
    check("v10: csv_header is the literal 64-column v10 header",
          res.csv_header == CSV_HEADER_V10, res.csv_header)
    check("v10: the 64 columns are the 37 v9 columns plus the 27-column tail",
          len(res.csv_header.split(",")) == 64
          and res.csv_header.split(",")[:37] == CSV_HEADER_V9.split(",")
          and res.csv_header.split(",")[37:] == V10_TAIL_COLUMNS,
          res.csv_header)
    check("v10: emits all records", len(res.csv_rows) == n,
          f"rows={len(res.csv_rows)}")
    f = res.csv_rows[0].split(",")
    check("v10: row has 64 fields", len(f) == 64, repr(f))
    # v9 prefix: every established index unchanged (encoder_pos 17, selector_bits 28,
    # share_gov_ceiling 36).
    check("v10: v9 indices unchanged (encoder_pos 17, selector_bits 28, share_gov_ceiling 36)",
          f[17] == "500" and f[28] == "5" and f[36] == "0",
          repr((f[17], f[28], f[36])))
    tail = dict(zip(V10_TAIL_COLUMNS, f[37:]))
    expect = {
        "ff_i_ff": "1.25", "ff_v_err_ref": "2.5", "ff_v_ref": "3.75",
        "ff_a_ref": "-0.625", "ff_x_read": "10.25", "ff_ph_err": "-0.125",
        "ff_la_micros": "3000000001", "enc_last_edge_us": "2500000003",
        "enc_pos_at_last_edge": "-777", "enc_period_last_us": "4000000009",
        "ff_la_frame": "51234", "ff_frame": "40321",
        "loop_period_last_us": "1136", "loop_period_max_us": "2272",
        "drive_tick_last_us": "2001", "loop_seq": "250", "drive_tick_seq": "7",
        "switch_state": "41", "enc_last_pitches": "3", "ff_bits": "21",
        # ff_bits 0x15 = bit0 + bit2 + bit4
        "ff_path_ffl18": "1", "ff_enable": "0", "ff_la_seen": "1",
        "ff_la_lookahead_seen": "0", "ff_build_ff": "1",
        "ff_build_prototype": "0", "drive_tick_inherited": "1"}
    for col in V10_TAIL_COLUMNS:
        check(f"v10: tail column {col} decodes to its own value",
              tail[col] == expect[col], f"{col}={tail[col]!r} expected {expect[col]!r}")
    last = res.csv_rows[-1].split(",")
    check("v10: the wrapping counters advance across records (loop_seq 250 -> 259 mod 256 = 3)",
          last[37 + V10_TAIL_COLUMNS.index("loop_seq")] == str((250 + n - 1) & 0xFF),
          repr(last[37:]))
    check("v10: v9 enc_dir_flips still decodes (index 30) beside the tail",
          last[30] == str(n - 1), last[30])

    path = write_blg(tmpdir, "v10.BLG", data)
    rc, out, err = run_decoder(path)
    check("v10 CLI: exits 0, version=10 and the trailer are reported",
          rc == 0 and "version=10" in err and "close_reason=complete" in err
          and f"records read: {n}" in err, f"rc={rc} stderr={err}")
    check("v10 CLI: stdout is header + n rows",
          out.splitlines()[0] == CSV_HEADER_V10 and len(out.splitlines()) == n + 1,
          out.splitlines()[:1])


def test_v10_ff_bits_named_columns(tmpdir):
    """WQ-005: each ff_bits bit drives exactly its own named column; the raw
    byte is kept; bits 6-7 have no column."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    names = ["ff_path_ffl18", "ff_enable", "ff_la_seen", "ff_la_lookahead_seen",
             "ff_build_ff", "ff_build_prototype"]
    base = 37 + V10_TAIL_COLUMNS.index("ff_path_ffl18")
    raw = 37 + V10_TAIL_COLUMNS.index("ff_bits")
    ok = True
    detail = []
    for bit in range(6):
        res = db.decode_blg(_v10_log([pack_record_v10(0, ff_bits=1 << bit)]))
        f = res.csv_rows[0].split(",")
        got = [int(x) for x in f[base:base + 6]]
        want = [1 if i == bit else 0 for i in range(6)]
        if got != want or f[raw] != str(1 << bit):
            ok = False
            detail.append((bit, got, f[raw]))
    check("v10 ff_bits: each of bits 0-5 sets exactly its own named column and the raw byte",
          ok, repr(detail))
    res = db.decode_blg(_v10_log([pack_record_v10(0, ff_bits=0xFF)]))
    f = res.csv_rows[0].split(",")
    check("v10 ff_bits: 0xFF -> six named columns all 1, raw byte 255 (bits 6-7 are raw only)",
          [int(x) for x in f[base:base + 6]] == [1] * 6 and f[raw] == "255", repr(f[raw - 0:]))
    check("v10 ff_bits: the six names are exactly the documented order",
          res.csv_header.split(",")[base:base + 6] == names, res.csv_header)


def test_v10_drive_tick_inherited_rule(tmpdir):
    """WQ-005: the decoder counts drive-law executions since record 1 as the
    running sum of drive_tick_seq steps modulo 256, saturated at 2.
    drive_tick_inherited is 1 while that count is 0 or 1 (so through the
    first record whose seq differs when it steps by 1), OR whenever
    drive_tick_last_us == 0; it is 0 once the count reaches 2. A first step
    of 2 or more gives 0 immediately."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    col = 37 + V10_TAIL_COLUMNS.index("drive_tick_inherited")

    def inherited(seqs, last_us=None):
        res = db.decode_blg(_v10_log(
            [pack_record_v10(i * 1000, drive_tick_seq=s,
                             **({} if last_us is None else {"drive_tick_last_us": last_us[i]}))
             for i, s in enumerate(seqs)]))
        return [int(r.split(",")[col]) for r in res.csv_rows]

    def case(name, seqs, want, last_us=None):
        got = inherited(seqs, last_us)
        check(f"inherited: {name}", got == want, f"seqs={seqs} got={got} want={want}")

    case("records 1-3 share a seq, a +1 step at record 4 keeps it inherited, the second step clears it",
         [9, 9, 9, 10, 10, 11], [1, 1, 1, 1, 1, 0])
    case("a +1 step at record 2 keeps record 2 inherited (count 1)", [9, 10, 10], [1, 1, 1])
    case("a seq that never changes keeps every record inherited", [4, 4, 4, 4], [1, 1, 1, 1])
    case("the wrap step 255 -> 0 is one step (count 1); the next step 0 -> 255 is 255 and saturates the count",
         [255, 0, 255, 255], [1, 1, 0, 0])
    case("the u8 wrap step 255 -> 0 is a step of 1 (inherited), the next +1 clears",
         [255, 0, 0, 1], [1, 1, 1, 0])
    case("a first step of 2 is not inherited (count reaches 2 immediately)", [5, 7, 7], [1, 0, 0])
    case("a first step of 3 across the wrap (254 -> 1) is not inherited", [254, 1], [1, 0])
    case("a single-record log is inherited", [1], [1])
    case("drive_tick_last_us == 0 forces 1 on a row after the count reached 2",
         [1, 2, 3, 4], [1, 1, 0, 1], last_us=[2000, 2000, 2000, 0])
    case("drive_tick_last_us == 0 on record 1 is inherited as it already was",
         [1, 2, 3], [1, 1, 0], last_us=[0, 2000, 2000])
    case("without a zero interval the same seqs clear at the second step",
         [1, 2, 3, 4], [1, 1, 0, 0], last_us=[2000, 2000, 2000, 2000])
    # The column is derived: the raw drive_tick_last_us of record 1 is NOT altered.
    res = db.decode_blg(_v10_log([pack_record_v10(0, drive_tick_last_us=777),
                                  pack_record_v10(1000, drive_tick_last_us=2272)]))
    dcol = 37 + V10_TAIL_COLUMNS.index("drive_tick_last_us")
    check("inherited: drive_tick_last_us itself is emitted unmodified on an inherited row",
          res.csv_rows[0].split(",")[dcol] == "777", res.csv_rows[0])


def test_v10_record_size_and_unsupported_version(tmpdir):
    """WQ-005: a v10 header with the wrong record_size hard-errors, and an
    unknown future version (11) is refused loudly by name."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    data = bytearray(_v10_log([pack_record_v10(0)]))
    data[5] = 116
    try:
        db.decode_blg(bytes(data))
        check("v10: record_size 116 raises ValueError", False, "no exception")
    except ValueError as e:
        check("v10: record_size 116 raises ValueError naming version 10",
              "unexpected record_size 116 for version 10" in str(e)
              and "expected 172" in str(e), str(e))
    path = write_blg(tmpdir, "v10_bad.BLG", bytes(data))
    rc, out, err = run_decoder(path)
    check("v10 CLI: bad record_size exits non-zero with an error", rc != 0 and "error:" in err, err)

    data = bytearray(_v10_log([pack_record_v10(0)]))
    data[4] = 11
    try:
        db.decode_blg(bytes(data))
        check("version 11 raises ValueError", False, "no exception")
    except ValueError as e:
        check("version 11 is refused loudly: 'unsupported version 11'",
              "unsupported version 11" in str(e), str(e))
    path = write_blg(tmpdir, "v11.BLG", bytes(data))
    rc, out, err = run_decoder(path)
    check("version 11 CLI: non-zero exit, error on stderr, no CSV on stdout",
          rc != 0 and "unsupported version 11" in err and out == "", f"rc={rc} out={out!r} err={err!r}")
    check("SUPPORTED_VERSIONS is exactly 1..10",
          tuple(db.SUPPORTED_VERSIONS) == tuple(range(1, 11)), repr(db.SUPPORTED_VERSIONS))


def test_v10_truncated(tmpdir):
    """WQ-005: a brownout (no trailer, partial record) still stops at the true end for v10."""
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db
    data = pack_header_v10()
    for i in range(5):
        data += pack_record_v10(i * 1000)
    data += b"\xA5" * (RECORD_SIZE_V10 // 2)
    res = db.decode_blg(data)
    check("v10 truncated: the 5 whole records decode and the stub is not a record",
          res.records_read == 5 and len(res.csv_rows) == 5, repr((res.records_read, len(res.csv_rows))))
    check("v10 truncated: no trailer", res.trailer is None, repr(res.trailer))


def _historical_logs():
    """Deterministic small v1..v9 logs built with this file's own packers
    (stdlib only). The captured literals below were produced by decoding
    exactly these bytes with the decoder at git HEAD BEFORE WQ-005 (the
    v9-era decode_benchlog.py, SUPPORTED_VERSIONS 1-9)."""
    n = 24
    logs = {}

    def recs(pack, **per):
        out = b""
        for i in range(n):
            kw = dict(share_sp=0.25 + 0.01 * i, v_act=0.5 * i, i_fc=1.5 + i,
                      i_batt=-0.5 * i, v_bus=16.0 + 0.0625 * i,
                      fault_flags=(i % 3), flags=(0x03 | (0x10 if i % 2 else 0)))
            kw.update(per)
            out += pack(i * 1000 + 7, **kw)
        return out

    d = pack_header(profile_type=2) + recs(pack_record)
    logs["v1"] = d + pack_trailer(n, 0, 1)
    d2 = bytearray(pack_header(profile_type=2))
    d2[4] = 2
    struct.pack_into("<H", d2, 18, 9)
    logs["v2"] = bytes(d2) + recs(pack_record) + pack_trailer(n, 3, 2)
    logs["v3"] = (pack_header_v3(profile_type=3, fw_version=5)
                  + recs(pack_record_v3) + pack_trailer(n, 0, 1, record_size=RECORD_SIZE_V3))
    logs["v5"] = (pack_header_v5(profile_type=1, fw_version=14)
                  + recs(pack_record_v5) + pack_trailer(n, 0, 1, record_size=RECORD_SIZE_V5))
    logs["v6"] = (pack_header_v6(profile_type=1, fw_version=16)
                  + recs(pack_record_v6, encoder_pos=-100) + pack_trailer(n, 0, 4, record_size=RECORD_SIZE_V6))
    logs["v7"] = (pack_header_v7(profile_type=1, fw_version=20)
                  + recs(pack_record_v7, encoder_pos=12345) + pack_trailer(n, 0, 1, record_size=RECORD_SIZE_V7))
    logs["v8"] = (pack_header_v8(profile_type=8, fw_version=27)
                  + recs(pack_record_v8, g_clamp_count=3, k_d=0.75)
                  + pack_trailer(n, 0, 1, record_size=RECORD_SIZE_V8))
    logs["v9"] = (pack_header_v9(profile_type=8, fw_version=28)
                  + recs(pack_record_v9, selector_bits=0x0F, enc_dir_sign=-1, enc_dir_flips=9)
                  + pack_trailer(n, 0, 1, record_size=RECORD_SIZE_V9))
    return logs


# (sha256 of the .BLG bytes, sha256 of header+rows CSV text, sha256 of the
# banner/report lines) captured from the PRE-WQ-005 decoder. The first column
# pins the INPUT so a changed packer cannot silently re-capture the output.
HISTORICAL_DECODE = {
    'v1': ('8a645eaa535bfd3bf28c946beef6df87ffc6b6b9cae980a0235dfbc4568e0e86',
        '74f9d2b3330049e2975fb23a647076d621a4b9c5ab3902bbb68d32e4fc02a076',
        'dc9caa2c58f2f9bb06abf8718165f5fdeb376b7b572bb8883da0e79fda84cb26'),
    'v2': ('8ce2c7a7709eb5b57501077a2dc7f2d73afb79b675396f6e6597470e1bc92584',
        '74f9d2b3330049e2975fb23a647076d621a4b9c5ab3902bbb68d32e4fc02a076',
        'baab68724a48c2cf874825a0a7f7a931b74a556dcade0f8665f13fc67f1c2925'),
    'v3': ('8a4e511b7f928c2812ab298005db0260e8ffaaafbca578a01fce18fd3ba07b22',
        'f76f2622a43d7b35d76d8618c4c4f3f0f16005140481a247534cce9655aea969',
        '3a0e0e469d62d83bc60f13bf6dc5b0a99a3d7c61797d229e8ccb3904fe34bc9b'),
    'v5': ('59a55865aeb8df567d2192d636a6e7db18da6a2f826ea8d437750f7b8aa15a02',
        '46147f65c31ac61a03e3e65a46a877470257a84e2976b8677ef9a1c253cf8ad7',
        '1cffe209d51348844c378348a099b9610ff2eee007f6b594f8c450f6624e70d5'),
    'v6': ('78feba2ee25e635d5d15721043f587307f15721ea58c8e6834976125e4f5aef2',
        'a7c3795e4d24bdd4cdb715043cfb9e7675aceb8654d750834f4322e0844b0563',
        'b208230f9d0269de08635e143e49c97860aea26a50fe862972c08f7725133509'),
    'v7': ('4e094ea9c96ed8ab0261f443a090705059cddc0ac62aaf848e28b8371a46f6fe',
        '0ace10673e960eca2e6931e0305ccd8a0b55598b5310c4add953dd0474331136',
        'a1cf6e0a4492047f1ce2b6fbefc53b2bc419897bc061a9b80944ed779dbffca1'),
    'v8': ('cfa0b0f23c559b709cd95ba7877cd3174e6f04d1f44ea3c4c84bce95d7319541',
        '30e240b085cf2efc48e411cf6b19b9fe38aeea9c860d2a995af3579133038f4f',
        '31101627461bc90c98dbe0256de79ffe4a8dcf2cbbcf74fcfd5304145e81cda0'),
    'v9': ('c16c12cfebbdd5ceac98621a97b51e25d50b7e5a62cba6bb7e9951d1a7df1eb8',
        '83e355315a35c50f1001e866ebe320b014a97ca6495efb112c30d70f93e707bf',
        'fc3d21406bfe86ee48e9ee1d7f828eedfb251ec24eedb78551edced5f6003a36'),
}
# A readable literal pair for two versions (first CSV row), also captured from the old decoder.
HISTORICAL_FIRST_ROW = {
    'v1': '7,0.25,0.5,0,0,1.5,-0,0,0,16,0,0,,,,3',
    'v9': '7,0.25,0.5,0,0,1.5,-0,0,0,16,0,12.5,8,12,0.5,0,0,0,0,0,0,0,0,0.25,0.5,0.5,0,0.300000012,15,-1,9,0,,,,3,0',
}


def test_v1_to_v9_decode_is_byte_identical_to_the_pre_v10_decoder(tmpdir):
    """WQ-005: the v10 decoder produces EXACTLY the output the pre-v10 decoder
    produced for v1-v9 logs. The expectation is a set of captured hashes plus
    two literal rows, not the code under test."""
    import hashlib
    sys.path.insert(0, str(HERE))
    import decode_benchlog as db

    def sha(b):
        return hashlib.sha256(b).hexdigest()

    logs = _historical_logs()
    check("historical: all nine captured versions are exercised",
          set(logs) == set(HISTORICAL_DECODE), repr(sorted(logs)))
    for name in sorted(logs):
        data = logs[name]
        want_blg, want_csv, want_rep = HISTORICAL_DECODE[name]
        check(f"historical {name}: the input bytes are the captured input",
              sha(data) == want_blg, sha(data))
        res = db.decode_blg(data)
        csv_text = (res.csv_header + "\n" + "\n".join(res.csv_rows) + "\n").encode()
        check(f"historical {name}: CSV (header + rows) is byte-identical to the pre-v10 decoder",
              sha(csv_text) == want_csv, sha(csv_text))
        check(f"historical {name}: banner / report lines are byte-identical to the pre-v10 decoder",
              sha("\n".join(res.report_lines).encode()) == want_rep, repr(res.report_lines))
        path = write_blg(tmpdir, f"hist_{name}.BLG", data)
        rc, out, err = run_decoder(path)
        check(f"historical {name}: the CLI stdout equals the API CSV and exits 0",
              rc == 0 and out == res.csv_header + "\n" + "\n".join(res.csv_rows) + "\n", f"rc={rc}")
    for name, row in HISTORICAL_FIRST_ROW.items():
        res = db.decode_blg(logs[name])
        check(f"historical {name}: first CSV row equals the captured literal",
              res.csv_rows[0] == row, res.csv_rows[0])


def _numpy_or_skip(name):
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        skip(name, "numpy not installed in this interpreter")
        return False


def test_v10_make_test_blg_roundtrip(tmpdir):
    """WQ-005: tools/benchlog_analysis/make_test_blg.py --v10 round trip through the decoder
    and the benchlog_analysis loader. Needs numpy; skipped under the stdlib interpreter."""
    if not _numpy_or_skip("v10 make_test_blg round trip"):
        return
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(HERE / "benchlog_analysis"))
    import decode_benchlog as db
    import make_test_blg as mk

    data = mk.build_blg(0, False, fw_version=39, v10=True)
    res = db.decode_blg(data)
    n = mk.N_SAMPLES
    check("make_test_blg --v10: version 10, 172 B records, 40000 rows, trailer complete",
          res.header["version"] == 10 and res.header["record_size"] == 172
          and len(res.csv_rows) == n and res.trailer is not None
          and res.trailer["close_reason_str"] == "complete" and not res.warnings,
          repr((res.header, len(res.csv_rows), res.trailer, res.warnings)))
    check("make_test_blg --v10: 64-column CSV with the literal v10 header",
          res.csv_header == CSV_HEADER_V10 and all(len(r.split(",")) == 64 for r in res.csv_rows[:2000]),
          res.csv_header)
    cols = res.csv_header.split(",")

    def column(name):
        j = cols.index(name)
        return [r.split(",")[j] for r in res.csv_rows]

    # Every tail column is populated (decoded from the generator's own signals, not constant garbage).
    check("make_test_blg --v10: ff_la_frame reads 65535 for the first 100 records (no Pi packet yet), then follows the frame index",
          column("ff_la_frame")[:100] == ["65535"] * 100 and column("ff_la_frame")[100] != "65535",
          repr(column("ff_la_frame")[98:103]))
    check("make_test_blg --v10: loop_period_last_us takes both generator values 1136 and 1180",
          set(column("loop_period_last_us")) == {"1136", "1180"}, repr(set(column("loop_period_last_us"))))
    check("make_test_blg --v10: loop_seq wraps (0..255 present, wrap seen)",
          column("loop_seq")[255] == "255" and column("loop_seq")[256] == "0", repr(column("loop_seq")[254:258]))
    check("make_test_blg --v10: switch_state is the constant 0x25 = 37 the generator writes",
          set(column("switch_state")) == {"37"}, repr(set(column("switch_state"))))
    check("make_test_blg --v10: ff_bits steps 0x12 -> 0x1E at record 100 -> 0x1F at record 150",
          column("ff_bits")[0] == "18" and column("ff_bits")[100] == "30" and column("ff_bits")[150] == "31",
          repr((column("ff_bits")[0], column("ff_bits")[100], column("ff_bits")[150])))
    named = {c: column(c) for c in ("ff_path_ffl18", "ff_enable", "ff_la_seen",
                                    "ff_la_lookahead_seen", "ff_build_ff", "ff_build_prototype")}
    check("make_test_blg --v10: the named ff_bits columns agree with the raw byte on every record",
          all(int(b) == (int(named["ff_path_ffl18"][i]) | int(named["ff_enable"][i]) << 1
                         | int(named["ff_la_seen"][i]) << 2 | int(named["ff_la_lookahead_seen"][i]) << 3
                         | int(named["ff_build_ff"][i]) << 4 | int(named["ff_build_prototype"][i]) << 5)
              for i, b in enumerate(column("ff_bits"))),
          "named columns disagree with ff_bits")
    inh = column("drive_tick_inherited")
    seq = column("drive_tick_seq")
    check("make_test_blg --v10: drive_tick_seq holds for the first 50 records and the inherited flag is 1 exactly there",
          inh[:50] == ["1"] * 50 and inh[50] == "0" and seq[0] == seq[49] and seq[50] != seq[0],
          repr((inh[48:52], seq[48:52])))
    res9 = db.decode_blg(mk.build_blg(0, False, fw_version=39, v9=True))
    check("make_test_blg --v10: the first 37 columns equal the --v9 log of the same seed row for row",
          all(a.split(",")[:37] == b for a, b in zip(res.csv_rows[::997], [r.split(",") for r in res9.csv_rows[::997]])),
          "v9 prefix differs")

    # The benchlog_analysis loader reads the decoded CSV with the literal column list.
    from benchlog_analysis import common
    check("common.CSV_COLUMNS_V10 equals the decoder's v10 header columns",
          list(common.CSV_COLUMNS_V10) == cols, repr(list(common.CSV_COLUMNS_V10)[36:]))
    check("common.CSV_COLUMNS_V10 tail equals decode_benchlog.CSV_COLUMNS_V10_TAIL",
          list(common.CSV_COLUMNS_V10)[len(common.CSV_COLUMNS_V9):] == list(db.CSV_COLUMNS_V10_TAIL), "tail differs")
    csv_path = Path(tmpdir) / "v10.csv"
    csv_path.write_text(res.csv_header + "\n" + "\n".join(res.csv_rows) + "\n")
    d = common.load_csv(str(csv_path))
    check("common.load_csv: a v10 CSV loads with every v10 key and the right length",
          all(c in d for c in V10_TAIL_COLUMNS) and len(d["t_us"]) == n, repr(sorted(d)[:5]))
    check("common.load_csv: the two u32 stamps survive as exact float64",
          float(d["ff_la_micros"][200]) == float(column("ff_la_micros")[200]), "stamp mismatch")
    # A v9 CSV still loads (the header table was extended, not replaced).
    csv9 = Path(tmpdir) / "v9.csv"
    csv9.write_text(res9.csv_header + "\n" + "\n".join(res9.csv_rows[:50]) + "\n")
    d9 = common.load_csv(str(csv9))
    check("common.load_csv: a v9 CSV still loads and has no v10 keys",
          "selector_bits" in d9 and "ff_i_ff" not in d9, repr(sorted(d9)[-3:]))


def test_v1_to_v9_make_test_blg_outputs_unchanged(tmpdir):
    """WQ-005: the generator's v1..v9 outputs (seed 0) are unchanged by --v10, and decode
    (with the pre-v10-captured literals below) identically. Needs numpy."""
    if not _numpy_or_skip("make_test_blg v1-v9 outputs unchanged"):
        return
    import hashlib
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(HERE / "benchlog_analysis"))
    import decode_benchlog as db
    import make_test_blg as mk

    cases = {
        "v1": dict(header_v1=True), "v2": dict(fw_version=7), "v8": dict(v8=True, fw_version=27),
        "v9": dict(v9=True, fw_version=28)}
    for name, kw in cases.items():
        data = mk.build_blg(0, False, **kw)
        res = db.decode_blg(data)
        got = (hashlib.sha256(data).hexdigest(),
               hashlib.sha256((res.csv_header + "\n" + "\n".join(res.csv_rows) + "\n").encode()).hexdigest())
        check(f"make_test_blg {name} (seed 0): bytes and the decoded CSV equal the pre-v10 capture",
              got == MAKE_TEST_BLG_HISTORICAL[name], repr(got))


MAKE_TEST_BLG_HISTORICAL = {
    'v1': ('b53ae84df9bed149a211fc28d4df07a254900b957d1d8aaa8bcb6bd7cf42e2d9',
        '4238c081be1e7a42ef7381931bd938e3908d25f14fb994684b5cb433cfdc57ce'),
    'v2': ('f59bad8ebe6891d3d4634db9c1c9d4f0763cec96345f98bffa130898f935bc74',
        '4238c081be1e7a42ef7381931bd938e3908d25f14fb994684b5cb433cfdc57ce'),
    'v8': ('20748a57eb9cf6ce1ee5bb7d3c9c48b55f82e499fca8018565dbd24355d21454',
        'a6918c270121f751fb715c933e93d94ef5b6e9ccc8e12e129b9ac61dbf66f1c3'),
    'v9': ('164716e64f0e6bc7b47b4c93f6a89862cf7a6b4b79a7569d697d3168b5f1d612',
        '0da8e9b6e8ef8e338928c84217365802b22775df9152e0f69ad9c570c7931cd9'),
}


def main():
    if not DECODER.exists():
        print(f"FAIL: decoder not found at {DECODER}")
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmpdir:
        test_wrap_straddle(tmpdir)
        test_brownout(tmpdir)
        test_io_error_close_reason(tmpdir)
        test_gap_statistics(tmpdir)
        test_decode_blg_api(tmpdir)
        test_v3_basic(tmpdir)
        test_v3_truncated(tmpdir)
        test_v3_record_size_mismatch(tmpdir)
        test_v4_header_both_valid(tmpdir)
        test_v4_header_amp_only(tmpdir)
        test_v4_header_neither_valid(tmpdir)
        test_v4_record_decode_matches_v3(tmpdir)
        test_v4_record_size_mismatch(tmpdir)
        test_v1v2_regression(tmpdir)
        test_v6_header_and_record(tmpdir)
        test_v6_negative_encoder_pos(tmpdir)
        test_v6_record_size_mismatch(tmpdir)
        test_v7_header_and_record(tmpdir)
        test_v7_near_wrap_edge_counters(tmpdir)
        test_v7_record_size_mismatch(tmpdir)
        test_v8_header_and_record(tmpdir)
        test_v8_saturating_count_kd_level_and_ceiling_bit(tmpdir)
        test_v8_record_size_mismatch(tmpdir)
        test_v7_unchanged_by_the_v8_bump(tmpdir)
        test_v9_header_and_record(tmpdir)
        test_v9_field_contract(tmpdir)
        test_v9_record_size_mismatch(tmpdir)
        test_v9_is_not_block_aligned(tmpdir)
        test_v8_unchanged_by_the_v9_bump(tmpdir)
        test_v7_unchanged_by_the_v9_bump(tmpdir)
        test_hil_build_flag(tmpdir)
        test_share_ceiling_column(tmpdir)
        test_v6_regression(tmpdir)
        test_v5_regression(tmpdir)
        test_v5_real_log_regression(tmpdir)
        test_fw_version_parts_and_ff_off_variant(tmpdir)
        test_v10_header_and_record(tmpdir)
        test_v10_ff_bits_named_columns(tmpdir)
        test_v10_drive_tick_inherited_rule(tmpdir)
        test_v10_record_size_and_unsupported_version(tmpdir)
        test_v10_truncated(tmpdir)
        test_v1_to_v9_decode_is_byte_identical_to_the_pre_v10_decoder(tmpdir)
        test_v10_make_test_blg_roundtrip(tmpdir)
        test_v1_to_v9_make_test_blg_outputs_unchanged(tmpdir)

    total = _passed + _failed
    print(f"\n{_passed}/{total} passed" +
          (f" ({_skipped} skipped)" if _skipped else ""))
    sys.exit(0 if _failed == 0 else 1)


if __name__ == "__main__":
    main()
