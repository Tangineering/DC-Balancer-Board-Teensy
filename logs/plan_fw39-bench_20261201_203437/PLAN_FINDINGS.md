# PLAN_FINDINGS - fw39-bench 2026-12-01 (20:34-21:10)

Ledger of the pi-emulator-plan-analysis round over this plan folder. Build on the board: `[BUILD] fw=39 BENCH_TEST=1 HIL_SIM=0 USE_ETHERNET=1 USE_DRIVE_FEEDFORWARD=1 FC_CHARGE_ALLOWED=0`. Every Run log is BLG v10, fw_version 39, 0 dropped, close reason disarm.

## 0 Stage-0 scout

### 0.1 Plan scout (tools/pi_emulator_analysis/scout_plan.py)

```
step id                  la   end        blg     recs   drop pkt-mean p99   p999  max    out  cbrk tel   gap    states     runloop share drive faults Vb0>Vb1     ros
1    idle-rates-nolog       off  complete   -       -      -    19.999   20.08 22.04 22.9   18   0    1500  43     -          -       -     -     0      8.11>8.11   -
2    idle-rates-log         off  complete   RL0230. 27538  0    20.000   20.09 21.77 23.5   15   0    1504  53     -          -       -     -     0      8.11>8.11   -
3    exact-tick-log         on   complete   RL0231. 22822  0    20.000   20.10 22.87 23.0   11   0    1278  53     1>2>3>1    1708    850   500.0 0      8.11>8.09   -
4    exact-tick-nolog       on   complete   -       -      -    20.000   20.10 22.48 23.4   15   0    1277  33     1>2>3>1    1696    848   499.9 0      8.10>8.09   -
5    ripple-ff              on   complete   RL0232. 57557  0    20.000   20.16 22.88 26.1   45   0    3231  53     1>2>3>1    1690    845   500.0 0      8.10>8.08   -
6    ripple-fb              off  complete   RL0233. 57562  0    20.000   20.11 23.49 24.2   43   0    3230  52     1>2>3>1    1691    846   500.0 0      8.08>8.05   -
7    ftp75-ff               on   complete   RL0234. 292613 0    20.004   20.12 23.21 84.3   214  0    16361 99     1>2>3>1    -       -     -     0      8.07>8.03   -
8    ftp75-drop10           on   complete   RL0235. 292575 0    22.221   40.00 40.13 43.1   1818 1717 16359 44     1>2>3>1    -       -     -     0      8.03>7.98   -
9    step-22                off  complete   RL0236. 19386  0    20.000   20.11 22.87 23.3   9    0    1074  42     1>2>3>1    -       -     -     0      7.98>7.98   -
10   la-fallback            mix  complete   RL0237. 24420  0    22.213   40.00 40.14 40.3   438  142  1360  43     1>2>3>1    -       -     -     0      7.98>7.97   -
-    live-simple-ftp75      off  STOPPED    RL0238. 9189   0    19.999   20.08 20.92 20.9   5    0    502   43     1>2>3>1    -       -     -     0      7.97>7.96   1
11   live-simple-ftp75      off  complete   RL0239. 295392 0    20.015   20.08 22.35 102.8  92   0    16496 111    1>2>3>1    -       -     -     0      7.96>7.92   0
12   live-sweep             off  complete   RL0240. 102549 0    20.014   20.08 22.57 85.8   41   0    5771  80     1>2>3>1    -       -     -     0      7.90>7.91   0
13   live-sdp-ftp75         off  complete   RL0241. 295432 0    20.046   20.50 34.11 219.8  485  0    16498 307    1>2>3>1    -       -     -     0      7.92>7.83   0
ros_nodes.log 11_live-simple-ftp75_20261201_205441: [FATAL] [1796187291.840538] [drive_cycle]: node died: ValueError: not enough values to unpack (expected 3, got 2)
```

### 0.2 Run-log scout (tools/benchlog_analysis/scout_batch.py)

