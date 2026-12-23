"""REV O3: give the HX711 analog supply and the load cell (J5 E+) their own RC-filtered 3.3 V (+3V3_LC).

Use (KiCad Python): add_filter.py <REV O2 .kicad_pcb> <out.kicad_pcb>. New parts: RF1 10R + CF1 10uF (the filter), C8 100nF
(HX711 digital supply, which C7 no longer serves). +3V3 is re-routed round J5.1 and HX711 pin 1. It stops if the board
is not the expected REV O2. Run DRC and pcb/power_check.py on the result.
"""
import sys
import pcbnew
src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src); mm = pcbnew.ToMM; V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"
fps = {f.GetReference(): f for f in b.GetFootprints()}
A = pcbnew.NETINFO_ITEM(b, "+3V3_LC"); b.Add(A)
near = lambda p, q: abs(mm(p.x) - q[0]) < 0.012 and abs(mm(p.y) - q[1]) < 0.012
F, B = "F.Cu", "B.Cu"
for ref, pin in [("U_HX", "1"), ("U_HX", "3"), ("C7", "1"), ("J5", "1")]:
    for p in fps[ref].Pads():
        if p.GetNumber() == pin: p.SetNet(A)
TO_LC = [((32.05, 44.39), (32.05, 42.98)), ((32.05, 44.39), (33.69, 44.39)), ((33.69, 44.39), (34.59, 43.48)), ((34.59, 43.48), (34.59, 42.98)),
         ((33.75, 45.15), (34.59, 44.2)), ((34.59, 44.2), (34.59, 42.98))]
DEL = [(F, (30.94, 45.5), (32.05, 44.39)), (F, (32.05, 42.98), (32.05, 38.02)), (F, (36.5, 53.5), (30.61, 53.5)), (F, (36.5, 53.5), (37.4, 53.5)),
       (F, (37.66, 53.24), (37.4, 53.5)), (F, (37.66, 52.84), (37.66, 53.24)), (F, (40.0, 50.5), (37.66, 52.84)), (B, (36.5, 53.5), (36.5, 57.69))]
same = lambda t, a, c: (near(t.GetStart(), a) and near(t.GetEnd(), c)) or (near(t.GetStart(), c) and near(t.GetEnd(), a))
gone, todo_a, todo_d = [], list(TO_LC), list(DEL)
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T or t.GetNetname() != "+3V3": continue
    for s in list(todo_a):
        if t.GetLayerName() == F and same(t, *s): t.SetNet(A); todo_a.remove(s)
    for d in list(todo_d):
        if t.GetLayerName() == d[0] and same(t, d[1], d[2]): gone.append(t); todo_d.remove(d)
if todo_a or todo_d: sys.exit("not found, board is not the expected REV O2: %s %s" % (todo_a, todo_d))
for t in gone: b.Delete(t)
NEW = [("RF1", "Resistor_SMD", "R_0805_2012Metric", "10R", 31.8, 50.85, 0, "+3V3", "+3V3_LC", (31.8, 52.5)),
       ("CF1", "Capacitor_SMD", "C_0805_2012Metric", "10uF", 31.9, 48.85, 180, "+3V3_LC", "GND", (34.8, 49.6)),
       ("C8", "Capacitor_SMD", "C_0805_2012Metric", "100nF", 30.2, 43.0, 270, "+3V3", "GND", (30.0, 41.0))]
model = fps["C7"].Reference()
for ref, lib, name, val, x, y, a, n1, n2, lab in NEW:
    f = pcbnew.FootprintLoad(LIB + lib + ".pretty", name); f.SetReference(ref); f.SetValue(val); b.Add(f)
    f.SetFPID(pcbnew.LIB_ID(lib, name)); f.SetPosition(V(x, y)); f.SetOrientationDegrees(a)
    for p in f.Pads(): p.SetNet(b.FindNet(n1 if p.GetNumber() == "1" else n2))
    r = f.Reference(); r.SetTextSize(model.GetTextSize()); r.SetTextThickness(model.GetTextThickness()); r.SetPosition(V(*lab)); r.SetTextAngleDegrees(0)
ADD = [(B, "+3V3", 0.5, [(36.5, 57.69), (36.5, 56.0)]),
       (F, "+3V3", 0.5, [(36.5, 56.9), (36.5, 55.3), (35.6, 55.3), (34.6, 54.3), (31.06, 54.3), (30.61, 53.85)]),     # west, round J5.1
       (F, "+3V3", 0.35, [(36.5, 56.0), (37.0, 55.8), (37.75, 55.05), (37.75, 52.75), (40.0, 50.5)]),                 # east, between J5.1 and J5.2
       (F, "+3V3", 0.4, [(30.94, 45.5), (31.35, 45.09), (31.35, 41.7), (31.5, 41.4), (31.5, 40.3), (32.05, 39.6), (32.05, 38.02)]),
       (F, "+3V3", 0.4, [(30.2, 42.05), (31.35, 42.05)]), (F, "GND", 0.4, [(30.2, 43.95), (28.85, 44.1)]),
       (F, "+3V3", 0.4, [(29.6, 49.88), (30.57, 50.85), (30.89, 50.85)]), (F, "GND", 0.4, [(30.95, 48.85), (30.95, 47.7)]),
       (F, "+3V3_LC", 0.4, [(32.71, 50.85), (32.85, 48.85)]), (F, "+3V3_LC", 0.3, [(32.85, 48.85), (32.85, 48.0), (32.6, 47.7), (32.6, 44.39)]),
       (F, "+3V3_LC", 0.4, [(32.71, 50.85), (32.71, 51.9), (34.31, 53.5), (36.5, 53.5)])]
for L, n, w, pts in ADD:
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(V(*p)); t.SetEnd(V(*q)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(b.GetLayerID(L)); t.SetNet(b.FindNet(n)); b.Add(t)
for n, x, y in [("+3V3", 36.5, 56.0), ("+3V3", 36.5, 56.9), ("GND", 28.85, 44.1), ("GND", 30.95, 47.7), ("GND", 30.9, 46.6),
                # rejoin the ground copper the new +3V3 track cut off (the first three are under the HX711)
                ("GND", 33.0, 41.4), ("GND", 34.4, 40.3), ("GND", 35.6, 40.5), ("GND", 24.9, 41.5), ("GND", 24.8, 47.8), ("GND", 25.0, 33.4)]:
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetNet(b.FindNet(n)); b.Add(v)
for d in b.GetDrawings():
    if not hasattr(d, "GetText"): continue
    s = d.GetText()
    if s == "C6 100nF": d.SetText("C6"); d.SetTextAngleDegrees(0); d.SetPosition(V(37.6, 48.9))
    if s.endswith("rev O2") or s.endswith("REV.O2"): d.SetText(s[:-1] + "3"); print("label", d.GetText())
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(dst); print("saved", dst)
