import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
import sys, pickle
from env_sim import run, VARIANTS
from drives import DRIVES
def job(a):
    key, kw = a
    r = run(**kw); r.pop('coast')
    return key, r
def row(key, r):
    a = r['act']['pre']; rl = r['rel']
    ts = '-' if rl['t_stop'] is None else f"{rl['t_stop']-760:5.0f}"
    return (f"{str(key):60s} c2 {1000*r['c2']['mean']:+7.1f}/{1000*r['c2']['rms']:6.1f} sh2 {100*r['c2']['share']:5.1f}% "
            f"act t {100*a['f_time']:5.2f}% brk {100*a['f_brake']:5.2f}% cap {100*a['f_cap']:5.1f}% | "
            f"rel vmax {rl['vmax']:6.2f} vend {rl['v_end']:5.2f} tstop {ts} tacc {rl['t_acc']}")
