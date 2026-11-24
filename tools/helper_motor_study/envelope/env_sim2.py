"""Envelope study: copy of friction_est_sim.py with runaway-protection mechanisms.

Additions vs the original (original behaviour reproduced with env='none', defaults):
  env        'none' | 'clamp' (F^(min(v,v_env))) | 'taper' (linear 1->0 over [v_env, v_env+D2])
             | 'cut' (0 above v_env)
  T_lag, D1, D2   v_env(t) = max(v_sp over [t-T_lag, t]) + D1
  zero_off   True: v_env = -inf (helper friction term off) when max v_sp over the lag window is 0
  cap_frac   None or c: helper friction term <= c*(1.45+1.18*sqrt(v))  (setpoint-independent)
  v_abs      None or v: friction term cut above v_abs (setpoint-independent absolute cap)
  acc_det    None or (a_thr, nrev): latch the friction term off when the per-rev acceleration
             exceeds a_thr for nrev consecutive revs while traction is released OR commanding <= 0
  freeze     True: invalidate the estimator window while the envelope (taper/cut/clamp) is active
  rel_sp     'hold' (setpoint held at its last value after release) | 'zero'
  t_rel      release time (traction current forced to 0; estimator stops opening windows)
  drive      dict(kp_s, ki_r, ff_s, tau_v): PI gain scale, Ki/Kp [1/s], feedforward scale,
             first-order lag [s] on the speed used by the drive loop (detuning knobs)
  vref_fn    optional callable t -> (v, a) replacing the FTP-75 timeline
  zero_hold  True: at v_sp = 0 keep the drive loop closed until v^ < 0.05 (default: release at once)
  silent     True: the release is not known to the firmware (VESC drops out): the drive loop keeps
             computing I_cmd, the actuator delivers 0; acc_det=(a_thr, nrev, 'released'|'either')
             uses a least-squares slope over the last nrev per-rev speeds
  record     True: return 1 ms arrays (t, v, vh, vr, I_cmd, active) before t_rel
"""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
import sys, math, random
from collections import deque
import numpy as np

import ftp75_profile as PROF

TAB = [x for x in vars(PROF).values() if isinstance(x, (list, tuple)) and len(x) > 100][0]
VPK = 2.38988
PT = np.array([a for a, b in TAB]); PV = np.array([b for a, b in TAB]) * VPK / 3.0

DT = 1e-3
R_FW = 0.076; CIRC = 2 * math.pi * R_FW; NSLOT = 180; D_SLOT = CIRC / NSLOT
SL = 0.033 / 0.35; K_ROAD = (3.5 / 2242) * SL * 0.5 * 1.28 * 0.351 * 2.323 / SL**2
K_F_NOM = 0.7538; M_NOM = 3.5
CYC_OFF = 350.0


def f_road(v):
    return K_ROAD * v * v


def therm(t, tau=300.0):
    return 0.90 + 0.195 * math.exp(-t / tau)


def fric_shape(v):
    return 1.45 + 1.18 * math.sqrt(max(v, 0.0))


def vref_ftp(t):
    if t < 700.0:
        tc = t if t < CYC_OFF else t - CYC_OFF
        if tc < PT[0] or tc > PT[-1]:
            return 0.0, 0.0
        i = np.searchsorted(PT, tc) - 1
        i = min(max(i, 0), len(PT) - 2)
        a = (PV[i + 1] - PV[i]) / (PT[i + 1] - PT[i])
        return PV[i] + a * (tc - PT[i]), a
    if t < 720.0:
        a = VPK / 20.0
        return a * (t - 700.0), a
    return VPK, 0.0


def static_fit(factor, basis='cb'):
    v = np.linspace(0.25, VPK, 200)
    F = factor * np.array([fric_shape(x) for x in v])
    A = np.column_stack([np.ones_like(v), v])
    return np.linalg.lstsq(A, F, rcond=None)[0]


class MaxWin:
    """Sliding-window maximum over the last T seconds of 1 ms samples."""
    def __init__(self, T):
        self.n = max(1, int(round(T / DT)) + 1); self.q = deque(); self.k = 0
    def push(self, x):
        q = self.q
        while q and q[-1][1] <= x:
            q.pop()
        q.append((self.k, x))
        while q[0][0] <= self.k - self.n:
            q.popleft()
        self.k += 1
        return q[0][1]


