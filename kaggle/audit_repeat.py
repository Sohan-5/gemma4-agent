"""Is a run an exact repeat of another, and what does the pair say about run-to-run noise?

    python -I kaggle/audit_repeat.py <traces_A> <csv_A> <traces_B> <csv_B>

The paper's noise claim rests on two 129-task runs sharing only 7 of the 17 tasks either ever
resolved. Until now those two runs differed in whether the localiser functioned, so the figure
conflated run-to-run noise with one configuration change, and §6 said so. A true repeat fixes
that — but only if it really is a repeat, so this checks the configuration from the traces
themselves before reporting any noise figure.

The configuration check reads the system prompt out of each run's traces and compares them. It
exists because asking for a repeat and getting a differently-built arm would produce a clean,
plausible, wrong noise estimate, which is the failure this paper is about.
"""
import ast
import collections
import csv
import difflib
import glob
import hashlib
import json
import os
import statistics
import sys
from math import comb


def prompt_of(trace_dir):
    """The system prompt as the run actually saw it, from the first trace that carries one."""
    for f in sorted(glob.glob(os.path.join(trace_dir, '*.json'))):
        t = json.load(open(f, encoding='utf-8'))
        for s in t.get('steps', []):
            if s.get('source') == 'system' and s.get('message'):
                return str(s['message'])
    return ''


def load(p):
    return {r['id']: r for r in csv.DictReader(open(p, encoding='utf-8'))}


def tr(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def mcnemar(ids, fa, fb):
    n01 = sum(1 for i in ids if not fa(i) and fb(i))
    n10 = sum(1 for i in ids if fa(i) and not fb(i))
    n = n01 + n10
    if n == 0:
        return n10, n01, 1.0
    p = sum(comb(n, k) for k in range(0, min(n01, n10) + 1)) / 2 ** n * 2
    return n10, n01, min(1.0, p)


def main():
    tA, cA, tB, cB = sys.argv[1:5]
    pA, pB = prompt_of(tA), prompt_of(tB)

    print('CONFIGURATION CHECK  (system prompt as each run saw it)')
    hA = hashlib.sha256(pA.encode()).hexdigest()[:12]
    hB = hashlib.sha256(pB.encode()).hexdigest()[:12]
    print(f'  A sha256[:12] {hA}   {len(pA):5d} chars')
    print(f'  B sha256[:12] {hB}   {len(pB):5d} chars')
    identical = pA == pB
    print(f'  identical: {identical}')
    if not identical:
        print('  --> NOT an exact repeat. Differing lines:')
        d = list(difflib.unified_diff(pA.split('\n'), pB.split('\n'), lineterm='', n=0))
        for line in d[:14]:
            if line.startswith(('+', '-')) and not line.startswith(('+++', '---')):
                print(f'      {line[:150]}')
        print('  Any noise figure below therefore still mixes noise with a config change.')

    A, B = load(cA), load(cB)
    ids = sorted(set(A) & set(B))
    print(f'\nPAIRED OUTCOMES  ({len(ids)} tasks in both)')
    for label, fn in (('resolved', lambda r: tr(r['resolved'])),
                      ('produced a patch', lambda r: int(r['patch_chars'] or 0) > 0),
                      ('gold-file contact', lambda r: tr(r['touched_gold_file']))):
        a = sum(1 for i in ids if fn(A[i]))
        b = sum(1 for i in ids if fn(B[i]))
        g, l, p = mcnemar(ids, lambda i: fn(A[i]), lambda i: fn(B[i]))
        print(f'  {label:20s} A {a:3d}  B {b:3d}   discordant {g}+{l}={g+l:3d}   McNemar p={p:.3f}')
    band = sum(1 for i in ids if A[i].get('band') != B[i].get('band'))
    print(f'  {"failure band":20s} discordant {band}/{len(ids)}')

    ra = {i for i in ids if tr(A[i]['resolved'])}
    rb = {i for i in ids if tr(B[i]['resolved'])}
    print(f'\nRESOLVED SET STABILITY')
    print(f'  resolved in both {len(ra & rb)}   in exactly one {len(ra ^ rb)}   union {len(ra | rb)}')
    if ra | rb:
        print(f'  share of ever-resolved tasks that resolve in both: '
              f'{100 * len(ra & rb) / len(ra | rb):.0f}%')
    if identical:
        print('  This is a clean run-to-run figure: same config, same tasks.')


if __name__ == '__main__':
    main()
