"""drive_ff_study.py -- reference feedforward prototype for the fw v38 drive law.

Closes the SHIPPED fw v38 Youla-H velocity controller (parsed from
teensy_controller/drive_controller_coeffs.h, general Hanus conditioning exactly as
drive_controller.h implements it) around a NONLINEAR time-domain plant, and compares:

  v38      : the shipped 1-DOF law, e = v_sp - v_meas, no feedforward.
  shape    : the same law on the shaped reference v_s (rate limit + first-order filter).
  ff       : shape + model-inverse feedforward
                 i_ff = k_ff * (m_eff*a_s + F_c*sat(v_s/V_EPS) + b_eff*v_s) / K_F
             added BEFORE the clamp; the Hanus term conditions on the clamped SUM.

The feedforward reads only the reference, never v_meas, so the loop transfer P*C, the
margins and the rotation-band |C*S| are unchanged by construction.  This script checks
that claim numerically (section R: an injected once-per-rev measurement ripple gives the
same 1x current amplitude with and without feedforward).

Plant (plant_mimo.py constants): ZOH 2 ms command -> VESC transport delay Td_v 2 ms ->
first-order current lag tau_v 1 ms -> m_eff dv/dt = K_F*i_m - F_drag(v), with
F_drag = sgn(v)*(F_c + b_eff*|v|) and static friction at v = 0 -> speed estimator modelled
as a pure transport delay Td_est(v) = (N+1)*pitch/(2v) with the 0.053 m/s timeout floor.
The velocity estimator's period quantization and the encoder defects are NOT modelled.
The v_setpoint zero cutoff (V_SP_ZERO_THRESH 0.05 m/s: 0 A and a controller reset) is.

Run:  python drive_ff_study.py            (prints the tables; writes figures/drive_ff_*.csv)
"""
import os
import re
import numpy as np

import plant_mimo as pm

HERE = os.path.dirname(os.path.abspath(__file__))
COEFFS = os.path.join(HERE, "..", "teensy_controller", "drive_controller_coeffs.h")
FIG = os.path.join(HERE, "figures")

TS = 2.0e-3                     # s, controller period (DRIVE_CTRL_TS_US)
NSUB = 8                        # plant substeps per controller period
DT = TS / NSUB
I_MAX = 12.0                    # A, MOTOR_I_CMD_MAX
V_SP_ZERO = 0.05                # m/s, V_SP_ZERO_THRESH

P0 = pm.nominal_params()
K_F = pm.force_per_amp(P0)      # N/A, 0.7538
M_EFF = P0['m_eff']             # kg
B_EFF = P0['b_eff_nom']         # N*s/m
F_C = P0['F_c']                 # N
TAU_V = P0['tau_v']
TD_V = P0['Td_v']

# Feedforward / shaper design values (the prototype's constants; firmware mirrors them).
A_MAX = 2.0                     # m/s^2, reference rate limit.  ABOVE the ~1.7 m/s^2 the 12 A
                                #   rail allows at 2 m/s on purpose: section S2's sweep puts the
                                #   overshoot minimum here; the Hanus term absorbs the excess.
TAU_S = 0.020                   # s, reference filter (firmware DRIVE_FF_TAU_REF_S)
V_EPS = 0.10                    # m/s, Coulomb sign smoothing half-width


# ─────────────────────────────────────────────────────────────────────────────
# fw v38 controller, parsed from the firmware header
# ─────────────────────────────────────────────────────────────────────────────
def _parse_matrix(txt, name):
    m = re.search(r"DRIVE_CTRL_%s\[\d+\]\[\d+\]\s*=\s*\{(.*?)\};" % name, txt, re.S)
    rows = re.findall(r"\{([^{}]*)\}", m.group(1))
    return np.array([[float(x.strip().rstrip('f')) for x in r.split(',') if x.strip()]
                     for r in rows])


