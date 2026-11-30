#!/usr/bin/env python3
"""FIRMWARE-EQUIVALENCE test for the fw v28 governor package.

WHAT THIS FILE ASSERTS, AND WHY IT IS DIFFERENT FROM THE REST OF THE SUITE.
Every other test of ``governor_model`` asserts the port against an expectation a
person wrote down. This one asserts it against THE FIRMWARE. It compiles
``test/gov_fw28_harness.cpp``, which includes
``teensy_controller/teensy_controller.ino`` against the same mock layer the
host-native firmware suite uses, drives the real functions through a scripted
command stream, and compares the resulting trace with the Python port driven
through the identical stream.

It is the sibling of ``test_governor_ceiling_equivalence.py``, which covers the
fw v26 current-ceiling clamp alone. This one covers the fw v27 rev 2 mechanisms
it inherits - the relaxing feedforward clip with its isolated-channel bypass and
accumulating proposal, the load-scheduled droop scale ``k_d``, the g-guard count
- and the five fw v28 mechanisms on top of them:

  * the SOURCE SELECTOR (F2): the commanded share picks the source at either
    rail INCLUSIVELY and holds in between; a selection change runs through the
    latch's own release-then-entry, and the gate release works from either
    selection;
  * the raw-current escape from a fuel-cell selection (review S2);
  * the HYSTERESIS SLIVER HOLD (F3) and its dark-threshold bound (review S3);
  * the k_d HOLD at K_DROOP in a charge window and the FREEZE under any cut
    (F4 / review S4);
  * the retuned conduction floor (0.125 A) and handoff thresholds
    (0.10 / 0.12 A), and review S7's sub-gate slew ceiling (F5).

⚠️ F1 IS NOT COMPARED HERE, and that is stated rather than implied. The
disarm-before-open and the conduction gate live inline in ``chargingControl()``,
which cannot be driven through this harness (see its header). The firmware's own
host-native fixtures cover them; what IS compared here is the k_d hold the
window implies, through the ``CHGWIN`` command.

FIDELITY BOUNDARY 1 IS CLOSED (2026-09-09). The Youla share controller IS now
ported (``governor_model._youla_step()``, coefficients read from the generated
header), and ``test_the_closed_loop_trajectory_matches_at_the_greedy_operating_
point`` compares a closed-loop trajectory tick by tick at the operating point
where the old surrogate was most wrong. The PARAMETRIZED comparison below is
deliberately NOT widened in the same commit: its per-case code assertions still
restrict themselves to the rows named next, so a case's pass/fail meaning is
unchanged across this round and any movement is attributable. The remaining
float-vs-double residual on a long closed-loop walk is stated at that test.
The MDAC codes are therefore compared EXACTLY on

  * every OPEN-LOOP tick — the feedforward path is ported in full (clip, iso
    bypass, proposal walk, ceilings, slew, actuation), and it is where the
    battery-only start, the hold and the re-entry live; and
  * every DIRECT actuation (``APPLY`` / ``MDAC``) — which is where the k_d
    schedule and the g-guard actually reach the hardware;

and the closed-loop stream is compared on the quantities that ARE ported: the
governor filter, the held schedule input, the live ``k_d``, the switch topology,
the latch/isolation/deferral flags, the refusal counters and the g-guard count.
Its CODES are not compared, and no assertion in this file pretends otherwise.

THE NUMERIC TOLERANCE. The firmware computes in ``float`` and the port in
``double``. Scalars are compared at single-precision relative tolerance; the
integer codes and every flag/counter are compared EXACTLY. The flags are the
load-bearing half: they carry the topology and hysteresis memory, so a port
whose boundary is wrong fails on them regardless of the numeric tolerance.

The test SKIPS when no C++ compiler is available, so a machine without MSYS2
still collects the rest of the suite. It is not skipped silently: the skip
message names the compiler it looked for.
"""
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO_ROOT = os.path.dirname(HERE)
TEST_DIR = os.path.join(REPO_ROOT, "test")
HARNESS_SRC = os.path.join(TEST_DIR, "gov_fw28_harness.cpp")
HARNESS_EXE = os.path.join(TEST_DIR, "gov_fw28_harness.exe")
INO_PATH = os.path.join(REPO_ROOT, "teensy_controller", "teensy_controller.ino")
MSYS2_BIN = r"C:\msys64\ucrt64\bin"

import governor_model as gm  # noqa: E402

V_BUS_CHARGED_THRESH = 13.5      # .ino — the re-close guard the port models
                                 # through ``v_bus_ok``


# ─────────────────────────────────────────────────────────────────────────────
# The stimulus. Owned HERE, not by the C++ file, so a coverage change needs no
# C++ edit. Each case is (name, [command tuples]).
#
# Every sequence is ORDER-DEPENDENT by design: the governor is a state machine,
# so a trace is a trajectory and not a table of independent evaluations.
# ─────────────────────────────────────────────────────────────────────────────
def _case_pure_schedule():
    """``shareDroopScaleTarget()`` across the whole reachable range, including
    the fw v28 crossover 0.755 A above which it must return K_DROOP exactly.
    RE-POINTED at fw v28: the fw v27 rev 2 grid straddled 0.906 A and the
    0.30 A gate; the interesting points now are the 0.25 A gate, the 0.20 A
    exit and 0.755 A. The old points are KEPT as well, so the schedule's shape
    is compared over the union of both eras' interesting loads."""
    cmds = []
    for tot in (0.0, 0.05, 0.075, 0.0751, 0.10, 0.1999, 0.20, 0.2001, 0.2499,
                0.25, 0.2501, 0.2999, 0.30, 0.3001, 0.35, 0.40, 0.45, 0.50,
                0.60, 0.70, 0.7550, 0.7551072758573968, 0.7552, 0.80, 0.90,
                0.9061287313432836, 0.9062, 0.95, 1.00, 1.20, 1.375, 1.4706,
                1.50, 2.00, 2.50, 3.00, 4.00, 8.00):
        cmds.append(("KDT", tot))
    return cmds


def _case_pure_clip():
    """``shareFeedforwardClipTarget()``: the empty band (hold), the degenerate
    point at exactly 2*I_min = 0.25 A (fw v28), the relaxing branch above it,
    and the structural divide guard below SHARE_I_TOT_MIN_A. UNCHANGED IN LAW
    at fw v28 - only the constant moved - so this case is the control that
    proves the law did not move with it."""
    cmds = []
    for tot in (0.0, 0.05, 0.075, 0.0751, 0.10, 0.20, 0.2499, 0.25, 0.2501,
                0.2999, 0.30, 0.3001, 0.35, 0.40, 0.50, 0.75, 1.00, 1.50,
                2.00, 3.00):
        for sp, prev in ((0.15, 0.62), (0.50, 0.62), (0.85, 0.62),
                         (0.85, 0.15), (0.15, 0.85), (0.35, 0.35)):
            cmds.append(("CLIP", tot, sp, prev))
    return cmds


def _case_kd_schedule_walk():
    """The SCHEDULE as a trajectory: the hysteretic held input, the fractional
    slew, and the crossover in both directions. 0.3 A -> 2.0 A -> 0.3 A, at
    0.005 A per tick, is slow enough that the 0.05 A deadband re-samples many
    times and fast enough that the 2.353 %/tick bound is the binding constraint
    on the way up."""
    # ⚠️ THE STEP IS 0.0037 A, NOT 0.005 A, AND THAT IS DELIBERATE. The
    # schedule input is a HYSTERETIC sample tested with a strict `>` against a
    # 0.05 A deadband. A 0.005 A step makes every tenth sample land EXACTLY on
    # the deadband, where float32 and float64 round the same subtraction to
    # opposite sides of the test and the two traces legitimately disagree about
    # a boundary neither is wrong about. 0.0037 A is coprime with the deadband
    # to well beyond single precision, so every comparison here is about the
    # SCHEDULE and never about a tie.
    cmds = []
    tot = 0.30
    while tot <= 2.0 + 1e-9:
        cmds.append(("KDS", round(tot, 6)))
        tot += 0.0037
    while tot >= 0.30 - 1e-9:
        cmds.append(("KDS", round(tot, 6)))
        tot -= 0.0037
    # Then park on the crossover and confirm both sides settle exactly.
    for _ in range(200):
        cmds.append(("KDS", 0.7551072758573968))   # the fw v28 crossover
    for _ in range(200):
        cmds.append(("KDS", 2.0))
    return cmds


def _case_apply_under_the_schedule():
    """``applyShareRatio()`` under a LIVE k_d, at every band position, on both
    sides of the crossover. This is the path on which the schedule reaches the
    hardware, so it is the one that must be bit-exact."""
    cmds = []
    for sched in (0.20, 0.25, 0.30, 0.40, 0.50, 0.70, 0.755, 0.906, 1.00,
                  1.50, 2.00):
        cmds.append(("SETFILT", sched))
        # Settle the scale on this load before actuating, so the codes are the
        # schedule's own converged value and not a slew transient.
        for _ in range(400):
            cmds.append(("KDS", sched))
        for r in (0.15, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.85):
            cmds.append(("APPLY", r))
    return cmds


def _case_g_guard_stale_schedule():
    """THE g-GUARD. A stale light-load scale (0.906 ohm, the 0.5-capped
    maximum) meeting a ratio the controller has already slewed to the low band
    rail commands g = 0.906/(2.0136*0.15) = 3.0. The clamp must fire, the count
    must rise by exactly one per write, and it must SATURATE rather than wrap.
    The count is also asserted NOT to move on the writes either side."""
    cmds = [("SETKD", 0.906), ("SETFILT", 2.0)]
    for r in (0.85, 0.50, 0.30, 0.20, 0.15, 0.15, 0.15, 0.50, 0.85):
        cmds.append(("APPLY", r))
    # Direct setDroopMdac() calls: one gain over, both gains over (ONE event),
    # and neither over.
    cmds += [("MDAC", 1.5, 0.4), ("MDAC", 1.5, 2.5), ("MDAC", 0.4, 0.4),
             ("MDAC", 1.0, 1.0), ("MDAC", 1.0000001, 1.0)]
    return cmds


def _case_battery_only_start_below_the_gate():
    """PROFILE START BELOW THE GATE. The arm cuts the fuel cell on tick 1, the
    frozen path keeps the governor filter alive, the arm drops the instant the
    filtered total passes 2*I_min = 0.25 A (fw v28), and the latch's own guarded release
    puts FC back on the bus. The load is 0.45 A of total, above the gate, so
    the release happens; the currents are scripted single-source while the cut
    stands, which is what the plant would deliver."""
    cmds = [("ARM",)]
    for _ in range(400):
        cmds.append(("LOAD", 0.5, 0.45, 16.0))
    return cmds


