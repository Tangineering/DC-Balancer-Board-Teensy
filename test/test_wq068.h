// test_wq068.h -- WQ-068 Feedforward Measurement Logging: the Run log, the HIL control frame and the
// 65-byte HIL observation frame.
//
// Included by test_main.cpp (single translation unit, AFTER every helper it reuses: check(),
// test_group(), reset_test_state(), sd_file(), sd_le(), sd_drain_until_closed*(), k_start_manual(),
// build_*_cmd_packet(), injectHilFrame(), xor_checksum_span()) and BEFORE main().
//
// Traps this file is written around:
//   * Every byte-identity check compares to a CAPTURED literal (the pre-WQ-068 18-byte packing of the
//     fixed inputs below, computed by hand and re-derived with an independent XOR), never to the
//     packer's own output.
//   * Every "mechanism fired" claim is asserted next to its effect (a stall hook that advanced the
//     clock, a file that exists, a counter that moved), so no probe passes vacuously.
//   * The loop() pass helper advances micros by 1000 us and millis by 1 ms, the real 1 kHz gate.

#pragma once

// -- helpers ---------------------------------------------------------------------------------------

// One real loop() pass: 1 ms of mock time, then loop().
static void rl68_pass(int n = 1, uint32_t us = 1000u) {
    for (int i = 0; i < n; i++) {
        g_mock_micros += us;
        g_mock_millis += 1;
        loop();
    }
}

// Idle board with an empty card present. Time is far from zero so every gate is "due".
static void rl68_idle() {
    reset_test_state();
    mainState     = 1;
    g_mock_millis = 50000u;
    g_mock_micros = 50000000u;
    // The V-MOT node is energized in Idle on the real board (staged bring-up); without it the first
    // State-2 pass refuses the connect and latches ERR_MOT_HOTPLUG, which would end every Run test.
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
}

// loop() minus the drain: the same call order up to and including runLogTick(), so a test can read
// the request flags (logCloseRequested, logCloseReason, pending/deferred state) BEFORE logDrainTick()
// finishes a small file within the same pass. Time advances exactly as in rl68_pass().
static void rl68_pass_nodrain() {
    g_mock_micros += 1000u;
    g_mock_millis += 1;
    loopStatsOnLoopStart(micros());
    updateSensors();
    computeDerivedSignals();
    detectFaults();
    updateEncoderDirectionSense();
    checkPiWatchdog();
    receiveCommands();
    switch (mainState) {
        case 0:  doState0();  break;
        case 1:  doState1();  break;
        case 2:  doState2();  break;
        case 3:  doState3();  break;
        case 98: doState98(); break;
        case 99:
        default: doState99(); break;
    }
    runLogTick();
}

// Arm the bench Run log through the real USB key and run the pass that services it.
static void rl68_key_arm() {
    Serial.rx_queue.push('L');
    rl68_pass();
}

// Drain every pending record and finish, through the real loop() (State 1 passes).
static void rl68_drain_loop(int maxPasses = 3000) {
    int n = 0;
    while ((logActive || logCloseRequested) && n < maxPasses) { rl68_pass(); n++; }
}

// File records between header and trailer for a closed file (trailer = one record-sized block).
static size_t rl68_records_in(const std::string& f) {
    if (f.size() < LOG_HDR_SIZE + LOG_REC_SIZE) return 0;
    return (f.size() - LOG_HDR_SIZE) / LOG_REC_SIZE - 1u;
}

// Trailer close-reason byte (offset 12 of the trailer block) of a CLOSED file.
static uint8_t rl68_trailer_reason(const std::string& f) {
    size_t tr = f.size() - LOG_REC_SIZE;
    return (uint8_t)f[tr + 12];
}

// 8-byte HIL control frame builder with an independent checksum (bytes 1..6 XOR at offset 7).
static void rl68_build_ctl(uint8_t* b, uint8_t cmd, uint32_t tag, uint8_t reserved = 0) {
    b[0] = 0xB7;
    b[1] = cmd;
    memcpy(&b[2], &tag, 4);
    b[6] = reserved;
    b[7] = xor_checksum_span(b, 1, 7);
}

// Little-endian writers used to build the EXPECTED observation frame at literal offsets.
static void rl68_w16(uint8_t* b, int off, uint16_t v) { memcpy(&b[off], &v, 2); }
static void rl68_w32(uint8_t* b, int off, uint32_t v) { memcpy(&b[off], &v, 4); }
static void rl68_wf (uint8_t* b, int off, float v)    { memcpy(&b[off], &v, 4); }

// Scripted card stalls: each call advances the mock clock.
static uint32_t g_rl68_open_stall_ms  = 0;
static uint32_t g_rl68_close_stall_ms = 0;
static void rl68_hook_open()  { g_mock_millis += g_rl68_open_stall_ms; }
static void rl68_hook_close() { g_mock_millis += g_rl68_close_stall_ms; }

// -- 1. names, the index scan and the header tag ---------------------------------------------------

static void test_wq068_names_and_index_scan() {
    test_group("WQ-068: RL / HL names and the one monotonic index scan across every prefix");
    char nm[16];

    reset_test_state();
    check(logNextFileName(LOG_TYPE_RUN, nm, sizeof(nm)) && std::string(nm) == "RL0001.BLG",
          "names: the first bench Run log of an empty card is RL0001.BLG");
    check(logNextFileName(LOG_TYPE_HILRUN, nm, sizeof(nm)) && std::string(nm) == "HL0001.BLG",
          "names: the first HIL Run log of an empty card is HL0001.BLG");
    check(LOG_TYPE_RUN == 0x10 && LOG_TYPE_HILRUN == 0x20,
          "names: LOG_TYPE_RUN is 0x10 and LOG_TYPE_HILRUN is 0x20 (header byte 6)");

    // The pre-existing prefixes keep their names (the chain gained two entries in front of ML/PS/TP/DC).
    check(logNextFileName(LOG_TYPE_MANUAL, nm, sizeof(nm)) && std::string(nm) == "ML0001.BLG",
          "names: LOG_TYPE_MANUAL still files under ML");
    check(logNextFileName(LOG_TYPE_PS, nm, sizeof(nm)) && std::string(nm) == "PS0001.BLG",
          "names: LOG_TYPE_PS still files under PS");
    check(logNextFileName(LOG_TYPE_TP, nm, sizeof(nm)) && std::string(nm) == "TP0001.BLG",
          "names: LOG_TYPE_TP still files under TP");
    check(logNextFileName(LOG_TYPE_DC, nm, sizeof(nm)) && std::string(nm) == "DC0001.BLG",
          "names: LOG_TYPE_DC still files under DC");
    check(logNextFileName(LOG_TYPE_PS | LOG_TYPE_DC, nm, sizeof(nm)) && std::string(nm) == "YP0001.BLG",
          "names: the combined PS|DC mask still files under YP");
    check(logNextFileName(LOG_TYPE_PS | LOG_TYPE_TP, nm, sizeof(nm)) && std::string(nm) == "WP0001.BLG",
          "names: the combined PS|TP mask still files under WP");

    // One counter across ALL prefixes: HL0007 and RL0003 on the card make the next file index 8 for either.
    reset_test_state();
    g_sd_state.files["HL0007.BLG"] = "";
    g_sd_state.files["RL0003.BLG"] = "";
    g_sd_state.files["PS0001.BLG"] = "";
    g_sd_state.files["XX0099.BLG"] = "";   // unknown prefix: must not count
    check(logNextFileName(LOG_TYPE_RUN, nm, sizeof(nm)) && std::string(nm) == "RL0008.BLG",
          "index scan: an HL0007 on the card makes the next RL index 8 (all prefixes share one counter)");
    check(logNextFileName(LOG_TYPE_HILRUN, nm, sizeof(nm)) && std::string(nm) == "HL0008.BLG",
          "index scan: the same scan gives the next HL index 8");

    reset_test_state();
    g_sd_state.files["RL0012.BLG"] = "";
    check(logNextFileName(LOG_TYPE_PS, nm, sizeof(nm)) && std::string(nm) == "PS0013.BLG",
          "index scan: an RL0012 on the card makes the next PS index 13 (a profile run sees RL files)");
    reset_test_state();
    g_sd_state.files["HL0020.BLG"] = "";
    check(logNextFileName(LOG_TYPE_MANUAL, nm, sizeof(nm)) && std::string(nm) == "ML0021.BLG",
          "index scan: an HL0020 on the card makes the next ML index 21");
}

static void test_wq068_header_type_and_tag() {
    test_group("WQ-068: header byte 6 = type, bytes 28-31 = run tag (HL) or zero (every other type)");

    // Bench route: RL, type 0x10, tag bytes zero.
    rl68_idle();
    rl68_key_arm();
    check(logActive && logRunOwned && std::string(logFileName) == "RL0001.BLG",
          "header (RL): the 'L' key opened RL0001.BLG as a Run log");
    const std::string* f = sd_file("RL0001.BLG");
    check(f != nullptr && f->size() >= LOG_HDR_SIZE, "header (RL): the file is on the card with a header");
    if (f && f->size() >= LOG_HDR_SIZE) {
        check((uint8_t)(*f)[6] == LOG_TYPE_RUN, "header (RL): byte 6 is LOG_TYPE_RUN (0x10)");
        check(sd_le<uint32_t>(*f, 28) == 0u, "header (RL): bytes 28-31 are zero");
        check((uint8_t)(*f)[4] == 10, "header (RL): the format version byte is still 10 (no v11 for a Run log)");
    }

    // HIL route: HL, type 0x20, tag little-endian in 28-31.
    rl68_idle();
    runLogArm(LOG_TYPE_HILRUN, 0x11223344u);
    rl68_pass();
    check(logActive && logRunOwned && std::string(logFileName) == "HL0001.BLG",
          "header (HL): the armed HIL Run log opened HL0001.BLG");
    f = sd_file("HL0001.BLG");
    check(f != nullptr && f->size() >= LOG_HDR_SIZE, "header (HL): the file is on the card with a header");
    if (f && f->size() >= LOG_HDR_SIZE) {
        check((uint8_t)(*f)[6] == LOG_TYPE_HILRUN, "header (HL): byte 6 is LOG_TYPE_HILRUN (0x20)");
        check((uint8_t)(*f)[28] == 0x44 && (uint8_t)(*f)[29] == 0x33 &&
              (uint8_t)(*f)[30] == 0x22 && (uint8_t)(*f)[31] == 0x11,
              "header (HL): bytes 28-31 hold the run tag 0x11223344 little-endian (44 33 22 11)");
        check(runLogTag == 0x11223344u && runLogIsHil, "header (HL): runLogTag / runLogIsHil mirror the open file");
    }

    // The tag must not leak into the next file: a bench RL opened right after an HL carries zeros.
    runLogDisarm();
    rl68_drain_loop();
    check(!logActive && !logCloseRequested, "tag leak (setup): the HL file is closed");
    rl68_key_arm();
    f = sd_file("RL0002.BLG");
    check(f != nullptr && f->size() >= LOG_HDR_SIZE, "tag leak: an RL opened after an HL is RL0002.BLG");
    if (f && f->size() >= LOG_HDR_SIZE)
        check(sd_le<uint32_t>(*f, 28) == 0u, "tag leak: the RL file after an HL carries zero in bytes 28-31");
    check(logOpenRunTag == 0u, "tag leak: the one-shot logOpenRunTag is cleared after the open");

    // A manual and a profile log keep zero in 28-31 as well.
    reset_test_state();
    mainState = 98;
    k_start_manual();
    f = sd_file("ML0001.BLG");
    check(f != nullptr && f->size() >= LOG_HDR_SIZE && sd_le<uint32_t>(*f, 28) == 0u &&
          (uint8_t)(*f)[6] == LOG_TYPE_MANUAL,
          "header (ML): a manual log keeps type 0x08 and zero in bytes 28-31");
}

