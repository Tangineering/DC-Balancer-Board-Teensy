#!/usr/bin/env python3
"""Decode .BLG bench-log files (format versions 1-10) into CSV.

The firmware writer lives in teensy_controller/teensy_controller.ino
(State 98 SD-card logging, see PLAN.md sec 9g). File layout:

  Header (32 B, LE): magic b'BLG1', u8 version(=1|2|3|4), u8 record_size
    (=52 for v1/v2, 68 for v3/v4), u8 profile_type (bitmask: 1=PS, 2=TP,
    4=DC, 8=MANUAL -- the fw v9 operator-driven 'K 1' run, filed as
    MLnnnn.BLG and carrying no profile parameters; WQ-068: 0x10=RUN, the bench
    Run log ('L' in Idle, RLnnnn.BLG), 0x20=HILRUN, the HIL Run log (the HIL
    control frame, HLnnnn.BLG)), u8 pad/param_flags
    (see below), u32 start_millis, u32
    start_micros, u16 K_DROOP_x1000 (ohms x1000), then in format v2+ a u16
    fw_version at offset 18 (the FW_VERSION the firmware was built with,
    see docs/firmware-versions.md; v1 files predate firmware versioning
    and report fw_version None / "pre-versioning"), zero-padded to 32 B.
    The header's own record_size byte is cross-checked against the size
    expected for its version; a mismatch is a hard error (a
    version/record_size pair that disagrees with itself means a corrupt
    or unrecognised file, not a new format).

  Header, format v4 (adds two per-run profile parameters; RECORD format is
    UNCHANGED from v3 -- v4 records are byte-identical to v3 records, still
    68 B / RECORD_FMT_V3): the byte at offset 7 (pad in v1-v3) becomes a
    param-valid flags byte: bit0 = profileAmp valid, bit1 = profileB valid.
    Bytes 20-23 (LE f32) carry profileAmp (Imax for T/W profiles, Vmax for
    Y; invalid/0.0 for R/D). Bytes 24-27 (LE f32) carry profileB (the W/Y
    share-clip bound b; invalid/0.0 otherwise). Byte 19 is the high byte of
    fw_version; bytes 28-31 are reserved zero EXCEPT in an HL file
    (profile_type 0x20, WQ-068), where they carry the u32 LE HIL run tag
    (DecodeResult.run_tag). A value is only trusted when its valid bit is set --
    decode_blg() reports it as None in the header dict and omits it from
    the banner line when the bit is clear, regardless of what garbage (or
    stale zero) sits in the float bytes.

  Record, format v1/v2 (52 B, LE): u32 t_us, then 10x f32 (share_sp,
    share_act, v_sp, v_act, I_fc, I_batt, gFC, gBT, V_bus, I_cmd),
    u16 fault_flags, u8 ps_phase, u8 dc_phase, u8 trap_phase, u8 flags,
    u8 pad[2]. flags bit0 = a profile / live share loop is driving the
    droop MDACs this tick; bit1 = velocity chain valid (v_sp/v_act
    meaningless when clear). Phase bytes are 0xFF when that profile isn't
    running.

  Record, format v3 (68 B, LE): u32 t_us, then 14x f32 (share_sp,
    share_act, v_sp, v_act, I_fc, I_batt, gFC, gBT, V_bus, I_cmd, V_fc,
    V_batt, V_chg, V_rgn), u16 fault_flags, u8 ps_phase, u8 dc_phase,
    u8 trap_phase, u8 flags, u8 pad[2]. v3 appends four source/node
    voltage channels (V_fc, V_batt, V_chg, V_rgn) after I_cmd; bit0/bit1
    of flags are unchanged from v1/v2 (droop-drive / velocity-chain-valid).
    v3 also defines two new flags bits describing the share loop's control
    mode this tick: bit2 (0x04) = closed-loop control active this tick;
    bit3 (0x08) = closed-loop has been active continuously since the last
    share-control reset. The four combinations decode as: bit2=1 (bit3
    irrelevant) = closed-loop; bit2=0/bit3=1 = HOLD (closed-loop was
    active since the last reset but is not driving this tick);
    bit2=0/bit3=0 = open-loop feedforward. The decoder passes the flags
    byte through unchanged (raw uint) in both v1/v2 and v3 CSVs -- this is
    a documentation-only addition, decode behaviour is identical.

  Header, format v5 (fw v11): adds no header fields -- v5 is IDENTICAL to v4
    in the header (32 B layout, same offsets, same param-valid flags byte
    at offset 7, same profileAmp/profileB fields). Only the RECORD format
    changes; see below. v4's `if version >= 4:` header branches (fw_version,
    param_flags, profileAmp/profileB) already cover v5 unchanged.

  Record, format v5 (76 B, LE): the existing v3/v4 68 B record (u32 t_us,
    14x f32 channel columns, u16 fault_flags, u8 ps_phase, u8 dc_phase, u8
    trap_phase, u8 flags, u8 pad[2]) with two little-endian f32 fields
    APPENDED at the end (offsets 0-67 unchanged):
      offset 68-71: u_unsat  -- drive controller pre-clamp output [A]
                    (PI-fallback build: the PI controller's pre-clamp
                    command instead).
      offset 72-75: drive_x0 -- Youla drive controller integrator state
                    x[0] (PI-fallback build: pi_motor_accum instead).
    These two fields legitimately repeat in pairs (1 kHz sampling vs a
    500 Hz controller tick) -- this is not a decode bug or a logging
    artifact.
    flags gains two new bits, in the SAME byte/offset as before (the
    decoder passes the whole byte through raw in the CSV, exactly as it
    does for bit0-bit3 today -- no new CSV columns from the flag bits
    themselves): bit4 (0x10) = this tick's drive command came from the
    Youla drive controller (clear = PI fallback); bit5 (0x20) = this
    tick's share loop is the Youla share controller (clear = PI
    fallback).

  Record, format v5/v6/v7 (fw v21): flags gains a further bit in the SAME
    byte/offset -- bit6 (0x40) = this record was written by a HIL_SIM
    build (Teensy running against tools/hil_plant_sim.py's simulated
    plant, not the real board -- see docs/HIL_MODE.md). Passed through raw
    in the CSV `flags` column exactly like bit4/bit5, no new column. A HIL
    record's rail values are whatever the simulator injected, so any
    analysis that treats them as real bench measurements (e.g. the
    encoder_diagnostics scale audit, which compares encoder_pos-derived
    truth velocity against an injected v_act) is comparing a simulated
    signal against itself and draws no hardware conclusion. This decoder
    surfaces it as a header-level `hil_build` flag (true if ANY record in
    the file has bit6 set) plus a WARNING line/banner note, so a HIL log
    is identifiable without inspecting individual records.

  Record, format v7 (fw v26): flags gains a further bit in the SAME
    byte/offset -- bit7 (0x80) = a source current ceiling of the fw v26
    share governor was BINDING on this tick (either channel; the record
    does not separate FC from BT, only the HIL observation frame's aux
    byte and the State-98 'S' dump do). The record size and the v7 record
    layout are UNCHANGED: bit7 was a spare bit in an existing byte, so no
    format version moves. The raw byte still passes through the CSV
    `flags` column exactly as bits 0-6 do; in addition, and unlike bit4-
    bit6, v7 rows carry a derived 0/1 helper column `share_gov_ceiling` at
    the END of the row (see the format-v7 CSV paragraph below). The
    helper exists because the clamp is a REFERENCE-side bound: "the
    governor held the channel at its ceiling" and "the load stopped
    there" are indistinguishable from the logged currents alone, so the
    bit is the only in-log observable and every consumer would otherwise
    re-implement the same mask. It is emitted for v7 AND v8 -- bit7 keeps
    its fw v26 meaning in the v8 record, and the pre-v7 CSV layouts stay
    pinned by their regression tests. On a v7 log written by fw v21-v25 the
    bit is never set and the column reads 0 throughout.

  Header, format v6 (fw v16): adds no header fields -- v6 is IDENTICAL to
    v4/v5 in the header (32 B layout, same offsets). Only the RECORD format
    changes; see below. The existing `if version >= 4:` header branches
    already cover v6 unchanged.

  Record, format v6 (92 B, LE): the v5 76 B record (offsets 0-75 unchanged)
    with four more fields APPENDED at the end:
      offset 76-79: i32 encoder_pos -- raw quadrature-decoded encoder count
                    (signed, direction-sensitive).
      offset 80-83: u32 enc_period_ref_us -- edge-period estimator's
                    reference period [us] this tick.
      offset 84-87: u32 enc_multi_pitch_count -- CUMULATIVE counter of
                    multi-pitch (k>1) period reinterpretations (see fw v13's
                    adaptive-filter k-branch); diff consecutive samples to
                    get a per-interval rate, do not read it as an
                    instantaneous count.
      offset 88-91: u32 enc_spurious_drop_count -- CUMULATIVE counter of
                    dropped intervals (raw floor + the 0.625x-of-reference
                    gate + the per-pitch floor, fw v16); also a running
                    total, diff to rate it.
    Both counters are firmware-side free-running u32 counts -- a diff that
    goes negative across a sample pair means the counter wrapped, not that
    something reversed; this decoder does not attempt unwrap correction, it
    only exposes the raw cumulative value.

  Header, format v7 (fw v20): adds no header fields -- v7 is IDENTICAL to
    v4/v5/v6 in the header (32 B layout, same offsets). Only the RECORD
    format changes; see below. The existing `if version >= 4:` header
    branches already cover v7 unchanged.

  Record, format v7 (106 B, LE): the v6 92 B record (offsets 0-91 unchanged)
    with five more fields APPENDED at the end:
      offset 92-95:  u32 enc_edge_count_a -- raw channel-A ISR edge count
                     (encEdgeCountA; CHANGE interrupts, so a clean
                     quadrature stream produces 2 edges per slot per
                     channel).
      offset 96-99:  u32 enc_edge_count_b -- raw channel-B ISR edge count
                     (encEdgeCountB).
      offset 100-101: u16 enc_phase_ewma -- inter-channel quadrature phase
                     EWMA, fixed-point 1/256ths of a pitch (this decoder
                     emits value/256.0 in the CSV: a direct dimensionless
                     pitch fraction). Healthy mount reads ~0.25 (A leads B,
                     forward; the 90-slot wheel's 43 deg sensor offset as
                     installed); drift toward 0.0/0.5 is the aligned-edges
                     failure mode. Direction-gated to forward rotation and
                     plausibility-gated (dt_AB < period_ref) in firmware.
      offset 102-103: u16 enc_duty_a_ewma -- channel-A optical duty EWMA,
                     same 1/256 fixed point (CSV emits value/256.0: the
                     fraction of the period the channel is high; healthy
                     ~0.50).
      offset 104-105: u16 enc_duty_b_ewma -- channel-B optical duty EWMA,
                     same encoding/CSV scaling.
    FIELD CLASSES -- the v6/v7 encoder-diagnostic fields fall into THREE
    distinct classes, and reading one with another class's convention is a
    consumer bug:
      * boot-monotonic counters (enc_edge_count_a/b): CUMULATIVE, diff
        consecutive samples for a rate; NEVER cleared by encoderVelReset()
        -- a negative diff means uint32 wrap or an MCU reset, NOT a mid-run
        firmware-side clear.
      * reset-cleared counters (enc_multi_pitch_count,
        enc_spurious_drop_count): CUMULATIVE, diff for a rate; cleared by
        encoderVelReset(), so a negative diff means a mid-run reset.
      * levels (enc_period_ref_us, enc_phase_ewma, enc_duty_a_ewma,
        enc_duty_b_ewma): read directly, NEVER differenced; the three EWMA
        levels are cleared by encoderVelReset() (unlike the boot-monotonic
        edge counters).
    As with the v6 counters, this decoder does no unwrap correction on the
    counter classes; it exposes the raw cumulative values.

  Header, format v8 (fw v27 rev 2): adds no header fields -- v8 is IDENTICAL
    to v4/v5/v6/v7 in the header (32 B layout, same offsets). The existing
    `if version >= 4:` header branches already cover v8 unchanged. One
    SEMANTIC change, with no layout consequence: the u16 K_DROOP_x1000 field
    at offset 16 still carries the firmware's fixed K_DROOP constant, but
    from fw v27 rev 2 that constant is the load schedule's FLOOR, not the
    droop scale in use. The scale actually applied varies with load and is
    carried per record; see `k_d` below.

  Record, format v8 (112 B, LE): the v7 106 B record (offsets 0-105
    unchanged) with two more fields APPENDED at the end:
      offset 106-107: u16 g_clamp_count -- CUMULATIVE, SATURATING count of
                     MDAC writes whose commanded droop gain exceeded full
                     scale and was clamped to 1.0 by setDroopMdac(). Diff
                     consecutive samples for a rate, but note it STOPS at
                     65535 instead of wrapping, so a run of equal maximum
                     values means "saturated", not "quiet". A non-zero value
                     means the governor's ~20 ms filtered total and the
                     applied droop ratio disagreed about the load; the CODE
                     was clipped, the ratio was not.
      offset 108-111: f32 k_d -- the LIVE load-scheduled droop scale [ohm]
                     this record's gFC/gBT were computed with, i.e.
                     gFC = k_d / (RE_MAX * r) and gBT = k_d / (RE_MAX *
                     (1 - r)). It is a LEVEL: read it directly, never
                     difference it. WHY IT IS A RECORD FIELD AND NOT A
                     HEADER FIELD: through format v7 the droop scale was the
                     compile-time constant K_DROOP, so the header value plus
                     gFC recovered the applied ratio exactly. fw v27 rev 2
                     schedules the scale on the filtered total current, so a
                     single header value no longer describes a run and a v7
                     decoder's ratio recovery would be silently wrong. Above
                     RE_MAX * SHARE_KD_SAFETY * SHARE_MINORITY_I_MIN_A /
                     K_DROOP = 0.906 A of filtered total the
                     schedule floors at K_DROOP and this column equals the
                     header's k_droop_ohm exactly.
    The v6/v7 THREE-CLASS field contract extends to these two: k_d joins the
    LEVELS, g_clamp_count joins the counters as a saturating boot-monotonic
    one (setDroopMdac() has no clear site; only hilWarmReset() zeroes it).

  Trailer: a record with t_us == 0xFFFFFFFF (sentinel), reinterpreted as
    u32 sentinel, u32 records_written, u32 dropped_count, u8 close_reason
    (1=complete, 2=stop, 3=X, 4=Q, 5=fault, 6=io_error; WQ-068: 7=disarm,
    the Run log closed by its arming route, 8=test_entry, the Run log closed
    by State-98 entry), u8 error_code,
    u32 abandoned (sampled but never drained -- wedged-card close),
    rest zero -- padded out to the version's full record size (52 B for
    v1/v2, 68 B for v3).

Usage: python decode_benchlog.py FILE.BLG [-o out.csv]

CSV goes to stdout (or -o); trailer stats, close reason, gap statistics,
and a records-read-vs-trailer-total consistency check go to stderr.

t_us is micros() at sample, which wraps every 4294.967296 s (71.58 min); a
run is far shorter than that but can still STRADDLE a wrap, so the guard
compares the modular step (t_us - prev) mod 2**32 against MAX_GAP_US rather
than requiring a raw increase. The first record whose modular step is zero
or implausibly large is where the real data ended -- this is how a missing
trailer (file ends mid-record or with no sentinel, e.g. power loss mid-run)
is distinguished from stale pre-allocated card content following the last
real record (the firmware pre-allocates 32 MB and a brownout leaves
whatever was on the card there). A candidate trailer record is only
accepted as a real trailer if its close_reason is one of the known values
above; otherwise it is treated as data and falls through to the same step
check (guards against a legitimate sample landing on t_us == 0xFFFFFFFF,
p ~= 9.3e-6 per run).

v_sp/v_act are blanked in the CSV when flags bit1 (velocity chain valid) is
clear -- see above.

Format v4 adds no CSV columns -- v4 files decode with the same 20-column
v3 CSV layout (RECORD_INFO[4] reuses the v3 record format/csv_header). The
new profileAmp/profileB values are header-only metadata: they are reported
in the banner report line (see below) and exposed on DecodeResult.header,
not written into the CSV.

Format v5 adds two CSV columns -- u_unsat and drive_x0 -- inserted right
before fault_flags (i.e. immediately after V_rgn), giving a 22-column
CSV_HEADER_V5. The header itself is unchanged from v4 (RECORD_INFO[5] has
its own record fmt/size/csv_fields/csv_header but reuses v4's header
decode path unmodified).

Format v6 adds four more CSV columns -- encoder_pos, enc_period_ref_us,
enc_multi_pitch_count, enc_spurious_drop_count -- APPENDED after drive_x0
(i.e. still before fault_flags), giving a 26-column CSV_HEADER_V6. The
header itself is unchanged from v4/v5 (RECORD_INFO[6] has its own record
fmt/size/csv_fields/csv_header but reuses v4's header decode path
unmodified).

Format v7 adds five more CSV columns -- enc_edge_count_a, enc_edge_count_b,
enc_phase_ewma, enc_duty_a_ewma, enc_duty_b_ewma -- APPENDED after
enc_spurious_drop_count (i.e. still before fault_flags), giving a
31-column CSV_HEADER_V7. The three EWMA columns are emitted as raw/256.0
(direct pitch/period fractions), not as the raw fixed-point integers. The
header itself is unchanged from v4/v5/v6 (RECORD_INFO[7] has its own
record fmt/size/csv_fields/csv_header but reuses v4's header decode path
unmodified).

Format v7 also carries one DERIVED column -- `share_gov_ceiling`, the fw v26
current-ceiling bit (flags bit7, 0x80) as a 0/1 integer. It is appended
AFTER `flags`, at the very end of the row, so every established v7 column
index is unchanged and the row grows to 32 columns. It is derived, not a
record field, which is why it does not sit with the record fields before
fault_flags and why it is absent from CSV_FIELDS_V7 (that list names the
float channel columns only, exactly as it excludes fault_flags/flags).
The raw `flags` byte is still emitted unchanged beside it, so a consumer
that prefers its own mask is unaffected.

Record, format v9 (116 B, LE): the v8 112 B record (offsets 0-111
    unchanged) with four more bytes APPENDED at the end. The record's
    `flags` byte has been fully allocated since fw v26, and both subjects
    below are run-defining state a decoded run cannot reconstruct, which is
    why this is a format bump and not two more flag bits.
      offset 112: u8 selector_bits -- the fw v28 source selector's state, a
                     LEVEL bit field. bit0 the selector is ARMED; bit1 the
                     FUEL CELL is selected (0 = battery); bit2 this arm came
                     from the fw v28 rev 5 RE-ENTRY rule rather than from a
                     profile start, which is the only way to tell a
                     mid-profile re-arm from a boundary one; bit3 an
                     encoder-sense EEPROM commit is queued for
                     encDirCommitTick(). Bits 4-7 are reserved and written
                     0. Read per record, never differenced.
      offset 113: i8 enc_dir_sign -- +1 if the quadrature decoder's sense is
                     trusted as wired, -1 if the fw v28 rev 2 runaway
                     detector flipped it. SIGNED: a flipped run must decode
                     as -1, not 255. `v_act` in the SAME record ALREADY
                     carries the factor, so this field EXPLAINS a velocity
                     trace, it does not correct one. A LEVEL.
      offset 114: u8 enc_dir_flips -- encDirFlipCount, a BOOT-MONOTONIC
                     SATURATING counter CLAMPED to 255 (the firmware's own
                     counter is 16-bit; the clamp is what keeps the field's
                     class true). A run of 255s means "saturated", not
                     "quiet".
      offset 115: u8 spare -- reserved, always 0. Not a CSV column.
    SIZING NOTE, because it changed: 116 does not divide 512, so a firmware
    drain chunk is FOUR records = 464 B and a record boundary no longer
    coincides with a card block. Format v8's exact division was a
    coincidence, not a requirement, and nothing here assumes it: this
    decoder walks the stream by the stride the HEADER declares. That is also
    what makes a v9 log fail LOUDLY under a v8-only decoder, as a
    record_size mismatch, rather than decoding as garbage.

Format v8 adds two more CSV columns -- g_clamp_count and k_d -- APPENDED
after enc_duty_b_ewma (i.e. still before fault_flags), giving a 34-column
CSV_HEADER_V8. The derived `share_gov_ceiling` helper column described above
is emitted for v8 as well as v7 (flags bit7 keeps its fw v26 meaning), still
at the very end of the row. The header itself is unchanged from v4-v7
(RECORD_INFO[8] has its own record fmt/size/csv_fields/csv_header but reuses
v4's header decode path unmodified). v1-v7 decoding is byte-identical to
before this version existed: every pre-v8 format has its own RECORD_INFO
entry and its own CSV header constant, none of which this bump touches.

Format v9 adds three more CSV columns -- selector_bits, enc_dir_sign and
enc_dir_flips -- APPENDED after k_d (i.e. still before fault_flags), giving
a 37-column CSV_HEADER_V9. The record's reserved `spare` byte is
deliberately NOT a column: it is always 0, and a column for it would invite
a reader to treat it as data. The derived `share_gov_ceiling` helper is
emitted for v9 exactly as for v7 and v8, still at the very end of the row,
and the header itself is unchanged from v4-v8. v1-v8 decoding is
byte-identical to before this version existed.

Record, format v10 (172 B, LE; fw v39, WQ-005 BLG Version 10): the v9
    116 B record (offsets 0-115 unchanged; `spare` at 115 still 0) with
    56 more bytes APPENDED at the end. The header is unchanged from v4-v9.
      offset 116: f32 ff_i_ff        -- driveFf_iFF, the last feedforward
                     current [A].
      offset 120: f32 ff_v_err_ref   -- driveFf_vErrRef, the shaped reference
                     delayed by the estimator delay [m/s]: what the feedback
                     compared v_act to.
      offset 124: f32 ff_v_ref       -- driveFf_vRef, the shaped reference
                     v_traj [m/s].
      offset 128: f32 ff_a_ref       -- driveFf_aRef, its exact slope [m/s^2].
      offset 132: f32 ff_x_read      -- driveFf_x - driveFf_xInc, the B-spline
                     position the shaper READ on the last drive tick
                     [frames] (D-623 criterion).
      offset 136: f32 ff_ph_err      -- driveFf_phErr, the phase error of the
                     last new frame [frames].
      offset 140: u32 ff_la_micros   -- driveFfLa_micros, micros() at the first
                     packet of the present Pi frame (a STAMP).
      offset 144: u32 enc_last_edge_us -- encLastEdgeUs, micros() at the last
                     ACCEPTED A-rise (a STAMP).
      offset 148: i32 enc_pos_at_last_edge -- encPosAtLastEdge.
      offset 152: u32 enc_period_last_us -- the last STORED per-pitch ring
                     period [us].
      offset 156: u16 ff_la_frame    -- driveFfLa_frame (0xFFFF at boot; 65535
                     is also a legal wrapped frame index, so it is emitted
                     raw and never blanked).
      offset 158: u16 ff_frame       -- driveFf_frame.
      offset 160: u16 loop_period_last_us -- the previous loop period [us],
                     saturating at 65535.
      offset 162: u16 loop_period_max_us  -- the maximum loop period since the
                     previous STORED record [us], saturating.
      offset 164: u16 drive_tick_last_us  -- the last drive-law interval [us],
                     saturating.
      offset 166: u8  loop_seq       -- wraps 255 -> 0; difference mod 256.
      offset 167: u8  drive_tick_seq -- low byte of the drive-law execution
                     counter; difference mod 256.
      offset 168: u8  switch_state   -- the six ideal-diode switch levels (the
                     telemetry offset-52 bitmask).
      offset 169: u8  enc_last_pitches -- nearest whole pitch of the last
                     accepted interval, saturating 255.
      offset 170: u8  ff_bits        -- bit0 the feedforward path is in use
                     (driveFfPathLast; it is FFL-18 only when bit5 is 0,
                     and the adc47c1 prototype shaper when bit5 is 1; the
                     CSV column keeps the name ff_path_ffl18), bit1
                     driveFfEnable, bit2 driveFfLa_seen, bit3
                     driveFfLa_laSeen, bit4 build USE_DRIVE_FEEDFORWARD,
                     bit5 build DRIVE_FF_PROTOTYPE, bits 6-7 reserved 0.
      offset 171: u8  spare10        -- reserved, always 0. Not a CSV column.
    INHERITED DRIVE TICK (docs/loop_period_tracking.md section 3): the first
    record's drive_tick_last_us was measured before the log opened. The
    first drive-law execution after record 1 measures an interval that
    STARTS at an execution at or before record 1 (a pre-open tick, or the
    pause before the first in-log execution), so it is not a clean in-log
    tick either. The decoder counts the drive-law executions since record 1
    as the running sum of the drive_tick_seq steps modulo 256 and emits a
    derived 0/1 column `drive_tick_inherited`: 1 while that count is 0 or
    1, that is, through the first record whose drive_tick_seq differs from
    record 1's when the counter steps by 1, and 0 once the count reaches
    2. A drive_tick_last_us of 0 (no drive-law interval measured since
    boot) is also flagged 1. Exclude rows with 1 from any drive-tick
    statistic; the column alone is sufficient.

Format v10 appends its columns at the VERY END of the row, AFTER the
derived `share_gov_ceiling` column, so every established v9 column index is
unchanged (the v7 `share_gov_ceiling` precedent): the 37 v9 columns, then
ff_i_ff, ff_v_err_ref, ff_v_ref, ff_a_ref, ff_x_read, ff_ph_err,
ff_la_micros, enc_last_edge_us, enc_pos_at_last_edge, enc_period_last_us,
ff_la_frame, ff_frame, loop_period_last_us, loop_period_max_us,
drive_tick_last_us, loop_seq, drive_tick_seq, switch_state,
enc_last_pitches, ff_bits (raw byte), then six DERIVED 0/1 columns named
after the ff_bits bits (ff_path_ffl18, ff_enable, ff_la_seen,
ff_la_lookahead_seen, ff_build_ff, ff_build_prototype) and the derived
`drive_tick_inherited`, giving a 64-column CSV_HEADER_V10. v1-v9 decoding is
byte-identical to before this version existed.

Gap statistics (printed to stderr): max_interval_us is the largest modular
step between consecutive records; missed_periods sums, over every step,
max(round(delta_us / 1000) - 1, 0) -- i.e. how many 1 kHz control ticks
appear to have not run at all. A missed period means the 1 kHz control tick
itself did not run that millisecond (the log's sample gate shares the
controllers' no-backfill rate-limiter), so gaps are control-loop-health
events disclosed in-band by the log, not logger data loss.

Importable API: decode_blg(data) -> DecodeResult parses an in-memory .BLG
buffer without touching stdout/stderr/argv, for use by other tools (see
tools/benchlog_analysis/). main() is a thin CLI wrapper around it that
reproduces the exact stdout/stderr byte stream documented above. The
result's csv_header (not the module-level CSV_HEADER constant) is the
correct CSV header line for the decoded file's version -- v1/v2 files get
the 16-column CSV_HEADER, v3/v4 files get the 20-column CSV_HEADER_V3, v5
files get the 22-column CSV_HEADER_V5, v6 files get the 26-column
CSV_HEADER_V6, v7 files get the 31-column CSV_HEADER_V7, v8 files get
the 34-column CSV_HEADER_V8, v9 files get the 37-column
CSV_HEADER_V9, and v10 files get the 64-column CSV_HEADER_V10.
DecodeResult.header also carries "profile_amp" and "profile_b" (float or
None -- None for v1-v3 files and for a v4 file whose corresponding valid
bit is clear).
"""
import argparse
import struct
import sys
from dataclasses import dataclass, field

