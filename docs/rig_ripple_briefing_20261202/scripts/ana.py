from load import *
import csv, json
from scipy.signal import butter, filtfilt
R = 0.0762; CPR = 180.0
HOLDS = [(5.0, 15.0, 1.0), (16.0, 26.0, 1.5), (27.0, 37.0, 2.2), (38.0, 48.0, 2.7)]
RAMPS = [(3.0, 5.0, 0.0, 1.0), (15.0, 16.0, 1.0, 1.5), (26.0, 27.0, 1.5, 2.2), (37.0, 38.0, 2.2, 2.7)]


def cmds(D):
    rows = list(csv.DictReader(open(glob.glob(D["dir"] + "/commands.csv")[0])))
    ts = np.array([float(r["t_s"]) for r in rows]); v = np.array([float(r["v_setpoint"]) for r in rows])
    return ts, v


def offset(D):
    ts, v = cmds(D); k = np.flatnonzero(v > 0.005)[0]
    j = np.flatnonzero(D["v_sp"] > 0.005)[0]
    return D["t"][j] - ts[k], ts, v


def vT_recon(tau, ts, v):
    k_of = np.round(ts / 0.02).astype(int)
    N = k_of.max() + 4; u = np.zeros(N)
    for k, val in zip(k_of, v): u[k] = val
    ul = np.zeros(N); prev = 0.0
    for k in range(N):
        if abs(u[k]) < 0.07:
            ul[k] = 0.0; prev = 0.0; continue
        prev = prev + np.clip(u[k] - prev, -0.04, 0.04); ul[k] = prev
    f = tau / 0.02; k = np.floor(f).astype(int); x = f - k
    k = np.clip(k, 1, N - 3)
    p0, p1, p2, p3 = ul[k - 1], ul[k], ul[k + 1], ul[k + 2]
    vt = ((1 - x)**3 * p0 + (3 * x**3 - 6 * x**2 + 4) * p1 + (-3 * x**3 + 3 * x**2 + 3 * x + 1) * p2 + x**3 * p3) / 6
    vt[np.abs(u[k]) < 0.07] = 0.0
    return vt


def ticks(D):
    s = D["drive_tick_seq"].astype(int)
    return np.flatnonzero(np.diff(s) != 0) + 1


def lockin(t, theta, y, k=1):
    nrev = np.floor((theta[-1] - theta[0]) / (2 * np.pi)); m = (theta - theta[0]) <= nrev * 2 * np.pi
    A = np.c_[np.ones(m.sum()), t[m] - t[m].mean(), np.cos(k*theta[m]), np.sin(k*theta[m])]
    c, *_ = np.linalg.lstsq(A, y[m], rcond=None)
    return np.hypot(c[2], c[3]), np.degrees(np.arctan2(-c[3], c[2])), int(nrev)


def movavg(t, y, w):
    cs = np.r_[0, np.cumsum(y)]; lo = np.searchsorted(t, t - w / 2); hi = np.searchsorted(t, t + w / 2)
    return (cs[hi] - cs[lo]) / np.maximum(hi - lo, 1)


