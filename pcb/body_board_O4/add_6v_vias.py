"""REV O4 = REV O3 + 8 vias where the 6 V servo rail changes layer (one 0.3 mm via carried all of it).
Use (KiCad Python): add_6v_vias.py <REV O3 .kicad_pcb> <out.kicad_pcb>."""
import sys
import pcbnew
b = pcbnew.LoadBoard(sys.argv[1]); M = pcbnew.FromMM
for x, y in [(70.1, 88.4), (70.1, 89.3), (69.2, 88.4), (68.3, 88.2), (67.4, 88.2), (66.5, 88.2), (69.2, 90.5), (69.7, 90.0)]:
    v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(M(x), M(y))); v.SetWidth(M(0.6)); v.SetDrill(M(0.3)); v.SetNet(b.FindNet("+6V")); b.Add(v)
for d in b.GetDrawings():
    if hasattr(d, "GetText") and d.GetText().endswith("O3"): d.SetText(d.GetText()[:-1] + "4"); print("label", d.GetText())
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(sys.argv[2]); print("saved")
