"""Does the FINDINGS 79b specification lever have a mechanism on the tasks that actually fail?

The lever's premise: the gold fix often has to contain an exact literal from the issue text - an
error message, an exception class, a parameter name - and the agent writes something close but
not equal. If that premise is false on the 71 right_place_wrong_patch tasks, the arm is 4.5
quota-hours aimed at nothing, and this script says so before the quota is spent.

Method, per task:
  1. From the GOLD patch, take the added lines (+, not +++) and pull out the literals the fix
     introduces: quoted strings, and exception classes in `raise X`.
  2. Keep only the literals that appear VERBATIM in the problem statement. Those are the ones a
     "copy the issue's literals exactly" instruction could affect. Everything else is a literal
     the issue never supplied, which no prompt can conjure.
  3. From the agent's own trace, collect every string it wrote: `edit_file` new_string and
     `write_file` content.
  4. Ask whether the required literals appear in what the agent wrote.

Then split by the band recorded in the run's CSV. The lever has a target only if wall tasks
demand issue-sourced literals that the agent failed to write.

Usage:
    python -I kaggle/audit_literals.py runs/v31 reference/tasks.jsonl
"""
import collections
import csv
import json
import os
import re
import sys

# Quoted strings of real substance. Short ones ('', 'a', '%s') carry no identity.
STR_LIT = re.compile(r'''(?:'([^'\n]{4,120})'|"([^"\n]{4,120})")''')
RAISE_CLS = re.compile(r'\braise\s+([A-Z][A-Za-z0-9_]{2,40})')
# Literals that are ubiquitous in Python source and say nothing about this fix.
BORING = {
    'utf-8', 'utf8', 'ascii', 'strict', 'replace', 'ignore', 'self', 'args', 'kwargs',
    'None', 'True', 'False', 'name', 'value', 'default', 'type', 'data', 'text', 'content',
    'application/json', 'GET', 'POST', 'http://', 'https://', 'test', 'main', '__main__',
}


def added_lines(patch):
    out = []
    for line in (patch or '').splitlines():
        if line.startswith('+') and not line.startswith('+++'):
            out.append(line[1:])
    return out


def gold_literals(patch):
    lits = set()
    for line in added_lines(patch):
        for m in STR_LIT.finditer(line):
            s = (m.group(1) or m.group(2) or '').strip()
            if s and s not in BORING and not s.startswith(('#', '--')):
                lits.add(s)
        for m in RAISE_CLS.finditer(line):
            lits.add(m.group(1))
    return lits


def agent_written(trace):
    """Every piece of text the agent wrote into the repo."""
    chunks = []
    for step in trace.get('steps') or []:
        for tc in (step.get('tool_calls') or []):
            fn = tc.get('function_name')
            a = tc.get('arguments') or {}
            if fn == 'edit_file':
                for k in ('new_string', 'new_str', 'replacement'):
                    if isinstance(a.get(k), str):
                        chunks.append(a[k])
            elif fn == 'write_file':
                if isinstance(a.get('content'), str):
                    chunks.append(a['content'])
    return '\n'.join(chunks)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    run, tasks_path = argv
    csvs = [f for f in os.listdir(run) if f.startswith('results_') and f.endswith('.csv')]
    if not csvs:
        print('no results CSV in %s' % run)
        return 2
    with open(os.path.join(run, csvs[0]), encoding='utf-8', errors='replace') as fh:
        band = {r['id']: r['band'] for r in csv.DictReader(fh)}

    tasks = {}
    with open(tasks_path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                tasks[r['instance_id']] = r

    BANDS = ('resolved', 'right_place_wrong_patch', 'wrong_place', 'no_patch')
    agg = collections.defaultdict(lambda: collections.Counter())
    examples = collections.defaultdict(list)

    for tid, b in band.items():
        task = tasks.get(tid)
        if not task:
            continue
        tpath = os.path.join(run, 'traces', 'trace_%s.json' % tid)
        if not os.path.exists(tpath):
            continue
        with open(tpath, encoding='utf-8', errors='replace') as fh:
            trace = json.load(fh)

        stmt = task.get('problem_statement') or ''
        gold = gold_literals(task.get('patch'))
        required = {s for s in gold if s in stmt}          # issue supplied it, gold needs it
        wrote = agent_written(trace)

        a = agg[b]
        a['tasks'] += 1
        a['gold_has_literals'] += 1 if gold else 0
        if required:
            a['has_required'] += 1
            got = {s for s in required if s in wrote}
            if got == required:
                a['wrote_all'] += 1
            elif got:
                a['wrote_some'] += 1
            else:
                a['wrote_none'] += 1
                if len(examples[b]) < 4:
                    examples[b].append((tid, sorted(required)[:3]))

    print('=== literals the gold fix needs AND the issue supplies ===')
    print('%-26s %6s %8s %9s %8s %8s %8s' % ('band', 'tasks', 'goldlits',
                                             'REQUIRED', 'wrote_all', 'some', 'NONE'))
    for b in BANDS:
        a = agg.get(b)
        if not a:
            continue
        print('%-26s %6d %8d %9d %8d %8d %8d' % (b, a['tasks'], a['gold_has_literals'],
                                                 a['has_required'], a['wrote_all'],
                                                 a['wrote_some'], a['wrote_none']))
    print()
    for b in BANDS:
        a = agg.get(b)
        if not a or not a['has_required']:
            continue
        n = a['has_required']
        print('%-26s of %d tasks needing an issue literal: wrote all %.0f%%, missed at least one %.0f%%'
              % (b, n, 100.0 * a['wrote_all'] / n, 100.0 * (n - a['wrote_all']) / n))
    print()
    print('=== wall tasks that needed an issue literal and wrote NONE of them ===')
    for tid, lits in examples.get('right_place_wrong_patch', []):
        print('  %-18s %s' % (tid, lits))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
