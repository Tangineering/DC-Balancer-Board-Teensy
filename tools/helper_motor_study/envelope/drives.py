import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
DRIVES = {
    'stock': None,
    'v37like': dict(kp_s=1.0, ki_r=3.0, ff_s=0.0),          # 13 % OS, 1.62 s settle, 0.27 m/s undershoot
    'v37slow': dict(kp_s=0.8, ki_r=3.0, ff_s=0.0, tau_v=0.05),
    'slow2x': dict(kp_s=0.5, ki_r=1.3, ff_s=0.0, tau_v=0.05),
}
