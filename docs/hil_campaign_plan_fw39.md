# HIL campaign plan for fw v39 (2026-11-30)

Status: accepted plan. Goals ruled by D-141 HIL Campaign Goals Fw39; FC charging deferred to fw v40 by D-143 FC
Charging In Fw40; the telemetry fault rule is D-142 Latched Fault Telemetry. Work items: WQ-059 Latched Fault
Telemetry, WQ-060 HIL Look-Ahead Frame Send, WQ-061 Fw39 HIL Suite Readiness, WQ-062 Fw39 HIL Campaign (with WQ-003
Feedforward HIL Legs as block B). Thesis inputs: chapters-R 09R/10R read at thesis `cce9a295`; the modeling and writing
replies are in sections 4.5 and 4.6.

## 1. Goals (Ricky, chat 2026-11-30)

1. Show that the firmware works with a couple of simple EMS strategies. The EMS strategies are not
   evaluated: no frontier, no hydrogen ranking, no alpha or lambda studies.
2. General firmware validation, so that operation on the real bench will be stable.
3. HIL results for whatever the thesis modeling and writing projects use.

These goals are D-141 HIL Campaign Goals Fw39, which supersedes the D-115 HIL Campaign Hold Rule's hold. The fw v39
campaign is partial: every leg except those that need FC charging, which run on fw v40 with the BQ25798 charger
(D-143 FC Charging In Fw40). The parked HIL/EMS ideas I-16 to I-28 stay parked unless a leg below needs one.

## 2. Device under test and build

- fw v39 = fw v38 revisions (WQ-051, WQ-055, WQ-052, WQ-007, WQ-050) + WQ-008 Drive Feedforward
  Firmware (FFL-18 on by default) + WQ-005 BLG Version 10. The thesis compares fw v39 HIL values to
  the fw v37 HIL values already printed (09R `tab:hil-fw37-ripple`, 10R `tab:...` drive tracking).
- A HIL build is its own commit naming the mode: `HIL_SIM 1`, `USE_ETHERNET 1`, `BENCH_TEST 0`.
  fw v39 keeps `FC_CHARGE_ALLOWED` 0 in every build; FC charging is enabled in fw v40 (D-143 FC Charging In
  Fw40), so the FC-charging legs are not in this campaign.
- Plant: `tools/hil_plant_sim.py` at `M_EFF` 3.54873559723 kg (the thesis text already states
  3.549 kg), hi-fi engine where a leg needs it.

## 3. Prerequisite work (firmware repo)

| # | Work | Why | Status |
|---|---|---|---|
| P1 | WQ-056 EMS Tooling Mass Resolve | Without it the EMS tables and hydrogen bands are on the 3.5 kg era while the plant is not; the EMS legs would score against stale bands | Archived 2026-11-30 (merged in `9477d39`) |
| P1b | WQ-059 Latched Fault Telemetry | D-142: the Pi sees only latched faults, so a purge dip no longer stops a run under S-11; the HIL observation frame keeps the transient bits | Archived 2026-11-30 (WQ-059, merged in `7c628e2`) |
| P2 | WQ-008 Drive Feedforward Firmware | fw v39 itself | Ready |
| P3 | WQ-005 BLG Version 10 | Feedforward / phase-clock fields for the D-623 criterion; thesis FW-0 | Archived 2026-11-30 (WQ-005, merged in `4e38947`) |
| P4 | WQ-060 HIL Look-Ahead Frame Send (was FW-6; thesis WQ-144) | Without the 33-byte frame every 20 ms, a HIL run never exercises the look-ahead feedforward | Archived 2026-11-30 (WQ-060, merged in `0331fc0`) |
| P5 | WQ-023 HIL Tooling Housekeeping | `TARGET_FW_VERSION` still 28; one failing `dp_results_db` test | Archived 2026-11-30 (WQ-023, round-20261130-2) |
| P6 | Suite expectations for fw v39 | Re-pin the drive legs' expected values (ripple predictions from the fw v39 header via `tools/drive_ripple.py`, step settling and overshoot bands), and a feedforward on/off switch per leg | Done by WQ-061 Fw39 HIL Suite Readiness: `-ff` twins, scored step bands (section 7, `docs/HIL_SCENARIOS.md` section 12) |
| P7 | Scored phase-error and packet-rate checks | D-623 (phase error within +/- 0.5 frame at every new frame) and FF section 7.3.3 (packet rate) as suite checks | WQ-061: the host packet rate is scored; the phase error and the board-side receive rate are PENDING on WQ-005 BLG Version 10 (the HIL observation frame does not carry them) |

