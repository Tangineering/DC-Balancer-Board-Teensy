# Laptop Pi Emulator — Operator Checklist

The laptop Pi emulator lets the bench laptop replace the Raspberry Pi on the Teensy Ethernet link. It sends the
Pi command packets (22 bytes, or 33 bytes with look-ahead) at 50 Hz from fixed profiles, receives telemetry v4, and
applies the Pi safety reactions. Each run writes one folder that correlates with the board's `RLnnnn.BLG`. Section 7
describes the live EMS entries, which run the Pi's own EMS nodes (WQ-077 Laptop Live EMS). Section 8 describes the
test plans, which run a whole bench session step by step (WQ-079 Bench Test Plans).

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
| Test plans | `tools/pi_emulator/data/test_plans.json`; plan record `plan.json` in each plan folder | WQ-079 |

## 7 Live EMS (WQ-077)

The live EMS entries run the Pi's own ROS 2 node files on the laptop: the bridge
(`teensy_bridge_node_2026-11-03A.py`, EKF SoC and H2 usage), one EMS node and the drive-cycle node. The files are
unmodified copies in `tools/pi_ros_nodes/` (sources and SHA-256 in `SOURCES.json`). ROS 2 is not installed: a small
in-process stand-in for `rclpy` runs the `main()` of each node on its own thread (D-148 Laptop Live EMS Route). Each
run records a rosbag folder that `tools/rosbag_analysis/` reads unchanged.

### 7.1 Setup

The live EMS needs no setup in addition to section 1. The executable contains the node files and their Python.

NOTE: `live:sdp` needs numpy and scipy. The release executable contains them (section 7.5). The fallback script
(section 5) needs them installed (`py -3 -m pip install numpy scipy`); without them the menu shows `live:sdp` as
`[unavailable]`.

### 7.2 Each run

1. Do steps 1 to 9 of section 2.
2. Press Enter for the menu.
3. Type the number of a `live:` entry (after the fixed profiles).
4. Select the drive cycle, or "none".
5. Answer the EMS questions. They are the questions of `fchev_run.sh`.
6. When there is no drive cycle, type the run length in seconds.
7. Select the rosbag recording (default yes).
8. Read the start plan: the bridge at 0 s, the EMS at 3 s, the drive cycle at 6 s, and the cycle 3 s after that.
9. Press S to start.
10. To stop the run at any time, push the space bar or Esc.

NOTE: The board enters Run when the EMS starts (about 3 s), then waits at 0 m/s until the drive cycle plays. The run
ends 3 s after the cycle ends.

NOTE: The commands go through the same sender and stop path as a fixed profile: 22-byte packets on the 20 ms grid,
the share inside 0.16 to 0.84 (unless `--share-override`), `v_setpoint` inside 0 to 4.0 m/s, `charge_goal` 0, and
SAFE until Idle on every stop. These Pi-side failures also stop the run, with their reason on the end line:
a node that stops by itself, a bridge that sends nothing for 0.3 s ("Pi bridge silent"), and an EMS that stops
publishing or falls back to SAFE after the Run request ("Pi EMS silent", "Pi EMS stopped commanding Run").

NOTE: On the Pi, a hung bridge or EMS sends nothing, and the board's 500 ms watchdog latches PI_TIMEOUT. The laptop
sends SAFE after 0.3 s instead, so the board goes to Idle without a fault.

The command line does the same without the menu, for example:

    PiEmulator.exe live simple --cycle FTP75_smoothed_50Hz_3.5mps
    PiEmulator.exe live sweep --duration 120 --ems-param waveform:=staircase --ems-param period_s:=20.0 --ems-param v_hold:=1.0
    PiEmulator.exe live sdp --cycle UDDS_trimmed_3.5mps

CAUTION: Type a decimal point in a ROS parameter of type double (`period_s:=20.0`, not `period_s:=20`). An integer
value stops the node at startup, as on the Pi, and the run stops.

### 7.3 After the run

