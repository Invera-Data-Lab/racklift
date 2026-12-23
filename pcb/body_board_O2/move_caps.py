"""Move 7 decoupling capacitors of the 2-layer REV O body board next to their chip pins (TMC2209, HX711, MCP23017, LDO).

Use (KiCad Python): move_caps.py <in.kicad_pcb> <out.kicad_pcb>. It expects the REV O layout of commit 0632ba0: it stops
if a track it has to replace is missing. Run DRC and pcb/power_check.py on the result.
"""
import sys
import pcbnew
src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src); mm = pcbnew.ToMM; V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
fps = {f.GetReference(): f for f in b.GetFootprints()}
near = lambda p, q: abs(mm(p.x) - q[0]) < 0.012 and abs(mm(p.y) - q[1]) < 0.012
MOVES = {"C_CP": (57.9, 19.4, 270), "C_VCP": (58.0, 22.1, 180), "C_5VO": (61.5, 24.5, 270), "C_TIO": (66.04, 23.6, 0),
         "C5": (65.0, 39.75, 180), "C7": (33.75, 46.1, 270), "C_LDO2": (45.25, 71.5, 270)}
DEL_NETS_F = {"TMC_CPO", "TMC_CPI", "TMC_VCP", "TMC_5VOUT"}          # whole F.Cu nets re-drawn
DEL = [  # (layer, net, a, b)
    ("F.Cu", "+3V3", (39.65, 60.62), (40.52, 61.5)), ("F.Cu", "+3V3", (42.05, 46.5), (44.98, 49.43)),
    ("F.Cu", "+3V3", (69.75, 34.3), (70.55, 33.5)),
    ("F.Cu", "GND", (58.21, 24.26), (60.13, 24.26)), ("F.Cu", "GND", (60.13, 24.26), (62.0, 22.39)),
    ("F.Cu", "GND", (62.0, 21.95), (62.0, 22.39)), ("F.Cu", "GND", (55.45, 23.5), (55.97, 24.02)),
    ("F.Cu", "GND", (55.97, 24.02), (56.28, 24.02)), ("F.Cu", "GND", (56.28, 24.02), (57.97, 24.02)),
    ("F.Cu", "GND", (57.97, 24.02), (58.21, 24.26)), ("F.Cu", "GND", (60.13, 24.26), (60.13, 26.18)),
    ("F.Cu", "GND", (60.13, 26.18), (61.45, 27.5)),
    ("B.Cu", "GND", (56.28, 24.02), (56.28, 30.97)), ("B.Cu", "GND", (56.28, 30.97), (58.29, 32.98)),
    ("F.Cu", "VBAT", (55.45, 20.5), (55.7, 20.75)), ("F.Cu", "VBAT", (55.7, 20.75), (56.6, 20.75)),
    ("F.Cu", "TMC_DIR", (52.54, 17.96), (53.15, 18.57)), ("F.Cu", "TMC_DIR", (53.15, 18.57), (57.12, 18.57)),
    ("F.Cu", "TMC_DIR", (57.12, 18.57), (58.61, 20.06)), ("B.Cu", "TMC_DIR", (58.61, 20.06), (58.8, 19.87)),
    ("B.Cu", "TMC_DIR", (58.8, 19.87), (60.16, 19.87)), ("B.Cu", "TMC_DIR", (60.16, 19.87), (61.32, 21.03)),
    ("F.Cu", "TMC_STEP", (52.22, 18.09), (53.14, 19.02)), ("F.Cu", "TMC_STEP", (53.14, 19.02), (56.51, 19.02)),
    ("F.Cu", "TMC_STEP", (56.51, 19.02), (58.34, 20.84)), ("B.Cu", "TMC_STEP", (58.34, 20.84), (58.98, 21.49)),
    ("B.Cu", "TMC_STEP", (58.98, 21.49), (65.48, 21.49))]
