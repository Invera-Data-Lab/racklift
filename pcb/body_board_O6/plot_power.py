"""Plots of racklift_sim --power --trace runs. Use: python plot_power.py <cycle.csv> <30min.csv> <empty.csv> <jam both.csv> <out dir>"""
import sys,csv,matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
def rd(f):
    r=list(csv.DictReader(open(f))); return {k:[x[k] if k=='step' else float(x[k]) for x in r] for k in r[0]}
cyc,m30,emp,jam=[rd(f) for f in sys.argv[1:5]]; OUT=sys.argv[5]; INK,SUB,GRID,B,O,G='#191919','#666666','#e6e6e6','#257de0','#f47230','#00b894'
plt.rcParams.update({'font.family':['Helvetica','Arial','DejaVu Sans'],'font.size':10,'text.color':INK,'axes.labelcolor':SUB,'xtick.color':SUB,'ytick.color':SUB,'axes.edgecolor':GRID,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':GRID,'axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,'savefig.dpi':160})
def head(f,t,s): f.text(.02,.98,t,fontsize=14,fontweight='bold',va='top'); f.text(.02,.94,s,fontsize=9.5,color=SUB,va='top')
f,ax=plt.subplots(3,1,figsize=(12,7.6),sharex=True)
for a,k,l,c in((ax[0],'ibat','battery current (A)',B),(ax[1],'i6','6 V converter current (A)',B),(ax[2],'v6','6 V supply (V)',B)): a.plot(cyc['t'],cyc[k],color=c,lw=1.6); a.set_title(l,loc='left',fontsize=10.5)
ax[0].set_ylim(0,2.4); ax[1].set_ylim(0,7); ax[1].axhline(5,color=SUB,lw=1.5,ls=(0,(4,2.7))); ax[1].text(cyc['t'][-1],5.1,'5 A rating',ha='right',va='bottom',fontsize=9,color=SUB); ax[2].set_ylim(4.5,6.6); ax[2].axhline(4.8,color=SUB,lw=1.5,ls=(0,(4,2.7))); ax[2].text(cyc['t'][-1],4.84,'servo minimum',ha='right',va='bottom',fontsize=9,color=SUB)
t0=None
for t,s in zip(cyc['t']+[1e9],cyc['step']+['']):
    sw='swivel' in s
    if sw and t0 is None: t0=t
    if not sw and t0 is not None:
        for a in ax: a.axvspan(t0,min(t,cyc['t'][-1]),color='#f3f3f3',lw=0)
        ax[0].text((t0+min(t,cyc['t'][-1]))/2,2.36,'legs turn',ha='center',va='top',fontsize=8.5,color=SUB); t0=None
ax[2].set_xlabel('seconds'); f.subplots_adjust(left=.05,right=.98,top=.86,bottom=.07,hspace=.32)
head(f,'One pick-and-place cycle: the peaks come when both legs turn','Simulated with the real controller and the robot physics, full battery. Grey: legs turning.'); f.savefig(OUT+'/6_power_cycle.png'); plt.close(f)
f,ax=plt.subplots(1,3,figsize=(14,5)); a=ax[0]; mn=[x/60 for x in m30['t']]
for k,l,c in(('tmc_c','stepper driver',O),('ldo_c','3.3 V regulator',G),('buck6_c','6 V converter',B)): a.plot(mn,m30[k],color=c,lw=2,label=l)
a.set_ylim(20,80); a.set_title('Chip temperature, 30 min non-stop (°C)',loc='left',fontsize=10.5); a.set_xlabel('minutes'); a.legend(frameon=False,loc='upper right',ncols=1)
a=ax[1]; a.plot([x/3600 for x in emp['t']],emp['vbat'],color=B,lw=1.4); a.axhline(12,color=SUB,lw=1.5,ls=(0,(4,2.7))); a.text(0,12.05,'battery protection cuts off',va='bottom',fontsize=9,color=SUB); a.axhline(13.2,color=SUB,lw=1.5,ls=(0,(4,2.7))); a.text(0,13.25,'robot finishes its job and parks',va='bottom',fontsize=9,color=SUB); a.set_ylim(11.5,17); a.set_title('Battery over a full charge (V, lowest each second)',loc='left',fontsize=10.5); a.set_xlabel('hours of non-stop work')
a=ax[2]; tj=next(t for t,i in zip(jam['t'],jam['i6']) if i>5 and t>42); s=[(t-tj,x+y) for t,x,y in zip(jam['t'],jam['servo1_a'],jam['servo2_a']) if -2<t-tj<8]; a.plot(*zip(*s),color=O,lw=2); a.set_ylim(0,7); a.axhline(5,color=SUB,lw=1.5,ls=(0,(4,2.7))); a.text(8,5.1,'converter rating',ha='right',va='bottom',fontsize=9,color=SUB); a.set_title('Both servos jam mid-job: servo current (A)',loc='left',fontsize=10.5); a.set_xlabel('seconds after the jam')
f.subplots_adjust(left=.04,right=.98,top=.79,bottom=.11,wspace=.15); head(f,'','Simulated, 25 °C room, 4 x 2.5 Ah cells, no pause between jobs.'); f.text(.02,.985,'Over time: cool chips, about 5.5 hours per charge, and a jam ends by itself',fontsize=14,fontweight='bold',va='top'); f.savefig(OUT+'/7_power_long_run.png')
print('servo total peak',max(x for _,x in s),'above 5 A for',round(sum(1 for _,x in s if x>5)*.02,2),'s')
