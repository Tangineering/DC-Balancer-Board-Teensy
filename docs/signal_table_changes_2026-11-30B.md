# Signal Table Changes, Revision 2026-11-30B

## 1. Scope

This document lists every cell that differs between `references/FCHEV_Signal_Table_2026-11-30A.xlsx` and `references/FCHEV_Signal_Table_2026-11-30B.xlsx`. Revision 2026-11-30B derives from revision 2026-11-30A. The Pi author applies the revision from this list without a workbook diff (D-140 Signal Table Pi Hand-Off). The revision changes the meaning of the telemetry field `fault_flags` (Packet A, offset 53) for WQ-059 Latched Fault Telemetry (D-142 Latched Fault Telemetry, which answers Q-29 Pi Fault Bit Rule). The source is `teensy_controller/teensy_controller.ino` at fw v39 with the WQ-059 revision (`triggerFault()`, `telemetryFaultFlags()`, `sendTelemetry()`) and `PLAN.md` block "6b-WQ-059". The telemetry layout, the length (58 bytes), the checksum span (bytes 1–56) and `TELEMETRY_VERSION` (v4) are unchanged; command protocol 2 is unchanged.

## 2. Telemetry `fault_flags` rule

The telemetry `fault_flags` obeys the following rule from fw v39 (WQ-059 revision):

- While no fault is latched, the word is 0.
- When a fault latches, the word is the latching cause bit ORed with 0x8000 ERROR; `error_code` names the cause.
- The word stays constant until the latch clears. On the vehicle, only a Teensy reset clears the latch (State 99 does not auto-clear).

The transient over/under-limit indications (OV_BUS 0x0004 inside its 10 ms persistence window, UV_BATT 0x0002 and UV_BUS 0x0100 during the armed dwell, UV_FC 0x0040 on every armed H-20 purge dip) and any cause raised after the latch are not sent. They stay on the Teensy SD log (BLG record) and the HIL observation frame. The Pi rule S-11 (any `fault_flags` bit set → SAFE) is unchanged and now fires only on a latched fault. A Pi bag recorded from firmware before this revision carries the live word with the transient bits.

## 3. Row insertions

No row was inserted, moved or deleted on any sheet. The cell references in Section 4 are the same in both revisions.

## 4. Changed cells

### 4.1 Signal Table

Table 1 lists the 2 changed cells of the sheet Signal Table.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A2 | 2 | Raspberry Pi 5 (EMS)  ↔  Teensy 4.1 (Low-Level Control)  \|  UC Davis Future Mobility Lab  \|  Rev 2026-11-30A  \|  Telemetry protocol v4 (58-byte), command protocol 2 (22-byte + 33-byte look-ahead) — 20260622 board, firmware v38  \|  Interface: Ethernet (UDP)  \|  FC: H-20 PEM 20W | Raspberry Pi 5 (EMS)  ↔  Teensy 4.1 (Low-Level Control)  \|  UC Davis Future Mobility Lab  \|  Rev 2026-11-30B  \|  Telemetry protocol v4 (58-byte), command protocol 2 (22-byte + 33-byte look-ahead) — 20260622 board, firmware v39 (WQ-059 revision)  \|  Interface: Ethernet (UDP)  \|  FC: H-20 PEM 20W | Revision and firmware labels only |
| N22 | 22 | uint16 LE: 0x0001 OC_FC, 0x0002 UV_BATT, 0x0004 OV_BUS, 0x0008 SWITCH_CONFLICT, 0x0010 PI_TIMEOUT, 0x0020 OV_BATT, 0x0040 UV_FC, 0x0080 OC_BT, 0x0100 UV_BUS, 0x0200 OV_RGN, 0x0400 OV_CHG, 0x0800 I2C_CHARGER, 0x1000 CHARGER_STAT, 0x2000 INIT_FAIL, 0x4000 MOT_HOTPLUG (added), 0x8000 ERROR (latch marker). NOTE: under a BENCH_TEST=1 flash, OC_FC, UV_BATT, SWITCH_CONFLICT, OC_BT and CHARGER_STAT are COMPILED OUT and can never be set. | (old value) + " Since fw v39 (WQ-059): latched faults only; see Packet Format H22." | WQ-059, D-142 |

### 4.2 Packet Format

