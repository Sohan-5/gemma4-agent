"""Generate `paper/reproduce.ipynb`, the public notebook behind the paper's Verifiability claim.

    python -I paper/build_reproduce_nb.py

The notebook is CPU-only and offline. It reruns the paper's own reproduce commands against the
committed per-task CSVs and agent traces, prints every call-level number the paper quotes, and
then asserts those numbers match the paper. Nothing in it needs a GPU, the competition data, or
a Kaggle accelerator, so it can be published as a public notebook without spending quota.

ROOT resolution is deliberately layered, for the same reason the `locate` skill's is
(FINDINGS 25): the notebook runs from the repository on a laptop and from
`/kaggle/input/<dataset>` once published, and hard-coding either is how we got a results table
that was wrong in every run.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / 'reproduce.ipynb'

CELLS = []


def lines(text):
    """nbformat source lines keep their trailing newline; consumers concatenate the list.

    Jupyter and papermill join these by concatenation, not by a newline. Emitting bare lines
    produced a notebook that ran clean under a local executor which joined them, and collapsed
    every cell onto a single line on Kaggle. That is the defect class of section 3.4, found in
    this paper's own verification artifact.
    """
    out = text.strip().split('\n')
    return [l + '\n' for l in out[:-1]] + out[-1:]


def md(text):
    CELLS.append({'cell_type': 'markdown', 'metadata': {}, 'source': lines(text)})


def code(text):
    CELLS.append({'cell_type': 'code', 'execution_count': None, 'metadata': {},
                  'outputs': [], 'source': lines(text)})


md("""
# Reproducing "Plausible, Complete, and Wrong"

This notebook regenerates every call-level number and both figures in the paper, from the
committed per-task CSVs and agent traces. It is **CPU-only and offline**: no GPU, no
accelerator, no competition data download.

It is also the paper's own audit trail. Three of the paper's results are corrections of
earlier claims of ours that looked fine at the task level and were wrong at the call level,
so each section below prints the raw counts first and only then the derived statistic.

**What is and is not reproducible here.** The three 129-task anchor runs, the locate-guard
arm and the scaffold ablations ship per-task tables, per-call tables and the system prompt each
run actually saw. Raw agent traces are **not** published: they embed verbatim competition task
text. Everything below therefore reproduces from the per-call tables, and the notebook says so
wherever a check needs traces it does not have. Four runs (v15, v16, v18, v19) kept only
per-task CSVs, because the evaluation kernel retains just its latest output.
""")

code("""
# Layered root resolution: the repository on a laptop, or /kaggle/input/<dataset> once published.
# Hard-coding one of them is the defect the paper's section 4.4 is about.
import os, sys, glob, json, csv, ast, math, re, subprocess, collections
from pathlib import Path

def find_root():
    # The marker file, not a fixed path. A Kaggle dataset mounts under a directory named from
    # its slug, and a dataset built from zipped subdirectories can land one level deeper, so
    # search instead of hard-coding either. Hard-coding a root is the defect in section 3.4.
    MARKER = Path('runs') / 'v21' / 'calls.csv'
    here = Path.cwd().resolve()
    for base in [here, *here.parents]:
        if (base / MARKER).is_file():
            return base, 'walked up from cwd'
    for depth in ('*', '*/*', '*/*/*'):
        for cand in sorted(glob.glob(f'/kaggle/input/{depth}')):
            if (Path(cand) / MARKER).is_file():
                return Path(cand), f'kaggle input dataset ({depth})'
    seen = sorted(glob.glob('/kaggle/input/*/**', recursive=True))[:40]
    print('could not find', MARKER, '- what is actually mounted:')
    for s in seen:
        print('   ', s)
    raise SystemExit('cannot find a directory containing runs/v21/calls.csv')

ROOT, how = find_root()
print(f'root: {ROOT}  (found via {how})')
V21 = ROOT / 'runs' / 'v21'
V15 = ROOT / 'runs' / 'v15'
V25 = ROOT / 'runs' / 'v25'
# run 3's table carries a prompt-hash suffix, so glob rather than hard-code it.
V26 = sorted((ROOT / 'runs' / 'v26').glob('results_e4b_full_n129_r1*.csv'))[0]
TRACES = (V21 / 'traces').is_dir()
print('v21 per-call table:', (V21 / 'calls.csv').is_file())
print('v26 per-task table:', V26.name)
print('v21 raw traces present:', TRACES)
if not TRACES:
    print('  -> raw traces are not redistributable (they embed verbatim task text), so the')
    print('     call-level tables below are reproduced from calls.csv instead.')
