// test_wq086.h -- WQ-086 Encoder Loss Guard (D-151): the closed velocity loop at >= 6 A, a
// published |v_actual| under 0.10 m/s and a bus-side source power over 2.0 W, held for 300 ms and
// 50 ticks, latch State 99 with ERR_ENC_LOSS (0x11) and fault word 0x8000 alone.
//
// Included by test_main.cpp (single translation unit) after test_wq080.h.
//
// Builds:
//   * production (-DBENCH_TEST=0 -DHIL_SIM=0) and bench (-DBENCH_TEST=1 -DHIL_SIM=0): every test
//     except the HIL one. The bench build matters most: the 2026-12-02 runaway ran a BENCH_TEST 1
//     image, and the guard sits outside every #if !BENCH_TEST block of detectFaults().
//   * HIL (-DHIL_SIM=1): only test_wq086_hil_compiled_out() (the guard is compiled out there,
//     like the direction detector) and the constants test.
//
// New globals: encLossArmed, encLossWindowOpen, encLossSinceMs, encLossSamples, encLossMaxMs,
// encLossTripCount, encLossTripPowerW. reset_test_state() returns them to their boot values
// through encLossGuardReset().
//
// Traps:
//   * Captured literals: 0x11, 0x10, 300 ms, 0.10 m/s, 2.0 W, 6.0 A and 50 are typed here as
//     numbers, not re-derived from the firmware macros.
//   * Every "never trips" test also asserts the mechanism ran (encLossArmed, or the recorded
//     maximum window encLossMaxMs > 0), so a guard that never evaluates cannot pass it.
//   * The fixture drives detectFaults() directly at 1 ms per tick; the trip is followed by one
//     doState99() pass to show the motor stop on the same loop pass.

#pragma once

#if !HIL_SIM
// One 1 ms loop pass at the detectFaults() seam. The power goes into P_batt_actual (the guard reads
// the sum P_fc_actual + P_batt_actual, so the split is immaterial).
static void wq086_tick(float v, float i, float pBus, uint32_t dtMs = 1u) {
    g_mock_millis += dtMs;
    g_mock_micros += dtMs * 1000u;
    v_actual      = v;
    current       = i;
    P_fc_actual   = 0.0f;
    P_batt_actual = pBus;
    detectFaults();
}

// The 2026-12-02 17:37 runaway, bus-side power against time from Run entry (s, W), read from
// logs/plan_fw39-bench_20261202_173610/06_ripple-fb_20261202_173740/telemetry.csv
// (V_bus x (I_fc + I_batt), Run entry at t_s 3.001).
static float wq086_runaway_power(float t) {
    static const float T[] = {0.000f, 0.198f, 0.284f, 0.360f, 0.381f, 0.403f, 0.446f, 0.532f,
                              0.639f, 0.682f, 0.788f, 0.991f, 1.292f, 2.000f};
    static const float P[] = {0.26f,  0.90f,  1.16f,  1.54f,  2.05f,  2.31f,  4.62f,  8.06f,
                              10.11f, 11.39f, 12.80f, 18.15f, 24.88f, 45.3f};
    const int n = (int)(sizeof(T) / sizeof(T[0]));
    if (t <= T[0]) return P[0];
    for (int k = 1; k < n; k++)
        if (t <= T[k]) return P[k - 1] + (P[k] - P[k - 1]) * (t - T[k - 1]) / (T[k] - T[k - 1]);
    return P[n - 1];
}

// The drive command of the same step (06_ripple-fb, fw v38 feedback law) at v_actual = 0: RL0271
// reaches 6 A 0.323 s after the setpoint ramp starts and the 12 A rail by 0.60 s.
static float wq086_runaway_current(float t) {
    const float i = 18.6f * t;
    return i > 12.0f ? 12.0f : i;
}

#endif   // !HIL_SIM (fixture helpers)

// -- 1. constants ----------------------------------------------------------------------------------

