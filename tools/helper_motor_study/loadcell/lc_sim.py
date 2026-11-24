"""Helper-motor friction-cancellation study: closed-loop bench simulation with a
parametric friction estimator.  Exploration model only (not repo tooling).

Plant (rim-referred, forward motion only):
  M dv/dt = K_F*I_act - mu*|K_F*I_act| + F_h_act - F_fric(v, x, t)
Truth friction: concave Coulomb + sqrt law, thermal factor cold 1.095 -> warm 0.90,
plus a once-per-rev position-dependent ripple.  Target road load: k v^2 (sl scaling).
Estimator: RLS on angle-synchronous momentum windows (start and end on the same
encoder slot), parameters in a friction basis plus an optional drive-line mesh term.
"""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/ (ftp75_profile)

import sys, math, random
import numpy as np
from collections import deque

import ftp75_profile as PROF

TAB = [x for x in vars(PROF).values() if isinstance(x, (list, tuple)) and len(x) > 100][0]
VPK = 2.38988
PT = np.array([a for a, b in TAB]); PV = np.array([b for a, b in TAB]) * VPK / 3.0

# ---- constants --------------------------------------------------------------
DT = 1e-3
R_FW = 0.076; CIRC = 2 * math.pi * R_FW; NSLOT = 180; D_SLOT = CIRC / NSLOT
SL = 0.033 / 0.35; K_ROAD = (3.5 / 2242) * SL * 0.5 * 1.28 * 0.351 * 2.323 / SL**2
K_F_NOM = 0.7538; M_NOM = 3.5
CYC_OFF = 350.0


def f_road(v):
    return K_ROAD * v * v


def therm(t, tau=300.0):
    return 0.90 + 0.195 * math.exp(-t / tau)


def fric_shape(v):            # truth kinetic friction at thermal factor 1
    return 1.45 + 1.18 * math.sqrt(max(v, 0.0))


def vref_at(t):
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
    A = np.column_stack([np.ones_like(v), v]) if basis == 'cb' else \
        np.column_stack([np.ones_like(v), np.sqrt(v), v])
    return np.linalg.lstsq(A, F, rcond=None)[0]