DEL_VIA = [("GND", (45.4, 69.0)), ("GND", (61.5, 23.0)), ("GND", (56.28, 24.02)), ("TMC_DIR", (58.61, 20.06)), ("TMC_STEP", (58.34, 20.84))]
F, B = "F.Cu", "B.Cu"
ADD = [  # (layer, net, width, points)
    (F, "TMC_CPO", 0.25, [(57.9, 18.45), (58.95, 19.5), (60.55, 19.5)]), (F, "TMC_CPI", 0.25, [(57.9, 20.35), (58.9, 20.35), (59.25, 20.0), (60.55, 20.0)]),
    (F, "TMC_VCP", 0.25, [(58.95, 22.1), (58.95, 21.25), (59.7, 20.5), (60.55, 20.5)]), (F, "VBAT", 0.6, [(55.45, 20.5), (57.05, 22.1)]), (F, "VBAT", 0.6, [(57.05, 22.1), (56.6, 21.65), (56.6, 17.7), (57.04, 17.26), (58.69, 17.26)]),
    (F, "TMC_5VOUT", 0.25, [(61.5, 21.95), (61.5, 23.55)]), (F, "GND", 0.25, [(62.0, 21.0), (62.0, 21.95)]), (F, "GND", 0.4, [(61.5, 25.45), (62.67, 25.45)]),
    (F, "GND", 0.6, [(66.99, 23.6), (67.9, 23.6), (68.5, 23.0)]),
    (F, "TMC_DIR", 0.16, [(52.54, 17.96), (52.54, 20.4), (55.24, 23.1), (59.7, 23.1), (60.1, 22.7), (60.1, 22.0)]),
    (B, "TMC_DIR", 0.16, [(60.1, 22.0), (61.07, 21.03), (61.32, 21.03)]),
    (F, "TMC_STEP", 0.16, [(52.22, 18.09), (52.22, 20.6), (55.17, 23.55), (59.55, 23.55), (59.9, 23.9)]),
    (B, "TMC_STEP", 0.16, [(59.9, 23.9), (62.31, 21.49), (65.48, 21.49)]),
    (F, "+3V3", 0.25, [(33.75, 45.15), (34.59, 44.2), (34.59, 42.98)]), (F, "GND", 0.4, [(33.75, 47.05), (34.58, 47.72)]),
    (F, "+3V3", 0.25, [(65.95, 39.75), (66.8, 41.98), (68.0, 41.98)]), (F, "GND", 0.4, [(64.05, 39.75), (65.0, 40.5)]),
    (F, "+3V3", 0.5, [(43.14, 70.05), (44.1, 70.05), (45.25, 70.03)]), (F, "GND", 0.4, [(45.25, 72.97), (46.6, 72.97)])]
ADD_VIA = [("GND", 62.67, 25.45), ("GND", 34.58, 47.72), ("GND", 46.6, 72.97), ("TMC_DIR", 60.1, 22.0), ("TMC_STEP", 59.9, 23.9)]
for r, (x, y, a) in MOVES.items():
    fps[r].SetPosition(V(x, y)); fps[r].SetOrientationDegrees(a)
gone = []; left = list(DEL); leftv = list(DEL_VIA)
for t in b.GetTracks():
    n = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T:
        for d in leftv:
            if n == d[0] and near(t.GetPosition(), d[1]): gone.append(t); leftv.remove(d); break
        continue
    if n in DEL_NETS_F: gone.append(t); continue
    for d in left:
        if t.GetLayerName() == d[0] and n == d[1] and ((near(t.GetStart(), d[2]) and near(t.GetEnd(), d[3])) or (near(t.GetStart(), d[3]) and near(t.GetEnd(), d[2]))):
            gone.append(t); left.remove(d); break
if left or leftv: sys.exit("not found, board is not the expected REV O: %s %s" % (left, leftv))
for t in gone: b.Delete(t)
for L, n, w, pts in ADD:
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(V(*p)); t.SetEnd(V(*q)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(b.GetLayerID(L)); t.SetNet(b.FindNet(n)); b.Add(t)
for n, x, y in ADD_VIA:
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetNet(b.FindNet(n)); b.Add(v)
LABELS = {"C_CP": (54.3, 19.4, 0), "C7": (31.0, 46.0, 90), "C_LDO2": (47.3, 72.6, 90), "D_5V": (46.5, 77.9, 0)}   # silkscreen names
for r, (x, y, a) in LABELS.items():
    t = fps[r].Reference(); t.SetPosition(V(x, y)); t.SetTextAngleDegrees(a); t.SetKeepUpright(True)
print("C5 name was", fps["C5"].Reference().IsVisible())
for d in b.GetDrawings():
    if not hasattr(d, "GetText"): continue
    s = d.GetText()
    if s == "C5 100nF": d.SetText("C5"); d.SetPosition(V(65.0, 38.1)); print("label C5 moved")
    if s.endswith("rev O"): d.SetText(s + "2"); print("front rev O2")
    if s.endswith("REV.O"): d.SetText(s + "2"); print("back rev O2")
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(dst); print("saved", dst)
