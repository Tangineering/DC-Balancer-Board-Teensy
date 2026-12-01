"""Wire constants and the telemetry v4 decoder of the laptop Pi emulator.

Sources, in the order the item gives them (WQ-076; the signal table wins where
the two disagree, D-140):
  * references/FCHEV_Signal_Table_2026-11-30B.xlsx, sheet "Packet Format"
    (Packet A telemetry 58 B, Packet B command 22 B, Packet C look-ahead 33 B)
    and sheet "Safety & Timeouts" (S-01, S-02, S-11, S-26).
  * teensy_controller/teensy_controller.ino: sendTelemetry() (58 B, XOR of
    bytes 1-56), pi_ip / pi_port / local_port, PI_TIMEOUT_MS 500.
  * references/EMS/Pi_2026-11-05/teensy_bridge_node_2026-11-03A.py, the newest
    deployed bridge: T2P_FMT, the ports and the SAFE command tuple.

The command packets themselves are NOT encoded here: they come from
tools/pi_command.py, the encoder the HIL simulator uses too.

Stdlib only; Python 3.8 compatible.
"""

import struct

# ── Addresses (signal table "Packet Format" A2; .ino pi_ip / local_port) ────
TEENSY_IP = "192.168.1.50"          # Teensy static address (.ino setup())
LAPTOP_IP = "192.168.1.100"         # the Pi's address, which the laptop takes
TELEMETRY_PORT = 5000               # Teensy -> Pi (pi_port)
COMMAND_PORT = 5001                 # Pi -> Teensy (local_port)

# ── Telemetry v4 (Packet A, 58 B) ───────────────────────────────────────────
TELEM_SYNC = 0xAA
# Identical to the deployed bridge's T2P_FMT (teensy_bridge_node_2026-11-03A.py
# L107): sync, timestamp, counter, ten floats, two Q16 droop words,
# charger_status, switch_state, fault_flags (u16), error_code,
# error_source_state, checksum.
TELEM_FMT = "<BIH" + "f" * 10 + "HHBBHBBB"
TELEM_SIZE = struct.calcsize(TELEM_FMT)
assert TELEM_SIZE == 58
TELEM_FIELDS = (
    "sync", "timestamp_ms", "pkt_counter", "v_actual", "V_batt", "I_batt",
    "I_charge", "V_fc", "I_fc", "V_bus", "V_rgn", "V_chg",
    "power_share_actual", "droop_fc_q16", "droop_bt_q16", "charger_status",
    "switch_state", "fault_flags", "error_code", "error_source_state",
    "checksum")
TELEM_PERIOD_S = 0.021   # loop() gate millis() - lastSend > 20: one send per 21 ms

# switch_state bits (signal table Packet A offset 52)
SW_BITS = (("FC_BUS", 0x01), ("BT_BUS", 0x02), ("MOT_PWR", 0x04),
           ("REGEN", 0x08), ("FC_CHARGE", 0x10), ("BT_SEQ", 0x20))

# fault_flags bits (deployed bridge FAULT_* constants; signal table)
FAULT_NAMES = (
    (0x0001, "OC_FC"), (0x0002, "UV_BATT"), (0x0004, "OV_BUS"),
    (0x0008, "SW_CONFLICT"), (0x0010, "PI_TIMEOUT"), (0x0020, "OV_BATT"),
    (0x0040, "UV_FC"), (0x0080, "OC_BT"), (0x0100, "UV_BUS"),
    (0x0200, "OV_RGN"), (0x0400, "OV_CHG"), (0x0800, "I2C_CHARGER"),
    (0x1000, "CHARGER_STAT"), (0x2000, "INIT_FAIL"), (0x4000, "MOT_HOTPLUG"),
    (0x8000, "ERROR"))
FAULT_ERROR = 0x8000

MODE_NAMES = {0: "HYBRID", 1: "FC_ONLY", 2: "BATT", 3: "CHARGE", 4: "SAFE"}

# ── Pi-side safety timing (signal table "Safety & Timeouts") ────────────────
# S-02: no Teensy telemetry for > 200 ms -> freeze the EMS output, send no new
#       EMS commands.  The emulated bridge then applies S-26.
TELEMETRY_LOSS_S = 0.200
# S-26 (D-546): the held EMS fields older than 250 ms -> SAFE (share 0.5,
#       charge 0.0, MODE_SAFE, droop off; v_sp and both look-ahead slots 0.0).
BRIDGE_SAFE_AGE_S = 0.250
# S-01: the Teensy latches FAULT_PI_TIMEOUT after 500 ms without a command, in
#       States 2/3 only (PI_TIMEOUT_MS, .ino checkPiWatchdog()).
TEENSY_PI_TIMEOUT_S = 0.500

# The SAFE command the bridge sends (S-26; bridge L743 "0.0, 0.5, 0.0, MODE_SAFE,
# False").  The emulator's stop command is exactly this.
SAFE_FIELDS = {"v_setpoint": 0.0, "power_share_setpoint": 0.5,
               "charge_goal": 0.0, "mode_cmd": 4}

# ── fw v30 operating rule (signal table S-22 note; sdp_ems_node_newbuild.py) ─
# "until the purge interval is measured the Pi keeps power_share_setpoint
# strictly inside (0.15, 0.85)".  The deployed SDP node clamps to
# [share_band_min + share_band_margin, share_band_max - share_band_margin] =
# [0.15 + 0.01, 0.85 - 0.01] (sdp_ems_node_newbuild.py L218-L223, L289-L290).
SHARE_BAND_MIN = 0.15
SHARE_BAND_MAX = 0.85
SHARE_BAND_MARGIN = 0.01
SHARE_CMD_MIN = 0.16     # SHARE_BAND_MIN + SHARE_BAND_MARGIN, written out
SHARE_CMD_MAX = 0.84     # SHARE_BAND_MAX - SHARE_BAND_MARGIN, written out


def xor_span(data):
    c = 0
    for b in data:
        c ^= b
    return c


def decode_telemetry(data):
    """Decode one telemetry v4 datagram.

    Returns a dict of TELEM_FIELDS, or None when the length, the sync byte or
    the XOR over bytes 1-56 is wrong (the bridge drops such a packet, S-15)."""
    if len(data) != TELEM_SIZE or data[0] != TELEM_SYNC:
        return None
    if xor_span(data[1:-1]) != data[-1]:
        return None
    return dict(zip(TELEM_FIELDS, struct.unpack(TELEM_FMT, data)))


def encode_telemetry(fields):
    """Build a telemetry v4 datagram from a dict (fake Teensy and tests)."""
    vals = []
    for name in TELEM_FIELDS[:-1]:
        if name == "sync":
            vals.append(TELEM_SYNC)
        else:
            vals.append(fields.get(name, 0))
    body = struct.pack(TELEM_FMT[:-1], *vals)
    return body + bytes([xor_span(body[1:])])


def fault_names(flags):
    flags = int(flags)
    if not flags:
        return "none"
    return ",".join(n for b, n in FAULT_NAMES if flags & b)


def switch_names(bits):
    bits = int(bits)
    on = [n for n, b in SW_BITS if bits & b]
    return "+".join(on) if on else "-"


def clamp_share(value, override=False):
    """The fw v30 share rule: keep the command strictly inside (0.15, 0.85),
    at the deployed SDP node's margin (0.16 .. 0.84).  `override` (the bench
    override) passes the value through, limited to the firmware's own [0, 1]."""
    v = float(value)
    if override:
        return min(1.0, max(0.0, v))
    return min(SHARE_CMD_MAX, max(SHARE_CMD_MIN, v))
