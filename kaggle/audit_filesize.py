"""Does the gold file fit the agent's context budget, and does that decide whether retrieval pays?

    python -I kaggle/audit_filesize.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv

Motivation. A concurrent public entrant reported that AST-based retrieval made no difference to
their fix rate while the relevant module fitted the context budget, but took their resolve rate
from 2% to 22% on a repository containing a 5,644-line module. Our own retrieval arm was null
(FINDINGS 29). If our gold files mostly fit the budget, that null is what their threshold
predicts rather than a contradiction of it, and it says where retrieval would pay instead.

Every `read_file` observation carries `total_lines` for the file read, so the true length of
each gold file the agent opened is recorded in the traces - no repository checkout needed and
no estimate. Tasks whose gold file was never read cannot be sized and are reported separately
rather than guessed at.
"""
import ast
import collections
import csv
import json
import os
import sys
from math import comb


def plist(raw):
    raw = (raw or '').strip()
    try:
        return [str(x) for x in ast.literal_eval(raw)] if raw else []
    except Exception:
        return []


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def gold_sizes(trace_dir, meta):
    """task -> (max total_lines seen across its gold files, n gold files sized)."""
    out = {}
    for f in sorted(os.listdir(trace_dir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        gold = set(plist(meta.get(task, {}).get('gold_files')))
        if not gold:
            continue
        t = json.load(open(os.path.join(trace_dir, f), encoding='utf-8'))
        seen = {}
        for s in t.get('steps', []):
            obs = s.get('observation')
            if not obs:
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                continue
            if not isinstance(c, dict):
                continue
            fp, tl = c.get('filepath'), c.get('total_lines')
            if fp in gold and isinstance(tl, int):
                seen[fp] = tl
        if seen:
            out[task] = (max(seen.values()), len(seen))
    return out


def mcnemar(pairs):
    """pairs: list of (a, b) booleans. Returns (a_only, b_only, exact two-sided p)."""
    n01 = sum(1 for a, b in pairs if not a and b)
    n10 = sum(1 for a, b in pairs if a and not b)
    n = n01 + n10
    if n == 0:
        return n10, n01, 1.0
    p = sum(comb(n, k) for k in range(0, min(n01, n10) + 1)) / 2 ** n * 2
    return n10, n01, min(1.0, p)


def band(n):
    if n < 300:
        return '< 300 lines'
    if n < 600:
        return '300-599'
    if n < 1200:
        return '600-1199'
    return '1200+'


ORDER = ['< 300 lines', '300-599', '600-1199', '1200+']


def main():
    trace_dir, csv_path = sys.argv[1], sys.argv[2]
    rows = list(csv.DictReader(open(csv_path, encoding='utf-8')))
    meta = {r['id']: r for r in rows}
    sizes = gold_sizes(trace_dir, meta)

    print(f'tasks: {len(rows)}   gold file sized from a read_file observation: {len(sizes)}')
    print(f'not sized (the agent never read a gold file): {len(rows) - len(sizes)}\n')

    per = collections.defaultdict(lambda: [0, 0, 0])   # tasks, resolved, gold-contact
    for task, (n, _) in sizes.items():
        b = per[band(n)]
        b[0] += 1
        b[1] += truthy(meta[task]['resolved'])
        b[2] += truthy(meta[task]['touched_gold_file'])
    print('resolve rate by the size of the gold file the agent opened:')
    print(f'{"band":14s} {"tasks":>6s} {"resolved":>9s} {"rate":>7s} {"gold-contact":>13s}')
    for b in ORDER:
        t, r, g = per[b]
        if t:
            print(f'{b:14s} {t:6d} {r:9d} {100.0*r/t:6.1f}% {100.0*g/t:12.1f}%')

    vals = sorted(n for n, _ in sizes.values())
    if vals:
        # statistics.median, not vals[n//2]: for an even sample the latter is the upper of the
        # two middle values, which reported 966 where the median is 925.
        import statistics as _st
        mid = _st.median(vals)
        print(f'\nmedian gold-file length: {mid} lines')
        print(f'share under 600 lines: {100.0*sum(1 for v in vals if v < 600)/len(vals):.1f}%')
        print(f'share over 1200 lines: {100.0*sum(1 for v in vals if v >= 1200)/len(vals):.1f}%')
        print(f'longest: {vals[-1]} lines')

    # The question the threshold hypothesis actually asks: given that the agent reached the
    # right file, does file size change whether it then fixes it? Repair, not retrieval.
    print('\namong tasks that DID touch a gold file, by gold-file size:')
    per2 = collections.defaultdict(lambda: [0, 0])
    for task, (n, _) in sizes.items():
        if not truthy(meta[task]['touched_gold_file']):
            continue
        b = per2[band(n)]
        b[0] += 1
        b[1] += truthy(meta[task]['resolved'])
    for b in ORDER:
        t, r = per2[b]
        if t:
            print(f'  {b:14s} {t:3d} tasks, {r} resolved ({100.0*r/t:.1f}%)')

    small = [t for t, (n, _) in sizes.items() if n < 600]
    large = [t for t, (n, _) in sizes.items() if n >= 600]
    for label, group in (('gold file < 600 lines', small), ('gold file >= 600 lines', large)):
        if not group:
            continue
        r = sum(1 for t in group if truthy(meta[t]['resolved']))
        g = sum(1 for t in group if truthy(meta[t]['touched_gold_file']))
        print(f'\n{label}: {len(group)} tasks, resolved {r} ({100.0*r/len(group):.1f}%), '
              f'gold-contact {g} ({100.0*g/len(group):.1f}%)')


if __name__ == '__main__':
    main()