MAGIC = b"BLG1"
HEADER_FMT = "<4sBBBBIIH"
HEADER_SIZE = 32

# v1/v2 record layout (kept as module-level constants for back-compat with
# any external importer that reads them directly -- they describe the
# v1/v2 record only, now that v3 exists alongside it).
RECORD_FMT = "<I10fHBBBB2x"
RECORD_SIZE = 52

# v3 record layout: adds V_fc, V_batt, V_chg, V_rgn (4 f32) after I_cmd.
RECORD_FMT_V3 = "<I14fHBBBB2x"
RECORD_SIZE_V3 = 68

# v5 record layout: v3/v4's 68 B record with u_unsat, drive_x0 (2 f32)
# APPENDED at the end (offsets 0-67 unchanged) -- see the module docstring.
RECORD_FMT_V5 = "<I14fHBBBB2xff"
RECORD_SIZE_V5 = 76

# v6 record layout: v5's 76 B record with encoder_pos (i32),
# enc_period_ref_us (u32), enc_multi_pitch_count (u32),
# enc_spurious_drop_count (u32) APPENDED at the end (offsets 0-75
# unchanged) -- see the module docstring.
RECORD_FMT_V6 = "<I14fHBBBB2xffiIII"
RECORD_SIZE_V6 = 92

