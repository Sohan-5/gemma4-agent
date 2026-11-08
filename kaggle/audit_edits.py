"""Quantify the repair gate from committed traces.

    python -I kaggle/audit_edits.py runs/v21/traces

Every number the paper quotes about edit-call failure comes from this script over a
committed trace directory, so it is reproducible rather than remembered. It counts
tool-call outcomes, not tasks: 409 calls give power that 129 tasks cannot (FINDINGS 22).

The harness reports each edit as {"status": "ok"|"error", ...}; successes carry the
matching `strategy` it fell back to (exact, whitespace-flexible, regex) and failures
carry `error_message`. Both are tallied, because which strategy rescued an edit says
how close the model's `old_string` was.
"""
import json, os, sys, collections


def tool_calls(tdir):
    """Yield (task, tool_name, arguments, parsed content dict) for every tool call."""
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
        for s in t.get('steps', []):
            obs = s.get('observation')
            if not obs:
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {'raw': str(c)}
            if not isinstance(c, dict):
                c = {'raw': str(c)}
            for tc in (s.get('tool_calls') or []):
                yield task, tc.get('function_name'), (tc.get('arguments') or {}), c


def classify(msg):
    low = (msg or '').lower()
    if 'old_string not found' in low or 'failed to replace' in low:
        return 'old_string not found'
    if 'occurs' in low and 'times' in low:
        return 'old_string not unique'
    if 'traversal' in low:
        return 'path traversal'
    if 'no such file' in low or 'does not exist' in low:
        return 'file does not exist'
    return (msg or 'unlabelled')[:70]


def band(n):
    if n <= 1: return '1 line'
    if n <= 3: return '2-3 lines'
    if n <= 8: return '4-8 lines'
    return '9+ lines'


ORDER = ('1 line', '2-3 lines', '4-8 lines', '9+ lines')


def main():
    tdir = sys.argv[1]
    ok = err = other = 0
    reasons = collections.Counter()
    strategies = collections.Counter()
    by_band = collections.defaultdict(lambda: [0, 0])
    band_reason = collections.defaultdict(collections.Counter)
    read_files = collections.defaultdict(set)
    read_first = collections.Counter()
    tasks_with_edit = set()
    tasks_all_failed = collections.defaultdict(lambda: [0, 0])

    for task, tool, args, c in tool_calls(tdir):
        if tool == 'read_file':
            p = args.get('filepath') or args.get('file_path') or ''
            if p:
                read_files[task].add(p)
            continue
        if tool != 'edit_file':
            continue
        status = str(c.get('status'))
        old = str(args.get('old_string') or '')
        b = band(len(old.splitlines()) or 1)
        # Only count a call in a band's denominator if it HAS a status. The 15 statusless
        # calls all carry a 1-line old_string, so including them inflated that band's
        # denominator to 140 and understated its failure rate as 45.7% when it is 51.2%.
        # That single wrong denominator turned a U-shaped curve into a false threshold.
        if status in ('ok', 'error'):
            by_band[b][0] += 1
        tasks_with_edit.add(task)
        tasks_all_failed[task][0] += 1
        if status == 'ok':
            ok += 1
            strategies[str(c.get('strategy'))] += 1
        elif status == 'error':
            err += 1
            by_band[b][1] += 1
            tasks_all_failed[task][1] += 1
            _r = classify(c.get('error_message'))
            reasons[_r] += 1
            band_reason[b][_r] += 1
            p = args.get('filepath') or args.get('file_path') or ''
            read_first['already read' if p in read_files[task] else 'never read'] += 1
        else:
            other += 1

    n = ok + err + other
    print(f'edit_file calls {n}:  ok {ok}   error {err}   neither {other}')
    print(f'failure rate over calls with a status: {100*err/(ok+err):.1f}%  (n={ok+err})')
    print()
    print('failure reasons:')
    for k, v in reasons.most_common(10):
        print(f'  {v:4d}  ({100*v/err:4.1f}%)  {k}')
    print()
    print('matching strategy that rescued the successes:')
    for k, v in strategies.most_common():
        print(f'  {v:4d}  ({100*v/ok:4.1f}%)  {k}')
    print()
    print('failure rate by old_string size (calls with a status only):')
    for b in ORDER:
        calls, bad = by_band[b]
        if calls:
            nf = band_reason[b]['old_string not found']
            nu = band_reason[b]['old_string not unique']
            print(f'  {b:10s} {calls:4d} calls  {bad:4d} failed  {100*bad/calls:5.1f}%'
                  f'   not-found {100*nf/calls:5.1f}%   not-unique {100*nu/calls:5.1f}%')
    print('  U-shaped: a 1-line old_string is often not unique, a 9+ line one cannot be')
    print('  reproduced exactly, and the minimum is 2-8 lines.')
    print()
    print('failed edits, was that file already read in this task?')
    for k, v in read_first.most_common():
        print(f'  {k:12s} {v}')
    print()
    allf = sum(1 for t, (c_, f_) in tasks_all_failed.items() if c_ and c_ == f_)
    print(f'tasks that attempted an edit: {len(tasks_with_edit)}')
    print(f'  of those, every edit failed in {allf} tasks')


if __name__ == '__main__':
    main()
