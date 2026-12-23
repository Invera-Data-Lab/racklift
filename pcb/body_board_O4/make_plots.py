"""Draws the test plots (PNG) for REV O4. Use: python make_plots.py <maps.npz> <conv.json> <pads.json> <p_old.json> <p_new.json> <out dir>
(maps: copper_test.py heat; conv: converter_sim.py; p_*: pcb/body_board_O2/cap_paths.py on REV O and O2)."""
import sys,json,math,cmath,numpy as np,matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
maps,conv,PJ,po,pn,OUT=sys.argv[1:7]; INK,SUB,GRID,BLUE,ORG='#191919','#666666','#e6e6e6','#257de0','#f47230'
plt.rcParams.update({'font.family':['Helvetica','Arial','DejaVu Sans'],'font.size':10,'text.color':INK,'axes.labelcolor':SUB,'xtick.color':SUB,'ytick.color':SUB,'axes.edgecolor':GRID,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':GRID,'grid.linewidth':.8,'axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,'savefig.dpi':160,'figure.facecolor':'white'})
def head(f,t,s): f.text(.02,.975,t,fontsize=14,fontweight='bold',va='top'); f.text(.02,.925,s,fontsize=9.5,color=SUB,va='top')
# 1 heat
m=np.load(maps); pads={}
for p in json.load(open(PJ)): pads.setdefault(p['n'],p)
cm=LinearSegmentedColormap.from_list('h',['#fff6f0','#fbc6a6','#f47230','#a83f0c','#4a1a04'])
f,ax=plt.subplots(1,3,figsize=(14,5.9)); lab={'U_6V.3':'6 V converter','D2.1':'diode D2','U_TMC.29':'stepper driver','U_M1.9':'motor 1','U_M2.9':'motor 2','U_LDO.2':'3.3 V reg.'}
for a,(k,t) in zip(ax,(('normal','Normal use\n6 V at 1 A'),('heavy','One servo jammed\n6 V at 3 A'),('both servos jammed','Both servos jammed\n6 V at 6 A (over its 5 A rating)'))):
    im=a.imshow(m[k],cmap=cm,vmin=25,vmax=170,extent=[0,99,96,0]); a.grid(False); a.set_xticks([]); a.set_yticks([]); a.set_title(t,fontsize=10.5,loc='left')
    for s in a.spines.values(): s.set_visible(False)
    for n,l in lab.items():
        x,y=pads[n]['x'],pads[n]['y']; T=m[k][max(0,int(y*4)-5):int(y*4)+6,max(0,int(x*4)-5):int(x*4)+6].max()
        a.annotate(f'{l}\n{T:.0f} °C',(x,y),(x+(0 if n!='U_6V.3' else 9),y-(7 if n!='D2.1' else -9)),ha='center',va='center',fontsize=7.5,bbox=dict(boxstyle='round,pad=.25',fc='white',ec='none',alpha=.88))
f.subplots_adjust(left=.02,right=.92,top=.79,bottom=.03,wspace=.05); c=f.add_axes([.935,.1,.012,.62]); cb=f.colorbar(im,cax=c); cb.outline.set_visible(False); c.set_title('°C',fontsize=9,color=SUB)
head(f,'Board temperature: fine in normal use, far too hot if both servos stay jammed','Simulated steady state on the real copper, 25 °C still air. Board surface; the chips inside run a little hotter.'); f.savefig(OUT+'/1_heat_map.png'); plt.close(f)
# 2 6 V rail
C=json.load(open(conv)); f,ax=plt.subplots(1,2,figsize=(12,5),sharey=True)
for a,(k,t) in zip(ax,(('one servo jams, 3 A','One servo jams (3 A)'),('both jammed, 3 A each','Both servos jam (6 A)'))):
    for lp,col in(('fast loop',BLUE),('slow loop',ORG)):
        r=[(1000*q[0],q[3]) for q in C[f'6V|{lp}|{k}']]; a.plot(*zip(*r),color=col,lw=2,label='converter reacts fast' if lp[0]=='f' else 'converter reacts slowly')
    a.axhline(4.8,color=SUB,lw=1.5,ls=(0,(4,2.7))); a.text(19.9,4.77,'servo minimum 4.8 V',ha='right',va='top',fontsize=9,color=SUB); a.set_title(t,loc='left',fontsize=10.5); a.set_xlabel('ms after the servo jams'); a.set_ylim(3.8,6.8)