## 4. Campaign legs

Run order is the table order; each block is one `run_hil_suite.py` invocation. Times are the current
scenario lengths.

### 4.1 Block A: firmware validation (goal 2)

Existing legs, unchanged scoring, now on fw v39. Pass = no unexplained FAIL; every FAIL classified
(board defect, sim artefact, stale expectation).

| Leg | What it validates |
|---|---|
| `bringup` (hi-fi) | State-0 sequencing and bus bring-up |
| `scp-inrush` (hi-fi) | V-MOT pre-charge and hot-plug guard |
| `steady`, `step-load`, `sag` | Share loop and bus regulation under load steps |
| `comm-loss`, `pi-silence` | Pi watchdog, SAFE behaviour (now also with 33-byte frames) |
| `handoff-sag` (hi-fi), `share-staircase` | fw v28 source selector, handoffs, the share-staircase cut |
| `fw26-clamp-cruise`, `fw26-clamp-sweep` | Current-ceiling governor |
| `charge-fault`, `charge-cruise`, `charge-regen`, `regen-harvest-true` | Charge-path sequencing guards: the legs that need FC charging move to the fw v40 set (D-143); WQ-061 classifies each leg |
| `soc-depletion` | Battery floor and UV latch |
| new: `exact-tick` | WQ-050 mean drive-tick period 2000 us on the HIL build from the WQ-055 fields (thesis FW-0 asks for hardware AND HIL, D-613) |
| new: `lookahead-fallback` | 33-byte stream, then a switch to 22-byte packets, dropped and late frames: the D-533/D-621 frame rules and the fallback hold, no motor-current step |

### 4.2 Block B: drive control and feedforward (goal 3, thesis chapters 6, 9, 10)

Each leg runs twice: feedforward OFF (the fw v39 law alone, comparable to fw v37) and ON (FFL-18 with
look-ahead), except where noted.

| Leg | Thesis use |
|---|---|
| `drive-ripple-meas`, `drive-ripple-force` | 09R `tab:hil-fw37-ripple` gets fw v39 columns; 06R todo "excess of the fw v39 amplitude over the HIL prediction"; 10R drive table "HIL" column (1.0 and 2.7 m/s ripple) |
| 0 to 2 m/s step (inside `drive-ripple-*`) | 10R drive table: step settling 2 % and overshoot for fw v39 |
| `ems-drive-cycle` (58 s two-level cycle) | 10R RMS speed error (0.0106 m/s on fw v37 today) |
| FTP-75 drive cycle, smoothed 50 Hz file (FF section 7.3.1, thesis D-518) | 10R "Drive Cycle Experiment Data" and the bench FTP-75 comparison; legs `ems-ftp75-smooth` (FF off) and `ems-ftp75-smooth-ff` (FF on), WQ-067, opt-in `--with-ftp75`, `docs/HIL_SCENARIOS.md` section 12.9 |
| Phase-clock check (ON only) | D-623 phase error per frame; the thesis bench criterion rehearsed on HIL |

### 4.3 Block C: simple EMS strategies (goal 1)

Two to three strategies on one cycle each, scored only on "the firmware followed the commands safely":
commanded vs delivered share, selector and handoff events, no faults, SoC inside its band. No hydrogen
bands, no frontier.

| Leg | Strategy |
|---|---|
| `ems-drive-cycle` (shared with 4.2) | `hold-5050`, fixed split |
| `ems-sdp` | `sdp-v6`, one optimal policy, as an example of a table-driven strategy |

