"""Step-setpoint battery (region-step profiles like Y/W/T): offline envelope margins vs T_lag."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, pickle, numpy as np
from multiprocessing import Pool
from scipy.ndimage import maximum_filter1d
from env_sim import run, VARIANTS
from drives import DRIVES
SEQ = [(0, 0.0), (3, 2.39), (13, 0.4), (21, 1.2), (29, 2.0), (36, 0.0), (44, 1.0), (50, 2.39), (58, 1.6), (64, 0.0), (72, 0.0)]
def vstep(t):
    v = 0.0
    for t0, vv in SEQ:
        if t >= t0: v = vv
    return v, 0.0
def job(a):
    vn, dn = a
    k = dict(VARIANTS[vn]); k.update(drive=DRIVES[dn], tau_th=1e-6, init='warm')
    r = run(**k, zero_hold=True, vref_fn=vstep, t_end=72.0, t_rel=1e9, record=True)
    return (vn, dn), r['rec']
def mx(vr, T):
    n = int(round(T / 1e-3)) + 1
    return vr if n <= 1 else maximum_filter1d(vr, size=n, origin=(n - 1) // 2, mode='nearest')
if __name__ == '__main__':
    jobs = [(vn, dn) for vn in ('adapt_cb', 'static_cold') for dn in DRIVES]
    with Pool(8) as p:
        res = dict(p.map(job, jobs))
    pickle.dump(res, open('steps.pkl', 'wb'))
    Ts = [0.5, 1.0, 1.5, 2.0, 3.0, 4.0]
    print('max(vh - max_T v_sp) over moving samples [m/s]; Z = seconds moving with max_T v_sp == 0 (max v there)')
    for (vn, dn), R in res.items():
        mov = R['v'] > 0.05
        row = []
        for T in Ts:
            m = mx(R['vr'], T); e = (R['vh'] - m)[mov]; z = (m <= 0) & mov
            row.append(f"T{T}: {e.max():+.3f} Z{z.sum()/1000:.2f}({R['v'][z].max() if z.any() else 0:.2f})")
        print(f"{vn:11s} {dn:8s} " + '  '.join(row))
