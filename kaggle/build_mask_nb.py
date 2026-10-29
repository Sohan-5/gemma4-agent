"""Regenerate kaggle/gemma4-maskcheck.ipynb - a CPU-only diagnostic for label masking.

The training smoke run encoded 62 of 400 windows: 84.5% were skipped by the
prefix-containment check that locates each assistant turn's token span. That is a
tokenizer/template question, not a GPU question, so it belongs on a free CPU kernel
rather than inside a run that bills at 2x.

This notebook answers exactly one thing: for each window, why did the span search fail,
and what do the renderings actually look like at the first mismatch.
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Mask diagnostic (CPU, free)

The training run supervises every assistant turn by rendering the prefix before it and the
prefix including it, then taking the tokens between. 338 of 400 windows failed that check.

This notebook finds out why, on CPU, costing no GPU quota. Attach the `gemma4-data`
kernel, the wheelhouse and the E4B model.""")

md("## 1. Install and load")
code("""import glob, os, shutil, subprocess, sys
from pathlib import Path
os.environ.update({'TRANSFORMERS_NO_TF': '1', 'TRANSFORMERS_NO_FLAX': '1',
                   'TRANSFORMERS_OFFLINE': '1'})
cands = glob.glob('/kaggle/input/**/transformers-*.whl', recursive=True)
assert cands, str(sorted(os.listdir('/kaggle/input')))
WH = Path(os.path.dirname(cands[0]))
tmp = Path('/tmp/wheelhouse'); tmp.mkdir(parents=True, exist_ok=True)
for w in WH.glob('*.whl'):
    if 'cutlass' in w.name.lower():
        continue
    name = w.name.replace('cu128', '+cu128') if ('cu128' in w.name and '+' not in w.name) else w.name
    t = tmp / name
    if not t.exists():
        try: os.symlink(w, t)
        except OSError: shutil.copyfile(w, t)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps',
                '--force-reinstall', *sorted(str(w) for w in tmp.glob('*.whl'))], check=True)
import importlib; importlib.invalidate_caches()

import json, random
from transformers import AutoTokenizer
DATA = glob.glob('/kaggle/input/**/train.jsonl', recursive=True)[0]
CONV = os.path.dirname(glob.glob('/kaggle/input/**/convert_trajectories.py', recursive=True)[0])
sys.path.insert(0, CONV)
import convert_trajectories as ct
MODEL = glob.glob('/kaggle/input/models/google/gemma-4/other/*/2')[0]
tok = AutoTokenizer.from_pretrained(MODEL)
TOOLS = ct.tool_schemas()
rows = [json.loads(l) for l in open(DATA, encoding='utf-8')]
random.Random(0).shuffle(rows)
rows = rows[:200]
print('model:', MODEL)
print('windows:', len(rows), '| vocab:', tok.vocab_size)""")

md("## 2. Why does the span search fail?\nCount the reasons rather than guessing at one.")
code("""import collections
def render(msgs, gen=False):
    return tok.apply_chat_template(msgs, tools=TOOLS, tokenize=False,
                                   add_generation_prompt=gen)

reasons = collections.Counter()
first_bad = None
for r in rows:
    msgs = r['messages']
    full = render(msgs)
    ok = True
    for k, m in enumerate(msgs):
        if m['role'] != 'assistant':
            continue
        pre, upto = render(msgs[:k], gen=True), render(msgs[:k + 1])
        if not full.startswith(upto):
            reasons['upto_not_prefix_of_full'] += 1
            if first_bad is None:
                first_bad = ('upto', msgs, k, full, pre, upto)
            ok = False
            break
        if not upto.startswith(pre):
            reasons['pre_not_prefix_of_upto'] += 1
            if first_bad is None:
                first_bad = ('pre', msgs, k, full, pre, upto)
            ok = False
            break
    reasons['clean' if ok else 'failed'] += 1
print(dict(reasons))""")

md("## 3. Look at the first mismatch\nPrint the point where the two renderings diverge; the cause is usually visible in 200 characters.")
code("""kind, msgs, k, full, pre, upto = first_bad
print('failing check :', kind, '| assistant message index', k, 'of', len(msgs))
print('roles up to it:', [m['role'] for m in msgs[:k+2]])
a = upto if kind == 'upto' else pre
b = full if kind == 'upto' else upto
i = next((j for j in range(min(len(a), len(b))) if a[j] != b[j]), min(len(a), len(b)))
print(f'\\ndiverges at char {i} (len a={len(a)}, len b={len(b)})')
print('\\n--- a (the shorter render) around the split ---')
print(repr(a[max(0, i-200):i+200]))
print('\\n--- b (the longer render) around the split ---')
print(repr(b[max(0, i-200):i+200]))""")

md("## 4. What does one rendered turn look like?\nThe template's own markers decide how a span can be located at all.")
code("""m2 = rows[0]['messages']
print('--- head of the full render ---')
print(repr(render(m2)[:700]))
print('\\n--- with add_generation_prompt on a 2-message prefix ---')
print(repr(render(m2[:2], gen=True)[-300:]))
print('\\n--- does the template expose an assistant mask? ---')
try:
    out = tok.apply_chat_template(m2, tools=TOOLS, tokenize=True,
                                  return_assistant_tokens_mask=True, return_dict=True)
    mask = out.get('assistant_masks')
    print('assistant_masks present:', mask is not None,
          '| supervised share:', (sum(mask)/len(mask)) if mask else None)
except Exception as e:
    print('return_assistant_tokens_mask unsupported:', type(e).__name__, str(e)[:200])""")

nb = nbf.v4.new_notebook()
nb.cells = C
nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}}
out = ROOT / 'kaggle' / 'gemma4-maskcheck.ipynb'

import ast
bad = 0
for i, c in enumerate(nb.cells):
    if c.cell_type != 'code' or c.source.startswith('%%writefile'):
        continue
    try:
        ast.parse(c.source)
    except SyntaxError as e:
        bad += 1
        print('CELL', i, 'SyntaxError:', e)
if bad:
    raise SystemExit(f'refusing to write a notebook with {bad} syntax error(s)')
nbf.write(nb, str(out))
print(f'{len(nb.cells)} cells, 0 syntax errors -> {out}')
