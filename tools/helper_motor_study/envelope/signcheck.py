"""Q4: traction-current-sign envelope - how often does 'I_cmd <= 0 for > X ms while vh > v_sp' hold in normal FTP tracking?"""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
_os.chdir(_HERE)   # outputs (.pkl/.npy) are written beside this script
import pickle, numpy as np
res = pickle.load(open('base2.pkl', 'rb'))
for n in ('adapt_cb|stock|hold', 'adapt_cbm|stock|hold', 'static_cold|stock|hold', 'adapt_cb|v37like|hold'):
    R = res[n]['rec']; mov = R['v'] > 0.05
    c = (R['I'] <= 0) & (R['vh'] > R['vr']) & mov
    brk = mov & (np.gradient(R['v']) < 0)
    for X in (0.1, 0.2, 0.5, 1.0):
        nX = int(X / 1e-3); run_ = np.zeros_like(c, dtype=int); cnt = 0
        for i, ci in enumerate(c):
            cnt = cnt + 1 if ci else 0; run_[i] = cnt
        f = run_ >= nX
        print(f"{n:26s} X {X:4.1f}s: fires {100*f[mov].mean():5.1f}% of moving time, {100*f[brk].mean():5.1f}% of decelerating time")
