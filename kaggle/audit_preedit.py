"""Before its first edit, does the agent run anything that FAILS?

The agent already runs a test file unprompted. The question is whether it ever holds a
failing signal at the moment it starts editing - that is what step 4 is for.
"""
import csv, json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_verification import IS_TEST, command_output, classify

INLINE = re.compile(r'python3?\s+-c')
TRACE = re.compile(r'Traceback \(most recent call last\)|^\s*\w*(Error|Exception):', re.M)

tdir, csvp = sys.argv[1], sys.argv[2]
meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
tab = collections.Counter()
for f in sorted(os.listdir(tdir)):
    if not f.endswith('.json'):
        continue
    task = f[6:-5] if f.startswith('trace_') else f[:-5]
    if task not in meta:
        continue
    before, edited = [], False
    for s in json.load(open(os.path.join(tdir, f), encoding='utf-8')).get('steps', []):
        obs = s.get('observation')
        for tc in (s.get('tool_calls') or []):
            fn = tc.get('function_name')
            if fn in ('edit_file', 'write_file'):
                edited = True
            if edited or fn != 'run_command' or not obs:
                continue
            cmd = str((tc.get('arguments') or {}).get('command') or '')
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {}
            out = command_output(c)
            if IS_TEST.search(cmd):
                before.append(classify(out))
            elif INLINE.search(cmd):
                before.append('red' if TRACE.search(out) else 'green')
    if not before:
        state = 'ran nothing before editing'
    elif 'red' in before:
        state = 'HELD A FAILING SIGNAL before editing'
    elif 'green' in before:
        state = 'ran something, it passed (proves nothing)'
    else:
        state = 'ran something, no usable signal'
    tab[(state, meta[task]['resolved'] == 'True')] += 1

print(os.path.dirname(os.path.normpath(tdir)))
print(f'  {"at the moment of the first edit":42s} {"n":>4} {"resolved":>9} {"prec":>7}')
for state in ('HELD A FAILING SIGNAL before editing', 'ran something, it passed (proves nothing)',
              'ran something, no usable signal', 'ran nothing before editing'):
    y, n = tab[(state, True)], tab[(state, False)]
    if y + n:
        print(f'  {state:42s} {y+n:4d} {y:9d} {100*y/(y+n):6.1f}%')
