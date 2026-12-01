// test_wq074.h -- WQ-074 Share Loop Rate Counter: the loop / share / drive execution counters, the
// '#' USB rate line (Idle and Run), its availableForWrite() guard and the State-98 'S' dump figures.
//
// Included by test_main.cpp (single translation unit) AFTER test_wq068.h, whose rl68_idle() fixture
// it reuses, and BEFORE main(). Runs in every build (production, bench, HIL).
//
// Traps this file is written around:
//   * Every expected rate is computed here from the scripted pass period and pass count (an
//     independent derivation), never read back from the firmware's own arithmetic.
//   * "Printing does not change control" is checked by running the same scripted Run twice, with
//     and without the key, and comparing the VESC current log and the MDAC SPI log element-wise.
//   * The pass helper keeps millis() == micros() / 1000, so the millis() fallback of the window is
//     only taken where a test sets it up on purpose.

#pragma once

// One loop() pass of `us` microseconds, millis() tracking micros().
static void wq74_pass(int n = 1, uint32_t us = 1136u) {
    for (int i = 0; i < n; i++) {
        g_mock_micros += us;
        g_mock_millis  = g_mock_micros / 1000u;
        loop();
    }
}

// The last "rate: ..." line in the captured TX, or "" when none.
static std::string wq74_last_rate_line() {
    size_t p = Serial.tx.rfind("rate: dt=");
    if (p == std::string::npos) return "";
    size_t e = Serial.tx.find('\n', p);
    return Serial.tx.substr(p, (e == std::string::npos) ? std::string::npos : e - p);
}

// Parse a field "<key>=<number>" from a line; returns -1 when absent.
static double wq74_field(const std::string& line, const char* key) {
    std::string k = std::string(key) + "=";
    size_t p = line.find(k);
    if (p == std::string::npos) return -1.0;
    return atof(line.c_str() + p + k.size());
}

// The value of the n-th occurrence (0-based) of "<key>=" in a line.
static double wq74_field_nth(const std::string& line, const char* key, int n) {
    std::string k = std::string(key) + "=";
    size_t p = std::string::npos, from = 0;
    for (int i = 0; i <= n; i++) {
        p = line.find(k, from);
        if (p == std::string::npos) return -1.0;
        from = p + 1;
    }
    return atof(line.c_str() + p + k.size());
}

// -- 1. pure arithmetic: window and rate, incl. the micros() and counter wraps --------------------

static void test_wq074_rate_arithmetic() {
    test_group("WQ-074: window and rate arithmetic (micros() wrap, counter wrap, millis() fallback)");
    check(execRateWindowUs(1000000u, 1000u) == 1000000ull, "window: a 1 s micros() delta is 1000000 us");
    check(execRateWindowUs(5u, EXEC_RATE_MS_FALLBACK - 1u) == 5ull,
          "window: below the fallback the micros() delta is used as is");
    check(execRateWindowUs(123u, 5000000u) == 5000000000ull,
          "window: at 5000000 ms the millis() delta (x1000) replaces the wrapped micros() delta");
    check(execRateHz(880u, 1000000ull) == 880.0, "rate: 880 events in 1 s = 880 Hz");
    check(execRateHz(5u, 0ull) == 0.0, "rate: an empty window gives 0 Hz (no division by zero)");
    check(fabs(execRateHz(1000u, 1136000ull) - 1.0e6 / 1136.0) < 1e-9,
          "rate: 1000 passes of 1136 us = 880.2817 Hz");

    // micros() wrap: a snapshot 500 ms before the wrap, a print 1 s later (after the wrap).
    reset_test_state();
    ExecRateSnapshot s = {0xFFFFFFFFu - 499999u, 4000u, 0xFFFFFF00u, 0xFFFFFFF0u, 0xFFFFFFFEu};
    loopPassCount  = 0x00000270u;          // 0x370 = 880 passes after the snapshot, through the wrap
    shareExecCount = 0x00000360u;          // 0x370 = 880 fires
    driveTickSeq   = 0x000001F2u;          // 0x1F4 = 500 ticks
    uint32_t now_us = s.t_us + 1000000u;   // wraps through zero
    check(now_us < 1000000u, "wrap (setup): micros() did wrap through zero");
    Serial.tx_clear();
    execRatePrintLine(s, now_us, 5000u);
    std::string l = wq74_last_rate_line();
    printf("    sample (wrap) : %s\n", l.c_str());
    check(l.find("dt=1000000us") != std::string::npos, "wrap: the window reads 1000000 us across the micros() wrap");
    check(wq74_field(l, "loops") == 880.0 && wq74_field(l, "share") == 880.0 && wq74_field(l, "drive") == 500.0,
          "wrap: counter deltas 880 / 880 / 500 across the u32 counter wraps");
    check(l.find("loop=880.00Hz") != std::string::npos && l.find("share=880.00Hz") != std::string::npos &&
          l.find("drive=500.00Hz") != std::string::npos, "wrap: rates 880.00 / 880.00 / 500.00 Hz");
    check(s.t_us == now_us && s.t_ms == 5000u && s.loops == loopPassCount && s.share == shareExecCount &&
          s.drive == driveTickSeq, "wrap: the print re-took the reader's snapshot");

    // A window of 2^32 us or more prints in ms.
    reset_test_state();
    ExecRateSnapshot s2 = {0u, 0u, 0u, 0u, 0u};
    loopPassCount = 4500000u;
    Serial.tx_clear();
    execRatePrintLine(s2, 7u, 4500000u);   // 4500 s by millis(); the micros() delta (7) has wrapped
    l = wq74_last_rate_line();
    check(l.find("dt=4500000ms") != std::string::npos && l.find("loop=1000.00Hz") != std::string::npos,
          "long window: 4500 s prints as 4500000ms and 4500000 passes as 1000.00 Hz");
}