def run(mode='adaptive', basis='cbm', errors=True, ref=False, t_mem=60.0, tw_min=2.0,
        tau_th=300.0, mu=0.05, seed=1, t_end=1000.0, ripple_rel=0.013, offset_a=0.03,
        kf_err=0.03, hgain=1.05, fpos=0.10, corr_resid=0.10, helper_on=True, init='cold',
        env='none', T_lag=2.0, D1=0.3, D2=0.3, zero_off=False, cap_frac=None, v_abs=None,
        acc_det=None, freeze=True, rel_sp='hold', t_rel=760.0, drive=None, vref_fn=None,
        record=False, zero_hold=False, silent=False):
    rnd = random.Random(seed)
    M = 3.5573
    KF = K_F_NOM * (1 + kf_err) if errors else K_F_NOM
    off = offset_a if errors else 0.0
    gh = hgain if errors else 1.0
    Mhat = M_NOM if errors else M
    dr = dict(kp_s=1.0, ki_r=1.3, ff_s=1.0, tau_v=0.0)
    if drive:
        dr.update(drive)
    vref = vref_fn or vref_ftp
    c0 = static_fit(1.095, 'cb')
    if mode == 'static_warm' or init == 'warm':
        c0 = static_fit(0.90, 'cb')
    KN = [0.25, 0.6, 1.0, 1.5, 2.0, 2.4]
    def hats(vv):
        vv = min(max(vv, KN[0]), KN[-1]); out = [0.0] * len(KN)
        for i in range(len(KN) - 1):
            if KN[i] <= vv <= KN[i + 1]:
                w = (vv - KN[i]) / (KN[i + 1] - KN[i]); out[i] = 1 - w; out[i + 1] = w; break
        return out
    if basis == 'hat':
        names = [f'h{i}' for i in range(len(KN))]
        th = np.array([c0[0] + c0[1] * kv for kv in KN])
        P = np.eye(len(KN)) * 0.3 ** 2
    else:
        names = {'cb': ['c', 'b'], 'cbm': ['c', 'b', 'mu'], 'csbm': ['c', 's', 'b', 'mu']}[basis]
        th = np.zeros(len(names))
        th[names.index('c')] = c0[0]; th[names.index('b')] = c0[1]
        P = np.diag([{'c': 0.3, 's': 0.3, 'b': 0.3, 'mu': 0.05}[n] ** 2 for n in names])
    P0tr = np.trace(P)

    def fhat(vv):
        if basis == 'hat':
            return sum(a * b for a, b in zip(th, hats(vv)))
        f = th[names.index('c')] + th[names.index('b')] * vv
        if 's' in names:
            f += th[names.index('s')] * math.sqrt(max(vv, 0.0))
        return f

    A_slot = ripple_rel * R_FW
    def slot_x(j):
        return j * D_SLOT + A_slot * math.sin(2 * math.pi * j / NSLOT)

    v = 0.0; x = 0.0; I_act = 0.0; Fh = 0.0; xi = 0.0; vf = 0.0
    j_next = 1; t_last_edge = 0.0; v_edge = 0.0; v_corr = 0.0
    released = False; vr_hold = 0.0
    win = None
    met = {k: {'n': 0, 'dF': 0.0, 'dF2': 0.0, 'Ep': 0.0, 'En': 0.0, 'KEb': 0.0}
           for k in ('c1', 'c2')}
    act = {k: {'mov': 0.0, 'act': 0.0, 'KEb': 0.0, 'KEb_act': 0.0, 'cap': 0.0}
           for k in ('c1', 'c2', 'pre')}
    coast = []
    maxwin = MaxWin(T_lag)
    acc_latched = False; acc_cnt = 0; revbuf = []; rev_prev = None; t_acc = None
    cut_hist = []
    rec = {k: [] for k in ('t', 'v', 'vh', 'vr', 'I', 'act')} if record else None
    vmax_rel = 0.0; t_stop = None
    nsteps = int(t_end / DT)
    for k in range(nsteps):
        t = k * DT
        if t >= t_rel:
            if not released:
                released = True; win = None; vr_hold = vr_last
            vr, ar = (vr_hold, 0.0) if rel_sp == 'hold' else (0.0, 0.0)
        else:
            vr, ar = vref(t)
            vr_last = vr
        if t - t_last_edge > 0.1:
            v_edge = min(v_edge, D_SLOT / (t - t_last_edge))
            v_corr = min(v_corr, D_SLOT / (t - t_last_edge))
        # drive loop
        if dr['tau_v'] > 0:
            vf += (v_edge - vf) * DT / dr['tau_v']
        else:
            vf = v_edge
        fw_rel = released and not silent
        if fw_rel or (vr <= 0.0 and (not zero_hold or v_edge < 0.05)):
            I_cmd = 0.0; xi = 0.0
        else:
            Kp = dr['kp_s'] * Mhat * 6.5 / K_F_NOM; Ki = Kp * dr['ki_r']
            e = vr - vf
            xi += Ki * e * DT
            xi = max(-12.0, min(12.0, xi))
            I_cmd = dr['ff_s'] * (Mhat * ar + f_road(vr)) / K_F_NOM + Kp * e + xi
            I_cmd = max(-12.0, min(12.0, I_cmd))
        # envelope
        vh = v_corr
        mx = maxwin.push(vr)
        if zero_off and mx <= 0.0:
            v_env = -1e9
        else:
            v_env = mx + D1
        gate = min(1.0, max(0.0, (vh - 0.15) / 0.10))
        active = False; capb = False
        if ref or not helper_on:
            Fh_cmd = 0.0
        else:
            if env == 'clamp':
                ff = fhat(min(vh, max(v_env, 0.0)))
                active = vh > v_env
            else:
                ff = fhat(vh)
            term = gate * ff
            if cap_frac is not None:
                cmax = cap_frac * fric_shape(vh)
                if term > cmax:
                    term = cmax; capb = True
            if env == 'taper':
                tp = min(1.0, max(0.0, (v_env + D2 - vh) / D2))
                active = tp < 1.0
                term *= tp
            elif env == 'cut':
                active = vh > v_env
                if active:
                    term = 0.0
            if v_abs is not None and vh > v_abs:
                term = 0.0
            if acc_latched:
                term = 0.0
            Fh_cmd = term - f_road(vh)
            if vr <= 0.0 and vh < 0.05:
                Fh_cmd = 0.0
        I_tgt = (I_cmd + off) if (I_cmd != 0.0 and not released) else 0.0
        I_act += (I_tgt - I_act) * 0.632
        Fh += (gh * Fh_cmd - Fh) * (DT / 0.005)
        Ftr = KF * I_act
        Frim = Ftr - mu * abs(Ftr)
        if ref:
            Ffr = 0.0; Fload = f_road(v)
        else:
            Ffr = therm(t, tau_th) * fric_shape(v) + fpos * math.sin(x / R_FW)
            Fload = Ffr
        if v < 0.02:
            fstat = 0.0 if ref else 1.11 * therm(t, tau_th) * 1.45
            fdrv = Frim + Fh
            if fdrv <= fstat:
                v = 0.0; fnet = 0.0
            else:
                fnet = fdrv - Fload
        else:
            fnet = Frim + Fh - Fload
        vn = v + fnet / M * DT
        if vn < 0.0:
            vn = 0.0
        x_prev = x
        x += 0.5 * (v + vn) * DT
        a_true = (vn - v) / DT
        v = vn
        if released:
            vmax_rel = max(vmax_rel, v)
            if t_stop is None and v < 0.05:
                t_stop = t
        # metrics
        cyc = 'c1' if 5.0 <= t <= 345.0 else ('c2' if CYC_OFF + 5 <= t <= CYC_OFF + 345 else None)
        if cyc:
            m = met[cyc]
            Pm = Ftr * v
            if Pm > 0: m['Ep'] += Pm * DT
            else: m['En'] += Pm * DT
            if a_true < 0: m['KEb'] += -M * v * a_true * DT
            if v > 0.25 and not ref:
                dF = (Ffr - fpos * math.sin(x / R_FW)) - Fh - f_road(v)
                m['n'] += 1; m['dF'] += dF; m['dF2'] += dF * dF
        if not released and v > 0.05:
            for key in ((cyc, 'pre') if cyc else ('pre',)):
                a = act[key]
                a['mov'] += DT
                if active: a['act'] += DT
                if capb: a['cap'] += DT
                if a_true < 0:
                    a['KEb'] += -M * v * a_true * DT
                    if active: a['KEb_act'] += -M * v * a_true * DT
        if record and not released:
            rec['t'].append(t); rec['v'].append(v); rec['vh'].append(vh); rec['vr'].append(vr)
            rec['I'].append(I_cmd); rec['act'].append(active)
        # encoder edges
        while x >= slot_x(j_next):
            xs = slot_x(j_next)
            frac = (xs - x_prev) / (x - x_prev) if x > x_prev else 1.0
            te = t + frac * DT + rnd.gauss(0, 2e-6)
            ratio = (xs - slot_x(j_next - 1)) / D_SLOT
            v_edge = D_SLOT / max(te - t_last_edge, 1e-6)
            r_est = 1.0 + (1.0 - corr_resid) * (ratio - 1.0)
            v_corr = v_edge * r_est
            t_last_edge = te
            if j_next % NSLOT == 0:
                # once-per-rev acceleration (angle-synchronous, encoder only)
                if acc_det is not None and not acc_latched:
                    revbuf.append((te, v_edge))
                    if len(revbuf) > acc_det[1]:
                        revbuf.pop(0)
                    if len(revbuf) == acc_det[1]:
                        tt = np.array([p[0] for p in revbuf]); vv = np.array([p[1] for p in revbuf])
                        a_fit = np.polyfit(tt - tt.mean(), vv, 1)[0]
                        known = fw_rel if acc_det[2] == 'released' else (fw_rel or I_cmd <= 0.0)
                        if known and v_edge > 0.3 and a_fit > acc_det[0]:
                            acc_latched = True; t_acc = te
                rev_prev = (te, v_edge)
                if released:
                    Ftrue = (therm(t, tau_th) * fric_shape(v)) - Fh - f_road(v)
                    coast.append((te, v_edge, Ftrue))
                close = win is not None and win['ok'] and te - win['t0'] >= tw_min
                if close and mode == 'adaptive':
                    T = te - win['t0']
                    y = (win['SF'] - Mhat * (v_edge - win['v0'])) / T
                    phi = []
                    if basis == 'hat':
                        phi = list(np.array(win['H']))
                    for n in (names if basis != 'hat' else []):
                        phi.append({'c': win['S1'], 's': win['Ss'], 'b': win['Sx'], 'mu': win['Sm']}[n] / T)
                    phi = np.array(phi) / (T if basis == 'hat' else 1.0)
                    lam = math.exp(-T / t_mem)
                    Pphi = P @ phi
                    K = Pphi / (lam + phi @ Pphi)
                    th = th + K * (y - phi @ th)
                    P = (P - np.outer(K, Pphi)) / lam
                    tr = np.trace(P)
                    if tr > 4 * P0tr:
                        P *= 4 * P0tr / tr
                if not released and (win is None or close or not win['ok']):
                    win = {'t0': te, 'v0': v_edge, 'S1': 0.0, 'Sx': 0.0, 'Sm': 0.0, 'Ss': 0.0,
                           'SF': 0.0, 'ok': True, 'H': [0.0] * len(KN)}
            j_next += 1
        if win is not None:
            win['S1'] += DT
            win['Sx'] += (x - x_prev)
            win['Sm'] += abs(K_F_NOM * I_cmd) * DT
            win['Ss'] += math.sqrt(max(v_corr, 0.0)) * DT
            win['SF'] += (K_F_NOM * I_cmd + Fh_cmd) * DT
            if basis == 'hat':
                for i, hv in enumerate(hats(v_corr)):
                    win['H'][i] += hv * DT
            if v_corr < 0.25 or I_cmd == 0.0 or (freeze and active):
                win['ok'] = False
    out = {}
    for c, m in met.items():
        n = max(m['n'], 1)
        out[c] = dict(mean=m['dF'] / n, rms=math.sqrt(m['dF2'] / n), Ep=m['Ep'], En=m['En'],
                      share=-m['En'] / max(m['KEb'], 1e-9))
    out['act'] = {k: dict(f_time=a['act'] / max(a['mov'], 1e-9), f_brake=a['KEb_act'] / max(a['KEb'], 1e-9),
                          f_cap=a['cap'] / max(a['mov'], 1e-9), t_act=a['act'])
                  for k, a in act.items()}
    out['theta'] = dict(zip(names, th))
    out['fhat'] = {vv: fhat(vv) for vv in (0.3, 0.5, 1.0, 1.5, 2.0, 2.39, 2.6, 2.9, 3.5)}
    out['coast'] = coast
    out['rel'] = dict(vmax=vmax_rel, v_end=v, t_stop=t_stop, t_acc=t_acc)
    if record:
        out['rec'] = {k: np.array(v_) for k, v_ in rec.items()}
    return out


VARIANTS = {
    'adapt_cb': dict(basis='cb'),
    'adapt_cbm': dict(basis='cbm'),
    'static_warm': dict(mode='static_warm', basis='cb'),
    'static_cold': dict(mode='static_cold', basis='cb'),
    'hat_prewarm': dict(basis='hat', tau_th=1e-6, init='warm'),
}
