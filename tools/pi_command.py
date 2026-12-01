"""pi_command - the Pi command encoder shared by the HIL simulator and the
laptop Pi emulator (WQ-076 Laptop Pi Emulator).

This module is the ONE copy of the Pi command stream: the 22-byte and the
33-byte look-ahead command packets (pack_pi_command, pack_pi_command_la), the
look-ahead fault hooks (validate_la_faults) and the 50 Hz deadline-grid
commander (PiCommander), with the profile helpers it reads (IndexedProfile,
piecewise) and the XOR checksum.  Until WQ-076 the code lived in
tools/hil_plant_sim.py; it was moved here verbatim so that hil_plant_sim.py
and tools/pi_emulator/ import the same encoder and cannot drift apart.
hil_plant_sim.py re-exports every name below, so `hil_plant_sim.PiCommander`
and the other old spellings still resolve.

Line citations of the form ".ino:NNNN" in the comments below are the ones
written when the code lived in hil_plant_sim.py; they were not re-pinned by
the move.

STDLIB ONLY and Python 3.8 compatible: the laptop Pi emulator runs this file
as a plain script on whatever Python the bench laptop has (WQ-076 fallback).
"""

import bisect
import struct

def xor_checksum(payload: bytes) -> int:
    """XOR over the given bytes (callers pass the span between sync and checksum)."""
    c = 0
    for b in payload:
        c ^= b
    return c


class IndexedProfile(list):
    """A [(t, value), ...] profile that carries its time axis (WQ-067).

    `piecewise()` scans a plain list linearly (and copies it with `profile[1:]`
    on every call), which is right for the registry's <= 400-point tables and
    far too slow for the 16 651-point 50 Hz smoothed FTP-75 file at a 1 kHz host
    tick (a host stall of 250 ms or more spoils a campaign leg). An
    IndexedProfile holds the same points and `piecewise()` bisects its time
    axis instead. The result is identical: the first point with time >= t ends
    the interval, exactly as the linear scan picks it."""

    def __init__(self, points):
        super().__init__(points)
        self.times = [float(p[0]) for p in self]


def piecewise(profile, t):
    """Linear interpolation of a [(t, value), ...] profile, clamped at both ends."""
    if not profile:
        return None
    if t <= profile[0][0]:
        return float(profile[0][1])
    times = getattr(profile, "times", None)
    if times is not None:
        i = bisect.bisect_left(times, t)
        if i >= len(profile):
            return float(profile[-1][1])
        t0, v0 = profile[i - 1]
        t1, v1 = profile[i]
        span = t1 - t0
        if span <= 0:
            return float(v1)
        return float(v0) + (float(v1) - float(v0)) * (t - t0) / span
    for (t0, v0), (t1, v1) in zip(profile, profile[1:]):
        if t <= t1:
            span = t1 - t0
            if span <= 0:
                return float(v1)
            return float(v0) + (float(v1) - float(v0)) * (t - t0) / span
    return float(profile[-1][1])


# ═════════════════════════════════════════════════════════════════════════════
# Pi COMMAND PACKET — the firmware's 22-byte command datagram
#
# Layout VERIFIED from teensy_controller/teensy_controller.ino
# processPiCommandPacket(), lines 4806-4852 (and SYNC_BYTE_RX at line 2528).
# Nothing here is guessed; the body of that function is byte-frozen because the Pi
# bridge parses fixed offsets.
#
#    0   u8    sync   SYNC_BYTE_RX = 0xBB                     (.ino:2528, :4810)
#    1   u32   timestamp                                      (.ino:4825-4826)
#    5   u16   pkt_counter_Pi                                 (.ino:4828-4829)
#    7   f32   v_setpoint            constrained +/-20 m/s    (.ino:4842, :4846)
#   11   f32   power_share_setpoint  constrained [0,1]        (.ino:4843, :4847)
#   15   f32   charge_goal                                    (.ino:4844, :4848)
#   19   u8    mode_cmd   0=HYBRID 1=FC_ONLY 2=BATT 3=CHARGE 4=SAFE  (.ino:4850,:4857)
#   20   u8    droop_enable — RESERVED, parsed and discarded  (.ino:4851-4852)
#   21   u8    XOR checksum over bytes 1..20                  (.ino:4812-4814)
#
# The firmware's receiveCommands() drains BOTH frame types off the same socket
# (fw v21 bounded drain loop), so these go to the same address/port as the
# injection frames.
# ═════════════════════════════════════════════════════════════════════════════
SYNC_BYTE_RX = 0xBB
PI_CMD_SIZE = 22

