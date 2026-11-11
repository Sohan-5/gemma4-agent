"""Reproduce every call-level table in the paper from `calls.csv`, with no traces needed.

    python -I kaggle/audit_from_calls.py runs/v21/calls.csv runs/v21/results_e4b_full_n129_r1.csv

Why this exists. The raw agent traces embed ~629 KB of verbatim task text from the
competition's own `tasks.jsonl`, which the data rules do not permit redistributing, so they
cannot ship as a public dataset. `kaggle/export_calls.py` reduces them to one row per tool
call carrying only the fields the audits consume - status, error class, edit size, match
strategy, and the localiser's returned file ranking - with no problem statement, no file
contents and no model prose. This script is the published reproduction path.

Covers section 4.2's edit table and section 4.4's query-source split. It prints the paper's
expected value beside each computed one and exits non-zero on any disagreement, so a reader
sees immediately whether the artifact still supports the text.
"""
import ast
import collections
import csv
import math
import sys


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def gold_of(raw):
    raw = (raw or '').strip()
    try:
        return set(str(x) for x in ast.literal_eval(raw)) if raw else set()
    except Exception:
        return set()


def band(n):
    try:
        n = int(n or 1) or 1
    except ValueError:
        n = 1
    return '1 line' if n <= 1 else '2-3 lines' if n <= 3 else '4-8 lines' if n <= 8 else '9+ lines'


ORDER = ['1 line', '2-3 lines', '4-8 lines', '9+ lines']


def two_prop_z(k1, n1, k2, n2):
    p1, p2 = k1 / n1, k2 / n2
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se if se else 0.0
    pv = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    return z, pv


def main():
    calls = list(csv.DictReader(open(sys.argv[1], encoding='utf-8')))
    meta = {r['id']: r for r in csv.DictReader(open(sys.argv[2], encoding='utf-8'))}
    bad = []

    def check(label, got, want, tol=0.05):
        ok = abs(got - want) <= tol
        print(f"  {label:38s} {got:7.1f}   paper says {want:7.1f}   {'ok' if ok else 'MISMATCH'}")
        if not ok:
            bad.append(label)

    # ---- section 4.2, the repair gate -------------------------------------------------
    ed = [r for r in calls if r['tool'] == 'edit_file']
    st = [r for r in ed if r['status'] in ('ok', 'error')]
    fail = [r for r in st if r['status'] == 'error']
    print(f'edit_file calls {len(ed)}  with a status {len(st)}  failed {len(fail)}\n')
    check('edit failure rate %', 100 * len(fail) / len(st), 48.7)

    reasons = collections.Counter(r['edit_error_class'] for r in fail)
    check('old_string not found, count', reasons['old_string not found'], 121, 0)
    check('old_string not unique, count', reasons['old_string not unique'], 68, 0)

    strat = collections.Counter(r['match_strategy'] for r in st if r['status'] == 'ok')
    check('successes matched exactly', strat['exact'], 177, 0)
    check('successes needing unescape', strat['unescaped'], 19, 0)

    print('\n  failure by old_string size, with the two modes:')
    per = collections.defaultdict(lambda: collections.Counter())
    for r in st:
        b = band(r['old_string_lines'])
        per[b]['n'] += 1
        if r['status'] == 'error':
            per[b]['fail'] += 1
            per[b][r['edit_error_class']] += 1
    expected = {'1 line': 51.2, '2-3 lines': 42.7, '4-8 lines': 43.8, '9+ lines': 60.3}
    for b in ORDER:
        c = per[b]
        if not c['n']:
            continue
        print(f"    {b:10s} n={c['n']:4d}  fail {100*c['fail']/c['n']:5.1f}%  "
              f"not-found {100*c['old_string not found']/c['n']:5.1f}%  "
              f"not-unique {100*c['old_string not unique']/c['n']:5.1f}%   "
              f"(paper {expected[b]}%)")
        if abs(100 * c['fail'] / c['n'] - expected[b]) > 0.05:
            bad.append(f'size band {b}')

    # ---- section 4.4, the query-source split ------------------------------------------
    loc = [r for r in calls if r['tool'] == 'run_skill_script']
    canned = sum(1 for r in loc if truthy(r['locate_query_canned']))
    ranked = sum(1 for r in loc if truthy(r['locate_returned_ranking']))
    print(f'\nlocate invocations {len(loc)}  canned query {canned}  returned a ranking {ranked}\n')
    check('canned queries, count', canned, 77, 0)

    first, groups = {}, {'copied': [0, 0, 0, 0], 'own words': [0, 0, 0, 0]}
    for r in loc:
        if truthy(r['locate_returned_ranking']):
            first.setdefault(r['task'], r)
    for task, r in first.items():
        gold = gold_of(meta.get(task, {}).get('gold_files'))
        if not gold:
            continue
        files = [f for f in (r['locate_top_files'] or '').split('|') if f]
        d = groups['copied' if truthy(r['locate_query_canned']) else 'own words']
        d[0] += 1
        d[1] += bool(files) and files[0] in gold
        d[2] += bool(gold & set(files[:3]))
        d[3] += bool(gold & set(files[:5]))

    print('  in-harness retrieval quality by where the query came from:')
    for k in ('copied', 'own words'):
        d = groups[k]
        print(f"    {k:10s} n={d[0]:3d}  hit@1 {100*d[1]/d[0]:5.1f}%  "
              f"hit@3 {100*d[2]/d[0]:5.1f}%  hit@5 {100*d[3]/d[0]:5.1f}%")
    check('copied-query hit@3 %', 100 * groups['copied'][2] / groups['copied'][0], 21.1)
    check('own-words hit@3 %', 100 * groups['own words'][2] / groups['own words'][0], 63.2)
    z, pv = two_prop_z(groups['own words'][2], groups['own words'][0],
                       groups['copied'][2], groups['copied'][0])
    print(f"    two-proportion z {z:.2f}, p {pv:.4f}   (paper: z=3.60, p=0.0003)")
    check('hit@3 z statistic', z, 3.60, 0.02)

    print()
    if bad:
        sys.exit('DISAGREES with the paper: ' + ', '.join(bad))
    print('every value matches the paper')


if __name__ == '__main__':
    main()