def run(mode='adaptive', basis='cbm', errors=True, ref=False, t_mem=60.0, tw_min=2.0,
        tau_th=300.0, mu=0.05, seed=1, t_end=1000.0, ripple_rel=0.013, offset_a=0.03,
        kf_err=0.03, hgain=1.05, fpos=0.10, corr_resid=0.10, helper_on=True, init='cold', cp=None, lc=None):
    # ClearPath-like helper model (all forces rim-referred, N).  cp=None -> original 5 ms lag model.
    #  rt     tire radius (m); fs   full-scale rim force of the torque command (N)
    #  qbits  command quantization (bits over fs, unipolar PWM); off  constant torque offset (N)
    #  bow    gain nonlinearity: peak deviation at mid-scale, fraction of fs
    #  cog    cogging/ripple amplitude at the helper shaft (N*m); ncog harmonic (per helper rev)
    #  runout once-per-helper-rev gain modulation (fraction); creep tire creep (slip ratio)
    #  tau_h  first-order lag (s); delay pure delay (s)
    #  dT, tauT  helper heating (K) and time constant (s); kT gain coefficient per K
    #  mrefl  reflected inertia (kg) added to the plant; mhat_cal  True -> Mhat includes it
    cpd = dict(rt=0.025, fs=6.4, qbits=None, off=0.0, bow=0.0, cog=0.0, ncog=24, runout=0.0,
               creep=0.0, tau_h=0.005, delay=0.0, dT=0.0, tauT=600.0, kT=-0.0012,
               mrefl=0.0, mhat_cal=False, cog_ph=0.0)
    if cp: cpd.update(cp)
    cpr = cpd
    # ---- load-cell model (rim-referred N; rim = 2 x cell force for a 50 mm arm at r_t 25 mm) ----
    #  est    'cmd' -> window integral uses F_h,cmd (original); 'meas' -> uses the cell reading (option A)
    #  loop   True -> integral trim on the helper command so the cell reading tracks F_h,cmd (option B)
    #  bw_hz  integral-trim crossover (ki = 2*pi*bw); trim_max clamp (N)
    #  sps, delay  ADC rate and latency from the centre of the boxcar conversion to availability (s)
    #  noise  rms per sample (N rim); gain  static gain error; span_tc  extra gain drift at end of warm-up
    #  zdrift zero drift at end of cell warm-up (N rim), time constant dTc_tau
    #  creep  fraction of (low-passed) load, tau_cr; hyst  play half-width (cable drag, cradle stiction)
    #  tare   re-zero at every standstill (helper off); tare_cog  detent cogging reacted at standstill
    lcd = dict(est='cmd', loop=False, bw_hz=1.0, trim_max=1.0, ref_delay=True,
               sps=80.0, delay=0.012, noise=0.001, gain=0.010, span_tc=0.0005,
               zdrift=0.0049, dTc_tau=600.0, creep=0.0005, tau_cr=600.0, hyst=0.004,
               tare=False, tare_cog=True, t_settle=0.3, t_avg=0.5, align=False)
    if lc: lcd.update(lc)
    use_lc = lc is not None
    lrnd = random.Random(seed + 7919)
    Ns = max(1, int(round(1.0 / (lcd['sps'] * DT))))
    lat_after_end = max(0.0, lcd['delay'] - 0.5 * Ns * DT)
    yp = 0.0; Lp = 0.0; acc = 0.0; nacc = 0; adcq = deque(); F_raw = 0.0; tare_off = 0.0
    F_meas = 0.0; trim = 0.0; ki = 2 * math.pi * lcd['bw_hz']
    st_cnt = 0; tare_acc = 0.0; tare_n = 0; tare_done = False; n_tares = 0; tare_log = []
    nd_ref = int(round((cpr['delay'] + cpr['tau_h'] + lcd['delay']) / DT)) if lcd['ref_delay'] else 0
    refq = deque([0.0] * (nd_ref + 1), maxlen=nd_ref + 1)
    newsample = False
    rnd = random.Random(seed)
    M = 3.5573 + cpr['mrefl']
    KF = K_F_NOM * (1 + kf_err) if errors else K_F_NOM
    off = offset_a if errors else 0.0
    gh = hgain if errors else 1.0
    Mhat = (M_NOM + (cpr['mrefl'] if cpr['mhat_cal'] else 0.0)) if errors else M
    nd = int(round(cpr['delay'] / DT)); dq = deque([0.0] * (nd + 1), maxlen=nd + 1)
    Fh_rip = 0.0
    # estimator init: a cold static coast-down calibration in the [1, v] basis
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

    # slot geometry error -> per-interval length ratio
    A_slot = ripple_rel * R_FW
    def slot_x(j):
        return j * D_SLOT + A_slot * math.sin(2 * math.pi * j / NSLOT)

    v = 0.0; x = 0.0; I_act = 0.0; Fh = 0.0; xi = 0.0
    j_next = 1; t_last_edge = 0.0; v_edge = 0.0; v_corr = 0.0
    released = False
    # window state
    win = None
    # metrics
    met = {k: {'n': 0, 'dF': 0.0, 'dF2': 0.0, 'dS2': 0.0, 'Ep': 0.0, 'En': 0.0, 'KEb': 0.0}
           for k in ('c1', 'c2')}
    coast = []   # (t, v_corr at ref slot, true dF)
    trace = []
    t = 0.0
    nsteps = int(t_end / DT)
    for k in range(nsteps):
        t = k * DT
        vr, ar = vref_at(t)
        # --- speed estimate (edge-based, firmware-like) ---
        if t - t_last_edge > 0.1:
            v_edge = min(v_edge, D_SLOT / (t - t_last_edge))
            v_corr = min(v_corr, D_SLOT / (t - t_last_edge))
        # --- drive controller (PI + target-plant feedforward) ---
        if not released and t >= 760.0:
            released = True
            win = None
        if released or vr <= 0.0:
            I_cmd = 0.0; xi = 0.0
        else:
            Kp = Mhat * 6.5 / K_F_NOM; Ki = Kp * 1.3
            e = vr - v_edge
            xi += Ki * e * DT
            xi = max(-12.0, min(12.0, xi))
            I_cmd = (Mhat * ar + f_road(vr)) / K_F_NOM + Kp * e + xi
            I_cmd = max(-12.0, min(12.0, I_cmd))
        # --- helper command ---
        vh = v_corr
        gate = min(1.0, max(0.0, (vh - 0.15) / 0.10))
        if ref or not helper_on:
            Fh_cmd = 0.0
        else:
            if mode == 'adaptive' or mode.startswith('static'):
                if basis == 'hat':
                    ff = sum(a * b for a, b in zip(th, hats(vh)))
                else:
                  ff = th[names.index('c')] + th[names.index('b')] * vh
                if 's' in names:
                    ff += th[names.index('s')] * math.sqrt(max(vh, 0.0))
            Fh_cmd = gate * ff - f_road(vh)
            if vr <= 0.0 and vh < 0.05:
                Fh_cmd = 0.0
        # --- actuators ---
        I_tgt = (I_cmd + off) if I_cmd != 0.0 else 0.0
        I_act += (I_tgt - I_act) * 0.632
        if cp is None:
            Fh += (gh * Fh_cmd - Fh) * (DT / 0.005)
            Fh_rip = 0.0
        else:
            c = Fh_cmd + trim if (use_lc and lcd['loop'] and Fh_cmd > 0.0) else Fh_cmd
            if cpr['qbits']:
                qq = cpr['fs'] / (2 ** cpr['qbits'])
                c = round(c / qq) * qq
            c = min(max(c, 0.0), cpr['fs'])
            dq.append(c); c = dq[0]
            u = c / cpr['fs']
            gT = 1.0 + cpr['kT'] * cpr['dT'] * (1.0 - math.exp(-t / cpr['tauT']))
            Fstat = gh * gT * c + (cpr['off'] if c > 0.0 else 0.0) + cpr['bow'] * cpr['fs'] * 4 * u * (1 - u)
            Fh += (Fstat - Fh) * (DT / cpr['tau_h'])
            th_h = x / cpr['rt'] * (1.0 + cpr['creep'])
            cogt = (cpr['cog'] / cpr['rt']) * math.sin(cpr['ncog'] * th_h + cpr['cog_ph'])
            Fh_rip = cogt * (1.0 if c > 0.0 else 0.0) + cpr['runout'] * Fh * math.sin(th_h + 0.7)
        Fh_tot = Fh + Fh_rip
        if use_lc:
            stopped = (vr <= 0.0 and Fh_cmd == 0.0 and t - t_last_edge > 0.3)
            # shaft torque seen by the cradle (rim-referred): smooth torque + cogging, no runout
            Fin = Fh
            if cp is not None:
                if c > 0.0:
                    Fin += cogt
                elif stopped and lcd['tare_cog']:
                    Fin += cogt          # detent torque reacted through the tire at standstill
            hh = lcd['hyst']
            yp = min(max(yp, Fin - hh), Fin + hh)
            Lp += (yp - Lp) * DT / lcd['tau_cr']
            ft = 1.0 - math.exp(-t / lcd['dTc_tau'])
            Fe = yp * (1.0 + lcd['gain'] + lcd['span_tc'] * ft) + lcd['zdrift'] * ft + lcd['creep'] * Lp
            acc += Fe; nacc += 1
            if nacc >= Ns:
                adcq.append((t + lat_after_end, acc / nacc + lrnd.gauss(0.0, lcd['noise'])))
                acc = 0.0; nacc = 0
            newsample = False
            while adcq and adcq[0][0] <= t + 1e-9:
                F_raw = adcq.popleft()[1]; newsample = True
            # tare: boot zero always; re-zero at every standstill if enabled
            if stopped and (t < 5.0 or lcd['tare']) and not tare_done:
                st_cnt += 1
                if st_cnt * DT >= lcd['t_settle'] and newsample:
                    tare_acc += F_raw; tare_n += 1
                    if tare_n * Ns * DT >= lcd['t_avg']:
                        tare_off = tare_acc / tare_n; tare_done = True; n_tares += 1
                        tare_log.append((t, tare_off))
            elif not stopped:
                st_cnt = 0; tare_acc = 0.0; tare_n = 0; tare_done = False
            F_meas = F_raw - tare_off
            # option B: integral trim so the cell reading tracks the (delayed) command
            refq.append(Fh_cmd)
            if lcd['loop'] and Fh_cmd > 0.0 and gate >= 1.0 and c > 0.0 and c < cpr['fs']:
                trim += ki * (refq[0] - F_meas) * DT
                trim = max(-lcd['trim_max'], min(lcd['trim_max'], trim))
        # --- plant ---
        Ftr = KF * I_act
        Frim = Ftr - mu * abs(Ftr)
        if ref:
            Ffr = 0.0; Fload = f_road(v)
        else:
            Ffr = therm(t, tau_th) * fric_shape(v) + fpos * math.sin(x / R_FW)
            Fload = Ffr
        if v < 0.02:
            fstat = 0.0 if ref else 1.11 * therm(t, tau_th) * 1.45
            fdrv = Frim + Fh_tot
            if fdrv <= fstat:
                v = 0.0; fnet = 0.0
            else:
                fnet = fdrv - Fload
        else:
            fnet = Frim + Fh_tot - Fload
        vn = v + fnet / M * DT
        if vn < 0.0:
            vn = 0.0
        x_prev = x
        x += 0.5 * (v + vn) * DT
        a_true = (vn - v) / DT
        v = vn
        # --- metrics (true effective road-load error) ---
        cyc = 'c1' if 5.0 <= t <= 345.0 else ('c2' if CYC_OFF + 5 <= t <= CYC_OFF + 345 else None)
        if cyc:
            m = met[cyc]
            Pm = Ftr * v
            if Pm > 0: m['Ep'] += Pm * DT
            else: m['En'] += Pm * DT
            if a_true < 0: m['KEb'] += -M * v * a_true * DT
            if v > 0.25 and not ref:
                dF = (Ffr - fpos * math.sin(x / R_FW)) - Fh - f_road(v)
                dFt = dF - Fh_rip
                m['n'] += 1; m['rip'] = m.get('rip', 0.0) + Fh_rip; m['em'] = m.get('em', 0.0) + (F_meas - Fh if use_lc else 0.0); m['dF'] += dFt; m['dF2'] += dFt * dFt; m['dS2'] += dF * dF
        # --- encoder edges ---
        while x >= slot_x(j_next):
            xs = slot_x(j_next)
            frac = (xs - x_prev) / (x - x_prev) if x > x_prev else 1.0
            te = t + frac * DT + rnd.gauss(0, 2e-6)
            ratio = (xs - slot_x(j_next - 1)) / D_SLOT
            v_edge = D_SLOT / max(te - t_last_edge, 1e-6)
            r_est = 1.0 + (1.0 - corr_resid) * (ratio - 1.0)
            v_corr = v_edge * r_est
            t_last_edge = te
            # angle-synchronous estimator windows at the reference slot
            if j_next % NSLOT == 0:
                if released and t >= 760.0:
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
                    trace.append((te, *th))
                if not released and (win is None or close or not win['ok']):
                    win = {'t0': te, 'v0': v_edge, 'S1': 0.0, 'Sx': 0.0, 'Sm': 0.0, 'Ss': 0.0,
                           'SF': 0.0, 'ok': True, 'H': [0.0] * len(KN)}
            j_next += 1
        # --- window accumulators (estimator uses commanded quantities) ---
        if win is not None:
            win['S1'] += DT
            win['Sx'] += (x - x_prev)          # whole-rev windows: encoder distance is exact
            win['Sm'] += abs(K_F_NOM * I_cmd) * DT
            win['Ss'] += math.sqrt(max(v_corr, 0.0)) * DT
            win['SF'] += (K_F_NOM * I_cmd + (F_meas if (use_lc and lcd['est'] == 'meas') else Fh_cmd)) * DT
            if basis == 'hat':
                for i, hv in enumerate(hats(v_corr)):
                    win['H'][i] += hv * DT
            if v_corr < 0.25 or I_cmd == 0.0:
                win['ok'] = False
    out = {}
    for c, m in met.items():
        n = max(m['n'], 1)
        out[c] = dict(mean=m['dF'] / n, rms=math.sqrt(m['dF2'] / n), rms_smooth=math.sqrt(m['dS2'] / n), Ep=m['Ep'], En=m['En'],
                      share=-m['En'] / max(m['KEb'], 1e-9), rip=m.get('rip',0.0)/n, em=m.get('em',0.0)/n)
    out['theta'] = dict(zip(names, th))
    out['coast'] = coast
    out['trace'] = trace
    out['n_tares'] = n_tares if use_lc else 0
    out['tare_log'] = tare_log if use_lc else []
    out['trim'] = trim if use_lc else 0.0
    return out


