# Laptop Pi Emulator — Operator Checklist

The laptop Pi emulator lets the bench laptop replace the Raspberry Pi on the Teensy Ethernet link. It sends the
Pi command packets (22 bytes, or 33 bytes with look-ahead) at 50 Hz from fixed profiles, receives telemetry v4, and
applies the Pi safety reactions. Each run writes one folder that correlates with the board's `RLnnnn.BLG`. Live EMS
and ROS 2 are outside the scope of this tool (WQ-077 Laptop Live EMS).

## 1 One-time setup

1. Use a dedicated USB Ethernet adapter for the Teensy link if you can. The setup removes the normal network
   settings of the adapter that it configures.
2. Copy the `PiEmulator` folder (or unzip `PiEmulator_<version>.zip`) to the laptop, for example to `C:\PiEmulator`.
   Keep the `_internal` folder next to `PiEmulator.exe`. The committed build is
   `tools/pi_emulator/release/PiEmulator_<version>.zip` in the repository; a `git pull` brings it.
3. Connect the Ethernet adapter that goes to the Teensy.
4. Open PowerShell with "Run as administrator".
5. Run `powershell -ExecutionPolicy Bypass -File C:\PiEmulator\laptop_setup.ps1`.
6. Read the present settings that step 3 shows, then type `YES` to continue.
7. Make sure that each of the seven steps shows PASS.
8. When step 2 shows FAIL with several adapters, run the script again with `-AdapterName "<name>"`.
9. Set the laptop to do nothing when the lid closes, on battery and plugged in (Control Panel, Power Options).

NOTE: The script saves the previous adapter settings in `laptop_setup_previous_<adapter>.json`. `-Revert` restores
them and removes the firewall rules. `-DryRun` shows the changes and makes none. The firewall step adds allow rules
for UDP 5000, `PiEmulator.exe` and the laptop's Python, and removes inbound block rules for those programs. Windows
makes a block rule when its network-access prompt is cancelled.

## 2 Before each session

1. Flash the bench build: `HIL_SIM 0`, `USE_ETHERNET 1`, `BENCH_TEST 1` (a flags commit, per the flags-as-flashed rule).
2. Connect the Ethernet cable before you power the board.

WARNING: Connect the Ethernet cable before you power the board. A `USE_ETHERNET 1` build stops in `Ethernet.begin()`
when it has no link, and the board does not start.

3. Connect the Teensy USB cable to the laptop.
4. Close the Arduino Serial Monitor. The emulator must own the USB port.
5. Double-click "Pi Emulator" on the desktop.
6. Power or reset the Teensy after the emulator window is open. The emulator then also records the boot banner.
7. On a `BENCH_TEST 1` board, do the State-98 `G` bring-up, then `Q`, so that the board is in Idle (State 1).
8. Press R to repeat the preflight.
9. Make sure that the preflight shows PASS for link, subnet, telemetry, firmware, V_batt, V_bus and faults.

NOTE: The firmware check sends `?` in Idle and reads the `[BUILD]` line of the reply (fw 39, `BENCH_TEST 1`,
`HIL_SIM 0`, `USE_ETHERNET 1`). fw 1039 is the feedforward-off build; it gives a WARN. When the reply has no
`[BUILD]` line, flash the current main bench build. The other checks are telemetry at about 47.6 Hz (one packet per
21 ms), V_batt at or above 7.6 V, V_bus at or above 13.5 V, fault_flags 0, and the bench subnet 192.168.1.0/24 on one
interface only. The emulator reopens the Teensy USB port by itself when the cable is reconnected.

## 3 Each run

1. Press Enter for the menu.
2. Type the profile number.
3. Select the look-ahead, the share profile and the variant (`drop_every`, late frames).
4. Read the summary line.
5. Press S to start. The emulator repeats the preflight and requires the Idle reply to `?` before the first frame.
6. Keep the emulator window in focus. The space bar and Esc work only in this window.
7. Look at the live line: speed, source current, share, state, faults and the packet spacing.
8. To stop the run at any time, push the space bar or Esc.

CAUTION: Do not close the window during a run unless you must. A close sends SAFE packets and holds them for up to
3 s, then Windows ends the program.

NOTE: `Isrc` on the live line is the bus-side source current I_fc + I_batt (the two boost outputs). Telemetry v4 has
no motor-current field. The state comes from the USB state lines; it shows `?` without USB.

NOTE: The HIL profiles `hil:purge-dip` and `hil:drive-ripple-meas-ff` are plain speed profiles on the bench. The
purge and the ripple are HIL stimuli that only the simulator injects.

NOTE: The emulator sends a valid 33-byte frame before the Run request. A stop, and also the end of a profile, sends
`mode_cmd` 4 (SAFE) and `v_sp` 0 until the board reports Idle, or for 2 s. The run also stops on a latched fault
(S-11), on telemetry loss (S-02 and S-26, 450 ms), on V_batt below 7.6 V for 1 s, and on an internal error. The share
command stays inside 0.16 to 0.84 unless `--share-override` is given.

## 4 After the run

1. Read the end lines: the end reason, the packet-rate check (FF 7.3.3, with the p50, p99 and p99.9 spacing) and the
   `RLnnnn.BLG` name.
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
| Laptop address | 192.168.1.100, telemetry on UDP 5000; commands leave from 192.168.1.100 | `.ino` `pi_ip`, `pi_port` |
| Command frame | 20 ms deadline grid on its own sender thread (`tools/pi_command.py`, shared with the HIL simulator) | WQ-066, WQ-070 |
| Teensy Pi watchdog | 500 ms, States 2 and 3 only (S-01) | `PI_TIMEOUT_MS` |
| Firmware build line | `[BUILD] fw=.. BENCH_TEST=.. HIL_SIM=.. USE_ETHERNET=.. USE_DRIVE_FEEDFORWARD=.. FC_CHARGE_ALLOWED=..` | WQ-078 |
| Signal table | `references/FCHEV_Signal_Table_2026-11-30B.xlsx` | D-140 |
| Build | `tools/pi_emulator/build_exe.ps1` | WQ-076 |
