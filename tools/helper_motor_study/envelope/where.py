import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle, numpy as np
res = pickle.load(open('base2.pkl', 'rb'))
for n in ('adapt_cb|stock|hold', 'adapt_cb|slow2x|hold', 'static_cold|v37like|hold'):
    R = res[n]['rec']; e = R['vh'] - R['vr']; mov = R['v'] > 0.05
    e = np.where(mov, e, -9)
    idx = np.argsort(e)[::-1]
    shown = []
    for i in idx:
        if all(abs(i - j) > 3000 for j in shown):
            shown.append(i)
            print(f"{n}: t {R['t'][i]:7.2f} e {e[i]:+.3f} vr {R['vr'][i]:.3f} v {R['v'][i]:.3f} I {R['I'][i]:+.2f}  vr(t-1s) {R['vr'][i-1000]:.3f} vr(t+1s) {R['vr'][i+1000]:.3f}")
        if len(shown) == 4: break
