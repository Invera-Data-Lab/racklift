"""Shortest routed copper path (mm, mean width, vias) from each capacitor's supply pad to its chip pin. -> json"""
import pcbnew,sys,math,heapq,collections,json
b=pcbnew.LoadBoard(sys.argv[1]); mm=pcbnew.ToMM
P={f.GetReference()+'.'+p.GetNumber():p for f in b.GetFootprints() for p in f.Pads()}
Q=[('C_CP','C_CP.1','U_TMC.4'),('C_CP b','C_CP.2','U_TMC.5'),('C_VCP','C_VCP.1','U_TMC.6'),('C_VCP b','C_VCP.2','U_TMC.28'),('C_5VO','C_5VO.1','U_TMC.8'),('C_TIO','C_TIO.1','U_TMC.15'),('C5','C5.1','U_MCP.9'),('C7 analog','C7.1','U_HX.3'),('C7 digital','C7.1','U_HX.16'),('C_LDO2','C_LDO2.1','U_LDO.5')]
out={}
for name,a,c in Q:
  net=P[a].GetNetname(); pts=collections.defaultdict(set); T=[t for t in b.GetTracks() if t.GetNetname()==net]
  k=lambda p,L:(round(mm(p.x),2),round(mm(p.y),2),L)
  nodes=set()
  for t in T:
    if t.Type()==pcbnew.PCB_VIA_T: nodes|={k(t.GetPosition(),'F.Cu'),k(t.GetPosition(),'B.Cu')}
    else: nodes|={k(t.GetStart(),t.GetLayerName()),k(t.GetEnd(),t.GetLayerName())}
  pads=[(n,p) for n,p in P.items() if p.GetNetname()==net]
  for n,p in pads: nodes.add(k(p.GetPosition(),'F.Cu'))
  adj=collections.defaultdict(list)
  def ln(x,y,d,w,v): adj[x].append((y,d,w,v)); adj[y].append((x,d,w,v))
  for t in T:
    if t.Type()==pcbnew.PCB_VIA_T: ln(k(t.GetPosition(),'F.Cu'),k(t.GetPosition(),'B.Cu'),1.6,0.6,1); continue
    s,e=t.GetStart(),t.GetEnd(); x1,y1,x2,y2=mm(s.x),mm(s.y),mm(e.x),mm(e.y); L2=(x2-x1)**2+(y2-y1)**2; w=mm(t.GetWidth()); on=[]
    for n in nodes:
      if n[2]!=t.GetLayerName(): continue
      u=0 if L2==0 else max(0,min(1,((n[0]-x1)*(x2-x1)+(n[1]-y1)*(y2-y1))/L2))
      if math.hypot(x1+u*(x2-x1)-n[0],y1+u*(y2-y1)-n[1])<=w/2+.01: on.append((u,n))
    on.sort()
    for (u,m),(v,n) in zip(on,on[1:]): ln(m,n,(v-u)*math.sqrt(L2),w,0)
  for n,p in pads:                      # nodes inside a pad join its centre
    c0=k(p.GetPosition(),'F.Cu')
    for m in nodes:
      if m[2]=='F.Cu' and m!=c0 and p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(m[0]),pcbnew.FromMM(m[1]))): ln(c0,m,math.hypot(m[0]-c0[0],m[1]-c0[1]),1.0,0)
  s,e=k(P[a].GetPosition(),'F.Cu'),k(P[c].GetPosition(),'F.Cu'); pq=[(0,0,s,0,0)]; seen=set(); i=0; r=None
  while pq:
    d,_,n,wd,v=heapq.heappop(pq)
    if n==e: r=dict(mm=round(d,1),w=round(wd/max(d,.01),2),vias=v); break
    if n in seen: continue
    seen.add(n)
    for m,dd,w,vv in adj[n]:
      if m not in seen: i+=1; heapq.heappush(pq,(d+dd,i,m,wd+w*dd,v+vv))
  out[name]=r
json.dump(out,open(sys.argv[2],'w')); print(sys.argv[3],out)