def load_controller():
    txt = open(COEFFS, encoding="utf-8").read()
    dd = float(re.search(r"DRIVE_CTRL_DD\s*=\s*([-0-9.e+]+)f", txt).group(1))
    return dict(A=_parse_matrix(txt, "AD"), B=_parse_matrix(txt, "BD"),
                C=_parse_matrix(txt, "CD"), D=dd, L=_parse_matrix(txt, "L"))


class Hanus:
    """drive_controller.h, with the feedforward added inside the clamp."""

    def __init__(self, c):
        self.c = c
        self.reset()

    def reset(self):
        self.x = np.zeros((self.c['A'].shape[0], 1))

    def step(self, e, uff=0.0):
        c = self.c
        u_unsat = float((c['C'] @ self.x).item()) + c['D'] * e + uff
        u = min(I_MAX, max(-I_MAX, u_unsat))
        self.x = c['A'] @ self.x + c['B'] * e + c['L'] * (u - u_unsat)
        return u


class Shaper:
    """fw prototype shaper (youlaController_DriveFF()): rate limit A_MAX, then a first-order
    filter TAU_S; the acceleration is the EXACT discrete slope of the filter output, so speed
    and acceleration stop together at the end of a ramp."""

    def __init__(self, a_max=None, tau=None):
        self.a_max = A_MAX if a_max is None else a_max
        self.tau = TAU_S if tau is None else tau
        self.seeded = False

    def reset(self):
        self.seeded = False

    def step(self, v_sp, v_seed):
        if not self.seeded:
            self.v_rl = self.v_s = v_seed
            self.seeded = True
        dv = max(-self.a_max * TS, min(self.a_max * TS, v_sp - self.v_rl))
        self.v_rl += dv
        v_new = self.v_s + TS / self.tau * (self.v_rl - self.v_s)
        a = (v_new - self.v_s) / TS
        self.v_s = v_new
        return self.v_s, a


DELAY_MAX_TICKS = 32            # firmware DRIVE_FF_DELAY_MAX_TICKS (64 ms)


def err_delay_ticks(v_ref):
    """firmware driveFfErrorDelayTicks(): round(Td_est(|v_ref|)/TS), capped."""
    k = (pm.N_EST + 1) * pm.PITCH_M * 0.5 / TS
    v = abs(v_ref)
    if not (v * DELAY_MAX_TICKS > k):
        return DELAY_MAX_TICKS
    return int(k / v + 0.5)


def i_ff(v_s, a_s, k_ff=1.0):
    sgn = max(-1.0, min(1.0, v_s / V_EPS))
    return k_ff * (M_EFF * a_s + F_C * sgn + B_EFF * v_s) / K_F


# ─────────────────────────────────────────────────────────────────────────────
# Nonlinear plant
# ─────────────────────────────────────────────────────────────────────────────
class Plant:
    def __init__(self, kf=1.0, fc=1.0, bf=1.0, v0=0.0, ripple=None):
        self.KF = K_F * kf
        self.FC = F_C * fc
        self.B = B_EFF * bf
        self.v = v0
        self.im = 0.0
        self.t = 0.0
        self.ripple = ripple             # (amplitude m/s) once-per-rev measurement artefact
        self.theta = 0.0
        nd = int(round(TD_V / DT))
        self.ibuf = [0.0] * max(nd, 1)
        self.hist_t, self.hist_v = [], []

    def substep(self, i_cmd):
        self.ibuf.append(i_cmd)
        i_del = self.ibuf.pop(0)
        self.im += DT / TAU_V * (i_del - self.im)
        F = self.KF * self.im
        if abs(self.v) < 1e-6:
            if abs(F) <= self.FC:
                self.v = 0.0
            else:
                self.v += DT * (F - np.sign(F) * self.FC) / M_EFF
        else:
            s = np.sign(self.v)
            vn = self.v + DT * (F - s * (self.FC + self.B * abs(self.v))) / M_EFF
            self.v = 0.0 if np.sign(vn) != s and abs(F) <= self.FC else vn
        self.theta += self.v * DT / (2 * np.pi * pm.R_FLY)
        self.t += DT
        self.hist_t.append(self.t)
        self.hist_v.append(self.v)

    def measure(self):
        v = self.hist_v[-1] if self.hist_v else self.v
        if abs(v) < pm.V_EST_MIN:
            return 0.0
        td = pm.td_est(abs(v))
        k = len(self.hist_v) - 1 - int(round(td / DT))
        vm = self.hist_v[k] if k >= 0 else 0.0
        if abs(vm) < pm.V_EST_MIN:
            vm = 0.0
        if self.ripple:
            vm += self.ripple * np.sin(2 * np.pi * self.theta)
        return vm