// -- 2. arming routes and states -------------------------------------------------------------------

static void test_wq068_arm_key_open_close_idempotent() {
    test_group("WQ-068: the State-1 'L' key arms and disarms the Run log; arm is idempotent");
    rl68_idle();
    Serial.tx_clear();
    rl68_key_arm();
    check(logActive && logRunOwned && !logManualActive,
          "'L': one pass opens a Run log (active, run-owned, not manual-owned)");
    check(Serial.tx_contains("Run log: armed"), "'L': the key prints the armed line");
    check(std::string(logFileName) == "RL0001.BLG" && runLogFileIdx == 1 && !runLogIsHil && runLogErr == RUNLOG_ERR_NONE,
          "'L': RL0001.BLG, file index 1, bench route, no error");
    uint8_t fl = runLogFlags();
    check((fl & RUNLOG_F_ACTIVE) && (fl & RUNLOG_F_CARD) && !(fl & RUNLOG_F_HIL) && !(fl & RUNLOG_F_PENDING),
          "'L': flags show ACTIVE and CARD, no HIL, no PENDING");

    // Idempotent: a second arm while open and sampling changes nothing (the HIL host repeats the arm).
    uint32_t recsBefore = logRecordCount;
    size_t filesBefore  = g_sd_state.files.size();
    runLogArm(LOG_TYPE_RUN, 0u);
    check(!runLogOpenPending, "idempotent: arm on an open Run log sets no pending open");
    rl68_pass();
    check(g_sd_state.files.size() == filesBefore && std::string(logFileName) == "RL0001.BLG",
          "idempotent: no second file is created");
    check(logRecordCount == recsBefore + 1, "idempotent: the log keeps counting (not restarted)");
    runLogArm(LOG_TYPE_HILRUN, 0x55u);
    check(!runLogOpenPending && runLogTag == 0u && !runLogIsHil,
          "idempotent: an HL arm on an open RL neither re-arms nor changes the tag");

    // 'L' again closes it with the disarm reason.
    Serial.tx_clear();
    Serial.rx_queue.push('L');
    uint32_t recsAtClose = logRecordCount;
    rl68_pass_nodrain();            // before the drain can finish the small file in the same pass
    check(!logActive && logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && LOG_CLOSE_DISARM == 7,
          "'L' again: requests the close with reason 7 (LOG_CLOSE_DISARM)");
    check(Serial.tx_contains("Run log: close requested"), "'L' again: prints the close line");
    check(logRecordCount == recsAtClose, "'L' again: the close pass takes no further sample");
    rl68_drain_loop();
    const std::string* f = sd_file("RL0001.BLG");
    check(f != nullptr && !logFile.isOpen() && !logRunOwned && runLogClosed,
          "'L' again: the drain finishes the file; ownership clears; CLOSED is set");
    check(f && rl68_trailer_reason(*f) == 7, "'L' again: the trailer carries close reason 7");
    check(f && rl68_records_in(*f) == recsAtClose,
          "'L' again: the file holds exactly the records sampled before the close pass");
    check(g_sd_state.truncate_calls == 1,
          "'L' again: one truncate and one close, no more");

    // Disarm with nothing open is a no-op, not a state change.
    rl68_idle();
    runLogDisarm();
    check(!runLogOpenPending && !runLogClosePending && !logCloseRequested && runLogErr == RUNLOG_ERR_NONE,
          "disarm with no log: no flag moves");
}

static void test_wq068_arm_state_rules() {
    test_group("WQ-068: arm in State 0 waits for Idle; State 2/3/98/99 refuse; same-pass Run refuses");

    // State 0: pending until Idle (runLogTick() directly; no bring-up is driven).
    reset_test_state();
    mainState = 0;
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogOpenPending && runLogErr == RUNLOG_ERR_NONE, "State 0: the arm is accepted as pending");
    check((runLogFlags() & RUNLOG_F_PENDING) != 0, "State 0: flags show PENDING");
    runLogTick();
    check(runLogOpenPending && !logActive && g_sd_state.files.empty(),
          "State 0: runLogTick() keeps it pending; no file is created during the bring-up");
    mainState = 1;
    g_mock_micros = 50000000u; g_mock_millis = 50000u;
    runLogTick();
    check(!runLogOpenPending && logActive && logRunOwned && std::string(logFileName) == "RL0001.BLG",
          "State 0 -> 1: the pending arm opens on the first Idle pass");
    check(logRecordCount == 1, "State 0 -> 1: the opening pass also sampled one record");

    // Pending in State 0, then the board leaves for Run: refused, never opened in State 2.
    reset_test_state();
    mainState = 0;
    runLogArm(LOG_TYPE_RUN, 0u);
    mainState = 2;
    runLogTick();
    check(!runLogOpenPending && !logActive && runLogErr == RUNLOG_ERR_STATE && g_sd_state.files.empty(),
          "pending then State 2: dropped with RUNLOG_ERR_STATE, no file");

    // Arm refused outright in 2, 3, 98 and 99.
    const int refused[4] = {2, 3, 98, 99};
    for (int i = 0; i < 4; i++) {
        reset_test_state();
        mainState = (uint8_t)refused[i];
        runLogArm(LOG_TYPE_RUN, 0u);
        runLogTick();
        char msg[96];
        snprintf(msg, sizeof(msg), "State %d: an arm is refused (RUNLOG_ERR_STATE), nothing pending, no file", refused[i]);
        check(!runLogOpenPending && runLogErr == RUNLOG_ERR_STATE && !logActive && g_sd_state.files.empty(), msg);
    }

    // Same pass as the Run request: the key arms, doState1() enters Run, runLogTick() sees State 2.
    rl68_idle();
    Serial.rx_queue.push('L');
    changeToRun = true;
    rl68_pass();
    check(mainState == 2, "same-pass Run (setup): the pass entered State 2");
    check(!logActive && !logRunOwned && g_sd_state.files.empty() && runLogErr == RUNLOG_ERR_STATE &&
          !runLogOpenPending,
          "same-pass Run: the open is refused (no file, RUNLOG_ERR_STATE); a Run log never opens in State 2");

    // No card.
    rl68_idle();
    g_sd_state.card_present = false;
    rl68_key_arm();
    check(!logActive && runLogErr == RUNLOG_ERR_NO_CARD && !runLogOpenPending,
          "no card: RUNLOG_ERR_NO_CARD, nothing active, nothing pending");
    check((runLogFlags() & RUNLOG_F_CARD) == 0, "no card: the CARD flag is clear");

    // Open failure on a card that is present (the one-shot lands on the directory/file open).
    rl68_idle();
    g_sd_state.fail_next_open = true;
    rl68_key_arm();
    check(!logActive && !logRunOwned && runLogErr == RUNLOG_ERR_OPEN && !runLogOpenPending,
          "open failure: RUNLOG_ERR_OPEN, not active, not pending");
    check((runLogFlags() & RUNLOG_F_CARD) != 0, "open failure: the CARD flag is set (the card was found)");
    // A later arm succeeds (the failure was not latched).
    rl68_key_arm();
    check(logActive && runLogErr == RUNLOG_ERR_NONE, "open failure: the next arm succeeds and clears the error");
}

// -- 3. sampling: one record per pass, through Idle, Run, Finish -----------------------------------

static void test_wq068_one_sample_per_pass_idle_run_finish() {
    test_group("WQ-068: exactly one sample per loop pass across Idle -> Run -> Finish -> Idle");
    rl68_idle();
    rl68_key_arm();                            // pass 1: opens and samples
    int passesSampled = 1;
    int inState[4] = {0, 0, 0, 0};
    inState[1]++;
    for (int i = 0; i < 9; i++) { rl68_pass(); passesSampled++; inState[mainState & 3]++; }

    changeToRun = true;
    rl68_pass(); passesSampled++;              // State 1 pass that enters Run
    check(mainState == 2, "sampling (setup): changeToRun enters State 2");
    for (int i = 0; i < 12; i++) { rl68_pass(); passesSampled++; inState[mainState & 3]++; }
    bool stillRun = (mainState == 2);
    check(stillRun, "sampling (setup): the board stayed in State 2 for the Run passes (no fault)");
    check(logActive && logRunOwned, "sampling: the Run log is still open and sampling through Run");

    changeToFin = true;
    rl68_pass(); passesSampled++;              // State 2 pass that enters Finish
    check(mainState == 3, "sampling (setup): changeToFin enters State 3");
    rl68_pass(); passesSampled++;              // State 3 pass that returns to Idle
    check(mainState == 1, "sampling (setup): Finish returns to State 1");
    for (int i = 0; i < 9; i++) { rl68_pass(); passesSampled++; inState[mainState & 3]++; }

    check(logActive && logRecordCount == (uint32_t)passesSampled,
          "sampling: one record per loop pass (records == passes since the opening pass, none doubled)");
    check(logDroppedCount == 0, "sampling: no sample dropped");

    // Close and read the file: loop_seq must step by exactly +1 between consecutive records.
    Serial.rx_queue.push('L');
    rl68_pass();
    rl68_drain_loop();
    const std::string* f = sd_file("RL0001.BLG");
    check(f != nullptr, "sampling: the file is on the card");
    if (f) {
        size_t recs = rl68_records_in(*f);
        check(recs == (size_t)passesSampled, "sampling: the closed file holds one record per sampled pass");
        bool seqOk = recs > 2;
        for (size_t i = 1; i < recs && seqOk; i++) {
            uint8_t a = (uint8_t)(*f)[LOG_HDR_SIZE + (i - 1) * LOG_REC_SIZE + REC_OFF_LOOP_SEQ];
            uint8_t b = (uint8_t)(*f)[LOG_HDR_SIZE + i * LOG_REC_SIZE + REC_OFF_LOOP_SEQ];
            if ((uint8_t)(b - a) != 1u) seqOk = false;
        }
        check(seqOk, "sampling: the records' loop_seq advance by exactly 1 (one per pass, none skipped or doubled)");
        check(rl68_trailer_reason(*f) == LOG_CLOSE_DISARM, "sampling: closed by the 'L' key, reason 7");
    }

    // The 1000 us gate: passes spaced 250 us apart sample at most one in four.
    rl68_idle();
    rl68_key_arm();
    uint32_t before = logRecordCount;
    for (int i = 0; i < 20; i++) { g_mock_micros += 250u; loop(); }
    uint32_t sampled = logRecordCount - before;
    check(sampled >= 4 && sampled <= 6,
          "gate: 20 passes at 250 us give 4..6 records (the 1000 us gate holds; 5 expected)");
}

