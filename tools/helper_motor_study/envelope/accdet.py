"""Accelerating-while-released detector: false trips in normal running vs catch time, known and silent release."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, pickle
from multiprocessing import Pool
from env_sim2 import run, VARIANTS
from common import row
def job(a):
    key, kw = a
    r = run(**kw); r.pop('coast'); return key, r
E = dict(env='taper', zero_off=True, T_lag=2.0, D1=0.3, D2=0.3, v_abs=2.868)
DET = {'none': None, 'rel_0.02x5': (0.02, 5, 'released'), 'eith_0.02x5': (0.02, 5, 'either'),
       'eith_0.05x5': (0.05, 5, 'either'), 'eith_0.0x10': (0.0, 10, 'either')}
if __name__ == '__main__':
    jobs = []
    for dn, d in DET.items():
        for vn, vk in VARIANTS.items():
            for sil in (False, True):
                for rs in ('hold', 'zero'):
                    k = dict(vk); k.update(E); k.update(acc_det=d, silent=sil, rel_sp=rs)
                    jobs.append(((dn, vn, 'silent' if sil else 'known', rs), k))
    with Pool(8) as p:
        res = dict(p.map(job, jobs))
    pickle.dump(res, open('accdet.pkl', 'wb'))
    for k, r in res.items():
        print(row(k, r))
