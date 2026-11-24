import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
import sys, time, json
from clearpath_helper_sim import run
W = 1e-6
WARM = dict(tau_th=W, init='warm', basis='hat', t_end=700.0)
COLD = dict(basis='cb', t_end=700.0)
RT = 0.025
# 'nominal' ClearPath assumptions (all unpublished -> assumed): 12-bit command, offset 1 % FS,
# bow 1 % FS, cogging 2 mNm @ 24/rev, runout 0.2 %, creep 0.3 %, 2 ms delay + 2 ms lag, +30 K heating
NOM = dict(rt=RT, fs=6.4, qbits=12, off=0.064, bow=0.01, cog=2e-3, ncog=24, runout=0.002, creep=0.003,
           tau_h=0.002, delay=0.002, dT=30.0, tauT=600.0, mrefl=0.043)
PESS = dict(NOM, qbits=8, off=0.32, bow=0.05, cog=8e-3, ncog=6, runout=0.01, tau_h=0.010, delay=0.010, dT=50.0, tauT=300.0)
cases = [
 ('warm hat: original 5 ms model', WARM, None),
 ('warm hat: cp ideal (5 ms lag)', WARM, dict(rt=RT)),
 ('warm hat: quant 8 bit only', WARM, dict(rt=RT, qbits=8)),
 ('warm hat: offset 0.32 N only', WARM, dict(rt=RT, off=0.32)),
 ('warm hat: bow 5% FS only', WARM, dict(rt=RT, bow=0.05)),
 ('warm hat: cog 8 mNm n=6 only', WARM, dict(rt=RT, cog=8e-3, ncog=6)),
 ('warm hat: runout 1% only', WARM, dict(rt=RT, runout=0.01)),
 ('warm hat: delay 10+lag 10 ms', WARM, dict(rt=RT, delay=0.010, tau_h=0.010)),
 ('warm hat: heating 50 K/300 s', WARM, dict(rt=RT, dT=50.0, tauT=300.0)),
 ('warm hat: m_refl 43 g, Mhat not cal', WARM, dict(rt=RT, mrefl=0.043)),
 ('warm hat: m_refl 43 g, Mhat cal', WARM, dict(rt=RT, mrefl=0.043, mhat_cal=True)),
 ('warm hat: NOMINAL ClearPath', WARM, NOM),
 ('warm hat: NOMINAL, Mhat cal', WARM, dict(NOM, mhat_cal=True)),
 ('warm hat: PESSIMISTIC ClearPath', WARM, PESS),
 ('warm hat: NOMINAL, VESC off 0', dict(WARM, offset_a=0.0), dict(NOM, mhat_cal=True)),
 ('warm hat: NOMINAL, helper pre-warmed (dT=0)', WARM, dict(NOM, dT=0.0, mhat_cal=True)),
 ('warm hat: NOMINAL, t_mem 30 s', dict(WARM, t_mem=30.0), dict(NOM, mhat_cal=True)),
 ('warm hat: PESSIMISTIC, dT=0', WARM, dict(PESS, dT=0.0, mhat_cal=True)),
 ('cold cb: original 5 ms model', COLD, None),
 ('cold cb: NOMINAL ClearPath', COLD, NOM),
 ('cold cb: PESSIMISTIC ClearPath', COLD, PESS),
 ('cold hat: NOMINAL ClearPath', dict(COLD, basis='hat'), NOM),
 ('cold hat: original 5 ms model', dict(COLD, basis='hat'), None),
]
sel = sys.argv[1:] 
for i, (name, kw, cp) in enumerate(cases):
    if sel and str(i) not in sel: continue
    t0 = time.time()
    r = run(cp=cp, **kw)
    print(f"{i:2d} {name:38s} c1 {1000*r['c1']['mean']:+7.1f}/{1000*r['c1']['rms']:6.1f}/{1000*r['c1']['rms_smooth']:6.1f}  "
          f"c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f}/{1000*r['c2']['rms_smooth']:6.1f} mN  "
          f"share1 {100*r['c1']['share']:5.1f}% share2 {100*r['c2']['share']:5.1f}%  [{time.time()-t0:.0f}s]", flush=True)
