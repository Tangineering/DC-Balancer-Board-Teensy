// test_wq073.h -- WQ-073 Look-Ahead Fallback Unlatch (D-146 Look-Ahead Fallback Latch, D-149).
//
// Three consecutive frame-starting 22-byte Pi packets with no valid 33-byte packet between them
// clear the look-ahead latch driveFfLa_laSeen; a running FFL-18 loop is not reset by the clear but
// holds driveFf_aRef at 0 (driveFfLaFallbackHold) until its next reset / zero-cutoff tick, where
// the fw v38 feedback law is adopted.
//
// Included by test_main.cpp (single translation unit) AFTER test_wq078.h and BEFORE main(). Every
// test runs in every build (production, bench, HIL); the HIL build adds an observation-frame
// ff_bits check in test 5. reset_test_state() obligations of the new globals: piLaFallbackRun = 0,
// driveFfLaFallbackHold = false (both added there).
//
// Packets go through the real receive path (Udp mock + receiveCommands()), built with the
// independent WQ-052 fixtures build_la_cmd_packet() / build_plain_cmd_packet(). The measured
// speed is an open-loop function of time (the ramp lagged by 8 ms), identical in every run, so
// two runs that differ only in the command stream can be compared tick for tick.

#pragma once

#include <vector>

static constexpr float W73_V0    = 1.0f;     // ramp start [m/s]
static constexpr float W73_DVF   = 0.012f;   // per 20 ms frame = 0.6 m/s^2 (below DRIVE_FF_A_MAX)
static constexpr int   W73_TPF   = 10;       // drive ticks per 20 ms frame

static float w73_ramp(int f) { return W73_V0 + W73_DVF * (float)f; }

static void w73_send33(int f, float v, float n1, float n2, uint8_t mode = 0, uint8_t n = 2) {
    uint8_t pkt[33];
    build_la_cmd_packet(pkt, v, 0.5f, 0.0f, mode, n, (uint16_t)f, n1, n2);
    Udp.queue_packet(pkt, 33);
    receiveCommands();
}
static void w73_send33_ramp(int f, uint8_t mode = 0) {
    w73_send33(f, w73_ramp(f), w73_ramp(f + 1), w73_ramp(f + 2), mode);
}
static void w73_send22(float v, uint8_t mode = 0) {
    uint8_t pkt[22];
    build_plain_cmd_packet(pkt, v, mode);
    Udp.queue_packet(pkt, 22);
    receiveCommands();
}

// One drive tick of motorControl(); returns the command it issued (0 A inside the zero cutoff).
static float w73_tick(float vAct) {
    g_mock_micros += DRIVE_CTRL_TS_US;
    driveTickSeq++;
    v_actual = vAct;
    motorControl();
    return driveZeroCutActive ? 0.0f : driveCtrl_heldOut;
}

static void w73_fixture() {
    reset_test_state();
    networkUp     = true;
    driveFfEnable = true;
    mainState     = 1;
    g_mock_micros = 1000000;
    g_mock_millis = 1000;
}

// Idle -> Run through the real doState1() transition (it resets the drive loop, adopts the
// selected path and zeroes v_setpoint); v_setpoint is then restored to the frame value.
static void w73_enter_run(float v) {
    changeToRun = true;
    doState1();
    v_setpoint = v;
}

// The ramp scenario shared by tests 1 and the fw v38 reference. Frames 0..99 ramp; frames from
// firstPlain on are 22-byte packets (firstPlain 0 = a 22-byte-only stream); frames 100..104 send
// 0 m/s (the zero cutoff); frames 105..129 ramp again on 22-byte packets.
struct W73Trace {
    std::vector<float> cmd, aref;
    std::vector<bool>  path, hold, seeded, laSeen;
    std::vector<int>   frame;
};

