# Pi-emulator plan folder - data conventions and traps

Single source of truth for agent briefs of the `pi-emulator-plan-analysis` skill. The BLG
conventions (`../../benchlog-agent-analysis/references/log-conventions.md`) and the bag
conventions (`../../rosbag-agent-analysis/references/bag-conventions.md`) still apply to those
instruments; this file covers the emulator files, the joins between instruments, and the traps
first met on the fw39-bench plan of 2026-12-01. The emulator source
(`tools/pi_emulator/runner.py`, `plan.py`, `live.py`) is the authority if this file disagrees.

## 1 Folder layout

```
plan_<id>_<stamp>/
  plan.json        definition (steps, purposes, required build) + per-step record (attempts,
                   end_reason, blg_closed, packet_rate_verdict, '#' rate lines, rosbag path)
  summary.txt/.csv one row per step; summary.txt also lists every card file (mostly old logs)
  index.csv        one row per run folder: run tag, BLG name, teensy_ms at log open / first /
                   last telemetry, end reason, laptop start time
  NN_<step>_<stamp>/
    commands.csv   every datagram SENT: perf_s (laptop perf_counter), t_s (since run start),
                   len (22 / 33), timestamp_ms, counter, mode_cmd, v_setpoint, share,
                   charge_goal, la_n, frame, v1, v2 (look-ahead setpoints j+1, j+2), kind, hex
    telemetry.csv  every 58-byte v4 telemetry packet RECEIVED: perf_s, t_s, timestamp_ms
                   (Teensy millis), pkt_counter, v_actual, V_batt, I_batt, I_charge, V_fc,
                   I_fc, V_bus, V_rgn, V_chg, power_share_actual, droop_fc_q16, droop_bt_q16,
                   charger_status, switch_state, fault_flags (latched since fw v39, D-142),
                   error_code, error_source_state, hex
    usb.log        USB console lines with laptop perf_s: [BUILD], key help, Run-log arm/open/
                   close with records and dropped, state edges "State a -> State b", '#' rate lines
    sidecar.json   config (profile, look-ahead, la_faults, share spec, charge_goal), firmware
                   banner, laptop clock anchors, link, results (packet_rate stats + strict
                   verdict, run_log name / closed records / dropped)
    RLnnnn.BLG     the step's Run log (State-1 'L'; samples Idle, Run and Finish); decoded by
                   the benchlog pipeline into RLnnnn/RLnnnn.csv + PNGs
    rosbag_<ems>_<stamp>/  live steps only: unchunked MCAP of every node topic + /rosout
    ros_nodes.log  live steps only: the node logs (bridge, EMS, drive_cycle)
```

A step may have several attempts (a stopped attempt keeps its folder; plan.json's step record
points at the last one). `index.csv` lists all of them.

## 2 Clocks and joins

- **Laptop clock:** `perf_s` in commands.csv, telemetry.csv and usb.log share one
  `time.perf_counter()` base within a session, so command, telemetry and console events of a
  step join directly on `perf_s`.
- **Teensy clock:** telemetry `timestamp_ms` = Teensy `millis()`; BLG `t_us` = Teensy `micros()`
  (wraps at 2^32 us = 71.6 min). `index.csv` `teensy_ms_log_open` is the millis at the Run-log
  open. Join BLG to telemetry by `timestamp_ms*1000 ~ t_us` (+-1 ms plus the telemetry latency).
- **Run tag:** `sidecar.run_tag_hex` is written into BLG header bytes 28-31 only for HIL `HLnnnn`
  files (WQ-068); bench `RLnnnn` files carry 0 there. Correlate an RL file to its folder by the
  header `start_millis` against `index.csv` `teensy_ms_log_open` (match within 1 ms).
- **Rosbag:** ROS time = laptop wall clock (`time.time()`); `sidecar.laptop.clock_at_start`
  holds both `perf_counter` and `time_time` to convert.

## 3 Traps

1. **commands.csv is the SEND time on Windows, not the Teensy arrival time.** A 20.000 ms mean
   with about 1 % of spacings outside 20 +/- 0.2 ms, in short/long pairs, is laptop scheduler
   jitter. The emulator's `packet_rate_verdict` applies FF 7.3.3 step 6 strictly to send times,
   so it reads FAIL on almost every step. Thesis D-623 replaced the spacing bound by the phase
   criterion: arrival is judged on the Teensy by `ff_ph_err` at each `ff_la_frame` change and
   `ff_x_read` against `DRIVE_FF_X_HOLD` (2.0). Long single gaps (tens to hundreds of ms) are a
   different class: check them against the board watchdog (500 ms) and the bridge SAFE age.
2. **Laptop receive times are not the Teensy send interval.** Use `timestamp_ms` and
   `pkt_counter` for Teensy-side cadence and loss. On fw39-bench the receive spacing had a
   21.7 ms median with few bursts, but the node clocks of the 1.2.0 exe (Python 3.12 on Windows)
   step in 15.6 ms, so 2.4-2.8 % of bridge samples get dt = 0 (the EKF skips them).
