"""Describe a repeat of the same profile. Never infer pass from a faster failure."""
import csv
from pathlib import Path
import sys
from report import verify, read, stats


def compare(before, after, stream):
    first, second = verify(before), verify(after)
    a, b = [read(p/'manifest.json') for p in (before, after)]
    for key in ('processor','quota','packages','compiler','timed_cpus','ale_cpus',
                'binaries','service_fixture','payload','request_template','runner'):
        if a[key]!=b[key]:
            print(f'Context changed: {key}',file=sys.stderr)
    w = csv.writer(stream,lineterminator='\n')
    w.writerow(['scenario','mode','old_pass','new_pass','old_fail','new_fail',
                'old_median_ms','new_median_ms','change_percent'])
    for key in sorted(first):
        old, new = stats(first[key]), stats(second[key])
        delta = round(100*(new[2]/old[2]-1),2) if old[2] and new[2] and not (old[1] or new[1]) else ''
        w.writerow([*key,old[0],new[0],old[1],new[1],old[2],new[2],delta])
    for x,y in zip(read(before/'ale.json'),read(after/'ale.json')):
        print(f"ALE {x['snr_db']} dB: found {y['found']-x['found']:+d}, false {y['false_words']-x['false_words']:+d}",file=sys.stderr)


if __name__=='__main__':
    compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.stdout)
