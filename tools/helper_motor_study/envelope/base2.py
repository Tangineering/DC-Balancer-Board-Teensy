import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, time, pickle
from multiprocessing import Pool
from env_sim import run, VARIANTS
from drives import DRIVES
def job(a):
    name, kw = a
    r = run(**kw, record=True, t_end=700.0, t_rel=700.0); r.pop('coast')
    for k in list(r['rec']):   # decimate nothing; keep float32
        r['rec'][k] = r['rec'][k].astype('float32')
    return name, r
if __name__ == '__main__':
    jobs = []
    for dn, d in DRIVES.items():
        for vn, vk in VARIANTS.items():
            k = dict(vk); k.update(drive=d)
            jobs.append((f'{vn}|{dn}|hold', k))
    with Pool(8) as p:
        res = dict(p.map(job, jobs))
    for n, r in res.items():
        print(f"{n:28s} c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} mN sh2 {100*r['c2']['share']:5.1f}%")
    pickle.dump(res, open('base2.pkl', 'wb'))