3. **'#' rate lines measure since the previous '#'.** The first line of a step spans the rest
   gap and the Idle lead-in (drive ~0.4 Hz); the last line spans the Finish edge (partial
   rates). Run-window rates: the lines with drive > 400 Hz. Idle rates: lines with drive 0.
4. **The BLG is sampled, not every loop.** On fw v39 bench the Run log records about every
   1.17 ms (~854 Hz) while '#' reports the loop at ~1690 Hz. Per-loop statistics come from the
   v10 fields (`loop_period_last_us`, `loop_period_max_us` since the previous stored record,
   `loop_seq` steps mod 256), not from record spacing. Drive-tick statistics use
   `drive_tick_last_us` on rows where `drive_tick_seq` stepped and `drive_tick_inherited` == 0.
5. **FFL-18 runs only with a seen 33-byte frame.** Decoded `ff_bits` columns: `ff_path_ffl18`
   (bit0, path in use), `ff_enable` (bit1), `ff_la_seen` (bit2), `ff_la_lookahead_seen` (bit3),
   `ff_build_ff` (bit4; FF-off builds have 0 and log fw 1039), `ff_build_prototype` (bit5).
   **The look-ahead latch (`ff_la_lookahead_seen`) survives Idle on fw v39:** it is cleared only
   by the Pi watchdog in States 2/3 (`checkPiWatchdog()`) or `hilWarmReset()` (HIL), so after the
   first 33-byte step of a boot every later 22-byte step (look-ahead off, `step-22`, every live
   EMS step) runs FFL-18 under the 22-byte HOLD RULE, not the fw v38 law (fw39-bench 2026-12-01:
   RL0231 22->31, every later log 31). Never infer the law from the frame length: read `ff_bits`
   per log. A fw v38-law baseline needs a fresh power cycle with no 33-byte frame, the FF-off
   build, or WQ-073 Look-Ahead Fallback Unlatch.
   **Since WQ-073 (on the bench image from 2026-12-02)** three 22-byte packets clear bit3, also in
   Idle; bit0 then drops at the next controller reset (Idle->Run) or zero cutoff, so a 22-byte
   step reads 31 > 23 > 22 (FF-off build: 12 > 4). `FW_VERSION` stays 39 on both images, so the
   ff_bits sequence is the only way to tell them apart.
6. **`ff_ph_err` holds the phase error of the LAST new frame**; read it only on rows where
   `ff_la_frame` changed. `ff_x_read` is the position read on the last drive tick: count
   "ticks at the hold" as drive ticks (not records) with `ff_x_read >= DRIVE_FF_X_HOLD`.
7. **Live steps differ from the Pi** (`docs/LAPTOP_PI_EMULATOR.md` 7.4): `charge_goal` is sent
   as 0 whatever the EMS asks, the share is clamped to 0.16..0.84 unless `--share-override`, the
   command goes out on the 50 Hz grid as the latest bridge command, a hung node stops the run
   with SAFE after 0.3 s (no PI_TIMEOUT fault). The rosbag `/ems_command` shows what the EMS
   asked; commands.csv shows what was sent.
8. **Laptop drive-cycle mass:** the drive_cycle node logs `mass=3.5kg`; the firmware and the
   EMS demand use `M_EFF` 3.54873559723 kg (D-135). Note it where a power or demand comparison
   depends on it.
9. **Battery drift across a plan:** steps run back to back with a 20 s rest; V_batt and SoC
   fall through the session. Compare steps that are A/B pairs (ripple-ff vs ripple-fb, ftp75-ff
   vs ftp75-drop10) with the battery state of each stated.
10. **No FC power on the bench is the default:** check `V_fc` and `I_fc` before scoring any
    share result; a share of 0.5 commanded with a bench supply on FC is not the H-20.
11. **51 ms single-pass loop stalls in the telemetry slot** (fw39-bench 2026-12-02, RL0244 and
    RL0246): `pollAg105()` runs a Wire read every ~21 ms even with the charger unpowered, and an
    occasional transaction hits the Teensy Wire 50 ms timeout. Signature: `loop_period_max_us`
    51.02-51.06 ms, starting 21.6 ms after the previous telemetry stamp, the telemetry interval
    72 ms with `pkt_counter` +1, ~25 drive ticks lost, `ff_ph_err` 2.2-2.5. Do not read it as an
    SD stall (those were 4-43 ms at 4 MiB offsets past 228 s, removed by WQ-080) or a link stall.
12. **First Run after every boot or flash meets a booting VESC:** MOT_PWR closes at Run entry
    (`switch_state` 35 -> 38 -> 39) and the motor sits on +12 A for 5.29 s with v_act 0. Score
    the first motion step of a boot from after the launch.
13. **Hard braking from 2 m/s cuts the VESC out for ~0.5 s** (`V_rgn` peaks ~18.3 V raw, the
    motor coasts at drag deceleration under -12 A). Bench step undershoot is set by this, not by
    the drive law; the HIL plant has no cut-out.
