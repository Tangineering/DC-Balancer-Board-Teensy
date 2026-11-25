# H-20 fuel-cell purge-cycle characterization log

Started 2026-11-24. This document is the running record of measured H-20 purge-cycle behaviour on the scale car. Each
new data source receives an entry in section 6. The event table is `docs/fc_purge_events.csv`, which
`tools/rosbag_analysis/purge_events.py` generates (procedure in section 5).

## 1. Scope and evidence classes

### 1.1 Scope

This log records what the H-20 stack voltage V_fc and the surrounding rails do during the periodic stack events of the
Horizon H-20 controller: period, duration, depth, recovery and load dependence. It feeds the purge figures used by the
firmware (fw v30 UV_FC dwell, `docs/fw30_fc_purge_uv.md`), the battery-isolation study
(`docs/reviews/battery_isolation_2026-11-07/facts_prior.md` section 7) and the HIL plant. The design response to a purge
is outside the scope of this document.

Before this log, the project carried one purge statistic set: period 10.34 s, duration 100-140 ms, floor about 1 V
(`facts_prior.md` section 7). This log re-derives those figures with a stated detection rule and adds a second event
class (section 2).

### 1.2 Evidence classes

- **MEASURED:** read from a recorded log by `purge_events.py`, with the detection rule of section 3.
- **UNCONFIRMED:** an inference that no primary source states.
- **TODO(measure):** a quantity that no available log resolves.

## 2. Two event classes

Every H-20 record in the project shows two distinct V_fc events per 10.34 s period. Table 1 defines them.

Table 1. Event classes.

| Class | Signature | Recurrence | Phase |
|---|---|---|---|
| **D (deep dip)** | V_fc falls to about 1.8-2.1 V (bags) or about 0.1 V (scope logger) for about 100 ms, then recovers above its prior level | 10.34 s | Reference |
| **S (shallow sag)** | V_fc falls 0.65-0.76 V below its baseline for about 0.5 s, with no deep sample | 10.34 s | 5.16-5.28 s after the preceding D event |

The D event is the event that the project has called "the purge" since 2026-09-15. The S event is not recorded in any
earlier project document.

The physical cause of each class is UNCONFIRMED. Small PEM controllers of this type commonly run two periodic actions: an
anode purge-valve opening and a brief stack short circuit for performance recovery. One reading is that D is the short
circuit (a near-zero floor at open circuit, then a voltage rise above the prior level) and S is the purge-valve opening (a
small sag while the anode pressure falls). The H-20 brochure (`references/H20-Small-Stacks-Brochure.pdf`) gives the
purge-valve voltage but no schedule for either action. The controller manual is TODO(verify: Horizon controller manual).
Two observations bear on the question (section 4.3). The naming in this document stays "D" and "S" until the cause is
confirmed.

## 3. Detection rule

`purge_events.py` applies the rule below to every source. The rule measures the part of each event below a threshold,
not its full extent; durations from different rules are therefore not comparable.

1. Exact repeated rows are removed (bag telemetry repeats one row in 21, `bag-conventions.md` item 20).
2. The baseline is a 2 s rolling median of V_fc.
3. A D event is a run of samples with V_fc below 0.5 x baseline. Its duration is the sample count times the median
   sample interval; the bounds add or subtract one interval.
4. An S event is a run of at least 0.2 s with V_fc 0.3-2.5 V below the baseline, no D sample within 0.3 s, and
   |I_fc| below 0.03 A over the whole window. The idle condition is necessary because a load step of the same size
   is not distinguishable from an S event at 50 Hz. S events under load are therefore not counted.
5. A source is classified as H-20 when its baseline median is above 9.0 V and it holds at least two D events. Sessions
   on the bench supply sit flat at about 8.3-8.6 V (`bag-conventions.md` item 18).

## 4. Results

### 4.1 Source inventory

Table 2 lists every source in the repository that carries V_fc, and whether it holds purge-cycle content.