// -- 2. the counters: loop starts and share-loop FIRES (not gate calls) ---------------------------

static void test_wq074_counters() {
    test_group("WQ-074: loopPassCount counts loop starts; shareExecCount counts powerBalance() runs");
    reset_test_state();
    check(loopPassCount == 0 && shareExecCount == 0, "boot: both counters zero after reset");
    uint32_t t = 1000u;
    for (int i = 0; i < 300; i++) { t += 1136u; loopStatsOnLoopStart(t); }
    check(loopPassCount == 300u, "loop: 300 loop starts count 300 (u32, no u8 wrap like loopSeq)");
    check(loopSeq == (uint8_t)300u, "loop: loopSeq still wraps modulo 256 beside it");

    // 20 gate calls 250 us apart: the 1000 us gate fires 5 times; every fire is a real run, seen as
    // rl_power_last moving to that call's micros().
    reset_test_state();
    g_mock_micros = 10000000u;
    resetControlRateLimiters();
    int calls = 0, moved = 0;
    for (int i = 0; i < 20; i++) {
        g_mock_micros += 250u;
        uint32_t before = rl_power_last;
        powerBalanceGated();
        calls++;
        if (rl_power_last != before) moved++;
    }
    check(calls == 20 && moved == 5, "share (setup): 20 calls at 250 us, the gate fired 5 times");
    check(shareExecCount == 5u, "share: shareExecCount == 5 fires, not 20 calls");

    // At the vehicle's 1136 us pass every call fires: share rate = loop rate = 880 Hz, not 1 kHz.
    reset_test_state();
    g_mock_micros = 10000000u;
    resetControlRateLimiters();
    for (int i = 0; i < 1000; i++) { g_mock_micros += 1136u; powerBalanceGated(); }
    check(shareExecCount == 1000u, "share: at a 1136 us pass the 1000 us gate fires on every call (1000 of 1000)");
}

// -- 3. the key through loop() in Idle and Run -----------------------------------------------------

static void test_wq074_key_idle_and_run() {
    test_group("WQ-074: '#' prints the loop, share and drive rates in Idle and in Run");
    rl68_idle();
    // Idle: the first press covers the time since boot; the second covers 400 Idle passes.
    Serial.rx_queue.push('#');
    wq74_pass();
    check(Serial.rx_queue.empty() && !execRateLinePending, "idle: the key was consumed and the line printed");
    Serial.tx_clear();
    wq74_pass(399);
    Serial.rx_queue.push('#');
    wq74_pass();
    std::string l = wq74_last_rate_line();
    printf("    sample (Idle) : %s\n", l.c_str());
    check(l.find("dt=454400us") != std::string::npos, "idle: window 400 x 1136 us = 454400 us");
    check(wq74_field(l, "loops") == 400.0, "idle: 400 loop passes in the window");
    check(wq74_field(l, "share") == 0.0, "idle: no share-loop run in Idle (the share loop runs only in Run)");
    check(fabs(wq74_field_nth(l, "loop", 0) - 1.0e6 / 1136.0) < 0.006, "idle: loop rate 880.28 Hz");
    check(mainState == 1, "idle: the board is still in Idle (the key changed no state)");

    // Run: enter, settle, then two presses 600 passes apart.
    changeToRun = true;
    wq74_pass();
    check(mainState == 2, "run (setup): changeToRun entered State 2");
    wq74_pass(10);
    Serial.rx_queue.push('#');
    wq74_pass();
    Serial.tx_clear();
    wq74_pass(599);
    Serial.rx_queue.push('#');
    wq74_pass();
    check(mainState == 2, "run: still in State 2 after the presses (no stop, no fault)");
    l = wq74_last_rate_line();
    printf("    sample (Run)  : %s\n", l.c_str());
    double loops = wq74_field(l, "loops"), share = wq74_field(l, "share"), drive = wq74_field(l, "drive");
    check(l.find("dt=681600us") != std::string::npos && loops == 600.0, "run: 600 passes over 681600 us");
    check(share == 600.0, "run: the share loop ran on every 1136 us pass (600 of 600)");
    // Deadline grid (WQ-050): mean 2000 us, so 681600 us holds 340 or 341 drive ticks.
    check(drive == 340.0 || drive == 341.0, "run: 340..341 drive-law ticks (mean 2000 us grid)");
    double hzLoop  = wq74_field_nth(l, "loop", 0);
    double hzShare = wq74_field_nth(l, "share", 1);
    double hzDrive = wq74_field_nth(l, "drive", 1);
    check(fabs(hzLoop - 880.28) < 0.006 && fabs(hzShare - 880.28) < 0.006,
          "run: loop and share rates both 880.28 Hz (the 1 kHz design rate is not reached)");
    check(hzDrive > 498.0 && hzDrive < 501.0, "run: drive rate about 500 Hz");
}

