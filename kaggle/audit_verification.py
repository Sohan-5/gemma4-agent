"""Canonical classifier for what the agent's own testing told it. Single source of truth.

    python -I kaggle/audit_verification.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv

Three sessions produced three different answers to "how many tasks saw a failing test" - 72,
40 and 52 - because each implemented the question differently and none wrote the definition
down. The original 72 came from matching `FAILED|failed|error|Error|Traceback` against the
WHOLE observation JSON, which also matches the harness's own `"status": "error"` envelope; and
pytest exits non-zero when it collects nothing, so the harness wrapped "collected 0 items",
"no tests ran" and at least one 90-second timeout as errors. That is the FINDINGS 25 confusion
again - a harness envelope is not the component's result - and it reached a paper draft.

The definitions this script fixes, so the number stops moving:

* A TEST RUN is a `run_command` whose command mentions pytest or unittest.
* A run is classified from THE COMMAND'S OWN OUTPUT, wherever the harness put it, and never
  from the envelope's `status` / `error_type` fields. This is the crux: on a zero exit the
  harness returns {stdout, stderr, exit_code, status}, but on a NON-ZERO exit it returns
  {status, error_type, error_message, details} with **no stdout key at all** and pytest's
  entire output inside `error_message`. 76 of v21's 144 test runs are shaped that way. Reading
  stdout alone silently drops them (and classified 81 of 144 runs "unknown"); reading the whole
  JSON catches them but matches the envelope's own error strings. Hence: stdout plus stderr when
  present, otherwise error_message.
* Classes:
    vacuous - pytest collected nothing, ran nothing, or the command timed out. The agent
              learned nothing about its patch, though it may believe otherwise.
    red     - pytest reported failures ("N failed", "FAILED ", or an assertion traceback).
    green   - pytest reported passes and no failures.
    unknown - anything else; counted and reported, never silently folded into another class.
* A TASK's verification outcome is its **last non-vacuous run**, because that is the signal the
  agent held when it decided to submit. Tasks whose every run was vacuous are their own class:
  they ran tests and got no signal.

Reported at task level, with the call-level counts underneath, and every class printed so the
totals visibly reconcile to the task count.
"""
import ast, collections, csv, json, os, re, sys

IS_TEST = re.compile(r'\b(pytest|unittest)\b')
VACUOUS = re.compile(r'no tests ran|collected 0 items|timed out|timeout', re.I)
FAILED_N = re.compile(r'(\d+) failed')
PASSED_N = re.compile(r'(\d+) passed')
FAILED_LINE = re.compile(r'^(FAILED|E\s+assert|E\s+\w*Error)', re.M)


def command_output(c):
    """pytest's own text, from whichever field this harness result carries it in."""
    if not isinstance(c, dict):
        return ''
    so = (c.get("stdout") or "") + chr(10) + (c.get("stderr") or "")
    if so.strip():
        return so
    return c.get('error_message') or ''


def classify(stdout):
    if VACUOUS.search(stdout):
        return 'vacuous'
    nf = FAILED_N.search(stdout)
    if (nf and int(nf.group(1)) > 0) or FAILED_LINE.search(stdout):
        return 'red'
    if PASSED_N.search(stdout):
        return 'green'
    return 'unknown'


def main():
    tdir, csvp = sys.argv[1], sys.argv[2]
    meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
    per_task, call_kinds = {}, collections.Counter()

    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
        runs, edits_after, seen_red = [], 0, False
        for s in t.get('steps', []):
            obs = s.get('observation')
            for tc in (s.get('tool_calls') or []):
                fn = tc.get('function_name')
                a = tc.get('arguments') or {}
                if fn in ('edit_file', 'write_file') and seen_red:
                    edits_after += 1
                if fn != 'run_command' or not obs:
                    continue
                if not IS_TEST.search(str(a.get('command') or '')):
                    continue
                c = obs.get('content')
                try:
                    c = json.loads(c) if isinstance(c, str) else (c or {})
                except Exception:
                    c = {}
                kind = classify(command_output(c))
                runs.append(kind)
                call_kinds[kind] += 1
                if kind == 'red':
                    seen_red = True
        if runs:
            per_task[task] = (runs, edits_after)

    def outcome(runs):
        real = [r for r in runs if r != 'vacuous']
        return real[-1] if real else 'all runs vacuous'

    classes = collections.Counter(outcome(r) for r, _ in per_task.values())
    n = len(meta)
    print(f'tasks: {n}   ran a test command: {len(per_task)}   never ran one: {n - len(per_task)}')
    print(f'test runs: {sum(call_kinds.values())}   by class: {dict(call_kinds.most_common())}')
    print()
    print('task verification outcome (last non-vacuous run):')
    for k, v in classes.most_common():
        print(f'  {k:18s} {v:4d}')
    print(f'  {"never ran a test":18s} {n - len(per_task):4d}')
    print(f'  {"TOTAL":18s} {sum(classes.values()) + n - len(per_task):4d}  (reconciles to {n})')

    red = {t for t, (r, _) in per_task.items() if outcome(r) == 'red'}
    retried = {t for t in red if per_task[t][1] > 0}
    print()
    print(f'tasks whose last real test was RED        : {len(red)}')
    print(f'  edited again afterwards                 : {len(retried)}  ({100*len(retried)/max(len(red),1):.1f}%)')
    print(f'  submitted without retrying              : {len(red) - len(retried)}')
    res = sum(1 for t in red if str(meta[t]['resolved']).strip().lower() in ('true', '1', 'yes'))
    print(f'  of the RED tasks, resolved anyway        : {res}')
    rr = sum(1 for t in retried if str(meta[t]['resolved']).strip().lower() in ('true', '1', 'yes'))
    print(f'  of those that retried, resolved          : {rr} of {len(retried)}')
    vac = {t for t, (r, _) in per_task.items() if outcome(r) == 'all runs vacuous'}
    print()
    print(f'tasks that ran tests and got NO signal    : {len(vac)}')
    print('  these cannot be helped by any red-test rule: the test never goes red')


if __name__ == '__main__':
    main()