static void w73_record(W73Trace& tr, float c, int f) {
    tr.cmd.push_back(c);
    tr.aref.push_back(driveFf_aRef);
    tr.path.push_back(driveFfPathLast);
    tr.hold.push_back(driveFfLaFallbackHold);
    tr.seeded.push_back(driveFf_seeded);
    tr.laSeen.push_back(driveFfLa_laSeen);
    tr.frame.push_back(f);
}

static float w73_vact(int f, int k) {   // the ramp lagged by 8 ms (4 ticks), open loop
    const float t = (float)(f * W73_TPF + k - 4) * (DRIVE_CTRL_TS_US * 1e-6f);
    return W73_V0 + (W73_DVF / 0.020f) * t;
}

// The ramp runs close the loop around the feedforward model itself (M dv/dt = K_F i - F_C sgn(v)
// - B v, one explicit Euler step per drive tick; the measured speed is the plant speed), so the
// fall-back run and the fw v38 reference both have to produce the acceleration current.
static float w73_plant_step(float v, float i) {
    const float sgn = (v > 0.0f) ? 1.0f : (v < 0.0f ? -1.0f : 0.0f);
    const float acc = (DRIVE_FF_K_F * i - DRIVE_FF_F_C * sgn - DRIVE_FF_B_EFF * v) / DRIVE_FF_M_EFF;
    return v + acc * (DRIVE_CTRL_TS_US * 1e-6f);
}

static W73Trace w73_run_ramp(int firstPlain, bool resetAtClear = false) {
    W73Trace tr;
    w73_fixture();
    float vp = w73_ramp(0);   // the plant speed starts on the ramp
    if (firstPlain > 0) w73_send33_ramp(0); else w73_send22(w73_ramp(0));
    w73_enter_run(w73_ramp(0));
    for (int f = 0; f < 130; f++) {
        if (f > 0) {
            if (f < 100) {
                if (f < firstPlain) w73_send33_ramp(f); else w73_send22(w73_ramp(f));
                // Counterfactual reference: the fw v38 law takes over at once at the clear.
                if (resetAtClear && f == firstPlain + 2) resetDriveControlState();
            } else if (f < 105) {
                w73_send22(0.0f);
            } else {
                w73_send22(w73_ramp(f - 105));
            }
        }
        if (f == 100) vp = 0.0f;   // the cutoff brings the plant to rest: both runs restart equal
        for (int k = 0; k < W73_TPF; k++) {
            const float c = w73_tick(vp);
            w73_record(tr, c, f);
            vp = w73_plant_step(vp, c);
        }
    }
    return tr;
}