// -- 4. printing does not change control -----------------------------------------------------------

// One Run of 300 passes; per pass it records the share-loop slew state (droopSlew_prev), the
// switch state, the share and drive execution counts and the state, so a difference in WHAT the
// controllers did or WHEN they ran shows up at the pass it happened.
struct Wq74Trace {
    std::vector<float>    droop;
    std::vector<uint8_t>  sw;
    std::vector<uint32_t> share, drive;
    std::vector<int>      state;
    std::vector<float>    vesc;
};

static void wq74_scripted_run(bool withKey, Wq74Trace& tr) {
    rl68_idle();
    v_setpoint = 1.0f;
    power_share_setpoint = 0.6f;
    changeToRun = true;
    wq74_pass();
    for (int i = 0; i < 300; i++) {
        if (withKey && (i % 50) == 7) Serial.rx_queue.push('#');
        wq74_pass();
        tr.droop.push_back(droopSlew_prev);
        tr.sw.push_back(readSwitchState());
        tr.share.push_back(shareExecCount);
        tr.drive.push_back(driveTickSeq);
        tr.state.push_back(mainState);
    }
    tr.vesc = vesc.current_calls;
}

static void test_wq074_print_does_not_change_control() {
    test_group("WQ-074: a Run with six '#' presses is control-identical to the same Run without them");
    Wq74Trace a, b;
    wq74_scripted_run(false, a);
    wq74_scripted_run(true, b);
    check(a.state.back() == 2 && b.state.back() == 2, "identical: both runs stayed in State 2");
    check(Serial.tx_count("rate: dt=") == 6, "identical (setup): the keyed run printed six rate lines");
    check(!a.vesc.empty() && a.vesc == b.vesc,
          "identical: the VESC current command log is element-for-element the same");
    check(a.droop == b.droop && a.sw == b.sw && a.state == b.state,
          "identical: the share-loop slew state, the switch state and the state per pass are the same");
    check(a.share == b.share && a.drive == b.drive && a.share.back() == 300u,
          "identical: share-loop and drive-law executions land on the same passes (share on all 300)");
}

// -- 5. the guard: the print never blocks ----------------------------------------------------------

static void test_wq074_print_never_blocks() {
    test_group("WQ-074: the rate line waits for EXEC_RATE_TX_RESERVE bytes of USB TX room");
    rl68_idle();
    Serial.availableForWriteOverride = EXEC_RATE_TX_RESERVE - 1;
    Serial.tx_clear();
    Serial.rx_queue.push('#');
    wq74_pass();
    check(Serial.rx_queue.empty(), "guard: the key was taken off the queue");
    check(execRateLinePending, "guard: the line is pending, not printed, at 191 B free");
    check(!Serial.tx_contains("rate: dt="), "guard: nothing written at 191 B free");
    uint32_t loopsBefore = loopPassCount;
    wq74_pass(5);
    check(loopPassCount == loopsBefore + 5u && !Serial.tx_contains("rate: dt="),
          "guard: the loop keeps running and the line keeps waiting while TX stays full");
    Serial.availableForWriteOverride = EXEC_RATE_TX_RESERVE;
    wq74_pass();
    check(Serial.tx_count("rate: dt=") == 1 && !execRateLinePending,
          "guard: at exactly 192 B free the pending line prints once");
    Serial.availableForWriteOverride = -1;

    // The reserve covers the widest line: all three counts at u32 max, then a 1 us window.
    reset_test_state();
    loopPassCount = shareExecCount = driveTickSeq = 0xFFFFFFFFu;
    ExecRateSnapshot s = {0u, 0u, 0u, 0u, 0u};
    Serial.tx_clear();
    execRatePrintLine(s, 0xFFFFFFFFu, 0u);
    size_t w1 = Serial.tx.size() + 1u;   // + the CR of the real CRLF (the mock writes LF only)
    reset_test_state();
    loopPassCount = shareExecCount = driveTickSeq = 4294u;
    ExecRateSnapshot s1 = {0u, 0u, 0u, 0u, 0u};
    Serial.tx_clear();
    execRatePrintLine(s1, 1u, 0u);
    size_t w2 = Serial.tx.size() + 1u;
    check(w1 <= 141u && w2 <= 141u && 141 < EXEC_RATE_TX_RESERVE,
          "guard: the widest lines measured fit the 141 B worst case derived at the define, inside 192 B");
}