The `soc-band` legs (`ems-soc-band`, `ems-ftp75c-socband`) charge from the fuel cell and move to fw v40 (section 7).

### 4.4 Block D: thesis replays (goal 3)

| Run | Thesis use |
|---|---|
| `modeling/docs/HIL_POWER_SHARE_PROCEDURE.md`, the four profiles | 09R `tab:hil-power-share`; retargeted to fw v39 and 3.549 kg by thesis modeling WQ-189 (thesis `main` `647526cc`); runs with `--lookahead off` |
| Campaign I/II suite counts, undervoltage timing, MPC prediction errors | 09R `sec:hil-scenarios` / `sec:hil-ems` are "pending the owner's HIL reruns at 3.549 kg"; with the EMS not evaluated, decide with the writing session whether these paragraphs stay (re-run `ems-mpc` once) or are cut |

### 4.5 Thesis writing requirements (reply from the writing orchestration session, 2026-11-30)

Printed by thesis TW-112 Shipped Firmware HIL Runs and TW-144 HIL Rerun Print-in. Need a fw v39 HIL
run (simulation will not do):

| # | Thesis item | Leg / signals | fw v37/v28 value to replace |
|---|---|---|---|
| W1 | 09R `tab:hil-fw37-ripple` | `drive-ripple-meas` (0.020 m/s) and `-force` (1.0 N); holds 1.0/1.5/2.2/2.7 m/s, 10 s each, fit on last 6 s; 1 ms speed and i_cmd; FF on with the 33-byte packet | within 0.22 % of prediction |
| W2 | 09R step | 0 to 2.0 m/s: 2 % settling, overshoot | 1.82 s, 8.59/9.18 % |
| W3 | 09R 58 s cycle | `ems-drive-cycle` (share 0.5): RMS speed error, the 0 to 1.2 m/s step overshoot, sequencing/latch/teardown as the suite run | 0.0106 m/s |
| W4 | 10R `tab:ems-bench-drive` HIL column | W1-W3 with FF on; STIMULI MUST STAY IDENTICAL to the bench (step, four 10 s holds, 58 s cycle) | |
| W5 | 09R `tab:hil-power-share`, 07R, HR | four power-share profiles at share 0.75 vs the governed model; alpha, I_FC, I_BT, V_bus, battery minimum, latches; battery 0.030 Ohm | share within 0.0011, currents within 1 mA, no latch, V_batt min 7.664 V |
| W6 | 09R/10R MPC governor-model error | `ems-mpc` on the 61 s cycle: share, governed reference, MPC prediction | closed-loop median 1e-5, open-loop max 0.219 |
| W7 | 09R full-plan suite, JR `tab:hil-groups` / `tab:hil-replay-groups` | full plan, 48 scenarios + 27 replays; plus three readings: drained-pack UV_BATT, FC cut count on `ems-ftp75-sdp` (expect 0), an injected purge-dip UV_FC reading | 74/75 executed, no board defect |
| W8 | 09R `fig:hil-uvtrace` | the 12 s UV_BUS dwell run (8-tick dip does not latch; latch at 19.61 ms); 1 ms frames, windows 4.990-5.030 s and 7.990-8.040 s | campaign II |
| W9 | 09R run verdict | the fw v39 run verdict, as the nine-scenario fw v37 verdict | |
| W10 | 09R host tick rate; FR Ch 11 | host tick never more than 0.04 % below 1 kHz; realized main-loop period of fw v39 (fw v38 median 1.160-1.163 ms) | |
| W11 | JR `fig:hil-campaigns`, FR `tab:fw-tests` | add the v39 campaign and the host-test counts | |

Optional: the late ceiling-clamp case (07R; OC_FC at 1.489 A) and the vacuity census (JR, 138 checks).
Simulation suffices: the fw v39 HIL-prediction column (modeling). No rerun: campaign G/H defects.
The thesis will use, if added: a share-step leg (share 0.5 to 0.7 at 5 s into a 10 s hold at 2.7 m/s)
and an injected purge-dip leg. For goal 1 the thesis shows only W5 and W3 (no EMS evaluation).

