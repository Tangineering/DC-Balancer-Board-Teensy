"""Load-cell helper-force feedback study: case table. Usage: python cases.py [names...]"""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
from lc_sim import run
W = 1e-6
WARM = dict(tau_th=W, init='warm', basis='hat', t_end=700.0)
COLD = dict(basis='cb', t_end=700.0)
RT = 0.025
NOM = dict(rt=RT, fs=6.4, qbits=12, off=0.064, bow=0.01, cog=2e-3, ncog=24, runout=0.002, creep=0.003,
           tau_h=0.002, delay=0.002, dT=30.0, tauT=600.0, mrefl=0.043)
PESS = dict(NOM, qbits=8, off=0.32, bow=0.05, cog=8e-3, ncog=6, runout=0.01, tau_h=0.010, delay=0.010, dT=50.0, tauT=300.0)
PH = 1.0                                   # cogging phase (detent position at stops)
NOMp = dict(NOM, cog_ph=PH); PESSp = dict(PESS, cog_ph=PH)
# load cells (rim-referred).  nominal: 80 SPS / 12 ms, 1 mN noise, +1 % gain, 4.9 mN zero drift (10 K),
# 0.05 % creep, 4 mN cable/cradle play.  pessimistic: 3x drift and creep, 20 mN play, 3x noise, 3 % gain.
LCN = dict(sps=80.0, delay=0.012, noise=0.001, gain=0.010, span_tc=0.0005, zdrift=0.0049, creep=0.0005, hyst=0.004)
LCP = dict(LCN, noise=0.003, gain=0.03, span_tc=0.0015, zdrift=0.0147, creep=0.0015, hyst=0.020)
A = dict(est='meas'); AB = dict(est='meas', loop=True, bw_hz=1.0); B = dict(est='cmd', loop=True, bw_hz=1.0)
def L(*ds):
    o = {}
    for d in ds: o.update(d)
    return o
