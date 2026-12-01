// test_wq078.h -- WQ-078 Build Line Key: the "[BUILD] ..." line that names the firmware version and the
// compiled build flags, printed first in the State-1 '?' reply and in the State-98 'S' dump.
//
// Included by test_main.cpp (single translation unit) AFTER test_wq074.h, whose wq74_pass() and
// test_wq068.h's rl68_idle() fixture it reuses, and BEFORE main(). Runs in every build.
//
// Traps this file is written around:
//   * The expected line is spelled out here character for character (the WQ-076 emulator parses the
//     exact format), with each flag value taken from a per-target #if ladder, not from the firmware's
//     own printing code.
//   * Each target also pins its literal flag values, so a build whose flags drift (for example a test
//     target that silently becomes a HIL build) fails here rather than printing a self-consistent line.

#pragma once

static std::string wq78_expected_line() {
    char buf[160];
    snprintf(buf, sizeof(buf),
             "[BUILD] fw=%d BENCH_TEST=%d HIL_SIM=%d USE_ETHERNET=%d USE_DRIVE_FEEDFORWARD=%d FC_CHARGE_ALLOWED=%d",
#if USE_DRIVE_FEEDFORWARD
             39,
#else
             1039,
#endif
#if BENCH_TEST
             1,
#else
             0,
#endif
#if HIL_SIM
             1,
#else
             0,
#endif
#if USE_ETHERNET
             1,
#else
             0,
#endif
#if USE_DRIVE_FEEDFORWARD
             1,
#else
             0,
#endif
#if FC_CHARGE_ALLOWED
             1
#else
             0
#endif
             );
    return std::string(buf);
}

static void test_wq078_build_line_format() {
    test_group("WQ-078: printBuildLine() prints the exact [BUILD] format with the compiled flags");
    reset_test_state();
    Serial.tx_clear();
    printBuildLine();
    std::string want = wq78_expected_line() + "\n";
    printf("    sample        : %s", Serial.tx.c_str());
    check(Serial.tx == want, "line: exact text, one line, newline-terminated");
    // Per-target literal pins (the flags each Makefile target compiles with).
#if HIL_SIM
    check(Serial.tx_contains(" BENCH_TEST=0 HIL_SIM=1 USE_ETHERNET=1 "), "line: HIL target flags");
#elif BENCH_TEST
    check(Serial.tx_contains(" BENCH_TEST=1 HIL_SIM=0 "), "line: bench target flags");
#else
    check(Serial.tx_contains(" BENCH_TEST=0 HIL_SIM=0 "), "line: production target flags");
#endif
    check(Serial.tx_contains("[BUILD] fw=39 ") && FW_VERSION == 39 && USE_DRIVE_FEEDFORWARD == 1,
          "line: fw=39 on the shipped FF-on build (D-131: FW_VERSION stays 39)");
    check(Serial.tx_contains(" USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0"),
          "line: feedforward on, FC charging off (fw v39 defaults)");
}

static void test_wq078_idle_help_starts_with_build_line() {
    test_group("WQ-078: the State-1 '?' reply starts with the [BUILD] line, before 'Idle keys:'");
    rl68_idle();
    wq74_pass();                       // settle one Idle pass with no key
    Serial.tx_clear();
    Serial.rx_queue.push('?');
    wq74_pass();
    const std::string& tx = Serial.tx;
    std::string want = wq78_expected_line() + "\n";
    size_t pb = tx.find("[BUILD] ");
    size_t pk = tx.find("Idle keys:");
    // Captured reply for the report (the full TX of the pass).
    printf("    captured '?'  :\n%s", tx.c_str());
    check(Serial.rx_queue.empty(), "help: the key was consumed");
    check(pb == 0, "help: the reply's first byte is the [BUILD] line");
    check(tx.compare(0, want.size(), want) == 0, "help: the first line is the exact build line");
    check(pk == want.size(), "help: 'Idle keys:' follows on the very next line");
    check(tx.find("[BUILD] ", pb + 1) == std::string::npos, "help: one build line per reply");
    check(mainState == 1, "help: still in Idle");

    // 'H' and 'h' are the same key list.
    Serial.tx_clear();
    Serial.rx_queue.push('h');
    wq74_pass();
    check(Serial.tx.compare(0, want.size(), want) == 0, "help: 'h' reply also starts with the build line");
}

static void test_wq078_state98_dump_contains_build_line() {
    test_group("WQ-078: the State-98 'S' dump contains the [BUILD] line");
    reset_test_state();
    Serial.tx_clear();
    printTestStatus();
    std::string want = wq78_expected_line() + "\n";
    size_t ph = Serial.tx.find("=== State 98 Status ===\n");
    size_t pb = Serial.tx.find(want);
    check(pb != std::string::npos, "dump: carries the exact build line");
    check(ph != std::string::npos && pb == ph + strlen("=== State 98 Status ===\n"),
          "dump: the build line follows the header");
    check(Serial.tx_contains("FW_VERSION:         "), "dump: the existing FW_VERSION line is kept");
}