static void test_wq068_state98_entry_closes_and_no_double_sample() {
    test_group("WQ-068: State-98 entry closes the Run log (reason 8); State 98 samples once per pass");
    rl68_idle();
    rl68_key_arm();
    rl68_pass(3);
    check(logActive && logRunOwned, "State 98 entry (setup): the Run log is open in Idle");
    uint32_t recsBefore = logRecordCount;

    Serial.rx_queue.push('T');
    rl68_pass_nodrain();            // the entry pass, before the drain can finish the small file
    check(mainState == 98, "State 98 entry (setup): 'T' entered State 98");
    check(!logActive && logCloseRequested && logCloseReason == LOG_CLOSE_TEST_ENTRY && LOG_CLOSE_TEST_ENTRY == 8,
          "State 98 entry: the Run log is closed with reason 8 (LOG_CLOSE_TEST_ENTRY)");
    check(logRecordCount == recsBefore, "State 98 entry: the entry pass sampled nothing more");
    rl68_drain_loop();
    const std::string* f = sd_file("RL0001.BLG");
    check(f != nullptr && !logFile.isOpen() && !logRunOwned && runLogClosed,
          "State 98 entry: the file finishes (drain runs in State 98) and ownership clears");
    check(f && rl68_trailer_reason(*f) == 8, "State 98 entry: the trailer carries reason 8");
    check(f && rl68_records_in(*f) == recsBefore, "State 98 entry: the file holds the records sampled before entry");

    // Pending state is dropped at entry as well.
    reset_test_state();
    mainState = 0;
    runLogArm(LOG_TYPE_RUN, 0u);
    mainState = 98;
    runLogTick();
    check(!runLogOpenPending && !logActive, "State 98 entry: a pending arm is dropped");

    // Inside State 98 a manual log samples exactly once per loop pass (runLogTick adds none).
    reset_test_state();
    mainState     = 98;
    g_mock_millis = 50000u;
    g_mock_micros = 50000000u;
    k_start_manual();
    check(logActive && logManualActive && !logRunOwned, "State 98 sampling (setup): a manual log is open");
    uint32_t base = logRecordCount;
    rl68_pass(25);
    check(mainState == 98, "State 98 sampling (setup): still in State 98");
    check(logRecordCount - base == 25,
          "State 98 sampling: 25 loop passes add exactly 25 records (doState98 samples; runLogTick adds none)");
    // runLogTick() on its own in State 98 never samples, even with a Run-owned flag forced.
    uint32_t b2 = logRecordCount;
    logRunOwned = true;     // forced: the guard under test is the State-98 early return
    g_mock_micros += 1000u;
    runLogTick();
    check(logRecordCount == b2 && logCloseRequested && logCloseReason == LOG_CLOSE_TEST_ENTRY,
          "State 98 sampling: runLogTick() takes the State-98 branch (closes with 8), it does not sample");
    logRunOwned = false;
}

// -- 4. deferred disarm, finish hold-off, I/O failure, fault close ---------------------------------

static void test_wq068_deferred_disarm_in_run() {
    test_group("WQ-068: a close in State 2/3 is deferred to Run exit (reason 7); nothing closes during Run");
    rl68_idle();
    rl68_key_arm();
    rl68_pass(3);
    changeToRun = true;
    rl68_pass();
    rl68_pass(5);
    check(mainState == 2, "deferred disarm (setup): in State 2");
    uint32_t recsAtDisarm = logRecordCount;
    runLogDisarm();
    check(runLogClosePending && logActive && !logCloseRequested,
          "deferred disarm: the close is held pending; the log stays active and no close is requested");
    check((runLogFlags() & RUNLOG_F_CLOSE_DEFER) != 0, "deferred disarm: flags show CLOSE_DEFER");
    rl68_pass(10);
    check(logActive && logRecordCount > recsAtDisarm, "deferred disarm: sampling continues through the rest of Run");
    check(g_sd_state.truncate_calls == 0 && logFile.isOpen(),
          "deferred disarm: no truncate or close during Run");

    changeToFin = true;
    rl68_pass();                               // State 2 -> 3
    check(mainState == 3, "deferred disarm (setup): entered State 3");
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0,
          "deferred disarm: the file is still open on the pass that entered Finish");
    rl68_pass_nodrain();                       // State 3 -> 1; close requested after the state machine, before the drain
    check(mainState == 1, "deferred disarm (setup): back in Idle");
    check(logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && !runLogClosePending,
          "deferred disarm: the first pass outside States 2/3 requests the close with reason 7");
    rl68_drain_loop();
    const std::string* f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == 7 && g_sd_state.truncate_calls == 1,
          "deferred disarm: the file closes after Run exit with reason 7 and exactly one close call");

    // Disarm in Idle is immediate.
    rl68_idle();
    rl68_key_arm();
    rl68_pass(2);
    runLogDisarm();
    check(logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && !runLogClosePending,
          "disarm in State 1: the close is requested at once with reason 7");

    // Disarm never touches a log it does not own.
    reset_test_state();
    mainState = 98;
    k_start_manual();
    runLogDisarm();
    check(logActive && !logCloseRequested && logManualActive,
          "disarm: a manual log is not closed by runLogDisarm()");
    // Disarm cancels a pending arm.
    reset_test_state();
    mainState = 0;
    runLogArm(LOG_TYPE_RUN, 0u);
    runLogDisarm();
    check(!runLogOpenPending, "disarm: cancels a pending arm");
}

static void test_wq068_finish_held_off_in_run_and_finish() {
    test_group("WQ-068: a Run log's finish is held off in States 2/3 (incl. the deadline path); other logs are not");
    // Run log, close requested while in State 2 (direct request: the hold-off is what is under test).
    rl68_idle();
    rl68_key_arm();
    rl68_pass(5);
    mainState = 2;
    logRequestClose(LOG_CLOSE_STOP);
    check(logCloseRequested && logRunOwned, "hold-off (setup): close requested on a Run log in State 2");
    for (int i = 0; i < 400; i++) logDrainTick();
    check(logRingCount == 0, "hold-off: the drain still empties the ring in State 2");
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0 && logRunOwned,
          "hold-off: no trailer, truncate or close in State 2 even with an empty ring");
    g_mock_millis += LOG_CLOSE_DEADLINE_MS + 500u;
    logDrainTick();
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0,
          "hold-off: the 2 s deadline path does not close a Run log in State 2");
    mainState = 3;
    logDrainTick();
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0,
          "hold-off: nor in State 3");
    mainState = 1;
    logDrainTick();
    check(!logFile.isOpen() && g_sd_state.truncate_calls == 1 && !logRunOwned,
          "hold-off: the first tick outside States 2/3 finishes it (one truncate, one close)");
    const std::string* f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == LOG_CLOSE_STOP,
          "hold-off: the first requester's reason (STOP) survives the wait");

    // Control: a manual log and a profile log are NOT held off in State 2.
    reset_test_state();
    mainState = 98;
    k_start_manual();
    rl68_pass(3);
    mainState = 2;
    logRequestClose(LOG_CLOSE_STOP);
    for (int i = 0; i < 400; i++) logDrainTick();
    check(!logFile.isOpen() && g_sd_state.truncate_calls == 1,
          "control: a manual log finishes in State 2 (logFinishHeldOff() is false for it)");
    reset_test_state();
    mainState = 98;
    logOpenForProfile(LOG_TYPE_TP);
    check(logActive && !logRunOwned, "control (setup): a profile log is open and not run-owned");
    mainState = 3;
    logRequestClose(LOG_CLOSE_STOP);
    for (int i = 0; i < 400; i++) logDrainTick();
    check(!logFile.isOpen() && g_sd_state.truncate_calls == 1,
          "control: a profile log finishes in State 3 (never held off)");
    // And the deadline path for a non-Run log still fires in State 2.
    reset_test_state();
    mainState = 98;
    k_start_manual();
    rl68_pass(2);
    mainState = 2;
    logRequestClose(LOG_CLOSE_STOP);
    g_sd_state.busy_ticks = 1000000;                 // wedged card: the ring cannot drain
    g_mock_millis += LOG_CLOSE_DEADLINE_MS + 10u;
    logDrainTick();
    check(!logFile.isOpen() && g_sd_state.truncate_calls == 1,
          "control: the deadline abandons a manual log in State 2 (unchanged behaviour)");
}

static void test_wq068_write_failure_held_then_finished() {
    test_group("WQ-068: a drain write failure in State 2/3 stops the log, finishes after Run exit (ok = false)");
    rl68_idle();
    rl68_key_arm();
    rl68_pass(3);
    changeToRun = true;
    rl68_pass();
    check(mainState == 2, "write failure (setup): in State 2");
    rl68_pass(5);
    check(logRingCount > 0 || logRecordsWritten > 0, "write failure (setup): records are flowing");
    g_sd_state.fail_next_write = true;
    const int armedBefore = g_sd_state.truncate_calls;
    // Run passes until the failing write has been taken by the drain (it fires once any record is pending).
    int guard = 0;
    while (!logIoFailed && guard < 50) { rl68_pass(); guard++; }
    check(logIoFailed, "write failure: the mock write failure was taken (logIoFailed)");
    check(!logActive && logCloseRequested && logCloseReason == LOG_CLOSE_IO_ERROR && LOG_CLOSE_IO_ERROR == 6,
          "write failure: sampling stops, close requested with reason 6 (I/O error)");
    check(runLogErr == RUNLOG_ERR_IO, "write failure: runLogErr is RUNLOG_ERR_IO");
    check(g_sd_state.truncate_calls == armedBefore && logFile.isOpen(),
          "write failure: no close in State 2");
    uint32_t recs = logRecordCount;
    uint32_t written = logRecordsWritten;
    rl68_pass(20);
    check(logRecordCount == recs && logRecordsWritten == written && logFile.isOpen(),
          "write failure: no further sample, no further write, still open while in State 2");
    changeToFin = true;
    rl68_pass();
    check(mainState == 3 && logFile.isOpen(), "write failure: still open in State 3");
    rl68_pass();
    check(mainState == 1, "write failure (setup): back in Idle");
    rl68_pass(2);
    check(!logFile.isOpen() && !logRunOwned && g_sd_state.truncate_calls == armedBefore + 1,
          "write failure: finished (one close) at the first pass outside States 2/3");
    const std::string* f = sd_file("RL0001.BLG");
    check(f && f->size() >= LOG_HDR_SIZE + LOG_REC_SIZE && rl68_trailer_reason(*f) == LOG_CLOSE_IO_ERROR,
          "write failure: a trailer with reason 6 was still written");
    check(runLogClosed && runLogErr == RUNLOG_ERR_IO, "write failure: CLOSED set, error stays RUNLOG_ERR_IO");

    // Control: in State 1 the same failure finishes at once.
    rl68_idle();
    rl68_key_arm();
    rl68_pass(5);
    g_sd_state.fail_next_write = true;
    guard = 0;
    while (logRunOwned && guard < 50) { rl68_pass(); guard++; }
    check(!logFile.isOpen() && !logRunOwned && g_sd_state.truncate_calls == 1 && runLogErr == RUNLOG_ERR_IO,
          "control: a write failure in State 1 finishes the file immediately with RUNLOG_ERR_IO");
}

