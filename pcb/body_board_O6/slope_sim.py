"""How fast VBAT rises when the main switch closes. The TMC2209 datasheet wants under 1 V/us. Battery wires: L, R; board: 3 x 220 uF (0.35 ohm each)
+ ceramics (about 30 uF left at 16.8 V). Second part: the same with a pre-charge resistor used first, then the main switch."""
def run(V,L,R,v0=0.0,T=4e-3):
    i=0.;v=v0;c=v0;dt=2e-9 if L<1e-6 else 5e-9;w=int(2e-7/dt);h=[];best=0;pk=0;n=int(min(T,2e-4)/dt)
    for k in range(n):
        i=max(0,i+(V-v-i*R)/L*dt); ic=(v-c)/(.35/3); c+=ic/660e-6*dt; v+=(i-ic)/30e-6*dt; pk=max(pk,i)
        if k%w==0: h.append(v); best=max(best,(h[-1]-h[-2])/(w*dt)*1e-6 if len(h)>1 else 0)
    return best,pk
if __name__=='__main__':
    for L in(.5e-6,1e-6,2e-6):
        for R in(.08,.15): b,p=run(16.8,L,R); print(f"switch straight on: wires {L*1e6:.1f} uH, {R} ohm -> {b:.2f} V/us, {p:.0f} A")
    b,p=run(16.8,1e-6,10); print(f"through a 10 ohm pre-charge resistor -> {b:.3f} V/us, {p:.1f} A")
    b,p=run(16.8,.5e-6,.08,v0=15.5); print(f"main switch after pre-charge (board at 15.5 V) -> {b:.2f} V/us, {p:.0f} A")
