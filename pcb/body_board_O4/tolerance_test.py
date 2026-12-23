"""Monte Carlo of the supply, limit and measuring circuits (100 000 boards): every part anywhere inside its tolerance.
Resistors 1 %. Chip references: TPS54302 0.596 V +-2.5 %, XL4015 1.25 V +-2 %, AP2112K 3.3 V +-1.5 %, DRV8871 64 kV +-8 %."""
import random
random.seed(1); N=100000; U=random.uniform; r=lambda v,t=.01:v*U(1-t,1+t); par=lambda a,b:a*b/(a+b)
def show(n,f,lo,hi,u):
    v=sorted(f() for _ in range(N)); bad=sum(x<lo or x>hi for x in v); print(f"{'OK ' if not bad else 'BAD'} {n:46s} {v[0]:.3f} .. {v[N//2]:.3f} .. {v[-1]:.3f} {u}  (allowed {lo} .. {hi}; {bad} of {N} outside)")
v5=lambda:.596*U(.975,1.025)*(1+r(100e3)/par(r(20e3),r(39e3))); v6=lambda:1.25*U(.98,1.02)*(1+r(39e3)/r(10e3))
show('5 V supply',v5,4.75,5.5,'V'); show('6 V servo supply',v6,4.8,8.4,'V'); show('3.3 V supply',lambda:3.3*U(.985,1.015),3.0,3.6,'V')
show('3.3 V regulator input, worst diode, 5 V rail',lambda:v5()-U(.3,.55),3.3*1.015+.4,6.0,'V'); show('3.3 V regulator input, USB only (4.4-5.25 V)',lambda:U(4.4,5.25)-U(.3,.55),3.3*1.015+.4,6.0,'V')
show('motor current limit',lambda:64*U(.92,1.08)/r(24),1.4*1.2,3.6,'A'); show('battery reading pin at 16.8 V',lambda:16.8*r(20e3)/(r(20e3)+r(100e3)),0,3.1,'V')
show('49E Hall reading pin, sensor at 4.2 V',lambda:4.2*r(20e3)/(r(20e3)+r(10e3)),0,3.1,'V'); show('49E pin if the sensor output sits at the 5 V rail',lambda:v5()*r(20e3)/(r(20e3)+r(10e3)),0,3.6,'V')
for R in (10e3,2.2e3):   # DRV8871: a low is guaranteed only below 0.5 V
    show(f'H2 IN2 during reset, R_PD15 = {R/1e3:g} k',lambda:3.3*(lambda d:d/(d+U(30e3,80e3)))(par(r(R),U(60e3,140e3))),0,.5,'V')