# v7 record layout: v6's 92 B record with enc_edge_count_a (u32),
# enc_edge_count_b (u32), enc_phase_ewma (u16), enc_duty_a_ewma (u16),
# enc_duty_b_ewma (u16) APPENDED at the end (offsets 0-91 unchanged).
# The edge counters are boot-monotonic (never cleared by
# encoderVelReset(), unlike the v6 counters); the three u16 EWMA fields
# are LEVELS in 1/256 fixed point -- see the module docstring's
# three-class field contract.
RECORD_FMT_V7 = "<I14fHBBBB2xffiIIIIIHHH"
RECORD_SIZE_V7 = 106

# v8 record layout: v7's 106 B record with g_clamp_count (u16) and k_d (f32)
# APPENDED at the end (offsets 0-105 unchanged). The u16 sits first so the
# f32 lands 4-byte aligned in the firmware struct and the record carries no
# implicit padding -- 112 is a multiple of 4.
RECORD_FMT_V8 = "<I14fHBBBB2xffiIIIIIHHHHf"
RECORD_SIZE_V8 = 112

# v9 record layout: v8's 112 B record with selector_bits (u8), enc_dir_sign
# (i8), enc_dir_flips (u8) and one spare byte APPENDED at the end (offsets
# 0-111 unchanged), and the 32 B header layout unchanged.
#   112  u8  selector_bits   bit0 shareBatteryOnlyArmed, bit1 shareSelectorFC
#                            (0 = battery selected), bit2 shareSelectorReArmed
#                            (this arm came from the fw v28 rev 5 RE-ENTRY rule
#                            rather than from a profile start), bit3
#                            encDirStorePending (an encoder-sense EEPROM commit
#                            is queued), bit4 shareSelectorReArmInhibit (fw v28
#                            rev 6 -- a SAFETY disarm is refusing a re-arm);
#                            bits 5-7 reserved, written 0
#   113  i8  enc_dir_sign    +1 as wired, -1 flipped by the runaway detector.
#                            SIGNED: a flipped sense must decode as -1, not 255.
#                            v_act in the same record ALREADY carries the factor
#   114  u8  enc_dir_flips   encDirFlipCount, CLAMPED to 255
#   115  u8  spare           reserved, always 0
# FIELD CLASSES (the v6/v7 three-class contract, extended): selector_bits and
# enc_dir_sign are LEVELS -- read per record, never differenced; enc_dir_flips
# is a BOOT-MONOTONIC SATURATING counter, so a run of 255s means "saturated",
# not "quiet".
# ALIGNMENT, STATED BECAUSE IT CHANGED: 116 does not divide 512, so a v9 drain
# chunk is FOUR records = 464 B and a record boundary no longer coincides with a
# card block. Nothing in this decoder may assume 512 B alignment of records; it
# walks the stream by the stride the HEADER declares, which is what makes the
# change a non-event here.
RECORD_FMT_V9 = "<I14fHBBBB2xffiIIIIIHHHHfBbBB"
RECORD_SIZE_V9 = 116

