"""Q1: mechanism comparison, released coast with setpoint held / dropped to zero."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle
from multiprocessing import Pool
from common import *
E = dict(T_lag=2.0, D1=0.3, D2=0.3)
MECH = {
    'none':        dict(),
    'a_clamp':     dict(env='clamp', **E),
    'b_taper':     dict(env='taper', **E),
    'c_cut':       dict(env='cut', **E),
    'a_clamp_z':   dict(env='clamp', zero_off=True, **E),
    'b_taper_z':   dict(env='taper', zero_off=True, **E),
    'c_cut_z':     dict(env='cut', zero_off=True, **E),
    'd_cap85':     dict(cap_frac=0.85),
    'd_cap90':     dict(cap_frac=0.90),
    'd_cap95':     dict(cap_frac=0.95),
    'e_b+d85_z':   dict(env='taper', zero_off=True, cap_frac=0.85, **E),
    'f_vabs':      dict(v_abs=1.2 * 2.39),
    'g_accdet':    dict(acc_det=(0.0, 3)),
    'h_b_z+vabs+acc': dict(env='taper', zero_off=True, v_abs=1.2 * 2.39, acc_det=(0.0, 3), **E),
}
if __name__ == '__main__':
    jobs = []
    for mn, mk in MECH.items():
        for vn, vk in VARIANTS.items():
            for rs in ('hold', 'zero'):
                k = dict(vk); k.update(mk); k.update(rel_sp=rs)
                jobs.append(((mn, vn, rs), k))
    with Pool(8) as p:
        res = dict(p.map(job, jobs))
    pickle.dump(res, open('mech.pkl', 'wb'))
    for k, r in res.items():
        print(row(k, r))