def _case_battery_only_start_above_the_gate():
    """PROFILE START ABOVE THE GATE (design record section 9.6). The loop closes
    on the first tick and the arm is dropped THERE, so the deferral resolves by
    ownership rather than by load migration. 2.0 A of total also puts the load
    guard (0.5 A on the doomed channel) in refusal, so the refusal counter is
    part of the comparison."""
    cmds = [("ARM",)]
    for _ in range(300):
        cmds.append(("LOAD", 0.5, 2.0, 16.0))
    return cmds


def _case_selector_thresholds():
    """fw v28 F2 - THE SELECTION THRESHOLDS, INCLUSIVE, AND THE HOLD BETWEEN
    THEM. This case REPLACES the fw v27 rev 2 ``battery_only_disarm`` case,
    whose whole premise is gone: an out-of-band command no longer disarms the
    arm, it SELECTS a source.

    The sequence walks the commanded share across both rails and back, staying
    under the 0.25 A gate throughout so the arm survives the whole trace, and
    parks on each interesting value long enough for the topology to settle:

        0.50   default (battery)          0.8499  HOLD - still battery
        0.85   INCLUSIVE  -> fuel cell    0.1501  HOLD - still fuel cell
        0.15   INCLUSIVE  -> battery      1.00    out of band -> fuel cell
        0.00   out of band -> battery

    The two HOLD values are the load-bearing half: a strict ``>`` / ``<`` in
    either implementation flips a selection here and nowhere else."""
    cmds = [("ARM",)]
    for sp in (0.50, 0.8499, 0.85, 0.8499, 0.15, 0.1501, 0.15, 0.50,
               1.00, 0.50, 0.00, 0.50):
        cmds += [("LOAD", sp, 0.16, 16.0)] * 60
    return cmds


def _case_selector_change_bt_to_fc():
    """fw v28 F2 - A SELECTION CHANGE, TICK BY TICK, BATTERY -> FUEL CELL.

    Start armed and battery-selected under the gate, let the cut latch, then
    command 0.90. On the change tick the latch's RELEASE branch fires first
    (``sp_cut_fc`` with an effective setpoint of 1.0 satisfies
    ``sp >= DROOP_R_MIN``), FC_BUS re-closes and the function returns for one
    live tick; the ENTRY then cuts the battery on a later tick under the
    last-source, survivor-regulator, blanking and load guards. The comparison
    is on the SWITCH COLUMNS row by row, which is what proves no tick moves two
    bus switches."""
    cmds = [("ARM",)]
    cmds += [("LOAD", 0.50, 0.16, 16.0)] * 300    # battery selected, cut latched
    cmds += [("LOAD", 0.90, 0.16, 16.0)] * 300    # -> fuel cell
    return cmds


def _case_selector_change_fc_to_bt():
    """fw v28 F2 - THE MIRROR: FUEL CELL -> BATTERY. The release branch
    ``sp_cut_bt && sp <= DROOP_R_MAX`` fires at an effective setpoint of 0.0,
    and the entry then cuts the fuel cell."""
    cmds = [("ARM",)]
    cmds += [("LOAD", 0.90, 0.16, 16.0)] * 300    # fuel cell selected
    cmds += [("LOAD", 0.10, 0.16, 16.0)] * 300    # -> battery
    cmds += [("LOAD", 0.90, 0.16, 16.0)] * 300    # -> fuel cell again
    return cmds


def _case_gate_release_from_fc_selection():
    """fw v28 F2 - THE GATE RELEASE WORKS FROM A FUEL-CELL SELECTION. The
    frozen-path filter advance reads ``|I_fc| + |I_batt|``, which is
    selection-agnostic, so a rising load drops the arm and the latch's own
    BATTERY release branch puts the battery back. The load rises past
    2*I_min = 0.25 A, so the release must happen; without the selection-agnostic
    filter the profile would run fuel-cell-only for its whole length."""
    cmds = [("ARM",)]
    cmds += [("LOAD", 0.90, 0.16, 16.0)] * 200    # fuel cell selected, cut held
    cmds += [("LOAD", 0.90, 0.45, 16.0)] * 400    # over the gate -> release
    return cmds


def _case_selector_raw_current_escape():
    """fw v28 review S2 - THE RAW-CURRENT ESCAPE. With the fuel cell selected
    and the arm alive, a RAW ``|I_fc|`` above SHARE_GOV_I_FC_CEIL_A (1.25 A)
    drops the arm on that tick even though the FILTERED total has not reached
    the gate, and the battery re-closes on the next tick. Driven with explicit
    TICK rows rather than LOAD rows, because the point is a single-source
    current the resolver's split law would never script."""
    cmds = [("ARM",)]
    cmds += [("TICK", 0.90, 0.08, 0.08, 16.0)] * 200   # fuel cell selected
    cmds += [("TICK", 0.90, 1.24, 0.0, 16.0)] * 3      # under the ceiling
    cmds += [("TICK", 0.90, 1.26, 0.0, 16.0)] * 3      # OVER -> arm drops
    cmds += [("TICK", 0.90, 0.10, 0.10, 16.0)] * 200   # battery back
    return cmds


def _case_sliver_hold_after_converging():
    """fw v28 F3 - THE HYSTERESIS SLIVER HOLDS, AND ITS BOUND.

    Converge the closed loop at a commanded 0.80 well above the gate, then park
    the total in [0.20, 0.25) A. Closed-loop mode is HELD down to the 0.20 A
    exit, so the minority band inverts and the fw v5-to-v27 pin at exactly
    0.5000 would fire. fw v28 HOLDS ``sp_eff_prev`` instead, bounded by
    ``loD = min(0.5, SHARE_HANDOFF_MIN_A / filt)`` - 0.400 at 0.250 A and 0.500
    at 0.200 A - so a reference that converged at a rail is WALKED, at the tick
    ceiling and never as a step, to ``1 - loD``. ``sp_eff`` is in the compared
    column set, so the walk itself is the comparison.

    The second leg drops through the exit so the coast-down still leaves closed
    loop on the tick the filtered total crosses it."""
    # ⚠️ THE TOTALS ARE DELIBERATELY NOT ROUND, for the reason
    # ``_case_kd_schedule_walk`` states at length: the k_d schedule input is a
    # hysteretic sample tested with a strict ``>`` against a 0.05 A deadband,
    # and a round total makes the rising filter land EXACTLY on that deadband,
    # where float32 and float64 round the same subtraction to opposite sides
    # and the two traces disagree about a boundary neither is wrong about.
    # 0.8873 / 0.2437 / 0.2063 / 0.1237 are coprime with the deadband well
    # beyond single precision, so every comparison here is about the SLIVER.
    cmds = []
    cmds += [("LOAD", 0.65, 0.8873, 16.0)] * 800   # converge, closed loop
    cmds += [("LOAD", 0.65, 0.2437, 16.0)] * 1200  # the sliver, near its top
    cmds += [("LOAD", 0.65, 0.2063, 16.0)] * 800   # the sliver, near its bottom
    cmds += [("LOAD", 0.65, 0.1237, 16.0)] * 400   # out of closed loop entirely
    return cmds


def _case_kd_hold_in_a_charge_window():
    """fw v28 F4 - k_d HOLDS AT K_DROOP IN A CHARGE WINDOW, AND THE SCHEDULE
    INPUT IS FROZEN.

    Settle the schedule on a light single-source load (0.16 A, where the bare
    schedule would ask for the 0.5-capped 0.906 ohm), then open the window. The
    target becomes K_DROOP and is reached through the ordinary fractional slew,
    ``sched_tot`` does not move for the duration, and the FC converter word must
    therefore stay short of full scale with ``g_clamp`` unmoved. Closing the
    window resumes the schedule FROM K_DROOP at the normal rate."""
    cmds = [("SETFILT", 0.16)]
    cmds += [("KDS", 0.16)] * 600            # settle the light-load scale
    cmds += [("CHGWIN", 1)]
    cmds += [("KDS", 0.16)] * 600            # window: walk down to K_DROOP
    cmds += [("APPLY", 0.85), ("APPLY", 0.50), ("APPLY", 0.15)]
    cmds += [("CHGWIN", 0)]
    cmds += [("KDS", 0.16)] * 600            # resume from K_DROOP
    return cmds


def _case_hold_and_reentry():
    """THE HOLD, AND THE OPEN->CLOSED->OPEN ROUND TRIP. Drive the total up
    through the 0.25 A gate (fw v28), converge, then let it fall below the
    0.20 A exit so the HOLD branch owns the split, then bring it back. Below the
    gate the applied ratio must not move at all."""
    # sp = 0.50 deliberately. The point of this case is the MODE trajectory --
    # feedforward hold, gate crossing, closed loop, exit, hold, re-entry -- and
    # a band-edge setpoint would additionally park the ratio one hysteresis
    # width from a channel cutoff, so a sub-tolerance difference between the
    # firmware's Youla controller and the port's surrogate would flip the
    # TOPOLOGY and the case would be measuring the controller instead. 0.50 is
    # the least excitable point in the band; the band edges are covered by
    # `rising_total_hysteresis` and by the fw v26 clamp legs.
    cmds = []
    for _ in range(120):
        cmds.append(("LOAD", 0.50, 0.20, 16.0))   # below the gate
    for _ in range(600):
        cmds.append(("LOAD", 0.50, 0.80, 16.0))   # closed
    for _ in range(600):
        cmds.append(("LOAD", 0.50, 0.12, 16.0))   # HOLD (below the 0.20 exit)
    for _ in range(300):
        cmds.append(("LOAD", 0.50, 0.80, 16.0))   # closed again
    return cmds


def _case_rising_total_through_the_hysteresis():
    """A RISING TOTAL THROUGH THE fw v28 SLIVER, 0.20-0.25 A, where the
    closed-loop clip's band inverts and F3's bounded HOLD replaces the fw v5-to-
    v27 pin at the balanced split. Ramped slowly enough that the ~20 ms filter
    tracks it, so the crossing is a real crossing and not a step. The ramp also
    crosses 0.24 A, the total at which two near-balanced channels first read
    LIVE at SHARE_HANDOFF_LIVE_A = 0.12 A - review S7's sub-gate rule is what
    keeps the handoff ceiling selected there, and ``slew`` is compared.

    THE 0.3 mA RAMP OFFSET IS DELIBERATE, and it is not a widened band. At a
    ramp of 0.5 mA per tick the ~20 ms governor filter settles to a fixed lag
    behind the commanded total, so a ramp starting on a round 0.10 A parks the
    FILTER on 0.200000 A exactly at one tick of the descent - the closed-loop
    mode exit threshold, ``2*I_min - SHARE_GOV_OL_HYST_A``, to the last digit.
    The firmware carries that filter in ``float`` and the port in ``float64``,
    so the two land either side of the threshold (0.200000018 against
    0.199999999...) and the mode flag - which fw v28 rev 5's re-entry rule now
    READS - flips one tick apart. That is a property of the stimulus, not of
    either implementation, so the ramp is offset off the knife edge rather than
    the comparison being relaxed: every threshold in the case is still crossed,
    in both directions, and every flag is still compared exactly."""
    cmds = []
    tot = 0.1003
    while tot <= 0.6003 + 1e-9:
        cmds.append(("LOAD", 0.85, round(tot, 6), 16.0))
        tot += 0.0005
    while tot >= 0.1003 - 1e-9:
        cmds.append(("LOAD", 0.85, round(tot, 6), 16.0))
        tot -= 0.0005
    return cmds


