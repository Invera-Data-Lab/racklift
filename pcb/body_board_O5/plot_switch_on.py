"""Switch-on waveform of the 6 V rail without (O4) and with (O5) C_6FF, from cff_sim.py's model. Use: python plot_switch_on.py <out.png>"""
import sys,os,inspect
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','body_board_O4')); import cff_sim as c
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
src=inspect.getsource(c.sim).replace('def sim(','def wave(').split('    pk=max')[0]+'    return o\n'; ns=dict(vars(c)); exec(src,ns)
plt.rcParams.update({'font.family':['Helvetica','Arial','DejaVu Sans'],'text.color':'#191919','axes.labelcolor':'#666666','xtick.color':'#666666','ytick.color':'#666666','axes.edgecolor':'#e6e6e6','axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':'#e6e6e6','axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,'savefig.dpi':160})
f,ax=plt.subplots(1,2,figsize=(12,5),sharey=True)
for a,(g,t) in zip(ax,((.1,'Low loop gain (worst case)'),(1,'Medium loop gain'))):
    for cff,col,l in((0,'#f47230','REV O4, no C_6FF'),(22e-9,'#257de0','REV O5, 22 nF')):
        o=ns['wave'](gain=g,**dict(c.B,cff=cff,hub=True)); r=[x for x in o if x[0]<.03]; a.plot([1000*x[0] for x in r],[(x[1]+x[2])/2 for x in r],color=col,lw=2,label=l)
    a.axhline(7.2,color='#666666',lw=1.5,ls=(0,(4,2.7))); a.text(29.8,7.25,'7.2 V: lowest published servo maximum',ha='right',va='bottom',fontsize=9,color='#666666'); a.set_title(t,loc='left',fontsize=10.5); a.set_xlabel('ms after switch-on'); a.set_ylim(0,9.5)
ax[0].set_ylabel('6 V supply (V)'); ax[1].legend(frameon=False,loc='lower right'); f.subplots_adjust(left=.06,right=.98,top=.8,bottom=.12,wspace=.06)
f.text(.02,.975,'Switch-on: the added capacitor keeps the servo supply below 7.2 V',fontsize=14,fontweight='bold',va='top'); f.text(.02,.925,'Simulated, leg hubs connected. The chip maker does not publish the loop gain, so two values are shown.',fontsize=9.5,color='#666666',va='top'); f.savefig(sys.argv[1])