# v10 record layout (fw v39, WQ-005): v9's 116 B record with 56 bytes
# APPENDED (offsets 0-115 unchanged, `spare` at 115 still 0):
#   116-139  6x f32  ff_i_ff, ff_v_err_ref, ff_v_ref, ff_a_ref, ff_x_read,
#                    ff_ph_err
#   140      u32     ff_la_micros        (micros() stamp)
#   144      u32     enc_last_edge_us    (micros() stamp)
#   148      i32     enc_pos_at_last_edge
#   152      u32     enc_period_last_us
#   156-165  5x u16  ff_la_frame, ff_frame, loop_period_last_us,
#                    loop_period_max_us, drive_tick_last_us
#   166-171  6x u8   loop_seq, drive_tick_seq, switch_state,
#                    enc_last_pitches, ff_bits, spare10
RECORD_FMT_V10 = RECORD_FMT_V9 + "ffffffIIiIHHHHHBBBBBB"
RECORD_SIZE_V10 = 172

TRAILER_FMT = "<IIIBBI"
CLOSE_REASONS = {1: "complete", 2: "stop", 3: "X", 4: "Q", 5: "fault",
                  6: "io_error", 7: "disarm", 8: "test_entry",
                  # WQ-080 (fw v39 revision, D-150): the log reached its preallocation
                  # (LOG_CLOSE_PREALLOC_FULL); sampling stopped there, the trailer follows.
                  9: "prealloc_full"}