static void test_wq086_constants() {
    test_group("WQ-086: ERR_ENC_LOSS 0x11 appended after ERR_HIL_STALE 0x10; guard constants");
    check((int)ERR_HIL_STALE == 0x10, "enum: ERR_HIL_STALE keeps 0x10 (append-only)");
    check((int)ERR_ENC_LOSS == 0x11, "enum: ERR_ENC_LOSS is 0x11, the next value after ERR_HIL_STALE");
    check(std::string(errorCodeStr(0x11)) == "Encoder loss", "errorCodeStr(0x11) is \"Encoder loss\"");
    check(std::string(errorCodeStr(0x10)) == "HIL link dead", "errorCodeStr(0x10) unchanged");
    check(ENC_LOSS_DWELL_MS == 300u, "constants: dwell 300 ms");
    check(ENC_LOSS_MIN_SAMPLES == 50u, "constants: sample floor 50");
    check(ENC_LOSS_DIP_MAX == 4u, "constants: dip tolerance 4 ticks per window (the WQ-063 pattern)");
    check(fabsf(ENC_LOSS_V_MAX - 0.10f) < 1e-6f, "constants: speed bound 0.10 m/s");
    check(fabsf(ENC_LOSS_P_MIN_W - 2.0f) < 1e-6f, "constants: power bound 2.0 W bus-side");
    check(fabsf(ENC_LOSS_I_FRAC * MOTOR_I_CMD_MAX - 6.0f) < 1e-6f,
          "constants: current gate 6.0 A (0.5 x 12 A, the direction detector's fraction)");
}

#if !HIL_SIM

// -- 2. the runaway profile latches --------------------------------------------------------------

static void test_wq086_runaway_latches() {
    test_group("WQ-086: the 2026-12-02 runaway profile (v 0, current to the rail, power rising) latches "
               "ERR_ENC_LOSS within the dwell and the motor stops on the same pass");
    reset_test_state();
    mainState = 2;
    long tripMs = -1;
    float pAtTrip = 0.0f;
    for (int k = 1; k <= 2000; k++) {
        const float t = k * 0.001f;
        const float p = wq086_runaway_power(t);
        wq086_tick(-0.0f, wq086_runaway_current(t), p);
        if (mainState == 99) { tripMs = k; pAtTrip = p; break; }
    }
    // The window opens at the first tick with P > 2.0 W and I >= 6 A: the interpolated power
    // crosses 2.0 W at t = 0.3789 s (I = 7.05 A there), so the first qualifying tick is 379 ms and
    // the trip comes 300 ms later.
    check(tripMs == 679, "runaway: latches at 679 ms after Run entry (window opens at 379 ms, + 300 ms)");
    check(error_code == ERR_ENC_LOSS, "runaway: error_code is ERR_ENC_LOSS");
    check(error_source_state == 2, "runaway: source state is 2 (Run)");
    check(faultFlagsLatched == 0x8000u, "runaway: the telemetry fault word is 0x8000 alone (no free cause bit)");
    check(encLossTripCount == 1u, "runaway: trip count 1");
    check(pAtTrip > 11.0f && pAtTrip < 11.6f && fabsf(encLossTripPowerW - pAtTrip) < 1e-4f,
          "runaway: power at the trip is about 11.4 W (recorded for the 'S' dump)");
    check(Serial.tx_contains("ENC LOSS:"), "runaway: one ENC LOSS line printed");
    check(Serial.tx_contains("Encoder loss"), "runaway: the [FAULT] line names the cause");

    // State 99 phase 0 runs on the same loop pass and stops the motor.
    vesc.reset();
    current = 12.0f;
    doState99();
    check(!vesc.current_calls.empty() && vesc.last_current == 0.0f && current == 0.0f,
          "runaway: doState99() on the same pass sends vesc.setCurrent(0)");

    // Latched: detectFaults() in State 99 skips the guard; nothing re-trips.
    const uint16_t trips = encLossTripCount;
    for (int k = 0; k < 500; k++) wq086_tick(0.0f, 12.0f, 40.0f);
    check(encLossTripCount == trips && error_code == ERR_ENC_LOSS, "runaway: latched, no second trip");
    reset_test_state();
}

// -- 3. the first-Run VESC boot stall never trips ----------------------------------------------------

