"""Why does right-place-wrong-patch fail? Split that band by what the agent's own testing did.

    python -I kaggle/audit_rpwp_testing.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv

The repair gate is the paper's largest failure band, and the red-test audit
(`audit_testfeedback.py`) explains only part of it: an agent that watches its fix fail and
submits anyway. This script asks what the rest did, by classifying every task in the band on
the outcome of the tests it chose to run:

  saw red, submitted      the verification signal existed and was discarded
  saw red, retried        it did respond, and still failed
  all green, still failed the chosen test passed while the hidden tests did not - a test
                          SELECTION failure, which no change to how feedback is handled fixes
  never tested            no signal was collected at all

The distinction matters because the two large groups need different interventions, and a
prompt change that routes a red test back to the edit step does nothing for a green one.
"""
import collections
import csv
import json
import os
import re
import sys

FAILED = re.compile(r"\b(\d+ failed|\d+ error|FAILED|ERROR)\b")
PASSED = re.compile(r"\b\d+ passed\b")
TESTCMD = re.compile(r"\b(pytest|unittest)\b")
# A command that collected nothing, ran nothing, or timed out produced NO verification signal,
# however the harness labelled it. pytest exits non-zero on "collected 0 items", so the harness
# wraps it as an error and a broad search for the word "error" scores these as failing tests -
# crediting the agent with having watched its fix fail when it had not run anything.
VACUOUS = re.compile(r"no tests ran|collected 0 items|timed out", re.I)


def test_runs(trace_path):
    """Yield the stdout/stderr blob of every pytest/unittest invocation in a trace."""
    t = json.load(open(trace_path, encoding='utf-8'))
    for s in t.get('steps', []):
        obs = s.get('observation')
        if not obs:
            continue
        cmds = [str((tc.get('arguments') or {}).get('command', ''))
                for tc in (s.get('tool_calls') or [])
                if tc.get('function_name') == 'run_command']
        if not any(TESTCMD.search(c) for c in cmds):
            continue
        c = obs.get('content')
        try:
            c = json.loads(c) if isinstance(c, str) else (c or {})
        except Exception:
            c = {}
        if isinstance(c, dict):
            yield (str(c.get('stdout') or '') + '\n' + str(c.get('stderr') or '')
                   + '\n' + str(c.get('error_message') or ''))


def edits_after(trace_path, after_index):
    """Did the agent call edit_file or write_file after the given step index?"""
    t = json.load(open(trace_path, encoding='utf-8'))
    for i, s in enumerate(t.get('steps', [])):
        if i <= after_index:
            continue
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') in ('edit_file', 'write_file', 'run_skill_script'):
                return True
    return False


def first_red_step(trace_path):
    t = json.load(open(trace_path, encoding='utf-8'))
    for i, s in enumerate(t.get('steps', [])):
        obs = s.get('observation')
        if not obs:
            continue
        cmds = [str((tc.get('arguments') or {}).get('command', ''))
                for tc in (s.get('tool_calls') or [])
                if tc.get('function_name') == 'run_command']
        if not any(TESTCMD.search(c) for c in cmds):
            continue
        c = obs.get('content')
        try:
            c = json.loads(c) if isinstance(c, str) else (c or {})
        except Exception:
            c = {}
        blob = json.dumps(c)
        if VACUOUS.search(blob):
            continue
        # A mixed result - "1 failed, 3 passed" - is still a RED test.
        if FAILED.search(blob):
            return i
    return None


def main():
    tdir, csvp = sys.argv[1], sys.argv[2]
    rows = list(csv.DictReader(open(csvp, encoding='utf-8')))
    band = {r['id']: (r.get('band') or '') for r in rows}

    groups = collections.Counter()
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        if band.get(task) != 'right_place_wrong_patch':
            continue
        path = os.path.join(tdir, f)
        blobs = list(test_runs(path))
        if not blobs:
            groups['never ran a test'] += 1
            continue
        if all(VACUOUS.search(b) for b in blobs):
            groups['test collected nothing'] += 1
            continue
        red = first_red_step(path)
        if red is None:
            groups['all green, still failed'] += 1
        elif edits_after(path, red):
            groups['saw red, retried'] += 1
        else:
            groups['saw red, submitted'] += 1

    n = sum(groups.values())
    print(f'right_place_wrong_patch tasks: {n}\n')
    order = ['saw red, submitted', 'all green, still failed', 'test collected nothing',
             'never ran a test', 'saw red, retried']
    for k in order:
        v = groups.get(k, 0)
        if v:
            print(f'  {k:26s} {v:3d}  ({100.0*v/n:4.1f}%)')
    extra = {k: v for k, v in groups.items() if k not in order}
    if extra:
        print('  other:', dict(extra))
    print('\nThe first group needs the agent to act on a red test; the second needs it to pick a')
    print('better test. A change to how feedback is handled addresses only the first.')


if __name__ == '__main__':
    main()