# WQ-068 (fw v39 revision): the RUN LOG. Two header profile_type bits (the
# record layout and format v10 are unchanged): 0x10 = a bench Run log ('L' in
# State 1, RLnnnn.BLG), 0x20 = a HIL Run log (the HIL control frame,
# HLnnnn.BLG), whose header bytes 28-31 (the reserved region, zero in every
# other file) carry the host's u32 run tag (LE; tools/hil_sd_log.py maps it to
# the HIL report folder and leg). A Run log samples through Idle, Run and
# Finish, so its records carry FFL-18 Run data (ff_bits bit0).
PROFILE_RUN = 0x10
PROFILE_HILRUN = 0x20


def profile_prefix(profile_type):
    """The file-name prefix the firmware gives this profile_type
    (teensy_controller.ino logNextFileName(): combined masks first)."""
    if (profile_type & 0x05) == 0x05:
        return "YP"
    if (profile_type & 0x03) == 0x03:
        return "WP"
    if profile_type & PROFILE_HILRUN:
        return "HL"
    if profile_type & PROFILE_RUN:
        return "RL"
    if profile_type & 0x08:
        return "ML"
    if profile_type & 0x01:
        return "PS"
    if profile_type & 0x02:
        return "TP"
    return "DC"

SUPPORTED_VERSIONS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)

# Per-version record format/size and CSV header/field list. v1 and v2 share
# a record layout; v3 appends the four new voltage channels after I_cmd.
# v4 changes only the HEADER (adds profileAmp/profileB); its record format
# is byte-identical to v3, so it reuses RECORD_FMT_V3/CSV_FIELDS_V3/
# CSV_HEADER_V3 below. v5 appends u_unsat, drive_x0 after the v3/v4 record
# fields (see RECORD_FMT_V5 above); its header is unchanged from v4.
CSV_FIELDS = ["share_sp", "share_act", "v_sp", "v_act", "I_fc", "I_batt",
              "gFC", "gBT", "V_bus", "I_cmd"]
CSV_HEADER = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,V_bus,"
              "I_cmd,fault_flags,ps_phase,dc_phase,trap_phase,flags")

CSV_FIELDS_V3 = ["share_sp", "share_act", "v_sp", "v_act", "I_fc", "I_batt",
                 "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt", "V_chg",
                 "V_rgn"]
CSV_HEADER_V3 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,fault_flags,ps_phase,"
                  "dc_phase,trap_phase,flags")

CSV_FIELDS_V5 = ["share_sp", "share_act", "v_sp", "v_act", "I_fc", "I_batt",
                 "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt", "V_chg",
                 "V_rgn", "u_unsat", "drive_x0"]
CSV_HEADER_V5 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "fault_flags,ps_phase,dc_phase,trap_phase,flags")

CSV_FIELDS_V6 = ["share_sp", "share_act", "v_sp", "v_act", "I_fc", "I_batt",
                 "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt", "V_chg",
                 "V_rgn", "u_unsat", "drive_x0", "encoder_pos",
                 "enc_period_ref_us", "enc_multi_pitch_count",
                 "enc_spurious_drop_count"]
CSV_HEADER_V6 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                  "enc_spurious_drop_count,fault_flags,ps_phase,dc_phase,"
                  "trap_phase,flags")

CSV_FIELDS_V7 = ["share_sp", "share_act", "v_sp", "v_act", "I_fc", "I_batt",
                 "gFC", "gBT", "V_bus", "I_cmd", "V_fc", "V_batt", "V_chg",
                 "V_rgn", "u_unsat", "drive_x0", "encoder_pos",
                 "enc_period_ref_us", "enc_multi_pitch_count",
                 "enc_spurious_drop_count", "enc_edge_count_a",
                 "enc_edge_count_b", "enc_phase_ewma", "enc_duty_a_ewma",
                 "enc_duty_b_ewma"]
CSV_HEADER_V7 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                  "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                  "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                  "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                  "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                  "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                  "share_gov_ceiling")

CSV_FIELDS_V8 = CSV_FIELDS_V7 + ["g_clamp_count", "k_d"]
CSV_HEADER_V8 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                 "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                 "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                 "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                 "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                 "g_clamp_count,k_d,"
                 "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                 "share_gov_ceiling")

CSV_FIELDS_V9 = CSV_FIELDS_V8 + ["selector_bits", "enc_dir_sign",
                                 "enc_dir_flips"]
CSV_HEADER_V9 = ("t_us,share_sp,share_act,v_sp,v_act,I_fc,I_batt,gFC,gBT,"
                 "V_bus,I_cmd,V_fc,V_batt,V_chg,V_rgn,u_unsat,drive_x0,"
                 "encoder_pos,enc_period_ref_us,enc_multi_pitch_count,"
                 "enc_spurious_drop_count,enc_edge_count_a,enc_edge_count_b,"
                 "enc_phase_ewma,enc_duty_a_ewma,enc_duty_b_ewma,"
                 "g_clamp_count,k_d,selector_bits,enc_dir_sign,enc_dir_flips,"
                 "fault_flags,ps_phase,dc_phase,trap_phase,flags,"
                 "share_gov_ceiling")

# v10 columns, appended AFTER share_gov_ceiling so no v9 column index moves.
# CSV_FIELDS_V10 names the record's own float channels (the same convention as
# CSV_FIELDS_V7..V9, which exclude the raw bytes and the derived helpers).
CSV_FIELDS_V10 = CSV_FIELDS_V9 + ["ff_i_ff", "ff_v_err_ref", "ff_v_ref",
                                  "ff_a_ref", "ff_x_read", "ff_ph_err"]
CSV_COLUMNS_V10_TAIL = [
    "ff_i_ff", "ff_v_err_ref", "ff_v_ref", "ff_a_ref", "ff_x_read",
    "ff_ph_err", "ff_la_micros", "enc_last_edge_us", "enc_pos_at_last_edge",
    "enc_period_last_us", "ff_la_frame", "ff_frame", "loop_period_last_us",
    "loop_period_max_us", "drive_tick_last_us", "loop_seq", "drive_tick_seq",
    "switch_state", "enc_last_pitches", "ff_bits", "ff_path_ffl18",
    "ff_enable", "ff_la_seen", "ff_la_lookahead_seen", "ff_build_ff",
    "ff_build_prototype", "drive_tick_inherited"]