""")

md("""
## 1. The anchor: three runs of 129 tasks

The paper reports a pooled 8.8% rather than any single run, because quoting the higher of
three runs that differ by an amount inside the noise floor would be cherry-picking. Section 2
below shows how wide that noise actually is.
""")

code("""
def load(p): return list(csv.DictReader(open(p, encoding='utf-8')))
def tr(v): return str(v).strip().lower() in ('true', '1', 'yes')

def wilson(k, n):
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)

runs = {'run 1 (v15)': load(V15 / 'results_e4b_full_n129_r1.csv'),
        'run 2 (v21)': load(V21 / 'results_e4b_full_n129_r1.csv'),
        'run 3 (v26, exact repeat of run 2)': load(V26)}
tot_k = tot_n = 0
for name, rows in runs.items():
    k = sum(1 for r in rows if tr(r['resolved']))
    pat = sum(1 for r in rows if int(r['patch_chars'] or 0) > 0)
    gold = sum(1 for r in rows if tr(r['touched_gold_file']))
    lo, hi = wilson(k, len(rows))
    tot_k += k; tot_n += len(rows)
    print(f'{name:34s} n={len(rows)}  resolved {k:2d} ({100*k/len(rows):4.1f}%, CI {lo:.1f}-{hi:.1f})'
          f'  patch {pat}  gold {gold}')
lo, hi = wilson(tot_k, tot_n)
print(f'\\nPOOLED: {tot_k}/{tot_n} = {100*tot_k/tot_n:.1f}%  Wilson 95% CI {lo:.1f}-{hi:.1f}%')

sets = [{r['id'] for r in rows if tr(r['resolved'])} for rows in runs.values()]
union = set().union(*sets)
allthree = set.intersection(*sets)
print(f'resolved in all three: {len(allthree)}   ever resolved by any run: {len(union)}')
print('-> the three runs agree on a minority of the tasks they ever solve.')
assert (tot_k, tot_n) == (34, 387), (tot_k, tot_n)
print('OK: 34/387 = 8.8%, the figure the paper quotes')
""")

md("""
## 2. The exact repeat, and why one "significant" result was withdrawn

Runs 2 and 3 are the same configuration twice. The cell below proves that from the system
prompt each run actually saw — published as `system_as_run.md`, hashed here — **before** it
reports any noise figure, because a repeat that was not a repeat would produce a clean,
plausible, wrong noise floor, which is the defect class this paper is about.

The result: `resolved` is stable across the pair, gold-file contact is not, at p=0.043. Two
identical configurations differ significantly on one metric and not at all on the other, so
there is no single noise floor. That is also why the locate guard is paired against run 3
rather than run 2, and why a p=0.001 we had reported is withdrawn in section 3.4.
""")

code("""
import hashlib
def sysprompt(run):
    return (ROOT / 'runs' / run / 'system_as_run.md').read_text(encoding='utf-8').rstrip('\\n')

def mcnemar(ids, fa, fb):
    n01 = sum(1 for i in ids if not fa(i) and fb(i))
    n10 = sum(1 for i in ids if fa(i) and not fb(i))
    nn = n01 + n10
    if nn == 0: return n10, n01, 1.0
    return n10, n01, min(1.0, sum(math.comb(nn, t) for t in range(0, min(n01, n10) + 1)) / 2 ** nn * 2)

for a, b, label in (('v21', 'v26', 'runs 2 and 3 (claimed repeat)'),
                    ('v26', 'v25', 'run 3 and the locate guard')):
    ha = hashlib.sha256(sysprompt(a).encode()).hexdigest()[:12]
    hb = hashlib.sha256(sysprompt(b).encode()).hexdigest()[:12]
    print(f'{label}: {a} {ha} vs {b} {hb}  identical: {sysprompt(a) == sysprompt(b)}')
