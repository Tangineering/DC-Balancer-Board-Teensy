import numpy as np, glob, os
ROOT = "C:/Life Ops/School/Thesis/DC-Balancer-Board-Teensy/logs"
LOGS = {
    "RL0244": "plan_fw39-bench_20261202_134354/05_ripple-ff_*",
    "RL0264": "plan_fw39-bench_20261202_165139/05_ripple-ff_*",
    "RL0265": "plan_fw39-bench_20261202_165139/06_ripple-fb_*",
    "RL0245": "plan_fw39-bench_20261202_134354/06_ripple-fb_*",
    "RL0261": "plan_fw39-ffoff_20261202_145223/01_ripple-ffoff_*",
    "RL0269": "plan_fw39-bench_20261202_173610/05_ripple-ff_*",
    "RL0271": "plan_fw39-bench_20261202_173610/06_ripple-fb_20261202_175050",
    "RL0246": "plan_fw39-bench_20261202_134354/07_ftp75-ff_*",
    "RL0266": "plan_fw39-bench_20261202_165139/07_ftp75-ff_*",
    "RL0272": "plan_fw39-bench_20261202_173610/07_ftp75-ff_*",
    "RL0232":"plan_fw39-bench_20261201_203437/05_ripple-ff_*",
    "RL0233": "plan_fw39-bench_20261201_203437/06_ripple-fb_*",
}
_cache = {}
def load(name):
    if name in _cache: return _cache[name]
    d = glob.glob(os.path.join(ROOT, LOGS[name]))[0]
    f = os.path.join(d, name, name + ".csv")
    npy = os.path.join(os.path.dirname(__file__), name + ".npz")
    if os.path.exists(npy):
        z = np.load(npy, allow_pickle=True); cols = list(z["cols"]); a = z["a"]
    else:
        with open(f) as fh: cols = fh.readline().strip().split(",")
        a = np.genfromtxt(f, delimiter=",", skip_header=1, filling_values=np.nan)
        np.savez(npy, a=a, cols=np.array(cols))
    D = {c: a[:, i] for i, c in enumerate(cols)}
    t = D["t_us"].astype(np.int64)
    t = np.unwrap(t, period=2**32) if np.any(np.diff(t) < 0) else t
    D["t"] = (t - t[0]) / 1e6
    D["dir"] = d
    _cache[name] = D
    return D
