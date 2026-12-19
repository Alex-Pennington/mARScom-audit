from verify import batch, lines, here, stats
for h in [['local'],['hosted','repeat']]:
 a=[batch(b['probe']) for host in h for b in lines(here/'evidence'/(host+'.jsonl'))]
 for kind in ['status','send']:
  rows=[x for b in a for x in (b[:100] if kind=='status' else b[100:])]
  print(h,kind,len(rows),sum(x['queued'] for x in rows))
  def summary(k,func):
   m=stats(map(func,rows))
   print(k,*(round(m[z]/1e6,4) for z in ('median','p95','peak')))
  for k in ['prepare','connect','writable','send','readable','read','decode','close']:
   summary(k,lambda x:x['client'][k]['wall'])
  summary('write_to_ready',lambda x:x['write_to_ready'])
  if kind=='send':
   for k in ['route','policy','address','mutex','begin','render','insert_event','commit','wake']:
    summary(k,lambda x:x['parts'][k])
   for k in rows[0]['delivery']:
    summary(k,lambda x:x['delivery'][k])
  for source,stage in ([('client','decode'),('client','readable')] if kind=='status' else
                        [('worker','route'),('worker','address'),('client','send'),('worker','commit')]):
   peak=max(rows,key=lambda x:x[source][stage]['wall'])
   print('peak counters ns',source,stage,peak[source][stage])
  if kind=='send':
   print('longest inbox observation lag ns',max(rows,key=lambda x:x['delivery']['inbox_lag'])['delivery'])
