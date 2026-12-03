// test_wq085.h -- WQ-085 Ag105 Poll Stall: pollAg105() issues no Wire transaction while the
// charger is unpowered, the 0x06 read is not issued after a failed register-pointer write, and the
// since-boot Ag105 Wire diagnostics (ag105WireFailCount, ag105PollMaxUs, ag105PollSlowCount) count
// and print in the State-98 'S' dump.
//
// Included by test_main.cpp (single translation unit) right after test_wq080.h. Uses
// make_charger_powered_settled() and reset_test_state() from test_main.cpp.
//
// Builds: every test here runs in the production, bench and HIL builds (main() calls them outside
// any #if). Under HIL_SIM, reset_test_state() leaves hilHaveFrame false, so pollAg105() falls
// through to the real-I2C path (pollAg105Hw()) exactly as on a bench build before the first frame;
// the HIL branch itself is not touched by WQ-085 and is covered by the existing HIL tests.
//
// New globals: ag105WireFailCount, ag105PollMaxUs, ag105PollSlowCount; reset_test_state() restores
// them to 0 (their boot value).
//
// Traps:
//   * The "no transaction" probe (Wire.transactions) is first shown to FIRE on a powered poll
//     (test 1) before it is trusted to read 0.
//   * Captured literals: the Ag105 address 0x30, the config pair 0x00 = 0x01 and 0x01 = 0x08, the
//     0.011 A/count scale and the 5000 us slow threshold are typed here as numbers.

#pragma once

static void wq085_hook_51ms() { g_mock_micros += 51000u; }   // a Wire timeout during requestFrom()
static void wq085_hook_arm_nack() { Wire.next_endtransmission_result = 2; }   // NACK the next write

// -- 1. unpowered: zero transactions, the NAK outcome without the NAK -----------------------------

static void test_wq085_unpowered_no_wire() {
    test_group("WQ-085: an unpowered charger gets no Wire transaction from pollAg105()");

    // Probe fires first: the same scripted poll with path A open touches the bus.
    reset_test_state();
    g_pin_value[FC_CHARGE_ENABLE] = HIGH;
    Wire.rx_queue.push(0x02);
    Wire.rx_queue.push(10);
    pollAg105();
    check(Wire.transactions == 2, "probe: a powered poll issues beginTransmission + requestFrom (2)");
    check(ag105_status_raw == 0x02 && ag105DataValid, "probe: the powered poll decoded the scripted bytes");

    // Unpowered in every state the loop polls from; stale live-looking data primed first.
    const int states[] = {0, 1, 2, 3, 98};
    for (int st : states) {
        reset_test_state();
        mainState        = st;
        ag105_status_raw = 0x02;      // stale CHARGING byte
        ag105DataValid   = true;
        ag105Configured  = true;
        I_charge         = 1.0f;
        ag105MeasUnavailable = true;
        ag105HadPower    = true;      // a power-loss edge this tick
        Wire.rx_queue.push(0x02);
        Wire.rx_queue.push(10);
        g_mock_millis = 5000;
        pollAg105();
        char msg[160];
        snprintf(msg, sizeof msg, "unpowered, state %d: zero Wire transactions", st);
        check(Wire.transactions == 0, msg);
        snprintf(msg, sizeof msg, "unpowered, state %d: the scripted bytes were not consumed", st);
        check(Wire.rx_queue.size() == 2, msg);
        snprintf(msg, sizeof msg,
                 "unpowered, state %d: status 0, data invalid, I_charge 0, config re-armed, 0xFF flag clear", st);
        check(ag105_status_raw == 0 && !ag105DataValid && I_charge == 0.0f && !ag105Configured &&
                  !ag105MeasUnavailable, msg);
        snprintf(msg, sizeof msg, "unpowered, state %d: no fault, state unchanged, no Wire failure counted", st);
        check(fault_flags == 0 && error_code == ERR_NONE && mainState == st && ag105WireFailCount == 0, msg);
        snprintf(msg, sizeof msg, "unpowered, state %d: ag105HadPower follows the pin (false)", st);
        check(!ag105HadPower, msg);
    }

    // Path B half-open (REGEN without MOT_PWR) is unpowered too; path B closed is powered.
    reset_test_state();
    g_pin_value[REGEN_ENABLE] = HIGH;
    pollAg105();
    check(Wire.transactions == 0, "REGEN_ENABLE alone (MOT_PWR_ENABLE LOW): zero Wire transactions");
    g_pin_value[MOT_PWR_ENABLE] = HIGH;
    Wire.rx_queue.push(0x02);
    Wire.rx_queue.push(10);
    pollAg105();
    check(Wire.transactions == 2, "REGEN_ENABLE + MOT_PWR_ENABLE: the 0x06 read is issued (2 transactions)");

    // 100 unpowered polls: still zero (the 50 Hz slot over 2 s).
    reset_test_state();
    for (int i = 0; i < 100; i++) { g_mock_millis += 20; pollAg105(); }
    check(Wire.transactions == 0 && Wire.write_log.empty(), "100 unpowered polls: zero Wire transactions, no writes");
}

