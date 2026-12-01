# Laptop Pi Emulator — Operator Checklist

The laptop Pi emulator lets the bench laptop replace the Raspberry Pi on the Teensy Ethernet link. It sends the
Pi command packets (22 bytes, or 33 bytes with look-ahead) at 50 Hz from fixed profiles, receives telemetry v4, and
applies the Pi safety reactions. Each run writes one folder that correlates with the board's `RLnnnn.BLG`. Live EMS
and ROS 2 are outside the scope of this tool (WQ-077 Laptop Live EMS).

## 1 One-time setup

1. Copy the `PiEmulator` folder (or unzip `PiEmulator_<version>.zip`) to the laptop, for example to `C:\PiEmulator`.
2. Connect the Ethernet adapter that goes to the Teensy.
3. Open PowerShell with "Run as administrator".
4. Run `powershell -ExecutionPolicy Bypass -File C:\PiEmulator\laptop_setup.ps1`.
5. Make sure that each of the seven steps shows PASS.
6. When step 2 shows FAIL with several adapters, run the script again with `-AdapterName "<name>"`.

NOTE: The script sets the adapter to the static address 192.168.1.100/24 and adds an inbound firewall rule for
UDP 5000. `-Revert` sets the adapter back to DHCP and removes the rule. `-DryRun` shows the changes and makes none.

## 2 Before each session

1. Flash the bench build: `HIL_SIM 0`, `USE_ETHERNET 1`, `BENCH_TEST 1` (a flags commit, per the flags-as-flashed rule).
2. Connect the Ethernet cable before you power the board.

WARNING: Connect the Ethernet cable before you power the board. A `USE_ETHERNET 1` build stops in `Ethernet.begin()`
when it has no link, and the board does not start.

3. Connect the Teensy USB cable to the laptop.
4. Close the Arduino Serial Monitor. The emulator must own the USB port.
5. Double-click "Pi Emulator" on the desktop.
6. When the firmware line shows WARN "boot banner not seen", unplug and replug the Teensy USB cable, then press R.
7. On a `BENCH_TEST 1` board, do the State-98 `G` bring-up, then `Q`, before the preflight.
8. Make sure that the preflight shows PASS for link, telemetry, firmware, V_batt, V_bus and faults.

NOTE: The preflight checks telemetry at about 47.6 Hz (one packet per 21 ms), firmware v39 or 1039 with `HIL_SIM 0`,
`USE_ETHERNET 1` and `BENCH_TEST 1`, V_batt at or above 7.6 V, V_bus at or above 13.5 V, and fault_flags 0.

## 3 Each run

1. Press Enter for the menu.
2. Type the profile number.
3. Select the look-ahead, the share profile and the variant (`drop_every`, late frames).
4. Read the summary line.
5. Press S to start.
6. Look at the live line: speed, source current, share, state, faults and the packet spacing.
7. To stop the run at any time, push the space bar or Esc.

CAUTION: Do not close the window during a run unless you must. A close sends SAFE packets, but the window can end
before the board reaches Idle.

NOTE: The emulator sends a valid 33-byte frame before the Run request. A stop sends `mode_cmd` 4 (SAFE) and `v_sp` 0
until the board reports Idle, or for 2 s. The run also stops on a latched fault (S-11), on telemetry loss (S-02 and
S-26, 450 ms), and on V_batt below 7.6 V for 1 s. The share command stays inside 0.16 to 0.84 unless
`--share-override` is given.

## 4 After the run

1. Read the end lines: the end reason, the packet-rate check (FF 7.3.3) and the `RLnnnn.BLG` name.
2. Find the run folder in `C:\PiEmulator\runs\`. It holds `commands.csv`, `telemetry.csv`, `usb.log` and
   `sidecar.json`.
3. After you pull the SD card, run `PiEmulator.exe correlate --card <card folder>`.
4. Make sure that each `RL` file maps to one run folder.

## 5 Without the executable

1. Install Python 3.8 or newer.
2. Run `py -3 C:\PiEmulator\fallback\pi_emulator\run_emulator.py`.

NOTE: The fallback script is the same code as the executable and uses the standard library only. `self-test` checks
the encoder and a loopback run on 127.0.0.1 and needs no board.

## 6 Reference

| Item | Value | Source |
|---|---|---|
| Teensy address | 192.168.1.50, commands to UDP 5001 | `.ino` `setup()`, `local_port` |
| Laptop address | 192.168.1.100, telemetry on UDP 5000 | `.ino` `pi_ip`, `pi_port` |
| Command frame | 20 ms deadline grid (`tools/pi_command.py`, shared with the HIL simulator) | WQ-066, WQ-070 |
| Teensy Pi watchdog | 500 ms, States 2 and 3 only (S-01) | `PI_TIMEOUT_MS` |
| Signal table | `references/FCHEV_Signal_Table_2026-11-30B.xlsx` | D-140 |
| Build | `tools/pi_emulator/build_exe.ps1` | WQ-076 |
