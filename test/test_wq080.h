// test_wq080.h -- WQ-080 Run Log Preallocation: no SD write extends a log file past its 64 MiB
// preallocation; the sampler stops at LOG_PREALLOC_MAX_RECORDS and the file closes with
// LOG_CLOSE_PREALLOC_FULL (9); a failed preAllocate() refuses the log (D-150).
//
// Included by test_main.cpp (single translation unit) AFTER test_wq068.h, whose helpers it reuses
// (rl68_idle(), rl68_key_arm(), rl68_pass(), rl68_trailer_reason()), and k_start_manual().
//
// Builds: every test here runs in the production, bench and HIL builds (main() calls them outside
// any #if). They use only the Run-log key path ('L' in State 1), the State-98 'K 1' path and
// direct logSampleTick() / runLogTick() / logDrainTick() calls, all compiled in every build.
//
// New globals (review round): logPreallocMaxRecords, runLogCapAckPending and runLogFullBeforeRun;
// reset_test_state() restores them to their boot values. The mock's new fields (prealloc_of,
// writes_past_prealloc, prealloc_calls, fail_next_prealloc, remove_calls) are cleared by
// MockSdState::reset(), which reset_test_state() already calls.
//
// Traps:
//   * Captured literals: the 64 MiB size, the 390166-record cap and the reason code 9 are typed
//     here as numbers, not re-derived from the firmware macros.
//   * The "no write extends the file" probe (g_sd_state.writes_past_prealloc) is shown to FIRE on
//     a write past a reservation before it is trusted to read 0 (test 1).
//   * The cap tests run the REAL record count (390166 samples, ~67 MB of captured bytes) through
//     the real sampler and drain, so the end offset is the one the card would see.

#pragma once

static const uint32_t WQ080_PREALLOC_BYTES = 67108864u;   // 64 MiB
static const uint32_t WQ080_CAP_RECORDS    = 390166u;     // (67108864 - 32 - 172) / 172

// -- 1. constants and the mock probe ---------------------------------------------------------------

static void test_wq080_constants_and_probe() {
    test_group("WQ-080: 64 MiB preallocation, the 390166-record cap, reason 9, and the extension probe");
    check(LOG_PREALLOC_BYTES == WQ080_PREALLOC_BYTES, "constants: LOG_PREALLOC_BYTES is 64 MiB (67108864)");
    check(LOG_PREALLOC_MAX_RECORDS == WQ080_CAP_RECORDS,
          "constants: LOG_PREALLOC_MAX_RECORDS is 390166");
    check(32u + WQ080_CAP_RECORDS * 172u + 172u <= WQ080_PREALLOC_BYTES &&
              32u + (WQ080_CAP_RECORDS + 1u) * 172u + 172u > WQ080_PREALLOC_BYTES,
          "constants: header + 390166 records + trailer fit 64 MiB (67108756 B); one record more does not");
    // Coverage of the 350 s FTP-75 Run log at the measured rates (docs/loop_period_measurement.md).
    check(WQ080_CAP_RECORDS / 854u >= 350u && WQ080_CAP_RECORDS / 1000u >= 350u,
          "constants: the cap covers 350 s at 854 records/s (456 s) and at 1000 records/s (390 s)");
    check(LOG_CLOSE_PREALLOC_FULL == 9 && LOG_CLOSE_TEST_ENTRY == 8,
          "constants: LOG_CLOSE_PREALLOC_FULL is 9, the next free trailer reason after 8");

    // The probe fires: a file opened without a reservation counts every write as an extension, and
    // a write that ends past a reservation counts once.
    reset_test_state();
    FsFile f = sd.open("PROBE.BIN", O_WRITE | O_CREAT);
    uint8_t buf[16] = {0};
    f.write(buf, sizeof(buf));
    check(g_sd_state.writes_past_prealloc == 1, "probe: a write to an unreserved file counts as an extension");
    reset_test_state();
    f = sd.open("PROBE.BIN", O_WRITE | O_CREAT);
    check(f.preAllocate(20u), "probe (setup): reserve 20 B");
    f.write(buf, 16);
    check(g_sd_state.writes_past_prealloc == 0, "probe: a write ending at 16 of 20 B does not count");
    f.write(buf, 4);
    check(g_sd_state.writes_past_prealloc == 0, "probe: a write ending exactly at 20 of 20 B does not count");
    f.write(buf, 1);
    check(g_sd_state.writes_past_prealloc == 1, "probe: a write ending at 21 of 20 B counts once");
    f.close();
    reset_test_state();
}