def run(ref, T, mode, k_ff=1.0, plant_kw=None, v0=0.0, a_max=None, tau=None):
    """Closed-loop run.  ref(t) -> v_sp.  Returns dict of arrays at the controller rate."""
    ctrl = Hanus(load_controller())
    sh = Shaper(a_max, tau)
    pl = Plant(v0=v0, **(plant_kw or {}))
    n = int(round(T / TS))
    out = {k: np.zeros(n) for k in ("t", "v_sp", "v_s", "v", "v_meas", "i", "i_ff")}
    zero_cut = False
    hist = []
    for k in range(n):
        t = k * TS
        v_sp = ref(t)
        vm = pl.measure()
        if abs(v_sp) < V_SP_ZERO:
            if not zero_cut:
                zero_cut = True
                ctrl.reset()
                sh.reset()
                hist = []
            u, uf, vs = 0.0, 0.0, v_sp
        else:
            zero_cut = False
            if mode == "v38":
                vs, uf, r = v_sp, 0.0, v_sp
            else:
                if not sh.seeded:
                    hist = [vm] * (DELAY_MAX_TICKS + 1)
                vs, a = sh.step(v_sp, vm)
                uf = i_ff(vs, a, k_ff) if mode == "ff" else 0.0
                hist.append(vs)
                r = hist[-1 - err_delay_ticks(vs)]
            u = ctrl.step(r - vm, uf)
        for _ in range(NSUB):
            pl.substep(u)
        out["t"][k], out["v_sp"][k], out["v_s"][k] = t, v_sp, vs
        out["v"][k], out["v_meas"][k], out["i"][k], out["i_ff"][k] = pl.v, vm, u, uf
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Metrics
# ─────────────────────────────────────────────────────────────────────────────
def step_metrics(o, t0, v_from, v_to, band=0.02):
    m = o["t"] >= t0
    v = o["v"][m]
    t = o["t"][m] - t0
    span = v_to - v_from
    over = (np.max(v) - v_to) / span * 100 if span > 0 else (v_to - np.min(v)) / -span * 100
    out = np.where(np.abs(v - v_to) > band * abs(span))[0]
    ts = t[out[-1] + 1] if len(out) and out[-1] + 1 < len(t) else (t[-1] if len(out) else 0.0)
    return max(over, 0.0), ts


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def lockin(x, t, f):
    return 2 * abs(np.mean(x * np.exp(-2j * np.pi * f * t)))


