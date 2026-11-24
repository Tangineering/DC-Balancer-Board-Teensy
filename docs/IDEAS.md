# Ideas

Things worth exploring later that nobody has committed to yet. Nothing here
is planned or built. Adding a row is cheap and needs no approval; building
one does — an idea becomes work only through an owner decision in
`docs/DECISIONS.md`, and then a `docs/WORK_QUEUE.md` item.

## Which file?

| It is… | Put it in |
|---|---|
| A possible feature, an improvement, or an experiment to try someday | `docs/IDEAS.md` (here) |
| A question that blocks or shapes current work, or needs the owner to answer | `docs/OPEN_QUESTIONS.md` |
| Something decided, or a choice that has been implemented | `docs/DECISIONS.md` |
| Work that is agreed and ready for an agent | `docs/WORK_QUEUE.md` (via the `work-queue-add` skill) |

## Workflow

1. **Add** a row with the next `I-` number from `python scripts/wq.py next`
   (numbers are assigned across every branch; never reuse one) and a 1–5
   word noun phrase in the Name column (`Fuel Cell Voltage`); sessions refer
   to the idea as "I-07 Fuel Cell Voltage", ID and name together. Source uses
   the owner's name or `Claude`. Status starts as `parked`.
2. **Explore** when someone starts looking into it (a prototype, a
   measurement, research): set `exploring` and add notes or links in the
   Notes column.
3. **Close** it one of three ways, keeping the row so the history stays:
   - `promoted to D-nn` when the owner decides to build it (log the decision
     in `docs/DECISIONS.md`, then queue the work),
   - `moved to Q-nn` when it turns into a question that needs answering first
     (add it to `docs/OPEN_QUESTIONS.md`),
   - `dropped` with a one-line reason in Notes.

Claude never builds an idea straight from this list.

