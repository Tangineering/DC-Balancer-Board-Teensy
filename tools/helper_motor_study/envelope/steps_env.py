"""Step battery (0->2.39, 2.39->0.4 brake target, ..., ->0 with the loop held closed) with the taper envelope ON:
activation fraction, braking-energy fraction, and false trips of the 'either' acceleration detector; plus the
FTP-75 detector false-trip check on the v37like drive."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, pickle, itertools
from multiprocessing import Pool
from env_sim2 import run, VARIANTS
from drives import DRIVES
from steps import vstep
def job(a):
    key, kw = a
    r = run(**kw); r.pop('coast'); return key, r
if __name__ == '__main__':
    jobs = []
    for vn in ('adapt_cb', 'static_cold'):
        for dn in ('stock', 'v37like', 'v37slow'):
            for T, D1 in itertools.product([0.5, 1.0, 2.0, 3.0], [0.2, 0.3, 0.4, 0.5]):
                k = dict(VARIANTS[vn]); k.update(drive=DRIVES[dn], tau_th=1e-6, init='warm', vref_fn=vstep,
                    t_end=72.0, t_rel=1e9, zero_hold=True, env='taper', zero_off=True, T_lag=T, D1=D1, D2=0.3,
                    acc_det=(0.02, 5, 'either'))
                jobs.append((('step', vn, dn, T, D1), k))
    for vn in VARIANTS:
        for dn in ('v37like', 'v37slow'):
            k = dict(VARIANTS[vn]); k.update(drive=DRIVES[dn], t_end=760.0, env='taper', zero_off=True,
                T_lag=2.0, D1=0.3, D2=0.3, acc_det=(0.02, 5, 'either'))
            jobs.append((('ftp', vn, dn, 2.0, 0.3), k))
    with Pool(8) as p:
        res = dict(p.map(job, jobs))
    pickle.dump(res, open('steps_env.pkl', 'wb'))
    for k, r in res.items():
        a = r['act']['pre']
        print(f"{str(k):45s} act {100*a['f_time']:5.2f}% of moving, {100*a['f_brake']:5.2f}% of braking KE, {a['t_act']:6.2f} s | acc trip {r['rel']['t_acc']}")
