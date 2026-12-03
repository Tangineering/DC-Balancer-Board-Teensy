"""Figures for the 2026-12-02 rig-change briefing.

Run from the folder that holds results.json (written by ana.py) and the load.py caches:
    C:/Users/ricky/miniforge3/python.exe figs.py <output folder>
"""
import json, sys, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.signal import welch
from load import load

OUT = sys.argv[1]
R = json.load(open("results.json"))
C = {"A": "#0072B2", "B": "#E69F00", "C": "#009E73"}
LAB = {"A": "A: flywheels in phase, encoder on rear shaft",
       "B": "B: flywheels 180 deg apart, encoder on rear shaft",
       "C": "C: flywheels 180 deg apart, encoder on front shaft"}
FF = "Feedforward + feedback"
FB = "Feedback only"
LOGS = {FF: ["RL0244", "RL0264", "RL0269"], FB: ["RL0245", "RL0265", "RL0271"]}
EXCL = {"RL0264", "RL0269", "RL0271"}  # 1.0 m/s hold overlapped by the motor-controller start-up stall
WHEEL_R = 0.0762
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150})


def profile_time(D):
    t = D["t"]; j = np.flatnonzero(D["v_sp"] > 0.005)[0]
    return t - t[j] + 3.0


# ---- Figure 1: once-per-rev current against hold speed
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
for a, title in zip(ax, [FF, FB]):
    for s, n in zip("ABC", LOGS[title]):
        H = R[n]["holds"]; v = [h["v"] for h in H]; I = [h["I1x"] for h in H]
        if n in EXCL: v, I = v[1:], I[1:]
        a.plot(v, I, "o-", color=C[s], label=LAB[s])
    if title == FB:
        H = R["RL0261"]["holds"]
        a.plot([h["v"] for h in H], [h["I1x"] for h in H], "s--", mfc="none", color=C["A"],
               label="A: repeat run, firmware built without feedforward")
    a.set_title(title); a.set_xlabel("Hold speed [m/s]"); a.set_xticks([1.0, 1.5, 2.2, 2.7])
    a.set_ylim(0, 0.65); a.grid(alpha=.3)
ax[0].set_ylabel("Once-per-rev motor current [A]")
h, l = ax[1].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=2, fontsize=7.5, frameon=False)
fig.tight_layout(rect=(0, 0.2, 1, 1)); fig.savefig(OUT + "/fig1_1x_vs_speed.png"); plt.close(fig)

# ---- Figure 2: current spectrum at the 1.5 m/s hold
fr = 1.5 / (2 * np.pi * WHEEL_R)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
for a, title in zip(ax, [FF, FB]):
    for s, n in zip("ABC", LOGS[title]):
        D = load(n); tau = profile_time(D)
        m = (tau >= 20) & (tau < 26); g = np.arange(20, 26, 0.002); I = np.interp(g, tau[m], D["I_cmd"][m])
        f, P = welch(I - I.mean(), fs=500, nperseg=1500); k = (f >= 0.5) & (f <= 15)
        a.semilogy(f[k], np.sqrt(P[k]), color=C[s], label="State " + s)
    for mult, ls, txt, y in [(1, "--", "once per rev", 2.0), (2, ":", "twice per rev", 0.9)]:
        a.axvline(mult * fr, color="0.4", ls=ls, lw=0.8)
        a.text(mult * fr + 0.15, y, "%s\n%.2f Hz" % (txt, mult * fr), fontsize=7, color="0.3")
    a.set_title(title); a.set_xlabel("Frequency [Hz]"); a.set_xlim(0.5, 15)
    a.grid(alpha=.3, which="both"); a.legend(fontsize=7, loc="upper right", frameon=False)
ax[0].set_ylabel("Motor current spectrum [A/sqrt(Hz)]"); ax[0].set_ylim(5e-3, 4)
fig.tight_layout(); fig.savefig(OUT + "/fig2_spectrum_1p5.png"); plt.close(fig)

