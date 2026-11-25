# Youla-parameterized and robust model-matching 2-DOF design (H-inf / mu)

Verification standard: "VERIFIED" means the field was confirmed on a publisher page, an indexing record or the author's own page in this session. Search-engine summaries of indexing records were used; full texts were not read except where noted.

## Dehghani, Lanzon, Anderson (IJRNC 2006)

### Takeaway
"A two-degree-of-freedom H-infinity control design method for robust model matching", Int. J. Robust Nonlinear Control 16(10):467-483, 2006, DOI 10.1002/rnc.1070. It uses two stable Youla parameters (Q1 feedback, Q2 reference) inside the H-inf loop-shaping weighting scheme to match a reference model robustly.

### Cited Findings
- Title, authors, venue and Lanzon's bib/PDF listing exist on Lanzon's Manchester page — [Lanzon bib](https://personalpages.manchester.ac.uk/staff/Alexander.Lanzon/publications/bib_files/IJRNC-06_Dehghani-Lanzon-Anderson.txt); [PDF (restricted)](https://personalpages.manchester.ac.uk/staff/Alexander.Lanzon/publications/restricted_pdf_files/IJRNC-06_Dehghani-Lanzon-Anderson.pdf)
- Vol 16, no 10, pp 467-483, July 2006, DOI 10.1002/rnc.1070 — from a search summary of the Lanzon bib record; the direct fetch of the bib file failed (socket closed), so these fields are PARTIALLY VERIFIED (confirm on Wiley).
- Method: 2-DOF H-inf with H-inf loop-shaping weights; Youla-Kucera parameterization with two free stable parameters Q1, Q2 instead of the single Q of a 1-DOF design — [Lanzon page](https://personalpages.manchester.ac.uk/staff/Alexander.Lanzon/publications/bib_files/IJRNC-06_Dehghani-Lanzon-Anderson.txt)
- Conference precursor: "An H-inf model referencing design utilizing a two degree of freedom controller scheme", CDC-ECC 2005 — [ANU record](https://researchportalplus.anu.edu.au/en/publications/an-%E2%84%8Bsubsub-model-referencing-design-utilizing-a-two-degree-of-fre/); [CDC-ECC05 PDF](https://skoge.folk.ntnu.no/prost/proceedings/cdc-ecc05/pdffiles/papers/2948.pdf)
- Companion Automatica 42 (2006) pp 1959-1968 paper by the same authors — [Lanzon PDF listing](https://personalpages.manchester.ac.uk/staff/Alexander.Lanzon/publications/restricted_pdf_files/AUTOMATICA-06_Dehghani-Lanzon-Anderson.pdf) (title UNVERIFIED)

### Inferences
- This is the closest published analogue to a Youla-H feedback with an added feedforward: Q2 plays the role of the prefilter, designed against a reference model.

### Gaps
- Theorem statements and whether Q1/Q2 are solved jointly or sequentially were not read (full text restricted). Automatica companion title not confirmed.

## Cerone, Milanese, Regruto: worst-case robust model-matching prefilter

### Takeaway
"Robust feedforward design for a two-degrees of freedom controller", Systems & Control Letters 56(11-12):736-741, 2007, DOI 10.1016/j.sysconle.2007.04.010 (VERIFIED from the paper's first-page text). Feedback fixed; the prefilter minimizes worst-case model-matching error over a set of uncertain SISO discrete-time plants.

### Cited Findings
- Bibliographic fields and DOI — [Regruto J5.pdf](https://staff.polito.it/diego.regruto/J5.pdf); [IRIS Polito](https://iris.polito.it/handle/11583/1613932); [researchr](https://researchr.org/publication/CeroneMR07)
- Closed-form optimal noncausal filter minimizing worst-case matching error frequency by frequency; stable approximations by causal filters or, with reference preview, noncausal FIR filters of given order — [J5.pdf](https://staff.polito.it/diego.regruto/J5.pdf)
- Related: Seiler et al. (ACC 2011) show a self-optimality property: for multiplicative input uncertainty the nominal-plant filter is optimal for robust model matching — [Seiler ACC 2011](https://dept.aem.umn.edu/~SeilerControl/Papers/2011/SeilerEtAl_11ACC_RobustModelMatching.pdf)
- Related: Pedret, Vilanova, Moreno, Serra (CDC-ECC 2005) observer-based feedback plus a model-matching prefilter — [CDC-ECC05](https://folk.ntnu.no/skoge/prost/proceedings/cdc-ecc05/pdffiles/papers/1589.pdf)

### Inferences
- Cerone et al. is an explicit sequential design: feedback first, then a robust prefilter. That matches the thesis workflow directly. Seiler's self-optimality result suggests that, for input multiplicative uncertainty, nominal inversion-type prefilters lose nothing in the worst case.

### Gaps
- Other Cerone/Milanese/Regruto prefilter papers (e.g. set-membership or polynomial-optimization variants) were not searched within the call budget.

## Youla 2-DOF parameterization foundations

### Takeaway
Youla & Bongiorno 1985 and Sugie & Yoshikawa 1986 are both VERIFIED; both establish that the 2-DOF stabilizing set has two independent parameters, so tracking can be specified independently of feedback/robustness.

### Cited Findings
- Youla, Bongiorno, "A feedback theory of two-degree-of-freedom optimal Wiener-Hopf design", IEEE TAC 30(7):652-665, July 1985, DOI 10.1109/TAC.1985.1104023 — [Scilit](https://scilit.com/publications/79769b4f0a10ddf1217158366b9f238b); [ISC record](https://manuscript.isc.ac/Inventory/49/849828.htm). Quadratic-cost (H2/Wiener-Hopf) setting.
- Sugie, Yoshikawa, "General solution of robust tracking problem in two-degree-of-freedom control systems", IEEE TAC 31(6):552-554, June 1986, DOI 10.1109/TAC.1986.1104337. Two independent parameters, one for the transfer matrix (tracking), one for robustness; covers nonsquare plants — [ISC record](https://search.isc.ac/inventory/49/852956.htm); [MaRDI](https://portal.mardi4nfdi.de/wiki/Item:Q3716917)
- Companion: Sugie, Yoshikawa, Hanafusa, Int. J. Control 43:1201-1214, 1986 — [record](https://searchworks.jioinstitute.edu.in/articles/edsair__edsair.doi...........087b76a2bcfa67b539c25edc298b2fde) (title not confirmed)

### Inferences
- The independence result is the theoretical justification for designing the feedforward after the Youla feedback, for the nominal plant. Under uncertainty the reference-to-output map depends on the feedback, so independence holds only nominally.

### Gaps
- Vidyasagar (Control System Synthesis, 1985) and Desoer & Gustafson (IEEE TAC 1984, "Algebraic theory of linear multivariable feedback systems") were not verified in this session — UNVERIFIED.

## mu-synthesis 2-DOF and separation vs joint design

### Takeaway
Lundstrom, Skogestad, Doyle 1999 designed the 2-DOF controller jointly by mu-synthesis and met all CDC-91 distillation benchmark specs, where earlier loop-shaping designs were reference points.

### Cited Findings
- "Two-degree-of-freedom controller design for an ill-conditioned distillation process using mu-synthesis", IEEE Trans. Control Syst. Technol. 7(1):12-21, 1999 — [Skogestad page](https://skoge.folk.ntnu.no/publications/1999/Lundstrom99/README.html); [Caltech](https://authors.library.caltech.edu/93719/). DOI 10.1109/87.736744 from one record only — [researchr bibtex](https://researchr.org/publication/LundstromSD99/bibtex) (PARTIALLY VERIFIED).
- Special attention to translating objectives into frequency weights; ECC 1993 precursor pp 969-974 — [ECC93 page](https://skoge.folk.ntnu.no/publications/1993/ecc93_Ill-conditioned/README.html)

### Inferences
- Joint design lets the robust-performance spec cover the reference path under uncertainty; sequential design (Cerone) only optimizes the prefilter for the feedback already fixed.

### Gaps
- No paper quantifying the loss of sequential vs joint 2-DOF design was found. Ferreres-related work not searched.

## Data-driven feedforward on a fixed robust feedback (Boeren, Oomen)

### Takeaway
Boeren, Oomen, Steinbuch, "Iterative motion feedforward tuning: A data-driven approach based on instrumental variable identification", Control Eng. Practice 37:11-19, 2015, DOI 10.1016/j.conengprac.2014.12.015 (VERIFIED, British Library record).

### Cited Findings
- Bibliographic fields; IV tuning of a parametrized feedforward from finite-task data, unbiased under noise, updated each task — [BL record](https://eld.bl.uk/catalog/100081702064_0x000001); [TU/e](https://research.tue.nl/en/publications/iterative-motion-feedforward-tuning-a-data-driven-approach-based-/)
- Variance-optimal refined IV follow-up, Boeren, Bruijnen, Oomen, Int. J. Control 90(4):746-764, 2017, DOI 10.1080/00207179.2016.1219921 — [T&F](https://informahealthcare.com/doi/full/10.1080/00207179.2016.1219921)
- ACC 2014 precursor DOI 10.1109/ACC.2014.6858833 — [ISC](https://manuscript.isc.ac/Inventory/49/183893.htm)
- Rational feedforward IV tuning, wafer stage, Asian J. Control 2018 — [record](https://ersearch2.cvtisr.sk/vufind/SummonRecord/FETCH-LOGICAL-c3325-4f754ebfb84321ac17d992d15760ee281e98c76d0d1954236cf229c15019ff8a3/Details?lng=en) (volume/DOI UNVERIFIED)

### Inferences
- This line treats the feedback as given and tunes feedforward sequentially from data: the modern practical counterpart of the separation view.

### Gaps
- No robustness guarantee for the tuned feedforward over a plant set was confirmed in these abstracts.
