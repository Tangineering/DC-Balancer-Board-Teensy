#!/usr/bin/env python3
"""
purge_events.py - extract H-20 fuel-cell purge-cycle events from Pi rosbags and
Siglent SDS1104X-E measurement-logger (.mat, "MSLG") captures.

Two event classes are extracted from V_fc:

  D (deep dip)   V_fc < DEEP_FRAC x local baseline. The ~1-2 V, ~100-150 ms
                 event every ~10.34 s that the project has called "the purge".
  S (shallow sag) V_fc sits SAG_MIN_V..SAG_MAX_V below the baseline for at
                 least SAG_MIN_S, with no deep sample. Extracted ONLY where the
                 FC current is idle (|I_fc| < IDLE_I_A over the window), because
                 under load a sag of the same size is indistinguishable from a
                 load step. In the bags it falls ~5.2 s after each D event.

Which event is the anode purge valve and which is the controller's
short-circuit is NOT established (docs/fc_purge_characterization.md section 2).

Output: one CSV row per event (--csv), one summary row per source on stdout.

Usage (miniforge python; needs mcap-ros2-support, numpy, scipy):
    python purge_events.py ../../logs/rosbags/rosbag_* \
        --mslg ../../logs/rosbags/fuel_cell_v_plots/mslg0002.mat \
        --csv ../../docs/fc_purge_events.csv

Bag times are Pi receive time (s from the first message); telemetry is
47.62 Hz with one exact repeat in 21 rows (bag-conventions.md item 20), so
exact repeats are removed and every duration carries +/- one sample (21 ms)
per edge. MSLG times are the logger's 0.1 s grid; the logged quantity is the
scope's per-acquisition Mean measurement, not a raw sample.
"""

import argparse
import csv
import os
import sys

import numpy as np
from scipy.ndimage import median_filter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEEP_FRAC = 0.5      # deep dip: V_fc below this fraction of the baseline
SAG_MIN_V = 0.3      # shallow sag depth window below baseline, V
SAG_MAX_V = 2.5
SAG_MIN_S = 0.2      # minimum sag duration, s
IDLE_I_A = 0.03      # |I_fc| bound for an idle window, A (INA253A1 zero error
                     # is up to 0.1 A per channel; 0.03 A is a quiet-reading test)
BASE_WIN_S = 2.0     # rolling-median baseline window, s
H20_MIN_V = 9.0      # baseline median above this = H-20 on the FC port
                     # (bench-supply sessions sit flat at ~8.3-8.6 V)

FIELDS = ["source", "kind", "cls", "t_on_s", "dur_s", "dur_lo_s", "dur_hi_s",
          "n_samp", "v_base", "v_min", "depth_v", "dt_prev_same_s",
          "dt_from_prev_D_s", "i_fc_pre", "i_fc_during", "i_batt_during",
          "v_bus_min", "post_rise_v", "idle", "state_bits"]


def _groups(idx):
    if idx.size == 0:
        return []
    return np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)


def _mean(x):
    return float(np.mean(x)) if np.size(x) else float("nan")


def extract(src, kind, t, vfc, ifc=None, ibt=None, vbus=None, sw=None):
    """Return a list of event dicts from one V_fc record."""
    n = len(t)
    if n < 10:
        return []
    dt = float(np.median(np.diff(t)))
    win = max(3, int(round(BASE_WIN_S / dt)) | 1)
    base = median_filter(vfc, size=win, mode="nearest")
    nan = np.full(n, np.nan)
    ifc = nan if ifc is None else ifc
    ibt = nan if ibt is None else ibt
    vbus = nan if vbus is None else vbus

    ev = []
    deep = vfc < DEEP_FRAC * base
    for g in _groups(np.where(deep)[0]):
        i0, i1 = g[0], g[-1]
        pre = (t >= t[i0] - 0.3) & (t < t[i0] - 0.05)
        post = (t > t[i1] + 0.1) & (t < t[i1] + 1.0)
        near = (t >= t[i0] - 0.2) & (t <= t[i1] + 0.2)
        ev.append(dict(cls="D", i0=i0, i1=i1, v_base=float(base[max(i0 - 1, 0)]),
                       v_min=float(vfc[g].min()),
                       i_fc_pre=_mean(ifc[pre]), i_fc_during=_mean(ifc[g]),
                       i_batt_during=_mean(ibt[g]),
                       v_bus_min=float(np.nanmin(vbus[near])) if np.any(np.isfinite(vbus[near])) else float("nan"),
                       post_rise_v=(float(vfc[post].max() - base[max(i0 - 1, 0)]) if post.any() else float("nan")),
                       idle=bool(np.all(np.abs(ifc[pre]) < IDLE_I_A)) if np.all(np.isfinite(ifc[pre])) and pre.any() else None))

    drop = base - vfc
    sag = (drop >= SAG_MIN_V) & (drop <= SAG_MAX_V) & ~deep
    for g in _groups(np.where(sag)[0]):
        i0, i1 = g[0], g[-1]
        if t[i1] - t[i0] + dt < SAG_MIN_S:
            continue
        w = (t >= t[i0] - 0.3) & (t <= t[i1] + 0.3)
        if np.any(deep[w]):
            continue
        idle = bool(np.all(np.abs(ifc[w]) < IDLE_I_A)) if np.all(np.isfinite(ifc[w])) else None
        if idle is False:
            continue
        ev.append(dict(cls="S", i0=i0, i1=i1, v_base=float(base[max(i0 - 1, 0)]),
                       v_min=float(vfc[g].min()), i_fc_pre=float("nan"),
                       i_fc_during=_mean(ifc[g]), i_batt_during=_mean(ibt[g]),
                       v_bus_min=float(np.nanmin(vbus[g])) if np.any(np.isfinite(vbus[g])) else float("nan"),
                       post_rise_v=float("nan"), idle=idle))

    ev.sort(key=lambda e: e["i0"])
    last = {"D": None, "S": None}
    out = []
    for e in ev:
        i0, i1 = e.pop("i0"), e.pop("i1")
        ns = i1 - i0 + 1
        ton = float(t[i0])
        e.update(source=src, kind=kind, t_on_s=ton, n_samp=ns, dur_s=ns * dt,
                 dur_lo_s=max(ns - 1, 0) * dt, dur_hi_s=(ns + 1) * dt,
                 depth_v=e["v_base"] - e["v_min"],
                 dt_prev_same_s=(ton - last[e["cls"]]) if last[e["cls"]] is not None else float("nan"),
                 dt_from_prev_D_s=(ton - last["D"]) if last["D"] is not None else float("nan"),
                 state_bits=(int(sw[i0]) if sw is not None else ""))
        last[e["cls"]] = ton
        out.append(e)
    return out, float(np.median(base)), dt