# ---- Figure 3: current over three revolutions at the 2.2 m/s hold
fig, ax = plt.subplots(figsize=(7.2, 2.8))
for s, n in zip("ABC", LOGS[FF]):
    D = load(n); tau = profile_time(D)
    m = (tau >= 31) & (tau < 37); th = 2 * np.pi * D["encoder_pos"][m] / 180.0
    if th[-1] < th[0]: th = -th
    rev = (th - th[0]) / (2 * np.pi); sel = rev <= 3; I = D["I_cmd"][m]
    ax.plot(rev[sel], (I - I.mean())[sel], color=C[s], lw=0.8,
            label="State %s: once-per-rev %.2f A" % (s, R[n]["holds"][2]["I1x"]))
ax.set_xlabel("Shaft revolutions"); ax.set_ylabel("Motor current minus mean [A]")
ax.set_xlim(0, 3); ax.grid(alpha=.3)
ax.legend(fontsize=7.5, frameon=False, loc="upper right", ncol=3, bbox_to_anchor=(1, 1.18))
fig.tight_layout(); fig.savefig(OUT + "/fig3_icmd_vs_angle.png"); plt.close(fig)

# ---- Figure 4: drive cycles (values from cyc.py)
cyc = {"FTP-75 cycle\n(feedforward\n+ feedback)": {"I": [0.354, 0.296, 0.117], "e": [0.01570, 0.01427, 0.01318]},
       "Energy-management\nrun (feedback\nonly)": {"I": [0.351, 0.299, 0.108], "e": [0.01630, 0.01493, 0.01376]}}
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9))
x = np.arange(2); w = 0.26
for i, s in enumerate("ABC"):
    ax[0].bar(x + (i - 1) * w, [cyc[k]["I"][i] for k in cyc], w, color=C[s], label="State " + s)
    ax[1].bar(x + (i - 1) * w, [1000 * cyc[k]["e"][i] for k in cyc], w, color=C[s], label="State " + s)
for a, yl in zip(ax, ["Once-per-rev motor current [A]", "RMS speed-tracking error [mm/s]"]):
    a.set_xticks(x); a.set_xticklabels(list(cyc), fontsize=7.5); a.set_ylabel(yl); a.grid(alpha=.3, axis="y")
ax[1].set_ylim(0, 18)
h, l = ax[0].get_legend_handles_labels(); fig.legend(h, l, fontsize=8, frameon=False, ncol=3, loc="upper center")
fig.tight_layout(rect=(0, 0, 1, 0.92)); fig.savefig(OUT + "/fig4_cycles.png"); plt.close(fig)


# ---- Figures 5 and 6: time traces (reference and speed, tracking error, motor current), states A/B/C overlaid
def traces(logs, t0, t1, fname):
  with plt.rc_context({"font.size": 11.5}):
    fig, ax = plt.subplots(3, 1, figsize=(7.2, 4.6), sharex=True)
    for i, (s, n) in enumerate(zip("ABC", logs)):
        D = load(n); t = D["t"]; j = np.flatnonzero(D["v_sp"] > 0.005)[0]; tau = t - t[j]
        m = (tau >= t0) & (tau <= t1)
        if i == 0:
            ax[0].plot(tau[m], D["v_sp"][m], color="k", lw=1.2, ls="--", label="Reference", zorder=5)
        ax[0].plot(tau[m], D["v_act"][m], color=C[s], lw=0.8, label="State " + s)
        ax[1].plot(tau[m], 1000 * (D["v_act"][m] - D["v_sp"][m]), color=C[s], lw=0.8)
        ax[2].plot(tau[m], D["I_cmd"][m], color=C[s], lw=0.8)
    ax[0].set_ylabel("Speed [m/s]"); ax[1].set_ylabel("Tracking error\n[mm/s]"); ax[2].set_ylabel("Motor current\ncommand [A]")
    ax[1].axhline(0, color="0.3", lw=0.6)
    ax[2].set_xlabel("Time from start of motion [s]"); ax[2].set_xlim(t0, t1)
    for a in ax: a.grid(alpha=.3)
    ax[0].legend(fontsize=10, frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(); fig.savefig(OUT + "/" + fname); plt.close(fig)


traces(LOGS[FF], 30.0, 32.0, "fig5_trace_constant_speed.png")   # 2.2 m/s hold (profile time 33-35 s)
traces(["RL0246", "RL0266", "RL0272"], 166.0, 170.0, "fig6_trace_ftp75.png")

print("ok")