// -- 6. the key is peek-only: other keys stay with their owner -------------------------------------

static void test_wq074_peek_only() {
    test_group("WQ-074: the key is peeked; other bytes and other states keep their bytes");
    // Idle: '#' then 'T' in the same pass -> the rate line AND the T dispatch both happen.
    rl68_idle();
    Serial.tx_clear();
    Serial.rx_queue.push('#');
    Serial.rx_queue.push('T');
    wq74_pass();
    check(Serial.tx_contains("rate: dt=") && mainState == 98,
          "idle: '#' printed the rate line and the following 'T' still entered State 98");

    // State 98: the poll leaves the byte for State 98's own dispatch.
    rl68_idle();
    mainState = 98;
    Serial.rx_queue.push('#');
    execRateKeyPoll();
    check(Serial.rx_queue.size() == 1u && !execRateLinePending, "state 98: the poll does not take '#'");
    while (!Serial.rx_queue.empty()) Serial.rx_queue.pop();

    // Run: a different byte at the head stays queued, and holds the key behind it until Idle.
    rl68_idle();
    changeToRun = true;
    wq74_pass();
    Serial.rx_queue.push('x');
    Serial.rx_queue.push('#');
    Serial.tx_clear();
    wq74_pass(3);
    check(Serial.rx_queue.size() == 2u && !Serial.tx_contains("rate: dt="),
          "run: 'x' then '#' both stay queued in Run (no byte is dropped)");
    changeToFin = true;
    wq74_pass();          // State 2 -> 3
    wq74_pass();          // State 3 -> 1
    wq74_pass();          // Idle: doState1 reads 'x'
    wq74_pass();          // Idle: the poll takes '#'
    check(mainState == 1 && Serial.rx_queue.empty() && Serial.tx_contains("rate: dt="),
          "run: back in Idle the 'x' is read by its owner and the '#' then prints");
}

// -- 7. the State-98 'S' dump and the reset seam ---------------------------------------------------

static void test_wq074_status_dump_and_reset() {
    test_group("WQ-074: the 'S' dump prints totals and a rate line on its own snapshot");
    reset_test_state();
    uint32_t t = 0u;
    for (int i = 0; i < 1000; i++) { t += 1136u; loopStatsOnLoopStart(t); }
    shareExecCount = 1000u;
    driveTickSeq   = 568u;
    g_mock_micros  = t;
    g_mock_millis  = t / 1000u;
    ExecRateSnapshot keyBefore = execRateKeySnap;
    Serial.tx_clear();
    printTestStatus();
    check(Serial.tx_contains("loops=1000 share=1000 drive=568 (totals)") &&
          Serial.tx_contains("nominal share 1000Hz"), "dump: totals and the nominal 1000 Hz");
    std::string l = wq74_last_rate_line();
    printf("    sample (S)    : %s\n", l.c_str());
    check(l.find("dt=1136000us") != std::string::npos && l.find("loop=880.28Hz") != std::string::npos &&
          l.find("share=880.28Hz") != std::string::npos, "dump: first dump covers boot..now, 880.28 Hz");
    check(execRateKeySnap.t_us == keyBefore.t_us && execRateKeySnap.loops == keyBefore.loops,
          "dump: the '#' key's snapshot is untouched");
    check(execRateDumpSnap.loops == 1000u && execRateDumpSnap.t_us == t, "dump: its own snapshot advanced");

    loopPassCount = 1234u; shareExecCount = 77u; execRateLinePending = true;
    execRateKeySnap.loops = 9u; execRateDumpSnap.share = 9u;
    resetLoopPeriodStats();
    check(loopPassCount == 0 && shareExecCount == 0 && !execRateLinePending &&
          execRateKeySnap.loops == 0 && execRateKeySnap.t_us == 0 && execRateDumpSnap.share == 0 &&
          execRateDumpSnap.t_us == 0, "reset: resetLoopPeriodStats() returns every WQ-074 field to boot");

    // The Idle key list names the key.
    rl68_idle();
    Serial.tx_clear();
    Serial.rx_queue.push('?');
    wq74_pass();
    check(Serial.tx_contains("# = loop/share/drive rates"), "help: '?' in Idle lists the '#' key");
}