Consequences for this plan: Block B legs W1-W3 must keep the fw v37 stimuli unchanged (no re-tuning
of the ripple scenarios); W6 and W7 bring `ems-mpc` and the full plan back (W7 needs `--with-ftp75`);
add the share-step and purge-dip legs to Block A (new scenarios, small tooling items).

W7 gets no fw v39 replay counts (D-144 Replay Suite Deprecated): the fw v39 plan runs no replay
entry, so JR `tab:hil-replay-groups` keeps its earlier counts or is cut by the writing session. The
"27 replays" of W7 do not apply to fw v39.

### 4.6 Thesis modeling requirements (reply from the modeling orchestration session, 2026-11-30)

- **FW-6 / thesis WQ-144 HIL PiCommander Frame Send has no procedure or code yet** (queued, P2, M).
  Planned content: a `lookahead` switch (default off), one 33-byte packet per 20 ms frame per D-532
  (N = 2, own frame index mod 65536, setpoints j+1 / j+2, XOR 1-31), hold-present when no future value
  is known, end-of-profile and pi-silence behaviour, a host byte check against FF Table 2. Today
  `PiCommander` sends only the 22-byte packet at 50 Hz (`hil_plant_sim.py` `pack_pi_command`,
  `PI_CMD_HZ`). Every feedforward-ON leg waits on it. Since WQ-053 Look-Ahead Signal Table already
  fixes the layout, the bench repo can implement it now (prerequisite P4) and the modeling session
  checks it against the procedure.
- M1 = writing W1-W4 (drive ripple, step, cycle). Output: a 1 kHz CSV of i_cmd, speed and setpoint plus
  the BLG v10 loop period. Band: the half_sample HIL prediction of `bench_study.md` Table 2 at 20 mm/s;
  the fw v39 prediction rows come with modeling WQ-155 Fw39 Model Law Switch. State which runs are FF
  on/off and 22/33-byte (fw v37 ran 22-byte, no FF): run BOTH.
- M2 = writing W6-W8 (full plan; 0 FC cuts on the FTP-75 SDP leg; UV dwell 20 ms design, 19.61 ms
  measured).
- M3 = writing W5 (power-share replay, modeling WQ-064 / WQ-084, D-292). Plateaus Low 0.300, Typical
  0.943, Intermediate 2.000, Max 3.950 A; 15.5 s runs (SAFE 0.5 s; HYBRID 3.5 s at 0.50; share 0.25 at
  8.0 s, 0.75 at 9.5 s, 0.50 at 11.0 s; SAFE 12.5 s); `--electrical hifi --droop measured --asymmetry
  off`; battery Rs 0.030 Ohm (D-335); 15 s between runs. Output CSV + `.meta.json` + `.firmware.json`
  into the thesis `modeling/data/hil-logs/power-share/` (columns t, V_bus, I_fc, I_batt, state, switch,
  fault_flags, cmd_share_sp, fc_ceil, bt_ceil, optional error_code). Latched runs compared per D-297.
  Ready since thesis modeling WQ-189 Power-Share HIL Fw39 Retarget (thesis `main` `647526cc`): the profiles
  `modeling/data/hil-profiles/power-share-{low,typical,intermediate,max}.json` (format 2) run through
  `run_power_share_hil.py` on fw v39 at `M_EFF` 3.54873559723 kg with `--lookahead off` (22-byte packets,
  FFL-18 never latches); the launcher refuses another `--fw-version` or an `M_EFF` more than 1e-9 kg off;
  never the FF-off build 1039; bands in `HIL_POWER_SHARE_PROCEDURE.md` section 7.
