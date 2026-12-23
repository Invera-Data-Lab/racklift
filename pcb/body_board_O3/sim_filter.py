"""ngspice (KiCad's library): how much 3.3 V rail ripple reaches the HX711 analog pin, REV O2 (no filter) vs O3 (10R + 10uF).
Values: load cell 1 k + HX711 about 1.5 mA, 10 uF taken as 8 uF at 3.3 V, 5 mohm; 3 nH per capacitor path."""
import ctypes as C
lib=C.CDLL('/Applications/KiCad/KiCad.app/Contents/Frameworks/libngspice.0.dylib'); buf=[]
SC=C.CFUNCTYPE(C.c_int,C.c_char_p,C.c_int,C.c_void_p); EX=C.CFUNCTYPE(C.c_int,C.c_int,C.c_bool,C.c_bool,C.c_int,C.c_void_p)
sc=SC(lambda s,i,u:(buf.append(s.decode(errors='replace')),0)[1]); st=SC(lambda s,i,u:0); ex=EX(lambda *a:0); lib.ngSpice_Init(sc,st,ex,None,None,None,None)
cmd=lambda c:lib.ngSpice_Command(c.encode())
def val(c,n):
    buf.clear(); cmd(c)
    for l in buf:
        if n in l and '=' in l: return float(l.split('=')[1].split()[0])
    raise SystemExit('measure failed '+str(buf))
for name,filt in (('O2 no filter',['Rj m pin 0.01']),('O3 filter',['Rf m pin 10','Lc pin a 3n','Rc a b 5m','Cc b 0 8u'])):
    n=['* f','Vr r 0 DC 3.3 AC 1','Lf r q 20n','Rq q m 0.05']+filt+['L7 pin c 3.3n','R7 c d 20m','C7 d 0 0.1u','Rlc pin 0 1k','Ihx pin 0 1.5m','.end']
    lib.ngSpice_Circ((C.c_char_p*(len(n)+1))(*[x.encode() for x in n],None)); cmd('op'); v=val('print v(pin)','v(pin)'); cmd('ac dec 200 1k 100meg')
    print(name,'DC %.3f V'%v,{q:round(10**(val(f'meas ac g{i} find vdb(pin) at={q}',f'g{i}')/20),5) for i,q in enumerate(('1k','10k','100k','400k','2meg','20meg'))})
    cmd('destroy all'); cmd('remcirc')
