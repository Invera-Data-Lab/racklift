"""REV O5 = REV O4 + C_6FF 22 nF across R_6VH: the XL4015 datasheet's feed-forward capacitor (CFF), missing until now.
It steadies the 6 V converter and cuts its switch-on peak (pcb/body_board_O4/cff_sim.py). Use (KiCad Python): add_cff.py <REV O4> <out>."""
import sys
import pcbnew
b = pcbnew.LoadBoard(sys.argv[1]); V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Capacitor_SMD.pretty"
f = pcbnew.FootprintLoad(LIB, "C_0805_2012Metric"); f.SetFPID(pcbnew.LIB_ID("Capacitor_SMD", "C_0805_2012Metric")); f.SetReference("C_6FF"); f.SetValue("22nF"); b.Add(f); f.SetPosition(V(57.6, 50.5)); f.SetOrientationDegrees(270)
for p in f.Pads(): p.SetNet(b.FindNet("+6V" if p.GetNumber() == "1" else "FB_6V"))
m = b.FindFootprintByReference("C7").Reference(); r = f.Reference(); r.SetTextSize(m.GetTextSize()); r.SetTextThickness(m.GetTextThickness()); r.SetPosition(V(57.6, 47.2)); r.SetTextAngleDegrees(0)
q = b.FindFootprintByReference("R_STAT").Reference(); q.SetPosition(V(54.5, 48.9)); q.SetTextAngleDegrees(0)     # its name was where C_6FF is now
for n, w, p, q in (("+6V", 0.6, (57.6, 49.55), (59.59, 49.55)), ("FB_6V", 0.25, (57.6, 51.45), (57.6, 51.9)), ("FB_6V", 0.25, (57.6, 51.9), (59.2, 53.5)),
                   ("FB_6V", 0.25, (59.2, 53.5), (59.59, 53.5))):
    t = pcbnew.PCB_TRACK(b); t.SetStart(V(*p)); t.SetEnd(V(*q)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(b.FindNet(n)); b.Add(t)
for d in b.GetDrawings():
    if hasattr(d, "GetText") and d.GetText().endswith("O4"): d.SetText(d.GetText()[:-1] + "5"); print("label", d.GetText())
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(sys.argv[2]); print("saved")
