"""Is a part missing? Every external part the chip datasheets ask for, looked up on the board (KiCad Python: datasheet_test.py <board>).
Each line: chip pin, the part's other end (a net, or another pin of the chip), kind, smallest and largest value, largest distance mm, source."""
import sys, re, math
import pcbnew
u, n, p, k = 1e-6, 1e-9, 1e-12, 1e3
NEED = [
 ('U_6V.5', 'GND', 'C', 100*u, 1e-2, 40, 'XL4015 fig 4 CIN'), ('U_6V.5', 'GND', 'C', 1*u, 50*u, 6, 'XL4015 fig 4 C1'), ('U_6V.4', 'U_6V.5', 'C', .9*u, 1.1*u, 10, 'XL4015 pin 4'),
 ('U_6V.2', '+6V', 'C', 5*n, 40*n, 12, 'XL4015 fig 4 CFF'), ('L2.2', 'GND', 'C', 200*u, 1e-2, 20, 'XL4015 fig 4 COUT'),
 ('U_5V.3', 'GND', 'C', 9*u, 50*u, 3, 'TPS54302 7.2.3.1'), ('U_5V.3', 'GND', 'C', 90*n, 110*n, 5, 'TPS54302 7.2.3.1 C2'), ('U_5V.6', 'U_5V.2', 'C', 90*n, 110*n, 3, 'TPS54302 7.2.3.2'),
 ('U_5V.4', '+5V', 'C', 50*p, 100*p, 10, 'TPS54302 table 7-2'), ('L1.2', 'GND', 'C', 20*u, 1e-3, 15, 'TPS54302 table 7-2 COUT'),
 ('U_TMC.22', 'GND', 'C', 90*n, 110*n, 5, 'TMC2209 fig 3.1'), ('U_TMC.28', 'GND', 'C', 90*n, 110*n, 5, 'TMC2209 fig 3.1 (second)'), ('U_TMC.22', 'GND', 'C', 100*u, 1e-2, 20, 'TMC2209 3.1'),
 ('U_TMC.4', 'U_TMC.5', 'C', 20*n, 24*n, 4, 'TMC2209 pin 5'), ('U_TMC.6', 'U_TMC.28', 'C', 90*n, 110*n, 4, 'TMC2209 pin 6'), ('U_TMC.8', 'GND', 'C', 2.2*u, 4.7*u, 3, 'TMC2209 pin 8'),
 ('U_TMC.15', 'GND', 'C', 90*n, 110*n, 4, 'TMC2209 fig 3.1'), ('U_TMC.23', 'GND', 'R', .05, .2, 9, 'TMC2209 pin 23'), ('U_TMC.27', 'GND', 'R', .05, .2, 9, 'TMC2209 pin 27'),
 ('U_M1.5', 'GND', 'C', 90*n, 110*n, 4, 'DRV8871 pin VM'), ('U_M1.5', 'GND', 'C', 47*u, 1e-2, 20, 'DRV8871 fig 8 bulk'), ('U_M2.5', 'GND', 'C', 90*n, 110*n, 4, 'DRV8871 pin VM'), ('U_M2.5', 'GND', 'C', 47*u, 1e-2, 20, 'DRV8871 fig 8 bulk'),
 ('U_M1.4', 'GND', 'R', 15*k, 50*k, 10, 'DRV8871 ILIM'), ('U_M2.4', 'GND', 'R', 15*k, 50*k, 10, 'DRV8871 ILIM'),
 ('U_HX.3', 'GND', 'C', 9*u, 50*u, 8, 'HX711 fig 4 C2'), ('U_HX.6', 'GND', 'C', 90*n, 110*n, 6, 'HX711 fig 4 C3'), ('U_HX.7', 'U_HX.8', 'C', 90*n, 110*n, 6, 'HX711 fig 4 C4'),
 ('U_HX.7', 'J5.4', 'R', 50, 1100, 10, 'HX711 fig 4 R3'), ('U_HX.8', 'J5.3', 'R', 50, 1100, 10, 'HX711 fig 4 R4'),
 ('U_USB.16', 'GND', 'C', 90*n, 110*n, 8, 'CH340 pin VCC'), ('U_LDO.1', 'GND', 'C', 1*u, 50*u, 5, 'AP2112 CIN'), ('U_LDO.5', 'GND', 'C', 1*u, 50*u, 5, 'AP2112 COUT'),
 ('U_ESP.2', 'GND', 'C', 9*u, 50*u, 8, 'ESP32-WROOM fig 9 C1'), ('U_ESP.2', 'GND', 'C', 90*n, 110*n, 10, 'ESP32-WROOM fig 9 C2'), ('U_ESP.3', '+3V3', 'R', 9*k, 11*k, 15, 'ESP32-WROOM EN R'), ('U_ESP.3', 'GND', 'C', .9*u, 1.1*u, 15, 'ESP32-WROOM EN C'),
 ('U_PCA.28', 'GND', 'C', 90*n, 110*n, 6, 'good practice'), ('U_MCP.9', 'GND', 'C', 90*n, 110*n, 6, 'good practice'), ('U_PCA.26', '+3V3', 'R', 1*k, 10*k, 30, 'I2C pull-up'), ('U_PCA.27', '+3V3', 'R', 1*k, 10*k, 30, 'I2C pull-up'),
 ('J_USB.A5', 'GND', 'R', 5*k, 5.2*k, 15, 'USB-C CC'), ('J_USB.B5', 'GND', 'R', 5*k, 5.2*k, 15, 'USB-C CC')]