// -- 2. powered and settled: still polls 0x06, configures, and faults per the existing rules -------

static void test_wq085_powered_settled_unchanged() {
    test_group("WQ-085: a powered, settled charger still polls 0x06, configures and faults as before");

    reset_test_state();
    make_charger_powered_settled();
    mainState = 2;
    Wire.rx_queue.push(0x02);   // GENSTAT charging
    Wire.rx_queue.push(50);     // 50 counts
    pollAg105();
    check(ag105_status_raw == 0x02 && ag105DataValid, "powered+settled Run: status byte 0x02 live");
    check(fabsf(I_charge - 0.55f) < 1e-4f, "powered+settled Run: I_charge = 50 x 0.011 = 0.55 A");
    check(mainState == 2 && fault_flags == 0, "powered+settled Run: no fault on a good read");
    check(ag105Configured, "powered+settled Run: the lazy config ran on the same tick");
    bool w00 = false, w01 = false;
    for (const auto &w : Wire.write_log) {
        if (w.addr == 0x30 && w.reg == 0x00 && w.value == 0x01) w00 = true;
        if (w.addr == 0x30 && w.reg == 0x01 && w.value == 0x08) w01 = true;
    }
    check(w00 && w01, "powered+settled Run: config writes 0x00 = 0x01 and 0x01 = 0x08 at address 0x30");
    check(ag105WireFailCount == 0, "powered+settled Run: no Wire failure counted on the good path");

    // Read failure (short requestFrom) in Run: FAULT_I2C_CHARGER as before.
    reset_test_state();
    make_charger_powered_settled();
    mainState = 2;
    Wire.fail_next_requestfrom = true;
    pollAg105();
    check((fault_flags & FAULT_I2C_CHARGER) && error_code == ERR_I2C_CHARGER && mainState == 99,
          "powered+settled Run, read NAK: FAULT_I2C_CHARGER / ERR_I2C_CHARGER / State 99");
    check(ag105WireFailCount == 1, "powered+settled Run, read NAK: one Wire failure counted");

    // Pointer-write failure in Finish: also FAULT_I2C_CHARGER, and the read is not issued.
    reset_test_state();
    make_charger_powered_settled();
    mainState = 3;
    Wire.next_endtransmission_result = 4;   // timeout / arbitration class (WireIMXRT.cpp)
    pollAg105();
    check((fault_flags & FAULT_I2C_CHARGER) && error_code == ERR_I2C_CHARGER && mainState == 99,
          "powered+settled Finish, pointer write fails (4): FAULT_I2C_CHARGER / State 99");
    check(Wire.transactions == 1, "pointer write fails: requestFrom() is NOT issued (1 transaction)");
    check(ag105WireFailCount == 1, "pointer write fails: one Wire failure counted");

    // Powered but settling (Run): a NAK is not a fault (unchanged rule).
    reset_test_state();
    g_pin_value[FC_CHARGE_ENABLE] = HIGH;
    g_mock_millis = 1000;
    mainState = 2;
    Wire.fail_next_requestfrom = true;
    pollAg105();
    check(mainState == 2 && fault_flags == 0 && !ag105DataValid && ag105_status_raw == 0,
          "powered, settling, Run, NAK: no fault, data invalid, status 0");

    // Powered + settled in State 98: a NAK is not a fault (unchanged rule).
    reset_test_state();
    make_charger_powered_settled();
    mainState = 98;
    Wire.fail_next_requestfrom = true;
    pollAg105();
    check(mainState == 98 && fault_flags == 0, "powered+settled State 98, NAK: no fault");
}

// -- 3. the counters and the 'S' dump line -------------------------------------------------------

