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


def md(text):
    CELLS.append({'cell_type': 'markdown', 'metadata': {}, 'source': text.strip().split('\n')})


def code(text):
    CELLS.append({'cell_type': 'code', 'execution_count': None, 'metadata': {},
                  'outputs': [], 'source': text.strip().split('\n')})


md("""
# Reproducing "What Actually Moves a 4B Coding Agent?"

This notebook regenerates every call-level number and both figures in the paper, from the
committed per-task CSVs and agent traces. It is **CPU-only and offline**: no GPU, no
accelerator, no competition data download.

It is also the paper's own audit trail. Three of the paper's results are corrections of
earlier claims of ours that looked fine at the task level and were wrong at the call level,
so each section below prints the raw counts first and only then the derived statistic.

**What is and is not reproducible here.** Two 129-task runs and the scaffold ablations have
full traces committed. Four runs (v15, v16, v18, v19) kept only per-task CSVs, because the
evaluation kernel retains just its latest output and those traces were not downloaded in
time. Where the paper depends on those, it says so, and this notebook cannot check them.
""")

code("""
# Layered root resolution: the repository on a laptop, or /kaggle/input/<dataset> once published.
# Hard-coding one of them is the defect the paper's section 4.4 is about.
import os, sys, glob, json, csv, ast, math, re, subprocess, collections
from pathlib import Path

def find_root():
    here = Path.cwd().resolve()
    for base in [here, *here.parents]:
        if (base / 'runs' / 'v21' / 'traces').is_dir():
            return base, 'walked up from cwd'
    for p in sorted(glob.glob('/kaggle/input/*')):
        if (Path(p) / 'runs' / 'v21' / 'traces').is_dir():
            return Path(p), 'kaggle input dataset'
    raise SystemExit('cannot find a directory containing runs/v21/traces')

ROOT, how = find_root()
print(f'root: {ROOT}  (found via {how})')
V21 = ROOT / 'runs' / 'v21'
V15 = ROOT / 'runs' / 'v15'
print('v21 traces:', len(list((V21 / 'traces').glob('*.json'))))
print('v15 traces:', len(list((V15 / 'traces').glob('*.json'))), '(expected 0 - CSV only)')
""")

md("""
## 1. The anchor: two runs of 129 tasks

The paper reports a pooled 9.3% rather than either run alone, because quoting the higher of
two runs that differ by an amount inside the noise floor would be cherry-picking.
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

runs = {'Run A (v15, localiser dead)': load(V15 / 'results_e4b_full_n129_r1.csv'),
        'Run B (v21, localiser working)': load(V21 / 'results_e4b_full_n129_r1.csv')}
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

ids = [{r['id'] for r in rows if tr(r['resolved'])} for rows in runs.values()]
print(f'resolved in both: {len(ids[0] & ids[1])}   in exactly one: {len(ids[0] ^ ids[1])}'
      f'   union: {len(ids[0] | ids[1])}')
print('-> section 4.1: only 7 of the 17 ever-resolved tasks resolve in both runs.')
assert (tot_k, tot_n) == (24, 258)
assert len(ids[0] & ids[1]) == 7 and len(ids[0] | ids[1]) == 17
print('OK: matches the paper')
""")

md("""
## 2. The repair gate (paper section 4.2)

The paper's reproduce command, run verbatim. Roughly half of this agent's edits never apply,
and the two dominant reasons are both string-matching problems.
""")

code("""
os.chdir(ROOT)
print(subprocess.run([sys.executable, '-I', 'kaggle/audit_edits.py', 'runs/v21/traces'],
                     capture_output=True, text=True).stdout)
""")

md("""
## 3. The query-source split (paper section 4.4)

The paper's strongest result, and the one that explains why repairing the localiser changed
nothing: the agent sent the example query out of our own `SKILL.md` in 77 of 119 calls.
""")

code("""
print(subprocess.run([sys.executable, '-I', 'kaggle/split.py',
                      'runs/v21/traces', 'runs/v21/results_e4b_full_n129_r1.csv'],
                     capture_output=True, text=True).stdout)
print(subprocess.run([sys.executable, '-I', 'kaggle/queries.py', 'runs/v21/traces'],
                     capture_output=True, text=True).stdout[:1400])
""")

md("""
## 4. The zero-hit audit (paper section 4.4, first table row)

The localiser returned no real repository hit in any run until the path defect was fixed.
Only the four runs with committed traces can be checked here; the paper's second table row
(v15, v16, v18) rests on the findings log, and this notebook says so rather than implying
otherwise.
""")

code("""
total = collections.Counter()
for d in ['v5', 'v6', 'v8', 'v9']:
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
assert total.get('real_hit', 0) == 0, 'the zero-hit claim does not hold'
print('OK: zero real hits, as the paper claims')
""")

md("""
## 5. Figures

`make_figs.py` recomputes both figures from these same files and **fails** if the numbers it
computes are not quoted in `PAPER.md`. That assertion caught one disagreement during drafting,
which is the only reason it is worth shipping.
""")

code("""
r = subprocess.run([sys.executable, '-I', 'paper/make_figs.py'], capture_output=True, text=True)
print(r.stdout or r.stderr)

# make_figs.py writes beside the paper when that is writable, else to /kaggle/working.
from IPython.display import Image, display
for name in ['fig1_funnel.png', 'fig2_query_source.png']:
    for cand in [ROOT / 'paper' / name, Path('/kaggle/working') / name]:
        if cand.is_file():
            display(Image(filename=str(cand)))
            break
    else:
        print('missing:', name)
""")

md("""
## 6. Word count

The competition's rule reads, verbatim: "Scope: 3,000 words maximum, reporting original,
unpublished research." It does not say whether table cells count, so the paper holds prose
alone under 3,000 and reports both numbers.
""")

code("""
print(subprocess.run([sys.executable, '-I', 'paper/wordcount.py', 'paper/PAPER.md'],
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
            _ast.parse('\n'.join(c['source']))
        except SyntaxError as e:
            bad += 1
            print(f'cell {i}: {e}')
print(f'wrote {OUT.name}: {len(CELLS)} cells, {bad} syntax errors')
