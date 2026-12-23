"""REV O6 = REV O5 + the parts the chip datasheets show and the board did not have:
  * TMC2209 (rev 1.09, Fig. 3.1): a second 100 nF on VS, at pin 28 (C_TVM2).
  * the HX711 datasheet's load cell input filter (its Fig. 4): 100R in each signal wire (R_LN, R_LP) and
100 nF across the chip's inputs (C_LC); the unused inputs INB+ / INB- go to GND. Use (KiCad Python): add_datasheet_parts.py <REV O5> <out>."""
import sys
import pcbnew
b = pcbnew.LoadBoard(sys.argv[1]); mm = pcbnew.ToMM; V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"; F, B = "F.Cu", "B.Cu"
fps = {f.GetReference(): f for f in b.GetFootprints()}; NF, PF = "LC_AN_F", "LC_AP_F"
for n in (NF, PF): b.Add(pcbnew.NETINFO_ITEM(b, n))
for p in fps["U_HX"].Pads():
    n = {"7": NF, "8": PF, "9": "GND", "10": "GND"}.get(p.GetNumber())
    if n: p.SetNet(b.FindNet(n))
near = lambda p, q: abs(mm(p.x) - q[0]) < 0.012 and abs(mm(p.y) - q[1]) < 0.012
KEEP = {(F, "LC_AN"): NF, (F, "LC_AP"): PF}                       # chip-side stubs change net
DEL = [("LC_AN", (40.33, 44.25), (40.96, 43.62)), ("LC_AN", (40.96, 43.62), (41.76, 43.62)), ("LC_AN", (41.76, 43.62), (43.63, 45.49)), ("LC_AN", (43.63, 45.49), (43.63, 51.74)),
       ("LC_AP", (41.5, 53.5), (41.5, 44.21)), ("GND", (42.94, 45.49), (38.96, 45.49)), ("GND", (43.95, 46.5), (42.94, 45.49)), ("GND", (43.95, 46.5), (52.36, 46.5)), ("GND", (38.96, 45.49), (37.45, 47.0))]
todo, gone = list(DEL), []
for t in b.GetTracks():
    n = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T:
        if n in ("LC_AN", "LC_AP"): t.SetNet(b.FindNet(NF if n == "LC_AN" else PF))
        elif n == "GND" and (near(t.GetPosition(), (40.5, 47.5)) or near(t.GetPosition(), (58.0, 16.0))): gone.append(t)
        continue
    hit = [d for d in todo if d[0] == n and ((near(t.GetStart(), d[1]) and near(t.GetEnd(), d[2])) or (near(t.GetStart(), d[2]) and near(t.GetEnd(), d[1])))]
    if hit: gone.append(t); todo.remove(hit[0])
    elif (t.GetLayerName(), n) in KEEP: t.SetNet(b.FindNet(KEEP[(F, n)]))
if todo or len(gone) != len(DEL) + 2: sys.exit("not found, board is not the expected REV O5: %s" % todo)
for t in gone: b.Delete(t)
for ref, lib, name, val, x, y, a, n1, n2 in (("R_LN", "Resistor_SMD", "R_0805_2012Metric", "100R", 40.35, 48.2, 0, NF, "LC_AN"), ("R_LP", "Resistor_SMD", "R_0805_2012Metric", "100R", 43.75, 48.2, 0, PF, "LC_AP"),
                                             ("C_LC", "Capacitor_SMD", "C_0805_2012Metric", "100nF", 40.9, 46.2, 0, NF, PF),
                                             ("C_TVM2", "Capacitor_SMD", "C_0805_2012Metric", "100nF", 57.0, 16.45, 180, "VBAT", "GND")):
    f = pcbnew.FootprintLoad(LIB + lib + ".pretty", name); f.SetFPID(pcbnew.LIB_ID(lib, name)); f.SetReference(ref); f.SetValue(val); b.Add(f); f.SetPosition(V(x, y)); f.SetOrientationDegrees(a)
    f.Reference().SetVisible(False)
    for p in f.Pads(): p.SetNet(b.FindNet(n1 if p.GetNumber() == "1" else n2))
for L, n, w, pts in ((B, "LC_AN", .16, [(43.63, 51.74), (43.63, 49.3), (43.23, 48.9), (41.75, 48.9), (41.2, 49.45)]), (F, "LC_AN", .2, [(41.2, 49.45), (41.26, 48.2)]),
                     (B, "LC_AP", .2, [(41.5, 53.5), (41.5, 50.65), (42.5, 49.65)]), (F, "LC_AP", .2, [(42.5, 49.65), (43.6, 49.65), (44.3, 48.95), (44.66, 48.2)]),
                     (F, NF, .2, [(39.44, 48.2), (39.95, 46.2), (38.9, 45.9)]), (B, NF, .2, [(38.9, 45.9), (38.9, 45.68), (40.33, 44.25)]),
                     (F, PF, .2, [(42.84, 48.2), (41.85, 46.2), (43.1, 46.2)]), (B, PF, .2, [(43.1, 46.2), (43.1, 45.81), (41.5, 44.21)]),
                     (F, "GND", .3, [(39.67, 38.02), (40.95, 38.02), (41.82, 38.02), (42.3, 38.5)]), (F, "GND", .6, [(45.9, 46.5), (52.36, 46.5)]),
                     (F, "VBAT", .8, [(57.95, 16.45), (58.69, 16.75), (59.26, 16.69)]), (F, "GND", .6, [(56.05, 16.45), (56.4, 14.3)])):
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(V(*p)); t.SetEnd(V(*q)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(b.GetLayerID(L)); t.SetNet(b.FindNet(n)); b.Add(t)
for n, x, y in (("LC_AN", 41.2, 49.45), ("LC_AP", 42.5, 49.65), (NF, 38.9, 45.9), (PF, 43.1, 46.2), ("GND", 42.3, 38.5)):
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetNet(b.FindNet(n)); b.Add(v)
for d in b.GetDrawings():
    if hasattr(d, "GetText") and d.GetText() == "TMC2209": d.SetPosition(V(73.0, 19.8))     # its label was where C_TVM2 is now
    if hasattr(d, "GetText") and d.GetText().endswith("O5"): d.SetText(d.GetText()[:-1] + "6"); print("label", d.GetText())
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(sys.argv[2]); print("saved")