assert sysprompt('v21') == sysprompt('v26'), 'runs 2 and 3 are not the same configuration'
assert sysprompt('v25') != sysprompt('v26'), 'the guard arm is not a different configuration'

by_id = lambda rows: {r['id']: r for r in rows}
R2 = by_id(load(V21 / 'results_e4b_full_n129_r1.csv'))
R3 = by_id(load(V26))
G  = by_id(load(V25 / 'results_e4b_full_n129_r1.csv'))
ids = sorted(set(R2) & set(R3))
print(f'\\npaired on {len(ids)} tasks')
for name, fn in (('resolved', lambda r: tr(r['resolved'])),
                 ('gold-file contact', lambda r: tr(r['touched_gold_file']))):
    g, l, pv = mcnemar(ids, lambda i: fn(R2[i]), lambda i: fn(R3[i]))
    print(f'  {name:18s} run2 {sum(1 for i in ids if fn(R2[i])):3d}  run3 '
          f'{sum(1 for i in ids if fn(R3[i])):3d}   discordant {g+l:2d}   McNemar p={pv:.3f}')

gi = sorted(set(G) & set(R3))
print('\\nthe locate guard, against run 3 (the fresh baseline):')
for name, fn in (('resolved', lambda r: tr(r['resolved'])),
                 ('gold-file contact', lambda r: tr(r['touched_gold_file']))):
    g, l, pv = mcnemar(gi, lambda i: fn(R3[i]), lambda i: fn(G[i]))
    print(f'  {name:18s} base {sum(1 for i in gi if fn(R3[i])):3d}  guard '
          f'{sum(1 for i in gi if fn(G[i])):3d}   discordant {g+l:2d}   McNemar p={pv:.3f}')
_, _, withdrawn = mcnemar(gi, lambda i: tr(R2[i]['touched_gold_file']),
                          lambda i: tr(G[i]['touched_gold_file']))
print(f'\\nagainst run 2 instead, gold-file contact gives p={withdrawn:.3f} - the withdrawn')
print('figure. Same arm, same data, a different baseline run: section 3.4.')
""")

md("""
## 3. The repair gate

The paper's reproduce command, run verbatim. Roughly half of this agent's edits never apply,
and the two dominant reasons are both string-matching problems.
""")

code("""
os.chdir(ROOT)
# calls.csv is the published path and checks itself against the paper; traces, when present,
# are the independent cross-check that the export did not lose anything.
print(subprocess.run([sys.executable, '-I', 'kaggle/audit_from_calls.py',
                      'runs/v21/calls.csv', 'runs/v21/results_e4b_full_n129_r1.csv'],
                     capture_output=True, text=True).stdout)
if TRACES:
    print('--- cross-check straight from the raw traces ---')
    print(subprocess.run([sys.executable, '-I', 'kaggle/audit_edits.py', 'runs/v21/traces'],
                         capture_output=True, text=True).stdout)
""")

md("""
## 4. The query-source split

The paper's strongest result, and the one that explains why repairing the localiser changed
nothing: the agent sent the example query out of our own `SKILL.md` in 77 of 119 calls.
""")

code("""
# The split is printed by the cell above, from calls.csv. With traces available, show the
# queries themselves - the input nobody read, which is what section 4.4 is about.
if TRACES:
    print(subprocess.run([sys.executable, '-I', 'kaggle/queries.py', 'runs/v21/traces'],
                         capture_output=True, text=True).stdout[:1200])
else:
    import csv as _csv
    rows = [r for r in _csv.DictReader(open(V21 / 'calls.csv', encoding='utf-8'))
            if r['tool'] == 'run_skill_script']
    n = sum(1 for r in rows if r['locate_query_canned'] == 'True')
    print(f'{n} of {len(rows)} locate calls sent the example query from our own SKILL.md.')
    print('The query strings themselves are not published: they are agent text quoting the task.')
""")

md("""
## 5. The zero-hit audit

The localiser returned no real repository hit in any run until the path defect was fixed.
Only the four runs with committed traces can be checked here; the paper's second table row
(v15, v16, v18) rests on the findings log, and this notebook says so rather than implying
otherwise.
""")

code("""
if not TRACES:
    print('Skipped: this audit needs the raw traces of the 2x2 runs, which are not')
    print('redistributable (they embed verbatim task text). Reproduce it from a checkout')
    print('that has them; the zero-hit result is quoted in section 4.4 of the paper.')