1. Do steps 1 to 4 of section 4.
2. Find the rosbag in the run folder: `rosbag_<ems>_<date>_<time>\`, with one `.mcap` and `metadata.yaml`.
3. Find the node log in `ros_nodes.log` of the run folder.
4. To analyse the bag, run a `tools/rosbag_analysis/` script on the rosbag folder, for example
   `python fchev_plot.py <run folder>\rosbag_simple_<date>_<time>`.

NOTE: As on the Pi, the bag starts 5 s after the bridge (when `fchev_run.sh` starts its recorder pane) and ends when
the run stops, before the SAFE frames (`fchev_run.sh --stop` ends the bag pane first). When a run ends without
closing its bag (a crash or a killed window), the next start of the emulator, a `live` command and `correlate`
repair it and print "Rosbag repaired".

NOTE: `sidecar.json` of a live run has a `live` block: the node files and their SHA-256, the parameters of each node,
the topic counts, the bridge datagram count and the frames where the share, the speed or `charge_goal` was limited.

### 7.4 Differences from the Pi

| Item | Pi | Laptop |
|---|---|---|
| ROS 2 | Jazzy, one process per node, DDS | in-process stand-in, one thread per node |
| Command cadence | one datagram per `/ems_command` (20 Hz) and from the bridge watchdog | the last bridge command on the 50 Hz grid |
| `charge_goal` | as the EMS commands | 0 (no charge path on this bench) |
| Share | as the EMS commands (0 to 1) | 0.16 to 0.84 unless `--share-override` |
| Rosbag | `ros2 bag record -a`, chunked MCAP | every node topic and `/rosout`, unchunked MCAP |
| Topics not recorded | none | `/parameter_events`, `/events/write_split` |
| Hung bridge or EMS | board watchdog latches PI_TIMEOUT after 500 ms | SAFE after 0.3 s, run stops, no fault |
| Telemetry into the bridge | one packet about every 21 ms | one packet about every 21 ms (21.7 ms median receive spacing on the fw39-bench plan), up to one emulator loop (about 10 ms) late |
| `time.monotonic()` in the nodes | Linux clock, ns resolution | `time.perf_counter()` (since 1.2.1) |

NOTE: Before 1.2.1 the nodes saw Windows Python 3.12's `time.monotonic()`, which steps every 15.6 ms. The drive-cycle
node then read an elapsed time of exactly 0.0 at playback start and died ("not enough values to unpack (expected 3,
got 2)"), which stopped the live steps of a plan. The node defect is real but latent on the Pi; it is reported in
`docs/pi_drive_cycle_change_request_20261202.md`.

NOTE: The bridge's SoC EKF and H2 integrators take dt from `time.monotonic()` between packets. The emulator gives the
bridge one packet or none per loop; two packets arrive together only after a loop stall (section 7.6). Before 1.2.1,
2.4 to 2.8 % of the bridge samples had dt = 0, which the EKF skips. These samples came from the 15.6 ms steps of the
clock, not from bursts. The next sample then got the whole interval, so the integrated coulombs and grams were kept.
Since 1.2.1, dt is always more than 0.

NOTE (WQ-081): The emulator sends a share of 0.16 for each EMS share below 0.16 (unless `--share-override`). An EMS
that asks for battery-only (share 0) gets 0.16 on the board. The simple and SDP EMS do this above a SoC of about
0.75. On the board, the Run log and the telemetry, a battery-only request and a 0.16 request are therefore the same.
The EMS request is in the rosbag (`/ems_command`); `sidecar.json` gives the number of clamped frames
(`share_clamped_frames`).

### 7.5 Build with numpy and scipy

The release executable is built with an interpreter that has PyInstaller, numpy and scipy, so `live:sdp` works with
no installation on the laptop. These commands make that interpreter with `uv` and build the release. Run them from the
repository root in PowerShell.

    uv venv --python 3.12 C:\build\venv_pi_emulator
    uv pip install --python C:\build\venv_pi_emulator\Scripts\python.exe pyinstaller numpy scipy
    powershell -ExecutionPolicy Bypass -File tools\pi_emulator\build_exe.ps1 -Python C:\build\venv_pi_emulator\Scripts\python.exe

NOTE: The build prints "numpy and scipy found: live:sdp is included". With an interpreter without them (for example
`.venv_benchlog`) it prints "live:sdp is unavailable in the exe" and the build continues. The 1.3.0 release (round-20261203-1) was built
with Python 3.12, PyInstaller, numpy and scipy 1.18.1 (versions in `release/BUILD_INFO.txt`); its zip is
`tools/pi_emulator/release/PiEmulator_1.3.0.zip`.

### 7.6 Node clock and stall record (WQ-081)

The node clock applies since 1.2.1 and the stall record since 1.3.0.

Table 7.6-1 gives the clocks of the build interpreters, as `time.get_clock_info()` reports them.

| Interpreter | `monotonic()` | `perf_counter()` |
|---|---|---|
| uv CPython 3.12.13 (the 1.2.0 release build) | `GetTickCount64()`, 0.015625 s | `QueryPerformanceCounter()`, 1e-07 s |
| CPython 3.13.13 and 3.14.5 | `QueryPerformanceCounter()`, 1e-07 s | `QueryPerformanceCounter()`, 1e-07 s |

The node files see `time.perf_counter()` as `time.monotonic()` on every interpreter. The 3.0 s start delay of the
drive-cycle node is 192 steps of 15.625 ms. On the 3.12 clock, the first tick after the start delay therefore read an
elapsed time of exactly 0.0, and the node stopped. `self-test` prints the two clocks of the running program on its
`clock` line, and `sidecar.json` records them in `laptop.clock_info`.

Each run folder holds `stalls.csv`. It has one `gap` row for each loop or timer that resumed more than 30 ms late,
and one `gc` row for each Python garbage collection of 1 ms or more and for each generation-2 collection.

| Source | What it measures |
|---|---|
| `sender` | the time between two passes of the 50 Hz sender thread |
| `main-rx` | the time between two passes of the main loop (telemetry receive, USB, safety) |
| `bridge-rx` | live runs: the time from one return of the bridge's receive call to the next call |
| `<node>/timer<i>` | live runs: the time that a node timer fired after its period (`expected_ms`) |
| `gc` | the time of one garbage collection, and its generation |

NOTE: `length_ms` is the gap (for a timer, the time after its period); `run_t_s` is the time from the first frame.
`sidecar.json` has a `stalls` block with the number of passes, the gaps over 30 ms and the longest gap of each source,
and the count, total and longest time of the collections of each generation.

NOTE: A whole-process stall shows as gaps of the same length in `sender`, `main-rx` and the node timers at the same
`run_t_s`. A `gc` row at that time gives the cause. A stall without a `gc` row has a different cause, for example the
operating system, the disk, or one long call that holds the Python interpreter.

## 8 Test plans (WQ-079)

A test plan is a whole bench session that the emulator runs step by step. Each step is one run of section 3 or
section 7, or an Idle-rates dwell. Each step keeps the pre-run check, the Idle check, the SAFE stop path, the S-11,
S-02 and V_batt stops, the share clamp and `charge_goal` 0. The plans are in `data\test_plans.json` of the release.

### 8.1 The plans

The table below is the WQ-079 order, now the plan `fw39-bench-wq073`; it does not show step 3 `vesc-warmup`, so its
steps 3 to 13 are steps 4 to 14 of that plan. For `fw39-bench` and the current step numbers, see section 9.1.
`fw39-bench` needs the `[BUILD]` line `fw=39`, `USE_DRIVE_FEEDFORWARD=1` and `BENCH_TEST=1`. It has 13 steps and
takes about 34 min with the 20 s rest gaps.

| No. | Step | Kind | What it does | Serves |
|---|---|---|---|---|
| 1 | `idle-rates-nolog` | Idle rates | 30 s in Idle, no Run log, `#` at start and end | WQ-049 |
| 2 | `idle-rates-log` | Idle rates | 30 s in Idle with the Run log armed, `#` at start and end, then close | WQ-049 |
| 3 | `exact-tick-log` | profile | `hil:exact-tick`, look-ahead on, Run log on, `#` every 5 s | WQ-076, WQ-049 |
| 4 | `exact-tick-nolog` | profile | as step 3 with the Run log off | WQ-049 |
| 5 | `ripple-ff` | profile | `hil:drive-ripple-meas-ff`, look-ahead on, `#` every 5 s | WQ-064 |
| 6 | `ripple-fb` | profile | as step 5 with look-ahead off (the fw v38 law on the same build) | WQ-064 |
| 7 | `ftp75-ff` | profile | `cycle:FTP75_smoothed_50Hz_3.5mps`, look-ahead on | WQ-064 |
| 8 | `ftp75-drop10` | profile | as step 7 with `drop_every` 10 | WQ-064 |
| 9 | `step-22` | profile | `step:2p0-1p2` (22-byte packets) | WQ-064 |
| 10 | `la-fallback` | profile | `hil:lookahead-fallback` (drop, late and 22-byte faults) | WQ-064 |
| 11 | `live-simple-ftp75` | live | `live simple` on the FTP-75 smoothed cycle, rosbag on | WQ-077 |
| 12 | `live-sweep` | live | `live sweep`, staircase, `period_s` 20.0, `v_hold` 1.0, 120 s, rosbag on | WQ-077 |
| 13 | `live-sdp-ftp75` | live | `live sdp` on the FTP-75 smoothed cycle, rosbag on | WQ-077 |

