"""Compare the actual Store read with the prior query on synthetic indexed tables."""
import json
from pathlib import Path
import re
import sqlite3
import statistics
import sys
import time

old = ("SELECT COUNT(DISTINCT r.receipt_msg_id) FROM messages m JOIN out_receipts r"
       " ON r.out_id = m.id WHERE m.direction = 'out'")


def compare(path):
    source=path.read_text().split('receipts(db, ',1)[1].split('),\n',1)[0]
    new=''.join(re.findall(r'"([^"]*)"',source))
    db=sqlite3.connect(':memory:')
    db.executescript("""
        CREATE TABLE messages(id TEXT PRIMARY KEY,direction TEXT,state TEXT,prec TEXT,created_at INTEGER);
        CREATE INDEX messages_queue ON messages(direction,state,prec,created_at);
        CREATE TABLE out_receipts(out_id TEXT PRIMARY KEY,receipt_msg_id TEXT NOT NULL);
        CREATE INDEX out_receipts_rx ON out_receipts(receipt_msg_id);
    """)
    result=dict(sqlite=sqlite3.sqlite_version,plans={},cases=[])
    for label,sql in [('previous',old),('current',new)]:
        result['plans'][label]=[row[-1] for row in db.execute('EXPLAIN QUERY PLAN '+sql)]
    for count,n in [(0,0),(10000,0),(10000,100),(10000,10000)]:
        db.execute('DELETE FROM messages')
        db.execute('DELETE FROM out_receipts')
        db.executemany("INSERT INTO messages VALUES(?,?,'sent','R',1)",
                       ((str(i),'in' if i%5==0 else 'out') for i in range(count)))
        db.executemany('INSERT INTO out_receipts VALUES(?,?)',
                       ((str(i),str(i//2)) for i in range(n)))
        if n:
            db.execute("INSERT INTO out_receipts VALUES('missing','orphan')")
        expected=len({i//2 for i in range(n) if i%5})
        row=dict(messages=count,associations=n,expected=expected)
        times={'previous':[],'current':[]}
        for label,sql in [('previous',old),('current',new)]:
            steps=0
            def tick():
                nonlocal steps
                steps+=1
                return 0
            db.set_progress_handler(tick,1)
            value=db.execute(sql).fetchone()[0]
            db.set_progress_handler(None,0)
            if value!=expected:
                raise ValueError((label,value,expected))
            row[label+'_instructions']=steps
        for label,sql in [('previous',old),('current',new),('current',new),('previous',old)]*10:
            start=time.perf_counter_ns()
            value=db.execute(sql).fetchone()[0]
            times[label].append(time.perf_counter_ns()-start)
            if value!=expected:
                raise ValueError(label)
        for label,values in times.items():
            row[label+'_median_ns']=statistics.median(values)
        result['cases'].append(row)
    db.close()
    return result


if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