Table 2 lists the 2 changed cells of the sheet Packet Format.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | UDP Packet Definitions — Teensy 4.1  ↔  Raspberry Pi 5  \|  Interface: Ethernet (UDP)  \|  Rev 2026-11-30A  \|  Verified against teensy_controller.ino fw v38 (TELEMETRY_VERSION 4, PI_CMD_PROTOCOL_VERSION 2) — telemetry layout UNCHANGED from Rev 2026-06-23A; 33-byte look-ahead command packet ADDED (Packet C) | UDP Packet Definitions — Teensy 4.1  ↔  Raspberry Pi 5  \|  Interface: Ethernet (UDP)  \|  Rev 2026-11-30B  \|  Verified against teensy_controller.ino fw v39 (WQ-059 revision) (TELEMETRY_VERSION 4, PI_CMD_PROTOCOL_VERSION 2) — telemetry layout UNCHANGED from Rev 2026-06-23A; 33-byte look-ahead command packet ADDED (Packet C) | Revision and firmware labels only |
| H22 | 22 | 16-bit LE fault bitmask, incl. 0x4000 MOT_HOTPLUG. Re-evaluated every tick: OV_BUS 0x0004, UV_BATT 0x0002, UV_FC 0x0040 and UV_BUS 0x0100 also show TRANSIENT over/under-limit indications before (or without) a latch — UV_FC on every armed H-20 purge dip. 0x8000 ERROR marks the latch (State 99) and error_code names the cause. The Pi rule S-11 (any bit set → SAFE) therefore also fires on transients. | 16-bit LE fault bitmask, incl. 0x4000 MOT_HOTPLUG. LATCHED FAULTS ONLY since fw v39 (WQ-059, D-142): 0 while no fault is latched; when a fault latches, the latching cause bit \| 0x8000 ERROR, constant until the latch clears (State 99; error_code names the cause). Transient over/under-limit indications (OV_BUS 0x0004, UV_BATT 0x0002, UV_FC 0x0040 on every armed H-20 purge dip, UV_BUS 0x0100) and causes raised after the latch are NOT sent; they stay on the Teensy SD log (BLG) and the HIL observation frame. The Pi rule S-11 (any bit set → SAFE) therefore fires only on a latched fault. Firmware before this revision sent the live word with the transient bits. | WQ-059, D-142; teensy_controller.ino triggerFault(), telemetryFaultFlags(), sendTelemetry(); PLAN.md 6b-WQ-059 |

### 4.3 Safety & Timeouts

Table 3 lists the 2 changed cells of the sheet Safety & Timeouts. The trigger, owner, threshold, action and recovery of S-11 (B13 to F13) are unchanged.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | Safety Rules, Timeouts & Fallback Logic  \|  Rev 2026-11-30A  \|  Teensy thresholds verified against teensy_controller.ino fw v38 | Safety Rules, Timeouts & Fallback Logic  \|  Rev 2026-11-30B  \|  Teensy thresholds verified against teensy_controller.ino fw v39 (WQ-059 revision) | Revision and firmware labels only |
| G13 | 13 | Pi does NOT attempt to clear Teensy faults. fault_flags also carries TRANSIENT bits (OV_BUS, UV_BATT, UV_FC, UV_BUS) on every tick a rail is over/under its limit, before or without a latch; with fw v30, UV_FC 0x0040 shows on every armed H-20 purge dip. Only 0x8000 ERROR (with error_code) marks a latched fault. The trigger of this rule is unchanged in this revision. | Pi does NOT attempt to clear Teensy faults. The rule is UNCHANGED in Rev 2026-11-30B. Since fw v39 (WQ-059, D-142) fault_flags carries latched faults only: 0 until a fault latches, then the latching cause bit \| 0x8000 ERROR (error_code names the cause), so this rule now fires only on a latched fault. Transient bits (OV_BUS, UV_BATT, UV_FC on every armed H-20 purge dip, UV_BUS) stay on the Teensy SD log and the HIL observation frame and never reach the Pi. | WQ-059, D-142; PLAN.md 6b-WQ-059 |

### 4.4 Interface Config

Table 4 lists the 1 changed cell of the sheet Interface Config.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | Interface Configuration  \|  Ethernet UDP  \|  Teensy 4.1 (native Ethernet, DP83825 PHY)  ↔  Raspberry Pi 5  \|  Rev 2026-11-30A | Interface Configuration  \|  Ethernet UDP  \|  Teensy 4.1 (native Ethernet, DP83825 PHY)  ↔  Raspberry Pi 5  \|  Rev 2026-11-30B | Revision label only |

The sheet Fuel Cell Efficiency is unchanged. In total 7 cells changed on four sheets. Every workbook part other than the four edited worksheets (among them both charts, the drawing, the styles and the theme) is byte-identical to 2026-11-30A, and every cell keeps its style.