static void test_wq086_boot_stall_never_trips() {
    test_group("WQ-086: the first-Run VESC boot stall (+12 A, v 0, power under 0.1 W for 6 s) never trips; "
               "the boot that follows (power jumps, speed within 0.14 s) does not either");
    reset_test_state();
    mainState = 2;
    for (int k = 1; k <= 6000; k++) {
        // RL0264 / RL0269 / RL0271: 0.00 or 0.13 W (one I_batt ADC count), here held under 0.1 W.
        const float p = (k % 3 == 0) ? 0.08f : 0.0f;
        wq086_tick(0.0f, 12.0f, p);
    }
    check(mainState == 2 && error_code == ERR_NONE, "boot stall: 6 s at +12 A and < 0.1 W, no trip");
    check(encLossArmed, "boot stall: the guard was armed throughout (State 2, closed loop)");
    check(encLossMaxMs == 0u, "boot stall: no window ever opened (power never over 2.0 W)");
    // The VESC boots: RL0271 reads 5.76 W at v 0, then 0.287 m/s 0.15 s later. Here v stays 0 for
    // 140 ms at 6-9 W, then the speed appears.
    for (int k = 0; k < 140; k++) wq086_tick(0.0f, 12.0f, 6.0f + k * 0.02f);
    for (int k = 0; k < 500; k++) wq086_tick(0.11f + k * 0.002f, 12.0f, 9.0f);
    check(mainState == 2 && error_code == ERR_NONE, "boot stall: the boot launch does not trip");
    check(encLossMaxMs >= 139u && encLossMaxMs <= 141u,
          "boot stall: the launch opened a window of 140 ms that closed on the speed (mechanism ran)");
    reset_test_state();
}

// -- 4. a normal launch never trips ---------------------------------------------------------------

static void test_wq086_normal_launch_never_trips() {
    test_group("WQ-086: a normal launch (power rising, speed following within 0.1 s) never trips");
    reset_test_state();
    mainState = 2;
    for (int k = 1; k <= 2000; k++) {
        const float t = k * 0.001f;
        const float p = 9.0f * (t < 0.2f ? t / 0.2f : 1.0f);   // 0 -> 9 W over 0.2 s
        const float v = t < 0.1f ? 0.0f : 0.11f + 4.0f * (t - 0.1f);   // speed at 0.1 s
        wq086_tick(v > 1.0f ? 1.0f : v, 12.0f, p);
    }
    check(mainState == 2 && error_code == ERR_NONE && encLossTripCount == 0u, "normal launch: no trip");
    check(encLossMaxMs > 50u && encLossMaxMs < 100u,
          "normal launch: a window opened (power over 2 W from 45 ms) and closed at 100 ms on the speed");
    reset_test_state();
}

// -- 5. manual-current modes never trip; the closed-loop State-98 modes do -------------------------

static bool wq086_run_signature(int ms) {
    for (int k = 0; k < ms; k++) {
        wq086_tick(0.0f, 12.0f, 20.0f);
        if (mainState == 99) return true;
    }
    return false;
}