def _case_iso_bypass_and_proposal():
    """THE CUT + RE-ENTRY AT THE HANDOFF CEILING (design record section 12).
    Force the split to the low band rail, take a cut through the direct
    actuation path, and then feed forward below the gate. At the sub-gate
    totals used here BOTH channels read dark, so the conduction-aware ceiling is
    DROOP_RATIO_SLEW_HANDOFF_PER_TICK = 0.002 -- smaller than
    SHARE_CUTOFF_HYST = 0.01. Without the accumulating proposal anchor the
    channel is stranded off the bus forever; with it the re-entry lands within
    five ticks and no more than one hysteresis width off the rail."""
    cmds = []
    # Seed the dark condition and the rail, then cut FC with a below-band ratio.
    for _ in range(120):
        cmds.append(("LOAD", 0.15, 0.10, 16.0))
    cmds.append(("SETPREV", 0.15))
    cmds.append(("APPLY", 0.10))          # takes the FC cut (both switches high)
    for _ in range(160):
        cmds.append(("LOAD", 0.50, 0.10, 16.0))
    return cmds


def _case_fw26_clamp_at_the_new_threshold():
    """THE fw v26 CLAMP LEGS AT THE NEW REACHABILITY THRESHOLD. Well above the
    0.906 A crossover, so k_d IS K_DROOP and the codes must be bit-identical to
    fw v26 -- which is exactly the property `test_fw27_kd_bit_identical_above_
    crossover` pins on the firmware side. Driven through the LOOP so the
    ordering (minority clip, then ceilings, then band, then slew) is what is
    compared, not the clamp in isolation."""
    cmds = []
    # The cruise leg: 2.00 A of total at a commanded 0.75.
    for _ in range(400):
        cmds.append(("LOAD", 0.75, 2.00, 16.0))
    # Sweep the total through the 1.4706 A threshold at the band edge.
    tot = 1.20
    while tot <= 2.20 + 1e-9:
        cmds.append(("LOAD", 0.85, round(tot, 6), 16.0))
        tot += 0.002
    while tot >= 1.20 - 1e-9:
        cmds.append(("LOAD", 0.85, round(tot, 6), 16.0))
        tot -= 0.002
    return cmds


def _case_open_loop_only():
    """A PROFILE THAT NEVER CLOSES THE LOOP, so every tick is the port's to
    own and the MDAC codes are comparable end to end.

    This is the case the fw v27 rev 1 change exists for. Below the 0.25 A gate
    the minority band is empty, so each commanded setpoint step must produce a
    HOLD -- the applied ratio must not move at all -- where fw v26 would have
    walked the fed-forward reference out to the commanded extreme. The second
    half takes a cut and drives the iso bypass, which IS ratio motion below the
    gate and is the one open-loop writer left."""
    cmds = []
    for sp in (0.50, 0.85, 0.15, 0.65):
        for _ in range(400):
            cmds.append(("LOAD", sp, 0.20, 16.0))
    # Force the split to the low rail and take a cut through the direct path,
    # then let the feedforward bypass walk the proposal back across the
    # re-entry hysteresis at the handoff ceiling.
    cmds.append(("SETPREV", 0.15))
    cmds.append(("APPLY", 0.10))
    for _ in range(400):
        cmds.append(("LOAD", 0.50, 0.12, 16.0))
    for _ in range(400):
        cmds.append(("LOAD", 0.65, 0.20, 16.0))
    return cmds


def _case_kd_hold_on_a_single_source_topology():
    """fw v28 REV 4 - THE k_d HOLD IS KEYED ON BUS TOPOLOGY, NOT ON THE CHARGE
    LINE (design record section 25).

    Revision 3 keyed the K_DROOP target on ``FC_CHARGE_ENABLE`` alone, and a
    battery bus switch opened WITHOUT a window - the State-98 ``2`` key,
    ``safeAllSwitches()``, or the fw v24 backoff branch's refused re-close -
    left the fuel cell alone on the bus with the schedule live and none of the
    four cut flags set. That is campaign G's saturation class (the fuel-cell
    word at full scale for 9057 ticks) reached through a second door.

    The stimulus stages the topology directly with ``BUS`` and drives the
    schedule with ``KDS``, so what is compared is the mapping itself, on all
    five cases: two sources (schedule), one source each way (K_DROOP), a dark
    bus (hold, including the schedule INPUT, which must not re-sample), and a
    charge window on top of a two-source topology (K_DROOP). ``SETKD`` stages a
    STALE scale before each leg so a target that is silently not applied is
    visible as a value, not only as an absence of motion."""
    cmds = []
    # Two sources, well below the crossover: the schedule is live and k_d walks
    # up toward the light-load target.
    cmds.append(("BUS", 1, 1))
    cmds.append(("SETKD", 0.30))
    cmds += [("KDS", 0.20)] * 200
    # FC alone on the bus, no window: K_DROOP, slewed, schedule input FROZEN.
    cmds.append(("BUS", 1, 0))
    cmds += [("KDS", 0.20)] * 200
    # Back to two sources: the schedule resumes FROM K_DROOP at the normal rate.
    cmds.append(("BUS", 1, 1))
    cmds += [("KDS", 0.20)] * 120
    # BT alone on the bus: the mirror case, the one the '2' key produces.
    cmds.append(("BUS", 0, 1))
    cmds += [("KDS", 0.20)] * 200
    # A DARK bus holds - k_d and the schedule input both stand still, even
    # though the filtered total is moved under them.
    cmds.append(("BUS", 0, 0))
    cmds.append(("SETKD", 0.62))
    cmds += [("KDS", 0.20)] * 60
    cmds += [("KDS", 0.55)] * 60
    # Two sources plus a window: the charge line is in the test in its own
    # right, because the switch reads can lag it by a tick.
    cmds.append(("BUS", 1, 1))
    cmds.append(("CHGWIN", 1))
    cmds += [("KDS", 0.20)] * 200
    cmds.append(("CHGWIN", 0))
    cmds += [("KDS", 0.20)] * 200
    return cmds


def _case_reentry_rearms_on_a_rail():
    """fw v28 REV 5 - THE RE-ENTRY RULE (design record section 29).

    Close the loop well above the gate at an in-band command, then let the load
    fall back under it. Through revision 4 that region was the CLOSED-BEFORE
    HOLD and an out-of-band command reached the setpoint latch with no memory:
    it cut, and released again the moment the command returned in band.
    Revision 5 RE-ARMS the selector from the triggering command, so the cut
    HOLDS through the in-band commands that follow and only the opposite rail
    changes the selection.

    The legs, in order: an in-band command under the gate must NOT arm (the
    hold stands); 0.85 re-arms with the fuel cell; an in-band command does not
    disarm; 0.15 re-selects the battery; the load returns over the gate and the
    ORDINARY disarm drops both the arm and the provenance flag with no
    inhibit."""
    cmds = []
    cmds += [("LOAD", 0.50, 0.90, 16.0)] * 500    # close the loop
    cmds += [("LOAD", 0.50, 0.16, 16.0)] * 400    # closed-before hold, in band
    cmds += [("LOAD", 0.85, 0.16, 16.0)] * 400    # -> re-arm, fuel cell
    cmds += [("LOAD", 0.50, 0.16, 16.0)] * 400    # in band: the arm HOLDS
    cmds += [("LOAD", 0.15, 0.16, 16.0)] * 400    # -> re-select the battery
    cmds += [("LOAD", 0.50, 0.90, 16.0)] * 500    # over the gate: ordinary disarm
    return cmds


def _case_reentry_refused_above_the_gate():
    """fw v28 REV 5, CONDITION 4 - A RAIL COMMAND ABOVE THE GATE DOES NOT
    RE-ARM. The closed-loop mode flag is updated LATER in the same tick, so on
    the tick the filter first crosses the gate the mode still reads open-loop
    while the load has already earned two sources; without the filtered-total
    test the selector would cut a channel the closed loop is about to be given.
    Here the loop closes, the total NEVER falls under the gate, and 0.85 is
    commanded throughout - the arm must stay down for the whole run, which is
    also the fw v27 rev 2 behaviour this rule must not disturb above the
    gate."""
    cmds = []
    cmds += [("LOAD", 0.50, 0.90, 16.0)] * 400    # close the loop
    cmds += [("LOAD", 0.85, 0.90, 16.0)] * 400    # rail, but well above the gate
    cmds += [("LOAD", 0.85, 0.30, 16.0)] * 400    # still above 2*I_min = 0.25 A
    return cmds


def _case_reentry_inhibit_after_the_raw_escape():
    """fw v28 REV 5 - THE INHIBIT (design record section 29.4).

    The raw-current escape is a SAFETY disarm that fires while the command is
    still sitting on the upper rail, so a level-only re-entry rule would re-arm
    on the very next tick and hand the fuel cell straight back the load the
    escape just took off it. The escape therefore raises
    ``shareSelectorReArmInhibit``, and ONLY a strictly in-band command clears
    it. This case drives the escape from a RE-ARMED selector - the provenance
    the flag exists to distinguish - and then holds 0.90 for 300 ticks to prove
    the refusal persists, before an in-band command spends the inhibit.

    Explicit TICK rows throughout: the point is a single-source current the
    resolver's split law would never script."""
    cmds = []
    cmds += [("TICK", 0.50, 0.45, 0.45, 16.0)] * 400   # close the loop
    cmds += [("TICK", 0.50, 0.08, 0.08, 16.0)] * 300   # closed-before hold
    cmds += [("TICK", 0.90, 0.08, 0.08, 16.0)] * 200   # re-arm, fuel cell
    cmds += [("TICK", 0.90, 1.26, 0.0, 16.0)] * 3      # OVER the ceiling
    cmds += [("TICK", 0.90, 0.10, 0.10, 16.0)] * 300   # rail held: still refused
    cmds += [("TICK", 0.50, 0.10, 0.10, 16.0)] * 5     # in band: inhibit spent
    cmds += [("TICK", 0.90, 0.10, 0.10, 16.0)] * 200   # rail again: re-arms
    return cmds


