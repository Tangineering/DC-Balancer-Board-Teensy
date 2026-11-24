import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, time, pickle
from multiprocessing import Pool
from env_sim import run, VARIANTS
def job(a):
    name, kw = a
    t0 = time.time(); r = run(**kw, record=True); r.pop('coast')
    return name, r, time.time() - t0
if __name__ == '__main__':
    jobs = []
    for vn, vk in VARIANTS.items():
        for rs in ('hold', 'zero'):
            k = dict(vk); k.update(rel_sp=rs)
            jobs.append((f'{vn}|{rs}', k))
    with Pool(8) as p:
        res = dict((n, r) for n, r, _ in p.map(job, jobs))
    for n, r in res.items():
        print(f"{n:20s} c1 {1000*r['c1']['mean']:+7.1f}/{1000*r['c1']['rms']:6.1f} c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} mN sh2 {100*r['c2']['share']:5.1f}% "
              f"rel vmax {r['rel']['vmax']:6.2f} vend {r['rel']['v_end']:6.2f} tstop {r['rel']['t_stop']}  F^(2.39)={r['fhat'][2.39]:.3f} F^(0.3)={r['fhat'][0.3]:.3f}")
    pickle.dump(res, open('base.pkl', 'wb'))