static void test_wq085_counters_and_dump() {
    test_group("WQ-085: Ag105 Wire failure counter, poll duration maximum and the 'S' dump line");

    reset_test_state();
    check(ag105WireFailCount == 0 && ag105PollMaxUs == 0 && ag105PollSlowCount == 0,
          "boot (reset) values: all three diagnostics 0");
    check(AG105_POLL_SLOW_US == 5000UL, "AG105_POLL_SLOW_US is 5000 us");

    // Powered, settling (no fault, no config): scripted failures.
    g_pin_value[FC_CHARGE_ENABLE] = HIGH;
    g_mock_millis = 1000;
    mainState = 1;
    Wire.next_endtransmission_result = 2;   // NACK on the pointer write
    pollAg105();
    check(ag105WireFailCount == 1, "scripted pointer NACK (2): counter 0 -> 1");
    Wire.fail_next_requestfrom = true;      // short read
    pollAg105();
    check(ag105WireFailCount == 2, "scripted short read: counter 1 -> 2");
    Wire.rx_queue.push(0x02);
    Wire.rx_queue.push(5);
    pollAg105();
    check(ag105WireFailCount == 2, "good read: counter unchanged at 2");

    // The config helpers count too (the lazy config path and the 'J' reads share them).
    uint8_t v = 0;
    Wire.next_endtransmission_result = 2;
    check(!ag105ReadConfigReg(0x00, v), "ag105ReadConfigReg: pointer NACK still returns false");
    check(ag105WireFailCount == 3, "ag105ReadConfigReg pointer NACK: counter 2 -> 3");
    Wire.fail_next_requestfrom = true;
    check(!ag105ReadConfigReg(0x00, v), "ag105ReadConfigReg: short read still returns false");
    check(ag105WireFailCount == 4, "ag105ReadConfigReg short read: counter 3 -> 4");
    check(ag105ReadConfigReg(0x00, v) && v == 0x00, "(setup) reg 0x00 reads 0x00");
    check(ag105WireFailCount == 4, "a good helper read: counter unchanged at 4");
    // ag105WriteConfigRegChecked(): the pre-read succeeds (reg 0x00 holds 0x00, want 0x01) and
    // the data write NACKs. The hook arms the NACK during the pre-read's requestFrom(), so it
    // lands on the NEXT endTransmission(), which is the data write.
    Wire.request_hook = wq085_hook_arm_nack;
    check(ag105WriteConfigRegChecked(0x00, 0x01) == AG105_WR_FAIL,
          "ag105WriteConfigRegChecked: a NACKed data write still returns AG105_WR_FAIL");
    Wire.request_hook = nullptr;
    check(ag105WireFailCount == 5, "ag105WriteConfigRegChecked data-write NACK: counter 4 -> 5");
    check(Wire.reg_file[0x00] == 0x00, "(mock) the NACKed write did not land");

    // Duration: a 51 ms Wire timeout inside requestFrom() raises the maximum and the slow count.
    reset_test_state();
    g_pin_value[FC_CHARGE_ENABLE] = HIGH;
    g_mock_millis = 1000;
    mainState = 1;
    g_mock_micros = 100000u;
    Wire.request_hook = wq085_hook_51ms;
    Wire.fail_next_requestfrom = true;
    pollAg105();
    Wire.request_hook = nullptr;
    check(ag105PollMaxUs == 51000u, "51 ms timeout in requestFrom(): ag105PollMaxUs = 51000 us");
    check(ag105PollSlowCount == 1, "51 ms timeout: ag105PollSlowCount 0 -> 1");
    check(ag105WireFailCount == 1, "51 ms timeout: ag105WireFailCount 0 -> 1");
    Wire.rx_queue.push(0x02);
    Wire.rx_queue.push(5);
    pollAg105();   // zero mock time
    check(ag105PollMaxUs == 51000u && ag105PollSlowCount == 1,
          "a fast poll afterwards: maximum held at 51000 us, slow count unchanged");
    // The unpowered skip records a 0 us poll and counts nothing.
    g_pin_value[FC_CHARGE_ENABLE] = LOW;
    pollAg105();
    check(ag105PollMaxUs == 51000u && ag105PollSlowCount == 1 && ag105WireFailCount == 1,
          "an unpowered poll: diagnostics unchanged");

    // 'S' dump: one line before the closing rule, followed only by the WQ-086 encLossGuard line
    // (merge of round-20261203-1; both blocks sit at the end of the dump).
    ag105WireFailCount = 7;
    Serial.tx_clear();
    printTestStatus();
    const std::string &tx = Serial.tx;
    const std::string want = "Ag105 I2C:          wireFail=7 pollMax=51000us slow(>=5000us)=1";
    size_t at = tx.find(want);
    check(at != std::string::npos, "'S' dump: prints 'wireFail=7 pollMax=51000us slow(>=5000us)=1'");
    size_t rule = tx.rfind("=======================");
    check(at != std::string::npos && rule != std::string::npos && at < rule &&
              tx.compare(tx.find('\n', at) + 1, 20, "encLossGuard:       ") == 0 &&
              tx.find('\n', tx.find('\n', at) + 1) + 1 == rule,
          "'S' dump: the Ag105 I2C line is followed only by the encLossGuard line, then the closing rule");
}