`fw39-ffoff` needs `fw=1039` and `USE_DRIVE_FEEDFORWARD=0` (the FF-off build). It has 4 steps, about 9 min: the unscored `vesc-warmup` first (as in the other plans),
then `ripple-ffoff` (as step 5), `ftp75-ffoff` (as step 7) and `step-22-ffoff` (as step 9). Run it after you flash the
FF-off build.

NOTE: Every step uses the Run log unless the table says otherwise. An Idle-rates step sends SAFE frames (`mode_cmd`
4, `v_sp` 0) on the 50 Hz grid and never requests Run.

### 8.2 Before a plan

1. Do steps 1 to 9 of section 2.
2. Charge the battery pack. The bench does not charge it, and a step stops at V_batt below 7.6 V.
3. For step 13 (`live-sdp-ftp75`), make sure that the SOC is above 0.30.
4. Put an SD card in the Teensy.

### 8.3 Run a plan

1. Press Enter for the menu.
2. Push T.
3. Type the plan number.
4. Read the steps, their purposes and the estimated duration.
5. To remove a step or put it back, type its number.
6. To start at step n, type `F` and the number, for example `F5`.
7. Push S to start the plan.
8. Make sure that the build check shows PASS. A mismatch stops the plan before the first frame.
9. Keep the emulator window in focus.

