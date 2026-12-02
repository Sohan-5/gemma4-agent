"""Manipulation check for the fixed-pipeline arm (FINDINGS 75, pre-registered again in 83).

Written BEFORE the n=129 arm landed and validated against v32, whose answer is already known
from FINDINGS 75: three stages on all 8 tasks, the finder calling `edit_file` zero times, the
checker calling `submit_patch` 8 of 8. That positive control is the point. A detector that
always reported "all three stages present" would look perfect on a healthy run and would never
catch the case this script exists to catch, which is stage separation quietly breaking at scale.

It reads no outcome column, so the verdict cannot be swayed by the resolve count. Per the order
used throughout this project, this is read BEFORE resolves: if the three stages did not engage,
the arm is not the pipeline and its outcome means nothing either way.

Why stage separation matters more than a prompt rule. Every earlier behavioural lever failed at
the compliance wall (FINDINGS 55): a rule in E4B's system prompt does not reliably become
behaviour. The pipeline is the first intervention that gets compliance by construction - the
finder has no edit tool, so it cannot edit even if it wants to. This script verifies that the
construction held.

Usage:
    python -I kaggle/audit_pipeline.py runs/v32            # positive control, expect 8/8
    python -I kaggle/audit_pipeline.py <pipeline-run-dir>  # the real check
"""
import collections
import json
import io
import os
import sys

STAGES = ('finder', 'fixer', 'checker')
# The finder is read-only BY CONSTRUCTION: these tools are not in its toolset at all.
FORBIDDEN_FOR_FINDER = ('edit_file', 'write_file')
CHECKER_MUST_CALL = 'submit_patch'


def stage_of(step):
    return ((step.get('extra') or {}).get('author')
            or ((step.get('observation') or {}).get('extra') or {}).get('author')
            or '')


def scan(trace):
    """Per-stage step and tool-call counts, plus the tool names each stage used."""
    steps = collections.Counter()
    calls = collections.Counter()
    tools = collections.defaultdict(collections.Counter)
    for step in trace.get('steps') or []:
        st = stage_of(step)
        if not st:
            continue
        steps[st] += 1
        for tc in (step.get('tool_calls') or []):
            fn = tc.get('function_name') or '?'
            calls[st] += 1
            tools[st][fn] += 1
    return steps, calls, tools


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    rc = 0
    for run in argv:
        tdir = os.path.join(run, 'traces')
        if not os.path.isdir(tdir):
            print('%s: no traces/ directory' % run)
            rc = 2
            continue

        names = sorted(f for f in os.listdir(tdir) if f.endswith('.json'))
        tot_steps = collections.Counter()
        tot_calls = collections.Counter()
        tot_tools = collections.defaultdict(collections.Counter)
        all3 = 0
        finder_edits = []          # tasks where the finder edited: must be empty
        checker_submits = 0
        missing = collections.Counter()
        per_task = []

        for name in names:
            with io.open(os.path.join(tdir, name), encoding='utf-8', errors='replace') as fh:
                trace = json.load(fh)
            task = name[6:-5] if name.startswith('trace_') else name[:-5]
            steps, calls, tools = scan(trace)
            for st in STAGES:
                tot_steps[st] += steps[st]
                tot_calls[st] += calls[st]
                tot_tools[st].update(tools[st])
                if not steps[st]:
                    missing[st] += 1
            if all(steps[st] for st in STAGES):
                all3 += 1
            bad = sum(tools['finder'][t] for t in FORBIDDEN_FOR_FINDER)
            if bad:
                finder_edits.append((task, bad))
            if tools['checker'][CHECKER_MUST_CALL]:
                checker_submits += 1
            per_task.append((task, steps, calls))

        n = len(names)
        if not n:
            print('%s: no traces' % run)
            rc = 2
            continue

        print('=== %s ===' % run)
        print('  traces                              : %d' % n)
        print('  %-14s %10s %10s' % ('stage', 'steps', 'tool calls'))
        for st in STAGES:
            print('  %-14s %10d %10d' % (st, tot_steps[st], tot_calls[st]))
        print()
        print('  all three stages present            : %d of %d  (%.0f%%)'
              % (all3, n, 100.0 * all3 / n))
        for st in STAGES:
            if missing[st]:
                print('    tasks missing %-8s          : %d' % (st, missing[st]))
        print('  finder calls to %-20s: %d  (must be 0)'
              % ('/'.join(FORBIDDEN_FOR_FINDER), sum(c for _, c in finder_edits)))
        if finder_edits:
            print('    offending tasks: %s' % finder_edits[:8])
        print('  checker called %-21s: %d of %d  (%.0f%%)'
              % (CHECKER_MUST_CALL, checker_submits, n, 100.0 * checker_submits / n))
        print()
        for st in STAGES:
            top = ', '.join('%s=%d' % kv for kv in tot_tools[st].most_common(6)) or '(none)'
            print('  %-8s tools: %s' % (st, top))

        print()
        print('  === VERDICT (read before any resolve count) ===')
        ok = True
        if all3 < n:
            print('    STAGE SEPARATION INCOMPLETE: %d of %d tasks lack a stage. The arm is not'
                  % (n - all3, n))
            print('    cleanly the pipeline on those tasks; exclude them or treat the arm as void.')
            ok = False
        if finder_edits:
            print('    FINDER EDITED. Separation is by construction, so this means the compiled')
            print('    agent is not the one we designed. The arm does not test the pipeline.')
            ok = False
        if checker_submits < n:
            print('    checker did not submit on %d of %d tasks (patch is still taken from'
                  % (n - checker_submits, n))
            print('    git diff, so this weakens but does not void the arm).')
        if ok:
            print('    PASS: three stages engaged on every task and the finder never edited.')
            print('    The intervention is PRESENT. This says nothing about whether it helped.')
        else:
            rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
