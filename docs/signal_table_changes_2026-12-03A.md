# Signal Table Changes, Revision 2026-12-03A

## 1. Scope

This document lists every cell that differs between `references/FCHEV_Signal_Table_2026-11-30B.xlsx` and `references/FCHEV_Signal_Table_2026-12-03A.xlsx`. Revision 2026-12-03A derives from revision 2026-11-30B. The Pi author applies the revision from this list without a workbook diff (D-140 Signal Table Pi Hand-Off). The revision adds one value to the telemetry field `error_code` (Packet A, offset 55) for WQ-086 Encoder Loss Guard (D-151 Encoder Loss Bounds). The source is `teensy_controller/teensy_controller.ino` at fw v39 with the WQ-086 revision (`ErrorCode_t`, `errorCodeStr()`, `encLossGuardTick()`). The telemetry layout, the length (58 bytes), the checksum span (bytes 1–56), `TELEMETRY_VERSION` (v4) and command protocol 2 are unchanged.

## 2. New `error_code` value

The telemetry `error_code` obeys the following rule from fw v39 (WQ-086 revision):

- 0x11 `ENC_LOSS` names a latch by the encoder loss guard. The guard latches when, in a closed-loop drive mode (State 2, or the State-98 `D`, `Y` and `V` modes), the drive command is at or above 6 A, the published speed `v_actual` is under 0.10 m/s and the bus-side source power is over 2.0 W, all for 300 ms.
- The telemetry `fault_flags` word for this latch is 0x8000 ERROR alone, because `fault_flags` has no free cause bit. `error_code` is the only name of the cause. The Pi rule S-11 (any `fault_flags` bit set → SAFE) fires as for every other latch.
- The guard is not compiled under `HIL_SIM`, so an HIL run never reports 0x11.

The previous Signal Table list of `error_code` values (Signal Table N24) also lacked 0x10 `HIL_STALE`; this revision adds it with 0x11.

## 3. Row insertions

No row was inserted, moved or deleted on any sheet. The cell references in Section 4 are the same in both revisions.

## 4. Changed cells

### 4.1 Signal Table

Table 1 lists the 2 changed cells of the sheet Signal Table. For A2, only the fragments shown change; the rest of the cell text is unchanged.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A2 | 2 | … \| Rev 2026-11-30B \| … 20260622 board, firmware v39 (WQ-059 revision) \| … | … \| Rev 2026-12-03A \| … 20260622 board, firmware v39 (WQ-086 revision) \| … | Revision and firmware labels only |
| N24 | 24 | ErrorCode_t: 0x00 NONE, 0x01 OC_FC, 0x02 UV_BATT, 0x03 OV_BUS, 0x04 SWITCH_CONFLICT, 0x05 PI_TIMEOUT, 0x06 OV_BATT, 0x07 UV_FC, 0x08 OC_BT, 0x09 UV_BUS, 0x0A OV_RGN, 0x0B OV_CHG, 0x0C I2C_CHARGER, 0x0D CHARGER_STAT, 0x0E INIT_FAIL, 0x0F MOT_HOTPLUG (added). Latches on the first fault. | ErrorCode_t: 0x00 NONE, 0x01 OC_FC, 0x02 UV_BATT, 0x03 OV_BUS, 0x04 SWITCH_CONFLICT, 0x05 PI_TIMEOUT, 0x06 OV_BATT, 0x07 UV_FC, 0x08 OC_BT, 0x09 UV_BUS, 0x0A OV_RGN, 0x0B OV_CHG, 0x0C I2C_CHARGER, 0x0D CHARGER_STAT, 0x0E INIT_FAIL, 0x0F MOT_HOTPLUG, 0x10 HIL_STALE (HIL_SIM only), 0x11 ENC_LOSS (added fw v39 WQ-086: encoder loss guard; fault_flags reads 0x8000 alone). Latches on the first fault. | WQ-086, D-151; teensy_controller.ino `ErrorCode_t` |

### 4.2 Packet Format

Table 2 lists the 2 changed cells of the sheet Packet Format. For A1, only the fragment shown changes.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | … \| Rev 2026-11-30B \| Verified against teensy_controller.ino fw v39 (WQ-059 revision) … | … \| Rev 2026-12-03A \| Verified against teensy_controller.ino fw v39 (WQ-086 revision) … | Revision and firmware labels only |
| H23 | 23 | Latched primary State-99 cause (ErrorCode_t); 0x0F = MOT_HOTPLUG; 0x10 = HIL_STALE (HIL_SIM only). Append-only enum. | Latched primary State-99 cause (ErrorCode_t); 0x0F = MOT_HOTPLUG; 0x10 = HIL_STALE (HIL_SIM only); 0x11 = ENC_LOSS (fw v39 WQ-086 encoder loss guard: drive command >= 6 A, \|v_actual\| < 0.10 m/s and bus-side source power > 2.0 W for 300 ms in a closed-loop drive mode; fault_flags reads 0x8000 alone, no cause bit; never under HIL_SIM). Append-only enum. | WQ-086, D-151; teensy_controller.ino `encLossGuardTick()` |

### 4.3 Safety & Timeouts

Table 3 lists the 1 changed cell of the sheet Safety & Timeouts.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | Safety Rules, Timeouts & Fallback Logic \| Rev 2026-11-30B \| Teensy thresholds verified against teensy_controller.ino fw v39 (WQ-059 revision) | Safety Rules, Timeouts & Fallback Logic \| Rev 2026-12-03A \| Teensy thresholds verified against teensy_controller.ino fw v39 (WQ-086 revision) | Revision and firmware labels only |

### 4.4 Interface Config

Table 4 lists the 1 changed cell of the sheet Interface Config. Only the fragment shown changes.

| Cell | Old row | Old value | New value | Source |
|---|---|---|---|---|
| A1 | 1 | … Raspberry Pi 5 \| Rev 2026-11-30B | … Raspberry Pi 5 \| Rev 2026-12-03A | Revision label only |

## 5. Pi action

A Pi decoder that names `error_code` values adds 0x11 `ENC_LOSS`. No parsing, offset or rule change is required: the value arrives in the existing byte, and S-11 already sends SAFE on the 0x8000 latch word.
