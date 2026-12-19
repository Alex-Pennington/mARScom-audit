"""Run the unmodified release and an independent request-level diagnostic."""
from pathlib import Path
import json
import os
import resource
import socket
import select
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import pairs
from phase32.collect import run
from phase38.collect import order,client
from phase43.collect import intervals


def join(requests,events):
    result=[]
    base=requests[0][2][0][0]
    for key,kind,points in requests:
        origin=points[0][0]
        matches=[e for e in events if e[:3]==[*key,kind] and origin<=e[4+4*(3 if e[3] else 6)]<=points[-1][0]]
        if len(matches)!=1:
            raise ValueError('unmatched or ambiguous socket')
        event=matches[0]
        events.remove(event)
        server=[event[i:i+4] for i in range(4,len(event),4)]
        def relative(seq):
            _,c,w,n=seq[0]
            return [[a-origin,b-c,d-w,f-n] for a,b,d,f in seq]
        result.append(dict(offset=origin-base,kind=kind,queued=event[3],
                           client=relative(points),server=relative(server)))
    if events:
        raise ValueError('extra event')
    return result


def probe(root,mode):
    original=pairs.call
    spawn=subprocess.Popen
    requests=[]
    ids=[]
    observed=[]
    polls={}
    sleep=time.sleep
    def poll_sleep(seconds):
        if seconds!=.002:
            return sleep(seconds)
        a=point()
        sleep(seconds)
        b=point()
        polls[ids[-1]][-1].extend([a[0],b[0],b[2]-a[2]])
    class TimedSocket(socket.socket):
        def connect(self,address):
            points.append(point())
            return super().connect(address)
    points=[]
    now=time.monotonic_ns
    sched=os.open('/proc/thread-self/schedstat',os.O_RDONLY)
    def point():
        wait=int(os.pread(sched,128,0).split()[1])
        forced=resource.getrusage(resource.RUSAGE_THREAD).ru_nivcsw
        return [now(),time.thread_time_ns(),wait,forced]

    def request(port,**msg):
        cmd=msg['cmd']
        if cmd=='get':
            a=point()
            reply=original(port,**msg)
            b=point()
            polls.setdefault(msg['id'],[]).append([a[0],b[0],b[1]-a[1],b[2]-a[2]])
            return reply
        if cmd not in ('status','send_acp127'):
            return original(port,**msg)
        kind=1 if cmd=='status' else 2
        direct=kind==1 and mode=='direct'
        points.clear()
        points.append(point())
        with patch.object(socket,'socket',TimedSocket), (client.connect(port) if direct else socket.create_connection(('127.0.0.1',port),timeout=4)) as s:
            points.append(point())
            data=client.STATUS if direct else json.dumps(msg).encode()+b'\n'
            points.append(point())
            if not select.select([], [s], [], 4)[1]:
                raise TimeoutError("writable")
            points.append(point())
            s.sendall(data)
            points.append(point())
            if not select.select([s], [], [], 4)[0]:
                raise TimeoutError("readable")
            points.append(point())
            if direct:
                line=client.read(s)
            else:
                with s.makefile('rb') as stream:
                    line=stream.readline()
            points.append(point())
            reply=json.loads(line)
            points.append(point())
            key=[port,s.getsockname()[1]]
        points.append(point())
        requests.append((key,kind,points.copy()))
        if kind==2:
            ids.append(reply["id"])
        return reply

    # Preserve the readiness calls, but begin measurement only after both
    # stations report ready. One request per socket in this workload.
    from contextlib import contextmanager
    stations=pairs.stations
    @contextmanager
    def ready(*args):
        with stations(*args) as port, patch.object(pairs,'call',request), patch.object(time,'sleep',poll_sleep):
            yield port

    def record(stage,mode,trial,elapsed,ok,**kw):
        if stage in ('inbox','frame_ack'):
            observed.append((stage,now()))
        if not ok:
            raise ValueError(stage)
    with tempfile.TemporaryFile(mode='w+') as log:
        with patch.object(subprocess,'Popen',lambda *a,**kw: spawn(*a,stderr=log,**kw)), \
             patch.object(pairs,'stations',ready):
            pairs.phoenix(root,None,False,record,25)
        log.seek(0)
        delivery={}
        sql={}
        routes={}
        gets={}
        for line in log:
            if line.startswith('GET46 '):
                _,ident,*values=line.split()
                gets.setdefault(ident,[]).append(list(map(int,values)))
            if line.startswith('ROUTE46 '):
                _,ident,*values=line.split()
                if ident in routes:
                    raise ValueError("duplicate route")
                routes[ident]=list(map(int,values))
            if line.startswith('SQL46 '):
                _,ident,stage,*values=line.split()
                entry=sql.setdefault(ident,{})
                if stage in entry:
                    raise ValueError("duplicate SQL")
                entry[stage]=list(map(int,values))
            if line.startswith('DEL45 '):
                _,ident,stage,t=line.split()
                entry=delivery.setdefault(ident,{})
                if stage in entry:
                    raise ValueError('duplicate delivery stage')
                entry[stage]=int(t)
        log.seek(0)
        events=[list(map(int,line.split()[1:])) for line in log if line.startswith('PATH45 ')]
    os.close(sched)
    base=requests[0][2][0][0]
    calls=join(requests,[e for e in events if e[4+4*(3 if e[3] else 6)]>=base])
    if len(ids)!=100 or set(ids)!=set(delivery) or len(observed)!=200:
        raise ValueError('delivery count')
    for i,ident in enumerate(ids):
        r=calls[100+i]
        origin=base+r['offset']
        r['sql']=sql[ident]
        for v in r['sql'].values():
            v[0]-=origin
            v[1]-=origin
        route=routes[ident]
        r['route']=[[route[j]-origin,*route[j+1:j+3]] for j in range(0,len(route),3)]
        r['polls']=[]
        for client_poll,worker in zip(polls[ident],gets[ident],strict=True):
            for n in ([0,1,4,5] if len(client_poll)==7 else [0,1]):
                client_poll[n]-=origin
            r['polls'].append(client_poll[:4]+[v-origin for v in worker[:3]]+worker[3:]+client_poll[4:])
        times=delivery[ident]
        for name,t in observed[2*i:2*i+2]:
            times[name]=t
        r['delivery']={k:t-base-r['offset'] for k,t in times.items()}
    return dict(base=base,calls=calls,mode=mode,cpus=sorted(os.sched_getaffinity(0)))


def collect(root,apps,launcher,tool,replica):
    def diagnose(prefix,paths,name):
        result=json.loads(subprocess.check_output([*prefix,__file__,'probe',replica,mode]))
        base=result.pop('base')
        last=result['calls'][-1]
        end=last['offset']+last['client'][-1][0]
        result['writers']=[intervals(p,base,end) for p in paths]
        return result
    for mode in order:
        run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
            lowest=True,foreground_cpu='2,3',diagnose=diagnose,
            trial_script=here.parent/'phase38/direct.py' if mode=='direct' else None)


if __name__=='__main__':
    if sys.argv[1]=='probe':
        print(json.dumps(probe(Path(sys.argv[2]).resolve(),sys.argv[3])))
    else:
        collect(*(Path(x).resolve() for x in sys.argv[1:]))
