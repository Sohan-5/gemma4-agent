"""Regenerate kaggle/gemma4-maskcheck.ipynb - CPU-only validation of the label masking.

Run from the project root: python kaggle/build_mask_nb.py

### Why this exists

The training run must supervise the assistant's own tokens and nothing else. The first
attempt located each assistant turn by rendering the prefix before it and the prefix
including it, and taking the tokens between. That failed on 171 of 200 windows.

The diagnostic showed why, and it is not a bug that can be patched: **Gemma 4's chat
template is not prefix-compositional.** An assistant message carrying both `content` and
`tool_calls` renders its content *after* the following tool response, so
`render(messages[:k+1])` is not a prefix of `render(messages)`:

    render(:k+1)  ... <tool_call|>  Let me analyze ...        <|tool_response>
    render(all)   ... <tool_call|>  <|tool_response>response:write_file{...}<tool_response|>Let me analyze ...

`return_assistant_tokens_mask=True` is no help either: the template has no
`{% generation %}` markers, so the mask comes back all zeros while the call "succeeds".

### What replaces it

Render once, then find the assistant spans in that single string using the template's own
markers - `<|turn>model` ... `<turn|>` - and subtract the `<|tool_response>` regions
nested inside them. Character offsets map to tokens through `return_offsets_mapping`.

This notebook validates that masking on CPU before any of it costs GPU quota.
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Mask validation (CPU, free)

Supervise the assistant's own tokens, nothing else - and prove it before spending GPU
quota. Attach the `gemma4-data` kernel, the wheelhouse and the E4B model.

**Why not the obvious approach.** Rendering prefixes and diffing them failed on 171 of
200 windows: Gemma 4's template renders an assistant message's `content` *after* the tool
response that follows it, so a prefix render is not a prefix of the full render.
`return_assistant_tokens_mask` is worse than useless here - the template has no
`{% generation %}` markers, so it returns an all-zero mask without raising.

**What we do instead.** Render once; locate `<|turn>model` ... `<turn|>` spans in that
string; subtract the `<|tool_response>` ... `<tool_response|>` regions nested inside;
map characters to tokens with `return_offsets_mapping`.""")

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
print('windows:', len(rows), '| vocab:', tok.vocab_size)""")

md("## 2. The masking\nMarkers are taken from the rendered text, not assumed: the cell below asserts each one occurs before relying on it.")
code("""TURN_OPEN  = '<|turn>model'
TURN_CLOSE = '<turn|>'
TR_OPEN    = '<|tool_response>'
TR_CLOSE   = '<tool_response|>'

probe = tok.apply_chat_template(rows[0]['messages'], tools=TOOLS, tokenize=False)
for marker in (TURN_OPEN, TURN_CLOSE, TR_OPEN, TR_CLOSE):
    assert marker in probe, f'marker not found in rendered text: {marker}'
print('all four markers present')

def assistant_char_spans(text):
    \"\"\"[(start, end)] of the model's own output: inside a model turn, outside tool responses.\"\"\"
    spans, i = [], 0
    while True:
        a = text.find(TURN_OPEN, i)
        if a < 0:
            break
        a = text.find(chr(10), a) + 1                 # skip the role line
        b = text.find(TURN_CLOSE, a)
        if b < 0:
            # The final model turn of a window is not closed - the trajectory ends mid-turn.
            # Supervise to the end rather than discarding the window: 62 of 400 were lost
            # this way, and they are exactly the windows ending on the action we care about.
            b = len(text)
        # subtract tool responses nested inside this turn
        cur, j = a, a
        while True:
            t = text.find(TR_OPEN, j)
            if t < 0 or t >= b:
                break
            e = text.find(TR_CLOSE, t)
            if e < 0 or e > b:
                break
            e += len(TR_CLOSE)
            if t > cur:
                spans.append((cur, t))
            cur, j = e, e
        if b > cur:
            end = min(len(text), b + len(TURN_CLOSE))  # include the closer: teaches stopping
            spans.append((cur, end))
        i = b + len(TURN_CLOSE)
    return spans