// -- 2. a Run log that reaches the cap in State 2 ---------------------------------------------------

static void test_wq080_run_log_cap_in_run() {
    test_group("WQ-080: a Run log that reaches the preallocation end in State 2 stops and closes after Run exit");
    rl68_idle();
    rl68_key_arm();
    check(logActive && logRunOwned, "run cap (setup): Run log open in Idle");
    const std::string name = logFileName;
    check(g_sd_state.prealloc_of.count(name) && g_sd_state.prealloc_of[name] == WQ080_PREALLOC_BYTES,
          "run cap: the open reserved 64 MiB for the Run log");
    mainState = 2;   // the Run path of runLogTick(): one sample per pass, finish held off

    // Run the real sampler and drain until the sampler stops. Note the state one record before.
    bool activeAtCapMinus1 = false;
    uint32_t guard = 0;
    while (logActive && guard < WQ080_CAP_RECORDS + 1000u) {
        g_mock_micros += 1000u;
        g_mock_millis += 1u;
        runLogTick();
        logDrainTick();
        if (logRecordCount == WQ080_CAP_RECORDS - 1u) activeAtCapMinus1 = logActive;
        guard++;
    }
    check(activeAtCapMinus1, "run cap: at 390165 records the log is still sampling (no early stop)");
    check(!logActive && logCloseRequested && logCloseReason == LOG_CLOSE_PREALLOC_FULL,
          "run cap: at the cap sampling stops and the close is requested with reason 9");
    check(logRecordCount == WQ080_CAP_RECORDS, "run cap: exactly 390166 records were stored");
    check(logDroppedCount == 0, "run cap: the stop is not counted as dropped samples");
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0 && logRunOwned,
          "run cap: no trailer, truncate or close in State 2");
    check(runLogFlags() & RUNLOG_F_CLOSING, "run cap: the HIL flag byte shows CLOSING");

    // Keep running Run passes: the ring drains, nothing more is sampled, the file stays open.
    for (int i = 0; i < 2000; i++) {
        g_mock_micros += 1000u;
        g_mock_millis += 1u;
        runLogTick();
        logDrainTick();
    }
    const std::string* f = sd_file(name);
    check(logRingCount == 0 && logRecordsWritten == WQ080_CAP_RECORDS,
          "run cap: the drain wrote every stored record in State 2");
    check(logRecordCount == WQ080_CAP_RECORDS && logFile.isOpen(),
          "run cap: no further sample and still open while in State 2 (incl. past the 2 s deadline)");
    check(f && f->size() == 32u + (size_t)WQ080_CAP_RECORDS * 172u,
          "run cap: the file holds the header and 390166 records (67108584 B) before the trailer");
    check(g_sd_state.writes_past_prealloc == 0, "run cap: no write in State 2 passed the 64 MiB reservation");

    // Run exit with a BUSY card (review L1). The close was requested more than 2 s ago, but the
    // deadline was re-stamped while held off, so the finish takes the busy-gated path: it waits.
    check(runLogErr == RUNLOG_ERR_FULL && RUNLOG_ERR_FULL == 5,
          "run cap: rlog_err is RUNLOG_ERR_FULL (5) from the cap on");
    mainState = 1;
    g_sd_state.busy_ticks = 3;
    for (int i = 0; i < 3; i++) logDrainTick();
    check(logFile.isOpen() && g_sd_state.truncate_calls == 0 && logRunOwned,
          "run cap (L1): a busy card at Run exit defers the finish (no deadline close after a long Run)");
    logDrainTick();
    f = sd_file(name);
    check(!logFile.isOpen() && !logRunOwned && g_sd_state.truncate_calls == 1,
          "run cap: finished (one truncate, one close) on the first non-busy tick in Idle");
    check(f && sd_le<uint32_t>(*f, f->size() - 172u + 14u) == 0u && logLastAbandoned == 0,
          "run cap (L1): nothing abandoned (trailer field 14 is 0)");
    check(f && f->size() == 67108756u && f->size() <= WQ080_PREALLOC_BYTES,
          "run cap: header + records + trailer = 67108756 B, inside 64 MiB");
    check(f && rl68_trailer_reason(*f) == 9, "run cap: the trailer close reason is 9 (preallocation full)");
    check(f && sd_le<uint32_t>(*f, f->size() - 172u + 4u) == WQ080_CAP_RECORDS,
          "run cap: the trailer's records_written is 390166");
    check(g_sd_state.writes_past_prealloc == 0, "run cap: the trailer write did not pass the reservation either");
    check(runLogClosed && runLogErr == RUNLOG_ERR_FULL && runLogLastRecords == WQ080_CAP_RECORDS,
          "run cap: CLOSED is set, rlog_err stays 5, last-records 390166");
    check(Serial.tx_contains("preallocation full: logging stopped at 390166 records"),
          "run cap: the close line names the preallocation end and the cap");
    check(!runLogFullBeforeRun, "run cap: a cap reached IN Run does not arm the Run-entry warning");

    // 'K' status names the condition (review M-2 / L4).
    Serial.tx_clear();
    printSdStatus();
    check(Serial.tx_contains("err=5 (preallocation full"), "run cap: the 'K' line prints err=5 with its meaning");

    // The next 'L' in Idle acknowledges, it does NOT arm (review L2); the one after arms.
    Serial.tx_clear();
    Serial.rx_queue.push('L');
    rl68_pass();
    check(!runLogOpenPending && !logActive && !logFile.isOpen() && sd_file("RL0002.BLG") == nullptr,
          "run cap (L2): the first 'L' after the cap opens no new file");
    check(Serial.tx_contains("Run log: already closed (preallocation full)") && !runLogCapAckPending,
          "run cap (L2): it prints the cap notice and clears the acknowledgement");
    Serial.rx_queue.push('L');
    rl68_pass();
    check(logActive && logRunOwned && std::string(logFileName) == "RL0002.BLG" && runLogErr == RUNLOG_ERR_NONE,
          "run cap (L2): the second 'L' arms RL0002.BLG normally and clears rlog_err");
    check(g_sd_state.prealloc_of["RL0002.BLG"] == WQ080_PREALLOC_BYTES,
          "run cap: the new Run log reserves 64 MiB again");
    reset_test_state();
}

