import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cases as C
Z = dict(noise=0.0, gain=0.0, span_tc=0.0, zdrift=0.0, creep=0.0, hyst=0.0)
AB = C.AB; LCN = C.LCN
C.CASES.update({
 'd_gain3':  (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(gain=0.03, span_tc=0.0015))),
 'd_drift':  (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(zdrift=0.0147))),
 'd_creep':  (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(creep=0.0015))),
 'd_hyst20': (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(hyst=0.020))),
 'd_noise3': (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(noise=0.003))),
 'd_zero':   (C.WARM, C.NOMp, C.L(LCN, AB, Z)),
 'd_pess_cog_nom': (C.WARM, dict(C.PESSp, cog=2e-3, ncog=24), C.L(LCN, AB)),
 'd_pess_q12':     (C.WARM, dict(C.PESSp, qbits=12), C.L(LCN, AB)),
 'd_pess_offbow_nom': (C.WARM, dict(C.PESSp, off=0.064, bow=0.01), C.L(LCN, AB)),
 'd_pess_runout_nom': (C.WARM, dict(C.PESSp, runout=0.002), C.L(LCN, AB)),
 'd_pess_cog_nom_ref': (C.WARM, dict(C.PESSp, cog=2e-3, ncog=24), None),
 'd_drift_tare':  (C.WARM, C.NOMp, C.L(LCN, AB, Z, dict(zdrift=0.0147, tare=True, tare_cog=False))),
 'd_A_tare_nocog_zero': (C.WARM, C.NOMp, C.L(LCN, C.A, Z, dict(tare=True, tare_cog=False))),
 'd_AB_tmem30': (dict(C.WARM, t_mem=30.0), C.NOMp, C.L(LCN, AB)),
 'd_AB_off0':   (dict(C.WARM, offset_a=0.0), C.NOMp, C.L(LCN, AB)),
 'd_ideal_off0': (dict(C.WARM, offset_a=0.0), dict(rt=C.RT), None),
})
C.CASES.update({
 'p_Bonly': (C.WARM, C.PESSp, C.L(C.LCN, C.B)),
 'p_perfcell': (C.WARM, C.PESSp, C.L(C.AB, Z, dict(sps=1000.0, delay=0.0005))),
 'p_cog8_n24': (C.WARM, dict(C.PESSp, ncog=24), C.L(C.LCN, C.AB)),
 'p_noloop_meas_perf': (C.WARM, dict(C.PESSp, off=0.0, bow=0.0, dT=0.0), C.L(C.A, Z, dict(sps=1000.0, delay=0.0005))),
 'p_ref_offbow0': (C.WARM, dict(C.PESSp, off=0.0, bow=0.0, dT=0.0), None),
 'p_AB_lag_nom': (C.WARM, dict(C.PESSp, tau_h=0.002, delay=0.002), C.L(C.LCN, C.AB)),
})
PB = dict(C.PESSp, off=0.0, bow=0.0, dT=0.0); PC = C.L(C.A, Z, dict(sps=1000.0, delay=0.0005))
C.CASES.update({
 'q_cog0': (C.WARM, dict(PB, cog=0.0), PC),
 'q_q12': (C.WARM, dict(PB, qbits=12), PC),
 'q_run0': (C.WARM, dict(PB, runout=0.0), PC),
 'q_lagnom': (C.WARM, dict(PB, tau_h=0.002, delay=0.002), PC),
 'q_nom_A_perf': (C.WARM, dict(C.NOMp, off=0.0, bow=0.0, dT=0.0), PC),
 'q_all0': (C.WARM, dict(PB, cog=0.0, qbits=None, runout=0.0, tau_h=0.002, delay=0.0), PC),
})
if __name__ == '__main__':
    from multiprocessing import Pool
    names = sys.argv[1:]
    with Pool(min(8, len(names))) as p:
        res = dict(p.map(C.one, names))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results', 'results.json')
    old = json.load(open(out)) if os.path.exists(out) else {}
    old.update(res); json.dump(old, open(out, 'w'), indent=1)
    for n in names:
        o = res[n]
        f = lambda c: f"{1000*o[c]['mean']:+7.1f}/{1000*o[c]['rms']:6.1f}/{1000*o[c]['rms_smooth']:6.1f} {100*o[c]['share']:5.1f}%"
        print(f"{n:24s} c1 {f('c1')}  c2 {f('c2')}  tares {o['n_tares']:2d} trim {1000*o['trim']:+6.1f}", flush=True)