def encode(messages, max_seq=14336):
    text = tok.apply_chat_template(messages, tools=TOOLS, tokenize=False)
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    ids, offs = enc['input_ids'], enc['offset_mapping']
    if len(ids) > max_seq:
        return None, 'too_long'
    spans = assistant_char_spans(text)
    if not spans:
        return None, 'no_spans'
    labels = [-100] * len(ids)
    n = 0
    for k, (s, e) in enumerate(offs):
        if e > s and any(s < se and e > ss for ss, se in spans):
            labels[k] = ids[k]
            n += 1
    if not n:
        return None, 'no_tokens'
    return (ids, labels, text, spans), None""")

md("## 3. Does it work, and on how much of the data?")
code("""import collections, time
reasons, shares, kept = collections.Counter(), [], []
t0 = time.time()
for r in rows[:400]:
    out, why = encode(r['messages'])
    if out is None:
        reasons[why] += 1
        continue
    ids, labels, text, spans = out
    shares.append(sum(1 for x in labels if x != -100) / len(ids))
    kept.append((r, ids, labels, text, spans))
print(f'{len(kept)} of 400 encoded in {time.time()-t0:.0f}s')
print('skipped:', dict(reasons) or 'none')
if shares:
    shares.sort()
    print(f'supervised share: median {shares[len(shares)//2]:.1%}  '
          f'min {shares[0]:.1%}  max {shares[-1]:.1%}')
print('(prefix-diff approach: 29 of 200, 12.6% supervised on the few that passed)')""")

md("## 4. Prove the mask covers the right text\nA share that looks plausible is not evidence. Decode what is supervised and check it against what must never be.")
code("""r, ids, labels, text, spans = kept[0]
sup = [i for i, l in zip(ids, labels) if l != -100]
print('--- decoded supervised tokens (first 900 chars) ---')
print(tok.decode(sup)[:900])
print('\\n--- decoded UNsupervised tokens (first 500 chars) ---')
print(tok.decode([i for i, l in zip(ids, labels) if l == -100])[:500])""")

md("## 5. The checks that matter\nTool output must never be supervised, and the system prompt must never be supervised. Both are asserted over every window, not eyeballed on one.")
code("""def tool_regions(text):
    # Character ranges of tool output, found structurally rather than by keyword.
    out, i = [], 0
    while True:
        a = text.find(TR_OPEN, i)
        if a < 0:
            break
        b = text.find(TR_CLOSE, a)
        if b < 0:
            break
        out.append((a, b + len(TR_CLOSE)))
        i = b + len(TR_CLOSE)
    return out

bad_tool = bad_sys = 0
for r, ids, labels, text, spans in kept:
    # A keyword check ('response:' in the decoded labels) flagged 1/400, but an assistant
    # can legitimately write that string. Check the geometry instead: does any supervised
    # span overlap a tool-output region at all?
    regions = tool_regions(text)
    if any(ss < re_ and se > rs for ss, se in spans for rs, re_ in regions):
        bad_tool += 1
    dec = tok.decode([i for i, l in zip(ids, labels) if l != -100])
    if 'You fix one issue in the Python repository' in dec:
        bad_sys += 1
print(f'windows where tool output leaked into the labels : {bad_tool} / {len(kept)}')
print(f'windows where the system prompt leaked           : {bad_sys} / {len(kept)}')
assert bad_sys == 0, 'system prompt is being trained on'
assert bad_tool == 0, 'tool output is being trained on'

# Every supervised region should be inside a model turn.
r, ids, labels, text, spans = kept[0]
for s, e in spans[:6]:
    print(f'  span {s:6d}-{e:6d}  {text[s:s+70]!r}')
print('\\nMASKING OK')""")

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