// -- 3. a State-98 'K 1' log that reaches the cap ---------------------------------------------------

static void test_wq080_manual_log_cap_in_state98() {
    test_group("WQ-080: a State-98 'K 1' log that reaches the preallocation end finishes like an operator stop");
    reset_test_state();
    mainState = 98;
    k_start_manual();
    check(logActive && logManualActive, "manual cap (setup): 'K 1' log open");
    const std::string name = logFileName;
    check(g_sd_state.prealloc_of[name] == WQ080_PREALLOC_BYTES && logPreallocMaxRecords == WQ080_CAP_RECORDS,
          "manual cap: a 'K 1' log reserves 64 MiB and caps at 390166");
    uint32_t guard = 0;
    while ((logActive || logCloseRequested) && guard < WQ080_CAP_RECORDS + 3000u) {
        g_mock_micros += 1000u;
        g_mock_millis += 1u;
        logSampleTick();   // the State-98 tick spine's one sampling call
        logDrainTick();
        guard++;
    }
    const std::string* f = sd_file(name);
    check(!logActive && !logCloseRequested && !logFile.isOpen() && !logManualActive,
          "manual cap: the log stopped and finished in State 98 (no hold-off for a non-Run log)");
    check(f && f->size() == 67108756u && rl68_trailer_reason(*f) == 9,
          "manual cap: 67108756 B with trailer reason 9");
    check(g_sd_state.writes_past_prealloc == 0, "manual cap: no write passed the 64 MiB reservation");
    check(logLastRecordsWritten == WQ080_CAP_RECORDS && logLastDropped == 0,
          "manual cap: 390166 records written, 0 dropped");
    reset_test_state();
}

