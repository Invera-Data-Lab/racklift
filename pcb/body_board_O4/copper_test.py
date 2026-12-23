"""Voltage drop (ir) or heat (heat) solved on the real Gerber copper (gerber_test.py's npz). 1 oz = 35 um, 0.3 mm vias with 20 um wall.
Use: pixi run python copper_test.py ir|heat <copper.npz> <pads.json>. Loads and losses are the estimates written below."""
import sys,json,math,numpy as np,scipy.sparse as sp
from scipy.sparse.linalg import spsolve
mode,NPZ,PJ=sys.argv[1:4]; z=np.load(NPZ); names=list(z['names']); vias=z['vias']; pads={}
for p in json.load(open(PJ)): pads.setdefault(p['n'],[]).append(p)
def coarse(m,k): h,w=m.shape; h-=h%k; w-=w%k; return m[:h,:w].reshape(h//k,k,w//k,k).mean((1,3),dtype=np.float32)
def grid(F,B,k,sheet,viaG,ground=None):
    """conductance matrix for two layers; sheet = conductance per square"""
    h,w=F.shape; n=h*w; c=np.concatenate([F.ravel(),B.ravel()]).astype(float); I=[];J=[];G=[]
    ix=np.arange(n).reshape(h,w)
    for o in (0,n):
        for a,b in((ix[:,:-1],ix[:,1:]),(ix[:-1],ix[1:])):
            a=a.ravel()+o;b=b.ravel()+o; g=2*sheet(c[a])*sheet(c[b])/(sheet(c[a])+sheet(c[b])+1e-30); q=g>1e-9; I.append(a[q]);J.append(b[q]);G.append(g[q])
    v=[]
    for x,y,d in vias:
        i=ix[min(h-1,int(y*40/k)),min(w-1,int(x*40/k))]
        if viaG(i,n,d): v.append((i,i+n,viaG(i,n,d)))
    if v: a,b,g=map(np.array,zip(*v)); I.append(a);J.append(b);G.append(g)
    return map(np.concatenate,(I,J,G))
def lap(I,J,G,N): return sp.csr_matrix((np.r_[G,G,-G,-G],(np.r_[I,J,I,J],np.r_[I,J,J,I])),shape=(N,N))
if mode=='ir':
    RS=0.00049*1.15  # ohm/sq, copper at about 60 C
    V=14.8; i6=6*6.1/.88/V
    CASES=[('VBAT_RAW',['J1.2'],{'Q_REV.5':2.2,'Q_REV.6':2.2,'Q_REV.7':2.2,'Q_REV.8':2.2}),
      ('VBAT',['Q_REV.1','Q_REV.2','Q_REV.3'],{'U_6V.5':i6,'U_M1.5':1.4,'U_M2.5':1.4,'U_TMC.22':.5,'U_TMC.28':.5,'U_5V.3':.3}),
      ('+6V',['L2.2'],{'J8.9':3,'J9.9':3}),('SW_6V',['D2.1'],{'L2.1':6}),('SW_6V',['U_6V.3'],{'L2.1':6}),
      ('+5V',['L1.2'],{'D_5V.2':.6,'J8.1':.1,'J9.1':.1}),('V5_LOGIC',['D_5V.1'],{'U_LDO.1':.6}),
      ('+3V3',['U_LDO.5'],{'U_ESP.2':.5,'U_HX.16':.01,'U_PCA.28':.02,'U_MCP.9':.02,'U_TMC.15':.02,'U_USB.16':.03}),
      ('H1_MOT_A',['U_M1.6'],{'J8.13':1.4}),('H1_MOT_B',['U_M1.8'],{'J8.14':1.4}),('H2_MOT_A',['U_M2.6'],{'J9.13':1.4}),('H2_MOT_B',['U_M2.8'],{'J9.14':1.4}),
      ('M_OA1',['U_TMC.24'],{'J4.1':1.7}),('M_OA2',['U_TMC.21'],{'J4.2':1.7}),('M_OB1',['U_TMC.26'],{'J4.3':1.7}),('M_OB2',['U_TMC.1'],{'J4.4':1.7}),
      ('GND',['J1.1'],{'J8.10':1.5,'J8.12':1.5,'J9.10':1.5,'J9.12':1.5,'D2.2':-6*.59,'U_M1.9':1.4,'U_M2.9':1.4,'U_TMC.29':1,'U_ESP.39':.5,'U_5V.1':-.3})]
    for net,src,snk in CASES:
        k=10 if net=='GND' else 5; t=names.index(net)+1; F=coarse(z['F']==t,k); B=coarse(z['B']==t,k); h,w=F.shape; n=h*w; N=2*n; c=np.r_[F.ravel(),B.ravel()]
        I,J,G=grid(F,B,k,lambda x:np.where(x>.05,x,0)/RS,lambda i,n,d:0 if c[i]<.05 or c[i+n]<.05 else (1/.0014 if d<.35 else 1/.0003))
        L=lap(I,J,G,N); rhs=np.zeros(N); fix=np.zeros(N,bool)
        def cells(name):
            o=[]
            for p in pads[name]:
                for off,l in((0,'F'),(n,'B')):
                    if not p[l]: continue
                    yy,xx=np.ogrid[:h,:w]; m=((xx+.5)*k/40-p['x'])**2+((yy+.5)*k/40-p['y'])**2<(.35 if 'TMC' not in name or name=='U_TMC.29' else .13)**2
                    q=np.flatnonzero(m.ravel())+off; o+=[a for a in q if c[a]>.3]
            return np.array(o) if o else (_ for _ in ()).throw(SystemExit('no cells '+name))
        for s in src: fix[cells(s)]=1
        S={s:cells(s) for s in snk}
        for s,i in snk.items(): rhs[S[s]]-=i/len(S[s])
        from scipy.sparse.csgraph import connected_components
        _,lab=connected_components(L); ok=np.isin(lab,np.unique(lab[fix])); q=ok&~fix; A=L[q][:,q].tocsc(); v=np.zeros(N); v[q]=spsolve(A,rhs[q])
        cur=np.abs((v[I]-v[J])*G); same=J-I<n; dens=np.zeros(N); np.maximum.at(dens,I[same],cur[same]/(k/40)); bad=np.zeros(N,bool)
        for cc in list(S.values())+[cells(s) for s in src]: bad[cc]=1
        near=np.zeros((2,h,w),bool); near.ravel()[bad]=1
        from scipy.ndimage import binary_dilation
        near[0]=binary_dilation(near[0],iterations=max(2,24//k)); near[1]=binary_dilation(near[1],iterations=max(2,24//k)); dd=np.where(near.ravel(),0,dens); m=int(dd.argmax())
        vi=cur[~same].max() if (~same).any() else 0
        print(f"{net:9s} drop mV:",{s:round(-v[S[s]].mean()*1000,1) for s in snk},f"| peak {dd[m]:.1f} A/mm at ({(m%n)%w*k/40:.1f},{(m%n)//w*k/40:.1f}) {'F' if m<n else 'B'} | max via {vi:.2f} A")
else:
    k=10; F=coarse(z['Fc'],k); B=coarse(z['Bc'],k); h,w=F.shape; n=h*w; N=2*n; cell=k/40*1e-3; kc=390*35e-6; kf=.3*.8e-3
    I,J,G=grid(F,B,k,lambda x:kc*np.clip(x,0,1)**1.5+kf,lambda i,n,d:.0049 if d<.35 else .02)
    I=np.r_[I,np.arange(n)];J=np.r_[J,np.arange(n)+n];G=np.r_[G,np.full(n,.3/1.5e-3*cell**2)]
    H=10.0; L=lap(I,J,G,N)+sp.diags(np.full(N,H*cell**2)); from scipy.sparse.linalg import splu; lu=splu(L.tocsc())
    def losses(i6,im,ist,i5):
        D=.42; return {'U_6V':(i6**2*.08*1.3*D+.5*14.8*i6*60e-9*180e3+.05,2.5),'D2':(.5*i6*(1-D),15),'L2':(i6**2*.03,10),'U_M1':(im**2*.565*1.4+.05,4),'U_M2':(im**2*.565*1.4+.05,4),
           'U_TMC':(ist**2*2*.34*1.3+.15,5),'U_LDO':(1.4*i5*.6,60),'U_5V':(.15,30),'D_5V':(.35*i5,20),'Q_REV':((i6*.47+2*im+.7)**2*.017,15)}
    PAD={'U_6V':('U_6V.3',5),'D2':('D2.1',1.5),'L2':('L2.1',3),'U_M1':('U_M1.9',1.2),'U_M2':('U_M2.9',1.2),'U_TMC':('U_TMC.29',1.4),'U_LDO':('U_LDO.2',.5),'U_5V':('U_5V.1',.4),'D_5V':('D_5V.1',1.5),'Q_REV':('Q_REV.6',1)}
    yy,xx=np.ogrid[:h,:w]
    for lab,a in(('normal: 6 V 1 A, motors 0.6 A, stepper 1.0 A',(1,.6,1.0,.3)),('heavy: 6 V 3 A (one servo jammed), motors 1.0 A, stepper 1.2 A',(3,1.0,1.2,.4)),('6 V 4 A continuous',(4,1.0,1.2,.4)),('both servos jammed: 6 V 6 A, motors stalled 1.4 A',(6,1.4,1.2,.4))):
        P=losses(*a); rhs=np.zeros(N); C={}
        for r,(pw,_) in P.items():
            nm,rad=PAD[r]; p=max(pads[nm],key=lambda q:q['x']) if r=='U_6V' else pads[nm][0]
            m=((xx+.5)*k/40-p['x'])**2+((yy+.5)*k/40-p['y'])**2<rad**2; q=np.flatnonzero(m.ravel()); q=q[F.ravel()[q]>.5]; C[r]=q; rhs[q]+=pw/len(q)
        T=lu.solve(rhs); MAPS=globals().setdefault('MAPS',{}); MAPS[lab.split(':')[0]]=(25+T[:n].reshape(h,w)).astype(np.float32); print(f"{lab}: total {sum(p for p,_ in P.values()):.1f} W"); print('   chip temperature in 25 C air:',{r:f"{25+T[C[r]].mean()+P[r][0]*P[r][1]:.0f}C ({P[r][0]:.2f}W)" for r in P})
    if len(sys.argv)>4: np.savez_compressed(sys.argv[4],**MAPS)