| ID | Name | Idea | Why it might help | Source | Status | Notes |
|---|---|---|---|---|---|---|
| I-01 | 1x Drive Canceller | An encoder-angle-referenced 1x canceller on the drive feedback (`v_fb = v_actual - v_hat`, LMS on cos/sin of `encoderPos mod 180`), gated and margin-checked across speed. | fw v37 and fw v38 cut the 1x current to 0.30-0.40x at 1.0-2.0 m/s but only to approximately 0.9x at 0.5 m/s, where f_rot sits on the 6.55 rad/s crossover (unchanged under C-04, ledger row 38). | Claude | parked | Design: `docs/fw37_planning_2026-11-04.md` section 9.5; noise review action F6. No operator commitment after the C-04 law; the feedforward round (WQ-008 Drive Feedforward Firmware) may change the case. Legacy 0k-3 (notch part). |
| I-02 | Re-Entry MDAC Re-Seed | On a selector release, re-seed the MDAC codes at the clipped band edge instead of re-closing on inherited codes. | Removes the F7 turn-on overshoot (0.2355 A for about 12 ms on ems-ftp75-sdp), which recurs at every selection change. | Claude | parked | Ruled "F7: recorded, not built" on 2026-09-08 (memory `operator-rulings-2026-09-08-fw28.md`); a second writer outside the rate limiter was rejected in fw v28 rev 2. Legacy 0d-F7 (also 0e-6). |
| I-03 | Comm-Loss Re-Close Residual | Find the HIL plant term that makes the comm-loss warm re-close read 3.75 A (legacy ramp) against 1.66-1.79 A on the board: boost output impedance, `RT_R_ON` or `C_VBUS`. | The leg stays a standing simulator artefact (also on the 2026-11-04 fw v37 run). | Claude | parked | `66dea4b` ruled out the ramp shape; each candidate needs a measurement round; depends on Q-01 HIL Campaign Hold. Legacy 0e-14. |
| I-04 | Replay Cut Chatter | Characterise the replay half's sub-5 ms cut/re-close chatter (58 of ML0203's 119 in-Run cuts) and ML0151's cut 2.0 ms after its own rise inside an unfinished CSS soft-start. | The survivor-keyed blanking does not cover a self-cut during soft-start, and nobody has characterised it. It is not a defect claim. | Claude | parked | A5 audit, campaign `hil_report_20260902_011926` (local-only). Legacy 0a-b24 (also the chatter part of 0f-b5). |
| I-05 | Boost-OR Strict Forward | A/B the ideal-diode `strict_forward` correction on the two boost-OR links against the bench. | Moves the cold-start pin from 0.2224 A to 0.2245 A and may change which channel blocks during a handoff. | Claude | parked | `docs/HIL_PLANT.md:332-339` ("flagged not shipped"). Legacy 3-b6. |
| I-06 | HIL Frame Diagnostic Fields | Expose the `sw_ring` state and the `shareCutRefusedLoad` / `shareCutRefusedBlank` counters to the HIL analysis. | Campaign 151156 proved the refusals only indirectly; the 18 B observation frame is frozen, so this needs a frame change or a BLG field. | Claude | parked | `docs/HIL_MODE.md:116-125`. Legacy 4-b1, 4-b2. |
| I-07 | Chopper Residual Identity | Move `p_chop` from the source side to the dissipation side of the power-residual identity, beside `p_mot` and `p_chg_loss`. | A braking-window residual is dominated by -2*p_chop. The move was deferred because it changes `p_bal_w` in every CSV since 2026-09-01f; it belongs with the next identity change. | Claude | parked | PLANT-R1-F3, physics review L3. Legacy 5-b3. |
| I-08 | Campaign Ledger Exemplar | Promote one HIL campaign ledger to a committed skill exemplar. | Ledgers live only in the gitignored `HIL Results/`; the `hil-agent-analysis` skill could cite a real example. | Claude | parked | Asked of the operator in the legacy queue; no answer recorded. Legacy 6-b2. |
| I-09 | HIL Pack Model Calibration | Calibrate the plant's Rs(SOC) against a real 2S pack; add hi-fi M1 re-arm live coverage and an early-exit guard. | Plant battery fidelity; overlaps the 7.4 V pack floor of WQ-041 HIL Plant Battery Floor. | Claude | parked | No later owner found; depends on Q-01 HIL Campaign Hold. Legacy 6-b5. |
| I-10 | Two-Sided Signal Specs | Give the scan's signal-spec judge native two-sided (minimum and maximum) support. | Today `_judge_signal_leaf` returns on the first bound, so every two-sided band needs two specs (`tools/run_hil_suite.py:6937-6939`). | Claude | parked | `signal_series_verdict()` no longer exists. Legacy 7-b2. |
| I-11 | TPM Contract Wording | Reword the TPM generator contract: sidecar normalization is documentation for the SDP path. | Documentation clarity only. | Claude | parked | `tools/tpm_generator.py`. Legacy 7-b3. |
| I-12 | Replay Share-Guard Coverage | Add an opt-in share-stimulus replay entry so that the replay half can score `share_cut_load_hazard` and the fw v28 selector. | Replays have no events.jsonl and give the selector zero coverage (legacy 0f-8). | Claude | parked | Legacy 7-b5. |
| I-13 | MPC Mean Prediction Check | Add a column-mean check kind and a mean-side assertion on `mpc_share_pred_err`. | The mean is approximately 26x below the maximum; only `pred_err_max` is scored (`tools/run_hil_suite.py:5880`). | Claude | parked | Legacy 7-b7. |
| I-14 | Charge Headroom Admission | An EMS-side admission rule for FC charging (the predicted I_fc with charging stays below the ceiling), and a charge-current reduction as the motor load rises. | Ricky called it "nice to have" (2026-09-02); the replacement BQ25798 charger has a programmable charge current, which the Ag105 lacked. | Ricky | parked | Firmware-side only if the EMS latency is too slow; relates to D-104 FC-Charge OC_FC Intent and to `FC_CHARGE_ALLOWED 0`. Legacy 7-b12. |
| I-15 | Physical Encoder Pulse Generator | Replay encoder edge scripts on Teensy pins 14/15 from a spare microcontroller, with a `#if HIL_SIM` switch that stops overriding `v_actual` from the injection frame. | It is the only route that exercises interrupt latency and GPIO jitter on a real board; the host harness models neither. | Claude | parked | Named as a follow-on in legacy 7d-5; design sketch in `docs/encoder_defect_harness.md:394`; at most about 564 Hz on the A channel at 3 m/s. Only a physical-edge run belongs in the HIL suite (D-112 Encoder Harness Boundary). |
