"""Q4 analytic creep equilibrium inside the taper band (released, setpoint held), warm truth, helper gain gh."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle, math, numpy as np
from scipy.optimize import brentq
K = 0.0086394; gh = 1.05
res = pickle.load(open('mech.pkl', 'rb'))
sh = lambda v: 1.45 + 1.18 * math.sqrt(v)
KN = [0.25, 0.6, 1.0, 1.5, 2.0, 2.4]
def fh(th, v):
    if 'h0' in th:
        vv = min(max(v, KN[0]), KN[-1]); h = [th[f'h{i}'] for i in range(6)]
        return float(np.interp(vv, KN, h))
    return th['c'] + th['b'] * v
venv = 2.39 + 0.3
for D2 in (0.1, 0.3, 0.6):
    for vn in ('adapt_cb', 'adapt_cbm', 'static_warm', 'static_cold', 'hat_prewarm'):
        th = res[('none', vn, 'hold')]['theta']
        net = lambda v, tp: gh * (tp * fh(th, v) - K * v * v) - 0.9 * sh(v)
        d_env = net(venv, 1.0)
        if d_env <= 0:
            print(f"D2 {D2}: {vn:12s} excess at v_env {1000*d_env:+6.0f} mN -> no creep, coasts below v_env"); continue
        f = lambda v: net(v, min(1, max(0, (venv + D2 - v) / D2)))
        vs = brentq(f, venv, venv + D2)
        frac = (vs - venv) / D2
        # clamp equilibrium: gh*Fhat(venv) - gh k v^2 - F_true(v) = 0
        g = lambda v: gh * (fh(th, venv) - K * v * v) - 0.9 * sh(v)
        vc = brentq(g, venv, 60)
        print(f"D2 {D2}: {vn:12s} excess at v_env {1000*d_env:+6.0f} mN -> taper creep v* {vs:.3f} ({100*frac:4.1f} % into band; formula {100*d_env/(gh*fh(th,venv)):4.1f} %), clamp terminal {vc:.2f}")