```
run     folder    ver  fw  profile  records  close   err  dropped  dur_s   dt_ms  rate_hz  Vbus_min  Icmd_max  vact_max  share_tail    notes
RL0230  complete  10   39  0x10     27538    disarm  0    0        31.55   1.134  882      15.91     0.00      0.000     -                  
RL0231  complete  10   39  0x10     22822    disarm  0    0        26.53   1.141  876      15.75     12.00     1.680     0.500+-0.032       
RL0232  complete  10   39  0x10     57557    disarm  0    0        67.56   1.171  854      15.80     12.00     2.741     0.500+-0.019       
RL0233  complete  10   39  0x10     57562    disarm  0    0        67.53   1.171  854      15.72     12.00     2.838     0.500+-0.020       
RL0234  complete  10   39  0x10     292613   disarm  0    0        343.58  1.171  854      15.79     11.49     3.560     0.500+-0.023       
RL0235  complete  10   39  0x10     292575   disarm  0    0        343.56  1.171  854      15.73     11.60     3.555     0.500+-0.024       
RL0236  complete  10   39  0x10     19386    disarm  0    0        22.53   1.140  877      15.72     12.00     2.099     -                  
RL0237  complete  10   39  0x10     24420    disarm  0    0        28.55   1.167  857      15.73     11.92     1.537     0.499+-0.048       
RL0239  complete  10   39  0x10     295392   disarm  0    0        346.47  1.171  854      15.63     12.00     3.555     0.180+-0.058       
RL0240  complete  10   39  0x10     102549   disarm  0    0        121.19  1.171  854      15.70     12.00     1.039     0.511+-0.088       
RL0241  complete  10   39  0x10     295432   disarm  0    0        346.48  1.171  854      15.63     12.00     3.556     0.181+-0.059       
```

### 0.3 Rosbag scout (tools/rosbag_analysis/scout_bags.py)

```
rosbag_simple_2026-12-01_20-54-47               4s vs=  203@50.0Hz gap=   24ms cg=[0.0, 0.0] vmax=0.00 Vbus_min=15.93 REGEN=0/0ep Ichg_max=0.000 Vrgn_max=13.62 err=[] flt=0x0000
rosbag_simple_2026-12-01_20-56-14             340s vs=16988@50.0Hz gap=  140ms cg=[0.0, 0.0] vmax=3.55 Vbus_min=15.66 REGEN=0/0ep Ichg_max=0.000 Vrgn_max=14.82 err=[] flt=0x0000
rosbag_sweep-clip_2026-12-01_21-02-22         115s vs= 5745@49.9Hz gap=   85ms cg=[0.0, 0.0] vmax=1.04 Vbus_min=15.86 REGEN=0/0ep Ichg_max=0.000 Vrgn_max=13.60 err=[] flt=0x0000
rosbag_sdp_2026-12-01_21-04-44                340s vs=16948@49.8Hz gap=  226ms cg=[0.0, 1.0] vmax=3.54 Vbus_min=15.66 REGEN=0/0ep Ichg_max=0.000 Vrgn_max=15.05 err=[] flt=0x0000
```

## 1 Agent findings

### 1.1 WQ-049 loop, share and drive-tick rates (steps 01-06, all Run logs; Sonnet agent)

| Criterion | Measured | Verdict |
|---|---|---|
| Mean drive tick 2000 us (WQ-050) | 1999.93-1999.99 us on the six clean Run logs; '#' drive 499.8-500.2 Hz | PASS |
| Mean drive tick, logs of 340 s | 2000.27 / 2000.30 / 2000.61 / 2000.47 us (RL0234 / 35 / 39 / 41), raised by loop stalls | PASS on the mean; ticks lost at stalls |
| Individual tick intervals "one or two loop passes" (1136 / 2272 us) | three or four passes: 60 % at ~1774 us, 40 % at ~2341 us, range 1698-2595 us | wording of WQ-049 / WQ-050 is stale; mean unaffected |
| Share-loop rate, logging off (step 04, '#') | 847.6-848.8 Hz in Run, 0 Hz in Idle | INFO |
| Share-loop rate, logging on (step 03, '#') | 844.8-846.2 Hz in Run, 0 Hz in Idle | INFO |