// -- 4. a failed preAllocate() refuses the log ------------------------------------------------------

static void test_wq080_prealloc_failure_refuses_log() {
    test_group("WQ-080: a failed preAllocate() refuses the log (close + remove); the next open is normal");
    // Run log route.
    rl68_idle();
    g_sd_state.fail_next_prealloc = true;
    rl68_key_arm();
    check(g_sd_state.prealloc_calls == 1 && !g_sd_state.fail_next_prealloc,
          "prealloc fail (setup): the open called preAllocate() once and took the failure");
    check(!logActive && !logRunOwned && !logFile.isOpen(), "prealloc fail: no Run log is open");
    check(runLogErr == RUNLOG_ERR_OPEN, "prealloc fail: runLogErr is RUNLOG_ERR_OPEN");
    check(sd_file("RL0001.BLG") == nullptr && g_sd_state.remove_calls == 1,
          "prealloc fail: the empty file was removed (SdFs::remove() called once)");
    check(g_sd_state.writes_past_prealloc == 0 && g_sd_state.truncate_calls == 0,
          "prealloc fail: no header write, no truncate");
    check(Serial.tx_contains("preAllocate(64 MiB) failed"), "prealloc fail: the console says why");
    rl68_pass(5);
    check(!logActive && !logCloseRequested, "prealloc fail: nothing samples or drains afterwards");

    // The next arm opens normally under the same name, with the reservation and no extension.
    rl68_key_arm();
    check(logActive && logRunOwned && std::string(logFileName) == "RL0001.BLG",
          "prealloc fail: the next arm opens RL0001.BLG normally");
    rl68_pass(20);
    check(g_sd_state.prealloc_of["RL0001.BLG"] == WQ080_PREALLOC_BYTES && g_sd_state.writes_past_prealloc == 0,
          "prealloc fail: the retry is reserved and writes inside it");

    // State-98 profile route: same open path, same refusal.
    reset_test_state();
    mainState = 98;
    g_sd_state.fail_next_prealloc = true;
    logOpenForProfile(LOG_TYPE_TP);
    check(!logActive && !logFile.isOpen() && sd_file("TP0001.BLG") == nullptr && g_sd_state.remove_calls == 1,
          "prealloc fail: a State-98 profile log is refused and removed too");
    check(Serial.tx_contains("preAllocate(32 MiB) failed"), "prealloc fail: the profile route asked for 32 MiB");

    // 'K 1' route (review L-2).
    reset_test_state();
    mainState = 98;
    g_sd_state.fail_next_prealloc = true;
    k_start_manual();
    check(g_sd_state.prealloc_calls == 1 && !logActive && !logManualActive && !logFile.isOpen(),
          "prealloc fail: 'K 1' opens no manual log");
    check(sd_file("ML0001.BLG") == nullptr && g_sd_state.remove_calls == 1,
          "prealloc fail: the 'K 1' file was removed (SdFs::remove() called once)");
    check(Serial.tx_contains("preAllocate(64 MiB) failed"), "prealloc fail: the 'K 1' route asked for 64 MiB");
    reset_test_state();
}