NOTE: Between two steps the emulator waits for the Idle reply, then counts down the rest gap on the live line. To
pause the plan, push the space bar or Esc during the rest gap. Then push C to continue or A to stop the plan.

NOTE: The command line does the same without the menu, for example:

    PiEmulator.exe plan list
    PiEmulator.exe plan run fw39-bench --steps 1-10
    PiEmulator.exe plan run fw39-ffoff --yes

`--force` starts a plan after a build mismatch or a preflight FAIL.

### 8.4 When a step does not complete

The plan stops before the next step when a step ends with any reason other than `complete`: an operator stop, a
latched fault (S-11), telemetry loss, the V_batt stop, or a refusal.

1. Read the end reason.
2. When the emulator says that the board is in State 99, reboot the Teensy. Then do the State-98 `G` bring-up and push
   `Q`, so that the board is in Idle.
3. Push R to do the step again, S to skip it, or A to stop the plan.

NOTE: A retry does the pre-run check again and makes a new run folder. `plan.json` keeps each attempt.

### 8.5 Resume a plan

1. Push T in the menu.
2. Push N to resume the newest plan that did not finish.

NOTE: A plan that was stopped with A, or that ended with a crash or a closed window, continues at its first step that
is not `done` or `skipped`. The command line form is `PiEmulator.exe plan resume [<plan folder>]`. A step that ran
while the window closed is done again.

### 8.6 After a plan

1. Find the plan folder `runs\plan_<plan id>_<date>_<time>\`. It holds `plan.json` and one run folder per step, for
   example `03_exact-tick-log_<date>_<time>\`.
2. Pull the SD card and put it in the laptop.
3. Double-click `Collect Logs.cmd` in the emulator folder (desktop shortcut "Pi Emulator - Collect Logs"). It asks
   for the card folder (Enter keeps `D:\`) and the plan folder (Enter keeps the newest plan). The command line form
   is `.\PiEmulator.exe plan-collect --card <card folder> [--plan <plan folder>]`; PowerShell needs the `.\`.
4. Read `summary.txt` in the plan folder: the end reason, the `RLnnnn.BLG` name, the rosbag folder, the packet-rate
   verdict and the first and last `#` rate line of each step.
5. Make sure that each step that has a Run log shows its `RLnnnn.BLG` name.
6. Read the card files that match no step at the end of `summary.txt`.

NOTE: `plan-collect` copies each matched `RLnnnn.BLG` into the run folder of its step. It does not move or delete a
card file. It matches by the file name and the `start_millis` of the BLG header, as `correlate` does. It also writes
`summary.csv` with the same columns.

NOTE: The run folders of a plan are inside the plan folder, where `correlate` does not look. Use `plan-collect` for the
runs of a plan.

NOTE: `--force` overrides only the build check. Each step still does the pre-run check and the Idle check.

## 9 Bench plan validity (WQ-082)

This section adds to sections 3, 4 and 8. Where it differs from them, this section applies.

### 9.1 The look-ahead latch and the plan order

A 33-byte step sets the board's look-ahead latch. On an image without WQ-073 Look-Ahead Fallback Unlatch the latch
stays set in Idle until a reboot, so a later 22-byte step runs FFL-18 under the hold rule and not the fw v38 law.
`FW_VERSION` and the `[BUILD]` line read 39 with and without WQ-073, so the emulator cannot tell the images apart. The
rule that the emulator uses is the operator's answer.