- **The loop runs at about 565-600 us (1690-1750 Hz), not 1136 us.** The Run log and the share loop are both gated by
  `rateLimitDue(..., POWER_BAL_PERIOD_US = 1000)`, which fires on the first pass after 1000 us, that is every second
  pass. The records are therefore 2 loop passes apart in 100 % of intervals (`loop_seq` steps by 2), and the share loop
  runs at exactly half the loop rate (step 03: 4364 share of 8728 loops). The 1136 us / ~880 Hz figure of the fw v37
  noise review is the record spacing, not the loop period. Consequence: the share loop runs 15 % below its 1 kHz
  design rate.
- **SD logging costs 1-2 us per pass** (-0.2 to -0.3 % on loop and share rates; drive rate unchanged).
- **Loop pass lengthens by ~17 us while a motor current is commanded** (1745 Hz at standstill -> 1690 Hz loaded,
  within the same Run). Code path not traced.
- **Run-log stalls past the preallocation (orchestrator-verified on RL0234).** In the four 340 s logs single loop
  passes of 9-43 ms recur from 228.5 s on, then every ~28.6-28.9 s, each followed 0.23 s later by a 4-7 ms pass
  (RL0234: 228.48 s 4.4 ms, 257.13 s 21.4 ms, 285.99 s 12.0 ms, 314.86 s 9.1 ms, 343.38 s 15.8 ms; RL0239 to 42.1 ms).
  The onset equals `LOG_PREALLOC_BYTES` (32 MiB, `.ino:6517`) / (172 B x ~854 records/s) = 228.3 s, so the stalls are
  the SdFat file extension once a Run log outgrows its preallocation (the `.ino:6517` comment assumes one record per
  1136 us, ~3.7 min). Each stall blocks `detectFaults()` and the drive grid re-anchors (about 22 ticks lost in RL0234).
  Logs shorter than 228 s show none. Status: mechanism consistent in onset and period; the 4 MiB extension step is
  inferred, not traced in SdFat.

### 1.2 WQ-064 ripple A/B (steps 05 ripple-ff RL0232, 06 ripple-fb RL0233; Opus agent)

**Board finding (orchestrator-verified): the look-ahead latch survives Idle, so the A/B is invalid and every 22-byte step
after step 03 ran FFL-18 on the hold rule.** `ff_bits` census: RL0230 22 (no frame yet); RL0231 22 -> 30 -> 31 (the
latch sets on the first 33-byte step); RL0232-RL0241 31 on every record, including the 22-byte steps 06, 09, 11, 12, 13.
`clearPiLookAheadLink()` runs only from `checkPiWatchdog()`, which returns early outside States 2/3
(`teensy_controller.ino` ~L8785), or from `hilWarmReset()` (HIL only). WQ-073 Look-Ahead Fallback Unlatch (D-146)
is still queued. Consequence: step 06 is not a fw v38-law baseline; steps 09-13 must be read as hold-rule runs.

| Criterion | Measured 05 (33-byte) / 06 (22-byte) | Verdict |
|---|---|---|
| 05 runs FFL-18 through Run | `ff_bits` 31 on 51833/51833 Run records | PASS |
| 06 runs the fw v38 law | `ff_bits` 31 on all 57562 records | FAIL (test setup: latch carried over) |
| D-623 phase error <= 0.5 frame | 05 max 0.416 frame (23.230 s, a 9 ms late laptop send), p99 0.030; 06 max 0.210 | PASS |
| Ticks at `DRIVE_FF_X_HOLD` | 0 of 30500 (max x_read 1.317); 06 0 | PASS |
| Ripple / ramp criteria vs the FF-off build (FF 6.6) | FTP-75 criteria; no fw 1039 run exists | NOT TESTABLE (needs fw39-ffoff) |
| Launch pulse from the zero cutoff | 0 -> 9.525 A in one tick, 11.92 A for ~40 ms (HIL 9.5247 A) | PASS |
| 0 -> 2 m/s step | 1.288 s / 0.91 % (one-rev average; raw 2.38 %); 06 identical (also FFL-18) | consistent with HIL FFL-18 (1.229 s / 1.62 %) |

- **The 1x ripple at the holds is set by the drive law alone:** |I_cmd 1x / v_act 1x| = 28.5 / 27.6 / 26.1 / 24.9 A per
  m/s at 1.0 / 1.5 / 2.2 / 2.7 m/s, within 0.9 % and 1.0 deg of the repository |C(f_rot)|; the feedforward adds nothing
  at a constant reference. I_cmd 1x 0.36-0.50 A; v_act 1x 12.8-17.9 mm/s (real flywheel ripple).