MODE_HYBRID, MODE_FC_ONLY, MODE_BATT, MODE_CHARGE, MODE_SAFE = 0, 1, 2, 3, 4


def pack_pi_command(timestamp_ms, counter, v_setpoint, power_share_setpoint,
                    charge_goal, mode_cmd, droop_enable=0) -> bytes:
    body = struct.pack("<IHfffBB", timestamp_ms & 0xFFFFFFFF, counter & 0xFFFF,
                       v_setpoint, power_share_setpoint, charge_goal,
                       mode_cmd & 0xFF, droop_enable & 0xFF)
    return bytes([SYNC_BYTE_RX]) + body + bytes([xor_checksum(body)])


# ═════════════════════════════════════════════════════════════════════════════
# Pi LOOK-AHEAD COMMAND PACKET — the firmware's 33-byte command datagram
# (WQ-060 HIL Look-Ahead Frame Send; command protocol 2)
#
# Layout VERIFIED from teensy_controller/teensy_controller.ino, the 33-byte
# layout comment above PI_CMD_LA_SIZE and processPiCommandPacket() (WQ-052
# Look-Ahead Command Packet, fw v38 revision), PLAN.md block 6b-WQ-052 and the
# signal table revision references/FCHEV_Signal_Table_2026-11-30A.xlsx (Packet
# Format, Packet C; change log docs/signal_table_changes_2026-11-30.md), which
# is thesis D-532 Look-Ahead Packet Layout / FF Table 2.  Little-endian:
#
#    0   u8    sync   SYNC_BYTE_RX = 0xBB
#    1   u32   timestamp [ms]
#    5   u16   pkt_counter_Pi (per datagram)
#    7   f32   v_setpoint of the present frame j
#   11   f32   power_share_setpoint
#   15   f32   charge_goal
#   19   u8    mode_cmd
#   20   u8    droop_enable (reserved, discarded)
#   21   u8    look-ahead count N (PI_CMD_LA_N = 2; any other value = none)
#   22   u16   frame index j (+1 per 20 ms frame, modulo 65536)
#   24   f32   v_setpoint of frame j + 1
#   28   f32   v_setpoint of frame j + 2
#   32   u8    XOR checksum over bytes 1..31
#
# Bytes 0-20 are identical to the 22-byte packet.  The firmware dispatches by
# datagram length (22 / 33 / 40 B), so this packet goes to the same socket.
# ═════════════════════════════════════════════════════════════════════════════
PI_CMD_LA_N = 2
PI_CMD_LA_SIZE = PI_CMD_SIZE + 1 + 2 + 4 * PI_CMD_LA_N   # 33 bytes
assert PI_CMD_LA_SIZE == 33


def pack_pi_command_la(timestamp_ms, counter, v_setpoint, power_share_setpoint,
                       charge_goal, mode_cmd, droop_enable, frame_index,
                       v_next1, v_next2, la_count=PI_CMD_LA_N) -> bytes:
    """Build the 33-byte look-ahead command packet (layout in the block above).

    `frame_index` is masked to 16 bits (the wrap at 65536 is the wire rule);
    `la_count` defaults to PI_CMD_LA_N and is a parameter only so that a test
    can build a packet the firmware must read as "no look-ahead"."""
    body = struct.pack("<IHfffBBBHff", timestamp_ms & 0xFFFFFFFF,
                       counter & 0xFFFF, v_setpoint, power_share_setpoint,
                       charge_goal, mode_cmd & 0xFF, droop_enable & 0xFF,
                       la_count & 0xFF, frame_index & 0xFFFF,
                       v_next1, v_next2)
    return bytes([SYNC_BYTE_RX]) + body + bytes([xor_checksum(body)])


# The fault-injection hooks of the look-ahead stream (WQ-061 `lookahead-fallback`
# leg).  Every key is optional; see PiCommander for the semantics.
PI_LA_FAULT_KEYS = frozenset(
    {"fallback_from_s", "fallback_until_s", "drop_every", "late_every",
     "late_ms"})


