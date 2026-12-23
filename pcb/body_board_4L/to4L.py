"""Turn a copy of the 2-layer REV O body board into 4 layers (F.Cu / In1 GND / In2 GND / B.Cu).

Use: copy pcb/body_board/kicad/body_board.kicad_pcb to pcb/body_board_4L/kicad/body_board_4L.kicad_pcb,
then run this file with KiCad Python from the repo root. It adds the inner GND planes, extends the keepouts to the
inner layers and adds GND vias next to capacitor and chip GND pads where 0.2 mm clearance holds. Run DRC after.
"""
import pcbnew,math
P='pcb/body_board_4L/kicad/body_board_4L.kicad_pcb'
b=pcbnew.LoadBoard(P); mm=pcbnew.ToMM; F=pcbnew.FromMM
b.SetCopperLayerCount(4)
ls=b.GetEnabledLayers(); ls.AddLayer(pcbnew.In1_Cu); ls.AddLayer(pcbnew.In2_Cu); b.SetEnabledLayers(ls)
gnd=b.FindNet('GND')
bb=b.GetBoardEdgesBoundingBox()
def plane(layer,name):
    z=pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(gnd); z.SetZoneName(name)
    z.SetAssignedPriority(0); z.SetLocalClearance(F(0.25)); z.SetMinThickness(F(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o=z.Outline(); o.NewOutline()
    for x,y in [(bb.GetLeft(),bb.GetTop()),(bb.GetRight(),bb.GetTop()),(bb.GetRight(),bb.GetBottom()),(bb.GetLeft(),bb.GetBottom())]: o.Append(x,y)
    b.Add(z)
plane(pcbnew.In1_Cu,'GND plane In1'); plane(pcbnew.In2_Cu,'GND plane In2')
# H1 keepout and antenna keepout must cover the inner layers too
for z in b.Zones():
    if z.GetIsRuleArea():
        s=z.GetLayerSet(); s.AddLayer(pcbnew.In1_Cu); s.AddLayer(pcbnew.In2_Cu); z.SetLayerSet(s)
# ---- extra GND vias next to GND SMD pads of caps and chips, where clear ----
FP=list(b.GetFootprints())
items=[]   # (kind, geometry) of other-net copper on F/B for clearance
def segd(px,py,sx,sy,ex,ey):
    L2=(ex-sx)**2+(ey-sy)**2
    u=0 if L2==0 else max(0,min(1,((px-sx)*(ex-sx)+(py-sy)*(ey-sy))/L2))
    return math.hypot(px-(sx+u*(ex-sx)),py-(sy+u*(ey-sy)))
tracks=[(t.GetNetname(),mm(t.GetStart().x),mm(t.GetStart().y),mm(t.GetEnd().x),mm(t.GetEnd().y),mm(t.GetWidth())/2) for t in b.GetTracks() if t.GetClass()=='PCB_TRACK']
vias=[(t.GetNetname(),mm(t.GetPosition().x),mm(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass()=='PCB_VIA']
pads=[]
for f in FP:
    for p in f.Pads():
        sh=pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(sh,pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu,0,F(0.01),pcbnew.ERROR_INSIDE)
        pads.append((p.GetNetname(),sh,p))
holes=[(mm(p.GetPosition().x),mm(p.GetPosition().y),mm(p.GetDrillSize().x)/2) for f in FP for p in f.Pads() if p.GetDrillSize().x>0]
keep=[z for z in b.Zones() if z.GetIsRuleArea()]
edge=(mm(bb.GetLeft()),mm(bb.GetTop()),mm(bb.GetRight()),mm(bb.GetBottom()))
R=0.3; CL=0.2
def clear(x,y,own_pad):
    if not (edge[0]+0.8<x<edge[2]-0.8 and edge[1]+0.8<y<edge[3]-0.8): return False
    V=pcbnew.VECTOR2I(F(x),F(y))
    if any(z.GetOutline().Contains(V) if hasattr(z,'GetOutline') else z.Outline().Contains(V) for z in keep): return False
    for n,sx,sy,ex,ey,hw in tracks:
        if segd(x,y,sx,sy,ex,ey) < R+hw+(0.05 if n=='GND' else CL): return False
    for n,vx,vy in vias:
        if math.hypot(x-vx,y-vy) < 2*R+(0.25): return False
    for hx,hy,hr in holes:
        if math.hypot(x-hx,y-hy) < R+hr+0.3: return False
    for n,sh,p in pads:
        d=mm(math.sqrt(sh.SquaredDistance(V))) if sh.OutlineCount() else 99
        if p is own_pad: continue
        if d < R+(0.1 if n=='GND' else CL): return False
    return True
def link_clear(px,py,x,y,own_pad):
    n=max(2,int(math.hypot(x-px,y-py)/0.08))
    for k in range(n+1):
        qx,qy=px+(x-px)*k/n,py+(y-py)*k/n
        Q=pcbnew.VECTOR2I(F(qx),F(qy))
        for nn,sx,sy,ex,ey,hw in tracks:
            if nn!='GND' and segd(qx,qy,sx,sy,ex,ey) < 0.2+hw+CL: return False
        for nn,vx,vy in vias:
            if nn!='GND' and math.hypot(qx-vx,qy-vy) < 0.2+R+CL: return False
        for nn,sh,pp in pads:
            if pp is own_pad or nn=='GND': continue
            if sh.OutlineCount() and mm(math.sqrt(sh.SquaredDistance(Q))) < 0.2+CL: return False
    return True
added=[]
targets=[(f,p) for f in FP for p in f.Pads() if p.GetNetname()=='GND' and p.GetAttribute()==pcbnew.PAD_ATTRIB_SMD
         and f.GetReference()[0] in 'CUDRQL' and p.IsOnLayer(pcbnew.F_Cu) and mm(p.GetSize().x)<5]
for f,p in targets:
    px,py=mm(p.GetPosition().x),mm(p.GetPosition().y)
    have=any(math.hypot(px-vx,py-vy)<1.6 for n,vx,vy in vias if n=='GND')
    if have: continue
    hx,hy=mm(p.GetSize().x)/2,mm(p.GetSize().y)/2
    best=None
    for dist in (0.55,0.75,1.0,1.3):
        for ang in range(0,360,30):
            a=math.radians(ang); x=px+(hx+dist)*math.cos(a) if abs(math.cos(a))>0.5 else px+(hx*math.cos(a))
            y=py+(hy+dist)*math.sin(a) if abs(math.sin(a))>0.5 else py+(hy*math.sin(a))
            if clear(x,y,p) and link_clear(px,py,x,y,p): best=(x,y); break
        if best: break
    if not best: continue
    x,y=best
    v=pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(F(x),F(y))); v.SetWidth(F(0.6)); v.SetDrill(F(0.3)); v.SetNet(gnd); b.Add(v)
    t=pcbnew.PCB_TRACK(b); t.SetStart(p.GetPosition()); t.SetEnd(pcbnew.VECTOR2I(F(x),F(y))); t.SetWidth(F(0.4)); t.SetLayer(pcbnew.F_Cu); t.SetNet(gnd); b.Add(t)
    vias.append(('GND',x,y)); tracks.append(('GND',px,py,x,y,0.2)); added.append((f.GetReference(),p.GetNumber(),round(x,2),round(y,2)))
print('GND SMD pads checked',len(targets),'new vias',len(added))
print(added)
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(P); print('saved')