- **First bench measurement of the 22-byte hold-rule hazard (drive_ff_prototype 10.5):** on every 0.5-0.7 m/s^2 ramp
  of step 06, a_ref alternates 2.0 / 0 at 50 Hz, I_cmd hits +12 A on ~50 ticks per ramp and swings to -3 ... -7.1 A
  between them (27 episodes below -3 A), u_unsat reaches 22.25 A and drive_x0 ratchets 13.99 -> -12.05; the speed
  FALLS by up to 0.31 m/s while the setpoint rises (2.2 -> 2.7 ramp: 2.196 -> 1.881 m/s), lag up to 0.83 m/s,
  post-ramp overshoot 4.6-10.2 %. 05 on the same ramps: error mean -0.8 ... -4.0 mm/s, overshoot 1.4-3.3 %. The
  Hanus back-calculation charging feedforward-caused saturation to the feedback state is the inferred mechanism (not
  traced in code). No UV/OV latch; V_bus 15.717-15.971 V.
- Other: brief braking pulses (-3.2 / -4.7 A) at FFL-18 stop events (look-ahead sees the zero frame ~24 ms early,
  benign); single-sample v_act dips up to 0.066 m/s with no encoder counter set (origin unknown); share 0.500-0.502,
  FC channel is a ~9.9 V bench supply; encoder counters all 0.

### 1.3 WQ-064 D-623 phase criterion and dropped frames (steps 07 ftp75-ff RL0234, 08 ftp75-drop10 RL0235; Opus agent)

Both logs run FFL-18 throughout (`ff_bits` 31). The Teensy saw every 33-byte frame on 07 (17173 changes, all d = 1) and
1717 d = 2 frames on 08 (1365-1366 lost with the shaper active).

| Criterion (FF 6.6, D-623) | 07 | 08 | Verdict |
|---|---|---|---|
| every \|e\| <= 0.5 frame at a new frame | max 1.039 frame (log 257.16 s, orchestrator-verified); 34-35 frames > 0.5, all after loop stalls | max 1.019; 35 > 0.5, same cause | **FAIL as worded** |
| same, outside the 4 s after each stall | max 0.210 (orchestrator: 0.210 before 220 s) | max 0.237 | PASS (diagnostic) |
| ticks at `DRIVE_FF_X_HOLD` | 0 of 136487 (max x_read 1.269) | 8 for 1365 lost frames (model 14 for 1364) | PASS |
| \|e\| on the frame after a loss | - | 0.099 outside stalls (model 0.141) | PASS |
| launch pulse | 28.0 / 28.8 mA (model 27.0 / 25.4) | 28.4 / 28.2 mA | PASS |
| ramp error 165-167 s within 1 mm/s | -6.77 mm/s | -6.46 mm/s | FAIL (yardstick: v_act is the estimator, lag ~32 ms; model scores plant speed) |
| ripple between corners below the FF-off build | 0.01573 A | 0.01581 A | NOT TESTABLE (needs fw39-ffoff) |

- **The phase-criterion failure is caused by the logging instrument, not by the link or the phase clock.** The Run-log
  stalls of section 1.1 fall at file offsets 35.97, 39.97, 43.97, 47.97 MiB (and 36.00 MiB on 08): every 4 MiB past the
  32 MiB preallocation, identical in both runs. Each stall (7-21 ms) drops ~10 drive ticks, the phase error jumps to
  +1.04 frame and decays with tau ~0.67 s; x_read dips to -0.980 (clamp -1). Effect on the drive is small (largest
  I_cmd step near a stall 0.06-0.12 A). FF 6.6 step 17 ("on a step-15 failure stop the verification") needs Ricky's
  ruling on whether stall-induced excursions count; the clean close is a repeat with a preallocation that covers the
  whole Run log (or a Run log under 228 s).
- Arrival jitter at the Teensy (`ff_la_micros` vs laptop send): p1 -0.31 / p99 +0.41 ms; laptop/Teensy clocks -0.8 to
  -1.1 ppm. Phase error outside stalls: p1 -0.025 / p99 +0.028 frame, no drift.
