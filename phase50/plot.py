"""Plot the primary Munin burst after verifying its pinned handoff."""
from pathlib import Path
import sys
import json
from review import host, lines, review
import matplotlib.pyplot as plt
import matplotlib.ticker as ticks

base=Path(__file__).resolve().parent
folder=Path(sys.argv[1])
result=review(folder,base/'nvme.sha256')
assert json.loads(json.dumps(result))==json.loads((base/'evidence/nvme.json').read_text())
b=lines(folder/'trace.jsonl')[27]
h=host(folder,'trace',json.loads((folder/'devices.json').read_text()))
_,start,end=b['times']
origin=b['origin_ns']
data=[((a-start)/1e9,(z-a)/1e6,wait/1e6) for side,a,z,cpu,wait,*_ in b['sync48']
      if side.endswith('W') and start<=a<end]
t,wall,wait=zip(*data)
step=100_000_000
x=[]
windows=[]
for a in range(start,end-step+1,step):
    x.append((a+step/2-start)/1e9)
    windows.append(h.window(origin+a,origin+a+step))

ink='#162b46'
teal='#007d75'
amber='#bc511d'
plt.rcParams.update({'font.size':10,'text.color':ink,'axes.labelcolor':ink,
                     'xtick.color':ink,'ytick.color':ink})
fig,axes=plt.subplots(3,1,figsize=(10,6.2),sharex=True,gridspec_kw={'height_ratios':[1.4,1,1]})
fig.subplots_adjust(top=.83,bottom=.12,left=.115,right=.96,hspace=.33)
fig.text(.035,.935,'Munin   /   Long WAL flushes in diagnostic batch 28',fontsize=17,weight='bold')
fig.text(.035,.88,'SQLite on NVMe   ·   Competing writes on SATA   ·   Host counters in 100 ms intervals',fontsize=11)
axes[0].scatter(t,wall,s=9,color=amber,label='WAL sync')
axes[0].scatter(t,wait,s=6,color=teal,label='Thread runnable wait')
axes[0].set_ylabel('Time (ms)')
for ax,k1,k2,label1,label2,axis in [
    (axes[1],'nvme_avg_depth','sata_avg_depth','NVMe','SATA','Mean depth'),
    (axes[2],'io_pct','cpu_pct','I/O pressure','CPU pressure','PSI some (%)')]:
    for key,label,color in ((k1,label1,amber),(k2,label2,teal)):
        ax.plot(x,[d[key] for d in windows],c=color,label=label,lw=1.6)
    ax.set_ylabel(axis)
for ax in axes:
    ax.set_xlim(0,(end-start)/1e9)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_locator(ticks.MaxNLocator(4))
    ax.grid(axis='y',color='#dae2eb',linewidth=.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0,pad=6)
    ax.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=2,frameon=False,borderaxespad=0)
axes[-1].set_xlabel('Seconds from start of delivery window')
fig.savefig(base/'evidence/burst.png',dpi=150)
