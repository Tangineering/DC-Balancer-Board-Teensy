"""Non-circular validation: coast-down with the traction VESC released and the helper
active (estimator frozen).  Effective road-load error from M and the encoder only."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import numpy as np
SP = _HERE + '/'
SL = 0.033 / 0.35; K_ROAD = (3.5 / 2242) * SL * 0.5 * 1.28 * 0.351 * 2.323 / SL**2
res = np.load(SP + 'fe_results.npy', allow_pickle=True).item()
for name, r in res.items():
    c = np.array(r['coast'])
    if len(c) < 30:
        continue
    t, v, Ft = c[:, 0], c[:, 1], c[:, 2]
    rows = []
    for M_assumed in (3.5573, 3.5573 * 1.01):
        est = []; tru = []; vs = []
        n = 12   # revs per local fit
        for i in range(0, len(t) - n, n):
            tt, vv = t[i:i + n], v[i:i + n]
            a = np.polyfit(tt - tt.mean(), vv, 1)[0]
            vm = vv.mean()
            est.append(-M_assumed * a - K_ROAD * vm * vm)
            tru.append(Ft[i:i + n].mean()); vs.append(vm)
        est, tru, vs = map(np.array, (est, tru, vs))
        rows.append((M_assumed, est, tru, vs))
    M0, est, tru, vs = rows[0]
    print(f"[{name}] coast {t[-1]-t[0]:.0f}s v {v[0]:.2f}->{v[-1]:.2f} m/s, {len(est)} segments")
    for lo, hi in ((1.5, 2.5), (0.8, 1.5), (0.3, 0.8)):
        k = (vs >= lo) & (vs < hi)
        if k.any():
            print(f"   v {lo}-{hi}: true dF {1000*tru[k].mean():+7.2f} mN, coast-measured {1000*est[k].mean():+7.2f} mN "
                  f"(seg sd {1000*est[k].std():5.2f}), M+1% -> {1000*rows[1][1][k].mean():+7.2f} mN")