# ─────────────────────────────────────────────────────────────────────────────
# Scenarios
# ─────────────────────────────────────────────────────────────────────────────
def staircase(levels, dwell):
    def f(t):
        i = min(int(t // dwell), len(levels) - 1)
        return levels[i]
    return f


def load_udds(path, zoh_period):
    d = np.loadtxt(path, delimiter=",", skiprows=1)
    tt, vv = d[:, 0], d[:, 1]

    def f(t):
        tq = np.floor(t / zoh_period) * zoh_period if zoh_period else t
        return float(np.interp(tq, tt, vv))
    return f, tt[-1]


MODES = ("v38", "shape", "ff")


def main():
    os.makedirs(FIG, exist_ok=True)
    print(f"Plant: K_F {K_F:.4f} N/A, m_eff {M_EFF} kg, F_c {F_C} N, b_eff {B_EFF} N*s/m, "
          f"tau_v {TAU_V*1e3:.1f} ms, Td_v {TD_V*1e3:.1f} ms")
    print(f"Shaper: A_MAX {A_MAX} m/s^2, TAU_S {TAU_S*1e3:.0f} ms (reference filter), error delay Td_est(v_ref) capped {DELAY_MAX_TICKS} ticks, V_EPS {V_EPS} m/s")

    # ── S1. Steps ───────────────────────────────────────────────────────────
    print("\n== S1. Steps (raw Pi steps; overshoot % of step, 2 % settle) ==")
    steps = [("0 -> 2.0", 0.0, 2.0, 0.0), ("1.0 -> 1.5", 1.0, 1.5, 1.0),
             ("1.5 -> 2.2", 1.5, 2.2, 1.5), ("2.2 -> 2.7", 2.2, 2.7, 2.2),
             ("2.0 -> 1.2", 2.0, 1.2, 2.0), ("2.0 -> 0.4 (brake)", 2.0, 0.4, 2.0)]
    print(f"  {'step':20s} " + "  ".join(f"{m:>22s}" for m in MODES))
    for name, a, b, v0 in steps:
        ref = staircase([a, b], 2.0)
        cells = []
        for mode in MODES:
            o = run(ref, 6.0, mode, v0=v0)
            ov, ts = step_metrics(o, 2.0, a, b)
            ex = (b - np.min(o["v"][o["t"] >= 2.0])) if b < a else 0.0
            extra = f" us{ex:.2f}" if b < a else ""
            cells.append(f"ov{ov:5.1f}% ts{ts:5.2f}s{extra}")
        print(f"  {name:20s} " + "  ".join(f"{c:>22s}" for c in cells))
        if name == "0 -> 2.0":
            np.savetxt(os.path.join(FIG, "drive_ff_step.csv"),
                       np.column_stack([run(ref, 6.0, m, v0=v0)[k] for m in MODES
                                        for k in ("v", "i")] + [o["t"]]),
                       delimiter=",", header=",".join(f"{k}_{m}" for m in MODES
                                                      for k in ("v", "i")) + ",t",
                       comments="")

    # ── S2. Region staircase (the ems-y-b30-v1 shape: 98 % of the error at steps) ─
    print("\n== S2. Region staircase 1.0/1.5/2.2/2.7/1.5/1.0 m/s, 4 s dwell ==")
    ref = staircase([1.0, 1.5, 2.2, 2.7, 1.5, 1.0], 4.0)
    for mode in MODES:
        o = run(ref, 24.0, mode, v0=1.0)
        m = o["t"] >= 2.0
        print(f"  {mode:6s} RMS(v - v_sp) {rms(o['v'][m]-o['v_sp'][m]):.4f} m/s   "
              f"RMS(v - v_s) {rms(o['v'][m]-o['v_s'][m]):.4f} m/s   "
              f"peak |i| {np.max(np.abs(o['i'])):.2f} A   "
              f"rail {np.mean(np.abs(o['i']) >= I_MAX-1e-6)*100:.1f} %")

    print("  A_MAX sweep (ff):")
    for am in (1.2, 1.6, 2.0, 3.0, 6.0):
        o = run(ref, 24.0, "ff", v0=1.0, a_max=am)
        m = o["t"] >= 2.0
        ovs = [step_metrics(dict(t=o["t"][(o["t"]>=t0)&(o["t"]<t0+4)], v=o["v"][(o["t"]>=t0)&(o["t"]<t0+4)]), t0, a, b)[0]
               for t0, a, b in ((4, 1.0, 1.5), (8, 1.5, 2.2), (12, 2.2, 2.7))]
        print(f"    A_MAX {am:3.1f}: RMS(v - v_sp) {rms(o['v'][m]-o['v_sp'][m]):.4f}   "
              f"max overshoot {max(ovs):4.1f} %   rail {np.mean(np.abs(o['i']) >= I_MAX-1e-6)*100:.1f} %")

    # ── S3. UDDS (3.5 m/s trimmed): 50 Hz interpolated and 1 Hz staircase ────────
    path = os.path.join(HERE, "..", "references", "drive_cycles", "UDDS_trimmed_3.5mps.csv")
    for label, zoh in (("50 Hz interp", 0.02), ("1 Hz ZOH", 1.0)):
        f, T = load_udds(path, zoh)
        print(f"\n== S3. UDDS_trimmed_3.5mps, Pi setpoint {label}, {T:.0f} s ==")
        res = {}
        for mode in MODES:
            o = run(f, T, mode)
            m = np.abs(o["v_sp"]) >= V_SP_ZERO
            res[mode] = o
            print(f"  {mode:6s} RMS(v - v_sp) {rms(o['v'][m]-o['v_sp'][m]):.4f} m/s   "
                  f"max |v - v_sp| {np.max(np.abs(o['v'][m]-o['v_sp'][m])):.3f}   "
                  f"RMS i {rms(o['i']):.2f} A   peak |i| {np.max(np.abs(o['i'])):.2f} A")
        if zoh == 0.02:
            np.savetxt(os.path.join(FIG, "drive_ff_udds.csv"),
                       np.column_stack([res["v38"]["t"], res["v38"]["v_sp"]] +
                                       [res[m][k] for m in MODES for k in ("v", "i")]),
                       delimiter=",", header="t,v_sp," + ",".join(
                           f"{k}_{m}" for m in MODES for k in ("v", "i")), comments="")

    # ── S4. Model mismatch on the UDDS 50 Hz run ─────────────────────────────
    print("\n== S4. Model mismatch (UDDS 50 Hz; plant scaled, feedforward at nominal) ==")
    f, T = load_udds(path, 0.02)
    base = run(f, T, "v38")
    m0 = np.abs(base["v_sp"]) >= V_SP_ZERO
    rb = rms(base["v"][m0] - base["v_sp"][m0])
    corners = [("nominal", {}), ("K_F x0.8", dict(kf=0.8)), ("K_F x1.2", dict(kf=1.2)),
               ("F_c x0.79 (warm)", dict(fc=0.79)), ("F_c x1.1 (cold)", dict(fc=1.1)),
               ("b x0.5", dict(bf=0.5)), ("b x3", dict(bf=3.0)),
               ("K_F x0.8, F_c x1.1", dict(kf=0.8, fc=1.1))]
    print(f"  {'plant corner':22s} {'v38':>9s} {'ff k1.0':>9s} {'ff k0.8':>9s}   (RMS m/s)")
    for name, kw in corners:
        r = []
        for mode, k in (("v38", 1.0), ("ff", 1.0), ("ff", 0.8)):
            o = run(f, T, mode, k_ff=k, plant_kw=kw)
            m = np.abs(o["v_sp"]) >= V_SP_ZERO
            r.append(rms(o["v"][m] - o["v_sp"][m]))
        print(f"  {name:22s} {r[0]:9.4f} {r[1]:9.4f} {r[2]:9.4f}")
    print(f"  (v38 nominal reference {rb:.4f})")

    # ── R. Ripple invariance (the fw v37/v38 noise property) ─────────────────
    print("\n== R. Once-per-rev measurement ripple 0.020 m/s, holds at 1.0 / 2.0 m/s ==")
    for vh in (1.0, 2.0):
        frev = vh / (2 * np.pi * pm.R_FLY)
        amps = []
        for mode in ("v38", "ff"):
            o = run(lambda t: vh, 40.0, mode, v0=vh, plant_kw=dict(ripple=0.020))
            t0 = 20.0
            t1 = t0 + int((40.0 - t0) * frev) / frev     # integer number of 1x cycles
            m = (o["t"] >= t0) & (o["t"] < t1)
            x = o["i"][m] - np.mean(o["i"][m])           # no DC leakage into the lock-in
            amps.append(lockin(x, o["t"][m], frev))
        print(f"  {vh:.1f} m/s (1x = {frev:.2f} Hz): 1x current v38 {amps[0]:.4f} A, "
              f"ff {amps[1]:.4f} A, ratio {amps[1]/amps[0]:.4f}")


if __name__ == "__main__":
    main()
