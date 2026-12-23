import pcbnew,json,sys
b=pcbnew.LoadBoard(sys.argv[1]); mm=pcbnew.ToMM; o=[]
for f in b.GetFootprints():
  for p in f.Pads():
    q=p.GetPosition(); o.append(dict(n=f.GetReference()+'.'+p.GetNumber(),net=p.GetNetname(),x=mm(q.x),y=mm(q.y),F=p.IsOnLayer(pcbnew.F_Cu),B=p.IsOnLayer(pcbnew.B_Cu),npth=p.GetAttribute()==pcbnew.PAD_ATTRIB_NPTH,num=bool(p.GetNumber())))
json.dump(o,open(sys.argv[2],'w'))
