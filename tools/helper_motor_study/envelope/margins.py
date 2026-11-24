"""Offline envelope margins from recorded no-envelope runs: e_T(t) = vh - max(v_sp over [t-T,t])."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, pickle, numpy as np
from scipy.ndimage import maximum_filter1d
fn = sys.argv[1] if len(sys.argv) > 1 else 'base.pkl'
res = pickle.load(open(fn, 'rb'))
Ts = [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0]
def mx(vr, T):
    n = int(round(T / 1e-3)) + 1
    if n <= 1: return vr
    # trailing window: origin shifts the window to [i-n+1, i]
    return maximum_filter1d(vr, size=n, origin=(n - 1) // 2, mode='nearest')
for name, r in res.items():
    if not name.endswith('hold'): continue
    R = r['rec']; t, v, vh, vr = R['t'], R['v'], R['vh'], R['vr']
    mov = v > 0.05
    print(f"[{name}] moving {mov.sum()/1000:.0f} s, max(vh - vr) raw {np.max((vh-vr)[mov]):.3f}")
    for T in Ts:
        e = vh - mx(vr, T)
        em = e[mov]
        z = (mx(vr, T) <= 0) & mov
        print(f"   T {T:4.2f}: max e {em.max():+.3f}  p99.9 {np.percentile(em,99.9):+.3f} p99 {np.percentile(em,99):+.3f} | "
              f"moving with maxsp==0: {z.sum()/1000:6.2f} s (max v there {v[z].max() if z.any() else 0:.3f})")
