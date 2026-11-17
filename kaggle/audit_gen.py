"""Generation volume per task: the manipulation check for the GEN_BUDGET arm.

If raising thinking_budget 1024->4096 and max_output_tokens 4096->8192 does nothing to how
much the model generates, the arm did not take and its outcome is not a measurement
(FINDINGS 23/33). Usage: python -I kaggle/audit_gen.py runs/v25 runs/v26 ...
"""
import json, os, statistics, sys

for run in sys.argv[1:]:
    tdir = os.path.join(run, 'traces')
    comp, prose, steps = [], [], []
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
        fm = t.get('final_metrics') or {}
        if fm.get('total_completion_tokens') is not None:
            comp.append(fm['total_completion_tokens'])
        steps.append(fm.get('total_steps') or len(t.get('steps') or []))
        for s in t.get('steps', []):
            c = s.get('content') or s.get('text') or ''
            if isinstance(c, str) and c.strip():
                prose.append(len(c))
    def line(name, v):
        if not v:
            return f'   {name}: (none)'
        v = sorted(v)
        return (f'   {name}: median {statistics.median(v):>8.0f}  mean {statistics.mean(v):>8.0f}'
                f'  p90 {v[int(.9*len(v))]:>8.0f}  max {max(v):>8.0f}  n={len(v)}')
    print(f'{run}:')
    print(line('completion tokens/task', comp))
    print(line('steps/task           ', steps))