CASES = {
 'ref_ideal':      (WARM, dict(rt=RT), None),
 'ref_nom':        (WARM, NOMp, None),
 'ref_nom_pw':     (WARM, dict(NOMp, dT=0.0, mhat_cal=True), None),
 'ref_pess':       (WARM, PESSp, None),
 'ref_pess_pw':    (WARM, dict(PESSp, dT=0.0, mhat_cal=True), None),
 'c1_A':           (WARM, NOMp, L(LCN, A)),
 'c2_A_tare':      (WARM, NOMp, L(LCN, A, dict(tare=True))),
 'c2_A_tare_nocog':(WARM, NOMp, L(LCN, A, dict(tare=True, tare_cog=False))),
 'c3_AB':          (WARM, NOMp, L(LCN, AB)),
 'c3_AB_tare':     (WARM, NOMp, L(LCN, AB, dict(tare=True))),
 'c3_AB_tare_nocog':(WARM, NOMp, L(LCN, AB, dict(tare=True, tare_cog=False))),
 'c3_B_only':      (WARM, NOMp, L(LCN, B)),
 'c4_AB_pesscell': (WARM, NOMp, L(LCP, AB)),
 'c4_AB_pesscell_tare': (WARM, NOMp, L(LCP, AB, dict(tare=True, tare_cog=False))),
 'c5_AB_pess':     (WARM, PESSp, L(LCN, AB)),
 'c5_AB_nom_pw':   (WARM, dict(NOMp, dT=0.0), L(LCN, AB)),
 'c5_AB_pess_pw':  (WARM, dict(PESSp, dT=0.0), L(LCN, AB)),
 'c5_AB_pess_pesscell': (WARM, PESSp, L(LCP, AB)),
 'c6_ref_cold':    (COLD, NOMp, None),
 'c6_AB_cold':     (COLD, NOMp, L(LCN, AB)),
 's_AB_3ms':       (WARM, NOMp, L(LCN, AB, dict(sps=320.0, delay=0.003, noise=0.002))),
 's_AB_bw0.3':     (WARM, NOMp, L(LCN, AB, dict(bw_hz=0.3))),
 's_AB_bw3':       (WARM, NOMp, L(LCN, AB, dict(bw_hz=3.0))),
 's_AB_bw10':      (WARM, NOMp, L(LCN, AB, dict(bw_hz=10.0))),
 's_AB_bw10_3ms':  (WARM, NOMp, L(LCN, AB, dict(bw_hz=10.0, sps=320.0, delay=0.003, noise=0.002))),
 's_AB_pess_bw3':  (WARM, PESSp, L(LCN, AB, dict(bw_hz=3.0))),
 's_AB_pess_3ms':  (WARM, PESSp, L(LCN, AB, dict(sps=320.0, delay=0.003, noise=0.002))),
 's_AB_perfectcell': (WARM, NOMp, dict(AB, noise=0.0, gain=0.0, span_tc=0.0, zdrift=0.0, creep=0.0, hyst=0.0, sps=1000.0, delay=0.0005)),
}
CZ = dict(tare_cog=False)   # zero taken without detent torque in the contact (tire retracted)
CASES.update({
 'c1_A_cz':        (WARM, NOMp, L(LCN, A, CZ)),
 'c3_AB_cz':       (WARM, NOMp, L(LCN, AB, CZ)),
 'c4_AB_pesscell_cz': (WARM, NOMp, L(LCP, AB, CZ)),
 'c5_AB_pess_cz':  (WARM, PESSp, L(LCN, AB, CZ)),
 'c5_AB_pess_pesscell_cz': (WARM, PESSp, L(LCP, AB, CZ)),
 'c6_AB_cold_cz':  (COLD, NOMp, L(LCN, AB, CZ)),
 's_AB_3ms_cz':    (WARM, NOMp, L(LCN, AB, CZ, dict(sps=320.0, delay=0.003, noise=0.002))),
 's_AB_bw0.1_cz':  (WARM, NOMp, L(LCN, AB, CZ, dict(bw_hz=0.1))),
 's_AB_bw10_cz':   (WARM, NOMp, L(LCN, AB, CZ, dict(bw_hz=10.0))),
 's_AB_bw30_cz':   (WARM, NOMp, L(LCN, AB, CZ, dict(bw_hz=30.0))),
 's_AB_bw30_3ms_cz': (WARM, NOMp, L(LCN, AB, CZ, dict(bw_hz=30.0, sps=320.0, delay=0.003, noise=0.002))),
 'c2_A_tare_ph3':  (WARM, dict(NOMp, cog_ph=3.0), L(LCN, A, dict(tare=True))),
 'c3_AB_tare_ph0': (WARM, dict(NOMp, cog_ph=0.0), L(LCN, AB, dict(tare=True))),
 'c3_AB_tare_ph2': (WARM, dict(NOMp, cog_ph=2.0), L(LCN, AB, dict(tare=True))),
 'c3_AB_tare_ph3': (WARM, dict(NOMp, cog_ph=3.0), L(LCN, AB, dict(tare=True))),
 'c3_AB_tare_ph4.5': (WARM, dict(NOMp, cog_ph=4.5), L(LCN, AB, dict(tare=True))),
 'c3_AB_ph4.5':    (WARM, dict(NOMp, cog_ph=4.5), L(LCN, AB)),
 'ref_nom_off0':   (dict(WARM, offset_a=0.0), NOMp, None),
 'c3_AB_cz_off0':  (dict(WARM, offset_a=0.0), NOMp, L(LCN, AB, CZ)),
})
def one(name):
    kw, cp, lc = CASES[name]
    t0 = time.time()
    r = run(cp=cp, lc=lc, **kw)
    o = {c: {k: r[c][k] for k in ('mean', 'rms', 'rms_smooth', 'share')} for c in ('c1', 'c2')}
    o['n_tares'] = r['n_tares']; o['trim'] = r['trim']; o['dt'] = time.time() - t0
    o['tare_log'] = r['tare_log'][:3]
    return name, o
if __name__ == '__main__':
    names = sys.argv[1:] or list(CASES)
    with Pool(min(8, len(names))) as p:
        res = dict(p.map(one, names))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results', 'results.json')
    old = json.load(open(out)) if os.path.exists(out) else {}
    old.update(res); json.dump(old, open(out, 'w'), indent=1)
    for n in names:
        o = res[n]
        f = lambda c: f"{1000*o[c]['mean']:+7.1f}/{1000*o[c]['rms']:6.1f}/{1000*o[c]['rms_smooth']:6.1f} {100*o[c]['share']:5.1f}%"
        print(f"{n:24s} c1 {f('c1')}  c2 {f('c2')}  tares {o['n_tares']:2d} trim {1000*o['trim']:+6.1f} mN [{o['dt']:.0f}s]", flush=True)