static void test_wq068_fault_closes_at_state99_phase3() {
    test_group("WQ-068: a fault closes the Run log through the state99Phase == 3 rule (reason 5)");
    rl68_idle();
    rl68_key_arm();
    g_sd_state.busy_ticks = 1000000;           // stalled card: the sampled records stay in the ring
    rl68_pass(6);
    check(logActive && logRunOwned, "fault close (setup): Run log open in Idle");
    uint32_t recsAtFault = logRecordCount;
    triggerFault(FAULT_PI_TIMEOUT, ERR_PI_TIMEOUT);
    check(mainState == 99 && logCloseRequested && !logActive && logCloseReason == LOG_CLOSE_FAULT &&
          LOG_CLOSE_FAULT == 5,
          "fault close: triggerFault() requests the close with reason 5 (flag only)");
    check(g_sd_state.truncate_calls == 0 && logFile.isOpen(), "fault close: no card I/O on the fault path");
    // Before phase 3 the drain is gated.
    state99Phase = 0;
    for (int i = 0; i < 100; i++) logDrainTick();
    check(g_sd_state.truncate_calls == 0 && logFile.isOpen() && logRingCount > 0,
          "fault close: no write and no close while state99Phase < 3");
    // Sampling stops in State 99.
    uint32_t r2 = logRecordCount;
    for (int i = 0; i < 5; i++) { g_mock_micros += 1000u; runLogTick(); }
    check(logRecordCount == r2, "fault close: runLogTick() does not sample in State 99");
    g_sd_state.busy_ticks = 0;                 // card ready again
    sd_drain_until_closed_state99();
    check(state99Phase == 3, "fault close (setup): the teardown reached phase 3");
    const std::string* f = sd_file("RL0001.BLG");
    check(f && !logFile.isOpen() && !logRunOwned && runLogClosed && g_sd_state.truncate_calls == 1,
          "fault close: the file closes once phase 3 is reached");
    check(f && rl68_trailer_reason(*f) == 5 && (uint8_t)(*f)[f->size() - LOG_REC_SIZE + 13] == (uint8_t)ERR_PI_TIMEOUT,
          "fault close: trailer reason 5 and the latched error code");
    check(f && rl68_records_in(*f) == recsAtFault, "fault close: every record sampled before the fault is in the file");
}

// -- 5. counters, timings, drops -------------------------------------------------------------------

static void test_wq068_counters_timings_and_drops() {
    test_group("WQ-068: records/dropped counts survive the close; open/close times are measured and saturate");
    rl68_idle();
    g_rl68_open_stall_ms  = 37;
    g_rl68_close_stall_ms = 55;
    g_sd_hook_open  = rl68_hook_open;
    g_sd_hook_close = rl68_hook_close;
    uint32_t t0 = g_mock_millis;
    rl68_key_arm();
    check(g_mock_millis - t0 >= 37u + 1u, "timing (setup): the open hook advanced the clock (mechanism fired)");
    check(runLogOpenMs == 37, "timing: runLogOpenMs measures the scripted 37 ms open stall");
    rl68_pass(30);
    uint32_t live = logRecordCount;
    HilObsTail t;
    hilFillObsTail(t);
    check(t.rlog_file_idx == 1 && (t.rlog_flags & RUNLOG_F_ACTIVE) && t.rlog_open_ms == 37,
          "counters: the live tail shows file index 1, ACTIVE and open_ms 37");
    check(t.rlog_records == logRecordsWritten, "counters: the live rlog_records follows records written to the card");
    Serial.rx_queue.push('L');
    rl68_pass();
    rl68_drain_loop();
    check(runLogCloseMs == 55, "timing: runLogCloseMs measures the scripted 55 ms finish");
    check(runLogLastRecords == live && runLogClosed && !logRunOwned,
          "counters: runLogLastRecords holds the final record count after the file closes");
    hilFillObsTail(t);
    check(t.rlog_records == live && t.rlog_dropped == 0 && (t.rlog_flags & RUNLOG_F_CLOSED) &&
          !(t.rlog_flags & RUNLOG_F_ACTIVE) && t.rlog_close_ms == 55 && t.rlog_file_idx == 1,
          "counters: the tail after close shows the final count, CLOSED, close_ms 55 and the file index");

    // Saturation of the u16 millisecond fields.
    rl68_idle();
    g_rl68_open_stall_ms  = 70000;
    g_rl68_close_stall_ms = 70000;
    g_sd_hook_open  = rl68_hook_open;
    g_sd_hook_close = rl68_hook_close;
    rl68_key_arm();
    check(runLogOpenMs == 65535, "timing: an open stall over 65.5 s saturates runLogOpenMs at 65535");
    Serial.rx_queue.push('L');
    rl68_pass();
    rl68_drain_loop();
    check(runLogCloseMs == 65535, "timing: a finish over 65.5 s saturates runLogCloseMs at 65535");

    // Drops: a stalled card fills the ring; the dropped count is live, then final.
    rl68_idle();
    g_sd_hook_open = nullptr; g_sd_hook_close = nullptr;
    rl68_key_arm();
    g_sd_state.busy_ticks = 1000000;
    rl68_pass((int)LOG_RING_RECORDS + 6);
    check(logDroppedCount >= 6, "drops (setup): a stalled card dropped samples");
    uint32_t dropped = logDroppedCount;
    hilFillObsTail(t);
    check(t.rlog_dropped == dropped, "drops: the live tail reports logDroppedCount");
    g_sd_state.busy_ticks = 0;
    uint32_t stored = logRecordCount;          // every stored (not dropped) record must reach the card
    Serial.rx_queue.push('L');
    rl68_pass();
    rl68_drain_loop();
    check(!logRunOwned && runLogLastDropped == dropped, "drops: the final dropped count is kept after the close");
    hilFillObsTail(t);
    check(t.rlog_dropped == runLogLastDropped && t.rlog_records == runLogLastRecords && runLogLastRecords == stored && stored + dropped == (uint32_t)LOG_RING_RECORDS + 7u,
          "drops: the tail after close reports the kept counts; stored + dropped equals the samples attempted");
}

static void test_wq068_help_and_status_text() {
    test_group("WQ-068: the State-1 help key lists 'L'; the 'K' SD status prints the run-log line");
    rl68_idle();
    Serial.tx_clear();
    Serial.rx_queue.push('?');
    rl68_pass();
    check(Serial.tx_contains("L = Run log"), "help: '?' in Idle lists the L key");
    rl68_key_arm();
    Serial.tx_clear();
    printSdStatus();
    check(Serial.tx_contains("run log:") && Serial.tx_contains("ACTIVE") && Serial.tx_contains("RL1"),
          "status: printSdStatus() reports the active Run log and its file index");
}

// -- 6. HIL control frame --------------------------------------------------------------------------

static void test_wq068_ctl_frame_parse() {
    test_group("WQ-068: hilParseCtlFrame() accepts only a well-formed 8-byte arm/close frame");
    check(HIL_SYNC_CTL == 0xB7 && HIL_CTL_SIZE == 8 && HIL_CTL_CMD_ARM == 1 && HIL_CTL_CMD_CLOSE == 2,
          "ctl constants: sync 0xB7, 8 bytes, arm 1, close 2");
    check(HIL_CTL_SIZE != HIL_INJECT_SIZE && HIL_CTL_SIZE != PI_CMD_SIZE && HIL_CTL_SIZE != PI_CMD_LA_SIZE,
          "ctl constants: the 8-byte length is distinct from the 40-, 22- and 33-byte frames");

    // Captured literals (checksum = XOR of bytes 1..6, computed by hand).
    const uint8_t armLit[8]   = {0xB7, 0x01, 0x44, 0x33, 0x22, 0x11, 0x00, 0x45};
    const uint8_t closeLit[8] = {0xB7, 0x02, 0x78, 0x56, 0x34, 0x12, 0x00, 0x0A};
    HilCtlFrame out = {0xEE, 0xDEADBEEFu};
    check(hilParseCtlFrame(armLit, 8, out) && out.cmd == HIL_CTL_CMD_ARM && out.tag == 0x11223344u,
          "ctl parse: the arm literal decodes to cmd 1, tag 0x11223344");
    out = {0xEE, 0xDEADBEEFu};
    check(hilParseCtlFrame(closeLit, 8, out) && out.cmd == HIL_CTL_CMD_CLOSE && out.tag == 0x12345678u,
          "ctl parse: the close literal decodes to cmd 2, tag 0x12345678");
    uint8_t b[8];
    rl68_build_ctl(b, 1, 0x11223344u);
    check(memcmp(b, armLit, 8) == 0, "ctl parse: the test builder reproduces the arm literal (builder self-check)");

    // The reserved byte is ignored by the parser (and covered by the checksum).
    rl68_build_ctl(b, 1, 7u, 0x5A);
    out = {0xEE, 0xDEADBEEFu};
    check(hilParseCtlFrame(b, 8, out) && out.tag == 7u, "ctl parse: a nonzero reserved byte with a valid checksum is accepted");

    // Rejections leave `out` untouched.
    const HilCtlFrame sentinel = {0xEE, 0xDEADBEEFu};
    auto untouched = [&](const HilCtlFrame& o) { return o.cmd == sentinel.cmd && o.tag == sentinel.tag; };
    out = sentinel;
    check(!hilParseCtlFrame(armLit, 7, out) && untouched(out), "ctl parse: length 7 rejected");
    check(!hilParseCtlFrame(armLit, 9, out) && untouched(out), "ctl parse: length 9 rejected");
    check(!hilParseCtlFrame(armLit, 0, out) && untouched(out), "ctl parse: length 0 rejected");
    check(!hilParseCtlFrame(NULL, 8, out) && untouched(out), "ctl parse: a NULL buffer is rejected");
    uint8_t bad[8];
    memcpy(bad, armLit, 8); bad[0] = 0xB5;
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: sync 0xB5 (the injection sync) rejected");
    memcpy(bad, armLit, 8); bad[0] = 0xBB;
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: sync 0xBB (the Pi sync) rejected");
    memcpy(bad, armLit, 8); bad[7] ^= 0x01;
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: a one-bit checksum error rejected");
    memcpy(bad, armLit, 8); bad[3] ^= 0x80; // payload flip, stale checksum
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: a payload bit flip with a stale checksum rejected");
    rl68_build_ctl(bad, 0, 1u);
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: cmd 0 (valid checksum) rejected");
    rl68_build_ctl(bad, 3, 1u);
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: cmd 3 (valid checksum) rejected");
    rl68_build_ctl(bad, 0xFF, 1u);
    check(!hilParseCtlFrame(bad, 8, out) && untouched(out), "ctl parse: cmd 0xFF (valid checksum) rejected");
}