| Plan | Order | Use it |
|---|---|---|
| `fw39-bench` | 1-2 Idle rates, 3 `vesc-warmup`, 4 `ripple-fb`, 5 `step-22`, 6-8 the live steps, 9 `exact-tick-log`, 10 `exact-tick-nolog`, 11 `ripple-ff`, 12 `ftp75-ff`, 13 `ftp75-drop10`, 14 `la-fallback` | on any fw v39 image |
| `fw39-bench-wq073` | 1-2 Idle rates, 3 `vesc-warmup`, then steps 3 to 13 of the section 8.1 table as steps 4 to 14 (33-byte steps first) | only on an image with WQ-073 |
| `fw39-ffoff` | `vesc-warmup` added as step 1 | the FF-off build (no latch) |

Step 3 `vesc-warmup` is not scored. It is a 16 s 22-byte cruise at 1.2 m/s (`hil:purge-dip`, look-ahead off, no Run
log). The first Run of a boot closes MOT_PWR and powers the VESC, which holds about 5 s at +12 A with v 0 before
motion; the warm-up takes that delay, so no scored step starts on it. Keep the Idle-rates steps 1 and 2 first.

The steps `vesc-warmup`, `ripple-fb`, `step-22`, `live-simple-ftp75`, `live-sweep` and `live-sdp-ftp75` carry
`"needs_latch_clear": true` in `data\test_plans.json`. The step list shows "needs the look-ahead latch clear (fw v38 law)" for them. A plan
whose selected order puts such a step after a 33-byte step shows a NOTE under its step list.

1. Start the plan (section 8.3).
2. When a selected step needs the latch clear, the emulator asks whether the image includes WQ-073. Push Y, N or U.
3. When you push N or U and a step needs the latch clear after a 33-byte step, read the WARNING. Then push C to
   continue or A to stop before the plan folder is made.
4. Unless the image has WQ-073, power-cycle the Teensy before the plan if a 33-byte run has happened since boot.

NOTE: The command line takes the answer as `--unlatch yes` or `--unlatch no`, for example
`PiEmulator.exe plan run fw39-bench-wq073 --unlatch yes`. With `--yes` and no `--unlatch` the answer is "unknown": the
warning prints and the plan starts. `plan.json` records the answer, the steps that need the latch clear and the
conflicts in `latch_check`; `summary.txt` repeats them.

NOTE: The Run log shows the drive law that each step ran. On every step that is meant for the fw v38 law, the `ff_bits`
column of `tools\pi_emulator_analysis\scout_plan.py` must not show bit0.

### 9.2 The packet-rate verdict

The end lines and `summary.txt` show the packet-rate verdict of the send grid (`grid.py`, D-152 Send Grid Verdict):

| Verdict | When |
|---|---|
| FAIL | a counter, frame-index or length break; more lost slots than 0.1 % of the slots and more than 3; or one gap more than 250 ms |
| WARN | any stall (a gap more than 30 ms); 1 to 3 lost slots that are more than 0.1 % of the slots; the grid deviation p99 more than 0.5 ms; more than 0.5 % of the frames more than 2 ms off the grid; or a gap more than 100 ms |
| PASS | none of the above |
| N/A | a step with look-ahead fault hooks (`drop_every`, `late_every`, the 22-byte fall-back) |

The sender keeps its 20 ms grid and starts a new grid only when a frame goes out one whole period or more late. Only
then are slots lost: one for each whole period of the delay. A frame 10 to 20 ms late (a gap of 30 to 40 ms) is a
stall, but the next frame catches up on the old grid and no slot is lost. The anchor of each grid is the median of
the send-time offsets. A gap across a counter break is a designed drop, not a stall.

NOTE: The spacing mean, p50, p99 and p99.9 and the count outside 20 +/- 0.2 ms (FF 7.3.3 step 6) are still in the end
lines, `sidecar.json` and `plan.json`, as report-only values.

NOTE: The emulator does not score the Teensy side. The D-623 phase error, the ticks at the hold and the drive law
(`ff_bits`) come from the Run log; the `pi-emulator-plan-analysis` skill scores them after the plan. `summary.txt`
says so for each step.

NOTE: To score run folders again, for example an older plan, use the command line. On the laptop, run it from the
`fallback` folder of the release, for example `cd C:\PiEmulator\fallback` and then
`py -3 -m pi_emulator.grid C:\PiEmulator\runs\plan_fw39-bench_<date>_<time>`. In a repository checkout, run
`python -m pi_emulator.grid <plan or run folder>` from the `tools` folder.