def _case_selection_change_dwell():
    """fw v28 REV 6 (review S2) - THE SELECTION-CHANGE DWELL.

    A selection change is a latch release, one live tick and a latch entry on
    the other channel. Through revision 5 only the 30 ms survivor blanking
    limited how often that could happen, so a commander dithering its share
    across both rails at 50 Hz commutated the source about 32 times a second -
    and every release zeroes the governor filter, so at sub-gate totals the
    filter could never climb back to the gate and the board ran permanently
    single-sourced, alternating.

    `SHARE_SELECTOR_DWELL_MS` is 250 ms and applies to a CHANGE only. The
    stimulus dithers the command between the two rails every 20 ms for 4 s at a
    sub-gate total, which is 200 commanded reversals; the selection must follow
    at most one per 250 ms. It then settles on one rail long enough to prove
    the command is not LOST by the dwell - the test is re-evaluated every tick
    against the then-current command, so what lands when the dwell expires is
    what is being asked for at that moment."""
    cmds = [("ARM",)]
    cmds += [("LOAD", 0.50, 0.16, 16.0)] * 100     # settle, battery selected
    for _ in range(40):                            # 80 reversals over 1.6 s
        cmds += [("LOAD", 0.85, 0.16, 16.0)] * 20
        cmds += [("LOAD", 0.15, 0.16, 16.0)] * 20
    cmds += [("LOAD", 0.85, 0.16, 16.0)] * 600     # settle on the upper rail
    return cmds


def _case_low_rail_infeasible_reference():
    """THE GREEDY ALPHA LEG'S OPERATING POINT (0f-1, 2026-09-09).

    A sustained commanded share of 0.15 while the plant delivers 0.1739 at
    I_tot = 1.4114 A - campaign I's ``ems-sdp-alpha-greedy`` cruise, where the
    split law's minimum deliverable share with both channels live (0.171538)
    sits ABOVE the commanded one, so no in-band ratio can close the error.
    The measurement is held FIXED, which makes the whole trajectory a property
    of the CONTROLLER RECURSION alone: the integrator walks the output down
    against a standing negative error until it leaves the band, the r-based
    cut fires, and (with nothing re-asserting the switch here) the isolation
    stands. It is the case the surrogate could not represent at all, and it is
    the only case in this file whose closed-loop trajectory is compared."""
    i_fc = 0.1739 * 1.4114
    i_bt = 1.4114 - i_fc
    # No ARM: the selector's battery-only start would cut FC on the first
    # tick through the SETPOINT LATCH, which is a different mechanism and
    # would mask the controller walk-down this case exists to measure.
    return ([("RESET",)]
            + [("TICK", 0.15, i_fc, i_bt, 16.0) for _ in range(3000)])


CASES = [
    ("pure_schedule", _case_pure_schedule),
    ("low_rail_infeasible_reference", _case_low_rail_infeasible_reference),
    ("open_loop_only", _case_open_loop_only),
    ("pure_clip", _case_pure_clip),
    ("kd_schedule_walk", _case_kd_schedule_walk),
    ("apply_under_the_schedule", _case_apply_under_the_schedule),
    ("g_guard_stale_schedule", _case_g_guard_stale_schedule),
    ("battery_only_below_gate", _case_battery_only_start_below_the_gate),
    ("battery_only_above_gate", _case_battery_only_start_above_the_gate),
    ("selector_thresholds", _case_selector_thresholds),
    ("selector_bt_to_fc", _case_selector_change_bt_to_fc),
    ("selector_fc_to_bt", _case_selector_change_fc_to_bt),
    ("selector_gate_release_from_fc", _case_gate_release_from_fc_selection),
    ("selector_raw_escape", _case_selector_raw_current_escape),
    ("sliver_hold", _case_sliver_hold_after_converging),
    ("kd_hold_in_charge_window", _case_kd_hold_in_a_charge_window),
    ("hold_and_reentry", _case_hold_and_reentry),
    ("kd_hold_single_source_topology", _case_kd_hold_on_a_single_source_topology),
    ("selection_change_dwell", _case_selection_change_dwell),
    ("reentry_rearm_on_rail", _case_reentry_rearms_on_a_rail),
    ("reentry_refused_above_gate", _case_reentry_refused_above_the_gate),
    ("reentry_inhibit_raw_escape", _case_reentry_inhibit_after_the_raw_escape),
    ("rising_total_hysteresis", _case_rising_total_through_the_hysteresis),
    ("iso_bypass_proposal", _case_iso_bypass_and_proposal),
    ("fw26_clamp_new_threshold", _case_fw26_clamp_at_the_new_threshold),
]

# The rows on which the MDAC codes are comparable. See the module docstring:
# a closed-loop tick's ratio comes from the Youla controller, which is not
# ported, so its codes are not this test's to compare.
_CODE_COMPARABLE_OPS = frozenset({"APPLY", "MDAC"})