def validate_la_faults(faults, period_s):
    """Return a normalised copy of a look-ahead fault dict, or raise ValueError.

    Keys (all optional):
      fallback_from_s / fallback_until_s : send 22-byte packets for frames due
          in [from, until); `until` None or absent = to the end of the run.
      drop_every N  : frame k (counted from 0) is not transmitted when
          (k + 1) % N == 0.  N >= 2.
      late_every N, late_ms X : frame k is transmitted X ms after its due time
          when (k + 1) % N == 0 (and it is not dropped).  N >= 2 and
          0 < X < the frame period, so a late frame still arrives before the
          next one."""
    if not faults:
        return {}
    unknown = set(faults) - PI_LA_FAULT_KEYS
    if unknown:
        raise ValueError("look-ahead faults: unknown key(s) %s (allowed: %s)"
                         % (", ".join(sorted(unknown)),
                            ", ".join(sorted(PI_LA_FAULT_KEYS))))
    out = {}
    if faults.get("fallback_from_s") is not None:
        out["fallback_from_s"] = float(faults["fallback_from_s"])
        until = faults.get("fallback_until_s")
        out["fallback_until_s"] = None if until is None else float(until)
        if (out["fallback_until_s"] is not None
                and out["fallback_until_s"] <= out["fallback_from_s"]):
            raise ValueError("look-ahead faults: fallback_until_s must be "
                             "after fallback_from_s")
    elif faults.get("fallback_until_s") is not None:
        raise ValueError("look-ahead faults: fallback_until_s needs "
                         "fallback_from_s")
    for key in ("drop_every", "late_every"):
        if faults.get(key) is not None:
            n = int(faults[key])
            if n != faults[key] or n < 2:
                raise ValueError("look-ahead faults: %s must be an integer "
                                 ">= 2 (got %r)" % (key, faults[key]))
            out[key] = n
    if out.get("late_every") is not None:
        late_ms = faults.get("late_ms")
        if late_ms is None:
            raise ValueError("look-ahead faults: late_every needs late_ms")
        late_ms = float(late_ms)
        if not (0.0 < late_ms < period_s * 1000.0):
            raise ValueError("look-ahead faults: late_ms must lie in (0, %g) "
                             "ms (got %g)" % (period_s * 1000.0, late_ms))
        out["late_ms"] = late_ms
    elif faults.get("late_ms") is not None:
        raise ValueError("look-ahead faults: late_ms needs late_every")
    return out


# F10: the four fields an EMS policy may set — see PiCommander.tick(). Deliberately
# narrower than PiCommander.state's key set, which also carries droop_enable (the
# reserved/discarded byte, .ino:4880-4881).
POLICY_ALLOWED_FIELDS = frozenset(
    {"v_setpoint", "power_share_setpoint", "charge_goal", "mode_cmd"})