- **Emulator sender does not catch up after a long gap:** the 84.34 ms send gap at frame 6895 (cycle 132.9 s, during
  the standstill) left a permanent +64.36 ms schedule offset for the rest of the cycle. Harmless here (shaper held at
  zero cutoff); during motion it would give e ~ -1 and ~2 frames at the hold (inferred).
- 08's 8 hold ticks each match a dropped frame followed by a 1.5-3 ms late packet (41.5-43.1 ms send gaps).
- Tracking RMS (v_act - v_sp): 0.01536 / 0.01602 m/s, ~4.3x the HIL ems-ftp75-smooth FFL-18 value 0.003595 m/s
  (estimator noise and once-per-rev spikes on hardware). Ripple floor 0.0157 A is ~7x the model's lost-frame value, so
  the predicted lost-frame increase is undetectable on this bench.

### 1.4 Shakedown, step response and look-ahead faults (steps 03 RL0231, 09 step-22 RL0236, 10 la-fallback RL0237; Opus agent)

All three ran FFL-18 (09 and the 22-byte window of 10 under the hold rule; section 1.2). Drive tick means 1999.96 /
1999.93 / 1999.99 us, no skipped tick, no faults.

| Criterion | Measured | Verdict |
|---|---|---|
| 03: FFL-18 engaged from Run entry (WQ-076 shakedown) | `ff_bits` 0x16 -> 0x1e at the first 33-byte packet (0.008 s) -> 0x1f at Run entry 3.0075 s, before the first drive tick | PASS |
| 03: D-623 | max \|e\| 0.165 frame over 999 frames; 0 hold ticks | PASS |
| 09: fw v38 fall-back law (plan purpose) | `ff_bits` 0x1f throughout | NOT TESTABLE (latch) |
| 09: FF 6.6 step 29, original hold-rule wording: reference lags, no pass below 1.2 m/s | `ff_v_ref` is an a_max ramp 2.0 -> 1.2 in 0.398 s, minimum 1.2000 | PASS |
| 10: no path change mid-motion; no current step at the fall-back edges | path bit never moves (latched); entry 0.030 A, resume 0.038 A | PASS |
| 10: D-623 outside the 22-byte window | max 0.427 frame (8 ms late frames); 0 hold ticks for 88 lost frames | PASS |
| 10: inside the 22-byte window | \|e\| up to 1.098; 154 hold ticks; setpoint constant, max \|dI\| 0.048 A | out of scope (a dropped 22-byte packet carries no frame index; HIL scoring ruling) |