total = collections.Counter()
for d in (['v5', 'v6', 'v8', 'v9'] if TRACES else []):
    hits = sorted(glob.glob(str(ROOT / 'runs' / d / 'results' / '*' / 'traces')))
    if not hits:
        print(f'{d}: no traces'); continue
    out = subprocess.run([sys.executable, '-I', 'kaggle/audit_locate.py', hits[0]],
                         capture_output=True, text=True).stdout
    line = [l for l in out.splitlines() if l.startswith('locate calls by outcome')]
    got = [l for l in out.splitlines() if l.startswith('tasks with >=1 real hit')]
    print(f'{d}: {line[0] if line else "?"}  |  {got[0] if got else "?"}')
    if line:
        for k, v in ast.literal_eval(line[0].split(': ', 1)[1]).items():
            total[k] += v
print('\\npooled over v5/v6/v8/v9:', dict(total))
print('calls that reached the script:', total['no_matches'] + total['self_index'])
print('calls that failed before the script ran:', total['invalid_call'])
print('real hits:', total.get('real_hit', 0))
if total:
    assert total.get('real_hit', 0) == 0, 'the zero-hit claim does not hold'
    print('OK: zero real hits, as the paper claims')
""")

md("""
## 6. Figures

`make_figs.py` recomputes both figures from these same files and **fails** if the numbers it
computes are not quoted in `PAPER_HUMAN.md`. That assertion caught one disagreement during drafting,
which is the only reason it is worth shipping.
""")

code("""
r = subprocess.run([sys.executable, '-I', 'paper/make_figs.py'], capture_output=True, text=True)
print(r.stdout or r.stderr)

# make_figs.py writes beside the paper when that is writable, else to /kaggle/working.
try:
    from IPython.display import Image, display
except ImportError:          # running the cells outside Jupyter
    display = print
    Image = lambda filename: f'(wrote {filename})'
for name in ['fig1_funnel.png', 'fig2_query_source.png']:
    for cand in [ROOT / 'paper' / name, Path('/kaggle/working') / name]:
        if cand.is_file():
            display(Image(filename=str(cand)))
            break
    else:
        print('missing:', name)
""")

md("""
## 7. Does the paper agree with its own data?

`verify_claims.py` re-derives every number in the paper from these files, prints each beside
the figure the paper quotes, and exits non-zero if any disagree. It also names the claims it
**cannot** re-derive, and why — a list is more use to a reader than silence. It caught one
error: a median computed as `vals[n//2]`, which for an even sample is the upper middle value,
so a gold-file length reported as 966 lines was really 925.
""")

code("""
r = subprocess.run([sys.executable, '-I', 'paper/verify_claims.py'], capture_output=True, text=True)
print(r.stdout[-3000:] or r.stderr)
print('exit code', r.returncode, '(0 means every re-derivable claim agrees)')
""")

md("""
## 8. Word count

The competition's rule reads, verbatim: "Scope: 3,000 words maximum, reporting original,
unpublished research." It does not say whether table cells or the reference list count, so the
paper holds body prose alone under 3,000 and reports every figure separately.
""")

code("""
print(subprocess.run([sys.executable, '-I', 'paper/wordcount.py', 'paper/PAPER_HUMAN.md'],
                     capture_output=True, text=True).stdout)
""")

nb = {
    'cells': CELLS,
    'metadata': {
        'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
        'language_info': {'name': 'python', 'version': '3.11'},
    },
    'nbformat': 4,
    'nbformat_minor': 5,
}

OUT.write_text(json.dumps(nb, indent=1), encoding='utf-8')

# Fail loudly rather than shipping a notebook with a syntax error in a cell.
import ast as _ast
bad = 0
for i, c in enumerate(CELLS):
    if c['cell_type'] == 'code':
        try:
            _ast.parse(''.join(c['source']))
        except SyntaxError as e:
            bad += 1
            print(f'cell {i}: {e}')
print(f'wrote {OUT.name}: {len(CELLS)} cells, {bad} syntax errors')
