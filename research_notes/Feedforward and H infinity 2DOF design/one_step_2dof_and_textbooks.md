# One-step 2-DOF H-infinity synthesis and textbook treatment of 2-DOF separation

Verification method: bibliographic fields were checked against Crossref API records (api.crossref.org, queried 2026-11-23), the University of Johannesburg Pure repository (Limebeer's records), MaRDI/scilit/sciencegate, and the full text of Skogestad and Postlethwaite (2nd ed.) and Astrom and Murray (v2.10c), both downloaded from the authors' hosting and searched as text. The Hoyle 1991 and Limebeer 1993 full texts were NOT read; their formulation details below come from their abstracts and from the Skogestad-Postlethwaite textbook description of them.

## Q1. Hoyle, Hyde, Limebeer (CDC 1991)

### Takeaway
Verified citation: D. J. Hoyle, R. A. Hyde, D. J. N. Limebeer, "An H-infinity approach to two degree of freedom design," Proc. 30th IEEE CDC, Brighton, UK, 11-13 Dec 1991, pp. 1581-1585, DOI 10.1109/CDC.1991.261671. It designs the feedback controller and the prefilter in a single H-infinity optimization built on McFarlane-Glover normalized-coprime-factor robust stabilization, with no extra controller states for the prefilter and a Kalman-filter estimator.

### Cited Findings
- Crossref record: title "An H/sub infinity/ approach to two degree of freedom design", container "[1991] Proceedings of the 30th IEEE Conference on Decision and Control", pp. 1581-1585, DOI 10.1109/cdc.1991.261671 — [Crossref query](https://api.crossref.org/works?query.bibliographic=Hoyle+Hyde+Limebeer+two+degree+of+freedom+design+1991&rows=2)
- Authors D. J. Hoyle, R. A. Hyde, D. J. N. Limebeer (Imperial College London); pp. 1581-1585; ISBN 0780304500; ISSN 0191-2216; conference Brighton, 11-13 Dec 1991 — [UJ Pure record](https://pure.uj.ac.za/en/publications/an-hsubsub-approach-to-two-degree-of-freedom-design/)
- Abstract (paraphrase): feedback controller and prefilter designed in a single step in an H-infinity framework; feedback part meets robust stability and disturbance rejection, prefilter shapes closed-loop time responses; the prefilter requires no additional controller states; the estimator is shown to be a Kalman filter, inherited from McFarlane-Glover (1990) normalized coprime factorization; applied to Limebeer's 1991 CDC distillation case study — [UJ Pure record](https://pure.uj.ac.za/en/publications/an-hsubsub-approach-to-two-degree-of-freedom-design/)
- Textbook description of the formulation (Hoyle et al. 1991 and Limebeer et al. 1993): find stabilizing K = [K1 K2] for shaped plant Gs = G W1 with normalized coprime factorization Gs = Ms^-1 Ns, minimizing the H-inf norm from [r; phi] to [us; y; e]; only a pre-compensator weight is used; K1 is the prefilter, K2 the feedback controller; aim ||(I - Gs K2)^-1 Gs K1 - Tref||_inf <= gamma rho^-2 (eq. 9.81); rho is a scalar the designer increases to weight model matching at the expense of robustness; the (1,2),(2,2) blocks of (9.82) are the robust-stabilization (coprime-factor) blocks, (3,1) is model matching; rho = 0 reduces to the ordinary 1-DOF H-inf loop-shaping controller — [Skogestad & Postlethwaite 2nd ed., Sec. 9.4.3, pp. 372-375](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)
- "This H-inf controller depends on the solution to just one algebraic Riccati equation, not two. This is a characteristic of the two degrees-of-freedom H-inf loop-shaping controller (Hoyle et al., 1991)." — [Skogestad & Postlethwaite, p. 379](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)
- Controller structure (after Walker 1996): a state observer for Gs, a model of Tref (without Cr), and a state feedback us = -Bs^T X11 xs - Bs^T X12 xr using both observer and reference-model states (Fig. 9.24, eqs. 9.102-9.107) — [Skogestad & Postlethwaite, pp. 379-380](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)
- Prefilter DC scaling K1 -> K1 Wi, Wi = Ty(0)^-1 Tref(0): Hoyle et al. argued it improves matching at all frequencies; the textbook example reports it did not significantly degrade ||Ty - Tref||_inf (0.974 -> 1.44) "as was claimed by Hoyle et al." — [Skogestad & Postlethwaite, Sec. 11.x, near Fig. 11.5](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)

### Inferences
- Controller order from the observer structure is order(Gs) + order(Tref), i.e. shaped plant (plant + W1) plus reference model; "no additional states for the prefilter" means the prefilter shares these states rather than adding a separate filter.
- Because the feedback part K2 is optimized jointly with K1 under one gamma, the robustness margin of the 2-DOF design is generally worse than the 1-DOF design at rho = 0; rho sets that trade.

### Gaps
- Full text not read: exact rho placement in the original paper, the Kalman-filter proof, and the distillation numbers are not verified from the primary source. Note the textbook places rho in the reference channel scaling (rho I on r, rho^2 on e); the original notation is UNVERIFIED.

## Q2. Limebeer, Kasenally, Perkins (Automatica 1993)

### Takeaway
Verified: D. J. N. Limebeer, E. M. Kasenally, J. D. Perkins, "On the design of robust two degree of freedom controllers," Automatica 29(1):157-168, Jan 1993, DOI 10.1016/0005-1098(93)90179-W. Two methods (one-step joint H-inf; two-stage), both on a high-purity distillation column; one-step is simpler and plant-order, two-stage is more flexible with larger robustness/performance margins but higher order.

### Cited Findings
- Author order Limebeer, Kasenally, Perkins; vol 29, issue 1, pp. 157-168, Jan 1993; DOI 10.1016/0005-1098(93)90179-W — [UJ Pure record](https://pure.uj.ac.za/en/publications/on-the-design-of-robust-two-degree-of-freedom-controllers/); [Crossref](https://api.crossref.org/works?query.bibliographic=Hoyle+Hyde+Limebeer+two+degree+of+freedom+design+1991&rows=2); textbook reference list agrees: Automatica 29(1): 157-168 — [Skogestad & Postlethwaite bibliography](https://skoge.folk.ntnu.no/book/ps/bookall.pdf). MaRDI lists Kasenally first — [MaRDI](https://portal.mardi4nfdi.de/wiki/Publication:1802019); publisher-backed records give Limebeer first.
- Abstract (paraphrase): method 1 designs feedback and prefilter in one step by H-inf optimization; method 2 in two separate stages. Single-step is easier and gives a controller of the same order as the plant; two-stage gives more flexibility and can achieve larger robust stability and performance margins, but is harder to apply and may give higher-order controllers — [UJ Pure record](https://pure.uj.ac.za/en/publications/on-the-design-of-robust-two-degree-of-freedom-controllers/)
- Textbook: "as shown by Limebeer et al. (1993), the procedure can be extended by introducing a second degree of freedom ... which allows one to trade off robust stabilization against closed-loop model matching" — [Skogestad & Postlethwaite, Sec. 9.4 intro](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)
- Lundstrom, Skogestad, Doyle classify Limebeer et al. [10] as a McFarlane-Glover-based 2-DOF design using "a reference model design approach" on the 1991 CDC benchmark — [Lundstrom et al., IEEE TCST 7(1), 1999](https://skoge.folk.ntnu.no/publications/1999/Lundstrom99/Lundstrom98.pdf)

### Inferences
- "Same order as the plant" in the abstract presumably means the (shaped) plant plus reference model, consistent with the observer structure; the exact wording is UNVERIFIED against the full text.

### Gaps
- Full text not read; numeric distillation results and the two-stage method's exact construction UNVERIFIED.

## Q3. McFarlane-Glover loop shaping and 2-DOF applications

### Takeaway
All core citations verified via Crossref.

### Cited Findings
- D. McFarlane, K. Glover, "A loop-shaping design procedure using H-inf synthesis," IEEE TAC 37(6):759-769, June 1992, DOI 10.1109/9.256330 — [Crossref](https://api.crossref.org/works?query.bibliographic=McFarlane+Glover+loop-shaping+design+procedure+synthesis+1992&rows=2)
- D. C. McFarlane, K. Glover, Robust Controller Design Using Normalized Coprime Factor Plant Descriptions, LNCIS vol. 138, Springer, 1990, DOI 10.1007/BFb0043199 — [Crossref](https://api.crossref.org/works?query.bibliographic=McFarlane+Glover+Robust+Controller+Design+Using+Normalized+Coprime+Factor+Plant+Descriptions+1990&rows=2); vol. 138 per [Skogestad & Postlethwaite bibliography](https://skoge.folk.ntnu.no/book/ps/bookall.pdf)
- Glover, K. and McFarlane, D. (1989), "Robust stabilization of normalized coprime factor plant descriptions with H-inf bounded uncertainty," IEEE TAC — listed in [S&P bibliography](https://skoge.folk.ntnu.no/book/ps/bookall.pdf); volume/pages/DOI UNVERIFIED here.
- D. J. Walker, "On the structure of a two-degree-of-freedom H-inf loop shaping controller," Int. J. Control 63(6):1105-1127, April 1996, DOI 10.1080/00207179608921885 (shows the observer-based structure) — [Crossref](https://api.crossref.org/works?query.bibliographic=structure+two+degrees-of-freedom+loop-shaping+controller+Walker&rows=2)
- D. J. Walker, I. Postlethwaite, "Advanced helicopter flight control using two-degree-of-freedom H-inf optimization," J. Guidance, Control, and Dynamics 19(2):461-468, 1996, DOI 10.2514/3.21640 — [sciencegate](https://next.sciencegate.app/document/10.2514/3.21640); [scilit](https://scilit.com/publications/cbb1a6b715be79db8b0bc2ea0e8ad31f)
- A. J. Smerlas, D. J. Walker, I. Postlethwaite, M. E. Strange, J. Howitt, A. W. Gubbels, "Evaluating H-inf controllers on the NRC Bell 205 fly-by-wire helicopter," Control Engineering Practice 9(1):1-10, Jan 2001, DOI 10.1016/S0967-0661(00)00088-5 (also a 1999 AHS Forum 55 version, DOI 10.4050/vfs-f55-00068) — [Crossref](https://api.crossref.org/works?query.bibliographic=Evaluating+controllers+NRC+Bell+205+fly-by-wire+helicopter&rows=2)
- Other 2-DOF loop-shaping designs on the CDC benchmark: van Diggelen and Glover (Hadamard weighted), Whidborne, Postlethwaite, Gu (1994, method of inequalities) — [Lundstrom et al. 1999](https://skoge.folk.ntnu.no/publications/1999/Lundstrom99/Lundstrom98.pdf); Lundstrom-Skogestad-Doyle themselves do a 2-DOF mu-synthesis with a model-matching term: IEEE TCST 7(1), Jan 1999 (DOI not checked, UNVERIFIED).

### Gaps
- Whether the Bell 205 flight-tested law was specifically the 2-DOF structure was not confirmed from the full text (UNVERIFIED).

## Q4. Skogestad & Postlethwaite, Multivariable Feedback Control, 2nd ed. (Wiley 2005, ISBN-13 978-0-470-01167-6 HB / 978-0-470-01168-3 PB)

### Takeaway
2-DOF is covered in Sec. 2.2.3 (2-DOF and feedforward), Sec. 2.6.5 (2-DOF design, Kr = T^-1 Tref), Exercise 4.12 / Fig. 4.4 (implementation forms, internal stability), Sec. 9.4.3 (2-DOF H-inf loop shaping, pp. 372-380), and the Ch. 11/13 case studies. The book states explicitly that adding a prefilter does not change stability robustness, and that one-step design is optimal in general.

### Cited Findings (all from [book PDF](https://skoge.folk.ntnu.no/book/ps/bookall.pdf))
- Sec. 2.2.3: u = K(r - y) + Kr r - Kd d; e = S(-Sr r + Sd Gd d) with S = (I+GK)^-1, Sr = I - G Kr, Sd = I - G Kd Gd^-1 ("feedforward sensitivity functions").
- Sec. 2.3 (Ziegler-Nichols example), near p. 25: "one can add a prefilter to improve the response for reference tracking, resulting in a two degrees-of-freedom controller. However, this will not change the stability robustness of the system."
- Sec. 2.6.5, p. 51-52: feedback Ky reduces effect of uncertainty, prefilter Kr shapes commands; "In general, it is optimal to design the combined two degrees-of-freedom controller K in one step. However, in practice Ky is often designed first for disturbance rejection, and then Kr is designed"; y = T Kr r, ideal prefilter Kr = T^-1 Tref (eq. 2.72).
- Exercise 4.12: designing Ky first and then adding Kr "is in general not optimal, and may also yield problems when it comes to implementation" (RHP poles/zeros of Ky); Kr must be stable.
- Sec. 9.4 intro and 9.4.3: the 1-DOF McFarlane-Glover procedure can be a limitation for stringent command following; the 2-DOF extension trades robust stabilization against model matching via rho (details under Q1).

### Inferences
- In the one-step 2-DOF H-inf loop-shaping design, the feedback part K2 is itself a result of the joint optimization, so the loop (and its margins) depends on rho and Tref; this differs from the sequential case where an external prefilter leaves the loop untouched. The textbook statement "will not change the stability robustness" applies to the sequential add-a-prefilter case.

### Gaps
- The book's 1st-edition section numbering (2-DOF at 2.4.3 per search snippet) not verified.

## Q5. Zhou-Doyle-Glover (1996) and Zhou-Doyle Essentials (1998)

### Gaps
- No text of either book was retrieved; their 2-DOF/Youla parameterization statements are UNVERIFIED. Bibliographic data (Prentice Hall 1996; 1998) are from memory and UNVERIFIED here. Astrom-Murray cites [ZDG96] as a compact presentation of sensitivity-based H-inf design — [Astrom & Murray v2.10c, Ch. 11 notes](https://introcontrol.mit.edu/_static/fall21/extras/Feedback%20Systems%20Murray.pdf).

## Q6. Other standard sources (Astrom & Murray, Horowitz, Vidyasagar)

### Takeaway
Astrom and Murray state the separation explicitly: with feedback C and feedforward F, the feedback is designed for robustness and disturbance attenuation and the feedforward independently for command response; C alone appears in the Gang of Four.

### Cited Findings (all from [Astrom & Murray, Feedback Systems, v2.10c, 2010 electronic ed., Princeton UP](https://introcontrol.mit.edu/_static/fall21/extras/Feedback%20Systems%20Murray.pdf))
- Sec. 11.1/11.2 (Fig. 11.1, feedback block C and feedforward block F): "Controllers with two degrees of freedom (feedforward and feedback) have the advantage that the response to reference signals can be designed independently of the design for disturbance attenuation and robustness."
- "the control design problem can be split in two parts. The feedback controller C can be designed to give good robustness and effective disturbance attenuation, and the feedforward part can be designed independently to give the desired response to command signals."
- Analyzing the Gang of Six, the feedback controller C influences load-disturbance and noise effects; the Gang of Four (S, PS, CS, T) characterizes the loop.
- Sec. 6/7 state feedback: "kr does not affect the stability of the system (which is determined by the eigenvalues of A - BK)"; Sec. 7.5 2-DOF structure (trajectory generator + state feedback + observer).
- Ch. 11 notes: "Systems with two degrees of freedom were developed by Horowitz [Hor63]."

### Gaps
- Horowitz, Synthesis of Feedback Systems (Academic Press, 1963): not verified directly; only cited via Astrom-Murray. QFT 2-DOF statements UNVERIFIED.
- Vidyasagar (Control System Synthesis: A Factorization Approach, MIT Press 1985) 2-DOF parameterization: not retrieved, UNVERIFIED.
- Astrom-Murray printed edition page numbers not checked (electronic v2.10c used; chapter numbering Ch. 11 "Frequency Domain Design").