CSV_HEADER_V10 = CSV_HEADER_V9 + "," + ",".join(CSV_COLUMNS_V10_TAIL)

# v10 ff_bits, named so the decoder and the firmware share one vocabulary.
FF_BITS_PATH_FFL18 = 0x01          # driveFfPathLast: the FF path is in use
                                   # (FFL-18 when FF_BITS_BUILD_PROTOTYPE is 0)
FF_BITS_ENABLE = 0x02              # driveFfEnable
FF_BITS_LA_SEEN = 0x04             # driveFfLa_seen
FF_BITS_LA_LOOKAHEAD_SEEN = 0x08   # driveFfLa_laSeen
FF_BITS_BUILD_FF = 0x10            # build USE_DRIVE_FEEDFORWARD
FF_BITS_BUILD_PROTOTYPE = 0x20     # build DRIVE_FF_PROTOTYPE
FF_BITS_NAMED = ((FF_BITS_PATH_FFL18, "ff_path_ffl18"),
                 (FF_BITS_ENABLE, "ff_enable"),
                 (FF_BITS_LA_SEEN, "ff_la_seen"),
                 (FF_BITS_LA_LOOKAHEAD_SEEN, "ff_la_lookahead_seen"),
                 (FF_BITS_BUILD_FF, "ff_build_ff"),
                 (FF_BITS_BUILD_PROTOTYPE, "ff_build_prototype"))

# fw v28 rev 5 selector_bits, named here rather than inlined so the decoder and
# the firmware share one vocabulary. The `spare` byte is deliberately NOT a CSV
# column: it is reserved and always 0, and a column for it would invite a reader
# to treat it as data.
SELECTOR_ARMED = 0x01
SELECTOR_FC = 0x02
SELECTOR_RE_ARMED = 0x04
SELECTOR_ENC_DIR_STORE_PENDING = 0x08
# fw v28 rev 6: bit 4 comes out of the reserved range, so the record size, every
# field offset and the format version are UNCHANGED. Without it a decoded run
# cannot separate "no rail was commanded in this window" from "a rail was
# commanded and was REFUSED", which is the only observable the F1 charge-window
# disarm and the raw-current escape produce.
SELECTOR_RE_ARM_INHIBIT = 0x10

# fw v26 share-governor current-ceiling bit in the record's `flags` byte.
# Named here rather than inlined so the decoder and its tests share one
# vocabulary, the way the firmware and the IO CSV do.
FLAGS_SHARE_CEILING = 0x80

RECORD_INFO = {
    1: {"fmt": RECORD_FMT, "size": RECORD_SIZE, "csv_fields": CSV_FIELDS,
        "csv_header": CSV_HEADER},
    2: {"fmt": RECORD_FMT, "size": RECORD_SIZE, "csv_fields": CSV_FIELDS,
        "csv_header": CSV_HEADER},
    3: {"fmt": RECORD_FMT_V3, "size": RECORD_SIZE_V3,
        "csv_fields": CSV_FIELDS_V3, "csv_header": CSV_HEADER_V3},
    4: {"fmt": RECORD_FMT_V3, "size": RECORD_SIZE_V3,
        "csv_fields": CSV_FIELDS_V3, "csv_header": CSV_HEADER_V3},
    5: {"fmt": RECORD_FMT_V5, "size": RECORD_SIZE_V5,
        "csv_fields": CSV_FIELDS_V5, "csv_header": CSV_HEADER_V5},
    6: {"fmt": RECORD_FMT_V6, "size": RECORD_SIZE_V6,
        "csv_fields": CSV_FIELDS_V6, "csv_header": CSV_HEADER_V6},
    7: {"fmt": RECORD_FMT_V7, "size": RECORD_SIZE_V7,
        "csv_fields": CSV_FIELDS_V7, "csv_header": CSV_HEADER_V7},
    8: {"fmt": RECORD_FMT_V8, "size": RECORD_SIZE_V8,
        "csv_fields": CSV_FIELDS_V8, "csv_header": CSV_HEADER_V8},
    9: {"fmt": RECORD_FMT_V9, "size": RECORD_SIZE_V9,
        "csv_fields": CSV_FIELDS_V9, "csv_header": CSV_HEADER_V9},
    10: {"fmt": RECORD_FMT_V10, "size": RECORD_SIZE_V10,
         "csv_fields": CSV_FIELDS_V10, "csv_header": CSV_HEADER_V10},
}

# WQ-008 (fw v39): the FF-off reference build of the FFL-18 feedforward
# (-DUSE_DRIVE_FEEDFORWARD=0) stamps FW_VERSION_LOGGED = FW_VERSION +
# FW_VARIANT_FF_OFF (1039 for fw v39) at header offset 18, so its logs are
# never read as the shipped build.  The firmware constant is mirrored here.
FW_VARIANT_FF_OFF = 1000
FW_VARIANT_FF_OFF_NAME = "USE_DRIVE_FEEDFORWARD 0"


def fw_version_parts(fw_version):
    """(base_version, variant) of a header fw_version.

    base_version is the firmware FW_VERSION (fw_version % 1000 for a variant
    build); variant is None for the shipped build and
    FW_VARIANT_FF_OFF_NAME for the FF-off reference build (fw_version >=
    FW_VARIANT_FF_OFF).  A pre-versioning (v1) log gives (None, None)."""
    if fw_version is None:
        return None, None
    if fw_version >= FW_VARIANT_FF_OFF:
        return fw_version % FW_VARIANT_FF_OFF, FW_VARIANT_FF_OFF_NAME
    return fw_version, None


# 30 s: longer than any profile's worst card-stall gap (ring = 1024 rec ~=
# 1.0 s; longest profile is the 40 s Y), and 0.70% of the 2**32 wrap, so
# random garbage is rejected.
MAX_GAP_US = 30_000_000


@dataclass
class DecodeResult:
    """Result of decode_blg(). csv_rows have no trailing newline.

    header: {version, record_size, profile_type, start_millis,
             start_micros, k_droop_ohm, fw_version, profile_amp, profile_b,
             hil_build}
             -- profile_amp/profile_b are float or None; None for v1-v3
             files and for a v4 file whose corresponding param-valid flag
             bit (header byte 7, bit0=amp/bit1=b) is clear. hil_build is a
             bool: True if flags bit6 (0x40, fw v21) was set on ANY record
             in the file (a per-record bit, not a header field -- computed
             by scanning every record).
    trailer: None, or {records_written, dropped, close_reason (int),
              close_reason_str, error_code, abandoned}
    warnings: human-readable warning lines, WITHOUT the
              "[decode_benchlog] " prefix.
    report_lines: every "[decode_benchlog] ..." line, in the exact order
                  the CLI prints them to stderr.
    fw_base_version / fw_variant: fw_version_parts(header["fw_version"])
                  (WQ-008): the firmware FW_VERSION and the build variant
                  (None, or "USE_DRIVE_FEEDFORWARD 0" for a 1039-style
                  FF-off log).  Kept outside `header` so the header dict
                  is unchanged.
    csv_header: the CSV header line matching this file's version (v1/v2 ==
                module-level CSV_HEADER, v3/v4 == CSV_HEADER_V3) -- always
                use this rather than the module-level CSV_HEADER constant,
                since the constant only describes v1/v2.
    """
    header: dict
    csv_rows: list = field(default_factory=list)
    records_read: int = 0
    trailer: dict = None
    warnings: list = field(default_factory=list)
    report_lines: list = field(default_factory=list)
    csv_header: str = CSV_HEADER
    fw_base_version: int = None
    fw_variant: str = None
    # WQ-068: the file-name prefix the header's profile_type gives
    # (profile_prefix()), and the HIL run tag of an HL file (header bytes
    # 28-31; None for every other type). Outside `header` so the header dict
    # is unchanged.
    prefix: str = None
    run_tag: int = None


