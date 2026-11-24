"""Q2: taper envelope sweep over T_lag, D1, D2 for every estimator variant and two drive loops (FTP-75 x2 + held release)."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle, itertools
from multiprocessing import Pool
from common import *
if __name__ == '__main__':
    jobs = []
    for dn in ('stock', 'v37like'):
        for vn, vk in VARIANTS.items():
            k = dict(vk); k.update(drive=DRIVES[dn])
            jobs.append(((dn, vn, 'none', 0, 0, 0), k))
            for T, D1, D2 in itertools.product([0.5, 1.0, 2.0, 3.0], [0.05, 0.1, 0.2, 0.3, 0.5], [0.1, 0.3, 0.6]):
                kk = dict(k); kk.update(env='taper', zero_off=True, T_lag=T, D1=D1, D2=D2)
                jobs.append(((dn, vn, 'taper', T, D1, D2), kk))
    with Pool(8) as p:
        res = dict(p.map(job, jobs, chunksize=2))
    pickle.dump(res, open('sweep_env.pkl', 'wb'))
    for k, r in res.items():
        print(row(k, r))