static void test_wq086_manual_modes_never_trip() {
    test_group("WQ-086: manual current ('A'), the 'T' and 'W' current profiles and State 1 never trip; "
               "State 98 'V', 'D' and 'Y' do");
    reset_test_state();
    mainState = 98; manualMotorMode = MOTOR_TEST_CURRENT;
    check(!wq086_run_signature(2000) && !encLossArmed, "'A' manual current: 2 s at the signature, not armed, no trip");
    reset_test_state();
    mainState = 2; manualMotorMode = MOTOR_TEST_CURRENT;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS,
          "manual current left set in State 2: doState2() never reads it, so armed and latches (review M1)");
    reset_test_state();
    mainState = 98; trapProfileActive = true;
    check(!wq086_run_signature(2000) && !encLossArmed, "'T' trapezoid: not armed, no trip");
    reset_test_state();
    mainState = 98; wProfileActive = true; manualMotorMode = MOTOR_TEST_VELOCITY;
    check(!wq086_run_signature(2000) && !encLossArmed, "'W' current combo (even with a stale VELOCITY mode): no trip");
    reset_test_state();
    mainState = 98; trapProfileActive = true; manualMotorMode = MOTOR_TEST_VELOCITY;
    check(!wq086_run_signature(2000) && !encLossArmed, "'T' trapezoid (even with a stale VELOCITY mode): no trip");
    reset_test_state();
    mainState = 98;   // no profile, manual mode OFF
    check(!wq086_run_signature(2000) && !encLossArmed, "State 98 idle (no writer): no trip");
    reset_test_state();
    mainState = 98; manualMotorMode = MOTOR_TEST_VELOCITY; bringupActive = true;
    check(!wq086_run_signature(2000) && !encLossArmed,
          "State 98 'V' during a 'G' bring-up (standalone branch suppressed): not armed, no trip");
    reset_test_state();
    mainState = 1;
    check(!wq086_run_signature(2000) && !encLossArmed, "State 1: not armed, no trip");
    reset_test_state();
    mainState = 3;
    check(!wq086_run_signature(2000) && !encLossArmed, "State 3: not armed, no trip");

    // Positive controls: the closed-loop State-98 modes latch.
    reset_test_state();
    mainState = 98; manualMotorMode = MOTOR_TEST_VELOCITY;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS && error_source_state == 98,
          "'V' manual velocity: latches ERR_ENC_LOSS from State 98");
    reset_test_state();
    mainState = 98; driveCycleActive = true;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS, "'D' drive cycle: latches");
    reset_test_state();
    mainState = 98; combinedProfileActive = true;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS, "'Y' combined profile: latches");
    reset_test_state();
    mainState = 98; powerShareProfileActive = true; manualMotorMode = MOTOR_TEST_VELOCITY;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS,
          "'R' share profile with the motor in 'V' velocity: latches (the loop is closed)");
    // Review M1: an 'A' typed during a running 'D' / 'Y' does not stop the profile's velocity loop.
    reset_test_state();
    mainState = 98; driveCycleActive = true; manualMotorMode = MOTOR_TEST_CURRENT;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS, "'D' with a CURRENT manual mode set: latches");
    reset_test_state();
    mainState = 98; combinedProfileActive = true; manualMotorMode = MOTOR_TEST_CURRENT;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS, "'Y' with a CURRENT manual mode set: latches");
    // Review L-2: the bring-up suppression applies only to the standalone branch.
    reset_test_state();
    mainState = 98; driveCycleActive = true; bringupActive = true;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS, "'D' with bringupActive set: latches (unaffected)");
    reset_test_state();
    mainState = 98; powerShareProfileActive = true; manualMotorMode = MOTOR_TEST_VELOCITY; bringupActive = true;
    check(wq086_run_signature(2000) && error_code == ERR_ENC_LOSS,
          "'R' in 'V' with bringupActive set: latches (the 'R' branch is not suppressed)");
    reset_test_state();
}

// -- 6. window edges: a failed tick restarts it, the sample floor, NaN, gates at their bounds -------