ax[0].set_ylabel('volts at the servo'); ax[1].legend(frameon=False,loc='upper right',fontsize=9); f.subplots_adjust(left=.06,right=.98,top=.8,bottom=.12,wspace=.06)
head(f,'6 V servo supply: a short dip, then it recovers','Simulated, 14.8 V battery. The chip maker does not publish its control loop, so the real board should land between the two lines.'); f.savefig(OUT+'/2_servo_supply_dip.png'); plt.close(f)
# 3 load cell noise
o,n=json.load(open(po)),json.load(open(pn)); Lp=lambda p:1.5+p['mm']*.2*math.log(5.98*1.6/(.8*p['w']+.035))+p['vias']
def H(F,L7,filt):
    w=2j*math.pi*F; z7=w*L7*1e-9+.02+1/(w*.1e-6); y=1/z7+1e-3; zs=.05+w*20e-9
    if not filt: return abs(1/(1+(zs+.01)*y))
    y+=1/(w*3e-9+.005+1/(w*8e-6)); return abs(1/(1+(zs+10)*y))
F=np.logspace(3,7.7,700); f,a=plt.subplots(figsize=(10,5.4))
print('check O2/O4 at 400 kHz:',round(H(4e5,3.3,0),4),round(H(4e5,3.3,1),5))
for L,fl,col,l in((Lp(o['C7 analog']),0,ORG,'REV O (first board)'),(3.3,1,BLUE,'REV O4')): a.loglog(F,[100*H(x,L,fl) for x in F],color=col,lw=2,label=l)
a.axvline(4e5,color=SUB,lw=1.5,ls=(0,(4,2.7))); a.text(4.4e5,1100,'5 V converter, 400 kHz',fontsize=9,color=SUB,va='top')
for L,fl in((Lp(o['C7 analog']),0),(3.3,1)): v=100*H(4e5,L,fl); a.plot(4e5,v,'o',ms=8,mfc=ORG if not fl else BLUE,mec='white',mew=2); a.annotate(f'{v:.0f}%' if v>1 else f'{v:.1f}%',(4e5,v),(-8,-12),textcoords='offset points',ha='right',va='top',fontsize=10)
a.set_xticks([1e3,1e4,1e5,1e6,1e7],['1 kHz','10 kHz','100 kHz','1 MHz','10 MHz']); a.set_yticks([.1,1,10,100,1000],['0.1%','1%','10%','100%','1000%']); a.set_ylim(.1,1500); a.minorticks_off(); a.set_ylabel('share of 3.3 V noise that gets through'); a.legend(frameon=False,loc='lower left'); f.subplots_adjust(left=.1,right=.98,top=.83,bottom=.08)
head(f,'Load cell chip: about 240 times less converter noise','Simulated share of 3.3 V supply ripple that reaches the HX711 analog pin. Lower is better.'); f.savefig(OUT+'/3_load_cell_noise.png'); plt.close(f)
# 4 capacitor distance
R=[('C7  load cell chip',('C7 analog',)),('C_VCP  stepper driver',('C_VCP','C_VCP b')),('C_LDO2  3.3 V regulator',('C_LDO2',)),('C_CP  stepper driver',('C_CP','C_CP b')),('C5  switch input chip',('C5',)),('C_TIO  stepper driver',('C_TIO',)),('C_5VO  stepper driver',('C_5VO',))]
f,a=plt.subplots(figsize=(10,5.6)); y=np.arange(len(R))
for i,(l,k) in enumerate(R):
    A,B=sum(o[q]['mm'] for q in k),sum(n[q]['mm'] for q in k); a.barh(i-.18,A,.3,color=ORG,label='REV O' if not i else None); a.barh(i+.18,B,.3,color=BLUE,label='REV O4' if not i else None); a.text(A+.4,i-.18,f'{A:.1f}',va='center',fontsize=9); a.text(B+.4,i+.18,f'{B:.1f}',va='center',fontsize=9)
a.set_yticks(y,[l for l,_ in R],color=INK); a.invert_yaxis(); a.grid(axis='y',visible=False); a.set_xlabel('mm of copper between capacitor and chip pin (both sides added for C_VCP and C_CP)'); a.legend(frameon=False,loc='lower right'); f.subplots_adjust(left=.22,right=.97,top=.85,bottom=.1)
head(f,'All seven capacitors moved closer to their chips','Measured along the copper on the board. Shorter is better.'); f.savefig(OUT+'/4_capacitor_distance.png'); plt.close(f)
