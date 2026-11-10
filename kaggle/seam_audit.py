"""Detect seam failures in any swegemma agent trace directory.

    python -I kaggle/seam_audit.py runs/v7/results/e4b_no_skill_n32/traces
    python -I kaggle/seam_audit.py --all          # every trace directory in runs/

A seam failure is a defect in the boundary between a component and the harness that runs it.
It is invisible to a test of the component alone, and it produces a complete, plausible,
*wrong* results table: zero harness errors, believable per-task variation, and a number that
means nothing. We hit six of them building one agent, and three would have entered a paper as
findings about model capability.

This encodes each one as a signature over the trace record, so the class can be detected rather
than rediscovered. Every signature reads the fields the harness actually populates, which is
itself one of the defects: a command that exits non-zero has its output in `error_message` with
no `stdout` key at all, so a reader that looks only at `stdout` is blind to exactly the runs
that failed.

Signatures, each with the finding it generalises from:

  S1  skill resolved its root outside the repository       (searched the wrong tree entirely)
  S2  literal escape sequences arrived in tool arguments   (backslash-n as two characters)
  S3  skill invocation or metadata rejected by the harness (wrong name, missing argument)
  S4  harness-generated files indexed as repository code   (its own wrapper outranked real code)
  S5  a documentation example was sent as a real argument  (the model copied our worked example)
  S6  a verification step that verified nothing was read as a pass  (pytest collected 0 tests)
  S7  tool calls emitted as prose rather than as tool calls (mangled special-token delimiters)

Exit code is 0 when the audit completes, whatever it finds; a non-empty report is the point.
Standard library only, no network, no GPU.
"""
import collections
import json
import os
import re
import sys

# The example query shipped in our own SKILL.md. A deployed agent copying a worked example is
# S5; the string is configurable because every project's example differs.
DOC_EXAMPLES = {
    'session.merge_environment_settings verify',
    'identifiers and error text from the issue',
    'names and error text from this issue',
}

TESTCMD = re.compile(r'\b(pytest|unittest)\b', re.I)
VACUOUS = re.compile(r'no tests ran|collected 0 items|timed out', re.I)
HARNESS_ARTEFACT = re.compile(r'\.adk_exec|/\.[A-Za-z0-9_]+\.py\b')
PROSE_TOOLCALL = re.compile(r'<\|?tool_call\|?>|<\|tool_call>|<tool_call\|>')
SKILL_REJECT = re.compile(r'INVALID_ARGUMENT|SKILL_NOT_FOUND|is required|not found in skill|'
                          r'ValidationError|Skill .* not found', re.I)
SELF_INDEXED = re.compile(r'(^|[\s/])(skills|scripts)/\S*\.py\s+\(score', re.M)
ROOT_LINE = re.compile(r'# searching (\S+)')


def observations(trace_dir):
    """Yield (task, tool, arguments, content) for every tool call, reading the fields the
    harness actually fills: stdout/stderr on a zero exit, error_message on a non-zero one."""
    for fn in sorted(os.listdir(trace_dir)):
        if not fn.endswith('.json'):
            continue
        task = fn[6:-5] if fn.startswith('trace_') else fn[:-5]
        try:
            t = json.load(open(os.path.join(trace_dir, fn), encoding='utf-8'))
        except Exception:
            continue
        for step in t.get('steps', []):
            msg = step.get('message')
            obs = step.get('observation')
            calls = step.get('tool_calls') or []
            content = {}
            if obs:
                c = obs.get('content')
                try:
                    content = json.loads(c) if isinstance(c, str) else (c or {})
                except Exception:
                    content = {'raw': str(c)}
                if not isinstance(content, dict):
                    content = {'raw': str(content)}
            if not calls:
                # a step with no tool call still carries model text, which S7 needs
                yield task, None, {}, {'_text': str(msg or '')}
                continue
            for tc in calls:
                yield task, tc.get('function_name'), (tc.get('arguments') or {}), content


def text_of(content):
    """Everything the harness might have put the output in, in one string."""
    if not isinstance(content, dict):
        return str(content)
    # Four field names for one thing. A zero exit fills `stdout`; a non-zero one fills
    # `error_message` with no `stdout` key; and a tool-level rejection fills `error` plus
    # `error_code` with neither. Reading any subset silently drops whole classes of outcome -
    # this reader missed `error` entirely at first, which made S3 a signature that could never
    # fire, and the pre-registered prediction is the only reason that was noticed.
    parts = [content.get('stdout'), content.get('stderr'), content.get('error_message'),
             content.get('error'), content.get('error_code'),
             content.get('raw'), content.get('_text')]
    return '\n'.join(str(p) for p in parts if p)