- **Step 03: the motor did not turn for ~5 s with +12 A commanded (orchestrator-verified).** MOT_PWR closed at Run
  entry (`switch_state` 35 -> 39; every later step idles at 39, so this was the plan's first VESC power-up). I_cmd sat
  on the +12 A rail from ~3.3 s to 8.3 s with v_act 0, I_fc and I_batt ~0 and the encoder still, then the motor launched
  and overshot to 1.680 m/s (+12 %). Leading candidate: VESC boot latency after a cold MOT_PWR close (UNCONFIRMED).
  The firmware commands full current into a booting VESC, which then launches from the rail; `u_unsat` stayed bounded
  (13.29 A, no windup).
- **Step 09 (hold rule on 1 m/s^2 ramps):** `ff_a_ref` alternates 2.0 / ~0.09 at 50 Hz, I_cmd touches +12 A once per
  frame on the ramp up (99 touches, `u_unsat` 18.2 A) and swings +4.8 / -6.6 A on the ramp down; 50 Hz current lines
  4.9 / 5.7 A. Speed lags up to 0.53 m/s but does not fall (unlike the 0.5-0.7 m/s^2 ramps of step 06). The 2.0 -> 1.2
  step undershoots to 1.0166 m/s (0.183 m/s), -12 A rail for 93 ms, V_rgn max 18.34 V.
- **Step 10: one fault-driven current doublet, -5.13 A / +3.70 A, when the dropped frame 299 fell on the 6.0 s ramp
  corner** (one tick of `ff_a_ref` -0.595, ~1.2 mm/s of `ff_v_ref` times the law's gain). The HIL leg shows the same
  (4.806 A at 6.0032 s, `hil_report_20261201_000356`) outside its scored 3.5-6.0 s window, so it has never been judged.
- Step 10 resume: the board counted 180 frames in the window against the sender's 202, so the first 33-byte frame
  takes the d > 3 restart (0.038 A step); D-146 (WQ-073) would change nothing visible on this constant hold.
- Standstill launch: 9.525 A in one tick on every launch (03, 09, 10), the open D-138 question.

### 1.5 WQ-077 live EMS (steps 11 x2 RL0238/RL0239, 12 RL0240, 13 RL0241 + rosbags; Opus agent)

| Criterion (WQ-077 owner acceptance and link margins) | Measured | Verdict |
|---|---|---|
| attempt 1 (`..._205441`) ran its cycle | drive_cycle node died on its first post-delay tick; clean SAFE stop, 2->3->1, no fault | FAIL (tool defect) |
| simple / sweep / SDP: Run reached, profile run, clean 2->3->1, no fault, BLG and bag correlated | 342 / 117 / 342 s Run; fault 0; BLG `start_millis` = index `teensy_ms_log_open` +-1 ms; bags closed, 0 dropped | PASS x3 |
| send gap below the emulator SAFE (300 ms) | max 102.8 / 85.8 / 219.8 ms | PASS (SDP margin 80 ms) |
| Teensy arrival gap below the board watchdog (500 ms) | max 104.1 / 88.7 / 222.3 ms | PASS |
| intended drive law (fw v38 on 22-byte frames) | FFL-18 on every Run record (latch, section 1.2) | FAIL (latch) |

- **Tool defect (orchestrator-verified): `tools/pi_ros_nodes/drive_cycle_node_newbuild.py:146` and `:148` return
  2-tuples, `:225` unpacks three.** It fires when `elapsed` is exactly 0.0 on the first tick after the start delay.
  The 1.2.0 exe runs Python 3.12, whose Windows `time.monotonic()` steps in 15.625 ms (CPython changelog; not tested
  here), so a 50 ms timer hits 0.0 roughly 30 % of runs; on the Pi (Linux) almost never. The node files are SHA-pinned
  copies of the Pi source, so the fix belongs upstream; meanwhile give the shim a `perf_counter` monotonic, or build on
  Python 3.13+. Same clock gives 2.4-2.8 % dt = 0 skips in the bridge EKF.
- **The live FTP-75 runs carry the hold-rule signature at 20 Hz** (setpoint changes per 20 Hz `/ems_command`):
  simple 845 episodes at +12 A, 1219 below -3 A; SDP 828 / 1173; acceleration RMS(v_act - v_sp) 0.43 / 0.41 m/s vs
  0.017 m/s on RL0234 (33-byte FFL-18, same cycle); lag up to 0.75 m/s. Bus effect in acceleration: V_bus std 0.049 V
  (vs 0.020), V_bus min 15.63 V, I_batt q99 2.02 A, |share_act - share_sp| q95 0.28. Sweep (constant 1.0 m/s) is clean
  apart from its Run-entry step.
- **Simple and SDP were the same experiment:** at SoC 0.81-0.74 both EMS asked battery-only (simple share 0; SDP
  P_fc 0, its node clamps to 0.16), the emulator sent 0.16, delivered share_act median 0.181 (minority floor
  0.125 A / I_tot below ~1 A). FC fraction 0.191 / 0.192. SDP asked charge_goal 1.0 on 77 % of messages; the emulator
  zeroed it (no effect on this build: FC_CHARGE_ALLOWED 0, REGEN held LOW). FC is a ~10 V bench supply.
- **Sweep:** at 1.0 m/s I_tot ~0.30 A, so `clip_feasible` cut the 0.15-0.85 staircase to 0.388-0.602 sent and three
  delivered levels; per-stair median tracking error 0.000, max 0.044; 0 FC cuts. The clip flickers at 20 Hz on the
  noisy per-tick I_tot.
- **SDP whole-process stall at Run+50 s:** send gaps 86.5 then 219.8 ms, telemetry receive gap 307 ms, every bag topic
  silent 211.7 ms, while SDP solves took 0.3-3.1 ms (one 77 ms solve at Run+62 s coincides with a 94 ms send gap). Not
  SDP compute; cause undetermined (GC, OS, antivirus, NIC). The emulator logs no stall instrumentation.
- Bridge SoC EKF: simple 0.811 -> 0.778, sweep 0.779 -> 0.775, SDP 0.774 -> 0.742; EKF drop ~1.6x the coulomb drop
  (innovation -3.6 to -4.1 mV; R0 0.05 ohm placeholder). Bridge H2 0.0103 / 0.0045 / 0.0101 g.
- Startup "No EMS command -> SAFE" lines: by design (`tools/pi_emulator/live.py:104` start gaps), harmless in Idle.

### 1.6 Link, health and bookkeeping audit (all 14 run folders; Sonnet agent)

- **The emulator's 11-of-11 packet-rate FAIL is laptop send-side jitter, not a stream defect.** The sender is
  deadline-locked: 70-100 % of grid excursions last one frame, a late send is followed by an early one, the grid
  deviation is p50 0.000 / p99 0.08-0.17 ms, the mean stays 19.999-20.000 ms, and counter breaks are 0 apart from the
  designed drops.
- **FF 7.3.3 step 6 (+-0.2 ms) cannot be met even at the Teensy:** loop-pass quantisation (~0.59 ms) splits arrival
  spacings into 19.5 / 20.1 ms, so 78-81 % of arrivals fall within +-0.2 ms while 99.1-99.8 % fall within +-0.7 ms.
  Arrival minus send p99 0.35-0.43 ms. 13-20 arrival-only late/early pairs per step (send on grid, loop not stalled)
  point at the Windows UDP stack or NIC (a wire capture would separate them).
- **Real laptop stalls (gap > 30 ms with no counter break) only on 07 (1, 84 ms, during standstill), 11b (7, max
  103 ms), 12 (4, max 86 ms), 13 (20, max 220 ms; 45 slots / 0.9 s lost).** The sender re-anchors without catch-up
  (step 13 net drift 796 ms). The Teensy kept its 21 ms telemetry cadence throughout, so these are laptop process
  stalls. Step 13's 307 ms receive gap exceeds the 250 ms freeze age without a SAFE because the stalled loop was the
  emulator's own.
- **Proposed emulator verdict rule** (thresholds set from this plan; need Ricky's confirmation): keep counter /
  length / continuity; slots lost to stalls <= 0.1 %; send grid deviation p99 <= 0.5 ms, frames > 2 ms off-grid
  <= 0.5 %, no gap > 100 ms; plus the post-hoc Teensy D-623 check on 33-byte steps. Result on this plan: PASS 01-06,
  09, 11a; WARN 07, 11b, 12; FAIL 13.
- **Telemetry integrity:** the Teensy sends every 21 ms (47.6 Hz), not 20 ms; 0 pkt_counter breaks on every step;
  every telemetry row is 58 B with correct sync and XOR; every command row 22 / 33 B with correct XOR.
- **Faults:** telemetry `fault_flags` / `error_code` 0 on every row; BLG live `fault_flags` 0 on all 1.19 M records
  (no transient bits); `charger_status` and I_charge 0 throughout; `switch_state` only 35 / 38 / 39 (REGEN and
  FC_CHARGE never close).
- **Battery is near the end of its margin.** Rest voltage fell 8.112 -> 7.843 V over 36 min (~171 mAh bus-side).
  Step 13 ran below the 7.8 V UV arm for 113.5 s with no fault (leaky dwell) and reached 7.681 V (BLG) at 3 A,
  0.08 V above the emulator's 7.6 V stop; effective sag resistance 0.081-0.083 ohm (the bridge's R0 placeholder is
  0.050). Another live FTP-75 from 7.843 V would sag to ~7.61 V. **Recharge before further live FTP-75 steps.**
- **Bookkeeping:** all 11 Run logs are in their folders; usb.log close line = decoded records = trailer
  `records_written`, 0 dropped, close_reason disarm. Bench RL headers carry no run tag (bytes 28-31 = 0; HIL HL only),
  so RL files are proven by `start_millis` vs `index.csv` (0-1 ms on all but step 02, +102 ms, the Idle-armed open).
  RL0238 (attempt 11a, 9189 records) stays on the card by design (`plan.collect()` copies the last attempt only).
