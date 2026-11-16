"""What goes wrong in the tasks that reach a gold file and still fail.

Usage: python -I kaggle/audit_repair_gate.py runs/v25 runs/v26
Reads only this project's own exported CSVs (calls.csv + results_*.csv).
"""
import csv, sys, os, glob, collections

def load(run):
    res = {}
    path = glob.glob(os.path.join(run, 'results_*.csv'))[0]
    for r in csv.DictReader(open(path, encoding='utf-8')):
        res[r['id']] = r
    calls = collections.defaultdict(list)
    for r in csv.DictReader(open(os.path.join(run, 'calls.csv'), encoding='utf-8')):
        calls[r['task']].append(r)
    return res, calls

for run in sys.argv[1:]:
    res, calls = load(run)
    print('=' * 72)
    print(run, len(res), 'tasks')
    print(' bands:', collections.Counter(r['band'] for r in res.values()).most_common())

    # The repair gate: reached a gold file, not resolved.
    gate = [t for t, r in res.items()
            if r['touched_gold_file'] == 'True' and r['resolved'] != 'True']
    print(f' gate (touched gold file, not resolved): {len(gate)}')

    # For each, what did its edit calls do?
    agg = collections.Counter()
    edit_tot = edit_fail = 0
    no_write = []
    for t in gate:
        cs = calls[t]
        edits = [c for c in cs if c['tool'] == 'edit_file']
        ok = [c for c in edits if c['status'] == 'ok']
        bad = [c for c in edits if c['status'] == 'error']
        edit_tot += len(edits); edit_fail += len(bad)
        if not edits:
            agg['no edit_file call at all'] += 1
        elif not ok:
            agg['every edit_file call failed'] += 1
            no_write.append(t)
        elif bad:
            agg['some edits landed, some failed'] += 1
        else:
            agg['every edit_file call succeeded'] += 1
    print(' what happened to their edits:')
    for k, v in agg.most_common():
        print(f'   {v:4d}  {k}')
    if edit_tot:
        print(f'   edit calls in gate tasks: {edit_tot}, failed {edit_fail}'
              f' ({100*edit_fail/edit_tot:.1f}%)')

    # Failure classes for the failing edits, gate tasks only
    cls = collections.Counter(c['edit_error_class'] or '(blank)'
                              for t in gate for c in calls[t]
                              if c['tool'] == 'edit_file' and c['status'] == 'error')
    print(' edit failure classes in gate tasks:')
    for k, v in cls.most_common():
        print(f'   {v:4d}  {k}')
