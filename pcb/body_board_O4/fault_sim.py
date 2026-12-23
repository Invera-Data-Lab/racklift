"""What-if faults on the body board's battery and USB inputs (ngspice from KiCad). Board parts: Q_REV AO4407A, D_ZREV 10 V,
R_GREV 100k, D_TVS SMBJ18A, 3 x 220 uF + ceramics on VBAT, D_USB / D_5V SS54 into V5_LOGIC. Models are datasheet-level estimates."""
import ctypes as C
lib=C.CDLL('/Applications/KiCad/KiCad.app/Contents/Frameworks/libngspice.0.dylib'); buf=[]
SC=C.CFUNCTYPE(C.c_int,C.c_char_p,C.c_int,C.c_void_p); EX=C.CFUNCTYPE(C.c_int,C.c_int,C.c_bool,C.c_bool,C.c_int,C.c_void_p)
sc=SC(lambda s,i,u:(buf.append(s.decode(errors='replace')),0)[1]); st=SC(lambda s,i,u:0); ex=EX(lambda *a:0); lib.ngSpice_Init(sc,st,ex,None,None,None,None)
cmd=lambda c:lib.ngSpice_Command(c.encode())
def run(net,tran,ms,lets=()):
    n=['* f']+net+[tran,'.end']; buf.clear(); lib.ngSpice_Circ((C.c_char_p*(len(n)+1))(*[x.encode() for x in n],None)); cmd('run'); o={}
    for l in lets: cmd('let '+l)
    for k,m in ms.items():
        buf.clear(); cmd(f'meas tran {k} {m}'); v=[l for l in buf if l.replace('stdout ','').startswith(k) and '=' in l]
        o[k]=float(v[0].split('=')[1].split()[0]) if v else None
        if o[k] is None: raise SystemExit(f'{k} failed: {buf}')
    cmd('destroy all'); cmd('remcirc'); return o
# P-FET: drain = battery side, source = board side
FET=['M1 vb g vb2 vb2 PF W=1 L=1u','.model PF PMOS(VTO=-1.8 KP=2.2e-5 LAMBDA=0.01 IS=1e-10)','Vsns vb2 v 0','Rg g 0 100k','Dz g v DZ','.model DZ D(BV=10 IBV=1m IS=1e-14)',
     'Dt 0 v DT','.model DT D(BV=20 IBV=1m RS=0.2 IS=1e-12)','C1 v e1 660u','Re e1 0 0.12','C2 v 0 30u']
B=lambda a,b,ic,load:['Vb s 0 PWL(0 %g 1m %g 1.001m %g)'%(a,a,b),'Rb s s1 0.08','Lb s1 vb 1u','Vm vbx vb 0']+[('Rl v 0 %g'%load) if load else 'Rl v 0 100k']+FET
for lab,a,b,load in(('battery plugged in backwards (board empty)',0,-16.8,0),('battery swapped backwards while the board is still charged',16.8,-16.8,0),('battery plugged in the right way, 4 A load',0,16.8,4.2)):
    ic='uic' if a==0 else ''
    r=run(B(a,b,a,load),f'.tran 0.2u 12m 0 0.5u {ic}',dict(vmin='min v(v)',vmax='max v(v)',vend='find v(v) at=11.9m',gsmin='min gs',dsmax='max ds from=1.01m to=12m',ipk='max ib',iend='find i(Lb) at=11.9m',drop='find dv at=11.9m'),('gs=v(g)-v(v)','ds=abs(v(vb)-v(v))','ib=abs(i(Lb))','dv=v(vb)-v(v)'))
    print(f"{lab}: board supply {r['vmin']:.2f} .. {r['vmax']:.2f} V, at the end {r['vend']:.2f} V | FET gate {r['gsmin']:.1f} V (max 25), across FET {r['dsmax']:.1f} V (max 30) | battery current peak {r['ipk']:.1f} A, end {r['iend']:.2f} A, drop {1000*r['drop']:.0f} mV")
SS='.model SS D(IS=4e-6 N=1.05 RS=0.03 BV=45)'
for lab,u,f in(('USB only, no battery',5.0,0),('battery only',0,5.1),('USB and battery together',5.0,5.1),('weak USB 4.5 V and battery',4.5,5.1)):
    net=[f'Vu u0 0 {u}' if u else 'Vu u0 0 0','Ru u0 u 0.15',f'Vf f0 0 {f}' if f else 'Rf0 f0 0 1k','Rf f0 f 0.02','Du u l SS','Df f l SS',SS,'Il l 0 0.35','Rl l 0 10k']
    r=run(net,'.tran 10u 1m',dict(vl='find v(l) at=0.9m',iu='find i(Vu) at=0.9m',vf='find v(f) at=0.9m'))
    print(f"{lab}: logic input {r['vl']:.2f} V (needs 3.75) | current from the laptop {-1000*r['iu']:.1f} mA | 5 V rail {r['vf']:.2f} V")
