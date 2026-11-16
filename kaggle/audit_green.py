"""Does the agent's own green test predict the grader's verdict?

A green that was never red proves nothing: it says some test passes, not that THIS
bug is fixed. Parsing is imported from audit_verification so the classes cannot drift.

  python -I kaggle/audit_green.py runs/v25/traces runs/v25/results_<name>.csv
"""
import csv, json, os, sys, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_verification import IS_TEST, command_output, classify


def test_sequence(trace):
    out = []
    for s in trace.get('steps', []):
        obs = s.get('observation')
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'run_command' or not obs:
                continue
            if not IS_TEST.search(str((tc.get('arguments') or {}).get('command') or '')):
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {}
            out.append(classify(command_output(c)))
    return out


def main():
    tdir, csvp = sys.argv[1], sys.argv[2]
    meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
    tab = collections.Counter()
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        m = meta.get(task)
        if m is None:
            continue
        real = [c for c in test_sequence(json.load(open(os.path.join(tdir, f),
                                                        encoding='utf-8')))
                if c in ('red', 'green')]
        if not real:
            state = 'no real signal'
        elif real[-1] == 'red':
            state = 'ended RED'
        elif 'red' in real:
            state = 'ended GREEN, saw red first'
        else:
            state = 'ended GREEN, never saw red'
        tab[(state, m['resolved'] == 'True')] += 1

    print(os.path.dirname(os.path.normpath(tdir)))
    print(f'{"agent self-verification state":32s} {"n":>4} {"resolved":>9} {"precision":>10}')
    tot_y = tot_n = 0
    for state in ('ended GREEN, saw red first', 'ended GREEN, never saw red',
                  'ended RED', 'no real signal'):
        y, n = tab[(state, True)], tab[(state, False)]
        tot_y += y; tot_n += n
        if y + n:
            print(f'{state:32s} {y+n:4d} {y:9d} {100*y/(y+n):9.1f}%')
    print(f'{"TOTAL":32s} {tot_y+tot_n:4d} {tot_y:9d}')


main()
