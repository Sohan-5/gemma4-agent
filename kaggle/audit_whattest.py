"""For tasks that ended green without ever seeing red: what did they actually run?"""
import csv, json, os, sys, collections, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_verification import IS_TEST, command_output, classify

tdir, csvp = sys.argv[1], sys.argv[2]
meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
shape = collections.Counter()
examples = collections.defaultdict(list)
npassed = []
for f in sorted(os.listdir(tdir)):
    if not f.endswith('.json'):
        continue
    task = f[6:-5] if f.startswith('trace_') else f[:-5]
    if task not in meta:
        continue
    runs = []
    for s in json.load(open(os.path.join(tdir, f), encoding='utf-8')).get('steps', []):
        obs = s.get('observation')
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'run_command' or not obs:
                continue
            cmd = str((tc.get('arguments') or {}).get('command') or '')
            if not IS_TEST.search(cmd):
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {}
            runs.append((cmd, classify(command_output(c)), command_output(c)))
    real = [r for r in runs if r[1] in ('red', 'green')]
    if not real or real[-1][1] != 'green' or any(r[1] == 'red' for r in real):
        continue
    cmd, _, out = real[-1]
    if '::' in cmd:
        k = 'a specific test function (::)'
    elif re.search(r'\btest_\w+\.py\b', cmd):
        k = 'one test FILE'
    elif re.search(r'-k\s', cmd):
        k = 'a -k keyword filter'
    else:
        k = 'a directory or the whole suite'
    shape[k] += 1
    if len(examples[k]) < 2:
        examples[k].append(cmd[:95])
    m = re.search(r'(\d+) passed', out)
    if m:
        npassed.append(int(m.group(1)))

print(os.path.dirname(os.path.normpath(tdir)),
      '- the last green run in "never saw red" tasks:')
for k, v in shape.most_common():
    print(f'  {v:3d}  {k}')
    for e in examples[k]:
        print(f'         e.g. {e}')
if npassed:
    npassed.sort()
    print(f'  tests passing in that run: median {npassed[len(npassed)//2]}, '
          f'max {npassed[-1]}, n={len(npassed)}')
