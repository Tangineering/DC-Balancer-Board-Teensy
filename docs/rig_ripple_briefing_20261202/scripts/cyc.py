import numpy as np, glob, os
from scipy.signal import butter, filtfilt
ROOT="C:/Life Ops/School/Thesis/DC-Balancer-Board-Teensy/logs/"
L={"RL0246":"plan_fw39-bench_20261202_134354/07_*","RL0247":"plan_fw39-bench_20261202_134354/08_*","RL0262":"plan_fw39-ffoff_20261202_145223/02_*",
   "RL0266":"plan_fw39-bench_20261202_165139/07_*","RL0260":"plan_fw39-bench_20261202_134354/13_*","RL0268":"plan_fw39-bench_20261202_165139/13_*",
   "RL0272":"plan_fw39-bench_20261202_173610/07_*","RL0274":"plan_fw39-bench_20261202_173610/13_*","RL0273":"plan_fw39-bench_20261202_173610/09_*",
   "RL0248":"plan_fw39-bench_20261202_134354/09_*","RL0267":"plan_fw39-bench_20261202_165139/09_*","RL0263":"plan_fw39-ffoff_20261202_145223/03_*"}
COLS=["t_us","v_sp","v_act","I_cmd","encoder_pos","drive_tick_seq","loop_period_max_us","V_batt"]
def load(n):
    f=glob.glob(ROOT+L[n]+"/"+n+"/"+n+".csv")[0]; npz=n+"_c.npz"
    if os.path.exists(npz): z=np.load(npz); return {c:z[c] for c in z.files}
    hdr=open(f).readline().strip().split(","); idx=[hdr.index(c) for c in COLS]
    a=np.loadtxt(f,delimiter=",",skiprows=1,usecols=idx)
    D={c:a[:,i] for i,c in enumerate(COLS)}; t=D["t_us"].astype(np.int64)
    if np.any(np.diff(t)<0): t=np.unwrap(t,period=2**32)
    D["t"]=(t-t[0])/1e6; np.savez(npz,**D); return D
b,a=butter(4,25/250,btype="high")
for n in L:
    D=load(n); t=D["t"]; k=np.flatnonzero(D["v_sp"]>0.005); t0,t1=t[k[0]],t[k[-1]]
    tk=np.flatnonzero(np.diff(D["drive_tick_seq"])!=0)+1
    g=np.arange(t0,t1,0.002); ix=np.searchsorted(t,g,side="right")-1; Ig=D["I_cmd"][ix]; Ih=filtfilt(b,a,Ig)
    m=(t>=t0+2)&(t<=t1); e=D["v_act"][m]-D["v_sp"][m]
    th=2*np.pi*D["encoder_pos"]/180.0
    # angle-domain 1x: residual from 0.5 s moving average, samples with v_act>0.8
    v=D["v_act"]; I=D["I_cmd"]
    def ma(y,w=0.5):
        cs=np.r_[0,np.cumsum(y)]; lo=np.searchsorted(t,t-w/2); hi=np.searchsorted(t,t+w/2); return (cs[hi]-cs[lo])/np.maximum(hi-lo,1)
    sel=(t>=t0+2)&(t<=t1)&(v>0.8)
    def amp(y):
        r=(y-ma(y))[sel]; T=th[sel]; A=np.c_[np.cos(T),np.sin(T)]; c,*_=np.linalg.lstsq(A,r,rcond=None); return np.hypot(*c)
    st=np.flatnonzero(D["loop_period_max_us"][(t>1)]>1000)
    print("%s Run %.1fs  RMS(v_act-v_sp) %.5f  HP I_cmd std %.4f  1x I %.3f A  1x v %.4f  (v>0.8: %.0f%%)  stalls>1ms %d  Vbatt %.2f"%(n,t1-t0,np.sqrt(np.mean(e**2)),Ih[(g>t0+0.3)].std(),amp(I),amp(v),100*sel.sum()/m.sum(),len(st),np.median(D["V_batt"][m])))
