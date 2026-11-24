import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle, collections
res = pickle.load(open('sweep_env.pkl', 'rb'))
base = {(d, v): r for (d, v, m, *_), r in res.items() if m == 'none'}
# per (drive, T, D1, D2): max over variants of activation; worst coast; delta c2
rows = collections.defaultdict(list)
for (d, v, m, T, D1, D2), r in res.items():
    if m == 'none': continue
    b = base[(d, v)]; a = r['act']['pre']
    rows[(d, T, D1, D2)].append((v, a['f_time'], a['f_brake'], 1000*(r['c2']['mean']-b['c2']['mean']), 1000*(r['c2']['rms']-b['c2']['rms']),
                                 100*(r['c2']['share']-b['c2']['share']), r['rel']['vmax'], r['rel']['v_end']))
print('drive    T   D1   D2 | max act%time  max act%brake | max|dc2 mean| max|dc2 rms| max|dshare| pp | worst vmax  worst vend (5 variants)')
for k in sorted(rows):
    L = rows[k]
    print(f"{k[0]:8s} {k[1]:3.1f} {k[2]:4.2f} {k[3]:4.1f} | {100*max(x[1] for x in L):7.3f}  {100*max(x[2] for x in L):7.3f} | "
          f"{max(abs(x[3]) for x in L):7.2f} {max(abs(x[4]) for x in L):7.2f} {max(abs(x[5]) for x in L):6.2f} | {max(x[6] for x in L):5.2f} {max(x[7] for x in L):5.2f}")
print()
for (d, v), b in base.items():
    print(f"base {d:8s} {v:12s} c2 {1000*b['c2']['mean']:+7.1f}/{1000*b['c2']['rms']:6.1f} share {100*b['c2']['share']:5.1f}% vmax {b['rel']['vmax']:.2f}")
