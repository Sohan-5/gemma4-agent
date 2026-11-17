"""Paired completion tokens on the SAME tasks across runs.

An 8-task probe cannot be read against a 129-task median: the fixed 8-task subset generates
less than the full set regardless of the arm (v27 at base budget: median 3,968 against the
full set's 5,700). Only the same tasks compared across runs isolates the arm.
"""
import json, os, statistics, sys

def per_task(run):
    tdir = os.path.join(run, 'traces')
    out = {}
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        fm = (json.load(open(os.path.join(tdir, f), encoding='utf-8')).get('final_metrics')
              or {})
        if fm.get('total_completion_tokens') is not None:
            out[task] = fm['total_completion_tokens']
    return out

runs = sys.argv[1:]
data = {r: per_task(r) for r in runs}
common = set.intersection(*[set(d) for d in data.values()])
print('tasks common to all runs:', len(common))
print()
print('%-24s %s' % ('task', '  '.join('%12s' % os.path.basename(r) for r in runs)))
for t in sorted(common):
    print('%-24s %s' % (t, '  '.join('%12d' % data[r][t] for r in runs)))
print()
for r in runs:
    v = sorted(data[r][t] for t in common)
    print('%-12s median %7.0f  mean %7.0f  total %8d'
          % (os.path.basename(r), statistics.median(v), statistics.mean(v), sum(v)))

if len(runs) == 2:
    a, b = runs
    up = sum(1 for t in common if data[b][t] > data[a][t])
    dn = sum(1 for t in common if data[b][t] < data[a][t])
    print()
    print('%s vs %s: higher in %d tasks, lower in %d'
          % (os.path.basename(b), os.path.basename(a), up, dn))