class PiCommander:
    """Plays a scenario's pi-command timeline onto the same socket as the injection
    frames, at a fixed rate.

    A timeline is a list of (t_seconds, fields) applied in order; `fields` may set
    any of v_setpoint / power_share_setpoint / charge_goal / mode_cmd /
    droop_enable, and unspecified fields HOLD their previous value — matching the
    firmware, which also holds a field it rejects (comment .ino:4869,
    code .ino:4874-4876).

    Rate: PI_CMD_HZ.  The firmware's Pi watchdog wants regular traffic, and a
    command packet is what marks the link alive (`last_rx_ms`, .ino:4854), so the
    commander keeps sending the held state even between timeline entries.
    """

    PI_CMD_HZ = 50.0

    def __init__(self, timeline, rate_hz=PI_CMD_HZ, policy=None, policy_name=None,
                 always_active=False, mute_after=None, lookahead=False,
                 v_profile=None, la_faults=None):
        self.timeline = sorted(timeline or [], key=lambda e: e[0])
        self.period = 1.0 / rate_hz
        self.next_tx = 0.0
        self.idx = 0
        self.counter = 0
        self.sent = 0
        self.state = {"v_setpoint": 0.0, "power_share_setpoint": 0.5,
                      "charge_goal": 0.0, "mode_cmd": MODE_SAFE, "droop_enable": 0}
        self.last_applied = None
        # ── Mode A: emulated Pi EMS ──────────────────────────────────────────
        # `policy` is an EMS_STRATEGIES callable; when set it SUBSTITUTES for the
        # timeline lookup below (the two are mutually exclusive by construction —
        # main() refuses --ems on a scenario whose timeline it would silently
        # replace without saying so).  Cadence, held-field semantics, packet
        # format and the watchdog-keepalive role are all unchanged: the policy
        # only decides WHAT the held state is, never WHEN a packet goes out.
        self.policy = policy
        self.policy_name = policy_name
        self.policy_calls = 0
        self.last_fb = None
        # ── --replay-commands: externally-driven state ───────────────────────
        # A third command source exists in replay mode: neither a timeline nor a
        # policy, but the RECORDED v_sp/share_sp of the log being replayed, which
        # the caller writes straight into `self.state` before each tick.  Such a
        # commander has an EMPTY timeline and NO policy, so active() would be
        # False and tick() would never transmit.  `always_active` is the explicit
        # opt-in for that case; it changes nothing else (cadence, packet, counters
        # and held-field semantics are identical) and defaults False, so every
        # existing construction behaves byte-for-byte as before.
        self.always_active = bool(always_active)
        # ── `pi-silence`: stop commanding at a scripted time ─────────────────
        # WHY THIS EXISTS.  The firmware's Pi watchdog (checkPiWatchdog,
        # .ino:4976-4985, called unconditionally from loop() at :4381) stamps
        # `last_rx_ms` ONLY in the 22-byte command branch (:5043-5044).  It is
        # therefore fully INDEPENDENT of the injection stream's own staleness
        # clock (`hilLastFrameMs`, :5132) — and until now nothing in this suite
        # could exercise it, because apply_scenario()'s `tx_enabled` gates BOTH
        # streams together (:4172 injection, :4192 commands) and `comm-loss`
        # kills both at once.  Muting the COMMANDER alone, with injection
        # continuing at full rate, is the only stimulus that isolates it.
        #
        # None (the default) means "never mute", so every existing construction
        # is byte-identical.  A muted tick returns None WITHOUT advancing
        # `next_tx`, `counter` or `sent` — the commander goes silent, it does not
        # accumulate a backlog to burst out later.
        self.mute_after = None if mute_after is None else float(mute_after)
        # ── Look-ahead frame send (WQ-060, command protocol 2) ───────────────
        # lookahead False (the default) sends the 22-byte packet and reads none
        # of the state below (since WQ-066 both streams share the 20 ms
        # deadline grid in tick()).  With it True, each due
        # tick is one 20 ms FRAME and sends one 33-byte packet
        # (pack_pi_command_la): N = 2, the commander's own frame index (starts
        # at 0, +1 per frame, modulo 65536; distinct from `counter`, which
        # counts datagrams) and the setpoints of frames j + 1 and j + 2.
        #
        # FUTURE-SETPOINT RULE (see future_setpoints()):
        #   * timeline commander: the v_setpoint the timeline will hold at
        #     t + period and t + 2 period (a peek; nothing is applied early);
        #   * EMS policy with a scenario `v_profile`: piecewise(v_profile, ...)
        #     at those times, but ONLY when this frame's v_setpoint IS the
        #     profile value at t (a strategy that generates its own speed, or
        #     overrides the profile on this frame, gets the hold rule);
        #   * otherwise (policy without a profile, --replay-commands): HOLD the
        #     present setpoint in both slots (FF section 6.3 "no look-ahead").
        #   * WQ-061 (thesis D-546 / D-547, the Pi bridge's rule): 0.0 in both
        #     slots while the held mode_cmd is MODE_SAFE, and 0.0 for a future
        #     time before the first or after the last point of a v_profile.
        #     A timeline has no end: past its last entry it holds its last
        #     value (the peek above).
        #
        # SILENCE: a muted tick (pi-silence) returns before any of this, so the
        # frame index does not advance and no packet leaves, in both modes;
        # comm-loss never calls tick() at all (tx_enabled), likewise in both.
        self.lookahead = bool(lookahead)
        self.v_profile = v_profile or None
        self.la_faults = validate_la_faults(la_faults, self.period)
        if self.la_faults and not self.lookahead:
            raise ValueError("look-ahead faults need lookahead=True")
        self.frame_index = 0          # index of the NEXT frame (16-bit on the wire)
        self.la_frames = 0            # frames produced (all lengths, drops included)
        self.la_sent_33 = 0           # 33-byte packets handed to the caller
        self.la_sent_22 = 0           # 22-byte fallback packets handed to the caller
        self.la_dropped = 0           # frames not transmitted (drop_every / stale late)
        self.la_late = 0              # frames transmitted late
        self._late_queue = []         # [(release_t, packet)], oldest first
        self._la_on_profile = False   # WQ-070: this frame follows v_profile

    def muted(self, t):
        """True once this commander has gone permanently silent (`mute_after`)."""
        return self.mute_after is not None and t >= self.mute_after

    def active(self):
        """True if this commander will ever transmit (timeline, EMS policy, or an
        externally-driven state — see `always_active`)."""
        return (self.always_active or bool(self.timeline)
                or self.policy is not None)

    def tick(self, t, fb_factory=None):
        """Return a packet to send at time t, or None.

        `fb_factory` is a zero-argument callable returning the feedback view dict
        for an EMS policy.  It is invoked ONLY on a due commander tick (50 Hz), not
        on every 1 kHz sim tick — assembling the view is the caller's cost and there
        is no reason to pay it 20x over."""
        if self.muted(t):
            # `pi-silence`: the emulated Pi has stopped.  Return BEFORE the
            # timeline walk and before any counter moves — a dead Pi neither
            # advances its own script nor queues packets.  `self.state` freezes
            # at whatever it last sent, which is what the cmd_* CSV columns
            # should show ("what this process last commanded"), and `sent` stops
            # rising so the exit summary reports the real packet count.
            # Look-ahead: a dead Pi delivers no delayed packet either.
            if self._late_queue:
                self.la_dropped += len(self._late_queue)
                self._late_queue = []
            return None
        # WQ-070 Look-Ahead Grid Sampling: in look-ahead mode a due frame is
        # sampled at its DEADLINE-GRID time `due`, not at the jittered host
        # time t (see _la_due()).  The timeline is walked up to `due` on a due
        # tick, so the frame carries the state the timeline holds at the grid
        # instant; entries in (due, t] apply on the next tick.  The 22-byte
        # mode (lookahead False) walks to t exactly as before.
        due = self._la_due(t) if self.lookahead else None
        walk_to = t if due is None else due
        while (self.idx < len(self.timeline)
               and self.timeline[self.idx][0] <= walk_to):
            self.state.update(self.timeline[self.idx][1])
            self.last_applied = self.timeline[self.idx]
            self.idx += 1
        if not self.active() or t < self.next_tx:
            return None
        if self.policy is not None:
            fb = fb_factory() if fb_factory is not None else {"t": t}
            self.last_fb = fb
            self.policy_calls += 1
            out = self.policy(t, fb) or {}
            # UNSET FIELDS HOLD — the same contract as a timeline entry and as the
            # firmware itself (comment .ino:4869, code .ino:4874-4876 holds a
            # field it rejects).
            # F10: the documented policy-return contract is exactly the four
            # command fields a Pi actually decides. `self.state` also carries
            # `droop_enable` (the reserved/discarded byte, .ino:4880-4881) so a
            # policy CAN'T set it here — gate against the narrower allow-list,
            # not against self.state's keys, or droop_enable would silently be
            # accepted like a real field.
            for k, v in out.items():
                if k not in POLICY_ALLOWED_FIELDS:
                    raise KeyError("EMS policy returned unknown field %r "
                                   "(allowed: %s)"
                                   % (k, ", ".join(sorted(POLICY_ALLOWED_FIELDS))))
                self.state[k] = v
        # WQ-070: a policy frame that follows the scenario v_profile at t is
        # re-sampled at the grid time `due` (the real Pi sends grid-exact
        # 50 Hz table values, thesis D-547).  Successive frames then differ by
        # the profile's grid differences, so FFL-18's discrete slope sees no
        # host-jitter pulses.  A strategy that sets its own speed is left alone.
        self._la_on_profile = False
        if (due is not None and self.policy is not None and self.v_profile
                and float(self.state["v_setpoint"])
                == piecewise(self.v_profile, t)):
            self._la_on_profile = True
            self.state["v_setpoint"] = piecewise(self.v_profile, due)
        # WQ-061 / WQ-066: THE COMMAND CADENCE IS A DEADLINE GRID, for both
        # the 33-byte look-ahead stream (WQ-061) and the 22-byte stream
        # (WQ-066). `t` is wall-clock time sampled at the ~1 kHz host tick, so
        # re-arming from `t` (the pre-WQ-066 22-byte rule, next_tx = t +
        # period) adds each tick's phase residual to every period: measured
        # 48.6-48.7 frames/s (20.55 ms) on the offline host plant, 2.7 % slow
        # against the t_sp = 20 ms the firmware's phase clock assumes
        # (DRIVE_FF_T_SP_S) and the 50 Hz the Pi bridge sends on its timer
        # (thesis D-546 / D-547). The stream advances by exactly one period
        # per packet and re-anchors only when a whole period late (a stall or
        # a comm-loss gap), so it never bursts to catch up. WQ-066 moved the
        # 22-byte stream onto this grid: every 22-byte leg's command instants
        # moved (packet content and held-field semantics are unchanged).
        self.next_tx += self.period
        if self.next_tx <= t:
            self.next_tx = t + self.period
        self.counter = (self.counter + 1) & 0xFFFF
        if self.lookahead:
            return self._la_frame(t, due)
        self.sent += 1
        return pack_pi_command(
            int(t * 1000.0), self.counter, self.state["v_setpoint"],
            self.state["power_share_setpoint"], self.state["charge_goal"],
            self.state["mode_cmd"], self.state["droop_enable"])

    # ── Look-ahead helpers (WQ-060) ──────────────────────────────────────────
    def _la_due(self, t):
        """WQ-070: the deadline-grid time of the frame due at t, or t when no
        frame is due (t < next_tx).  The grid is the one tick() advances:
        `next_tx` before it moves.  When tick() re-anchors (a whole period
        late: a stall or a comm-loss gap), the new grid starts at t, so the
        frame is sampled at t and the next one at t + period.  Rounded to
        1 ns so an accumulated float grid point (e.g. 3.0199999999) still
        meets a timeline entry written at 3.02."""
        if t < self.next_tx:
            return t
        due = self.next_tx
        if due + self.period <= t:
            due = t
        return round(due, 9)

    def _timeline_v_at(self, tf):
        """v_setpoint the timeline will hold at time tf (a peek: no state moves)."""
        v = self.state["v_setpoint"]
        i = self.idx
        while i < len(self.timeline) and self.timeline[i][0] <= tf:
            if "v_setpoint" in self.timeline[i][1]:
                v = self.timeline[i][1]["v_setpoint"]
            i += 1
        return v

    def future_setpoints(self, t, on_profile=None):
        """(v of frame j + 1, v of frame j + 2) for the frame whose grid time
        is t.

        See the FUTURE-SETPOINT RULE in __init__.  Returned as floats; the
        present value is self.state["v_setpoint"].  WQ-070: tick() passes the
        frame's deadline-grid time (_la_due) and `on_profile` (whether the
        policy's frame followed v_profile before the grid re-sample); None
        keeps the pre-WQ-070 test `present == piecewise(v_profile, t)`."""
        present = float(self.state["v_setpoint"])
        # WQ-070: rounded to 1 ns, as _la_due(), so the peek at the next grid
        # point meets a timeline entry written there (4.02 + 0.02 is
        # 4.039999999999999 in binary and missed the 4.04 entry: 98 of the
        # share-step ramp's frames disagreed with the next frame's present).
        t1 = round(t + self.period, 9)
        t2 = round(t + 2.0 * self.period, 9)
        # WQ-061 (2026-11-30): THE BRIDGE'S SAFE AND PROFILE-END RULE (thesis
        # D-546 Bridge Held Command Rule, D-547 Look-Ahead Frame Source). The
        # Pi bridge sends 0.0 in both future slots while the held mode is
        # SAFE, and the drive-cycle node sends 0.0 for a future time before
        # the profile start or after its end. Until WQ-061 this commander held
        # the present setpoint in both cases. It now follows the bridge; no
        # leg needs the old hold (the firmware runs no drive law outside Run,
        # and every profile in the registry ends at 0.0). The present setpoint
        # is unchanged: the 22-byte stream stays byte-identical.
        if int(self.state.get("mode_cmd", MODE_SAFE)) == MODE_SAFE:
            return 0.0, 0.0
        if self.policy is None and self.timeline:
            return (float(self._timeline_v_at(t1)),
                    float(self._timeline_v_at(t2)))
        if self.policy is not None and self.v_profile:
            if on_profile is None:
                on_profile = present == piecewise(self.v_profile, t)
            if on_profile:
                t_first = float(self.v_profile[0][0])
                t_last = float(self.v_profile[-1][0])

                def _at(tf):
                    if tf < t_first or tf > t_last:
                        return 0.0          # D-547: before the start / after the end
                    return piecewise(self.v_profile, tf)
                return _at(t1), _at(t2)
        return present, present

    def _la_frame(self, t, due=None):
        """Produce frame `self.frame_index` at t; return the packet or None.

        WQ-070: `due` is the frame's deadline-grid time (_la_due); the
        fallback window and the future setpoints are evaluated at it.  The
        timestamp field and the drop / late hooks stay on the send time t."""
        tg = t if due is None else due
        k = self.la_frames
        frame = self.frame_index & 0xFFFF
        self.frame_index = (self.frame_index + 1) & 0xFFFF
        self.la_frames += 1
        f = self.la_faults
        fb_from = f.get("fallback_from_s")
        fb_until = f.get("fallback_until_s")
        fallback = (fb_from is not None and tg >= fb_from
                    and (fb_until is None or tg < fb_until))
        if fallback:
            pkt = pack_pi_command(
                int(t * 1000.0), self.counter, self.state["v_setpoint"],
                self.state["power_share_setpoint"], self.state["charge_goal"],
                self.state["mode_cmd"], self.state["droop_enable"])
        else:
            v1, v2 = self.future_setpoints(
                tg, self._la_on_profile if due is not None else None)
            pkt = pack_pi_command_la(
                int(t * 1000.0), self.counter, self.state["v_setpoint"],
                self.state["power_share_setpoint"], self.state["charge_goal"],
                self.state["mode_cmd"], self.state["droop_enable"],
                frame, v1, v2)
        if f.get("drop_every") and (k + 1) % f["drop_every"] == 0:
            # Lost on the wire: the Pi sent it (counter and frame index moved),
            # the board never sees it.
            self.la_dropped += 1
            return None
        if f.get("late_every") and (k + 1) % f["late_every"] == 0:
            self._late_queue.append((t + f["late_ms"] / 1000.0, pkt))
            return None
        self._count_sent(pkt)
        return pkt

    def _count_sent(self, pkt):
        self.sent += 1
        if len(pkt) == PI_CMD_LA_SIZE:
            self.la_sent_33 += 1
        else:
            self.la_sent_22 += 1

    def release_late(self, t):
        """Return a delayed look-ahead packet whose release time has come, or
        None.  Call once per sim tick BEFORE tick(), so a late frame always goes
        out ahead of the next one.  A packet held past one full frame period
        (a comm-loss window swallowed its release) is discarded as dropped:
        a stale frame is not replayed after the link returns.  A muted
        commander (pi-silence) releases nothing."""
        if self.muted(t):
            self.la_dropped += len(self._late_queue)
            self._late_queue = []
            return None
        while self._late_queue and self._late_queue[0][0] <= t:
            release_t, pkt = self._late_queue.pop(0)
            if t - release_t > self.period:
                self.la_dropped += 1
                continue
            self.la_late += 1
            self._count_sent(pkt)
            return pkt
        return None

    def lookahead_summary(self):
        """Counters for the run metadata / exit print (None when off)."""
        if not self.lookahead:
            return None
        return {"frames": self.la_frames, "sent_33": self.la_sent_33,
                "sent_22": self.la_sent_22, "dropped": self.la_dropped,
                "late": self.la_late, "next_frame_index": self.frame_index}