static void test_wq086_window_edges() {
    test_group("WQ-086: the fifth failing tick closes the window; the 50-sample floor; non-finite power; "
               "each gate at its bound");
    reset_test_state();
    mainState = 2;
    for (int k = 0; k < 299; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    check(mainState == 2 && encLossWindowOpen, "edges: 299 ms open, no trip yet");
    for (int k = 0; k < 4; k++) wq086_tick(0.10f, 12.0f, 20.0f);   // |v| == 0.10 is NOT under the bound
    check(encLossWindowOpen && encLossDips == 4u, "edges: four ticks at |v| = 0.10 m/s are absorbed as dips");
    wq086_tick(0.10f, 12.0f, 20.0f);
    check(!encLossWindowOpen && encLossMaxMs == 298u,
          "edges: the fifth closes the window (recorded 298 ms, first to last qualifying tick)");
    int n = 0;
    while (mainState == 2 && n < 1000) { wq086_tick(0.0f, 12.0f, 20.0f); n++; }
    check(n == 301, "edges: the reopened window trips on its 301st tick (opens at tick 1, + 300 ms)");

    reset_test_state();
    mainState = 2;
    wq086_tick(0.0f, 12.0f, 20.0f);
    wq086_tick(0.0f, 12.0f, 20.0f, 400u);   // a 400 ms loop stall between two qualifying samples
    check(mainState == 2 && encLossSamples == 2u, "sample floor: 400 ms span on 2 samples does not trip");
    n = 2;
    while (mainState == 2 && n < 1000) { wq086_tick(0.0f, 12.0f, 20.0f); n++; }
    check(n == 50, "sample floor: trips on the 50th sample once the span is past 300 ms");

    reset_test_state();
    mainState = 2;
    for (int k = 0; k < 1000; k++) wq086_tick(0.0f, 12.0f, NAN);
    check(mainState == 2 && !encLossWindowOpen, "non-finite power: never opens");

    reset_test_state();
    mainState = 2;
    for (int k = 0; k < 1000; k++) wq086_tick(0.0f, 12.0f, 2.0f);
    check(mainState == 2 && encLossMaxMs == 0u && !encLossWindowOpen, "power exactly 2.0 W: not over the bound");
    for (int k = 0; k < 1000; k++) wq086_tick(0.0f, 5.99f, 20.0f);
    check(mainState == 2 && !encLossWindowOpen, "current 5.99 A: under the gate");
    for (int k = 0; k < 1000; k++) wq086_tick(0.0f, -12.0f, 20.0f);
    check(mainState == 99 && error_code == ERR_ENC_LOSS, "current -12 A: the gate is on |current| (latches)");

    // An earlier threshold fault keeps the first cause: OV_BATT on the trip pass.
    reset_test_state();
    mainState = 2;
    for (int k = 0; k < 300; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    check(mainState == 2, "first cause (setup): 300 ticks, one short of the trip");
    V_batt = 9.0f;
    wq086_tick(0.0f, 12.0f, 20.0f);
    check(mainState == 99 && error_code == 0x06 && encLossTripCount == 0u,
          "first cause: an over-voltage on the same pass latches ERR_OV_BATT (0x06) first; the guard is skipped");
    reset_test_state();
}

// -- 7. the inverted encoder still flips without the new fault -----------------------------------

static void test_wq086_inverted_encoder_flips_first() {
    test_group("WQ-086: an inverted encoder (published -|v| against +12 A) still flips the direction sense "
               "and the encoder loss guard does not fire first");
    for (int start = 0; start < 2; start++) {
        reset_test_state();
        mainState = 2;
        float vTrue = start == 0 ? 0.0f : 0.60f;   // from standstill, and from the fw v28 fixture's 0.6 m/s
        long flipTick = -1;
        for (int k = 1; k <= 3000; k++) {
            vTrue += 2.0f * 0.001f;                 // 2 m/s^2 on the rail
            encVelHaveValid = true;
            wq086_tick(-vTrue, 12.0f, 2.5f + 20.0f * vTrue);
            updateEncoderDirectionSense();
            if (encDirFlipCount > 0) { flipTick = k; break; }
            if (mainState != 2) break;
        }
        check(flipTick > 0 && encDirSign == -1,
              start == 0 ? "inverted from standstill: the direction detector flips"
                         : "inverted from 0.6 m/s: the direction detector flips");
        check(error_code == ERR_NONE && mainState == 2 && encLossTripCount == 0u,
              start == 0 ? "inverted from standstill: no encoder-loss fault before the flip"
                         : "inverted from 0.6 m/s: no encoder-loss fault before the flip");
        if (start == 0)
            check(encLossMaxMs >= 47u && encLossMaxMs <= 50u,
                  "inverted from standstill: the guard's window opened and closed at |v| = 0.10 m/s (50 ms)");
    }
    reset_test_state();
}

// -- 8. the 'S' dump line -----------------------------------------------------------------------

static void test_wq086_status_dump() {
    test_group("WQ-086: the State-98 'S' dump prints the guard state (armed, window, trips)");
    reset_test_state();
    mainState = 98; manualMotorMode = MOTOR_TEST_VELOCITY;
    for (int k = 0; k < 120; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    Serial.tx_clear();
    printTestStatus();
    check(Serial.tx_contains("encLossGuard:       armed=Y window=119/300ms n=120 dips=0/4 maxMiss=0ms trips=0 P@trip=0.0W"),
          "'S': armed, the open window's age and count, no trip");
    for (int k = 0; k < 400 && mainState == 98; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    Serial.tx_clear();
    printTestStatus();
    check(Serial.tx_contains("trips=1 P@trip=20.0W"), "'S': after the latch, trips=1 and the power at the trip");
    reset_test_state();
}

// -- 9. review round: dip tolerance, +-6.0 A at the gate, millis() wrap ------------------------------

static void test_wq086_dip_tolerance() {
    test_group("WQ-086 review: up to 4 dips per window are absorbed; the fifth closes it; a loop-open "
               "tick closes it at once; dips do not count as samples");
    // (a) four single-tick power dips inside the window: still latches on schedule.
    reset_test_state();
    mainState = 2;
    int n = 0;
    while (mainState == 2 && n < 1000) {
        n++;
        const bool dip = (n % 50 == 0) && n <= 200;          // ticks 50, 100, 150, 200
        wq086_tick(0.0f, 12.0f, dip ? 1.0f : 20.0f);
    }
    check(n == 301 && error_code == ERR_ENC_LOSS,
          "dips within the limit: 4 power dips, the window still latches on its 301st tick");

    // (b) five dips: the fifth closes the window.
    reset_test_state();
    mainState = 2;
    for (n = 1; n <= 301; n++) {
        const bool dip = (n % 50 == 0) && n <= 250;          // ticks 50, 100, 150, 200, 250
        wq086_tick(0.0f, 12.0f, dip ? 1.0f : 20.0f);
    }
    check(mainState == 2 && encLossMaxMs == 248u,
          "one dip over the limit: the fifth (tick 250) closes the window (recorded 248 ms); no trip at 301");
    n = 301;   // ticks run so far (the for loop leaves n one past its last tick)
    while (mainState == 2 && n < 1000) { wq086_tick(0.0f, 12.0f, 20.0f); n++; }
    check(n == 551, "one dip over the limit: the window reopened at tick 251 latches 300 ms later (tick 551)");

    // (c) a loop-open tick closes the window with dips to spare.
    reset_test_state();
    mainState = 98; manualMotorMode = MOTOR_TEST_VELOCITY;
    for (int k = 0; k < 100; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    manualMotorMode = MOTOR_TEST_OFF;
    wq086_tick(0.0f, 12.0f, 20.0f);
    check(!encLossWindowOpen && encLossDips == 0u && encLossMaxMs == 99u && !encLossArmed,
          "loop open for one tick: the window closes at once (no dip used)");

    // (d) a dip is not a sample.
    reset_test_state();
    mainState = 2;
    for (int k = 0; k < 10; k++) wq086_tick(0.0f, 12.0f, 20.0f);
    wq086_tick(0.5f, 12.0f, 20.0f);
    check(encLossWindowOpen && encLossSamples == 10u && encLossDips == 1u,
          "a speed dip: absorbed, the sample count stays 10");
    wq086_tick(0.0f, 0.0f, 20.0f);
    wq086_tick(0.0f, 12.0f, NAN);
    check(encLossWindowOpen && encLossSamples == 10u && encLossDips == 3u,
          "a current dip and a non-finite power dip: absorbed, still 10 samples");
    reset_test_state();
}

static void test_wq086_gate_at_six_amps() {
    test_group("WQ-086 review: exactly +6.0 A and -6.0 A (20 W, v 0) open the window");
    reset_test_state();
    mainState = 2;
    wq086_tick(0.0f, 6.0f, 20.0f);
    check(encLossWindowOpen && encLossSamples == 1u, "+6.0 A: the window opens");
    reset_test_state();
    mainState = 2;
    wq086_tick(0.0f, -6.0f, 20.0f);
    check(encLossWindowOpen && encLossSamples == 1u, "-6.0 A: the window opens");
    reset_test_state();
}

static void test_wq086_millis_wrap() {
    test_group("WQ-086 review: a window spanning the millis() wrap (0xFFFFFFFF -> 0) latches on schedule");
    reset_test_state();
    mainState = 2;
    g_mock_millis = 0xFFFFFFFFu - 150u;
    int n = 0;
    while (mainState == 2 && n < 1000) { wq086_tick(0.0f, 12.0f, 20.0f); n++; }
    check(n == 301 && error_code == ERR_ENC_LOSS && g_mock_millis < 1000u,
          "wrap: opens before the wrap, latches on the 301st tick after it");
    reset_test_state();
}

#else   // HIL_SIM

static void test_wq086_hil_compiled_out() {
    test_group("WQ-086 (HIL build): the guard is compiled out; the runaway signature never trips");
    reset_test_state();
    mainState = 2;
    // The guard is called directly: the HIL detectFaults() would latch ERR_HIL_STALE on this
    // frameless fixture, which is not what is under test.
    for (int k = 1; k <= 3000; k++) {
        g_mock_millis += 1u;
        v_actual = 0.0f; current = 12.0f; P_fc_actual = 0.0f; P_batt_actual = 40.0f;
        encLossGuardTick();
    }
    check(mainState == 2 && error_code == ERR_NONE && !encLossArmed && !encLossWindowOpen,
          "HIL: 3 s at +12 A, v 0, 40 W, no trip and the guard never arms");
    Serial.tx_clear();
    printTestStatus();
    check(Serial.tx_contains("encLossGuard:       off (HIL_SIM)"), "HIL: the 'S' dump says the guard is off");
    reset_test_state();
}

#endif
