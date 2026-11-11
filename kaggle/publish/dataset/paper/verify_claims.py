"""Re-derive every number in the paper from committed artifacts, and say which cannot be.

    python -I paper/verify_claims.py

Why this exists. Five numbers in this paper moved once somebody recomputed them from an
artifact rather than from the script that produced them, and two of those were published first.
So the paper's own standard — never present a number that was not measured — needs a way to be
checked rather than asserted. This script re-derives each claim from the committed CSVs, per-call
tables and traces, prints the paper's figure beside the computed one, and exits non-zero if any
re-derivable claim disagrees.

It also prints, deliberately, the claims that **cannot** be re-derived and why. Those are not
failures of this script; they are the honest edge of the artifact set, and a reader is better
served by a list of them than by silence.

Standard library only.
"""
import ast
import collections
import csv
import glob
import hashlib
import json
import math
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

PASS, FAIL, GAP = [], [], []


def check(claim, computed, paper, tol=0.05, note=''):
    ok = abs(computed - paper) <= tol
    (PASS if ok else FAIL).append(claim)
    flag = 'ok ' if ok else 'MISMATCH'
    print(f'  [{flag}] {claim:52s} computed {computed:>8.1f}   paper {paper:>8.1f}  {note}')


def gap(claim, why):
    GAP.append((claim, why))


def load(p):
    return {r['id']: r for r in csv.DictReader(open(p, encoding='utf-8'))}


