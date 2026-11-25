# Sequential design: model-inverse / physics-based feedforward on a robust feedback loop (motion and velocity control)

Verification status note: bibliographic fields marked VERIFIED were matched against an indexing or publisher-side record (dblp, CiNii, IEEE record mirror, British Library, Lund LUP, ASME DOI resolver records). Items marked UNVERIFIED were not confirmed in this session. No DOI below was constructed; DOIs appear only where an indexing source showed them.

## Q1. Classic friction compensation surveys (Armstrong-Helouvry/Dupont/Canudas de Wit 1994; Olsson et al. 1998)

### Takeaway
Both surveys exist and their bibliographic fields are confirmed. Together they are the standard references for the static (Coulomb + viscous + Stribeck) and dynamic (LuGre) friction models that a physical feedforward term uses, and for model-based friction compensation.

### Cited Findings
- VERIFIED: B. Armstrong-Helouvry, P. Dupont, C. Canudas de Wit, "A survey of models, analysis tools and compensation methods for the control of machines with friction," Automatica, 30(7):1083-1138, July 1994, DOI 10.1016/0005-1098(94)90209-7 — [dblp](https://dblp.uni-trier.de/rec/journals/automatica/Armstrong-HelouvryDW94.html); [CiNii](https://cir.nii.ac.jp/crid/1361699995769695232)
- One aggregator (Bohrium) lists this paper under DOI 10.1115/1.3111082; that entry is a mismatch and should not be used — [Bohrium](https://www.bohrium.com/paper-details/friction-in-servo-machines-analysis-and-control-methods/811855980219334656-3749)
- VERIFIED (no DOI found): H. Olsson, K. J. Astrom, C. Canudas de Wit, M. Gafvert, P. Lischinsky, "Friction models and friction compensation," European Journal of Control, 4(3), 1998. The Lund record lists the authors in the order Canudas de Wit, Olsson, Astrom, Gafvert, Lischinsky; the commonly cited order begins with Olsson. ScienceDirect PII S094735809870113X. The paper reviews friction phenomena relevant to control, concentrates on the Bliman-Sorine and LuGre dynamic models, and covers compensation methods with experiments — [Lund LUP](https://lup.lub.lu.se/record/8497606); [Lund publication page](https://www.lunduniversity.lu.se/lup/publication/8c11559f-a20d-422a-906e-801b6c170104)

### Inferences
- A friction feedforward term of the form F_c sign(v_ref) + B v_ref (Coulomb + viscous) is the static-model special case covered by both surveys; Stribeck and LuGre terms extend it for low-speed and velocity-reversal regimes.

### Gaps
- The author order on the 1998 paper should be checked against the journal's own ScienceDirect page before final citation.
- The specific statements in the surveys on feedforward versus feedback friction compensation were not read from full text in this session.

## Q2. Lambrechts, Boerlage, Steinbuch trajectory planning and feedforward; Boerlage feedforward work

### Takeaway
The trajectory-planning/feedforward paper is confirmed as an ACC 2004 paper. The Control Engineering Practice 2005 journal version named in the brief was NOT confirmed in this session and stays UNVERIFIED. Boerlage et al. 2003 "Model-based feedforward for motion systems" (IEEE CCA) is confirmed.

### Cited Findings
- VERIFIED: P. Lambrechts, M. Boerlage, M. Steinbuch, "Trajectory planning and feedforward design for high performance motion systems," Proc. American Control Conference 2004, Boston, vol. 5, p. 4637 ff., IEEE document 1384042 (no DOI shown in the records found). It presents a fourth-order (jerk-derivative / "snap") constrained trajectory planner for single-axis motion and a model-based feedforward that uses these trajectories; simulation shows better results than rigid-body (mass x acceleration) feedforward when the system has compliance between actuator and load — [ACC 2004 paper PDF](https://skoge.folk.ntnu.no/prost/proceedings/acc04/Papers/0827_FrM03.2.pdf); [IEEE record mirror](https://manuscript.isc.ac/Inventory/49/424984.htm)
- UNVERIFIED: the journal version, P. Lambrechts, M. Boerlage, M. Steinbuch, "Trajectory planning and feedforward design for electromechanical motion systems," Control Engineering Practice, 2005 (volume, pages, DOI not confirmed in this session). The search returned only the ACC 2004 record — [search result context: TU/e portal](https://research.tue.nl/nl/publications/model-based-feedforward-for-motion-systems/)
- VERIFIED: M. Boerlage, M. Steinbuch, P. Lambrechts, M. van de Wal, "Model-based feedforward for motion systems," IEEE Conference on Control Applications (CCA) 2003, DOI 10.1109/CCA.2003.1223174 — [TU/e portal](https://research.tue.nl/nl/publications/model-based-feedforward-for-motion-systems/); [DOI](https://doi.org/10.1109/CCA.2003.1223174)
- Related TU/e work: "Jerk derivative feedforward control for motion systems" (Boerlage et al., bibliographic fields not checked) — [TU/e portal](https://research.tue.nl/en/publications/jerk-derivative-feedforward-control-for-motion-systems-2/)

### Inferences
- The TU/e line is the canonical sequential design: tune the feedback first for robustness/disturbance rejection, then add feedforward (mass x acceleration, plus friction and higher-order snap terms) on a jerk-limited reference. With feedforward F and plant P, the tracking error becomes e = S(1 - P F) r, where S = 1/(1 + P C). Feedforward reduces the error to the extent that P F is close to 1 over the reference spectrum, and S further attenuates the residual inside the feedback bandwidth.
- The e = S(1 - PF) r expression is standard 2-DOF algebra; no single source in this session was confirmed as stating it in exactly that notation. It appears in the Oomen/Boeren line implicitly (feedforward tuning minimises the residual (1 - PF) r seen through S).

### Gaps
- The CEP 2005 volume/pages/DOI need a check on ScienceDirect.
- No paper by Boerlage explicitly pairing feedforward with an H-infinity-synthesised feedback controller was confirmed.

## Q3. Oomen / Boeren / Steinbuch feedforward tuning with feedback; Clayton et al. 2009 review

### Takeaway
Both confirmed. Boeren et al. 2015 tunes a parameterised (inertia/friction-like basis) feedforward from closed-loop data using instrumental variables; Clayton et al. 2009 reviews inversion-based feedforward for nanopositioning.

### Cited Findings
- VERIFIED: F. Boeren, T. Oomen, M. Steinbuch, "Iterative motion feedforward tuning: A data-driven approach based on instrumental variable identification," Control Engineering Practice, 37:11-19, 2015, DOI 10.1016/j.conengprac.2014.12.015. Feedforward parameters are updated after each finite-time task from closed-loop data, unbiased with respect to noise; experimentally confirmed — [British Library catalogue](https://eld.bl.uk/catalog/100081702064_0x000001); [TU/e portal](https://research.tue.nl/en/publications/iterative-motion-feedforward-tuning-a-data-driven-approach-based-/)
- Whether the 2015 CEP experiments were on a wafer stage was not confirmed; the wafer-stage application appears in a related Benelux Meeting abstract "Iterative feedforward control with application to a wafer stage" — [TU/e portal](https://research.tue.nl/en/publications/iterative-feedforward-control-with-application-to-a-wafer-stage/)
- VERIFIED: G. M. Clayton, S. Tien, K. K. Leang, Q. Zou, S. Devasia, "A review of feedforward control approaches in nanopositioning for high-speed SPM," ASME J. Dynamic Systems, Measurement, and Control, 131(6):061101, 2009, DOI 10.1115/1.4000158. Note: the author list includes Qingze Zou, omitted in the brief. Covers inversion-based feedforward, zero-phase-error tracking, and robust feedforward — [author PDF](https://faculty.washington.edu/devasia/Research/Papers/2009_Feedforward_review_paper.pdf); [Rutgers portal](https://www.researchwithrutgers.org/en/publications/a-review-of-feedforward-control-approaches-in-nanopositioning-for/); [OUCI record](https://ouci.dntb.gov.ua/works/4Lvv0qa9)

### Inferences
- Data-driven feedforward tuning addresses model mismatch directly: the physical coefficients (inertia, viscous, Coulomb) are re-estimated from closed-loop tracking error, so the feedforward benefit does not depend on the a-priori model accuracy.

### Gaps
- No Oomen/Boeren paper was confirmed that designs the feedback by H-infinity synthesis together with the feedforward; their feedback is usually loop-shaped PID-type.

## Q4. Devasia 2002: when inverse feedforward helps under uncertainty

### Takeaway
Confirmed. Inverse feedforward improves tracking only at frequencies where the plant uncertainty is small relative to the nominal plant (scaled by condition number in the MIMO case); elsewhere it should be cut off.

### Cited Findings
- VERIFIED: S. Devasia, "Should model-based inverse inputs be used as feedforward under plant uncertainty?" IEEE Trans. Automatic Control, 47(11):1865-1871, Nov. 2002, DOI 10.1109/TAC.2002.804478 — [author PDF](https://faculty.washington.edu/devasia/Research/Papers/robust_inversion_IEEEAC02.pdf); [IEEE record mirror](https://search.isc.ac/Inventory/49/864233.htm)
- Result (abstract level): inversion-based feedforward improves performance at frequencies where the nominal-plant uncertainty is smaller than the size of the nominal plant divided by its condition number; the paper proposes a modified feedforward that uses model information only in frequency regions where the uncertainty is sufficiently small — [IEEE record mirror](https://search.isc.ac/Inventory/49/864233.htm)

### Inferences
- SISO reading: with P = P0(1 + Delta) and F = 1/P0, the residual is 1 - PF = -Delta; feedforward beats feedback-only (residual 1) where |Delta(jw)| < 1. Above that frequency the inverse should be rolled off (low-pass on F, or band-limited references). For a velocity loop with Coulomb/viscous/inertia terms, the inertia term acts at high frequency and is the most mismatch-sensitive; the friction terms act near DC where the feedback (integral action) also acts.
- This SISO |Delta| < 1 reading is my derivation from the stated result, not a quotation.

### Gaps
- Full text not read; exact theorem statement and the MIMO condition-number form were taken from the abstract.

## Q5. H-infinity feedback + physical inverse feedforward in motor/vehicle speed control; Astrom-Hagglund setpoint weighting

### Takeaway
No single confirmed paper combines H-infinity synthesised speed feedback with an explicit inertia + viscous + Coulomb inverse feedforward. The closest confirmed items are 2-DOF H-infinity speed control of two-mass drives with a prefilter/feedforward, and a PDFF + H-infinity PMSM drive. Astrom-Hagglund Advanced PID Control (2006) is confirmed as the reference for setpoint weighting as a simple 2-DOF feedforward.

### Cited Findings
- PARTLY VERIFIED: Morimoto and Takeda, H-infinity speed controller for a two-mass (torsional) drive, with two 2-DOF variants, one adding a prefilter and feedforward compensator to the H-infinity controller, IEEJ Transactions on Industry Applications, vol. 116, no. 1, p. 65 (year 1996 inferred from the volume; not confirmed) — [J-STAGE](https://www.jstage.jst.go.jp/article/ieejias1987/116/1/116_1_65/_article/-char/en)
- UNVERIFIED (fields): PDFF in the forward path for low-frequency stiffness against friction, H-infinity in the feedback loop for robust stability, PMSM drive (NYCU repository) — [PDF](https://ir.lib.nycu.edu.tw/bitstream/11536/1019/1/000262505900042.pdf)
- UNVERIFIED (fields): Saarakkala and Hinkkanen, model-based 2-DOF state-space speed control of two-mass systems (not H-infinity) — [Aalto PDF](https://acris.aalto.fi/ws/portalfiles/portal/6432196/j28_post.pdf)
- A patent describes motor feedforward with adaptive inertia, viscous and Coulomb friction estimates (patent, not peer-reviewed; not H-infinity) — [USPTO](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9166512)
- VERIFIED: K. J. Astrom, T. Hagglund, Advanced PID Control, ISA, 2006, ISBN 1-55617-942-1 / 978-1-55617-942-6. Set-point weighting is in Ch. 3 and Section 5.3 of Ch. 5 "Feedforward Design"; the preface calls set-point weighting a simple form of feedforward — [front matter](https://skoge.folk.ntnu.no/puublications_others/books/%c3%85strom-2006_Advanced%20PID%20Control/Front%20Matter.pdf); [table of contents](https://skoge.folk.ntnu.no/puublications_others/books/%C3%85strom-2006_Advanced%20PID%20Control/Table%20of%20Contents.pdf)

### Inferences
- Sequential design (robust feedback first, physics feedforward added afterwards) is well supported by the motion-control literature, because feedforward does not change S or closed-loop stability; the H-infinity loop sets robustness and the feedforward only changes the (1 - PF) factor. The specific H-infinity + physical-inverse combination in a vehicle speed loop appears to be a gap that a thesis can claim as an application, with the caveat that the search was not exhaustive.

### Gaps
- No vehicle/traction speed-loop paper with this exact combination was found.
- Reference shaping (rate/jerk limits) as a mismatch mitigator: supported by Lambrechts et al. 2004 and Devasia 2002 (band-limit the inverse), but no dedicated vehicle-speed source found.