def decode_blg(data):
    """Parse an in-memory .BLG buffer (bytes) and return a DecodeResult.

    Raises ValueError (with the same message text the CLI prints, minus
    the "error: " prefix) on a short file, bad magic, bad version, or
    unexpected record_size.
    """
    if len(data) < HEADER_SIZE:
        raise ValueError("file shorter than the 32-byte header")

    magic, version, record_size, profile_type, hdr7, start_millis, \
        start_micros, k_droop_x1000 = struct.unpack_from(HEADER_FMT, data, 0)
    if magic != MAGIC:
        raise ValueError(f"bad magic {magic!r}, expected {MAGIC!r}")
    if version not in SUPPORTED_VERSIONS:
        expected = " or ".join(str(v) for v in SUPPORTED_VERSIONS)
        raise ValueError(f"unsupported version {version}, expected {expected}")

    record_info = RECORD_INFO[version]
    expected_record_size = record_info["size"]
    if record_size != expected_record_size:
        raise ValueError(
            f"unexpected record_size {record_size} for version {version}, "
            f"expected {expected_record_size}")
    record_fmt = record_info["fmt"]

    # v2/v3/v4 add a u16 fw_version at offset 18 (in v1 those bytes are zero
    # pad); None marks a pre-versioning (v1) log.
    fw_version = struct.unpack_from("<H", data, 18)[0] if version >= 2 else None

    # v4 repurposes header byte 7 (pad in v1-v3) as a param-valid flags byte
    # and adds two LE f32 fields at offsets 20/24: profileAmp (bit0) and
    # profileB (bit1). A value is trusted only when its bit is set --
    # otherwise it's reported as None regardless of what's in the bytes
    # (invalid/0.0 per the firmware contract, but garbage is possible too).
    profile_amp = None
    profile_b = None
    if version >= 4:
        param_flags = hdr7
        raw_amp, raw_b = struct.unpack_from("<ff", data, 20)
        if param_flags & 0x01:
            profile_amp = raw_amp
        if param_flags & 0x02:
            profile_b = raw_b

    header = {
        "version": version,
        "record_size": record_size,
        "profile_type": profile_type,
        "start_millis": start_millis,
        "start_micros": start_micros,
        "k_droop_ohm": k_droop_x1000 / 1000.0,
        "fw_version": fw_version,
        "profile_amp": profile_amp,
        "profile_b": profile_b,
    }
    # hil_build is finalized after the record loop below (it depends on
    # scanning every record's flags byte for bit6) and inserted into this
    # same header dict just before it is returned.

    csv_rows = []
    off = HEADER_SIZE
    records_read = 0
    trailer = None
    prev_t_us = None
    garbage_at = None
    max_interval_us = 0
    missed_periods = 0
    hil_build = False  # flags bit6 (0x40, fw v21) seen on ANY record
    # v10 inherited-drive-tick rule (docs/loop_period_tracking.md section 3):
    # the previous record's drive_tick_seq and the drive-law executions
    # counted since record 1 (the sum of the u8 steps modulo 256, saturated
    # at 2 -- only "0, 1 or at least 2" matters).
    prev_drive_tick_seq = None
    drive_ticks_since_first = 0
    while off + record_size <= len(data):
        chunk = data[off:off + record_size]
        off += record_size
        t_us = struct.unpack_from("<I", chunk, 0)[0]
        if t_us == 0xFFFFFFFF:
            sentinel, records_written, dropped, close_reason, error_code, \
                abandoned = struct.unpack_from(TRAILER_FMT, chunk, 0)
            if close_reason in CLOSE_REASONS:
                trailer = (records_written, dropped, close_reason,
                           error_code, abandoned)
                break
            # Else: t_us == 0xFFFFFFFF but the reason byte isn't a known
            # close reason, so this isn't a real trailer -- a legitimate
            # sample can land on the sentinel value (p ~= 9.3e-6/run).
            # Fall through and treat it as an ordinary data record; the
            # step check below will reject it as garbage if it's actually
            # stale post-brownout card content.

        # Wrap-safe bounded modular step. t_us is micros() at sample, which
        # wraps every ~71.58 min; a run is far shorter than that but can
        # still straddle a wrap, so a raw non-increase is not itself
        # evidence of truncation. Compute the forward modular distance and
        # stop only when it's zero (duplicate/stall) or implausibly large
        # (stale pre-allocated card content following a brownout, or
        # random garbage) -- see MAX_GAP_US above.
        if prev_t_us is not None:
            delta = (t_us - prev_t_us) & 0xFFFFFFFF
            if delta == 0 or delta > MAX_GAP_US:
                garbage_at = records_read
                break
            if delta > max_interval_us:
                max_interval_us = delta
            missed_periods += max(round(delta / 1000) - 1, 0)
        prev_t_us = t_us

        fields = struct.unpack_from(record_fmt, chunk, 0)
        v10_tail = None
        if version == 10:
            # The v10 record is the v9 record plus a tail; split the tail
            # off so the v9 unpack below serves both versions unchanged.
            v10_tail = fields[37:]
            fields = fields[:37]
        g_clamp_count = None
        k_d = None
        selector_bits = None
        enc_dir_sign = None
        enc_dir_flips = None
        if version in (9, 10):
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags, u_unsat, drive_x0, encoder_pos,
             enc_period_ref_us, enc_multi_pitch_count,
             enc_spurious_drop_count, enc_edge_count_a,
             enc_edge_count_b, enc_phase_ewma, enc_duty_a_ewma,
             enc_duty_b_ewma, g_clamp_count, k_d, selector_bits,
             enc_dir_sign, enc_dir_flips, _spare) = fields
        elif version == 8:
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags, u_unsat, drive_x0, encoder_pos,
             enc_period_ref_us, enc_multi_pitch_count,
             enc_spurious_drop_count, enc_edge_count_a,
             enc_edge_count_b, enc_phase_ewma, enc_duty_a_ewma,
             enc_duty_b_ewma, g_clamp_count, k_d) = fields
        elif version == 7:
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags, u_unsat, drive_x0, encoder_pos,
             enc_period_ref_us, enc_multi_pitch_count,
             enc_spurious_drop_count, enc_edge_count_a,
             enc_edge_count_b, enc_phase_ewma, enc_duty_a_ewma,
             enc_duty_b_ewma) = fields
        elif version == 6:
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags, u_unsat, drive_x0, encoder_pos,
             enc_period_ref_us, enc_multi_pitch_count,
             enc_spurious_drop_count) = fields
        elif version == 5:
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags, u_unsat, drive_x0) = fields
        elif version in (3, 4):
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, v_fc, v_batt, v_chg, v_rgn, fault_flags, ps_phase,
             dc_phase, trap_phase, flags) = fields
        else:
            (_t, share_sp, share_act, v_sp, v_act, i_fc, i_batt, gfc, gbt,
             v_bus, i_cmd, fault_flags, ps_phase, dc_phase, trap_phase,
             flags) = fields
        if flags & 0x40:
            hil_build = True
        velocity_valid = bool(flags & 0x02)
        v_sp_cell = ("%.9g" % v_sp) if velocity_valid else ""
        v_act_cell = ("%.9g" % v_act) if velocity_valid else ""
        ps_cell = "" if ps_phase == 0xFF else ps_phase
        dc_cell = "" if dc_phase == 0xFF else dc_phase
        tp_cell = "" if trap_phase == 0xFF else trap_phase
        row = [t_us, "%.9g" % share_sp, "%.9g" % share_act, v_sp_cell,
               v_act_cell, "%.9g" % i_fc, "%.9g" % i_batt, "%.9g" % gfc,
               "%.9g" % gbt, "%.9g" % v_bus, "%.9g" % i_cmd]
        if version in (3, 4, 5, 6, 7, 8, 9, 10):
            row += ["%.9g" % v_fc, "%.9g" % v_batt, "%.9g" % v_chg,
                    "%.9g" % v_rgn]
        if version in (5, 6, 7, 8, 9, 10):
            row += ["%.9g" % u_unsat, "%.9g" % drive_x0]
        if version in (6, 7, 8, 9, 10):
            row += [encoder_pos, enc_period_ref_us, enc_multi_pitch_count,
                    enc_spurious_drop_count]
        if version in (7, 8, 9, 10):
            # The three EWMA levels are 1/256 fixed point on the wire; the
            # CSV carries the direct fractions (raw/256.0) -- see docstring.
            row += [enc_edge_count_a, enc_edge_count_b,
                    "%.9g" % (enc_phase_ewma / 256.0),
                    "%.9g" % (enc_duty_a_ewma / 256.0),
                    "%.9g" % (enc_duty_b_ewma / 256.0)]
        if version in (8, 9, 10):
            # g_clamp_count is a plain saturating count (int style, like
            # fault_flags); k_d is a float channel and takes the same
            # "%.9g" form as every other float column.
            row += [g_clamp_count, "%.9g" % k_d]
        if version in (9, 10):
            # All three are plain integers. enc_dir_sign is SIGNED and is
            # unpacked as such, so a flipped sense reads -1 here and not 255;
            # the `spare` byte is reserved and is deliberately not a column.
            row += [selector_bits, enc_dir_sign, enc_dir_flips]
        row += [fault_flags, ps_cell, dc_cell, tp_cell, flags]
        if version in (7, 8, 9, 10):
            # DERIVED, not a record field, so it is appended after the raw
            # `flags` byte rather than inserted with the record fields
            # before fault_flags -- every established v7 index is unchanged.
            # 0/1 integer, matching the plain-int style of fault_flags and
            # the encoder counters (the "%.9g" form is for float channels).
            row.append(1 if flags & FLAGS_SHARE_CEILING else 0)
        if version == 10:
            # Appended AFTER share_gov_ceiling, so every v9 column index is
            # unchanged. Floats take "%.9g"; integers are plain.
            (ff_i_ff, ff_v_err_ref, ff_v_ref, ff_a_ref, ff_x_read, ff_ph_err,
             ff_la_micros, enc_last_edge_us, enc_pos_at_last_edge,
             enc_period_last_us, ff_la_frame, ff_frame, loop_period_last_us,
             loop_period_max_us, drive_tick_last_us, loop_seq,
             drive_tick_seq, switch_state, enc_last_pitches, ff_bits,
             _spare10) = v10_tail
            if prev_drive_tick_seq is not None and drive_ticks_since_first < 2:
                drive_ticks_since_first = min(
                    2, drive_ticks_since_first
                    + ((drive_tick_seq - prev_drive_tick_seq) & 0xFF))
            prev_drive_tick_seq = drive_tick_seq
            drive_tick_inherited = (1 if (drive_ticks_since_first < 2
                                          or drive_tick_last_us == 0)
                                    else 0)
            row += ["%.9g" % ff_i_ff, "%.9g" % ff_v_err_ref,
                    "%.9g" % ff_v_ref, "%.9g" % ff_a_ref,
                    "%.9g" % ff_x_read, "%.9g" % ff_ph_err,
                    ff_la_micros, enc_last_edge_us, enc_pos_at_last_edge,
                    enc_period_last_us, ff_la_frame, ff_frame,
                    loop_period_last_us, loop_period_max_us,
                    drive_tick_last_us, loop_seq, drive_tick_seq,
                    switch_state, enc_last_pitches, ff_bits]
            row += [1 if ff_bits & mask else 0 for mask, _n in FF_BITS_NAMED]
            row.append(drive_tick_inherited)
        csv_rows.append(",".join(str(c) for c in row))
        records_read += 1

    header["hil_build"] = hil_build

    report_lines = []
    warnings = []

    if hil_build:
        w = ("WARNING: HIL_SIM build (flags bit6 set on at least one "
             "record) -- this log's rail values came from "
             "tools/hil_plant_sim.py's simulated plant, not the real "
             "board; do not analyze it as a real bench run (see "
             "docs/HIL_MODE.md)")
        warnings.append(w)
        report_lines.append(f"[decode_benchlog] {w}")

    fw_str = "pre-versioning" if fw_version is None else str(fw_version)
    fw_base, fw_variant = fw_version_parts(fw_version)
    if fw_variant is not None:
        # WQ-008: name the FF-off reference build; "fw_version=<n>" stays the
        # first token, so a reader that parses fw_version=(\d+) is unaffected.
        fw_str += f" (v{fw_base}, {fw_variant} variant)"
    banner = (
        f"[decode_benchlog] version={version} fw_version={fw_str} "
        f"profile_type={profile_type} "
        f"start_millis={start_millis} start_micros={start_micros} "
        f"K_DROOP={k_droop_x1000 / 1000.0:.3f} ohm")
    # v4 profile params are appended only when their valid bit is set, so
    # v1-v3 banners (and a v4 file with neither bit set) are unaffected --
    # this keeps the v1/v2/v3 report output byte-identical to pre-v4.
    if version >= 4:
        extra = []
        if profile_amp is not None:
            extra.append(f"profile_amp={profile_amp:.3f}")
        if profile_b is not None:
            extra.append(f"profile_b={profile_b:.3f}")
        if extra:
            banner += " " + " ".join(extra)
    # WQ-068: a Run log names itself (prefix, and the HIL run tag), appended
    # only for those types so every other banner is byte-identical.
    prefix = profile_prefix(profile_type)
    run_tag = (struct.unpack_from("<I", data, 28)[0]
               if (profile_type & PROFILE_HILRUN) else None)
    if profile_type & (PROFILE_RUN | PROFILE_HILRUN):
        banner += f" run_log={prefix}"
        if run_tag is not None:
            banner += f" run_tag=0x{run_tag:08X}"
    report_lines.append(banner)
    report_lines.append(f"[decode_benchlog] records read: {records_read}")

    trailer_dict = None
    if trailer is None:
        w = ("WARNING: no trailer found -- file is truncated (e.g. power "
             "loss mid-run)")
        warnings.append(w)
        report_lines.append(f"[decode_benchlog] {w}")
        if garbage_at is not None:
            w = (f"WARNING: stopped at record {garbage_at} -- modular "
                 f"t_us step was zero or exceeded MAX_GAP_US={MAX_GAP_US}, "
                 f"so everything past it is stale pre-allocated card "
                 f"content (or garbage), not data")
            warnings.append(w)
            report_lines.append(f"[decode_benchlog] {w}")
    else:
        records_written, dropped, close_reason, error_code, abandoned = trailer
        reason_str = CLOSE_REASONS.get(close_reason, f"unknown({close_reason})")
        trailer_dict = {
            "records_written": records_written,
            "dropped": dropped,
            "close_reason": close_reason,
            "close_reason_str": reason_str,
            "error_code": error_code,
            "abandoned": abandoned,
        }
        report_lines.append(
            f"[decode_benchlog] trailer: records_written={records_written} "
            f"dropped_count={dropped} abandoned={abandoned} "
            f"close_reason={reason_str} error_code={error_code}")
        if records_written != records_read:
            w = (f"WARNING: trailer records_written ({records_written}) "
                 f"!= records actually read ({records_read})")
            warnings.append(w)
            report_lines.append(f"[decode_benchlog] {w}")

    report_lines.append(f"[decode_benchlog] max_interval_us={max_interval_us} "
                         f"missed_periods={missed_periods}")

    return DecodeResult(header=header, csv_rows=csv_rows,
                         records_read=records_read, trailer=trailer_dict,
                         warnings=warnings, report_lines=report_lines,
                         csv_header=record_info["csv_header"],
                         fw_base_version=fw_base, fw_variant=fw_variant,
                         prefix=prefix, run_tag=run_tag)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help=".BLG file to decode")
    ap.add_argument("-o", "--output", help="CSV output path (default: stdout)")
    args = ap.parse_args()

    try:
        with open(args.file, "rb") as f:
            data = f.read()
        result = decode_blg(data)
    except OSError as e:
        sys.exit(f"error: {e}")
    except ValueError as e:
        sys.exit(f"error: {e}")

    out = open(args.output, "w", newline="") if args.output else sys.stdout
    out.write(result.csv_header + "\n")
    for row in result.csv_rows:
        out.write(row + "\n")
    if args.output:
        out.close()

    for line in result.report_lines:
        print(line, file=sys.stderr)


if __name__ == "__main__":
    main()
