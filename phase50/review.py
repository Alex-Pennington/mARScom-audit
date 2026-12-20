"""Recompute every gate and join Linux telemetry by CLOCK_MONOTONIC."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from pathlib import Path
from statistics import median
import gzip
import hashlib
import json
import math
import sys

from sample import interval, require
from storage49 import check, ledger, lines, plan, validate
from analyze import analyze, messages, tags

files = {'devices.json','binary.sha256','measurements.jsonl','decisions.txt',
         'qualification.exit','trace.jsonl','release.host.gz','trace.host.gz'}


def summary(series):
    v = sorted(series)
    return dict(n=len(v),median=round(median(v),5),p95=round(v[math.ceil(.95*len(v))-1],5),
                max=round(v[-1],5))


class Host:
    def __init__(self, rows):
        require(len(rows)>1,'short sample')
        self.rows = rows
        self.t = []
        for row in rows:
            require(len(row)==13 and all(type(x) is int and x>=0 for x in row),'bad counter')
            a,z = row[:2]
            require(a<=z and (not self.t or a>prev[1]),'clock reversal')
            if self.t:
                require(all(row[k]>=prev[k] for k in (4,5,8,9,10,11,12)),'counter reset')
            self.t.append((a+z)//2)
            prev = row
        self.quality = dict(nvme_nonzero=sum(r[2]>0 for r in rows),
                            sata_nonzero=sum(r[6]>0 for r in rows),
                            spacing_ms=summary((b-a)/1e6 for a,b in zip(self.t,self.t[1:])),
                            read_ms=summary((r[1]-r[0])/1e6 for r in rows))

    def prior(self,a):
        # All source reads finish before the flush, even if a read straddles it.
        j = bisect_left(self.t,a)-1
        while j>=0 and self.rows[j][1]>=a:
            j -= 1
        i = bisect_left(self.t,a-10_000_000)
        if i>=j:
            return None
        v=self.window(self.t[i],self.t[j])
        return dict(prior_nvme_depth=v['nvme_avg_depth'],prior_sata_depth=v['sata_avg_depth'],
                    prior_ms=v['span_ms'],prior_nvme=v['nvme_peak'],prior_sata=v['sata_peak'],
                    prior_io_pct=v['io_pct'],prior_full_pct=v['full_pct'],prior_cpu_pct=v['cpu_pct'])

    def window(self,a,z):
        lo = bisect_right(self.t,a)-1
        hi = bisect_left(self.t,z)
        require(a<z and 0<=lo<hi<len(self.t),'outside telemetry')
        start,end = self.rows[lo],self.rows[hi]
        ns = self.t[hi]-self.t[lo]
        span = self.rows[lo:hi+1]
        def delta(i):
            return end[i]-start[i]
        return dict(span_ms=ns/1e6,slack_ms=(ns-(z-a))/1e6,
                    max_gap_ms=max(y[0]-x[0] for x,y in zip(span,span[1:]))/1e6,
                    nvme_peak=max(x[2] for x in span),sata_peak=max(x[6] for x in span),
                    nvme_kib=delta(4)/2,sata_kib=delta(8)/2,
                    nvme_avg_depth=round(delta(3)*1e6/ns,5),sata_avg_depth=round(delta(7)*1e6/ns,5),
                    nvme_weighted_ms=delta(3),sata_weighted_ms=delta(7),
                    io_pct=round(delta(10)*1e5/ns,3),full_pct=round(delta(11)*1e5/ns,3),
                    cpu_pct=round(delta(12)*1e5/ns,3))


def host(folder,mode,devices):
    with gzip.open(folder/(mode+'.host.gz'),'rt') as f:
        data = json.load(f)
    require(data['devices']==devices and data['mode']==mode and data['interval_ns']==interval,
            'sidecar identity')
    # Normalize both Munin runs to physical disk names before deriving statistics.
    pair,writer = (devices[k]['disk'] for k in ('pair','writer'))
    require({pair,writer}=={'259:0','8:0'},'confirm disk mapping against bench inventory')
    if pair=='8:0':
        for row in data['rows']:
            row[2:6],row[6:10]=row[6:10],row[2:6]
    return Host(data['rows'])


def windows(rows,h,limits):
    result=[]
    last=0
    for b in rows:
        p = b['probe']
        start = b['origin_ns']
        _,middle,end = b['times']
        require(last<p['start_ns']<=start<start+middle<start+end<=p['end_ns'],'release anchor')
        last=p['end_ns']
        misses={}
        for k in ('enqueue','priority_P_enqueue','inbox','frame_ack'):
            stage,idx = ('enqueue',2) if k=='priority_P_enqueue' else (k,1)
            value=sorted(b['delivery'][stage][idx::4])[23]
            if value>limits[k]:
                misses[k]=value
        result.append(dict(trial=p['trial'],batch=p['position'],misses=misses,
                           status_spikes=sum(v>limits['status_p95_ms'] for v in b['status']),
                           delivery=h.window(start+middle,start+end),
                           status=h.window(start+b['times'][0],start+middle)))
    return result


def diagnostic(rows,h):
    arms=analyze(rows,schedule=plan*4,storage=True)
    gaps,events=[],[]
    groups=defaultdict(list)
    last=0
    for b in rows:
        policy=b['storage']
        pos=b['probe']['position']
        origin=b['origin_ns']
        require(last<origin and len(b['endpoints']['frame_ack'])==100,'trace anchor')
        last=origin+b['times'][2]
        h.window(origin,last)
        samples=list(messages(b,gaps=gaps))
        for failure in arms[policy]['delivery_misses']:
            if failure['batch']!=pos:
                continue
            j=failure['sample']-1
            sample=samples[j]
            begin=b['endpoints']['enqueue'][j]-round(b['delivery']['enqueue'][j]*1e6)
            until=begin+round(failure['ms']*1e6)
            failure['client_wait_to_ack_ns']=sample['client_wait_ns']
            ops=[op for op in sample['operations'] if op['offset_ns']<until-begin]
            failure['operations_started_before_observation']=ops
            item=ledger({policy:dict(delivery_misses=[failure])})[0]
            item['complete']=not any(g['batch']==pos and g['sample']==j+1 for g in gaps)
            item['host']=h.window(origin+begin,origin+until)
            events.append(item)
        for side,a,z,cpu,wait,tag,pre,tx in b['sync48']:
            if side not in ('AW','BW') or not b['times'][1]<=a<b['times'][2]:
                continue
            ms=(z-a)/1e6
            obs=h.window(origin+a,origin+z)
            prior=h.prior(origin+a)
            if prior:
                obs.update(prior)
            obs.update(ms=ms,wait_ms=wait/1e6,cpu_ms=cpu/1e6,tx_wait_ms=tx/1e6)
            band='under5' if ms<5 else '5to20' if ms<20 else '20plus'
            groups[policy+'_'+band].append((obs,pos,tags.get(side+tag,side)))
    strata={}
    for name,group in groups.items():
        longest,pos,stage=max(group,key=lambda x:x[0]['ms'])
        keys=sorted(set().union(*(x[0].keys() for x in group)))
        by_batch=defaultdict(int)
        for _,pos,_ in group:
            by_batch[pos]+=1
        strata[name]=dict(counts_by_batch=dict(by_batch),stats={k:summary(x[0][k] for x in group if k in x[0]) for k in keys},
                          longest=dict(batch=pos,stage=stage,**longest))
    for arm in arms.values():
        arm['delivery_misses']=len(arm['delivery_misses'])
        arm['status_spikes']=len(arm['status_spikes'])
        arm['syncs_per_second']=round(arm['cycles']/arm['seconds'],3)
    return dict(arms=arms,marker_gaps=gaps,misses=events,wal=strata)


def review(folder,manifest):
    entries = [s.split() for s in manifest.read_text().splitlines()]
    require(len(entries)==len(files) and {n for _,n in entries}==files,'checksum list')
    sums = {n:h for h,n in entries}
    for name,digest in sums.items():
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest,name)
    digest=(folder/'binary.sha256').read_text().strip()
    devices=json.loads((folder/'devices.json').read_text())
    batches=lines(folder/'measurements.jsonl')
    validate(batches,devices)
    release=check(folder,expected_source=sums['measurements.jsonl'],expected_digest=digest)
    require((folder/'qualification.exit').read_text().strip()==str(int(not release['passed'])),
            'exit mismatch')
    r=host(folder,'release',devices)
    table=windows(batches,r,release['limits_ms'])
    quality=r.quality
    del r
    rows=lines(folder/'trace.jsonl')
    validate(rows,devices,True)
    require(all(b['binary']==digest for b in rows),'trace binary')
    t=host(folder,'trace',devices)
    return dict(sha256=sums,pair_disk='NVMe' if devices['pair']['disk']=='259:0' else 'SATA',
                release=release,windows=table,release_quality=quality,
                trace_quality=t.quality,diagnostic=diagnostic(rows,t))


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
