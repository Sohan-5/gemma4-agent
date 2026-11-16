"""Step 4 asks the agent to reproduce INLINE (`python3 -c '...'`) and SEE IT FAIL
before editing. Does it? And does a seen-it-fail reproduction predict resolution?

An earlier version of this script looked for a written /tmp/reproduce_issue.py, which the
prompt stopped asking for; it found 0 and would have been read as "the agent ignores step 4".
The detector has to match the prompt that actually ran, so this one reads system_as_run.md's
shape: a run_command carrying `python -c` / `python3 -c`.
"""
import csv, json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_verification import IS_TEST, command_output, classify

INLINE = re.compile(r'python3?\s+-c')
TRACE = re.compile(r'Traceback \(most recent call last\)|^\s*\w*(Error|Exception):', re.M)


def script_class(out):
    if not out.strip():
        return 'no output'
    return 'red' if TRACE.search(out) else 'green'


def main():
    tdir, csvp = sys.argv[1], sys.argv[2]
    meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
    tab, nruns = collections.Counter(), []
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        if task not in meta:
            continue
        seq = []
        for s in json.load(open(os.path.join(tdir, f), encoding='utf-8')).get('steps', []):
            obs = s.get('observation')
            for tc in (s.get('tool_calls') or []):
                if tc.get('function_name') != 'run_command' or not obs:
                    continue
                cmd = str((tc.get('arguments') or {}).get('command') or '')
                if not INLINE.search(cmd) or IS_TEST.search(cmd):
                    continue
                c = obs.get('content')
                try:
                    c = json.loads(c) if isinstance(c, str) else (c or {})
                except Exception:
                    c = {}
                seq.append(script_class(command_output(c)))
        nruns.append(len(seq))
        if not seq:
            state = 'never reproduced inline'
        elif seq[0] == 'red':
            state = ('saw it FAIL, then saw it pass' if 'green' in seq[1:]
                     else 'saw it FAIL, never saw it pass')
        elif seq[0] == 'green':
            state = 'it PASSED first try (reproduced nothing)'
        else:
            state = 'ran it, got no output'
        tab[(state, meta[task]['resolved'] == 'True')] += 1

    print(os.path.dirname(os.path.normpath(tdir)),
          f'- inline reproduction runs: {sum(nruns)} over {sum(1 for n in nruns if n)} tasks')
    print(f'  {"state":42s} {"n":>4} {"resolved":>9} {"prec":>7}')
    for state in ('saw it FAIL, then saw it pass', 'saw it FAIL, never saw it pass',
                  'it PASSED first try (reproduced nothing)', 'ran it, got no output',
                  'never reproduced inline'):
        y, n = tab[(state, True)], tab[(state, False)]
        if y + n:
            print(f'  {state:42s} {y+n:4d} {y:9d} {100*y/(y+n):6.1f}%')


main()
