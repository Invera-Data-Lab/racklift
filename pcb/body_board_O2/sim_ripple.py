"""ngspice (KiCad's library) comparison of old / new capacitor paths. Inductance from the routed length (microstrip over GND, 1.6 mm FR4)."""
import ctypes as C,json,math,sys
S=sys.argv[1]; lib=C.CDLL('/Applications/KiCad/KiCad.app/Contents/Frameworks/libngspice.0.dylib'); buf=[]
SC=C.CFUNCTYPE(C.c_int,C.c_char_p,C.c_int,C.c_void_p); EX=C.CFUNCTYPE(C.c_int,C.c_int,C.c_bool,C.c_bool,C.c_int,C.c_void_p)
sc=SC(lambda s,i,u:(buf.append(s.decode(errors='replace')),0)[1]); st=SC(lambda s,i,u:0); ex=EX(lambda *a:0)
lib.ngSpice_Init(sc,st,ex,None,None,None,None)
def cmd(c): lib.ngSpice_Command(c.encode())
def circ(lines):
  a=(C.c_char_p*(len(lines)+1))(*[l.encode() for l in lines],None); lib.ngSpice_Circ(a)
def meas(c,name):
  buf.clear(); cmd(c)
  for l in buf:
    if name in l and '=' in l: return float(l.split('=')[1].split()[0])
  raise SystemExit('measure failed: '+c+' '+str(buf))
o,n=[json.load(open(f'{S}/p_{k}.json')) for k in('old','new')]
def LR(*ps):
  L=1.5; R=0.01
  for p in ps: L+=p['mm']*0.2*math.log(5.98*1.6/(0.8*p['w']+0.035))+1.0*p['vias']; R+=p['mm']*0.0005/p['w']
  return L,R
# name, legs, C uF, pulse mA, edge ns, Lfeed nH (None: the capacitor is the only source)
T=[('C7 analog',['C7 analog'],.1,5,5,20),('C7 digital',['C7 digital'],.1,10,5,20),('C5',['C5'],.1,20,5,20),('C_TIO',['C_TIO'],.1,20,5,20),('C_LDO2',['C_LDO2'],22,100,20,20),
   ('C_5VO',['C_5VO'],4.7,50,10,None),('C_CP',['C_CP','C_CP b'],.022,100,10,None),('C_VCP',['C_VCP','C_VCP b'],.1,100,10,None)]
for f in (1,.5): 
  print(f'--- chip current edges x{1/f:g} faster' if f!=1 else '--- base case')
  for name,legs,c,i,e,lf in T:
    r=[]
    for d in(o,n):
      L,R=LR(*[d[k] for k in legs]); e2=e*f
      net=['* cap',f'Lc pin a {L}n',f'Rc a b {R}',f'Cc b 0 {c}u ic=0',f'Ip pin 0 PULSE(0 {i}m 5n {e2}n {e2}n 20n 1)','Rd pin 0 1k','Cd pin 0 100p']
      if lf: net+=['Vr r 0 DC 0 AC 1',f'Lf r q {lf}n','Rf q pin 0.05']
      circ(net+['.tran 0.05n 100n uic','.end']); cmd('run'); dip=-meas('meas tran vm min v(pin)','vm')*1000
      if lf: cmd('ac dec 200 100k 100meg'); a=[meas(f'meas ac g{k} find vdb(pin) at={q}',f'g{k}') for k,q in((1,'400k'),(2,'20meg'))]
      else: a=None
      cmd('destroy all'); cmd('remcirc'); r.append((L,dip,a))
    (L1,d1,a1),(L2,d2,a2)=r
    print(f'{name:11s} L {L1:5.1f}->{L2:5.1f} nH  dip {d1:6.1f}->{d2:6.1f} mV  x{d1/d2:.1f}', '' if not a1 else ' rail noise at pin: 400k %.2f->%.2f, 20M %.2f->%.2f'%tuple(10**(v/20) for v in(a1[0],a2[0],a1[1],a2[1])))