Table 2. Sources with V_fc.

| Source | Rate | H-20 | D events | S events (idle) | Note |
|---|---|---|---:|---:|---|
| 23 Pi bags, `logs/rosbags/` | 47.62 Hz | 18 of 23 | 226 (+11 in a stack collapse) | 111 | 09-07, 09-10, `simple` 10-20 and `sweep` 10-20 04:00 are the bench supply; 10-27 00:52 holds S events and no D event (section 4.3) |
| `logs/rosbags/fuel_cell_v_plots/mslg0002.mat` | 10 Hz | Yes | 28 | 28 | Siglent SDS1104X-E measurement logger, CH1 Mean, 304 s at open circuit (base 10.84 V); capture date and probe point not recorded |
| `logs/rosbags/fuel_cell_v_plots/mslg0001.mat` | 10 Hz | No | 0 | 0 | CH1 peak-peak 0.16 V: no stack on the probe |
| `logs/ML0226.BLG` (2026-11-04, fw v37) | 1 kHz | No | 0 | 0 | V_fc 10.91-11.14 V for 422 s with no event; source not identified |
| `logs/ML0227.BLG` (2026-11-04, fw v37) | 1 kHz | - | 2 | 0 | Both dips are the `J` charger incident (`docs/boost-bringup-debug.md`, 2026-11-04), not purge events |

No source with better than 21 ms resolution holds an H-20 purge event. The edge shapes, the true floor and the fall
time remain TODO(measure) (section 7).

### 4.2 Bag statistics (18 H-20 bags)

Table 3 gives the pooled statistics. The 11 D events of `rosbag_sdp_2026-10-28_22-18-10` after 92.5 s are excluded:
their baseline is about 5 V, because the stack had collapsed before the UV_FC latch of that run.

Table 3. Pooled purge-cycle statistics, 18 H-20 bags (MEASURED).

| Quantity | Value |
|---|---|
| D period | 10.341 s mean, 0.013 s standard deviation, 10.30-10.36 s range (207 intervals) |
| D duration below 0.5 x baseline | 100 ms median; 80 ms in 49, 100 ms in 150, 120 ms in 26 of 226 events (+/-20 ms per edge) |
| D minimum V_fc | 1.89 V median, 1.70-2.38 V (5th-95th percentile) |
| D baseline V_fc | 10.34 V median, 9.63-10.83 V (5th-95th percentile) |
| D recovery: peak V_fc 0.1-1.0 s after, minus baseline | +0.32 V median, +0.24 to +0.70 V (5th-95th percentile) |
| V_bus minimum within 0.2 s of a D event | 15.81 V median, 15.46 V 5th percentile |
| I_batt during a D event at I_fc,pre of at least 0.1 A | 0.52 A median, 0.92 A 95th percentile |
| S phase after the preceding D event | 5.26 s median, 5.16-5.28 s range (95 events) |
| S depth below baseline | 0.70 V median, 0.65-0.76 V (5th-95th percentile) |
| S duration | 0.48 s median, 0.40-0.50 s range |

The D period is fixed to within 0.13 % across 18 sessions from 2026-10-20 to 2026-11-05, including the fw v37 rev 2
bag. In every bag the bus held through D events with the battery path closed (switch states `0x27` and `0x26`); the
battery carried the load.

Load dependence is small at the 50 Hz resolution. Table 4 compares idle and loaded D events.

Table 4. D events by FC load before the event (MEASURED).

| Group | Events | Duration median | Minimum V_fc median | Recovery rise median |
|---|---:|---:|---:|---:|
| Idle (|I_fc| below 0.03 A in the 0.05-0.3 s before) | 97 | 100 ms | 1.87 V | +0.27 V |
| Loaded (I_fc,pre 0.10-0.70 A) | 122 | 100 ms | 2.07 V | +0.44 V |

The loaded minimum is 0.2 V higher than the idle minimum. At 47.62 Hz the minimum is one sample on a fast edge, so the
difference is within the sampling uncertainty; it is not interpreted here.