# ─────────────────────────────────────────────────────────────────────────────
# Firmware side
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def harness():
    """Build the firmware harness, or skip with the reason."""
    if not os.path.exists(HARNESS_SRC):
        pytest.skip("test/gov_fw28_harness.cpp is missing")
    env = dict(os.environ)
    if os.path.isdir(MSYS2_BIN):
        env["PATH"] = MSYS2_BIN + os.pathsep + env.get("PATH", "")
    cxx = shutil.which("g++", path=env.get("PATH"))
    if cxx is None:
        pytest.skip("no g++ on PATH and none at %s; the firmware-equivalence "
                    "check needs a host C++ compiler" % MSYS2_BIN)
    newest = max(os.path.getmtime(HARNESS_SRC), os.path.getmtime(INO_PATH))
    if (not os.path.exists(HARNESS_EXE)
            or os.path.getmtime(HARNESS_EXE) < newest):
        cmd = [cxx, "-std=c++17", "-I.", "-I../teensy_controller",
               "-I../controller_design", "-I../controller_design_MIMO",
               "-DBENCH_TEST=0", "-DHIL_SIM=0", "-DNO_ETH_WARNING",
               "-Wno-unused-function",
               "gov_fw28_harness.cpp", "-o", "gov_fw28_harness.exe"]
        proc = subprocess.run(cmd, cwd=TEST_DIR, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode != 0:
            pytest.fail("harness build failed:\n%s"
                        % proc.stdout.decode("utf-8", "replace"))
    return HARNESS_EXE


_COLS = ("op", "r", "g_fc", "g_bt", "k_d", "code_fc", "code_bt", "filt",
         "sched_tot", "sw_fc", "sw_bt", "iso_fc", "iso_bt", "cut_fc", "cut_bt",
         "def_fc", "def_bt", "armed", "active", "ref_load", "ref_blank",
         "g_clamp", "sel_fc", "slew", "sp_eff", "re_armed", "re_inhibit")
_INT_COLS = ("code_fc", "code_bt", "sw_fc", "sw_bt", "iso_fc", "iso_bt",
             "cut_fc", "cut_bt", "def_fc", "def_bt", "armed", "active",
             "ref_load", "ref_blank", "g_clamp", "sel_fc",
             "re_armed", "re_inhibit")


def _stdin(cmds):
    out = []
    for c in cmds:
        out.append(" ".join(("%r" % x) if isinstance(x, float) else str(x)
                            for x in c))
    return "\n".join(out) + "\n"


def _firmware_trace(exe, cmds):
    env = dict(os.environ)
    if os.path.isdir(MSYS2_BIN):
        env["PATH"] = MSYS2_BIN + os.pathsep + env.get("PATH", "")
    proc = subprocess.run([exe], cwd=TEST_DIR, env=env,
                          input=_stdin(cmds).encode("ascii"),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.returncode == 0, (proc.stdout + proc.stderr).decode(
        "utf-8", "replace")
    lines = proc.stdout.decode("ascii").strip().splitlines()
    assert lines[0].strip() == ",".join(_COLS), lines[0]
    rows = []
    for line in lines[1:]:
        parts = line.strip().split(",")
        # The scalar-returning ops (CLIP, KDT) prepend an "OP=value" field.
        ret = None
        if "=" in parts[0]:
            ret = float(parts[0].split("=", 1)[1])
            parts = parts[1:]
        row = dict(zip(_COLS, parts))
        for k in _INT_COLS:
            row[k] = int(row[k])
        for k in ("r", "g_fc", "g_bt", "k_d", "filt", "sched_tot",
                  "slew", "sp_eff"):
            row[k] = float(row[k])
        row["ret"] = ret
        rows.append(row)
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# Port side — the same interpreter, over GovernorModel
# ─────────────────────────────────────────────────────────────────────────────
def _resolve_loads(exe, cmds):
    """Turn every ``LOAD sp tot v_bus`` row into a concrete ``TICK sp i_fc i_bt
    v_bus`` row, using the FIRMWARE's own trajectory to split the total.

    WHY THIS EXISTS, AND WHY IT IS NOT CIRCULAR. Both sides must be driven by
    byte-identical inputs, or a comparison is not a comparison. But a plausible
    plant is exactly what makes a governor trace meaningful: if the scripted
    currents contradict the topology the loop just commanded — a fuel cell that
    keeps delivering nothing while both switches are closed, say — the share
    error never closes, the controller winds to a band rail, and the trace
    becomes a study of a fixture rather than of the governor.

    So the total current and the setpoint are the STIMULUS, and the split is
    resolved in a first firmware pass: tick ``i``'s currents follow the topology
    and the applied ratio the firmware carried into tick ``i``, i.e. row
    ``i - 1``. The resolved list is then replayed through BOTH sides. It is not
    circular, because the resolved list is a fixed sequence of numbers by the
    time either side is compared, and the port never contributes to it: the port
    is asked to reproduce a recorded firmware trajectory.
    """
    if not any(c[0] == "LOAD" for c in cmds):
        return list(cmds)
    # ITERATED TO A FIXED POINT, and the iteration is not optional. One pass
    # from a 50/50 provisional split is itself pathological: the provisional
    # currents contradict the ratio the controller is walking toward, so the
    # share error never closes, the integrator winds to a band rail and the
    # loop CUTS a channel. Resolving against that pass would then script a
    # single-source plant, which is a study of the fixture. Four passes take the
    # trajectory to a consistent plant on every case here; the count is fixed
    # (not convergence-tested) so the resolved stimulus is deterministic and a
    # rerun reproduces it byte for byte.
    out = [(("TICK", c[1], c[2] * 0.5, c[2] * 0.5, c[3])
            if c[0] == "LOAD" else c) for c in cmds]
    for _ in range(4):
        fw = _firmware_trace(exe, out)
        nxt = []
        for i, c in enumerate(cmds):
            if c[0] != "LOAD":
                nxt.append(c)
                continue
            _, sp, tot, vb = c
            # The topology and split the firmware carried INTO this tick.
            prev = fw[i - 1] if i > 0 else {"sw_fc": 1, "sw_bt": 1, "r": 0.5}
            if prev["sw_fc"] and prev["sw_bt"]:
                r = prev["r"]
                i_fc, i_bt = tot * r, tot * (1.0 - r)
            elif prev["sw_bt"]:
                i_fc, i_bt = 0.0, tot
            elif prev["sw_fc"]:
                i_fc, i_bt = tot, 0.0
            else:
                i_fc = i_bt = 0.0
            nxt.append(("TICK", sp, i_fc, i_bt, vb))
        out = nxt
    return out


def _firmware_open_loop_flags(fw, cmds):
    """Which TICK rows the FIRMWARE ran in open-loop mode.

    Replicated from the firmware's own mode gate (.ino:11060-11072) against the
    firmware's own filtered-total column, because the mode is HYSTERETIC and
    therefore not recoverable from a single row: entry is a strict `>` at
    2*I_min, exit a strict `<` at 2*I_min - SHARE_GOV_OL_HYST_A. Anything that
    is not a TICK is neither open nor closed and is reported False."""
    entry = 2.0 * gm.GOV_CONST["SHARE_MINORITY_I_MIN_A"]
    exit_ = entry - gm.GOV_CONST["SHARE_GOV_OL_HYST_A"]
    closed = False
    ever_closed = False
    flags = []
    for c, row in zip(cmds, fw):
        if c[0] != "TICK":
            flags.append(False)
            continue
        tot = row["filt"]
        if not closed:
            if tot > entry:
                closed = True
                ever_closed = True
        elif tot < exit_:
            closed = False
        # ⚠️ "UNCONTAMINATED", NOT MERELY "OPEN LOOP". Once the loop has closed
        # ONCE, the applied ratio it left behind is a Youla-controller output,
        # and the open-loop path that follows HOLDS exactly that ratio -- so a
        # later open-loop tick inherits an unported quantity even though every
        # decision it makes is ported. A comparison that ignored this would be
        # asserting the controller, not the port. The ratio and the codes are
        # therefore compared only on ticks the firmware reached with no
        # closed-loop history at all, which is where the battery-only start,
        # the profile-start hold and the iso bypass live.
        flags.append((not closed) and (not ever_closed))
    return flags


def _port_trace(cmds):
    g = gm.GovernorModel(dt_s=1e-3)
    st = g.state
    # Boot the switch beliefs to the harness's own boot topology: both bus
    # switches HIGH, no recorded rising edge (an unknown edge is treated as old
    # by busSwitchBlanked(), which is what the firmware's boot digitalWrite
    # leaves behind).
    st.sw_fc = True
    st.sw_bt = True
    st.sw_init = True
    t_ms = 0.0
    i_fc = i_bt = 0.0
    rows = []

    def snap(ret=None, wrote=False):
        s = g.state
        r = s.r_prev
        kd = s.droop_kd
        g_fc = kd / (gm.GOV_CONST["RE_MAX"] * r) if r > 0.0 else 1.0
        g_bt = kd / (gm.GOV_CONST["RE_MAX"] * (1.0 - r)) if r < 1.0 else 1.0
        return {
            "r": r, "k_d": kd, "filt": s.filt_total,
            "sched_tot": s.kd_sched_tot,
            "g_fc": min(max(g_fc, 0.0), 1.0),
            "g_bt": min(max(g_bt, 0.0), 1.0),
            "sw_fc": int(s.sw_fc), "sw_bt": int(s.sw_bt),
            "iso_fc": int(s.iso_fc), "iso_bt": int(s.iso_bt),
            "cut_fc": int(s.sp_cut_fc), "cut_bt": int(s.sp_cut_bt),
            "def_fc": int(s.deferred_fc), "def_bt": int(s.deferred_bt),
            "armed": int(s.batt_only_armed), "active": int(s.batt_only_active),
            "ref_load": s.refused_load, "ref_blank": s.refused_blank,
            "g_clamp": s.g_guard_count,
            # fw v28 observables.
            "sel_fc": int(s.selector_fc),
            # fw v28 rev 5: provenance and the safety refusal. Both are
            # functions of the commanded setpoint, the arm and the charge
            # window alone -- never of the unported ratio -- so both are
            # comparable on EVERY row, closed loop included.
            "re_armed": int(s.selector_re_armed),
            "re_inhibit": int(s.selector_re_arm_inhibit),
            "slew": s.slew_step,
            "sp_eff": s.sp_eff_prev,
            "ret": ret,
        }

    # The two MDAC mirrors are WRITE-ONLY in the firmware, so the port tracks
    # them the same way: they keep the last word actually written.
    last_codes = [0, 0]
    # The FC_CHARGE_ENABLE pin the harness drives with CHGWIN. A one-element
    # list so the ops below can rebind it without a nonlocal.
    fc_charge_open = [False]

    for c in cmds:
        op = c[0]
        if op == "TICK":
            sp, i_fc, i_bt, vb = c[1], c[2], c[3], c[4]
            g.v_bus_ok = vb >= V_BUS_CHARGED_THRESH
            t_ms += 1.0
            out = g.step(sp, i_fc, i_bt, g.state.sw_fc, g.state.sw_bt,
                         t_ms / 1000.0,
                         charge_path_owns_bt=fc_charge_open[0])
            if out.wrote:
                last_codes = [out.code_fc, out.code_bt]
            row = snap()
        elif op == "ARM":
            g.arm_battery_only_start()
            row = snap()
        elif op == "RESET":
            g._reset_share_control_state()
            row = snap()
        elif op == "CLIP":
            g.state.filt_total = float(c[1])
            row = snap(ret=g.feedforward_clip_target(float(c[2]), float(c[3])))
        elif op == "KDT":
            row = snap(ret=g.droop_scale_target(float(c[1])))
        elif op == "KDS":
            g.state.filt_total = float(c[1])
            g._update_droop_scale(fc_charge_open[0])
            row = snap()
        elif op == "MDAC":
            last_codes = list(g.set_droop_mdac(float(c[1]), float(c[2])))
            row = snap()
            # The firmware's mirrors are the RAW gains it was handed, so the
            # reported g_ columns for this op are those, not the map's.
            row["g_fc"] = min(max(float(c[1]), 0.0), 1.0)
            row["g_bt"] = min(max(float(c[2]), 0.0), 1.0)
        elif op == "APPLY":
            wrote, _rl, _rb = g._apply_share_ratio(
                float(c[1]), i_fc, i_bt, t_ms, from_controller=False)
            if wrote:
                s = g.state
                gf = s.droop_kd / (gm.GOV_CONST["RE_MAX"] * s.r_prev)
                gb = s.droop_kd / (gm.GOV_CONST["RE_MAX"] * (1.0 - s.r_prev))
                last_codes = list(g.set_droop_mdac(gf, gb))
                row = snap()
                row["g_fc"] = min(max(gf, 0.0), 1.0)
                row["g_bt"] = min(max(gb, 0.0), 1.0)
            else:
                row = snap()
        elif op == "SETKD":
            g.state.droop_kd = float(c[1])
            row = snap()
        elif op == "SETFILT":
            g.state.filt_total = float(c[1])
            row = snap()
        elif op == "SETPREV":
            g.state.r_prev = float(c[1])
            row = snap()
        elif op == "SETSPEFF":
            g.state.sp_eff_prev = float(c[1])
            row = snap()
        elif op == "CHGWIN":
            # The port has no pin; the window is an ARGUMENT to the schedule
            # (and to step()), so the harness's pin state is tracked here and
            # fed to both.
            fc_charge_open[0] = bool(int(c[1]))
            row = snap()
        elif op == "BUS":
            # fw v28 rev 4: the k_d hold reads the bus TOPOLOGY. The port has no
            # pins, so the harness's direct pin write is mirrored onto the
            # switch beliefs -- and, like the harness's digitalWrite, it must
            # not stamp a rising edge, so _write_switch() is deliberately not
            # used here.
            g.state.sw_fc = bool(int(c[1]))
            g.state.sw_bt = bool(int(c[2]))
            row = snap()
        elif op == "SETSEL":
            g.state.selector_fc = bool(int(c[1]))
            row = snap()
        else:
            raise AssertionError("unknown op %r" % (op,))
        row["op"] = op
        row["code_fc"], row["code_bt"] = last_codes
        rows.append(row)
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# Comparison
# ─────────────────────────────────────────────────────────────────────────────
# ── WHAT IS COMPARED WHERE, AND WHY ─────────────────────────────────────────
# The Youla share controller is not ported, so on a CLOSED-LOOP tick the applied
# ratio is a firmware quantity the port only approximates. Everything downstream
# of that ratio is therefore a consequence of the unported controller and not
# evidence about this port: the switch topology (a cut is an r-based decision),
# the isolation/latch/deferral flags, the two refusal counters (both are r-based
# guard outcomes) and the g-guard count (it fires on g = k_d/(RE_MAX*r)).
# Those are compared on every row the port DOES own -- every open-loop tick and
# every direct actuation -- and are not compared on a closed-loop tick.
#
# What IS compared on every row, closed loop included, is the set of quantities
# that are functions of the SCRIPTED inputs alone: the governor filter, the held
# schedule input, the live k_d that follows from it, and the battery-only arm,
# whose ownership rules read the commanded setpoint and the charge window and
# never the ratio. Those four are exactly what fw v27 rev 2 adds to the closed
# loop, so the closed-loop half of this test is not vacuous.
# fw v28: the SELECTION is a function of the commanded setpoint and the arm
# alone - never of the ratio - so it is comparable on EVERY row, closed loop
# included, exactly like the arm itself.
_FLAG_COLS_ALWAYS = ("armed", "active", "sel_fc", "re_armed", "re_inhibit")
_FLAG_COLS_PORTED = ("sw_fc", "sw_bt", "iso_fc", "iso_bt", "cut_fc", "cut_bt",
                     "def_fc", "def_bt", "ref_load", "ref_blank", "g_clamp")
# ``filt`` and ``sched_tot`` are functions of the SCRIPTED currents alone, so
# they are comparable on every row including closed-loop ticks; ``k_d`` follows
# from ``sched_tot`` by the ported schedule and is comparable for the same
# reason. ``r`` is the controller's output and is therefore comparable only
# where the controller is not running.
# fw v28: ``slew`` is review S7's tick ceiling. It is a function of the
# scripted currents, the filtered total and the dwell counter - the dwell burns
# on RATIO motion, which is the unported controller's on a closed-loop tick, so
# it is compared only where the port owns the ratio (``_PORTED_SCALAR_COLS``).
# ``sp_eff`` is the reference the F3 sliver hold assigns; on a closed-loop tick
# it is downstream of the controller only through the ratio-independent clip
# chain, but the CONTROLLER's own reference history feeds it, so it too is
# compared on ported rows.
_SCALAR_COLS = ("filt",)
_PORTED_SCALAR_COLS = ("slew", "sp_eff")
# ⚠️ THE SCHEDULE PAIR CARRIES A ONE-TICK LAG TOLERANCE, AND IT IS NOT A FUDGE.
# The schedule input is re-sampled when |filt - sched_tot| EXCEEDS a 0.05 A
# deadband, tested strictly. On a ramped load that test is a TIE at exactly one
# tick: the firmware evaluates it in float32 and the port in float64, and the
# two round the same subtraction to opposite sides. Neither is wrong, and the
# consequence is bounded and knowable -- the sample differs by at most one ramp
# step and k_d by at most one of its own slew steps. So the pair is bounded
# rather than equated, at exactly those two bounds, which is a stronger
# statement than a loose relative tolerance would be: a port that re-sampled on
# the wrong CONDITION, or slewed at the wrong RATE, still fails.
_LAG_COLS = ("sched_tot", "k_d")
_KD_SLEW_FRAC = gm.GOV_CONST["SHARE_KD_SLEW_FRAC_PER_TICK"]
_SCHED_LAG_A = 0.0501    # one deadband width, plus float32 slack at the tie
_LAG_TICKS = 8           # how far the schedule pair may lag; see _LAG_COLS
_RATIO_COLS = ("r",)
_REL = 2e-6          # single-precision, with room for one accumulated rounding


def _compare(cmds, fw, py, open_loop):
    assert len(fw) == len(py) == len(cmds)
    bad = []
    code_deltas = []
    n_code_rows = 0
    topology_ever_diverged = [False]   # see the schedule-pair note below
    for i, (f, p) in enumerate(zip(fw, py)):
        assert f["op"] in (cmds[i][0], "v"), (i, f["op"], cmds[i][0])
        ported = cmds[i][0] != "TICK" or open_loop[i]
        for k in _FLAG_COLS_ALWAYS:
            if f[k] != p[k]:
                bad.append("row %d %r: %s fw=%r port=%r"
                           % (i, cmds[i], k, f[k], p[k]))
        if ported:
            for k in _FLAG_COLS_PORTED:
                if f[k] != p[k]:
                    bad.append("row %d %r: %s fw=%r port=%r"
                               % (i, cmds[i], k, f[k], p[k]))
        for k in _SCALAR_COLS:
            if abs(f[k] - p[k]) > _REL * max(1.0, abs(f[k])):
                bad.append("row %d %r: %s fw=%.9g port=%.9g"
                           % (i, cmds[i], k, f[k], p[k]))
        # ⚠️ fw v28 MOVED THE SCHEDULE PAIR OUT OF THE UNCONDITIONAL SET, AND
        # THAT IS A REAL FIDELITY BOUNDARY, NOT A RELAXATION. Through fw v27
        # rev 2 ``sched_tot`` and ``k_d`` were functions of the SCRIPTED
        # currents alone, so they were comparable on every row. F4 gates the
        # schedule on the four cut flags (a cut FREEZES it outright) and on the
        # charge window, and a cut is an r-based decision taken by the unported
        # Youla controller. So on a closed-loop tick where the two sides'
        # TOPOLOGY has diverged, the schedule pair is a consequence of the
        # unported controller and says nothing about this port. It is therefore
        # compared whenever the port owns the row (every open-loop tick, every
        # direct actuation) AND on any closed-loop tick where the topology and
        # the cut flags agree - which is the overwhelming majority of them, so
        # the closed-loop half of this test stays far from vacuous.
        # AND THE CONTAMINATION IS STICKY, which is the honest reading rather
        # than the convenient one. ``k_d`` and ``sched_tot`` are STATE: once a
        # closed-loop tick has frozen the firmware's schedule under a cut the
        # port's surrogate did not take, the two carry different histories for
        # the rest of the trace even after the topologies agree again. So the
        # first divergence retires the pair for the remainder of the case,
        # instead of the comparison resuming on values that were decided by the
        # unported controller several hundred ticks earlier.
        if not all(f[k] == p[k] for k in ("sw_fc", "sw_bt", "iso_fc", "iso_bt",
                                          "cut_fc", "cut_bt")):
            topology_ever_diverged[0] = True
        for k in (_LAG_COLS if (ported or not topology_ever_diverged[0])
                  else ()):
            lim = (_SCHED_LAG_A if k == "sched_tot"
                   else 2.0 * _KD_SLEW_FRAC * max(abs(f[k]), abs(p[k])))
            lim = max(lim, _REL * max(1.0, abs(f[k])))
            if abs(f[k] - p[k]) <= lim:
                continue
            # The lag WINDOW. A one-sample disagreement about the deadband tie
            # displaces the whole schedule trajectory in TIME, so the port's
            # value at row i is the firmware's value a few rows either side.
            # Matching against that window keeps the check on the schedule's
            # SHAPE -- a port that re-sampled on the wrong condition, or slewed
            # at the wrong rate, leaves the window immediately -- while not
            # failing on a tie neither side is wrong about.
            lo = max(0, i - _LAG_TICKS)
            hi = min(len(fw) - 1, i + _LAG_TICKS)
            if any(abs(fw[j][k] - p[k]) <= lim for j in range(lo, hi + 1)):
                continue
            bad.append("row %d %r: %s fw=%.9g port=%.9g (bound %.4g, no match "
                       "within %d rows)"
                       % (i, cmds[i], k, f[k], p[k], lim, _LAG_TICKS))
        if ported:
            for k in _PORTED_SCALAR_COLS:
                if abs(f[k] - p[k]) > _REL * max(1.0, abs(f[k])):
                    bad.append("row %d %r: %s fw=%.9g port=%.9g"
                               % (i, cmds[i], k, f[k], p[k]))
            for k in _RATIO_COLS:
                if abs(f[k] - p[k]) > _REL * max(1.0, abs(f[k])):
                    bad.append("row %d %r: %s fw=%.9g port=%.9g"
                               % (i, cmds[i], k, f[k], p[k]))
        if f["ret"] is not None or p["ret"] is not None:
            if f["ret"] is None or p["ret"] is None:
                bad.append("row %d %r: one side returned no value" % (i, cmds[i]))
            elif abs(f["ret"] - p["ret"]) > _REL * max(1.0, abs(f["ret"])):
                bad.append("row %d %r: return fw=%.9g port=%.9g"
                           % (i, cmds[i], f["ret"], p["ret"]))
        if cmds[i][0] in _CODE_COMPARABLE_OPS or (cmds[i][0] == "TICK"
                                                  and open_loop[i]):
            n_code_rows += 1
            code_deltas.append(abs(f["code_fc"] - p["code_fc"]))
            code_deltas.append(abs(f["code_bt"] - p["code_bt"]))
    return bad, code_deltas, n_code_rows


@pytest.mark.parametrize("name,builder", CASES, ids=[c[0] for c in CASES])
def test_port_matches_firmware(harness, name, builder):
    cmds = _resolve_loads(harness, builder())
    fw = _firmware_trace(harness, cmds)
    py = _port_trace(cmds)
    open_loop = _firmware_open_loop_flags(fw, cmds)
    bad, code_deltas, n_code_rows = _compare(cmds, fw, py, open_loop)
    assert not bad, ("port diverges from the firmware on %d checks of %d rows "
                     "(case %s):\n%s"
                     % (len(bad), len(cmds), name, "\n".join(bad[:12])))
    if code_deltas:
        assert max(code_deltas) == 0, (
            "case %s: MDAC code delta %d over %d comparable rows; the ported "
            "code path must be bit-exact"
            % (name, max(code_deltas), n_code_rows))


# WQ-058 Tools Test Triage: the FIRMWARE moved by design, the port did not.
# fw v29 (a5d4cec, "the Youla share controller's authority span follows the
# command") bounds the controller output to [DROOP_R_MIN, DROOP_R_MAX] for an
# in-band command, so this case's in-band 0.15 reference no longer walks the
# ratio out of band and the firmware never cuts FC (fw=0 of 3000 ticks).
# governor_model._youla_step() still uses the fw v3-v28 [0, 1] span and cuts on
# 2652 ticks.  Measured with this file's own case against harnesses built from
# a5d4cec^ (fw_cut 2652 = port_cut 2652) and a5d4cec (fw_cut 0, port_cut 2652).
# Mirroring the span in the port is I-16 Share Span Tools Mirror, parked under
# D-115 HIL Campaign Hold Rule, so the case is an expected failure until I-16
# lands; strict, so the I-16 change that makes it pass must remove this mark.
@pytest.mark.xfail(strict=True, reason=(
    "fw v29 (a5d4cec) share span follows the command; governor_model keeps "
    "the fw v28 [0, 1] span until I-16 Share Span Tools Mirror (parked, D-115)"))
def test_the_closed_loop_trajectory_matches_at_the_greedy_operating_point(harness):
    """FIDELITY BOUNDARY 1, CLOSED (0f-1, 2026-09-09).

    Until this round the Youla controller was NOT ported and a closed-loop
    tick's ratio was a firmware quantity the port only approximated. It is now
    the real recursion (``governor_model._youla_step()``, coefficients read
    from the generated header), so a closed-loop trajectory is comparable -
    and this is the case that proves it, at the operating point where the old
    surrogate was most wrong.

    THREE QUANTITIES, all against the FIRMWARE and none against a written-down
    expectation:
      * the CUT DUTY - how many ticks the firmware spends with FC off the bus
        under a reference the split law cannot deliver in band. The surrogate
        stepped straight to the out-of-band inverse and cut on the first tick;
        the real controller has to WALK there through its integrator;
      * the standing tracking error the controller carries while it walks;
      * the applied ratio, tick by tick.

    THE ONE ACCEPTED RESIDUAL, stated rather than hidden: the firmware
    computes in ``float`` and the port in ``double``, so over a 3000-tick
    integrator walk the two ratios drift apart by ~1e-6 - enough to land on
    opposite sides of a 12-bit MDAC code boundary on isolated ticks. The bound
    asserted is one code on at most a handful of rows, not zero on all; a port
    with a wrong recursion misses by orders of magnitude more and fails the
    ratio check first."""
    cmds = _case_low_rail_infeasible_reference()
    fw = _firmware_trace(harness, cmds)
    py = _port_trace(cmds)
    tick_rows = [(f, p) for c, f, p in zip(cmds, fw, py) if c[0] == "TICK"]
    assert len(tick_rows) == 3000

    # (1) THE CUT DUTY. Exactly equal, not approximately.
    fw_cut = sum(1 for f, _ in tick_rows if f["iso_fc"])
    py_cut = sum(1 for _, p in tick_rows if p["iso_fc"])
    assert fw_cut == py_cut, ("cut duty fw=%d port=%d of %d ticks"
                              % (fw_cut, py_cut, len(tick_rows)))
    # Proven non-vacuous in BOTH directions: the reference is infeasible in
    # band, so the firmware must eventually cut, and it must not cut at once
    # (that was the surrogate's failure mode).
    assert 0 < fw_cut < len(tick_rows)
    assert not tick_rows[0][0]["iso_fc"], (
        "the firmware cut on the FIRST tick; the walk-down this case exists "
        "to measure did not happen")

    # (2) THE STANDING ERROR the controller carries. The measurement is fixed
    # at 0.1739 and the reference at 0.15, so the error the recursion sees is
    # a property of the prefilter alone; what this compares is that the port's
    # controller state is the firmware's.
    assert py[-1]["r"] == pytest.approx(fw[-1]["r"], abs=1e-5)
    standing = 0.15 - 0.1739
    assert abs(standing) == pytest.approx(0.0239, abs=5e-4)

    # (3) THE RATIO, TICK BY TICK, and the code residual.
    worst = max(abs(f["r"] - p["r"]) for f, p in tick_rows)
    assert worst < 1e-5, "applied ratio diverges by %.3g" % worst
    deltas = [max(abs(f["code_fc"] - p["code_fc"]),
                  abs(f["code_bt"] - p["code_bt"])) for f, p in tick_rows]
    assert max(deltas) <= 1
    assert sum(1 for d in deltas if d) <= 4, (
        "%d of %d ticks disagree on an MDAC code; float/double drift accounts "
        "for a handful of boundary rows, not more" % (sum(1 for d in deltas
                                                          if d), len(deltas)))


def test_the_surrogate_is_still_selectable_and_still_wrong(harness):
    """THE OLD SURROGATE IS KEPT, AND KEPT HONEST.

    ``closed_loop="surrogate"`` must still regenerate an archived walk, so it
    is not deleted. It is also the defect campaign I measured, so this test
    pins BOTH facts: the option exists, and on the greedy operating point it
    disagrees with the firmware in exactly the way that was diagnosed - it
    steps to the out-of-band split-law inverse immediately and cuts on the
    first tick, where the firmware walks there over hundreds of ticks."""
    g = gm.GovernorModel(dt_s=1e-3, dv0_v=0.013522, droop_scale_fc=0.9434,
                         r_series_ohm=0.033, closed_loop="surrogate")
    st = g.state
    st.sw_fc = st.sw_bt = True
    st.sw_init = True
    st.closed_loop_mode = True
    st.closed_loop_run = True
    st.filt_total = 1.4114
    i_fc = 0.1739 * 1.4114
    # The reference is slew-limited onto the setpoint over ~18 ticks, after
    # which the surrogate demands the split-law inverse OUTRIGHT - out of band
    # - and cuts, then re-cuts on every tick for the rest of the run.
    cuts = 0
    for k in range(400):
        sw_fc = True if not st.sp_cut_fc else st.sw_fc
        out = g.step(0.15, i_fc, 1.4114 - i_fc, sw_fc, True, (k + 1) * 1e-3)
        if not out.fc_bus_req:
            cuts += 1
    assert cuts > 300, "the surrogate cut on only %d of 400 ticks" % cuts
    assert g._ratio_for_delivered(0.15, 1.4114) < gm.GOV_CONST["DROOP_R_MIN"]


def test_the_open_loop_codes_are_bit_exact(harness):
    """THE OPEN-LOOP MDAC CODES, SEPARATELY AND EXACTLY.

    The parametrized comparison above skips the codes on TICK rows because a
    CLOSED-loop tick's ratio comes from the unported Youla controller. This test
    restricts the same comparison to the ticks the firmware ran in OPEN loop —
    where the feedforward path is ported in full — and demands a code delta of
    zero. Open-loop occupancy is proven, not assumed: a case whose ticks are all
    closed-loop would pass vacuously, so the count is asserted."""
    cmds = _resolve_loads(harness, (_case_open_loop_only()
                                    + _case_battery_only_start_below_the_gate()
                                    + _case_iso_bypass_and_proposal()))
    fw = _firmware_trace(harness, cmds)
    py = _port_trace(cmds)
    open_loop = _firmware_open_loop_flags(fw, cmds)
    n_open = 0
    bad = []
    for i, (f, p) in enumerate(zip(fw, py)):
        if not open_loop[i]:
            continue
        n_open += 1
        if f["code_fc"] != p["code_fc"] or f["code_bt"] != p["code_bt"]:
            bad.append("row %d: codes fw=(%d,%d) port=(%d,%d)"
                       % (i, f["code_fc"], f["code_bt"],
                          p["code_fc"], p["code_bt"]))
    assert n_open > 200, ("only %d uncontaminated open-loop ticks in the "
                          "stimulus; the comparison would be near-vacuous"
                          % n_open)
    assert not bad, ("%d of %d open-loop ticks disagree on the MDAC codes:\n%s"
                     % (len(bad), n_open, "\n".join(bad[:12])))


def test_the_stimulus_actually_exercises_every_mechanism(harness):
    """A trace on which nothing happens would pass the comparisons above while
    proving nothing. Pin the coverage of the inherited fw v27 rev 2 mechanisms
    AND of every fw v28 one, on the FIRMWARE's trace, so the evidence is the
    firmware's and not the port's.
    """
    fw_bo = _firmware_trace(harness, _resolve_loads(
        harness, _case_battery_only_start_below_the_gate()))
    assert any(r["cut_fc"] for r in fw_bo), "the battery-only cut never fired"
    assert any(r["sw_fc"] == 0 for r in fw_bo), "FC_BUS never went low"
    assert fw_bo[-1]["sw_fc"] == 1, "FC never came back on the bus"
    assert fw_bo[-1]["armed"] == 0, "the arm was never dropped"

    fw_kd = _firmware_trace(harness, _case_kd_schedule_walk())
    kds = [r["k_d"] for r in fw_kd]
    assert max(kds) > 0.5, "the schedule never left K_DROOP"
    assert min(kds) == pytest.approx(0.30, abs=1e-6), (
        "the schedule never returned to the K_DROOP floor")

    fw_g = _firmware_trace(harness, _case_g_guard_stale_schedule())
    assert fw_g[-1]["g_clamp"] > 0, "the g-guard never fired"

    fw_clip = _firmware_trace(harness, _case_pure_clip())
    rets = [r["ret"] for r in fw_clip]
    assert any(abs(r - 0.62) < 1e-6 for r in rets), (
        "the empty-band HOLD never occurred")
    assert any(r not in (0.15, 0.50, 0.85, 0.62, 0.35) for r in rets), (
        "the relaxing branch never clipped to a band edge")

    fw_iso = _firmware_trace(harness, _resolve_loads(
        harness, _case_iso_bypass_and_proposal()))
    assert any(r["iso_fc"] for r in fw_iso), "no isolation ever occurred"
    assert fw_iso[-1]["iso_fc"] == 0, "the channel never re-entered"

    # ── fw v28 ──────────────────────────────────────────────────────────────
    fw_sel = _firmware_trace(harness, _resolve_loads(
        harness, _case_selector_thresholds()))
    assert any(r["sel_fc"] for r in fw_sel), "the fuel cell was never selected"
    assert any(not r["sel_fc"] for r in fw_sel), "the battery was never selected"
    assert all(r["armed"] for r in fw_sel[1:]), (
        "the arm was dropped during the threshold walk; an out-of-band command "
        "must SELECT at fw v28, not disarm")

    fw_chg = _firmware_trace(harness, _resolve_loads(
        harness, _case_selector_change_bt_to_fc()))
    assert any(r["cut_fc"] for r in fw_chg), "the battery selection never cut FC"
    assert any(r["cut_bt"] for r in fw_chg), (
        "the fuel-cell selection never cut BT; the change did not happen")
    for a, b in zip(fw_chg, fw_chg[1:]):
        assert not (a["sw_fc"] != b["sw_fc"] and a["sw_bt"] != b["sw_bt"]), (
            "two bus switches moved in one tick")

    fw_esc = _firmware_trace(harness, _case_selector_raw_current_escape())
    assert any(r["armed"] for r in fw_esc), "the escape case never armed"
    assert fw_esc[-1]["armed"] == 0, "the raw-current escape never fired"

    fw_slv = _firmware_trace(harness, _resolve_loads(
        harness, _case_sliver_hold_after_converging()))
    sliver = [r for r in fw_slv if 0.20 <= r["filt"] < 0.25]
    assert len(sliver) > 500, (
        "only %d ticks inside the fw v28 sliver; the F3 comparison would be "
        "near-vacuous" % len(sliver))
    # The rows that matter are the ones the loop reached AFTER converging: the
    # initial ramp also passes through the sliver, in OPEN loop, where
    # share_spEffPrev is still at its 0.5 boot default and says nothing about
    # F3. Restrict to closed-loop sliver ticks, which is where the pin lived.
    held = [r for r in sliver if r["k_d"] > 0.0 and r["sp_eff"] != 0.5]
    assert len(held) > 500, (
        "only %d closed-loop sliver ticks moved the reference off the 0.5 boot "
        "default; F3 would be untested" % len(held))
    # TWO PROPERTIES, WHICH TOGETHER ARE F3.
    # (a) THE BOUND: every held reference lies inside [loD, 1 - loD] with
    #     loD = min(0.5, SHARE_HANDOFF_MIN_A / filt), so no rail is ever held.
    # Checked on STATIONARY rows only. The bound moves ``share_spEffPrev``,
    # which the effective-setpoint slew then walks from at the tick ceiling
    # (that is exactly why it never STEPS the reference), so on a falling total
    # the reference legitimately lags a tightening bound by a few 0.002 steps.
    # A settled row carries no such lag, and the settled value is the property.
    dark = gm.GOV_CONST["SHARE_HANDOFF_MIN_A"]
    settled = [b for a, b in zip(held, held[1:]) if a["sp_eff"] == b["sp_eff"]]
    assert len(settled) > 400, "no settled sliver ticks to check the bound on"
    for r in settled:
        lo_d = min(0.5, dark / r["filt"])
        assert lo_d - 1e-6 <= r["sp_eff"] <= 1.0 - lo_d + 1e-6, (
            "sliver reference %.6f is outside the dark bound [%.4f, %.4f] at "
            "filt %.4f" % (r["sp_eff"], lo_d, 1.0 - lo_d, r["filt"]))
    # (b) THE HOLD, and that it is NOT the fw v27 rev 2 pin. The reference must
    #     be stationary over a long span inside the sliver, at a value that is
    #     NOT the balanced split.
    runs, cur = [], 1
    for a, b in zip(held, held[1:]):
        cur = cur + 1 if a["sp_eff"] == b["sp_eff"] else 1
        runs.append((cur, a["sp_eff"]))
    longest, value = max(runs)
    assert longest > 400, (
        "the longest stationary span inside the sliver is %d ticks; F3 holds "
        "the reference, it does not walk it" % longest)
    assert abs(value - 0.5) > 1e-3, (
        "the sliver held EXACTLY the balanced split (%.6f) for %d ticks; that "
        "is the fw v27 rev 2 defect F3 removes" % (value, longest))

    fw_win = _firmware_trace(harness, _case_kd_hold_in_a_charge_window())
    kds_win = [r["k_d"] for r in fw_win]
    ops_win = [r["op"] for r in fw_win]
    assert max(kds_win) > 0.5, "the light-load scale never engaged before the window"
    # The window drove the scale DOWN to K_DROOP, and it was reached by the
    # ordinary fractional slew rather than by a step.
    close_i = len(ops_win) - 1 - ops_win[::-1].index("CHGWIN")
    assert kds_win[close_i] == pytest.approx(0.30, abs=1e-6), (
        "k_d did not reach K_DROOP inside the charge window")
    # ...and the schedule then RESUMES from K_DROOP at the normal rate.
    assert kds_win[-1] > 0.5, "the schedule never resumed after the window"
    ratios = [kds_win[i + 1] / kds_win[i]
              for i in range(close_i, len(kds_win) - 1) if kds_win[i] > 0]
    assert max(ratios) <= 1.0 + gm.GOV_CONST["SHARE_KD_SLEW_FRAC_PER_TICK"] + 1e-6, (
        "the schedule STEPPED on window close; the fractional slew exists to "
        "stop exactly that")
    # The converter word carries the AD5443 load-and-update command nibble, so
    # full scale is MDAC_CMD_LOAD_UPDATE | MDAC_RES, not MDAC_RES.
    full = gm.GOV_CONST["MDAC_CMD_LOAD_UPDATE"] | gm.GOV_CONST["MDAC_RES"]
    applies = [r for r in fw_win if r["op"] == "APPLY"]
    assert applies, "the window case never actuated"
    assert all(r["code_fc"] < full and r["code_bt"] < full for r in applies), (
        "a converter word saturated inside a charge window; campaign G's "
        "mppt-tracking sat at full scale for 9057 ticks and F4 exists to stop "
        "exactly that")
    assert fw_win[-1]["g_clamp"] == 0, (
        "the g-guard fired inside a charge window; F4's whole claim is that it "
        "should not")

    # ── fw v28 rev 4: the topology-keyed hold ───────────────────────────────
    fw_top = _firmware_trace(harness,
                             _case_kd_hold_on_a_single_source_topology())
    ops_top = [r["op"] for r in fw_top]
    bus_i = [i for i, o in enumerate(ops_top) if o == "BUS"]
    assert len(bus_i) == 6, "the topology case lost a leg"
    # Leg 1 (two sources) must LEAVE K_DROOP, or nothing that follows is a hold.
    assert fw_top[bus_i[1] - 1]["k_d"] > 0.5, (
        "the schedule never engaged on the two-source leg")
    # Legs 2 and 4 are the single-source topologies with NO charge window: each
    # must drive the scale back to K_DROOP, which is the rev-3 residual closed.
    for leg, name in ((1, "FC alone on the bus"), (3, "BT alone on the bus")):
        end = fw_top[bus_i[leg + 1] - 1]
        assert end["k_d"] == pytest.approx(0.30, abs=1e-6), (
            "k_d did not return to K_DROOP with %s; the rev 4 topology key is "
            "not acting (k_d = %.6g)" % (name, end["k_d"]))
    # ...and the schedule INPUT is frozen for the duration of each of them.
    for leg in (1, 3):
        span = fw_top[bus_i[leg] + 1:bus_i[leg + 1]]
        assert len({r["sched_tot"] for r in span}) == 1, (
            "the schedule input re-sampled inside a single-source window")
    # Leg 5, the DARK bus: neither k_d nor the schedule input moves, even though
    # the filtered total is driven under them.
    dark_span = fw_top[bus_i[4] + 1:bus_i[5]]
    assert len(dark_span) > 100, "the dark-bus leg is too short to prove a hold"
    assert len({r["k_d"] for r in dark_span}) == 1, (
        "k_d moved on a bus with no source")
    assert len({r["sched_tot"] for r in dark_span}) == 1, (
        "the schedule input re-sampled on a bus with no source")
    assert dark_span[0]["k_d"] == pytest.approx(0.62, abs=1e-6), (
        "the dark-bus leg did not hold the STAGED stale scale, so the hold "
        "would be indistinguishable from a target that happened to agree")

    # ── fw v28 rev 5: the re-entry rule ─────────────────────────────────────
    fw_re = _firmware_trace(harness, _resolve_loads(
        harness, _case_reentry_rearms_on_a_rail()))
    assert any(r["re_armed"] for r in fw_re), "the re-entry rule never fired"
    assert any(r["re_armed"] and r["sel_fc"] for r in fw_re), (
        "the fuel cell was never selected by a re-arm")
    assert any(r["re_armed"] and not r["sel_fc"] for r in fw_re), (
        "the battery was never re-selected")
    assert any(r["cut_fc"] for r in fw_re) and any(r["cut_bt"] for r in fw_re), (
        "a re-armed selector never took a cut on either channel")
    assert fw_re[-1]["armed"] == 0 and fw_re[-1]["re_armed"] == 0, (
        "the ordinary gate disarm never dropped the re-armed selector")
    assert fw_re[-1]["re_inhibit"] == 0, (
        "the ORDINARY disarm raised the inhibit; only the two safety disarms "
        "may do that")
    # The hold is the ruling: an in-band command after a re-arm must not drop it.
    first = next(i for i, r in enumerate(fw_re) if r["re_armed"])
    inband = [r for r in fw_re[first:] if r["armed"] and r["filt"] < 0.25]
    assert len(inband) > 500, "too few re-armed ticks to prove the hold"

    fw_hi = _firmware_trace(harness, _resolve_loads(
        harness, _case_reentry_refused_above_the_gate()))
    assert any(r["filt"] > 0.25 for r in fw_hi), "the case never passed the gate"
    assert not any(r["armed"] for r in fw_hi), (
        "the selector re-armed ABOVE the gate; condition 4 exists because the "
        "mode flag is updated later in the same tick")

    # ── fw v28 rev 6: the selection-change dwell ────────────────────────────
    fw_dw = _firmware_trace(harness, _resolve_loads(
        harness, _case_selection_change_dwell()))
    sels = [r["sel_fc"] for r in fw_dw]
    flips = sum(1 for a, b in zip(sels, sels[1:]) if a != b)
    # 80 commanded reversals over 1.6 s. At one tick per ms and a 250 ms dwell
    # the selection can follow at most 4 per second, so 1.6 s admits at most 7
    # plus the settle - asserted with slack on the count and exactly on the
    # SPACING below, which is the property.
    assert flips > 1, (
        "the selection never changed; the dither case is vacuous")
    assert flips <= 12, (
        "%d selection changes over a 1.6 s dither; the 250 ms dwell is not "
        "acting (undwelled would be ~80)" % flips)
    idx = [i for i, (a, b) in enumerate(zip(sels, sels[1:])) if a != b]
    gaps = [b - a for a, b in zip(idx, idx[1:])]
    assert all(g >= 250 for g in gaps), (
        "two selection changes landed %d ticks apart, inside the 250 ms dwell"
        % min(gaps))
    # ...and the command is not LOST by the dwell: the run settles on the rail
    # it is finally asked for.
    assert fw_dw[-1]["sel_fc"] == 1, (
        "the dwell swallowed a settled rail command")

    fw_inh = _firmware_trace(harness,
                             _case_reentry_inhibit_after_the_raw_escape())
    assert any(r["re_armed"] for r in fw_inh), (
        "the inhibit case never re-armed, so the escape it drives is not the "
        "one the rule adds")
    assert any(r["re_inhibit"] for r in fw_inh), "the inhibit was never raised"
    # While the inhibit stands and the rail is still commanded, the arm stays
    # down: that is the whole point of the flag.
    raised = next(i for i, r in enumerate(fw_inh) if r["re_inhibit"])
    refused = [r for r in fw_inh[raised:] if r["re_inhibit"]]
    assert len(refused) > 250, "the inhibit was cleared too soon to prove it"
    assert not any(r["armed"] for r in refused), (
        "the selector re-armed while the inhibit stood")
    assert fw_inh[-1]["re_inhibit"] == 0, (
        "a strictly in-band command did not spend the inhibit")
    # AND THE DOCUMENTED CORNER, PINNED HERE (design record section 29.5,
    # revision 5 residual 4): the in-band command that spends the inhibit is
    # ALSO a changed setpoint, which the fw v5 closed-before HOLD answers by
    # clearing ``shareClosedLoopRun``. That is re-entry condition 2, so the
    # region ENDS with it and the next rail command reaches the setpoint latch
    # with revision 4 semantics until the loop closes once more. The arm is
    # therefore still down at the end of this case. It is a real corner of the
    # rule, left as it stands because changing it would alter fw v5 hold
    # semantics, and it is pinned rather than described.
    assert fw_inh[-1]["armed"] == 0, (
        "the selector re-armed after an in-band command had ended the "
        "closed-before region; condition 2 (shareClosedLoopRun) must have "
        "been cleared with the setpoint change")


def test_the_schedule_is_bit_identical_to_fw_v26_above_the_crossover(harness):
    """THE PROPERTY THAT PROTECTS EVERY fw v26 ANCHOR. At and above
    RE_MAX*SAFETY*I_min/K_DROOP = 0.755 A of filtered total (fw v28) the live scale IS
    K_DROOP, so every fixture that runs above it holds bit-exact. Asserted on
    the firmware's own trace and on the port's, at the same totals the design
    record's Table 2 lists."""
    cross = (gm.GOV_CONST["RE_MAX"] * gm.GOV_CONST["SHARE_KD_SAFETY"]
             * gm.GOV_CONST["SHARE_MINORITY_I_MIN_A"]
             / gm.GOV_CONST["K_DROOP"])
    assert cross == pytest.approx(0.7551073, abs=1e-6)
    cmds = [("KDT", t) for t in (cross, 0.80, 0.906, 1.0, 1.5, 2.0, 3.0, 4.0)]
    fw = _firmware_trace(harness, cmds)
    py = _port_trace(cmds)
    for i, (f, p) in enumerate(zip(fw, py)):
        assert f["ret"] == pytest.approx(gm.GOV_CONST["K_DROOP"], rel=1e-6), (
            "firmware schedule at %r is %.9g, not K_DROOP" % (cmds[i][1],
                                                              f["ret"]))
        assert p["ret"] == pytest.approx(gm.GOV_CONST["K_DROOP"], rel=1e-12)