OUT = {}
for n in ["RL0244","RL0264","RL0269","RL0245","RL0265","RL0271","RL0261"]:
    D = load(n); t = D["t"]; off, ts, vc = offset(D); tau = t - off; O = {"offset_s": off}
    tk = ticks(D); tt = tau[tk]; I = D["I_cmd"][tk]
    g = np.arange(tau[0], tau[-1], 0.002); idx = np.clip(np.searchsorted(tau, g, side="right") - 1, 0, len(tau) - 1)
    Ig = D["I_cmd"][idx]
    b, a = butter(4, 25 / 250, btype="high"); Ih = filtfilt(b, a, Ig)
    def win(t0, t1): return (g >= t0) & (g < t1)
    O["hp_std_motion"] = Ih[win(3.15, 61.0)].std()
    O["hp_std_holds"] = [Ih[win(h0 + 4, h1)].std() for h0, h1, _ in HOLDS]
    O["hp_std_ramps"] = [Ih[win(r0, r1 + 1.0)].std() for r0, r1, _, _ in RAMPS]
    O["hp_std_5to48"] = Ih[win(5.15, 48.0)].std()
    dI = np.abs(np.diff(I)); mt = (tt[1:] > 3.15) & (tt[1:] < 61.0)
    O["jumps_gt4A_per_s"] = (dI[mt] > 4).sum() / (61.0 - 3.15)
    mt2 = (tt[1:] > 5.2) & (tt[1:] < 48.0)
    O["jumps_gt4A_5to48"] = int((dI[mt2] > 4).sum()); O["jumps_gt1A_5to48"] = int((dI[mt2] > 1).sum())
    O["max_dI_5to48"] = float(dI[mt2].max()); O["max_dI_5to48_t"] = float(tt[1:][mt2][np.argmax(dI[mt2])])
    sp = []
    for r0, r1, _, _ in RAMPS[1:]:
        w = Ih[win(r0, r1 + 1.0)]; F = np.abs(np.fft.rfft(w * np.hanning(len(w)))); fr = np.fft.rfftfreq(len(w), 0.002)
        sp.append(float(fr[np.argmax(F)]))
    O["hp_peak_freq_ramps"] = sp
    th = 2 * np.pi * D["encoder_pos"] / CPR
    if np.nanmean(np.diff(th[(tau > 6) & (tau < 14)])) < 0: th = -th
    H = []
    for h0, h1, v in HOLDS:
        m = (tau >= h0 + 4) & (tau < h1)
        aI, pI, nr = lockin(tau[m], th[m], D["I_cmd"][m]); aV, pV, _ = lockin(tau[m], th[m], D["v_act"][m])
        I2=lockin(tau[m], th[m], D["I_cmd"][m],2)[0]; V2=lockin(tau[m], th[m], D["v_act"][m],2)[0]; I3=lockin(tau[m], th[m], D["I_cmd"][m],3)[0]; V3=lockin(tau[m], th[m], D["v_act"][m],3)[0]
        frot = np.nanmean(D["v_act"][m]) / (2 * np.pi * R)
        H.append(dict(v=v, I1x=aI, v1x=aV, I2x=I2, v2x=V2, I3x=I3, v3x=V3, ratio=aI / aV, dphase=(pI - pV + 180) % 360 - 180, nrev=nr, frot=frot,
                      vmean_err=np.nanmean(D["v_act"][m] - D["v_sp"][m]), vstd=np.nanstd(D["v_act"][m]),
                      Imean=np.mean(D["I_cmd"][m]), Istd=np.std(D["I_cmd"][m]), Imax=np.max(np.abs(D["I_cmd"][m]))))
    O["holds"] = H
    vt = vT_recon(tau, ts, vc)
    if np.nanmax(np.abs(D["ff_v_ref"])) > 0:
        m = (tau > 15) & (tau < 48)
        O["vT_vs_ffvref_maxabs_15_48"] = float(np.nanmax(np.abs(vt[m] - D["ff_v_ref"][m])))
        O["vT_vs_ffvref_mean_15_48"] = float(np.nanmean(vt[m] - D["ff_v_ref"][m]))
    RP = []
    for r0, r1, v0, v1 in RAMPS:
        m = (tau >= r0) & (tau <= r1) & (D["v_sp"] >= 0.07) & (tau >= 5.15)
        err_vT = np.nanmean(D["v_act"][m] - vt[m]) if m.sum() > 10 else np.nan
        err_sp = np.nanmean(D["v_act"][m] - D["v_sp"][m]) if m.sum() > 10 else np.nan
        mm = (tau >= r0) & (tau <= r1 + 0.3)
        lag = np.nanmax(vt[mm] - D["v_act"][mm])
        w = 2 * np.pi * R / v1; va = movavg(tau, D["v_act"], w)
        mo = (tau >= r1) & (tau <= r1 + 3.0)
        os_raw = np.nanmax(D["v_act"][mo]) - v1; os_avg = np.nanmax(va[mo]) - v1
        mr = (tau >= r0 + 0.1) & (tau <= r1)
        vdrop = np.nanmax(np.maximum.accumulate(va[mr]) - va[mr])
        RP.append(dict(r=(r0, r1, v0, v1), err_vT=err_vT, err_sp=err_sp, lag_max=lag, os_raw=os_raw, os_avg=os_avg,
                       os_avg_pct=100 * os_avg / (v1 - v0), vdrop_avg=vdrop,
                       Imax=float(D["I_cmd"][mm].max()), Imin=float(D["I_cmd"][mm].min())))
    O["ramps"] = RP
    ks = np.flatnonzero((tau > 50) & (D["v_sp"] >= 1.9))[0]; t_st = tau[ks]
    m = (tau >= t_st) & (tau < 61.0); v = D["v_act"]
    w = 2 * np.pi * R / 2.0; va = movavg(tau, v, w)
    def first_cross(lvl):
        j = np.flatnonzero(m & (v >= lvl)); return tau[j[0]] - t_st if len(j) else np.nan
    rise = first_cross(1.8) - first_cross(0.2)
    os_raw = (np.nanmax(v[m]) - 2.0) / 2.0 * 100; os_avg = (np.nanmax(va[m & (tau < 60.8)]) - 2.0) / 2.0 * 100
    out = np.flatnonzero(m & (tau < 60.8) & (np.abs(va - 2.0) > 0.04)); settle = tau[out[-1]] - t_st if len(out) else 0.0
    outr = np.flatnonzero(m & (np.abs(v - 2.0) > 0.04)); settle_raw = tau[outr[-1]] - t_st
    mk = (tt >= t_st - 0.01) & (tt < t_st + 0.3); Ik = I[mk]
    nz = np.flatnonzero(np.abs(Ik) > 0.01)
    O["step"] = dict(t_step=t_st, t_step_blg=t_st + off, rise_10_90=rise, t90=first_cross(1.8), os_raw_pct=os_raw, os_avg_pct=os_avg,
                     settle_avg=settle, settle_raw_last_out=settle_raw,
                     launch_first_tick_A=float(Ik[nz[0]]), launch_peak_A=float(Ik.max()), launch_rail_ticks=int((Ik >= 11.9).sum()),
                     launch_gt9A_ms=float((Ik > 9).sum() * 2.0))
    mk = (tt >= 3.0) & (tt < 3.6); Ik = I[mk]; nz = np.flatnonzero(np.abs(Ik) > 0.01)
    O["launch1"] = dict(t=float(tt[mk][nz[0]]), first=float(Ik[nz[0]]), peak=float(Ik.max()), gt9_ms=float((Ik > 9).sum() * 2.0))
    m = ((tau > 5.15) & (tau < 48.0)) | ((tau > t_st + 2.0) & (tau < 61.0))
    O["rms_err_vT"] = float(np.sqrt(np.nanmean((v[m] - vt[m])**2))); O["rms_err_sp"] = float(np.sqrt(np.nanmean((v[m] - D["v_sp"][m])**2)))
    fr = D["ff_la_frame"]; chf = np.flatnonzero(np.diff(fr) != 0) + 1
    run = (tau > 3.0) & (tau < 64.0) & (D["ff_path_ffl18"] > 0)
    sel = chf[run[chf]]
    if len(sel):
        e = np.abs(D["ff_ph_err"][sel]); j = np.argmax(e)
        O["D623"] = dict(n_frames=int(len(sel)), max=float(e[j]), t_max_blg=float(t[sel[j]]), p99=float(np.percentile(e, 99)),
                         n_gt05=int((e > 0.5).sum()), hold_ticks=int((D["ff_x_read"][tk][run[tk]] >= 2.0).sum()),
                         n_ticks=int(run[tk].sum()), max_x=float(np.nanmax(D["ff_x_read"][tk][run[tk]])))
    OUT[n] = O
    np.savez(n + "_ana.npz", g=g, Ig=Ig, Ih=Ih, tau=tau, vt=vt)


def conv(o):
    if isinstance(o, dict): return {k: conv(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [conv(v) for v in o]
    if isinstance(o, (np.floating, float)): return round(float(o), 5)
    if isinstance(o, (np.integer,)): return int(o)
    return o


json.dump(conv(OUT), open("results.json", "w"), indent=1)
for n, O in conv(OUT).items():
    print("=====", n)
    for k, v in O.items():
        if k in ("holds", "ramps"):
            for r in v: print("  ", k, r)
        else: print(" ", k, v)
