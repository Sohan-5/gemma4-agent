"""Split the 'vacuous' test runs: collected nothing vs actually timed out.

The 90-second timeout_seconds in eval_config may be killing legitimate pytest runs. Public
31B notebooks use 240. This counts how much of our own lost signal is the timeout.
"""
import csv, json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_verification import IS_TEST, command_output

TIMEOUT = re.compile(r'timed out|timeout', re.I)
EMPTY = re.compile(r'no tests ran|collected 0 items', re.I)

for run in sys.argv[1:]:
    tdir = os.path.join(run, 'traces')
    kinds = collections.Counter()
    tasks_hit = set()
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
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
                out = command_output(c)
                if TIMEOUT.search(out):
                    kinds['TIMED OUT (the 90s cap)'] += 1
                    tasks_hit.add(task)
                elif EMPTY.search(out):
                    kinds['collected nothing'] += 1
    print(f'{run}: vacuous test runs by cause')
    for k, v in kinds.most_common():
        print(f'   {v:4d}  {k}')
    print(f'   tasks losing a test run to the timeout: {len(tasks_hit)}')
