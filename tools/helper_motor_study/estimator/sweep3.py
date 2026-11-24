import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import sys
from friction_est_sim import run
W = 1e-6
cases = {
    'pre-warmed, warm init, cb':      dict(tau_th=W, init='warm'),
    'pre-warmed, warm init, hat':     dict(tau_th=W, init='warm', basis='hat'),
    'pre-warmed, warm init, hat, 30s':dict(tau_th=W, init='warm', basis='hat', t_mem=30.0),
    'cold start, hat, mem 60':        dict(basis='hat'),
    'cold start, hat, mem 20':        dict(basis='hat', t_mem=20.0),
    'pre-warmed, hat, offset 0':      dict(tau_th=W, init='warm', basis='hat', offset_a=0.0),
    'pre-warmed, hat, no pos ripple': dict(tau_th=W, init='warm', basis='hat', fpos=0.0),
}
for name, kw in cases.items():
    k = dict(basis='cb', t_end=700.0); k.update(kw)
    r = run(**k)
    print(f"{name:34s} c1 {1000*r['c1']['mean']:+7.1f}/{1000*r['c1']['rms']:6.1f}  "
          f"c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} mN  share1 {100*r['c1']['share']:5.1f}% share2 {100*r['c2']['share']:5.1f}%", flush=True)
