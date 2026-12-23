"""Switching simulation of the 6 V (XL4015) and 5 V (TPS54302) converters and the battery plug-in surge.
The chips' inner control loops are not published, so a slow and a fast loop bracket them. The TPS54302 is modelled as peak current mode, the XL4015 as voltage mode.
Everything outside the chip is the board's own."""
import math,json,sys
TR={}
def buck(name,vin,vset,f,L,rl,ron,vd,sync,cer,ce,esr,ilim,kp,ki,load,ss,T,hub=None,rc=0,cm=False):
    n=40; dt=1/f/n; il=v=vc=0.0; q=0.0; hv=[0.0,0.0]; t=0; d=0; out=[]; steps=int(T*f)
    for c in range(steps):
        ref=vset*min(1,t/ss) if ss else vset; e=ref-v; u=kp*e+q; d=min(.98,max(0,u)); iref=min(ilim,max(0,u)) if cm else ilim
        if cm: u=min(max(u,0),ilim) if 0<=u<=ilim else u; d=.95
        if cm and 0<=u<=ilim: q+=ki*e/f
        elif d==u: q+=ki*e/f
        elif (u>1 and e<0) or (u<0 and e>0): q+=ki*e/f
        on=True; lo=9e9; hi=-9e9; pk=0
        for i in range(n):
            if i>=d*n or il>iref: on=False
            sw=vin-il*ron if on else (-il*.05 if sync else (-vd if il>0 else v))
            il+=(sw-v-il*rl)/L*dt
            if il<0 and not sync: il=0.0
            io=0.0
            if hub:
                for h in (0,1):
                    ih=(v-hv[h])/rc; io+=ih; hv[h]+=(ih-load(t,h,hv[h]))/hub*dt
            else: io=load(t,0,v)
            ic=(v-vc)/esr; vc+=ic/ce*dt; v+=(il-io-ic)/cer*dt; t+=dt; lo=min(lo,v); hi=max(hi,v); pk=max(pk,il)
        out.append((t,lo,hi,pk,min(hv) if hub else v,sum((load(t,h,v)) for h in((0,1) if hub else (0,)))))
    return out
def rep(o,a,b): s=[x for x in o if a<=x[0]<b]; return min(x[1] for x in s),max(x[2] for x in s),max(x[3] for x in s),min(x[4] for x in s)
def servo(prof): return lambda t,h,v:(prof(t,h) if v>3 else 0.02)
J=.080   # s: the servos jam here, after the start-up has settled
CASES=[(nm,kp,ki,lab,vin,I) for nm,kp,ki in(('slow loop',.08,300),('fast loop',.30,2500)) for lab,vin,I in(('one servo jams, 3 A',14.8,(3,.2)),('both start together, 2.5 A each',14.8,(2.5,2.5)),('both jammed, 3 A each',14.8,(3,3)),('both jammed, flat battery 12 V',12.0,(3,3)))]
def six(c):
    nm,kp,ki,lab,vin,I=c
    return buck('6V',vin,6.125,180e3,22e-6,.03,.08,.5,False,20e-6,220e-6,.35,7.0,kp,ki,servo(lambda t,h:.1 if t<J else I[h]),0,J+.02,1000e-6,.12)
def main6():
    from multiprocessing import Pool
    with Pool(6) as pool: R=pool.map(six,CASES,1)
    for (nm,_,_,lab,_,_),o in zip(CASES,R):
        TR[f'6V|{nm}|{lab}']=[[x[0]-J,x[1],x[2],x[4]] for x in o if x[0]>J-.003]
        s=rep(o,0,J-.002); r=rep(o,J-.0015,J); p=rep(o,J,J+.02); e=rep(o,J+.0195,J+.02); f=rep(o,J-.004,J-.0035)
        print(f"6V {nm:9s} {lab:32s} start peak {s[1]:.2f} V | settled before jam: drift {1000*abs(r[3]-f[3]):.0f} mV | ripple {1000*max(x[2]-x[1] for x in o if J-.0015<x[0]<J):.0f} mV | dip: board {p[0]:.2f} V, servo {p[3]:.2f} V, coil {p[2]:.1f} A | after 20 ms servo {e[3]:.2f} V")
def rest():
    for nm,kp,ki in(('slow loop',3.3,39e3),('fast loop',8.8,275e3)):
        o=buck('5V',14.8,5.10,400e3,22e-6,.03,.085,0,True,35e-6,1e-3,1e6,4.5,kp,ki,lambda t,h,v:.2 if t<.010 else .8,.005,.014,cm=True)
        TR[f'5V|{nm}']=[[x[0],x[1],x[2],x[4]] for x in o]
        s=rep(o,0,.009); r=rep(o,.009,.0099); p=rep(o,.010,.014); print(f"5V {nm} start peak {s[1]:.2f} V | ripple {1000*(r[1]-r[0]):.0f} mV | 0.2 -> 0.8 A step: min {p[0]:.2f} V max {p[1]:.2f} V")
    # battery plug-in: 16.8 V, wire inductance, board ceramics (about a third left at 16.8 V) + 3 x 220 uF electrolytics, TVS SMBJ18A
    for Lw in(.5e-6,1e-6,2e-6):
        for Rb in(.05,.15):
            i=v=0.0; vc=0.0; dt=2e-8; pk=ip=0
            for _ in range(20000):
                itv=max(0,(v-20.0)/.25); i+=(16.8-v-i*Rb)/Lw*dt; ic=(v-vc)/(.35/3); vc+=ic/660e-6*dt; v+=(i-ic-itv)/30e-6*dt; pk=max(pk,v); ip=max(ip,i)
            print(f"plug-in: wire {Lw*1e6:.1f} uH, {Rb} ohm -> peak {pk:.1f} V, {ip:.0f} A")
    if len(sys.argv)>1: json.dump(TR,open(sys.argv[1],'w'))
if __name__=='__main__': main6(); rest()