#if HIL_SIM
// Bind a HIL host (192.168.1.100:5000, the mock's default source) with one accepted injection frame.
static void rl68_bind_host() {
    injectHilFrame(1, 10.0f, 7.4f, 16.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
}
static const IPAddress RL68_HOST_IP(192, 168, 1, 100);
static const uint16_t  RL68_HOST_PORT = 5000;
// Queue an injection frame (host keeps streaming) from the locked host.
static void rl68_queue_inject(uint8_t seq) {
    uint8_t buf[HIL_INJECT_SIZE];
    build_golden_hil_inject_frame(buf, seq, 10.0f, 7.4f, 16.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
    Udp.queue_packet(buf, HIL_INJECT_SIZE, RL68_HOST_IP, RL68_HOST_PORT);
}

static void test_wq068_ctl_dispatch_host_lock() {
    test_group("WQ-068 (HIL): the control frame is accepted only from the locked host");
    uint8_t arm[8];
    rl68_build_ctl(arm, HIL_CTL_CMD_ARM, 0xA1B2C3D4u);

    // Locked host: arm is applied (pending, type HL, tag carried).
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    check(hilHostLocked && hilHostIp == RL68_HOST_IP && hilHostPort == RL68_HOST_PORT,
          "ctl dispatch (setup): host bound by an injection frame");
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlAccepted == 1 && hilCtlRejected == 0 && hilCtlForeign == 0,
          "ctl dispatch: locked-host arm counted accepted, none rejected or foreign");
    check(runLogOpenPending && runLogPendingType == LOG_TYPE_HILRUN && runLogPendingTag == 0xA1B2C3D4u,
          "ctl dispatch: the arm is pending as an HL log with the frame's tag");
    check(!logActive && g_sd_state.files.empty(), "ctl dispatch: receiveCommands() itself does no card I/O");

    // Foreign IP, foreign port, and no-host-locked: ignored and counted foreign.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    Udp.queue_packet(arm, 8, IPAddress(192, 168, 1, 101), RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlForeign == 1 && hilCtlAccepted == 0 && !runLogOpenPending,
          "ctl dispatch: a frame from another IP is foreign and arms nothing");
    Udp.queue_packet(arm, 8, RL68_HOST_IP, 5001);
    receiveCommands();
    check(hilCtlForeign == 2 && hilCtlAccepted == 0 && !runLogOpenPending,
          "ctl dispatch: a frame from the right IP but another port is foreign and arms nothing");
    rl68_idle();
    networkUp = true;                  // no injection frame yet: no host is locked
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(!hilHostLocked && hilCtlForeign == 1 && !runLogOpenPending,
          "ctl dispatch: with no host locked, even the would-be host's frame is foreign");

    // Bad frames from the locked host: rejected, counted, nothing armed.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    uint8_t bad[8];
    memcpy(bad, arm, 8); bad[7] ^= 0x10;
    Udp.queue_packet(bad, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlRejected == 1 && !runLogOpenPending, "ctl dispatch: a bad checksum is rejected and counted");
    rl68_build_ctl(bad, 3, 5u);
    Udp.queue_packet(bad, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlRejected == 2 && !runLogOpenPending, "ctl dispatch: an unknown command is rejected and counted");
    memcpy(bad, arm, 8); bad[0] = 0xB5;
    Udp.queue_packet(bad, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlRejected == 3 && !runLogOpenPending, "ctl dispatch: a bad sync at length 8 is rejected and counted");
    check(hilCtlAccepted == 0, "ctl dispatch: none of the bad frames was accepted");

    // Lengths 7 and 9 are not control frames at all: counters stay put.
    uint8_t nine[9] = {};
    memcpy(nine, arm, 8);
    Udp.queue_packet(arm, 7, RL68_HOST_IP, RL68_HOST_PORT);
    Udp.queue_packet(nine, 9, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlAccepted == 0 && hilCtlRejected == 3 && hilCtlForeign == 0 && !runLogOpenPending,
          "ctl dispatch: 7- and 9-byte packets never reach the control path");

    // Arm in State 2 is accepted by the dispatcher but refused by the arm rule.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    mainState = 2;
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlAccepted == 1 && !runLogOpenPending && runLogErr == RUNLOG_ERR_STATE,
          "ctl dispatch: an arm in State 2 is counted accepted and refused with RUNLOG_ERR_STATE");

    // Close: from the locked host closes an open Run log; from a foreign host it does not.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    runLogArm(LOG_TYPE_HILRUN, 0x77u);
    rl68_pass();
    check(logActive && logRunOwned && runLogIsHil, "ctl close (setup): an HL Run log is open");
    uint8_t closeF[8];
    rl68_build_ctl(closeF, HIL_CTL_CMD_CLOSE, 0u);
    Udp.queue_packet(closeF, 8, IPAddress(10, 9, 9, 9), 6000);
    receiveCommands();
    check(logActive && !logCloseRequested && hilCtlForeign == 1,
          "ctl close: a close from a foreign host does not close the log");
    Udp.queue_packet(closeF, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(!logActive && logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && hilCtlAccepted == 1,
          "ctl close: a close from the locked host requests the close with reason 7");

    // A ctl frame does not stop the drain: a Pi command queued behind it is still applied, and an
    // injection frame behind it is still accepted.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    uint32_t acc0 = hilFramesAccepted;
    uint8_t pi[22];
    build_plain_cmd_packet(pi, 1.5f, 0);
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    Udp.queue_packet(pi, 22, IPAddress(192, 168, 1, 50), 4000);
    rl68_queue_inject(9);
    receiveCommands();
    check(fabsf(v_setpoint - 1.5f) < 1e-6f, "ctl dispatch: a 22-byte Pi packet behind the ctl frame is still applied");
    check(hilFramesAccepted == acc0 + 1, "ctl dispatch: an injection frame behind the ctl frame is still accepted");
}

// The whole arm path through loop(): ctl frame -> pending -> HL file with the tag -> observed in the frame.
static void test_wq068_ctl_arm_through_loop_and_frame() {
    test_group("WQ-068 (HIL): ctl arm through loop() opens HL0001 with the tag; the observation frame reports it");
    rl68_idle();
    g_mock_millis = 61000u;   // a base no earlier HIL test used: hilSendTick() skips only an EQUAL millis
    networkUp = true;
    rl68_bind_host();
    uint8_t arm[8];
    rl68_build_ctl(arm, HIL_CTL_CMD_ARM, 0xCAFEF00Du);
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    rl68_queue_inject(2);
    rl68_pass();
    check(logActive && logRunOwned && runLogIsHil && std::string(logFileName) == "HL0001.BLG",
          "ctl loop: one pass opens HL0001.BLG (State 1)");
    const std::string* f = sd_file("HL0001.BLG");
    check(f && f->size() >= LOG_HDR_SIZE && sd_le<uint32_t>(*f, 28) == 0xCAFEF00Du && (uint8_t)(*f)[6] == LOG_TYPE_HILRUN,
          "ctl loop: the header carries the tag 0xCAFEF00D and type 0x20");

    // The 1 kHz observation frame after the open carries the Run-log state. (loop() also sends the
    // 58-byte telemetry on its 20 ms gate, which overwrites the capture, so the send is called directly.)
    g_mock_millis += 1;
    Udp.reset();
    hilSendTick();
    check(Udp.last_written.size() == HIL_OUTPUT_SIZE, "ctl loop (setup): the send tick produced a 65-byte observation frame");
    if (Udp.last_written.size() == HIL_OUTPUT_SIZE) {
        const uint8_t* o = Udp.last_written.data();
        check((o[44] & RUNLOG_F_ACTIVE) && (o[44] & RUNLOG_F_HIL) && (o[44] & RUNLOG_F_CARD),
              "ctl loop: byte 44 (rlog_flags) shows ACTIVE, HIL and CARD");
        check(o[45] == RUNLOG_ERR_NONE, "ctl loop: byte 45 (rlog_err) is 0");
        uint16_t idx = 0; memcpy(&idx, &o[46], 2);
        uint32_t tag = 0; memcpy(&tag, &o[60], 4);
        check(idx == 1 && tag == 0xCAFEF00Du, "ctl loop: bytes 46-47 hold file index 1 and bytes 60-63 the tag");
    }
}

// -- 7. link-age freeze ----------------------------------------------------------------------------

static void test_wq068_link_age_freeze_open_and_close() {
    test_group("WQ-068 (HIL): a Run-log open/close stall in State 1 cannot latch ERR_HIL_STALE or halt the motor output");
    // (a) Open stall of 300 ms (> HIL_ZERO_MS 250), host streaming.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    v_setpoint = 0.7f;                    // marker: haltMotorOutput() would zero it
    g_rl68_open_stall_ms = 300;
    g_sd_hook_open = rl68_hook_open;
    uint8_t arm[8];
    rl68_build_ctl(arm, HIL_CTL_CMD_ARM, 0x01020304u);
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    uint32_t t0 = g_mock_millis;
    rl68_pass();
    check(g_mock_millis - t0 >= 301u, "freeze open (setup): the 300 ms open stall advanced the clock (mechanism fired)");
    check(logActive && runLogOpenMs >= 300, "freeze open (setup): the Run log opened and measured the stall");
    rl68_queue_inject(5);                 // the host kept streaming during the stall
    rl68_pass();
    check(!hilStale && !hilZeroed, "freeze open: the pass after the stall sees a fresh link (no stale hold)");
    check(mainState == 1 && error_code == ERR_NONE && (fault_flags & FAULT_HIL_LINK) == 0,
          "freeze open: ERR_HIL_STALE is not latched");
    check(fabsf(v_setpoint - 0.7f) < 1e-6f, "freeze open: haltMotorOutput() was not called (v_setpoint marker kept)");

    // (b) Control: the SAME 300 ms gap with no Run log latches (the probe is sensitive).
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    v_setpoint = 0.7f;
    g_mock_millis += 300u;
    rl68_pass();
    check(error_code == ERR_HIL_STALE && mainState == 99,
          "freeze control: a plain 300 ms gap with the same state latches ERR_HIL_STALE");

    // (c) Close stall of 300 ms while streaming.
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    runLogArm(LOG_TYPE_HILRUN, 9u);
    rl68_queue_inject(2);
    rl68_pass();
    check(logActive && runLogIsHil, "freeze close (setup): HL log open");
    rl68_queue_inject(3);
    rl68_pass(5);
    v_setpoint = 0.7f;
    g_rl68_close_stall_ms = 300;
    g_sd_hook_close = rl68_hook_close;
    uint8_t closeF[8];
    rl68_build_ctl(closeF, HIL_CTL_CMD_CLOSE, 0u);
    Udp.queue_packet(closeF, 8, RL68_HOST_IP, RL68_HOST_PORT);
    uint32_t t1 = g_mock_millis;
    int guard = 0;
    while (logRunOwned && guard < 2000) {
        rl68_queue_inject((uint8_t)(10 + guard));
        rl68_pass();
        guard++;
        if (mainState == 99) break;
    }
    check(g_mock_millis - t1 >= 300u && runLogCloseMs >= 300 && runLogClosed,
          "freeze close (setup): the finish stalled 300 ms (mechanism fired) and completed");
    rl68_queue_inject(99);
    rl68_pass();
    check(mainState == 1 && error_code == ERR_NONE && !hilStale && !hilZeroed,
          "freeze close: no stale hold and no latch after a 300 ms finish stall");
    check(fabsf(v_setpoint - 0.7f) < 1e-6f, "freeze close: haltMotorOutput() was not called");

    // (d) A truly dead link still latches HIL_ZERO_MS after the stall (frames stop).
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    g_rl68_open_stall_ms = 300;
    g_sd_hook_open = rl68_hook_open;
    Udp.queue_packet(arm, 8, RL68_HOST_IP, RL68_HOST_PORT);
    rl68_pass();
    check(logActive && g_mock_millis >= 50000u + 301u, "dead link (setup): Run log opened with the 300 ms stall");
    int latchedAt = -1;
    for (int k = 1; k <= 400; k++) {
        rl68_pass();                           // no frames any more
        if (error_code == ERR_HIL_STALE) { latchedAt = k; break; }
    }
    check(latchedAt >= 248 && latchedAt <= 252,
          "dead link: ERR_HIL_STALE latches ~250 ms after the stall ends (not 0, not never)");
}
#endif   // HIL_SIM

