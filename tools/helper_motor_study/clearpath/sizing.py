import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _HERE)
_sys.path.insert(0, _os.path.normpath(_os.path.join(_HERE, '..', '..')))   # tools/
import sys, math, numpy as np
import ftp75_profile as P
tab=[x for x in vars(P).values() if isinstance(x,(list,tuple)) and len(x)>100][0]
VPK=2.38988
t=np.array([a for a,b in tab]); v=np.array([b for a,b in tab])*VPK/3.0
dt=1e-3; tt=np.arange(t[0],t[-1],dt); vv=np.interp(tt,t,v); a=np.gradient(vv,dt)
K=(3.5/2242)*(0.033/0.35)*0.5*1.28*0.351*2.323/(0.033/0.35)**2
mov=vv>0.25
print("cycle s",tt[-1]-tt[0],"moving frac",mov.mean(),"amax",a.max(),"amin",a.min(), "a rms moving", np.sqrt(np.mean(a[mov]**2)))
for th,lab in ((1.095,'cold'),(0.90,'warm')):
    F=np.where(mov, th*(1.45+1.18*np.sqrt(vv)) - K*vv**2, 0)
    print(lab,"Fh max %.2f mean(moving) %.2f rms(all) %.2f"%(F.max(),F[mov].mean(),np.sqrt(np.mean(F**2))))
J_rot=0.1e-4
for rt in (0.020,0.025,0.03175,0.040):
    # tire: aluminium hub + urethane tread, width 15 mm, solid disc approx density 1.6e3 avg
    m_t=1600*math.pi*rt**2*0.015; J_t=0.5*m_t*rt**2
    Jt=J_rot+J_t+2e-6  # + set-screw hub
    Fcold=1.095*(1.45+1.18*math.sqrt(VPK)); Fdes=1.25*Fcold
    Frms=np.sqrt(np.mean(np.where(mov,1.095*(1.45+1.18*np.sqrt(vv)),0)**2))
    print(f"rt {rt*1e3:5.2f} mm: tire m {m_t*1e3:4.0f} g J {Jt*1e6:5.1f} kg mm2 -> m_refl {Jt/rt**2*1e3:5.1f} g ({100*Jt/rt**2/3.5:4.2f}% of 3.5 kg); "
          f"tau(1.25xcold peak {Fdes:.2f} N) {Fdes*rt*1e3:5.1f} mNm = {Fdes*rt/0.2*100:4.1f}% cont / {Fdes*rt/0.8*100:4.1f}% peak; tau_rms cold {Frms*rt*1e3:4.1f} mNm ({Frms*rt/0.2*100:3.0f}% cont, I2R {100*(Frms*rt/0.2)**2:3.0f}%); "
          f"rpm@2.39 {VPK/(2*math.pi*rt)*60:5.0f}, rim v @4000rpm {4000/60*2*math.pi*rt:5.1f} m/s; 1 mNm -> {1e-3/rt*1e3:4.1f} mN rim; 5 mN rim = {5e-3*rt*1e3:5.3f} mNm ({5e-3*rt/0.8*1e2:6.4f}% of peak)")
