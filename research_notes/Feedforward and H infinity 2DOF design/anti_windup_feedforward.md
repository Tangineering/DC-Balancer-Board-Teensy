# Anti-windup design for controllers with feedforward inside the actuator saturation (Hanus conditioning, H-infinity/mu anti-windup)

Verification status: bibliographic fields below were checked against indexing pages (Scilit, dblp, IEEE-derived listings, publisher pages, NTNU proceedings archive) through web search on 2026-11-23. Full texts were NOT read for most items; content statements rest on abstracts and index summaries unless marked otherwise. DOIs are reported only where an indexing page gave them.

## (a) Hanus conditioning technique and its generalized form

### Takeaway
Hanus, Kinnaert and Henrotte (1987) define conditioning through a "realizable reference" that makes the unsaturated controller output equal to the saturated plant input, and introduce the self-conditioned controller form; Walgama, Ronnback and Sternby (1992) generalize it with a filtered setpoint to reduce its "short-sightedness".

### Cited Findings
- R. Hanus, M. Kinnaert, J.-L. Henrotte, "Conditioning technique, a general anti-windup and bumpless transfer method," Automatica, vol. 23, no. 6, pp. 729-739, Nov. 1987, DOI 10.1016/0005-1098(87)90029-X (VERIFIED via Scilit index) — [Scilit](https://scilit.com/publications/c86b2d384d68438eaa4161a7a1f788de)
- The ULB repository record describes the work as covering conditioning for MIMO nonlinear controllers and introducing a self-conditioned controller to simplify implementation — [ULB DI-fusion](https://difusion.ulb.ac.be/vufind/Record/ULB-DIPOT:oai:dipot.ulb.ac.be:2013/217584/TOC)
- K.S. Walgama, S. Ronnback, J. Sternby, "Generalisation of conditioning technique for anti-windup compensators," IEE Proceedings D, vol. 139, no. 2, pp. 109-118, 1992, DOI 10.1049/ip-d.1992.0016 (VERIFIED via index listing; full text not read) — [index record](https://manuscript.isc.ac/Inventory/49/957687.htm)
- Walgama et al. emphasise back-calculation / the modified setpoint as the conceptual basis of conditioning, propose a modification reducing short-sightedness, introduce a filtered setpoint as the generalisation, and demonstrate an inherent weakness of the original technique with a simple example — [index record](https://manuscript.isc.ac/Inventory/49/957687.htm); [ScitePress 2009 follow-up](https://www.scitepress.org/Papers/2009/22127)
- Follow-up: Walgama and Sternby, "Conditioning technique for multiinput multioutput processes with input saturation," IEE Proc. D, vol. 140, pp. 231-242, 1993 (UNVERIFIED beyond search summary) — [ACNP](https://acnpsearch.tweb-dev.unibo.it/singlejournalindex/5875575)

### Inferences
- Because the realizable reference is back-calculated from the saturated input, conditioning inherently acts on whatever signal the controller outputs into the saturation, i.e. the total command including any internal feedforward (consistent with the modified-setpoint interpretation above).

### Gaps
- Exact equations of the 1987 paper (realizable-reference formula, the D-matrix invertibility requirement) were not read from the primary text.

## (b) Kothare, Campo, Morari, Nett 1994 unified framework

### Takeaway
All known LTI anti-windup and bumpless-transfer schemes (including Hanus conditioning) are shown to be special cases of one framework with a two-step design: linear controller first, anti-windup added afterwards.

### Cited Findings
- M.V. Kothare, P.J. Campo, M. Morari, C.N. Nett, "A unified framework for the study of anti-windup designs," Automatica, vol. 30, no. 12, pp. 1869-1883, 1994, DOI 10.1016/0005-1098(94)90048-5 (VERIFIED via Scilit) — [Scilit](https://scilit.com/publications/6bba8c4c6360de20e88cdbeb5ed0b125)
- Earlier Caltech technical report version CaltechCDSTR:1993.011 describes the two-step approach — [Caltech resolver](https://resolver.caltech.edu/CaltechCDSTR:1993.011)
- Claim that all known LTI AW/BT schemes are special cases — [ACNP summary](https://acnpsearch.tweb-dev.unibo.it/singlejournalindex/24496335)

### Gaps
- The framework's specific parameterisation (the matrices mapping conditioning, observer-based and IMC schemes) was not verified from the text.

## (c) Modern anti-windup: tutorial, book, Turner-Postlethwaite, Grimm et al.

### Takeaway
The "modern" line separates the controller from an a-posteriori anti-windup compensator synthesized by LMIs/Riccati for stability and L2 performance; feasibility of plant-order linear AW depends on open-loop plant stability.

### Cited Findings
- S. Galeani, S. Tarbouriech, M.C. Turner, L. Zaccarian, "A tutorial on modern anti-windup design," European Journal of Control, vol. 15, no. 3-4, pp. 418-440, 2009, DOI 10.3166/ejc.15.418-440 (VERIFIED via dblp) — [dblp](https://dblp.uni-trier.de/rec/journals/ejcon/GaleaniTTZ09.html)
- L. Zaccarian, A.R. Teel, Modern Anti-windup Synthesis: Control Augmentation for Actuator Saturation, Princeton University Press, 2011, ISBN 978-0-691-14732-1 (eBook 9781400839025). Series number conflicts between sources (#36 vs #38) — UNVERIFIED — [Princeton UP](https://press.princeton.edu/node/19652); [MIT Press Bookstore](https://mitpressbookstore.mit.edu/book/9780691147321)
- G. Grimm, J. Hatfield, I. Postlethwaite, A.R. Teel, M.C. Turner, L. Zaccarian, "Antiwindup for stable linear systems with input saturation: an LMI-based synthesis," IEEE TAC, vol. 48, no. 9, pp. 1509-1525, Sept. 2003, DOI 10.1109/TAC.2003.816965. Results: plant-order linear AW feasible for large enough L2 gain only if the plant is asymptotically stable; static AW feasible when a quasi-common Lyapunov function exists — [UCSB CCDC](https://www.ccdc.ucsb.edu/node/12762)
- M.C. Turner, I. Postlethwaite, "A new perspective on static and low order anti-windup synthesis," Int. J. Control, vol. 77, no. 1, pp. 27-44, 2004 (DOI not confirmed). Decoupled (nonlinear loop / linear loop / disturbance filter) view; LMI conditions; low-order AW often feasible when static is not — [Leicester figshare](https://figshare.le.ac.uk/articles/journal_contribution/A_new_perspective_on_static_and_low-order_anti-windup_synthesis/10089515)
- L. Zaccarian, G. Grimm, A.R. Teel, "Robust linear anti-windup synthesis for recovery of unconstrained performance," Int. J. Robust Nonlinear Control, vol. 14, pp. 1133-1168, 2004 — [UCSB CCDC](https://www.ccdc.ucsb.edu/node/12756)

### Gaps
- Turner-Postlethwaite IJC 2004 DOI not obtained; do not cite one.

## (d) Treatment of feedforward/reference entering before the saturation (2-DOF, bumpless transfer)

### Takeaway
In both the conditioning and the modern (Weston-Postlethwaite / Zaccarian-Teel) frameworks the anti-windup acts on the saturation deficit u - sat(u) of the TOTAL command, so a feedforward term summed ahead of the saturation is automatically included; what differs is where the correction is injected (modified reference vs controller state/output).

### Cited Findings
- Conditioning is derived from back-calculation of a modified setpoint so that the controller output is realizable by the saturated actuator — [Walgama et al. index](https://manuscript.isc.ac/Inventory/49/957687.htm)
- Hanus et al. frame the same mechanism as both anti-windup and bumpless transfer — [Scilit](https://scilit.com/publications/c86b2d384d68438eaa4161a7a1f788de)
- Skogestad and Postlethwaite's Multivariable Feedback Control discusses the 2-DOF H-infinity loop-shaping extension, the observer form, and self-conditioning as anti-windup — [hurak ORR references](https://hurak.github.io/orr/rocond_references_2.html)

### Inferences
- For a 2-DOF controller u = K_r r + K_y y with feedforward summed before sat(.), the saturation deficit is defined on the sum; any AW compensator driven by u - sat(u) therefore conditions feedforward and feedback jointly. If the feedforward path has its own dynamics (e.g. a prefilter), its state also winds up unless it is included in the conditioned controller realization.
- Conditioning with a realizable reference modifies the reference seen by the 2-DOF controller; if the reference prefilter is outside the conditioned block, the prefilter output will diverge from the realizable reference (a standard bumpless-transfer issue).

### Gaps
- I found no primary source in this pass that treats "feedforward inside the saturation" as a named problem; the statements above are inference from the framework definitions and should be checked against Galeani et al. 2009 and Zaccarian-Teel 2011 chapters on reference/2-DOF handling.

## (e) H-infinity / mu robust anti-windup and the self-conditioning zeros issue

### Takeaway
H-infinity AW synthesis exists (Yoon et al. 2002; Turner-Postlethwaite line), robustness to plant uncertainty was addressed by Turner, Herrmann, Postlethwaite (ACC 2004, TAC 2007) who found IMC AW to be "optimally" robust; arXiv 2406.13374 extends non-smooth H-infinity AW to state constraints. No mu-synthesis anti-windup paper from the Skogestad group at ACC 2004 was found.

### Cited Findings
- S.-S. Yoon, K.-Y. Kim, T.-W. Yoon, J.-K. Park, "An H-infinity dynamic anti-windup scheme for input-constrained linear systems," 15th IFAC World Congress, Barcelona, 2002: dynamic compensator added to an existing controller, based on H-infinity optimization, with stability properties — [NTNU IFAC 2002 abstract](https://skoge.folk.ntnu.no/prost/proceedings/ifac2002/data/content/01348/abstract.htm)
- M.C. Turner, G. Herrmann, I. Postlethwaite, "Accounting for uncertainty in anti-windup synthesis," Proc. ACC 2004, Boston, session FrP04.3, p. 5292 (title attributed by search summary; PDF venue line confirmed, title page not parsed — PARTLY VERIFIED). Finding: IMC anti-windup emerges as an optimally robust solution — [NTNU ACC04 PDF](https://skoge.folk.ntnu.no/prost/proceedings/acc04/Papers/0945_FrP04.3.pdf)
- Journal version: Turner, Herrmann, Postlethwaite, "Incorporating robustness requirements into antiwindup design," IEEE TAC, vol. 52, no. 10, pp. 1842-1855, 2007 — [Bristol research portal](https://research-information.bris.ac.uk/en/publications/incorporating-robustness-requirements-into-anti-windup-design/)
- arXiv 2406.13374 (19 June 2024), "State Anti-windup: A New Methodology for Tackling State Constraints at Both Synthesis and Implementation Levels": state constraints as disturbance rejection, frequency-domain and LMI H-infinity approaches, unified IS-ANTW compensator synthesized by non-smooth H-infinity optimization; motivated by grid-connected inverters — [arXiv](https://arxiv.org/abs/2406.13374)
- Self-conditioning appears in Skogestad and Postlethwaite (Sec. 9.3.6 context) as the anti-windup for H-infinity loop-shaping controllers in observer form — [hurak ORR references](https://hurak.github.io/orr/rocond_references_2.html)

### Inferences
- In the self-conditioned (Hanus) realization the controller, while saturated, is driven such that its dynamics are governed by its zeros (the conditioned controller's poles move to the controller's zeros). Non-minimum-phase or lightly damped controller zeros therefore become unstable or oscillatory saturated-mode dynamics. This is a well-known critique but was NOT source-verified in this pass.
- The "Skogestad group ACC 2004" item in the brief may be a mis-attribution of the Turner-Herrmann-Postlethwaite ACC 2004 paper hosted on the NTNU proceedings archive.

### Gaps
- No Skogestad-authored ACC 2004 anti-windup paper located; UNVERIFIED.
- No mu-synthesis anti-windup source located in this pass.
- A primary citation for the "self-conditioning transfers controller zeros to the saturated mode" statement was not found; candidates to check: Hanus 1987 itself, Walgama et al. 1992 (the "inherent weakness" example), Kothare et al. 1994, Skogestad and Postlethwaite Sec. 9.4.
