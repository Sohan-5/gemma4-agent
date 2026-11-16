"""After an edit_file fails, what does the agent do next, and does it recover?"""
import csv, sys, os, glob, collections

for run in sys.argv[1:]:
    calls = collections.defaultdict(list)
    for r in csv.DictReader(open(os.path.join(run, 'calls.csv'), encoding='utf-8')):
        calls[r['task']].append(r)
    for v in calls.values():
        v.sort(key=lambda r: int(r['step']))

    tot = fail = 0
    nxt = collections.Counter()
    recov = collections.Counter()
    streak = collections.Counter()
    for t, cs in calls.items():
        run_len = 0
        for i, c in enumerate(cs):
            if c['tool'] != 'edit_file':
                if run_len:
                    streak[run_len] += 1; run_len = 0
                continue
            tot += 1
            if c['status'] != 'error':
                if run_len:
                    streak[run_len] += 1; run_len = 0
                continue
            fail += 1; run_len += 1
            after = cs[i + 1]['tool'] if i + 1 < len(cs) else '(end of run)'
            nxt[after] += 1
            # did the NEXT edit_file succeed?
            later = [x for x in cs[i + 1:] if x['tool'] == 'edit_file']
            recov['next edit ok' if later and later[0]['status'] == 'ok'
                  else 'next edit failed too' if later
                  else 'never edited again'] += 1
        if run_len:
            streak[run_len] += 1

    print('=' * 68)
    print(f'{run}: {tot} edit_file calls, {fail} failed ({100*fail/tot:.1f}%)')
    print('  what the agent did immediately after a failed edit:')
    for k, v in nxt.most_common():
        print(f'    {v:4d} ({100*v/fail:4.1f}%)  {k}')
    print('  did it recover?')
    for k, v in recov.most_common():
        print(f'    {v:4d} ({100*v/fail:4.1f}%)  {k}')
    print('  consecutive-failure streak lengths (count of streaks):',
          dict(sorted(streak.items())))
