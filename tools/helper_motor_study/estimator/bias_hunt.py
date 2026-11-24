import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys
from friction_est_sim import run
base = dict(basis='cb', errors=False, t_end=700.0)
cases = {
    'clean (mu0, fpos0, ripple0)': dict(mu=0.0, fpos=0.0, ripple_rel=0.0),
    '+ ripple 1.3%':               dict(mu=0.0, fpos=0.0),
    '+ fpos 0.1 N':                dict(mu=0.0, ripple_rel=0.0),
    '+ mesh 0.05 (cb basis)':      dict(fpos=0.0, ripple_rel=0.0),
    '+ mesh 0.05 (cbm basis)':     dict(fpos=0.0, ripple_rel=0.0, basis='cbm'),
    'clean, no thermal drift':     dict(mu=0.0, fpos=0.0, ripple_rel=0.0, tau_th=1e-6),
}
args = sys.argv[1:]
for name, kw in cases.items():
    if args and not any(a in name for a in args):
        continue
    k = dict(base); k.update(kw)
    r = run(**k)
    th = ' '.join(f"{a}={b:.4f}" for a, b in r['theta'].items())
    print(f"{name:30s} c1 {1000*r['c1']['mean']:+7.1f}/{1000*r['c1']['rms']:6.1f}  "
          f"c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} mN  share2 {100*r['c2']['share']:5.1f}%  {th}", flush=True)