// -- 6. review fixes: per-type reservation (M1) and fault over the cap (L3) -------------------------

static const uint32_t WQ080_PROFILE_BYTES       = 33554432u;   // 32 MiB
static const uint32_t WQ080_PROFILE_CAP_RECORDS = 195082u;     // (33554432 - 32 - 172) / 172

static void test_wq080_profile_log_32mib_and_fault_override() {
    test_group("WQ-080 review: a State-98 profile log reserves 32 MiB and caps at 195082; a fault replaces reason 9");
    check(LOG_PREALLOC_PROFILE_BYTES == WQ080_PROFILE_BYTES &&
              LOG_PREALLOC_PROFILE_MAX_RECORDS == WQ080_PROFILE_CAP_RECORDS,
          "profile: LOG_PREALLOC_PROFILE_BYTES is 32 MiB, its cap 195082 records");
    reset_test_state();
    mainState = 98;
    logOpenForProfile(LOG_TYPE_TP);
    const std::string name = logFileName;
    check(logActive && name == "TP0001.BLG" && g_sd_state.prealloc_of[name] == WQ080_PROFILE_BYTES,
          "profile (M1): the 'T' profile log reserves 32 MiB, not 64");
    check(logPreallocMaxRecords == WQ080_PROFILE_CAP_RECORDS, "profile (M1): its cap is 195082 records");
    uint32_t guard = 0;
    while (logActive && guard < WQ080_PROFILE_CAP_RECORDS + 1000u) {
        g_mock_micros += 1000u;
        g_mock_millis += 1u;
        logSampleTick();
        // Wedge the card for the last record so the file is still CLOSING after the cap (a
        // State-98 log is not held off and would otherwise finish on the cap's own pass).
        if (logRecordCount == WQ080_PROFILE_CAP_RECORDS - 1u) g_sd_state.busy_ticks = 1000000;
        logDrainTick();
        guard++;
    }
    check(!logActive && logCloseRequested && logRecordCount == WQ080_PROFILE_CAP_RECORDS &&
              logCloseReason == LOG_CLOSE_PREALLOC_FULL,
          "profile: sampling stopped at its own cap, 195082 records, reason 9");
    logRequestClose(LOG_CLOSE_STOP);
    check(logCloseReason == LOG_CLOSE_PREALLOC_FULL,
          "fault override (L3): an operator STOP after the cap does NOT replace reason 9");
    triggerFault(FAULT_PI_TIMEOUT, ERR_PI_TIMEOUT);
    check(mainState == 99 && logCloseReason == LOG_CLOSE_FAULT,
          "fault override (L3): a fault after the cap replaces reason 9 with 5");
    g_sd_state.busy_ticks = 0;
    sd_drain_until_closed_state99();
    const std::string* f = sd_file(name);
    check(f && !logFile.isOpen() && rl68_trailer_reason(*f) == LOG_CLOSE_FAULT &&
              (uint8_t)(*f)[f->size() - 172u + 13u] == (uint8_t)ERR_PI_TIMEOUT,
          "fault override (L3): the trailer carries reason 5 and the error code");
    check(f && f->size() == 33554308u && f->size() <= WQ080_PROFILE_BYTES && g_sd_state.writes_past_prealloc == 0,
          "profile: 33554308 B inside 32 MiB, no write past the reservation");
    reset_test_state();
}

// -- 7. review fix: a Run log that reaches its cap in Idle (M-2 / L4) ------------------------------