GROUND = [('U_HX.9', 'HX711 fig 4 INB+'), ('U_HX.10', 'HX711 fig 4 INB-'), ('U_HX.14', 'HX711 XI'), ('U_TMC.13', 'TMC2209 CLK'), ('U_TMC.29', 'TMC2209 die pad'), ('U_M1.9', 'DRV8871 pad'), ('U_M2.9', 'DRV8871 pad')]
b = pcbnew.LoadBoard(sys.argv[1]); mm = pcbnew.ToMM; pin = {}; two = []
def val(t):
    m = re.match(r'([\d.]+)\s*([pnumkM]?)(R?)', t); return float(m.group(1)) * dict(p=p, n=n, u=u, m=1e-3, k=k, M=1e6).get(m.group(2), 1) if m else None
for f in b.GetFootprints():
    q = [x for x in f.Pads() if x.GetNumber()]; r = f.GetReference()
    for x in q: pin.setdefault(f'{r}.{x.GetNumber()}', x)
    if len(q) == 2 and r[0] in 'CR' and val(f.GetValue()): two.append((r, r[0], val(f.GetValue()), f.GetValue(), q))
bad = 0
for a, z, kind, lo, hi, far, why in NEED:
    na = pin[a].GetNetname(); nz = pin[z].GetNetname() if z in pin else z; best = None
    for r, kd, v, txt, q in two:
        for s, e in (q, q[::-1]):
            if kd == kind and na != nz and s.GetNetname() == na and e.GetNetname() == nz and lo * .999 <= v <= hi * 1.001:
                d = s.GetPosition() - pin[a].GetPosition(); d = math.hypot(mm(d.x), mm(d.y)); best = min(best or (99, ''), (d, f'{r} {txt}'))
    ok = best and best[0] <= far; bad += not ok
    if not ok or '-v' in sys.argv: print('OK  ' if ok else 'MISSING' if not best else 'FAR ', f'{a} -> {z}: {why}', f'{best[1]} at {best[0]:.1f} mm (max {far})' if best else '')
for a, why in GROUND:
    if pin[a].GetNetname() != 'GND': bad += 1; print('NOT GROUNDED', a, why)
print(f'datasheet parts: {len(NEED) + len(GROUND) - bad} of {len(NEED) + len(GROUND)} OK'); sys.exit(1 if bad else 0)