if __name__ == '__main__':
    import json, time
    which = sys.argv[1] if len(sys.argv) > 1 else 'main'
    runs = {
        'ref': dict(ref=True, t_end=700.0),
        'nohelper': dict(helper_on=False, t_end=700.0),
        'static_cold': dict(mode='static_cold'),
        'static_warm': dict(mode='static_warm'),
        'adapt_cb': dict(basis='cb'),
        'adapt_cbm': dict(basis='cbm'),
        'adapt_csbm': dict(basis='csbm'),
        'adapt_cbm_noerr': dict(basis='cbm', errors=False),
    }
    if which != 'main':
        runs = {k: v for k, v in runs.items() if k in which.split(',')}
    res = {}
    for name, kw in runs.items():
        t0 = time.time()
        r = run(**kw)
        res[name] = r
        th = ' '.join(f"{k}={v:.4f}" for k, v in r['theta'].items())
        print(f"[{name}] {time.time()-t0:.0f}s  {th}")
        for c in ('c1', 'c2'):
            o = r[c]
            print(f"   {c}: dF mean {o['mean']*1000:+8.2f} mN rms {o['rms']*1000:7.2f} mN | "
                  f"E+ {o['Ep']:7.2f} J E- {o['En']:7.2f} J regen share {100*o['share']:5.1f}%")
        sys.stdout.flush()
    np.save(_os.path.join(_HERE, 'fe_results.npy'),
            {k: {'theta': v['theta'], 'coast': v['coast'], 'trace': v['trace'],
                 'c1': v['c1'], 'c2': v['c2']} for k, v in res.items()}, allow_pickle=True)
