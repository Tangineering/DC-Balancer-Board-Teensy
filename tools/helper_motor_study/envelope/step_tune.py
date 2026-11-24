"""Step harness for the drive-loop stand-in: 0->2 m/s at t=1 s, 2->0.4 m/s at t=11 s (ref plant = M + k v^2)."""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys, itertools, numpy as np
from env_sim import run
def vstep(t):
    if t < 1.0: return 0.0, 0.0
    if t < 11.0: return 2.0, 0.0
    return 0.4, 0.0
def metrics(drive, ref=True, **kw):
    r = run(ref=ref, t_end=21.0, t_rel=1e9, vref_fn=vstep, drive=drive, record=True, helper_on=False, **kw)
    R = r['rec']; t, v = R['t'], R['v']
    up = (t >= 1) & (t < 11); dn = t >= 11
    os_ = (v[up].max() - 2.0) / 2.0
    bad = np.where(up & (np.abs(v - 2.0) > 0.04))[0]
    ts = t[bad[-1]] - 1.0 if len(bad) else 0.0
    us = 0.4 - v[dn].min()
    return os_, ts, us
if __name__ == '__main__':
    print('stock', metrics(None))
    print('stock ff0', metrics(dict(ff_s=0.0)))
    import sys as _s
    if len(_s.argv) < 2: raise SystemExit
    best = []
    for kp, ki, tv in itertools.product([0.4, 0.6, 0.8, 1.0, 1.3], [0.8, 1.3, 2.0, 3.0, 4.0], [0.0, 0.05, 0.1, 0.15]):
        o, s, u = metrics(dict(kp_s=kp, ki_r=ki, ff_s=0.0, tau_v=tv))
        best.append(((o - 0.116)**2 / 0.02**2 + (s - 1.62)**2 / 0.2**2, kp, ki, tv, o, s, u))
    best.sort()
    for b in best[:10]:
        print('kp %.2f ki %.2f tau_v %.2f -> OS %.1f%% settle %.2f s undershoot %.3f m/s' % (b[1], b[2], b[3], 100*b[4], b[5], b[6]))
    from drives import DRIVES
    for n, d in DRIVES.items():
        print(n, ['%.3f' % x for x in metrics(d)])
