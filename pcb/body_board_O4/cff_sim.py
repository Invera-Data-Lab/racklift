"""6 V converter with the XL4015's own loop from its datasheet block diagram: error amp into 20 k + 3.3 nF, 7 A limit, no soft start.
Only the loop gain is not published, so it is swept; the datasheet's own 5 V circuit (47 uH, 330 uF, CFF 33 nF) shows which gains are believable.
Compares the board without and with a feed-forward capacitor (CFF) across R_6VH: switch-on peak, and ringing after a 0.1 -> 2 A step."""
import math
from multiprocessing import Pool
def sim(vin,L,R1,R2,cff,cer,ce,esr,hub,gain,T=.05,step=.035,i0=.1,i1=2.0):
    f=180e3; n=30; dt=1/f/n; il=v=vc=0.; hv=0.; ci=0.; vf=0.; o=[]; t=0; vset=1.25*(1+R1/R2)
    for c in range(int(T*f)):
        fb=(v-vf); e=1.25-fb                              # vf: voltage on CFF / R1
        u=gain*(e+ci); 
        if 0<u<1 or (u>=1 and e<0) or (u<=0 and e>0): ci+=e/f/(20e3*3.3e-9)
        d=min(1,max(0,u)); on=True; hi=-9; lo=9e9
        for i in range(n):
            if i>=d*n or il>7: on=False
            sw=vin-il*.07 if on else (-.5 if il>0 else v)
            il=max(0,il+(sw-v-il*.03)/L*dt); io=(i1 if t>step else i0) if v>3 else .02
            if hub: ih=(v-hv)/.06; hv+=(ih-io)/2000e-6*dt; io=ih
            ic=(v-vc)/esr; vc+=ic/ce*dt; v+=(il-io-ic)/cer*dt
            g=(v-vf)/R2-vf/R1; vf=vf+g/cff*dt if cff else v*R1/(R1+R2); t+=dt; hi=max(hi,v); lo=min(lo,v)
        o.append((t,lo,hi))
    pk=max(x[2] for x in o); s=[x for x in o if step-.003<x[0]<step]; e=[x for x in o if x[0]>T-.003]
    return pk/vset*6.125,1000*(max(x[2] for x in s)-min(x[1] for x in s)),1000*(max(x[2] for x in e)-min(x[1] for x in e)),min(x[1] for x in o if x[0]>step)/vset*6.125
B=dict(vin=14.8,L=22e-6,R1=39e3,R2=10e3,cer=20e-6,ce=220e-6,esr=.35)
K=[('datasheet circuit',dict(vin=14.8,L=47e-6,R1=10e3,R2=3.3e3,cff=33e-9,cer=1e-6,ce=330e-6,esr=.1,hub=False))]
for h in(False,True):
    for c in(0,10e-9,22e-9): K.append((f"board, hubs {'on ' if h else 'off'}, CFF {c*1e9:.0f} nF",dict(B,cff=c,hub=h)))
G=(.1,.3,1,3,10)
def run(a): return sim(gain=a[1],**a[0])
if __name__=='__main__':
    J=[(k,g) for _,k in K for g in G]
    with Pool(6) as p: R=p.map(run,J,1)
    print('each cell: switch-on peak V / wobble at 0.1 A mV / wobble at 2 A mV / lowest V after the load step   (datasheet circuit scaled to 6.1 V)')
    print(f"{'loop gain':34s}"+''.join(f"{g:>24}" for g in G))
    for i,(l,_) in enumerate(K): print(f"{l:34s}"+''.join(f"{'%.2f/%.0f/%.0f/%.2f'%R[i*len(G)+j]:>24}" for j in range(len(G))))