#if !HIL_SIM
static void test_wq068_ctl_frame_dropped_in_non_hil_build() {
    test_group("WQ-068 (non-HIL build): the 8-byte control frame is dropped with no state change");
    rl68_idle();
    networkUp = true;
    uint8_t arm[8];
    rl68_build_ctl(arm, HIL_CTL_CMD_ARM, 0x12345678u);
    uint8_t pi[22];
    build_plain_cmd_packet(pi, 1.25f, 0);
    Udp.queue_packet(arm, 8);
    Udp.queue_packet(pi, 22);
    receiveCommands();
    check(!runLogOpenPending && runLogErr == RUNLOG_ERR_NONE && !logActive && g_sd_state.files.empty(),
          "non-HIL: an arm frame arms nothing and creates no file");
    check(hilCtlAccepted == 0 && hilCtlRejected == 0 && hilCtlForeign == 0,
          "non-HIL: the control-frame counters stay zero (dropped unread)");
    check(fabsf(v_setpoint - 1.25f) < 1e-6f, "non-HIL: the Pi command queued behind it is still applied");
    rl68_pass(3);
    check(!logActive && g_sd_state.files.empty(), "non-HIL: loop() passes afterwards still log nothing");
}
#endif

// -- 8. the extended observation frame -------------------------------------------------------------

static void test_wq068_obs_frame_head_is_the_captured_pre_wq068_packing() {
    test_group("WQ-068: observation frame bytes 0..16 equal the CAPTURED pre-WQ-068 18-byte packing");
    // Inputs: seq 0x33, state 2, switches 0x15, aux 0x0A, current -4.5 A, MDAC 0x1234 / 0xABCD, faults
    // 0x8001, mppt count 0x1C, error 0x42. The pre-WQ-068 packer wrote these 17 bytes then 0xE1 at byte 17
    // (XOR of bytes 1..16, derived by hand and re-derived with an independent XOR, both 0xE1).
    const uint8_t golden[17] = {0xB6, 0x33, 0x02, 0x15, 0x0A, 0x00, 0x00, 0x90, 0xC0,
                                0x34, 0x12, 0xCD, 0xAB, 0x01, 0x80, 0x1C, 0x42};
    uint8_t oldChecksum = 0;
    for (int i = 1; i < 17; i++) oldChecksum ^= golden[i];
    check(oldChecksum == 0xE1, "captured literal: the old byte-17 checksum of these inputs is 0xE1");

    uint8_t buf[HIL_OUTPUT_SIZE];
    memset(buf, 0xEE, sizeof(buf));
    hilPackOutputFrame(buf, 0x33, 2, 0x15, 0x0A, -4.5f, 0x1234, 0xABCD, 0x8001, 0x1C, 0x42);
    check(memcmp(buf, golden, 17) == 0, "legacy wrapper: bytes 0..16 equal the captured literal");

    HilObsTail t;
    memset(&t, 0, sizeof(t));
    t.board_us = 0x01020304u; t.rlog_tag = 0xFFFFFFFFu; t.ff_bits = 0xFF;
    uint8_t buf2[HIL_OUTPUT_SIZE];
    hilPackOutputFrameExt(buf2, 0x33, 2, 0x15, 0x0A, -4.5f, 0x1234, 0xABCD, 0x8001, 0x1C, 0x42, t);
    check(memcmp(buf2, golden, 17) == 0, "Ext packer: bytes 0..16 equal the captured literal with a loaded tail");

    // Zero-tail wrapper: bytes 17..63 are zero and the checksum covers 1..63.
    bool zeros = true;
    for (int i = 17; i < 64; i++) if (buf[i] != 0) zeros = false;
    check(zeros, "legacy wrapper: the tail (bytes 17..63) is all zero");
    check(buf[64] == xor_checksum_span(buf, 1, 64) && buf[64] == oldChecksum,
          "legacy wrapper: with a zero tail the byte-64 checksum equals the old 1..16 XOR (0xE1)");
}

static void test_wq068_obs_frame_tail_offsets() {
    test_group("WQ-068: observation frame tail: every field at its literal offset, checksum at 64 over 1..63");
    HilObsTail t;
    memset(&t, 0, sizeof(t));
    t.board_us             = 0x12345678u;
    t.loop_period_last_us  = 0x0123;
    t.loop_period_max_us   = 0x0456;
    t.loop_seq             = 0x7E;
    t.drive_tick_seq       = 0xA5;
    t.drive_tick_last_us   = 0x0789;
    t.ff_ph_err            = -0.25f;
    t.ff_x_read            = 100.25f;
    t.ff_frame             = 0x0ABC;
    t.ff_bits              = 0x1F;
    t.la_rx_count          = 0x01020304u;
    t.rlog_flags           = 0x79;
    t.rlog_err             = 3;
    t.rlog_file_idx        = 0x0BCD;
    t.rlog_records         = 0xAABBCCDDu;
    t.rlog_dropped         = 0x11223344u;
    t.rlog_open_ms         = 0x1357;
    t.rlog_close_ms        = 0x2468;
    t.rlog_tag             = 0xDEADBEEFu;

    uint8_t buf[HIL_OUTPUT_SIZE];
    memset(buf, 0, sizeof(buf));
    hilPackOutputFrameExt(buf, 0x33, 2, 0x15, 0x0A, -4.5f, 0x1234, 0xABCD, 0x8001, 0x1C, 0x42, t);

    // Expected bytes built independently at the offsets of docs/HIL_MODE.md / the .ino frame table.
    uint8_t e[65];
    memset(e, 0, sizeof(e));
    rl68_w32(e, 17, 0x12345678u);
    rl68_w16(e, 21, 0x0123);
    rl68_w16(e, 23, 0x0456);
    e[25] = 0x7E;
    e[26] = 0xA5;
    rl68_w16(e, 27, 0x0789);
    rl68_wf (e, 29, -0.25f);
    rl68_wf (e, 33, 100.25f);
    rl68_w16(e, 37, 0x0ABC);
    e[39] = 0x1F;
    rl68_w32(e, 40, 0x01020304u);
    e[44] = 0x79;
    e[45] = 3;
    rl68_w16(e, 46, 0x0BCD);
    rl68_w32(e, 48, 0xAABBCCDDu);
    rl68_w32(e, 52, 0x11223344u);
    rl68_w16(e, 56, 0x1357);
    rl68_w16(e, 58, 0x2468);
    rl68_w32(e, 60, 0xDEADBEEFu);
    check(HIL_OUTPUT_SIZE == 65 && HIL_OUTPUT_SIZE_V25 == 18, "tail: the frame is 65 bytes (the pre-WQ-068 size is 18)");
    check(memcmp(&buf[17], &e[17], 47) == 0, "tail: bytes 17..63 equal the independently built layout");
    const char* names[] = {"board_us@17", "loop_last@21", "loop_max@23", "loop_seq@25", "drive_tick_seq@26",
                           "drive_tick_last@27", "ff_ph_err@29", "ff_x_read@33", "ff_frame@37", "ff_bits@39",
                           "la_rx_count@40", "rlog_flags@44", "rlog_err@45", "rlog_file_idx@46",
                           "rlog_records@48", "rlog_dropped@52", "rlog_open_ms@56", "rlog_close_ms@58",
                           "rlog_tag@60"};
    const int offs[19] = {17, 21, 23, 25, 26, 27, 29, 33, 37, 39, 40, 44, 45, 46, 48, 52, 56, 58, 60};
    const int lens[19] = {4, 2, 2, 1, 1, 2, 4, 4, 2, 1, 4, 1, 1, 2, 4, 4, 2, 2, 4};
    for (int i = 0; i < 19; i++) {
        char msg[96];
        snprintf(msg, sizeof(msg), "tail: field %s", names[i]);
        check(memcmp(&buf[offs[i]], &e[offs[i]], (size_t)lens[i]) == 0, msg);
    }
    check(buf[64] == xor_checksum_span(buf, 1, 64), "tail: the checksum at 64 is the XOR of bytes 1..63");
    // Every tail byte is covered: flipping one input bit changes the checksum.
    HilObsTail t2 = t;
    t2.rlog_tag ^= 0x00000100u;
    uint8_t buf2[HIL_OUTPUT_SIZE];
    hilPackOutputFrameExt(buf2, 0x33, 2, 0x15, 0x0A, -4.5f, 0x1234, 0xABCD, 0x8001, 0x1C, 0x42, t2);
    check(buf2[64] != buf[64], "tail: a change in the last tail field changes the checksum");
    t2 = t; t2.board_us ^= 1u;
    hilPackOutputFrameExt(buf2, 0x33, 2, 0x15, 0x0A, -4.5f, 0x1234, 0xABCD, 0x8001, 0x1C, 0x42, t2);
    check(buf2[64] != buf[64], "tail: a change in the first tail field changes the checksum");
}

static void test_wq068_fill_obs_tail_reads_the_right_globals() {
    test_group("WQ-068: hilFillObsTail() copies each global to its field");
    reset_test_state();
    g_mock_micros = 0x00ABCDEFu;
    loopPeriodLast_us          = 291;
    loopPeriodMaxSinceFrame_us = 1110;
    loopSeq                    = 0x7E;
    driveTickSeq               = 0x000001A5u;      // the low byte (0xA5) goes on the wire
    driveTickLast_us           = 1929;
    driveFf_phErr              = -0.25f;
    driveFf_x                  = 100.75f;
    driveFf_xInc               = 0.5f;
    driveFf_frame              = 2748;
    driveFfPathLast  = true;
    driveFfEnable    = true;
    driveFfLa_seen   = true;
    driveFfLa_laSeen = true;
    piLaPacketsAccepted = 0x01020304u;
    runLogOpenPending  = true;
    runLogClosePending = true;
    runLogClosed       = true;
    runLogIsHil        = true;
    sdAvailable        = true;
    runLogErr          = RUNLOG_ERR_OPEN;
    runLogFileIdx      = 0x0BCD;
    runLogLastRecords  = 0xAABBCCDDu;
    runLogLastDropped  = 0x11223344u;
    runLogOpenMs       = 0x1357;
    runLogCloseMs      = 0x2468;
    runLogTag          = 0xDEADBEEFu;

    HilObsTail t;
    hilFillObsTail(t);
    check(t.board_us == 0x00ABCDEFu, "fill: board_us is micros()");
    check(t.loop_period_last_us == 291 && t.loop_period_max_us == 1110 && t.loop_seq == 0x7E,
          "fill: loop period last / frame-local max / loopSeq");
    check(t.drive_tick_seq == 0xA5 && t.drive_tick_last_us == 1929, "fill: drive tick seq (low byte) and last interval");
    check(t.ff_ph_err == -0.25f && t.ff_x_read == 100.25f && t.ff_frame == 2748,
          "fill: ff_ph_err, ff_x_read = driveFf_x - driveFf_xInc, ff_frame");
    check(USE_DRIVE_FEEDFORWARD == 1 && DRIVE_FF_PROTOTYPE == 0, "fill (setup): this build has FFL-18 on and no prototype");
    check(t.ff_bits == 0x1F, "fill: ff_bits = path | enable | la_seen | la_laSeen | USE_DRIVE_FEEDFORWARD (0x1F)");
    check(t.la_rx_count == 0x01020304u, "fill: la_rx_count is piLaPacketsAccepted");
    check(t.rlog_flags == (RUNLOG_F_PENDING | RUNLOG_F_CLOSE_DEFER | RUNLOG_F_CARD | RUNLOG_F_CLOSED | RUNLOG_F_HIL) &&
          t.rlog_flags == 0x79,
          "fill: rlog_flags = PENDING | CLOSE_DEFER | CARD | CLOSED | HIL = 0x79");
    check(t.rlog_err == RUNLOG_ERR_OPEN && t.rlog_file_idx == 0x0BCD && t.rlog_open_ms == 0x1357 &&
          t.rlog_close_ms == 0x2468 && t.rlog_tag == 0xDEADBEEFu,
          "fill: rlog_err, file index, open/close ms and tag");
    check(t.rlog_records == 0xAABBCCDDu && t.rlog_dropped == 0x11223344u,
          "fill: with no file open, records/dropped are the kept final counts");

    // With an active Run log the live counters are reported instead.
    rl68_idle();
    rl68_key_arm();
    rl68_pass(20);
    hilFillObsTail(t);
    check(t.rlog_records == logRecordsWritten && t.rlog_dropped == logDroppedCount && (t.rlog_flags & RUNLOG_F_ACTIVE),
          "fill: with a Run log open, records/dropped are the live counters");
}

