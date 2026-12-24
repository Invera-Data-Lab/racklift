"""Electrical test of the exported Gerbers + drill file (no KiCad board data used for the copper): opens and shorts.
Use: pixi run python gerber_test.py <gerber dir> <pads.json> <out.npz>. It draws both copper layers at 40 px/mm, joins them at
the plated holes, and compares every pad's copper piece with the net it must have."""
import sys,re,json,glob,math,numpy as np
from PIL import Image,ImageDraw
from scipy import ndimage as nd
G,PJ,OUT=sys.argv[1:4]; S=40
BW,BH=(float(sys.argv[4]),float(sys.argv[5])) if len(sys.argv)>5 else (99,96)   # board size mm (default: body board)
W,H=int(round(BW*S)),int(round(BH*S))
def draw(path):
    t=open(path).read(); im=Image.new('L',(W,H)); d=ImageDraw.Draw(im); ap={}; mac={}
    for m in re.finditer(r'%AM(\w+)\*(.*?)%',t,re.S): mac[m.group(1)]=[l for l in m.group(2).replace('\n','').split('*') if l and not l.startswith('0 ')]
    for m in re.finditer(r'%ADD(\d+)([A-Za-z_]\w*),([^*]*)\*%',t): ap[int(m.group(1))]=(m.group(2),[float(v) for v in m.group(3).split('X')])
    P=lambda x,y:(x*S,-y*S); cur=(0,0); reg=False; pts=[]; a=None; unk=set()
    def circ(x,y,r): X,Y=P(x,y); d.ellipse([X-r*S,Y-r*S,X+r*S,Y+r*S],fill=255)
    def poly(q): d.polygon([P(*v) for v in q],fill=255)
    def ev(e,A):
        e=re.sub(r'\$(\d+)',lambda m:'(%r)'%A[int(m.group(1))-1],e); assert re.fullmatch(r'[-+*/().\dex]+',e.replace('X','x')),e; return eval(e.replace('x','*'))
    def flash(x,y):
        k,A=ap[a]
        if k=='C': circ(x,y,A[0]/2)
        elif k=='R': poly([(x+sx*A[0]/2,y+sy*A[1]/2) for sx,sy in((-1,-1),(1,-1),(1,1),(-1,1))])
        elif k=='O':
            w,h=A[:2]; r=min(w,h)/2; stroke((x-w/2+r,y-h/2+r),(x+w/2-r,y+h/2-r),2*r)
        elif k in mac:
            for pr in mac[k]:
                v=[ev(e,A) for e in pr.split(',')]
                if v[0]==1: circ(x+v[3],y+v[4],v[2]/2) if len(v)<6 or not v[5] else unk.add('rot1')
                elif v[0]==4:
                    n=int(v[2]); q=[(v[3+2*i],v[4+2*i]) for i in range(n+1)]; th=math.radians(v[-1]); poly([(x+p*math.cos(th)-s*math.sin(th),y+p*math.sin(th)+s*math.cos(th)) for p,s in q])
                elif v[0]==20:
                    w,x1,y1,x2,y2=v[2:7]; L=math.hypot(x2-x1,y2-y1)
                    if L: nx,ny=-(y2-y1)/L*w/2,(x2-x1)/L*w/2; poly([(x+x1+nx,y+y1+ny),(x+x2+nx,y+y2+ny),(x+x2-nx,y+y2-ny),(x+x1-nx,y+y1-ny)])
                else: unk.add(v[0])
        else: unk.add(k)
    def stroke(p,q,w):
        L=math.hypot(q[0]-p[0],q[1]-p[1]); circ(*p,w/2); circ(*q,w/2)
        if L: nx,ny=-(q[1]-p[1])/L*w/2,(q[0]-p[0])/L*w/2; poly([(p[0]+nx,p[1]+ny),(q[0]+nx,q[1]+ny),(q[0]-nx,q[1]-ny),(p[0]-nx,p[1]-ny)])
    body=re.sub(r'%.*?%','',t,flags=re.S)
    for c in body.replace('\n','').split('*'):
        if c.startswith('G04') or not c: continue
        if c=='G36': reg=True; pts=[]; continue
        if c=='G37':
            if len(pts)>2: poly(pts)
            reg=False; continue
        m=re.fullmatch(r'D(\d+)',c)
        if m and int(m.group(1))>=10: a=int(m.group(1)); continue
        if re.fullmatch(r'G0[23].*|G74|.*[IJ].*',c): unk.add('arc '+c[:20])
        m=re.fullmatch(r'(?:G0?1)?(?:X(-?\d+))?(?:Y(-?\d+))?D0?([123])',c)
        if not m: continue
        n=(int(m.group(1))/1e6 if m.group(1) else cur[0],int(m.group(2))/1e6 if m.group(2) else cur[1]); k=m.group(3)
        if reg:
            if k=='2':
                if len(pts)>2: poly(pts)
                pts=[n]
            else: pts.append(n)
        elif k=='3': flash(*n)
        elif k=='1': stroke(cur,n,ap[a][1][0])
        cur=n
    if unk: print('NOT HANDLED',path[-12:],unk)
    return np.array(im)>0