def tr(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def plist(raw):
    raw = (raw or '').strip()
    try:
        return [str(x) for x in ast.literal_eval(raw)] if raw else []
    except Exception:
        return []


def wilson(k, n):
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def mcnemar(ids, fa, fb):
    """Exact two-sided McNemar on paired booleans: (b_only, a_only, p)."""
    n01 = sum(1 for i in ids if not fa(i) and fb(i))
    n10 = sum(1 for i in ids if fa(i) and not fb(i))
    nn = n01 + n10
    if nn == 0:
        return n10, n01, 1.0
    return n10, n01, min(1.0, sum(math.comb(nn, t) for t in range(0, min(n01, n10) + 1)) / 2 ** nn * 2)


def sysprompt(run):
    """The system prompt as a run actually saw it. Published as a file, so this needs no traces."""
    return open(f'runs/{run}/system_as_run.md', encoding='utf-8').read().rstrip('\n')


print('THE ANCHOR  (three 129-task runs of one configuration)')
v15 = load('runs/v15/results_e4b_full_n129_r1.csv')
v21 = load('runs/v21/results_e4b_full_n129_r1.csv')
v26 = load(glob.glob('runs/v26/results_e4b_full_n129_r1*.csv')[0])
for nm, r, want in (('run 1 (v15)', v15, 14), ('run 2 (v21)', v21, 10), ('run 3 (v26)', v26, 10)):
    check(f'{nm}: resolved', sum(1 for x in r.values() if tr(x['resolved'])), want, 0)
pool = [x for r in (v15, v21, v26) for x in r.values()]
k, n = sum(1 for x in pool if tr(x['resolved'])), len(pool)
lo, hi = wilson(k, n)
check('pooled resolved', k, 34, 0)
check('pooled tasks', n, 387, 0)
check('pooled resolve rate %', 100 * k / n, 8.8)
check('pooled Wilson lower bound', lo, 6.4, 0.1)
check('pooled Wilson upper bound', hi, 12.0, 0.1)
check('pooled patch production %',
      100 * sum(1 for x in pool if int(x['patch_chars'] or 0) > 0) / n, 90.7)
check('pooled gold-file contact %',
      100 * sum(1 for x in pool if tr(x['touched_gold_file'])) / n, 60.7)

# ---- the exact repeat ---------------------------------------------------------------------
# This is why the arm below is paired against v26 rather than v21, and why the paper withdraws
# a p=0.001. It checks the two runs really were one configuration before reporting anything
# about noise: a repeat that was not a repeat yields a clean, plausible, wrong noise floor,
# which is the defect class this paper is about.
print('\nTHE EXACT REPEAT  (runs/v21 vs runs/v26, same configuration)')
h26 = hashlib.sha256(sysprompt('v26').encode()).hexdigest()[:12]
check('v21 and v26 system prompts byte-identical',
      float(sysprompt('v21') == sysprompt('v26')), 1.0, 0, f'(sha256[:12] {h26})')
check('v25 system prompt differs from the baselines',
      float(sysprompt('v25') != sysprompt('v26')), 1.0, 0)
ids26 = sorted(set(v21) & set(v26))
check('repeat: tasks paired', len(ids26), 129, 0)
check('repeat: resolved, run 2', sum(1 for i in ids26 if tr(v21[i]['resolved'])), 10, 0)
check('repeat: resolved, run 3', sum(1 for i in ids26 if tr(v26[i]['resolved'])), 10, 0)
g, l, pv = mcnemar(ids26, lambda i: tr(v21[i]['resolved']), lambda i: tr(v26[i]['resolved']))
check('repeat: resolved discordant', g + l, 2, 0)
check('repeat: resolved McNemar p', pv, 1.000, 0.001)
check('repeat: gold-file contact, run 2',
      sum(1 for i in ids26 if tr(v21[i]['touched_gold_file'])), 71, 0)
check('repeat: gold-file contact, run 3',
      sum(1 for i in ids26 if tr(v26[i]['touched_gold_file'])), 82, 0)
g, l, pv = mcnemar(ids26, lambda i: tr(v21[i]['touched_gold_file']),
                   lambda i: tr(v26[i]['touched_gold_file']))
check('repeat: gold-file discordant', g + l, 25, 0)
check('repeat: gold-file McNemar p', pv, 0.043, 0.001,
      '<- two identical configurations, significant: section 3.1')

print('\nTHE NOISE FLOOR  (runs/v8 vs runs/v9, same config, same tasks)')
v8 = load(glob.glob('runs/v8/*.csv')[0])
v9 = load(glob.glob('runs/v9/*.csv')[0])
ids = sorted(set(v8) & set(v9))
check('discordant on resolved', sum(1 for i in ids if tr(v8[i]['resolved']) != tr(v9[i]['resolved'])), 3, 0)
check('discordant on gold-file contact',
      sum(1 for i in ids if tr(v8[i]['touched_gold_file']) != tr(v9[i]['touched_gold_file'])), 11, 0)
check('discordant on failure band',
      sum(1 for i in ids if v8[i].get('band') != v9[i].get('band')), 17, 0)

print('\nTHE OFFLINE LOCALISER BENCHMARK  (results_locate_baseline.csv)')
base = list(csv.DictReader(open('results_locate_baseline.csv', encoding='utf-8')))
for col, want in (('file_hit@1', 40.3), ('file_hit@3', 60.5), ('file_hit@10', 78.3)):
    h = sum(1 for r in base if str(r[col]).strip() in ('1', 'True', 'true'))
    check(f'offline {col} %', 100 * h / len(base), want)

print('\nTHE REPAIR GATE  (runs/v21/calls.csv)')
calls = list(csv.DictReader(open('runs/v21/calls.csv', encoding='utf-8')))
ed = [r for r in calls if r['tool'] == 'edit_file']
st = [r for r in ed if r['status'] in ('ok', 'error')]
fail = [r for r in st if r['status'] == 'error']
check('edit failure rate %', 100 * len(fail) / len(st), 48.7)
reasons = collections.Counter(r['edit_error_class'] for r in fail)
check('failures: old_string not found', reasons['old_string not found'], 121, 0)
check('failures: old_string not unique', reasons['old_string not unique'], 68, 0)


def band(x):
    x = int(x or 1) or 1
    return '1' if x <= 1 else '2-3' if x <= 3 else '4-8' if x <= 8 else '9+'


per = collections.defaultdict(lambda: [0, 0])
for r in st:
    g = per[band(r['old_string_lines'])]
    g[0] += 1
    g[1] += r['status'] == 'error'
for b, want in (('1', 51.2), ('2-3', 42.7), ('4-8', 43.8), ('9+', 60.3)):
    check(f'edit failure %, {b} line(s)', 100 * per[b][1] / per[b][0], want)

print('\nTHE LOCALISER IN-HARNESS  (runs/v21/calls.csv + traces)')
loc = [r for r in calls if r['tool'] == 'run_skill_script']
check('locate invocations', len(loc), 119, 0)
check('invocations sending the documentation example',
      sum(1 for r in loc if r['locate_query_canned'] == 'True'), 77, 0)
first, groups = {}, {'c': [0, 0], 'o': [0, 0]}
for r in loc:
    if r['locate_returned_ranking'] == 'True':
        first.setdefault(r['task'], r)
for task, r in first.items():
    gold = set(plist(v21.get(task, {}).get('gold_files')))
    if not gold:
        continue
    files = [x for x in (r['locate_top_files'] or '').split('|') if x]
    g = groups['c' if r['locate_query_canned'] == 'True' else 'o']
    g[0] += 1
    g[1] += bool(gold & set(files[:3]))
check('hit@3, query copied from our docs %', 100 * groups['c'][1] / groups['c'][0], 21.1)
check('hit@3, query written from the issue %', 100 * groups['o'][1] / groups['o'][0], 63.2)

# Two groups of checks read the raw traces, which embed verbatim task text and so are not
# part of the published dataset. Degrade honestly rather than failing: name them as gaps.
TRACES = os.path.isdir('runs/v21/traces')
if not TRACES:
    gap('median prose per turn (278 and 1,200), phase-header recitation, median gold-file length',
        'these read the raw traces, which are not redistributable; they re-derive from a '
        'checkout that has them.')
check_t = check if TRACES else (lambda *a, **k: None)

print('\nVERIFICATION BEHAVIOUR AND THE ADAPTERS'
      + ('  (traces)' if TRACES else '  - skipped, traces not in this dataset'))


def prose_median(pat):
    v = []
    for f in glob.glob(pat):
        t = json.load(open(f, encoding='utf-8'))
        v += [len(str(s.get('message') or '')) for s in t.get('steps', [])
              if s.get('source') == 'agent' and s.get('message')]
    return statistics.median(v) if v else 0


check_t('median prose/turn, random_v12 adapter', prose_median('runs/v24/traces/*.json'), 278, 1)
check_t('median prose/turn, density_v11 adapter', prose_median('runs/v23/traces/*.json'), 1200, 1)
ph = sum(len(re.findall(r'##\s*Phase', str(s.get('message') or '')))
         for f in glob.glob('runs/v24/traces/*.json')
         for s in json.load(open(f, encoding='utf-8')).get('steps', []))
check_t('phase headers recited by the adapter', ph, 40, 0)

gold_lines = []
for f in glob.glob('runs/v21/traces/*.json'):
    task = os.path.basename(f)[6:-5]
    gold = set(plist(v21.get(task, {}).get('gold_files')))
    seen = {}
    for s in json.load(open(f, encoding='utf-8')).get('steps', []):
        obs = s.get('observation')
        if not obs:
            continue
        c = obs.get('content')
        try:
            c = json.loads(c) if isinstance(c, str) else (c or {})
        except Exception:
            continue
        if isinstance(c, dict) and c.get('filepath') in gold and isinstance(c.get('total_lines'), int):
            seen[c['filepath']] = c['total_lines']
    if seen:
        gold_lines.append(max(seen.values()))
check_t('median gold-file length, lines',
        statistics.median(gold_lines) if gold_lines else 0, 925, 1)

# ---- the four-change arm ------------------------------------------------------------------
if os.path.isdir('runs/v25'):
    print()
    print('THE LOCATE GUARD  (runs/v25, paired against the FRESH baseline runs/v26)')
    v25 = load('runs/v25/results_e4b_full_n129_r1.csv')
    ids25 = sorted(set(v25) & set(v26))
    check('arm: tasks paired against the fresh baseline', len(ids25), 129, 0)
    check('arm: resolved', sum(1 for i in ids25 if tr(v25[i]['resolved'])), 13, 0)
    check('arm: gold-file contact',
          sum(1 for i in ids25 if tr(v25[i]['touched_gold_file'])), 90, 0)
    g, l, pv = mcnemar(ids25, lambda i: tr(v26[i]['touched_gold_file']),
                       lambda i: tr(v25[i]['touched_gold_file']))
    check('arm: gold-file McNemar p vs fresh baseline', pv, 0.169, 0.001,
          f'(discordant {g}+{l}) NOT significant')
    g, l, pv = mcnemar(ids25, lambda i: tr(v26[i]['resolved']), lambda i: tr(v25[i]['resolved']))
    check('arm: resolved McNemar p vs fresh baseline', pv, 0.453, 0.001,
          f'(discordant {g}+{l}) NOT significant')
    # The withdrawn figure, kept as a check because the paper reports having made this error.
    gp, lp, pvp = mcnemar(ids25, lambda i: tr(v21[i]['touched_gold_file']),
                          lambda i: tr(v25[i]['touched_gold_file']))
    check('arm: the WITHDRAWN p, measured against the low run v21', pvp, 0.001, 0.001,
          '<- section 3.4 reports this as an artifact')

    print('\n  the mechanism, in all three runs (section 3.4)')
    mech = {}
    for run, res in (('v21', v21), ('v26', v26), ('v25', v25)):
        rows = list(csv.DictReader(open(f'runs/{run}/calls.csv', encoding='utf-8')))
        loc_r = [r for r in rows if r['tool'] == 'run_skill_script']
        first_r = {}
        for r in loc_r:
            if r['locate_returned_ranking'] == 'True':
                first_r.setdefault(r['task'], r)
        nn = hh = 0
        for task, r in first_r.items():
            gold = set(plist(res.get(task, {}).get('gold_files')))
            if not gold:
                continue
            nn += 1
            top = [x for x in (r['locate_top_files'] or '').split('|') if x]
            hh += bool(gold & set(top[:3]))
        mech[run] = (100 * sum(1 for r in loc_r if r['locate_query_canned'] == 'True') / len(loc_r),
                     100 * hh / nn, rows)
    for run, want_canned, want_hit in (('v21', 64.7, 29.5), ('v26', 64.7, 31.2), ('v25', 0.0, 70.0)):
        check(f'{run}: calls sending the canned example %', mech[run][0], want_canned)
        check(f'{run}: in-harness hit@3 %', mech[run][1], want_hit)

    e25 = [r for r in mech['v25'][2] if r['tool'] == 'edit_file' and r['status'] in ('ok', 'error')]
    check('arm: edit failure rate %',
          100 * sum(1 for r in e25 if r['status'] == 'error') / len(e25), 51.9)
    check('arm: non-uniqueness failures',
          sum(1 for r in e25 if r['edit_error_class'] == 'old_string not unique'), 26, 0)
else:
    gap('the locate guard (hit@3 70.0%, gold-file contact 90, edit failure 51.9%)',
        'runs/v25 is not present in this checkout.')

# ---- what cannot be re-derived, and why -------------------------------------------------
gap('I4 manipulation check (edit failure 47->49%, >3 lines 52->56%, 86 calls, median 4 lines)',
    'v14 and v16 retain per-task tables with no call-level columns and no traces, so the '
    'behavioural half of the paper manipulation-check result is not recomputable. Its OUTCOME '
    'half is: resolved 3 vs 3, patches 28 vs 28, gold-file 20 vs 18.')
gap('training-set statistics (743 vs 105 chars/turn, 2,806 windows, 473 repositories)',
    'train.jsonl is a Kaggle artifact and is not in this repository.')
gap('embedding anisotropy (cosine 0.760-0.900 -> 0.007-0.012 after soft-ZCA)',
    'the 446 MB embedding files are not in this repository.')
gap('141 of the 237 zero-hit locate calls (runs v15, v16, v18)',
    'those runs retain per-task tables only; the evaluation kernel keeps just its latest '
    'output. The other 96 calls re-derive from v5/v6/v8/v9 traces.')

print(f'\n{"="*78}')
print(f'{len(PASS)} re-derived and agree, {len(FAIL)} disagree, {len(GAP)} not re-derivable')
if FAIL:
    print('\nDISAGREE:')
    for c in FAIL:
        print('  -', c)
print('\nNOT RE-DERIVABLE FROM COMMITTED ARTIFACTS:')
for c, why in GAP:
    print(f'  - {c}\n      {why}')
sys.exit(1 if FAIL else 0)