static void test_wq080_run_log_cap_in_idle_is_reported() {
    test_group("WQ-080 review: a Run log capped in Idle reports rlog_err 5, 'L' acknowledges, Run entry warns");
    rl68_idle();
    rl68_key_arm();
    check(logActive && logRunOwned, "idle cap (setup): Run log open in Idle");
    uint32_t guard = 0;
    while (logActive && guard < WQ080_CAP_RECORDS + 1000u) {
        g_mock_micros += 1000u;
        g_mock_millis += 1u;
        runLogTick();
        // Wedge the card for the last record, so the capped log is still CLOSING afterwards (in
        // Idle the finish is not held off and would otherwise complete on the cap's own pass).
        if (logRecordCount == WQ080_CAP_RECORDS - 1u) g_sd_state.busy_ticks = 1000000;
        logDrainTick();
        guard++;
    }
    check(!logActive && logRecordCount == WQ080_CAP_RECORDS && runLogErr == RUNLOG_ERR_FULL &&
              runLogFullBeforeRun && runLogCapAckPending,
          "idle cap: capped in State 1, rlog_err 5, Run-entry warning and 'L' acknowledgement armed");
    // The close is held open by the busy card; press 'L': "already closing", no arm.
    check(logCloseRequested && logFile.isOpen(), "idle cap (setup): the capped log is still closing");
    Serial.tx_clear();
    Serial.rx_queue.push('L');
    rl68_pass();
    check(logCloseRequested && logRunOwned && !runLogOpenPending && !runLogCapAckPending,
          "idle cap (L2): 'L' while the capped log closes does not arm");
    check(Serial.tx_contains("Run log: already closing (preallocation full)"),
          "idle cap (L2): it prints the 'already closing' notice");
    g_sd_state.busy_ticks = 0;
    rl68_drain_loop();
    check(!logFile.isOpen() && runLogClosed && runLogErr == RUNLOG_ERR_FULL,
          "idle cap: finished in Idle, rlog_err still 5");
    const std::string* f = sd_file("RL0001.BLG");
    check(f && rl68_trailer_reason(*f) == 9 && g_sd_state.writes_past_prealloc == 0,
          "idle cap: trailer reason 9, no write past the reservation");
    check(sd_file("RL0002.BLG") == nullptr, "idle cap: no second Run log was opened");

    // Run entry: the warning waits for TX room, then prints once.
    mainState = 2;
    Serial.tx_clear();
    Serial.availableForWriteOverride = RUNLOG_FULL_WARN_TX_RESERVE - 1;
    runLogTick();
    check(runLogFullBeforeRun && !Serial.tx_contains("NOT logged"),
          "idle cap: with less TX room than the line needs, the Run-entry warning waits");
    Serial.availableForWriteOverride = -1;
    runLogTick();
    runLogTick();
    const std::string& tx = Serial.tx;
    size_t first = tx.find("the Run log ended at its preallocation cap before Run");
    check(first != std::string::npos &&
              tx.find("the Run log ended at its preallocation cap before Run", first + 1) == std::string::npos,
          "idle cap: at Run entry the warning prints exactly once");
    check(!runLogFullBeforeRun, "idle cap: the warning flag clears after the print");
    reset_test_state();
}

// -- 5. a short Run log is unchanged ---------------------------------------------------------------

static void test_wq080_short_run_log_unchanged() {
    test_group("WQ-080: a short Run log closes as before (reason 7), inside its reservation");
    rl68_idle();
    rl68_key_arm();
    const std::string name = logFileName;
    rl68_pass(300);
    Serial.rx_queue.push('L');      // disarm in Idle: close reason LOG_CLOSE_DISARM
    rl68_pass();
    int n = 0;
    while ((logActive || logCloseRequested) && n < 3000) { rl68_pass(); n++; }
    const std::string* f = sd_file(name);
    check(f && !logFile.isOpen() && rl68_trailer_reason(*f) == 7,
          "short log: closed by the 'L' disarm with reason 7 (unchanged)");
    check(f && (f->size() - 32u) % 172u == 0u && f->size() < WQ080_PREALLOC_BYTES,
          "short log: whole records + trailer, far inside the reservation");
    check(g_sd_state.writes_past_prealloc == 0 && g_sd_state.prealloc_calls == 1,
          "short log: one reservation, no write past it");
    reset_test_state();
}