### 4.3 Observations on the cause of each class

1. **S without D.** `rosbag_sdp_2026-10-27_00-52-58` holds seven S events at 10.34 s intervals and no D event, at a
   10.83 V baseline with only `BT_SEQUENCE_ENABLE` HIGH. After the stack collapse in
   `rosbag_sdp_2026-10-28_22-18-10`, D events stop and S events continue. The two event classes are therefore
   generated independently. The condition under which D is suppressed is not identified (UNCONFIRMED: the controller
   state, the H2 supply, or the stack temperature).
2. **D floor differs between instruments.** The scope logger reads about 0.13 V at the D floor; the Teensy reads
   1.70-2.38 V. Three explanations are possible: the Teensy V_fc input filter, the 21 ms sample interval missing the
   floor, or a different probe point. None is confirmed. The fw v30 bench note of "about 1 V" lies between the two.
3. **Recovery rise after D.** V_fc returns 0.24-0.70 V above its prior level and decays over several seconds. This
   is consistent with the short-circuit reading of section 2 (UNCONFIRMED).

### 4.4 Comparison with the figures in use

The pooled period confirms 10.34 s. The D duration measured below 0.5 x baseline is 80-120 ms; the figure in use,
100-140 ms, describes the whole event and is not contradicted. The S event is an additional disturbance at the FC port:
a 0.7 V sag for 0.5 s once per period. Its effect under load is TODO(measure), because the rule of section 3 counts S
events only at idle.

## 5. Procedure: add a new source

1. Record the firmware version, the EMS, and the H-20 controller state with the run (`logs/rosbags/README.md`).
2. For a Pi bag, copy the bag folder into `logs/rosbags/`. For a bench log, decode it with `tools/benchlog_analysis` so
   that `logs/<RUN>/<RUN>.csv` exists.
3. Run the extractor from `tools/rosbag_analysis/` with the miniforge Python (it has `mcap-ros2-support` and SciPy):

       python purge_events.py ../../logs/rosbags/rosbag_* --mslg ../../logs/rosbags/fuel_cell_v_plots/mslg0002.mat ../../logs/rosbags/fuel_cell_v_plots/mslg0001.mat --blg-csv ../../logs/ML0226/ML0226.csv ../../logs/ML0227/ML0227.csv --csv ../../docs/fc_purge_events.csv

4. Add an entry to section 6 with the source, its summary line and any new observation.
5. When a statistic in Table 3 changes, update the table and state the event count it now rests on.

## 6. Entries

### 6.1 2026-11-24: initial pass

Sources: the 23 Pi bags, both scope-logger captures, ML0226 and ML0227. `docs/fc_purge_events.csv` holds 405 events:
347 from the bags, 56 from `mslg0002.mat` and the two ML0227 incident dips (column `source` identifies each). Findings:

- The S event class exists in every source that holds idle H-20 time (section 2).
- The D period is 10.341 +/- 0.013 s over 207 intervals.
- No 1 kHz H-20 purge record exists in the repository (Table 2).

## 7. Open measurements

1. **TODO(measure):** a 1 kHz or faster record of both event classes. A `K`-logged BLG with the H-20 on the FC port
   resolves the edges and the floor seen by the Teensy; a scope capture at the stack terminals (single-shot at about
   1 ms/div, triggered on V_fc falling through 5 V) resolves the true floor and the fall time. The fall time is the
   swept parameter T_fall of `facts_purge_collapse.md` section 2.3.
2. **TODO(measure):** the S event under load (I_fc 0.2-1.2 A), to establish whether the sag deepens with current.
3. **TODO(measure):** D-event dependence on load and stack temperature at a resolution that separates 0.2 V.
4. **TODO(verify: Horizon controller manual):** the controller's purge and short-circuit schedule, which settles the
   cause of each class.
5. **TODO(verify: operator):** the capture date, probe point and test conditions of `mslg0002.mat`.
