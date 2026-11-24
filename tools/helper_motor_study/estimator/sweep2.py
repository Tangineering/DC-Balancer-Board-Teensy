import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys
from friction_est_sim import run
W = 1e-6   # tau_th ~ 0: rig already warm (pre-warmed before the run)
cases = {
    'drift, mem 20 s':                 dict(t_mem=20.0),
    'drift, mem 120 s':                dict(t_mem=120.0),
    'pre-warmed, all errors, cb':      dict(tau_th=W),
    'pre-warmed, all errors, cbm':     dict(tau_th=W, basis='cbm'),
    'pre-warmed, no errors, cbm':      dict(tau_th=W, basis='cbm', errors=False, fpos=0.0, ripple_rel=0.0),
    'pre-warmed, no err, mu0, cb':     dict(tau_th=W, errors=False, mu=0.0, fpos=0.0, ripple_rel=0.0),
    'pre-warmed, all err, VESC off 0.1A': dict(tau_th=W, offset_a=0.10),
    'pre-warmed, all err, KF err 10%': dict(tau_th=W, kf_err=0.10),
}
for name, kw in cases.items():
    k = dict(basis='cb', t_end=700.0); k.update(kw)
    r = run(**k)
    th = ' '.join(f"{a}={b:.4f}" for a, b in r['theta'].items())
    print(f"{name:36s} c1 {1000*r['c1']['mean']:+7.1f}/{1000*r['c1']['rms']:6.1f}  "
          f"c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} mN  E+ {r['c2']['Ep']:5.1f} E- {r['c2']['En']:6.1f} share2 {100*r['c2']['share']:5.1f}%  {th}", flush=True)