// (1) A 33-byte ramp, then three frame-starting 22-byte packets: the latch clears, a_ref is 0 on
// every following tick, the running loop is not reset, no command step exceeds the fw v38 law's
// own on the same frames, and after the next zero cutoff the command IS the fw v38 law.
static void test_wq073_fallback_clears_latch_and_holds_aref() {
    test_group("WQ-073: three 22-byte frames after a 33-byte ramp clear the latch; a_ref held at 0 until the cutoff");

    // Packet-level checks first (same stream, no ticks).
    w73_fixture();
    for (int f = 0; f < 5; f++) w73_send33_ramp(f);
    check(driveFfLa_laSeen && piLaFallbackRun == 0, "WQ-073 (setup): the 33-byte stream sets the latch, count 0");
    w73_send22(w73_ramp(5));
    check(driveFfLa_laSeen && piLaFallbackRun == 1, "WQ-073: one 22-byte packet: latch kept, count 1");
    w73_send22(w73_ramp(6));
    check(driveFfLa_laSeen && piLaFallbackRun == 2, "WQ-073: two 22-byte packets: latch kept, count 2");
    w73_send22(w73_ramp(7));
    check(!driveFfLa_laSeen, "WQ-073: the third 22-byte packet clears driveFfLa_laSeen");   // Catches: no fall-back clear (pre-WQ-073)
    check(driveFfLa_seen, "WQ-073: driveFfLa_seen stays true (the link is live; not clearPiLookAheadLink())");
    check(piLaFallbackRun == 0 && driveFfLaFallbackHold, "WQ-073: the clear zeroes the count and sets the a_ref hold");
    check(!driveFfPathSelected(), "WQ-073: FFL-18 is no longer selected after the clear");
    w73_send22(w73_ramp(8));
    check(piLaFallbackRun == 0, "WQ-073: with the latch clear, further 22-byte packets are not counted");

    // The ramp runs.
    const W73Trace a = w73_run_ramp(50);   // 33-byte frames 0..49, 22-byte from frame 50
    const W73Trace b = w73_run_ramp(0);    // reference: the 22-byte-only stream (fw v38 law throughout)
    const W73Trace c = w73_run_ramp(50, true);   // reference: the fw v38 law from the clear on (immediate reset)

    const size_t n = a.cmd.size();
    check(n == b.cmd.size() && n == 1300, "WQ-073 (setup): both runs have 1300 drive ticks");
    size_t iClear = 0, iCut = 0, iExit = 0;
    for (size_t i = 0; i < n; i++) if (a.frame[i] == 52) { iClear = i; break; }
    for (size_t i = 0; i < n; i++) if (a.frame[i] == 100) { iCut = i; break; }
    for (size_t i = 0; i < n; i++) if (a.frame[i] == 105) { iExit = i; break; }

    bool ffBefore = true;
    for (size_t i = W73_TPF; i < iClear - 2 * W73_TPF; i++) if (!a.path[i] || a.hold[i]) ffBefore = false;
    check(ffBefore, "WQ-073 (setup): FFL-18 in use without the hold on the 33-byte frames");
    bool refFb = true;
    for (size_t i = 0; i < n; i++) if (b.path[i] || b.hold[i]) refFb = false;
    check(refFb, "WQ-073: a 22-byte-only stream never selects FFL-18 nor sets the hold (unchanged path)");

    // Non-vacuous: the two hold-rule frames 50 and 51 do produce the FINDING A a_ref pulses.
    float pulse = 0.0f;
    for (size_t i = iClear - 2 * W73_TPF; i < iClear; i++) pulse = fmaxf(pulse, fabsf(a.aref[i]));
    printf("    hold-rule frames 50-51: max |a_ref| = %.3f m/s^2\n", pulse);
    check(pulse > 1.0f, "WQ-073 (mechanism): frames 50-51 still take the hold rule (|a_ref| pulse > 1 m/s^2)");

    bool latchClr = !a.laSeen[iClear] && a.hold[iClear];
    check(latchClr, "WQ-073: the latch is clear and the hold set from the first tick of frame 52");
    bool arefZero = true, deferred = true;
    for (size_t i = iClear; i < iCut; i++) {
        if (a.aref[i] != 0.0f) arefZero = false;
        if (!a.path[i] || !a.seeded[i] || !a.hold[i]) deferred = false;
    }
    check(arefZero, "WQ-073: driveFf_aRef is exactly 0 on every tick from the clear to the cutoff");   // Catches: no a_ref hold
    check(deferred, "WQ-073: the running FFL-18 loop is not reset by the clear (path, seed and hold kept)");   // Catches: immediate reset at the clear

    // Command steps over the held window (the clear to the cutoff). With a_ref held, the loop's
    // Hanus dynamics take over the acceleration current the inertial feedforward supplied, and
    // recover from the two hold-rule frames 50-51, as a smooth transient. The fw v38 reference
    // for "the law's own response" is run c: the same stream and plant, with the fw v38 law
    // taking over at the clear (an immediate reset, the rule this item replaces for a running
    // loop). The steady fw v38 run b on the same frames and the hold-rule steps are printed for
    // scale.
    float maxStepA = 0.0f, maxStepC = 0.0f, maxStepBSteady = 0.0f;
    for (size_t i = iClear; i < iCut; i++) {
        maxStepA       = fmaxf(maxStepA, fabsf(a.cmd[i] - a.cmd[i - 1]));
        maxStepC       = fmaxf(maxStepC, fabsf(c.cmd[i] - c.cmd[i - 1]));
        maxStepBSteady = fmaxf(maxStepBSteady, fabsf(b.cmd[i] - b.cmd[i - 1]));
    }
    float maxStepHoldRule = 0.0f;
    for (size_t i = iClear - 2 * W73_TPF; i < iClear; i++)
        maxStepHoldRule = fmaxf(maxStepHoldRule, fabsf(a.cmd[i] - a.cmd[i - 1]));
    printf("    max per-tick |d i_cmd| from the clear to the cutoff: held FFL-18 %.3f A; fw v38 law "
           "from the clear %.3f A; fw v38 law steady on the same frames %.3f A; FFL-18 hold-rule "
           "frames 50-51 %.3f A\n", maxStepA, maxStepC, maxStepBSteady, maxStepHoldRule);
    check(!c.path[iClear] && !c.hold[iClear],
          "WQ-073 (setup): the reference run c is on the fw v38 law from the clear");
    check(maxStepHoldRule > 5.0f,
          "WQ-073 (mechanism): the hold-rule frames step the command by more than 5 A per tick");
    check(maxStepA <= maxStepC,
          "WQ-073: no command step in the held window above the fw v38 law's own response from the clear");
    check(maxStepA < 0.05f * maxStepHoldRule,
          "WQ-073: the held window's largest step is under 5 % of the hold-rule step it replaces");

    bool cutAdopts = true;
    for (size_t i = iCut; i < n; i++) if (a.path[i] || a.hold[i]) cutAdopts = false;
    check(cutAdopts, "WQ-073: from the zero cutoff on, the fw v38 law is in use and the hold is over");
    bool same = true;
    for (size_t i = iExit; i < n; i++) if (a.cmd[i] != b.cmd[i]) same = false;
    check(same, "WQ-073: after the cutoff the command is bit-identical to the fw v38 law run on the same frames");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

// (2) The D-551 mixed stream: 33-byte frames at 50 Hz, a 22-byte packet at 20 Hz between them.
static void test_wq073_d551_mixed_stream_keeps_latch() {
    test_group("WQ-073: the D-551 mixed stream (20 Hz 22-byte packets between 50 Hz 33-byte frames) keeps the latch");
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    int f = 0, sent22 = 0, maxRun = 0;
    bool latched = true, noHold = true, ffl = true;
    for (int k = 1; k < 1000; k++) {
        if (k % 10 == 0) { f++; w73_send33_ramp(f); }
        if (k % 25 == 0) { w73_send22(w73_ramp(f)); sent22++; }
        if (piLaFallbackRun > maxRun) maxRun = piLaFallbackRun;
        w73_tick(w73_vact(0, k));
        if (!driveFfLa_laSeen) latched = false;
        if (driveFfLaFallbackHold) noHold = false;
        if (k > 1 && !driveFfPathLast) ffl = false;
    }
    printf("    22-byte packets %d, max fall-back count %d\n", sent22, maxRun);
    check(sent22 == 39 && maxRun == 1, "WQ-073 (mechanism): the 22-byte packets were counted, never past 1");
    check(latched && noHold, "WQ-073: the mixed stream never clears the latch nor sets the hold");
    check(ffl, "WQ-073: FFL-18 stays in use on the mixed stream");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

// (3) A 33-byte packet after the clear re-earns the latch; FFL-18 with its feedforward resumes at
// the next reset (here the zero cutoff), not before.
static void test_wq073_reearn_after_clear() {
    test_group("WQ-073: a 33-byte packet after the clear re-enables FFL-18 at the next reset");
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    int f = 0;
    for (; f < 20; f++) { if (f > 0) w73_send33_ramp(f); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
    for (; f < 23; f++) { w73_send22(w73_ramp(f)); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
    check(!driveFfLa_laSeen && driveFfLaFallbackHold && driveFfPathLast, "WQ-073 (setup): cleared, held, loop still on FFL-18");
    bool reearn = true, stillHeld = true;
    for (; f < 40; f++) {
        w73_send33_ramp(f);
        if (!driveFfLa_laSeen || !driveFfPathSelected()) reearn = false;
        for (int k = 0; k < W73_TPF; k++) {
            w73_tick(w73_vact(f, k));
            if (!driveFfLaFallbackHold || driveFf_aRef != 0.0f || !driveFfPathLast) stillHeld = false;
        }
    }
    check(reearn, "WQ-073: a valid 33-byte packet re-earns the latch (FFL-18 selected again)");
    check(stillHeld, "WQ-073: the a_ref hold lasts until the next reset even with the latch re-earned");
    // Zero cutoff on 33-byte frames, then a new ramp.
    for (int j = 0; j < 3; j++, f++) { w73_send33(f, 0.0f, 0.0f, 0.0f); for (int k = 0; k < W73_TPF; k++) w73_tick(0.0f); }
    check(driveFfPathLast && !driveFfLaFallbackHold, "WQ-073: at the cutoff FFL-18 is adopted and the hold ends");
    float maxA = 0.0f;
    for (int j = 0; j < 20; j++, f++) {
        w73_send33(f, w73_ramp(j), w73_ramp(j + 1), w73_ramp(j + 2));
        for (int k = 0; k < W73_TPF; k++) { w73_tick(w73_vact(j, k)); maxA = fmaxf(maxA, fabsf(driveFf_aRef)); }
    }
    printf("    max |a_ref| on the ramp after the cutoff = %.3f m/s^2\n", maxA);
    check(driveFfPathLast && maxA > 0.3f, "WQ-073: after the reset FFL-18 runs with its inertial feedforward again");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

// (4) Two 22-byte packets then a valid 33-byte packet keep the latch and restart the count; an
// invalid look-ahead or a bad checksum neither resets nor advances it.
static void test_wq073_count_resets_on_valid_33() {
    test_group("WQ-073: two 22-byte packets then a 33-byte packet keep the latch (the count restarts)");
    w73_fixture();
    mainState = 2;
    w73_send33_ramp(0);
    w73_send22(1.0f); w73_send22(1.0f);
    w73_send33_ramp(3);
    check(driveFfLa_laSeen && piLaFallbackRun == 0, "WQ-073: 22, 22, 33: latch kept, count back to 0");
    w73_send22(1.0f); w73_send22(1.0f);
    check(driveFfLa_laSeen && piLaFallbackRun == 2,
          "WQ-073: 22, 22, 33, 22, 22: latch kept (the 33-byte packet restarted the count)");   // Catches: a count that is not reset
    // A bad-checksum 22-byte packet is not a frame and is not counted.
    uint8_t bad[22];
    build_plain_cmd_packet(bad, 1.0f, 0);
    bad[21] ^= 0x5A;
    Udp.queue_packet(bad, 22);
    receiveCommands();
    check(driveFfLa_laSeen && piLaFallbackRun == 2, "WQ-073: a bad-checksum 22-byte packet is not counted");
    // An invalid look-ahead (N = 1) is not a valid 33-byte packet: it does not reset the count.
    w73_send33(9, 1.0f, 1.0f, 1.0f, 0, 1);
    check(driveFfLa_laSeen && piLaFallbackRun == 2, "WQ-073: a 33-byte packet with N != 2 leaves the count unchanged");
    w73_send22(1.0f);
    check(!driveFfLa_laSeen && driveFfLaFallbackHold, "WQ-073: the next 22-byte packet is the third: the latch clears");
    // A Pi timeout (clearPiLookAheadLink()) zeroes the count.
    w73_send33_ramp(20);
    w73_send22(1.0f);
    check(piLaFallbackRun == 1, "WQ-073 (setup): count 1 before the link clear");
    clearPiLookAheadLink();
    check(piLaFallbackRun == 0 && !driveFfLa_seen && !driveFfLa_laSeen, "WQ-073: clearPiLookAheadLink() zeroes the count");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

#if HIL_SIM
static uint8_t w73_obs_ff_bits() {
    HilObsTail t;
    memset(&t, 0, sizeof(t));
    hilFillObsTail(t);
    return t.ff_bits;
}
#endif

// (5) A 33-byte run, then Idle on a 22-byte stream, then a Run requested on 22-byte packets: the
// fw v38 law from Run entry (the fw39-bench plan case: RL0233, RL0236, RL0239-RL0241).
static void test_wq073_idle_fallback_then_run_on_22() {
    test_group("WQ-073: a 22-byte stream in Idle after a 33-byte run gives the fw v38 law from Run entry");
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    for (int f = 0; f < 30; f++) { if (f > 0) w73_send33_ramp(f); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
    check(driveFfPathLast && driveFfLa_laSeen, "WQ-073 (setup): the 33-byte run uses FFL-18");
    // Finish -> Idle: the stop path resets the loop.
    mainState = 3;
    haltMotorOutput();
    mainState = 1;
    // Idle rest on a 22-byte SAFE stream (mode 4 requests nothing in Idle); the watchdog is not armed.
    for (int j = 0; j < 10; j++) { g_mock_millis += 20; w73_send22(0.0f, 4); checkPiWatchdog(); }
    check(mainState == 1 && !driveFfLa_laSeen && driveFfLa_seen,
          "WQ-073: the Idle 22-byte stream clears the latch (the link stays seen)");   // Catches: the latch surviving Idle (pre-WQ-073)
    // The Run request on a 22-byte packet.
    w73_send22(w73_ramp(0), 0);
    check(changeToRun, "WQ-073 (setup): the mode-0 22-byte packet requests Run");
    doState1();
    v_setpoint = w73_ramp(0);
    check(mainState == 2 && !driveFfPathLast && !driveFfLaFallbackHold,
          "WQ-073: Run entry adopts the fw v38 law (driveFfPathLast false, ff_path_ffl18 0) and no hold");
    bool fb = true;
#if HIL_SIM
    bool bits = true;
#endif
    for (int f = 1; f < 40; f++) {
        w73_send22(w73_ramp(f), 0);
        for (int k = 0; k < W73_TPF; k++) {
            w73_tick(w73_vact(f, k));
            if (driveFfPathLast) fb = false;
#if HIL_SIM
            if (w73_obs_ff_bits() & 0x01) bits = false;
#endif
        }
    }
    check(fb, "WQ-073: every Run tick on the 22-byte stream runs the fw v38 law");
#if HIL_SIM
    check(bits, "WQ-073: ff_bits bit0 is clear on every Run tick (HIL observation frame)");
#endif
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

// (7) A clear that arrives INSIDE the zero cutoff (the loop already reset), then a re-earned
// latch before the setpoint rises: the next ramp runs FFL-18 with its feedforward, not held.
static void test_wq073_clear_inside_cutoff_then_reearn() {
    test_group("WQ-073: a clear inside the zero cutoff, re-earned before the ramp, leaves no a_ref hold");
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    int f = 0;
    for (; f < 10; f++) { if (f > 0) w73_send33_ramp(f); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
    for (int j = 0; j < 3; j++, f++) { w73_send33(f, 0.0f, 0.0f, 0.0f); for (int k = 0; k < W73_TPF; k++) w73_tick(0.0f); }
    check(driveZeroCutActive && driveFfPathLast, "WQ-073 (setup): in the zero cutoff on the 33-byte stream");
    for (int j = 0; j < 3; j++, f++) { w73_send22(0.0f); for (int k = 0; k < W73_TPF; k++) w73_tick(0.0f); }
    check(!driveFfLa_laSeen && !driveFfPathLast && !driveFfLaFallbackHold,
          "WQ-073: a clear inside the cutoff adopts the fw v38 law and ends the hold on the next cutoff tick");
    w73_send33(f++, 0.0f, 0.0f, 0.0f);
    w73_tick(0.0f);
    check(driveFfLa_laSeen && driveFfPathLast && !driveFfLaFallbackHold,
          "WQ-073: the re-earned latch is adopted inside the cutoff with no hold");   // Catches: no hold clear on cutoff ticks
    float maxA = 0.0f;
    for (int j = 0; j < 20; j++, f++) {
        w73_send33(f, w73_ramp(j), w73_ramp(j + 1), w73_ramp(j + 2));
        for (int k = 0; k < W73_TPF; k++) { w73_tick(w73_vact(j, k)); maxA = fmaxf(maxA, fabsf(driveFf_aRef)); }
    }
    check(driveFfPathLast && maxA > 0.3f, "WQ-073: the ramp after the cutoff runs FFL-18 with its inertial feedforward");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

// (8) driveFfFallbackDeferred(): each of its non-hold terms turns the deferral off. A seeded
// FFL-18 loop with the hold set (a real 3-packet clear mid-ramp) then sees, in turn, State 98, a
// link clear, or the feedforward disabled; the next motorControl() resets at once to the fw v38
// law and the reset ends the hold.
enum W73Term { W73_STATE98, W73_LINK_CLEAR, W73_FF_DISABLED };

static void w73_held_running_loop() {
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    int f = 0;
    for (; f < 10; f++) { if (f > 0) w73_send33_ramp(f); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
    for (; f < 13; f++) { w73_send22(w73_ramp(f)); for (int k = 0; k < W73_TPF; k++) w73_tick(w73_vact(f, k)); }
}

static void w73_term_case(W73Term term, const char* name) {
    w73_held_running_loop();
    char msg[200];
    snprintf(msg, sizeof(msg), "WQ-073 (setup, %s): held, seeded FFL-18 loop, deferral active", name);
    check(driveFfLaFallbackHold && driveFf_seeded && driveFfPathLast && driveFfFallbackDeferred(), msg);
    switch (term) {
        case W73_STATE98:     mainState = 98; break;
        case W73_LINK_CLEAR:  clearPiLookAheadLink(); break;
        case W73_FF_DISABLED: driveFfEnable = false; break;
    }
    w73_tick(w73_vact(13, 0));
    snprintf(msg, sizeof(msg), "WQ-073 (%s): motorControl() resets at once to the fw v38 law and ends the hold", name);
    check(!driveFfPathLast && !driveFfLaFallbackHold, msg);
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}

static void test_wq073_deferral_terms() {
    test_group("WQ-073: driveFfFallbackDeferred() terms: State 98, link clear, feedforward disabled each reset at once");
    w73_term_case(W73_STATE98, "State 98");               // Catches: no mainState != 98 term
    w73_term_case(W73_LINK_CLEAR, "link clear");          // Catches: no driveFfLa_seen term
    w73_term_case(W73_FF_DISABLED, "feedforward off");    // Catches: no driveFfEnable term
}

// (6) A clear that arrives before the FFL-18 loop has stepped since its reset (no running loop to
// protect) adopts the fw v38 law at once rather than holding.
static void test_wq073_clear_before_first_step_is_immediate() {
    test_group("WQ-073: a clear before the first FFL-18 step adopts the fw v38 law at once");
    w73_fixture();
    w73_send33_ramp(0);
    w73_enter_run(w73_ramp(0));
    check(driveFfPathLast && !driveFf_seeded, "WQ-073 (setup): FFL-18 adopted at Run entry, not yet stepped");
    w73_send22(w73_ramp(1)); w73_send22(w73_ramp(2)); w73_send22(w73_ramp(3));
    check(!driveFfLa_laSeen && driveFfLaFallbackHold, "WQ-073 (setup): the latch is cleared before the first tick");
    w73_tick(w73_vact(0, 0));
    check(!driveFfPathLast && !driveFfLaFallbackHold && !driveFf_seeded,
          "WQ-073: the first tick resets to the fw v38 law (no deferral without a running FFL-18 loop)");
    driveFfEnable = (USE_DRIVE_FEEDFORWARD != 0);
}