def audit(trace_dir):
    hits = collections.Counter()
    detail = collections.defaultdict(set)
    tasks = set()
    roots = collections.Counter()

    for task, tool, args, content in observations(trace_dir):
        tasks.add(task)
        out = text_of(content)
        argblob = json.dumps(args)

        # S7 - tool calls emitted as prose. Only counts when it appears in MODEL text, not in
        # a tool result, and only when the step produced no actual tool call.
        if tool is None and PROSE_TOOLCALL.search(out):
            hits['S7'] += 1
            detail['S7'].add(task)

        if tool == 'run_skill_script':
            m = ROOT_LINE.search(out)
            if m:
                roots[m.group(1)] += 1
            # S1 - resolved its root outside the repository
            if m and (m.group(1) in ('.', './') or '/skills/' in m.group(1)):
                hits['S1'] += 1
                detail['S1'].add(task)
            if SELF_INDEXED.search(out):
                hits['S1'] += 1
                detail['S1'].add(task)
            # S5 - a documentation example sent as a real argument
            pa = args.get('positional_args') or []
            if isinstance(pa, str):
                pa = [pa]
            q = ' '.join(str(x) for x in pa).strip().strip('<>[]"\'').lower()
            q = re.sub(r'\s+', ' ', q)
            if q in DOC_EXAMPLES:
                hits['S5'] += 1
                detail['S5'].add(task)
            # S4 - harness-generated files ranked as repository code
            if HARNESS_ARTEFACT.search(out):
                hits['S4'] += 1
                detail['S4'].add(task)

        # S3 - the harness rejected the invocation or the skill's metadata
        if tool in ('run_skill_script', 'load_skill_resource') and SKILL_REJECT.search(out):
            hits['S3'] += 1
            detail['S3'].add(task)

        # S2 - literal escape sequences in arguments. Two characters, backslash then n, inside
        # a JSON string is '\\n' in the serialised form.
        if tool in ('edit_file', 'write_file', 'run_skill_script') and '\\\\n' in argblob:
            hits['S2'] += 1
            detail['S2'].add(task)

        # S6 - a verification step that verified nothing
        if tool == 'run_command' and TESTCMD.search(argblob) and VACUOUS.search(out):
            hits['S6'] += 1
            detail['S6'].add(task)

    return hits, detail, tasks, roots


NAMES = {
    'S1': 'skill searched outside the repository',
    'S2': 'literal escape sequences in arguments',
    'S3': 'skill invocation or metadata rejected',
    'S4': 'harness files indexed as repository code',
    'S5': 'a documentation example sent as an argument',
    'S6': 'verification that verified nothing, read as a pass',
    'S7': 'tool calls emitted as prose',
}
ORDER = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7']


def report(label, trace_dir):
    hits, detail, tasks, roots = audit(trace_dir)
    fired = [s for s in ORDER if hits[s]]
    print(f'\n=== {label}   ({len(tasks)} tasks)')
    if not fired:
        print('  no signature fired')
    for s in fired:
        print(f'  {s}  {NAMES[s]:50s} {hits[s]:4d} calls, {len(detail[s]):3d} tasks')
    if roots:
        top = ', '.join(f'{r} x{n}' for r, n in roots.most_common(3))
        print(f'  roots the skill reported searching: {top}')
    return fired


def main():
    if '--all' in sys.argv:
        found = {}
        for d in sorted(os.listdir('runs')):
            for cand in (os.path.join('runs', d, 'traces'),):
                if os.path.isdir(cand):
                    found[d] = cand
            import glob
            for cand in sorted(glob.glob(os.path.join('runs', d, 'results', '*', 'traces'))):
                found.setdefault(d, cand)
        summary = {}
        for label, path in found.items():
            summary[label] = report(label, path)
        print('\n--- which signatures fired in which run ---')
        print(f'{"run":6s} ' + ' '.join(ORDER))
        for label in sorted(summary):
            row = ' '.join((' ' + s[1] if s in summary[label] else '  .') for s in ORDER)
            print(f'{label:6s} {row}')
        total = collections.Counter()
        for fired in summary.values():
            total.update(fired)
        print('\nruns in which each signature fired, of', len(summary))
        for s in ORDER:
            print(f'  {s}  {NAMES[s]:50s} {total[s]}')
    else:
        report(sys.argv[1], sys.argv[1])


if __name__ == '__main__':
    main()