F=draw(glob.glob(G+'/*F_Cu.gtl')[0]); B=draw(glob.glob(G+'/*B_Cu.gbl')[0])
lf,nf=nd.label(F); lb,nb=nd.label(B); par=list(range(nf+nb+1))
def find(i):
    while par[i]!=i: par[i]=par[par[i]]; i=par[i]
    return i
pads=json.load(open(PJ)); np_=[(p['x'],p['y']) for p in pads if p['npth']]
t=open(glob.glob(G+'/*.drl')[0]).read(); tool={int(a):float(b) for a,b in re.findall(r'^T(\d+)C([\d.]+)',t,re.M)}; cur=None; holes=[]
for l in t.split('\n'):
    m=re.fullmatch(r'T(\d+)',l)
    if m: cur=int(m.group(1)); continue
    v=re.findall(r'X(-?[\d.]+)Y(-?[\d.]+)',l)
    if v and cur: xy=[(float(a),-float(b)) for a,b in v]; holes.append((sum(q[0] for q in xy)/len(xy),sum(q[1] for q in xy)/len(xy),tool[cur]))
at=lambda L,x,y:L[min(H-1,max(0,int(y*S))),min(W-1,max(0,int(x*S)))]
plated=[]
for x,y,dia in holes:
    if any(math.hypot(x-a,y-b)<.1 for a,b in np_): continue
    a,b=at(lf,x,y),at(lb,x,y); plated.append((x,y,dia,a,b))
    if a and b: par[find(a)]=find(nf+b)
    else: print('plated hole without copper on both sides',x,y,dia,a,b)
comp=lambda p:find(at(lf,p['x'],p['y'])) if p['F'] else find(nf+at(lb,p['x'],p['y']))
nets={}; own={}; miss=[]
for p in pads:
    if p['npth'] or not p['num']: continue
    raw=at(lf,p['x'],p['y']) if p['F'] else at(lb,p['x'],p['y'])
    if not raw: miss.append(p['n']); continue
    c=comp(p); own.setdefault(c,set()).add(p['net'] or 'NC:'+p['n'])
    if p['net']: nets.setdefault(p['net'],set()).add(c)
print('holes',len(holes),'plated',len(plated),'pads tested',sum(p['num'] and not p['npth'] for p in pads),'nets',len(nets),'pads with no copper',miss)
print('OPEN nets:',{k:len(v) for k,v in nets.items() if len(v)>1}); print('SHORTS:',[sorted(v) for v in own.values() if len(v)>1])
sh=[(k,len({x for x in v})) for k,v in own.items()]
ids={k:next(iter(v)) for k,v in nets.items()}; names=sorted(ids); rev={ids[n]:i+1 for i,n in enumerate(names)}
mf=np.zeros(nf+1,np.int16); mb=np.zeros(nb+1,np.int16)
for i in range(1,nf+1): mf[i]=rev.get(find(i),0)
for i in range(1,nb+1): mb[i]=rev.get(find(nf+i),0)
np.savez_compressed(OUT,F=mf[lf],B=mb[lb],Fc=F,Bc=B,names=np.array(names),vias=np.array([(x,y,d) for x,y,d,_,_ in plated]))