def from_bag(path):
    from scout_bags import load_bag, VS
    b = load_bag(path)
    t, v = b["vs_t"], b["vs"]
    if len(t) == 0:
        return os.path.basename(os.path.normpath(path)), [], float("nan"), float("nan")
    keep = np.r_[True, np.any(np.diff(v, axis=0) != 0, axis=1)]
    t, v = t[keep], v[keep]
    c = lambda name: v[:, VS.index(name)]
    name = os.path.basename(os.path.normpath(path))
    ev, base, dt = extract(name, "bag", t, c("V_fc"), c("I_fc"), c("I_batt"),
                           c("V_bus"), c("switch_state").astype(int))
    return name, ev, base, dt


def from_mslg(path, trace="trace1Value"):
    import scipy.io as sio
    d = sio.loadmat(path)
    d = {k.split("\x00")[0].strip(): val for k, val in d.items()}
    t = np.asarray(d["time"], float).ravel()
    v = np.asarray(d[trace], float).ravel()
    ok = np.isfinite(v)
    name = os.path.basename(path)
    ev, base, dt = extract(name, "mslg", t[ok], v[ok])
    return name, ev, base, dt


def from_blg_csv(path):
    """Decoded bench log (logs/<RUN>/<RUN>.csv from tools/benchlog_analysis)."""
    with open(path) as fh:
        hdr = fh.readline().strip().split(",")
    want = ["t_us", "V_fc", "I_fc", "I_batt", "V_bus"]
    cols = [hdr.index(c) if c in hdr else None for c in want]
    a = np.genfromtxt(path, delimiter=",", skip_header=1,
                      usecols=[c for c in cols if c is not None])
    get = {}
    j = 0
    for c, n in zip(cols, want):
        if c is not None:
            get[n] = a[:, j]; j += 1
    t = (get["t_us"] - get["t_us"][0]) * 1e-6
    name = os.path.splitext(os.path.basename(path))[0]
    ev, base, dt = extract(name, "blg", t, get["V_fc"], get.get("I_fc"),
                           get.get("I_batt"), get.get("V_bus"))
    return name, ev, base, dt


def summarize(name, ev, base, dt):
    D = [e for e in ev if e["cls"] == "D"]
    S = [e for e in ev if e["cls"] == "S"]
    h20 = base > H20_MIN_V and len(D) >= 2
    per = np.array([e["dt_prev_same_s"] for e in D if np.isfinite(e["dt_prev_same_s"])])
    per_ok = per[(per > 8) & (per < 13)]
    f = lambda a, p: f"{np.percentile(a, p):.3f}" if len(a) else "-"
    dd = np.array([e["dur_s"] for e in D])
    dm = np.array([e["v_min"] for e in D])
    sphase = np.array([e["dt_from_prev_D_s"] for e in S if np.isfinite(e["dt_from_prev_D_s"])])
    sdep = np.array([e["depth_v"] for e in S])
    sdur = np.array([e["dur_s"] for e in S])
    return (f"{name:42s} base {base:6.2f} V  H20 {'Y' if h20 else 'n'}  dt {dt*1e3:5.1f} ms  "
            f"D {len(D):3d} per med {f(per_ok,50)} [{f(per_ok,0)}-{f(per_ok,100)}] n_off {len(per)-len(per_ok)}  "
            f"dur med {f(dd,50)}  vmin med {f(dm,50)}  |  S(idle) {len(S):3d} "
            f"phase med {f(sphase,50)}  depth med {f(sdep,50)}  dur med {f(sdur,50)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bags", nargs="*")
    ap.add_argument("--mslg", nargs="*", default=[])
    ap.add_argument("--blg-csv", nargs="*", default=[],
                    help="decoded bench logs, logs/<RUN>/<RUN>.csv")
    ap.add_argument("--csv")
    a = ap.parse_args()
    rows = []
    for p in a.bags:
        if not os.path.isdir(p):
            continue
        r = from_bag(p)
        print(summarize(*r)); rows += r[1]
    for p in a.mslg:
        r = from_mslg(p)
        print(summarize(*r)); rows += r[1]
    for p in a.blg_csv:
        r = from_blg_csv(p)
        print(summarize(*r)); rows += r[1]
    if a.csv:
        with open(a.csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for e in rows:
                w.writerow({k: (f"{e[k]:.4f}" if isinstance(e[k], float) else e[k]) for k in FIELDS})
        print(f"wrote {len(rows)} events to {a.csv}")


if __name__ == "__main__":
    main()