static void test_wq068_frame_local_loop_max_is_independent() {
    test_group("WQ-068: the frame-local loop max and the BLG take do not consume each other");
    reset_test_state();
    loopStatsOnLoopStart(1000u);
    loopStatsOnLoopStart(1000u + 3000u);        // period 3000
    check(loopPeriodMaxSinceRecord_us == 3000 && loopPeriodMaxSinceFrame_us == 3000,
          "independence (setup): one 3000 us period reached both windows");

    // Direction 1: the frame take does not touch the BLG window.
    HilObsTail t;
    hilFillObsTail(t);
    check(t.loop_period_max_us == 3000 && loopPeriodMaxSinceFrame_us == 0,
          "independence: the frame take reports 3000 and clears only the frame window");
    check(loopPeriodMaxSinceRecord_us == 3000, "independence: the BLG window still holds 3000 after a frame take");
    check(loopStatsTakeMaxForRecord() == 3000, "independence: the BLG take still returns 3000");

    // Direction 2: the BLG take does not touch the frame window.
    loopStatsOnLoopStart(1000u + 3000u + 5000u);   // period 5000
    check(loopPeriodMaxSinceRecord_us == 5000 && loopPeriodMaxSinceFrame_us == 5000,
          "independence (setup 2): a 5000 us period reached both windows again");
    check(loopStatsTakeMaxForRecord() == 5000, "independence: the BLG take returns 5000");
    check(loopPeriodMaxSinceFrame_us == 5000, "independence: the frame window still holds 5000 after a BLG take");
    hilFillObsTail(t);
    check(t.loop_period_max_us == 5000, "independence: the next frame reports 5000");
    hilFillObsTail(t);
    check(t.loop_period_max_us == 0, "independence: the frame window restarted (second frame reports 0)");

    // The frame window is a max (not a last): a smaller later period does not lower it.
    resetLoopPeriodStats();
    loopStatsOnLoopStart(100000u);
    loopStatsOnLoopStart(100000u + 4000u);
    loopStatsOnLoopStart(100000u + 4000u + 1136u);
    hilFillObsTail(t);
    check(t.loop_period_max_us == 4000 && t.loop_period_last_us == 1136,
          "independence: frame max 4000 and last 1136 (max is held, last is current)");
    // resetLoopPeriodStats() clears the frame window too.
    loopStatsOnLoopStart(200000u);
    loopStatsOnLoopStart(200000u + 800u);
    resetLoopPeriodStats();
    check(loopPeriodMaxSinceFrame_us == 0, "independence: resetLoopPeriodStats() clears the frame window");
}

static void test_wq068_la_packet_counter() {
    test_group("WQ-068: piLaPacketsAccepted counts only checksum-valid 33-byte packets");
    reset_test_state();
    mainState = 1;
    networkUp = true;
    uint8_t la[33], pi[22];
    build_la_cmd_packet(la, 1.0f, 0.5f, 0.0f, 0, 2, 100, 1.1f, 1.2f);
    Udp.queue_packet(la, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 1, "la counter: one valid 33-byte packet counts 1");
    Udp.queue_packet(la, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 2, "la counter: a second valid 33-byte packet counts 2");

    build_plain_cmd_packet(pi, 1.0f, 0);
    Udp.queue_packet(pi, 22);
    receiveCommands();
    check(piLaPacketsAccepted == 2, "la counter: a valid 22-byte packet does not count");

    uint8_t bad[33];
    memcpy(bad, la, 33); bad[32] ^= 0x01;
    Udp.queue_packet(bad, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 2, "la counter: a 33-byte packet with a bad checksum does not count");
    memcpy(bad, la, 33); bad[10] ^= 0x40;          // payload flip, stale checksum
    Udp.queue_packet(bad, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 2, "la counter: a 33-byte packet with a corrupted payload does not count");
    memcpy(bad, la, 33); bad[0] = 0xBA;            // wrong sync, checksum intact
    Udp.queue_packet(bad, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 2, "la counter: a 33-byte packet with the wrong sync does not count");

    Udp.queue_packet(la, 33);
    receiveCommands();
    check(piLaPacketsAccepted == 3, "la counter: the next valid 33-byte packet counts again (3)");
    // Reported on the wire at offset 40.
    HilObsTail t;
    hilFillObsTail(t);
    check(t.la_rx_count == 3, "la counter: the observation tail reports it");
}

#if HIL_SIM
static void test_wq068_hil_send_tick_is_65_bytes_with_live_tail() {
    test_group("WQ-068 (HIL): hilSendTick() sends the 65-byte frame with the live tail and a valid checksum");
    reset_test_state();
    networkUp = true;
    rl68_bind_host();
    mainState = 1;
    loopPeriodLast_us = 1136;
    loopSeq = 0x21;
    driveTickSeq = 0x00000042u;
    piLaPacketsAccepted = 5;
    g_mock_micros = 0x00ABCDEFu;
    g_mock_millis = 9000000UL;
    Udp.reset();
    hilSendTick();
    check(Udp.last_written.size() == 65, "send tick: exactly 65 bytes on the wire");
    if (Udp.last_written.size() == 65) {
        const uint8_t* o = Udp.last_written.data();
        uint32_t us = 0; memcpy(&us, &o[17], 4);
        uint16_t last = 0; memcpy(&last, &o[21], 2);
        uint32_t la = 0; memcpy(&la, &o[40], 4);
        check(us == 0x00ABCDEFu && last == 1136 && o[25] == 0x21 && o[26] == 0x42 && la == 5,
              "send tick: board_us, loop period, loop_seq, drive_tick_seq and la_rx_count are the live values");
        check(o[64] == xor_checksum_span(o, 1, 64), "send tick: checksum at 64 over 1..63");
        check(o[0] == HIL_SYNC_OUTPUT, "send tick: sync 0xB6 still leads the frame");
    }
    // The send consumed the frame-local max only.
    loopPeriodMaxSinceRecord_us = 2222;
    loopPeriodMaxSinceFrame_us  = 2222;
    g_mock_millis += 1;
    Udp.reset();
    hilSendTick();
    check(loopPeriodMaxSinceFrame_us == 0 && loopPeriodMaxSinceRecord_us == 2222,
          "send tick: a send clears the frame window and leaves the BLG window alone");
}
#endif

// -- 9. review fixes L2 / L3 / L4 ------------------------------------------------------------------

static void test_wq068_l2_arm_waits_for_a_closing_log() {
    test_group("WQ-068 L2: an Idle arm stays pending while another log is open or closing, then opens");

    // (a) A State-98 manual log closing after 'Q' with records still in the ring.
    reset_test_state();
    mainState     = 98;
    g_mock_millis = 50000u;
    g_mock_micros = 50000000u;
    k_start_manual();
    g_sd_state.busy_ticks = 1000000;             // stalled card: the ring cannot drain
    rl68_pass(5);
    check(logActive && logManualActive && logRingCount >= 5, "L2a (setup): a manual log holds >= 5 undrained records");
    const uint32_t manualRecs = logRecordCount;
    logRequestClose(LOG_CLOSE_Q);
    mainState = 1;
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
    runLogArm(LOG_TYPE_RUN, 0u);
    rl68_pass(3);
    check(runLogOpenPending && (runLogFlags() & RUNLOG_F_PENDING) && !logRunOwned,
          "L2a: the arm stays pending while the manual log is still closing");
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0 && sd_file("RL0001.BLG") == nullptr &&
          sd_file("RL0002.BLG") == nullptr,
          "L2a: the manual file was not cut short and no Run log file exists yet");
    g_sd_state.busy_ticks = 0;
    int guard = 0;
    while (!logRunOwned && guard < 200) { rl68_pass(); guard++; }
    check(logRunOwned && logActive && !runLogOpenPending && std::string(logFileName) == "RL0002.BLG",
          "L2a: after the manual file finished the arm opened RL0002.BLG (shared counter)");
    const std::string* ml = sd_file("ML0001.BLG");
    check(ml != nullptr && rl68_records_in(*ml) == manualRecs && rl68_trailer_reason(*ml) == LOG_CLOSE_Q,
          "L2a: ML0001.BLG ends with its own trailer (reason Q) and holds every record it sampled");
    check(runLogErr == RUNLOG_ERR_NONE, "L2a: no error was raised by the wait");

    // (b) A previous Run log closing with a stalled ring, then an immediate re-arm ('L' 'L').
    rl68_idle();
    rl68_key_arm();
    g_sd_state.busy_ticks = 1000000;
    rl68_pass(6);
    const uint32_t runRecs = logRecordCount;
    Serial.rx_queue.push('L');                   // close (stalled: stays closing)
    rl68_pass();
    check(!logActive && logCloseRequested && logRunOwned, "L2b (setup): the Run log is closing with records pending");
    Serial.rx_queue.push('L');                   // arm again while it is closing
    rl68_pass();
    check(runLogOpenPending && logFile.isOpen() && g_sd_state.truncate_calls == 0,
          "L2b: the second arm stays pending; the first file is not finished early");
    g_sd_state.busy_ticks = 0;
    guard = 0;
    while (!(logRunOwned && logActive) && guard < 400) { rl68_pass(); guard++; }
    check(logActive && logRunOwned && std::string(logFileName) == "RL0002.BLG",
          "L2b: the arm opened RL0002.BLG on the first pass after the first file finished");
    const std::string* r1 = sd_file("RL0001.BLG");
    check(r1 != nullptr && rl68_trailer_reason(*r1) == LOG_CLOSE_DISARM && rl68_records_in(*r1) == runRecs,
          "L2b: RL0001.BLG ends with its own trailer (reason 7) and every sampled record");
}

static void test_wq068_l3_refusal_keeps_a_standing_error() {
    test_group("WQ-068 L3: a refused arm in State 2/99 does not overwrite a standing OPEN / NO_CARD error");
    reset_test_state();
    g_sd_state.card_present = false;
    mainState = 1;
    runLogArm(LOG_TYPE_RUN, 0u);
    runLogTick();
    check(runLogErr == RUNLOG_ERR_NO_CARD, "L3 (setup): a cardless open left RUNLOG_ERR_NO_CARD");
    mainState = 2;
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogErr == RUNLOG_ERR_NO_CARD && !runLogOpenPending, "L3: an arm refused in State 2 keeps NO_CARD");
    mainState = 99;
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogErr == RUNLOG_ERR_NO_CARD, "L3: an arm refused in State 99 keeps NO_CARD");

    reset_test_state();
    g_sd_state.fail_next_open = true;
    mainState = 1;
    runLogArm(LOG_TYPE_RUN, 0u);
    runLogTick();
    check(runLogErr == RUNLOG_ERR_OPEN, "L3 (setup): a failed open left RUNLOG_ERR_OPEN");
    mainState = 2;
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogErr == RUNLOG_ERR_OPEN, "L3: an arm refused in State 2 keeps OPEN");
    // With no standing error the refusal is still recorded (unchanged behaviour).
    reset_test_state();
    mainState = 2;
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogErr == RUNLOG_ERR_STATE, "L3: with no standing error the refusal records RUNLOG_ERR_STATE");
}