- Validation only (bench, not HIL, until WQ-144): the FF section 6.6 steps 10-32 runs (FF on vs
  `USE_DRIVE_FEEDFORWARD 0`, `drop_every` 10, a 22-byte 2.0 to 1.2 m/s step) on BLG v10 at 500 Hz
  with `driveFf_vRef`, `driveFf_aRef`, `driveFf_vErrRef`, `driveFfLa_frame`, `driveFfLa_micros`,
  `driveFf_x`, `driveFf_phErr`. Bands: phase error within +/- 0.5 frame and x never at the hold;
  ticks at the hold fewer than lost frames; ramp error within 1 mm/s; Table 11 phase error
  0.045/0.107/0.348 frame at 0/0.5/2 ms jitter. These HIL versions belong in Block B once P4 lands.
  **This confirms the WQ-005 BLG v10 field list must include `driveFf_x` and `driveFf_phErr`.**
- Owner machine: modeling WQ-174 Pi Jitter Measurement (tcpdump of the Pi's 50 Hz UDP; 20 +/- 0.2 ms)
  and FW-0 loop period on hardware (HIL runs unpaced, so the 04R value comes from hardware).

## 5. Outputs

- One `HIL Results/hil_report_<ts>/` per block, with `HIL_FINDINGS.md` / `HIL_SUMMARY.md` via the
  `hil-agent-analysis` skill (two live agents at most).
- A committed hand-off document for the thesis (the campaign ledgers are gitignored): every number the
  thesis cites, with leg, window and source file, in the form of `docs/HANDOFF_H2_MAP_20260909.md`.
- A CLAUDE.md addendum for the campaign (the only committed record of what it found).

## 6. Open points

1. Done: the modeling and writing replies are in sections 4.5 and 4.6. Reply to both with the report
   paths after the campaign (writing: TW-112, TW-144).
2. Recorded: D-141 HIL Campaign Goals Fw39 (Ricky confirmed 2026-11-30), superseding D-115's hold, with the
   partial fw v39 campaign.
3. Recorded: D-143 FC Charging In Fw40. Ricky: "Enable fuel cell charging for fw v40". fw v39 keeps
   `FC_CHARGE_ALLOWED` 0; WQ-043 BQ25798 Charger Firmware enables it; the FC-charging legs wait (parking lot:
   Fw40 FC Charging HIL Legs).
4. Settled by the writing reply: the 09R MPC/SDP paragraphs stay; `ems-mpc` and the full plan re-run
   as firmware evidence, not as an EMS evaluation.
5. Cross-repo dependency: the power-share replay (M3) is retargeted to fw v39 (modeling WQ-189,
   `647526cc`); the fw v39 ripple prediction rows wait on modeling WQ-155.
6. Budget: blocks A to C are about 30 to 40 min of suite time; the FTP-75 legs add about 6 min each.

## 7. Leg classification (WQ-061 Fw39 HIL Suite Readiness)

Each registered scenario carries exactly one class in `FW39_LEG_CLASS` (`tools/run_hil_suite.py`; an import-time assert covers the registry). A leg is fw v40 when a scored check of its `FAULT_EXPECTATIONS` entry requires the FC charge path: an FC_CHARGE switch minimum, a charge-edge census with a non-zero floor, an `I_charge` floor outside a braking window, or a latch that only an FC-charge window produces. fw v39 keeps `FC_CHARGE_ALLOWED` 0, so `chargingControl()` never opens FC_CHARGE (D-143 FC Charging In Fw40). A check that admits zero FC-charge edges (the MPC censuses, `charge_path_never_opens`) does not move a leg. The regen legs stay in the fw v39 set: under `HIL_SIM` the build sets `AG105_VBATN_ISOLATED` 1, and the regen branch opens REGEN with `charge_goal` > 0 and a braking command. A dropped leg serves no D-141 goal.

`tools/run_hil_suite.py --plan fw39` runs the fw v39 set: 59 registered scenarios, 36 legs execute, about 36 min with the 5 s settle pauses. `--with-ftp75` adds six FTP-75 legs (the four W7 legs `ems-ftp75-5050`, `-mpc`, `-sdp`, `-dp`, and the two smoothed 50 Hz legs `ems-ftp75-smooth` and `ems-ftp75-smooth-ff` of WQ-067 Fw39 FTP-75 Drive Leg; `ems-ftp75-socband` is fw v40), `--with-ftp75c` four compressed-cycle legs. The fw v40 and dropped legs appear as SKIP records with the reason below.

| Leg | Class | Reason |
|---|---|---|
| `steady` | fw v39 | quiescent baseline |
| `step-load` | fw v39 | share-loop load rejection |
| `sag` | fw v39 | bus UV path |
| `v-bus-sense-offset` | fw v39 | UV_BUS dwell from both sides (thesis W8) |
| `comm-loss` | fw v39 | link loss and warm recovery |
| `drive` | dropped | operator-only; unattended drive coverage is ems-drive-cycle |
| `charge-cruise` | fw v40 | FC_CHARGE opens on intent; the required OC_FC latch is an FC-charge-window latch |
| `charge-regen` | fw v39 | regen path only: charge_goal inside braking windows, REGEN opens on a braking command |
| `regen-harvest-true` | fw v39 | regen path only (REGEN + MOT_PWR) |
| `charge-fault` | fw v40 | `charging_established` needs I_charge >= 0.5 A from the FC path before the fault |
| `soc-depletion` | fw v39 | battery floor and UV_BATT latch (thesis W7) |
| `ems-drive-cycle` | fw v39 | 58 s cycle, FF off (thesis W3) |
| `ems-soc-band` | fw v40 | `charge_window` needs I_charge >= 0.5 A in 44-54 s from the FC path |
| `handoff-sag` | fw v39 | selector handoff under a load step |
| `bringup` | fw v39 | staged bring-up |
| `scp-inrush` | fw v39 | MOT_PWR pre-charge and SCP |
| `ems-dp-replay` | fw v39 | table play-back; no FC-charge requirement |
| `ems-sdp` | fw v39 | sdp-v6; `charge_path_never_opens` already expects no FC charge |
| `ems-sdp-alpha-greedy` | dropped | alpha sweep; D-141 excludes alpha studies |
| `ems-sdp-alpha-cal` | dropped | alpha sweep; D-141 excludes alpha studies |
| `ems-sdp-alpha-charge` | dropped | alpha sweep; D-141 excludes alpha studies (and needs FC charge edges) |
| `ems-y-b30-v1` | fw v39 | combined drive + share table |
| `ems-y-b30-v3` | fw v39 | combined drive + share table |
| `ems-y-b00-v1` | fw v39 | combined drive + share table |
| `ems-y-b00-v3` | fw v39 | combined drive + share table |
| `ems-ftp75-5050` | fw v39 | FTP-75, opt-in --with-ftp75 |
| `ems-ftp75-socband` | fw v40 | `socband_ftp_charge_opened` needs FC_CHARGE >= 200 ticks |
| `ems-ftp75-mpc` | fw v39 | charge-edge census admits 0; opt-in --with-ftp75 |
| `ems-ftp75-sdp` | fw v39 | FTP-75 SDP, the FC cut count of thesis W7; opt-in --with-ftp75 |
| `ems-ftp75-dp` | fw v39 | FTP-75 table play-back; opt-in --with-ftp75 |
| `ems-ftp75c-5050` | fw v39 | regen duty on the compensated plant; opt-in --with-ftp75c |
| `ems-ftp75c-socband` | fw v40 | `ftp75c_socband_charged_at_all` needs FC_CHARGE >= 200 ticks |
| `ems-ftp75c-sdp` | fw v39 | regen duty; opt-in --with-ftp75c |
| `ems-ftp75c-dp` | fw v39 | regen duty and regen charge; opt-in --with-ftp75c |
| `ems-ftp75c-mpc` | fw v39 | regen duty and regen charge, census admits 0; opt-in --with-ftp75c |
| `ems-sdp-cross` | fw v40 | `sdpx_charge_cycled` needs FC_CHARGE >= 23000 ticks |
| `ems-sdp-braking` | fw v40 | `sdpb_charge_in_low_windows` needs FC_CHARGE >= 45000 ticks |
| `ems-mpc` | fw v39 | thesis W6; the charge-edge census admits 0 |
| `ems-mpc-det` | fw v39 | charge-edge census admits 0 |
| `ems-mpc-single` | fw v39 | charge-edge census admits 0 |
| `ems-mpc-cross` | fw v39 | charge-edge census admits 0 |
| `mppt-tracking` | dropped | the Ag105 reg-0x02 MPPT threshold needs a powered charger (FC path, fw v40), and fw v40 replaces the Ag105 with the BQ25798 (D-116) |
| `charge-to-full` | fw v40 | standstill FC-path charge to Fully Charged |
| `fw26-clamp-cruise` | fw v39 | current-ceiling governor |
| `fw26-clamp-sweep` | fw v39 | current-ceiling governor |
| `fw26-clamp-joint` | fw v39 | current-ceiling governor, joint transient |
| `pi-silence` | fw v39 | Pi watchdog |
| `share-staircase` | fw v39 | governor rails and the share cut |
| `drive-ripple-meas` | fw v39 | ripple and step, FF off (thesis W1, W2) |
| `drive-ripple-force` | fw v39 | ripple and step, FF off (thesis W1, W2) |
| `drive-ripple-meas-ff` | fw v39 | ripple and step, FF on (thesis W4) |
| `drive-ripple-force-ff` | fw v39 | ripple and step, FF on (thesis W4) |
| `ems-drive-cycle-ff` | fw v39 | 58 s cycle, FF on (thesis W4) |
| `exact-tick` | fw v39 | WQ-050 mean drive tick (new, WQ-061) |
| `lookahead-fallback` | fw v39 | frame rules and fallback hold (new, WQ-061) |
| `share-step` | fw v39 | share 0.5 -> 0.7 in a 2.7 m/s hold (new, WQ-061) |
| `purge-dip` | fw v39 | UV_FC dwell without a latch (new, WQ-061) |

The fw v40 set is therefore `charge-cruise`, `charge-fault`, `charge-to-full`, `ems-soc-band`, `ems-ftp75-socband`, `ems-ftp75c-socband`, `ems-sdp-cross` and `ems-sdp-braking` (parking lot: Fw40 FC Charging HIL Legs). Several of them exercise the Ag105 (GENSTAT decode, Fully-Charged branch); on fw v40 their expectations must be re-derived for the BQ25798. Block C keeps `ems-drive-cycle` (`hold-5050`) and `ems-sdp` (`sdp-v6`); `ems-soc-band` and its FTP-75 variants move to fw v40, because the soc-band rule charges from the fuel cell.

The legs, the fw v39 expectations (ripple predictions, step bands, the drive-tick, look-ahead-rate and no-step checks, and the pending checks) and the look-ahead cadence and SAFE rule are documented in `docs/HIL_SCENARIOS.md` section 12 and `docs/HIL_USER_MANUAL.md` sections 5 and 8.

## 8. WQ-083 Lookahead Fallback Ramp Leg

The fw v39 plan has one more Block A leg, `lookahead-fallback-ramp` (fw v39, "WQ-073 latch clear and a_ref hold on a ramp"). It puts a 22-byte window (5.0 to 9.0 s) on a 0 to 2.0 m/s ramp and scores the WQ-073 clear (`ff_bits` bit3 clear within 3 frames plus one frame of host phase, then clear to the window end), FFL-18 kept in use (bit0) to the zero cutoff, and no motor-current step above 0.25 A after the clear (PROVISIONAL). The leg needs a board with WQ-073 (main at or after 8ba4666) and the WQ-068 frame. A run against a pre-WQ-073 image (fw v39 at c24e4ca) is expected to fail `la_fallback_latch_clears`, `la_fallback_latch_stays_clear` and `la_fallback_ramp_no_step` with the FINDING A swing, and the offline `aref-hold` score. `la_fallback_ffl18_kept` passes on a pre-WQ-073 board too, so it does not separate the two images. Details: `docs/HIL_SCENARIOS.md` section 12.12.
