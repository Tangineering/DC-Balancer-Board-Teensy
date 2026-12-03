from load import *
import numpy as np
from scipy.signal import welch
for n in ["RL0244","RL0264","RL0269","RL0245","RL0265","RL0271"]:
    D=load(n); t=D["t"]; j=np.flatnonzero(D["v_sp"]>0.005)[0]; tau=t-t[j]+3.0
    for h0,h1,v in [(20,26,1.5),(42,48,2.7)]:
        m=(tau>=h0)&(tau<h1); g=np.arange(h0,h1,0.002); I=np.interp(g,tau[m],D["I_cmd"][m])
        f,P=welch(I-I.mean(),fs=500,nperseg=1500); fr=v/(2*np.pi*0.0762)
        band=lambda a,b: np.sqrt(np.sum(P[(f>=a)&(f<b)])*(f[1]-f[0]))
        top=np.argsort(P*(f>0.5))[::-1][:4]
        print(n,v,"fr %.2f"%fr,"rms 0.5-8Hz %.3f 8-40 %.3f 40-250 %.3f"%(band(0.5,8),band(8,40),band(40,250)),"peaks",["%.1fHz/%.3f"%(f[k],np.sqrt(P[k]*(f[1]-f[0]))) for k in top])