#if HIL_SIM
static void test_wq068_l4_warm_reset_drops_run_log_requests() {
    test_group("WQ-068 L4 (HIL): hilWarmReset() clears the Run-log ownership and requests, keeps the last-log record");
    reset_test_state();
    logRunOwned        = true;
    runLogOpenPending  = true;
    runLogClosePending = true;
    runLogErr          = RUNLOG_ERR_IO;
    runLogFileIdx      = 7;
    runLogLastRecords  = 1234;
    hilWarmReset();
    check(!logRunOwned && !runLogOpenPending && !runLogClosePending,
          "L4: logRunOwned, runLogOpenPending and runLogClosePending are false after the warm reset");
    check(runLogErr == RUNLOG_ERR_IO && runLogFileIdx == 7 && runLogLastRecords == 1234,
          "L4: the last Run log's error, file index and counts are kept");
}
#endif

// -- 10. round 2: MED-3 State-3 close, the no-card end, 'L' cancel, K guards, profile start -------

static void test_wq068_r2_disarm_in_state_3_defers_to_idle() {
    test_group("WQ-068 round 2 (MED-3): a close received in State 3 (Finish) is deferred to Idle (reason 7)");
    rl68_idle();
    rl68_key_arm();
    rl68_pass(3);
    changeToRun = true;
    rl68_pass();
    rl68_pass(4);
    check(mainState == 2, "State 3 close (setup): in Run");
    changeToFin = true;
    rl68_pass();
    check(mainState == 3, "State 3 close (setup): State 3 reached, doState3 not yet run");
    const uint32_t before = logRecordCount;
    runLogDisarm();
    check(runLogClosePending && logActive && !logCloseRequested && logRunOwned,
          "State 3 close: runLogDisarm() defers; the log stays active, no close is requested");
    g_mock_micros += 1000u;
    runLogTick();                                   // still State 3: no close, one more sample
    check(logActive && !logCloseRequested && runLogClosePending && logRecordCount == before + 1,
          "State 3 close: runLogTick() in State 3 neither closes nor stops sampling (one more record)");
    check(g_sd_state.truncate_calls == 0 && logFile.isOpen(), "State 3 close: nothing finished in State 3");
    rl68_pass_nodrain();                            // doState3 -> State 1, then the deferred close
    check(mainState == 1 && logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && !runLogClosePending,
          "State 3 close: the first pass in Idle requests the close with reason 7");
    rl68_drain_loop();
    const std::string* f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == 7 && !logFile.isOpen() && g_sd_state.truncate_calls == 1,
          "State 3 close: the file closes after Idle is reached, trailer reason 7");
}

#if HIL_SIM
static void test_wq068_r2_ctl_close_in_state_3_defers_to_idle() {
    test_group("WQ-068 round 2 (MED-3, HIL): a close control frame received in State 3 is deferred to Idle");
    rl68_idle();
    networkUp = true;
    rl68_bind_host();
    runLogArm(LOG_TYPE_HILRUN, 0x55u);
    rl68_queue_inject(2);
    rl68_pass();
    check(logActive && runLogIsHil, "State 3 ctl close (setup): HL Run log open");
    mainState = 3;                                  // as if Finish had been entered
    const uint32_t before = logRecordCount;
    uint8_t closeF[8];
    rl68_build_ctl(closeF, HIL_CTL_CMD_CLOSE, 0u);
    Udp.queue_packet(closeF, 8, RL68_HOST_IP, RL68_HOST_PORT);
    receiveCommands();
    check(hilCtlAccepted == 1 && runLogClosePending && logActive && !logCloseRequested,
          "State 3 ctl close: accepted and deferred; the log stays active");
    g_mock_micros += 1000u;
    runLogTick();
    check(logActive && logRecordCount == before + 1 && g_sd_state.truncate_calls == 0,
          "State 3 ctl close: still sampling in State 3, nothing finished");
    mainState = 1;
    g_mock_micros += 1000u;
    runLogTick();
    check(logCloseRequested && logCloseReason == LOG_CLOSE_DISARM && !runLogClosePending,
          "State 3 ctl close: the first Idle pass requests the close with reason 7");
}
#endif

static void test_wq068_r2_no_card_end_publishes_the_close() {
    test_group("WQ-068 round 2: the !sdAvailable end of a Run log sets CLOSED, the final counts and RUNLOG_ERR_IO");
    rl68_idle();
    rl68_key_arm();
    rl68_pass(8);
    const uint32_t written = logRecordsWritten;
    check(logRunOwned && logActive && written > 0, "no-card end (setup): a Run log with records written");
    sdAvailable = false;                            // the card is gone
    logDrainTick();
    check(!logRunOwned && !logActive && !logCloseRequested, "no-card end: the log is ended and ownership cleared");
    check(runLogClosed && (runLogFlags() & RUNLOG_F_CLOSED), "no-card end: runLogClosed set, the CLOSED flag shows");
    check(runLogErr == RUNLOG_ERR_IO, "no-card end: runLogErr is RUNLOG_ERR_IO");
    check(runLogLastRecords == written, "no-card end: the final record count is kept");
    HilObsTail t;
    hilFillObsTail(t);
    check(t.rlog_records == written && (t.rlog_flags & RUNLOG_F_CLOSED) && !(t.rlog_flags & RUNLOG_F_ACTIVE),
          "no-card end: the observation tail reports it");
    // A manual log's no-card end does not touch the Run-log state.
    reset_test_state();
    mainState = 98;
    k_start_manual();
    sdAvailable = false;
    logDrainTick();
    check(!runLogClosed && runLogErr == RUNLOG_ERR_NONE && !logManualActive,
          "no-card end: a manual log ends without touching the Run-log state");
}

static void test_wq068_r2_l_key_cancels_a_pending_arm() {
    test_group("WQ-068 round 2: 'L' with an arm pending cancels it (no re-arm, no open on the next pass)");
    rl68_idle();
    runLogArm(LOG_TYPE_RUN, 0u);
    check(runLogOpenPending, "'L' cancel (setup): an arm is pending");
    Serial.tx_clear();
    Serial.rx_queue.push('L');
    rl68_pass();
    check(!runLogOpenPending && !logActive && g_sd_state.files.empty(),
          "'L' cancel: the pending arm is cancelled and nothing opened on that pass");
    check(Serial.tx_contains("pending arm cancelled") && !Serial.tx_contains("Run log: armed"),
          "'L' cancel: the cancel line is printed, not the armed line");
    rl68_pass(3);
    check(!runLogOpenPending && !logActive && g_sd_state.files.empty(),
          "'L' cancel: no later pass opens anything");
    // 'L' again with nothing pending arms as before.
    rl68_key_arm();
    check(logActive && logRunOwned, "'L' cancel: a further 'L' arms normally");
}

// Open a Run log with undrained records, enter State 98 ('T'): the Run log is closing (reason 8).
static void rl68_run_log_closing_in_state_98() {
    rl68_idle();
    rl68_key_arm();
    g_sd_state.busy_ticks = 1000000;                // stalled card: the ring keeps its records
    rl68_pass(6);
    Serial.rx_queue.push('T');
    rl68_pass_nodrain();
}

static void test_wq068_r2_k_commands_refused_while_the_run_log_closes() {
    test_group("WQ-068 round 2: 'K 1' and 'K 0' are refused while the Run log owns the logger");
    rl68_run_log_closing_in_state_98();
    check(mainState == 98 && logCloseRequested && logRunOwned && logCloseReason == LOG_CLOSE_TEST_ENTRY,
          "K guards (setup): State 98 with the Run log closing (reason 8)");
    Serial.tx_clear();
    k_send(" 1");
    check(Serial.tx_contains("Run log is still closing"), "'K 1': refused with the Run-log text");
    check(!logManualActive && logRunOwned && sd_file("ML0001.BLG") == nullptr && sd_file("ML0002.BLG") == nullptr,
          "'K 1': logManualActive stays false and no manual file is created");
    Serial.tx_clear();
    k_send(" 0");
    check(Serial.tx_contains("the running log is the Run log"), "'K 0': refused with the Run-log text");
    check(logRunOwned && !logManualActive, "'K 0': the Run log is untouched");
    // The status line names the owner.
    Serial.tx_clear();
    printSdStatus();
    check(Serial.tx_contains("Run log"), "'K': the status names the Run log as the owner");
}

static void test_wq068_r2_state98_profile_start_does_not_cut_the_run_log() {
    test_group("WQ-068 round 2: a State-98 profile start while a Run log drains is not logged and does not finish it");
    // (a) 'R' (power-share profile)
    rl68_run_log_closing_in_state_98();
    const uint32_t recs = logRecordCount;
    const uint32_t ring0 = logRingCount;
    check(ring0 >= 5 && ring0 <= recs, "profile start (setup): the Run log holds records undrained");
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
    setManualMotorCurrent(3.0f);
    Serial.tx_clear();
    Serial.rx_queue.push('R');
    doState98();
    check(powerShareProfileActive, "profile start 'R': the profile itself runs");
    check(Serial.tx_contains("Run log still closing"), "profile start 'R': the log is refused with the Run-log text");
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0 && logRunOwned && logRingCount == ring0 &&
          sd_file("PS0002.BLG") == nullptr && sd_file("PS0001.BLG") == nullptr,
          "profile start 'R': the Run log was not finished, its ring is intact, no PS file exists");
    check(!logActive && !logManualActive, "profile start 'R': the profile runs unlogged");
    g_sd_state.busy_ticks = 0;
    sd_drain_until_closed();
    const std::string* f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == LOG_CLOSE_TEST_ENTRY && rl68_records_in(*f) == recs,
          "profile start 'R': the Run log ends through the drain, trailer reason 8, no record lost");

    // (b) 'T' (trapezoid)
    rl68_run_log_closing_in_state_98();
    const uint32_t recs2 = logRecordCount;
    const uint32_t ring0b = logRingCount;
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
    Serial.tx_clear();
    Serial.rx_queue.push('T');
    doState98();
    g_mock_millis += 1000;
    feed_serial_line(" 5 0 100");
    check(trapProfileActive, "profile start 'T': the trapezoid itself runs");
    check(Serial.tx_contains("Run log still closing") && logFile.isOpen() && g_sd_state.truncate_calls == 0 &&
          logRingCount == ring0b && sd_file("TP0002.BLG") == nullptr && sd_file("TP0001.BLG") == nullptr,
          "profile start 'T': refused for logging, the Run log intact, no TP file");
    g_sd_state.busy_ticks = 0;
    sd_drain_until_closed();
    f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == LOG_CLOSE_TEST_ENTRY && rl68_records_in(*f) == recs2,
          "profile start 'T': the Run log ends with reason 8 and every record");

    // (c) unchanged: a State-98 open with NO Run log still logs
    reset_test_state();
    mainState = 98;
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
    setManualMotorCurrent(3.0f);
    Serial.rx_queue.push('R');
    doState98();
    check(logActive && !logRunOwned && std::string(logFileName) == "PS0001.BLG",
          "no Run log: a State-98 profile start still opens PS0001.BLG (unchanged)");
}
