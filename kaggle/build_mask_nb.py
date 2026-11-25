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
code("""# Gemma 4 renders tool-call arguments in its own syntax - {k:<|"|>v<|"|>} - so the template
# needs a dict. Given the OpenAI-style JSON string the trajectories carry it emits
# {{"k": "v"}} instead: correct JSON inside the template's own braces, a surface vLLM's
# gemma4 parser never sees. Defined here rather than imported, because the attached
# converter copy is frozen in the gemma4-data kernel output.
def dictify_args(messages):
    out = []
    for m in messages:
        calls = m.get('tool_calls')
        if not calls:
            out.append(m); continue
        m = dict(m)
        m['tool_calls'] = [dict(c, function=dict(c['function'],
                                arguments=json.loads(c['function']['arguments'])
                                          if isinstance(c['function']['arguments'], str)
                                          else c['function']['arguments']))
                           for c in calls]
        out.append(m)
    return out

TURN_OPEN  = '<|turn>model'
TURN_CLOSE = '<turn|>'
TR_OPEN    = '<|tool_response>'
TR_CLOSE   = '<tool_response|>'

# Probe a row that can actually exercise all four markers, rather than whichever row the
# shuffle put first. rows[0] used to work by luck; after ACTION_ONLY regenerated the data it
# landed on a row whose only call is the closing submit_patch, which has no response, so the
# tool-response markers were legitimately absent and the gate failed on its own brittleness.
_probe_row = next((r for r in rows
                   if any(m.get('role') == 'tool' for m in r['messages'])), None)
assert _probe_row is not None, 'no row in the data contains a tool response at all'
probe = tok.apply_chat_template(dictify_args(_probe_row['messages']), tools=TOOLS,
                                tokenize=False)
for marker in (TURN_OPEN, TURN_CLOSE, TR_OPEN, TR_CLOSE):
    assert marker in probe, f'marker not found in rendered text: {marker}'
assert '<|"|>' in probe, 'tool-call arguments are not rendering in Gemma 4 native syntax'
assert '{{"' not in probe, 'arguments rendered as JSON inside the template braces - see ct.dictify_args'
print('all four markers present; tool calls in native syntax')

def assistant_char_spans(text):
    \"\"\"[(start, end)] of the model's own output: inside a model turn, outside tool responses.\"\"\"
    spans, i = [], 0
    while True:
        a = text.find(TURN_OPEN, i)
        if a < 0:
            break
        a = text.find(chr(10), a) + 1                 # skip the role line
        # The model region ends at the next turn OPENER, not at the first `<turn|>`.
        # Gemma emits `<|turn>model` once and runs consecutive assistant messages
        # together, closing each one that carries text. Stopping at the first closer
        # dropped every later turn: 9.9% of acting turns covered, supervision 2.3%
        # against the v3 corpus's 22.7% (maskcheck v13, section 5c).
        b = text.find('<|turn>', a)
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
            # `<turn|>` closers are already inside [cur, b) and stay supervised:
            # stopping is behaviour to learn.
            spans.append((cur, min(len(text), b)))
        i = b
        if i <= a:            # no forward progress: refuse to spin
            break
    return spans

def encode(messages, max_seq=14336):
    text = tok.apply_chat_template(dictify_args(messages), tools=TOOLS, tokenize=False)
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

md("""## 5b. ACTION_ONLY: is the narration actually gone from what we supervise?

FINDINGS 56 traced both adapter failures to one cause - the corpus's prose, 21.4% of it
carrying `## Phase` headers our prompt never asks for - and the fix is
`convert_trajectories.ACTION_ONLY`, which empties the assistant's `content` on turns that also
make a tool call. Supervision already covered the whole assistant span, so the narration was
exactly what was being taught.

`kaggle/test_action_only.py` checks the converter on a laptop. This checks the thing that
matters, which the converter cannot see: the **rendered, tokenized, supervised** text. A
scaffolding header surviving anywhere in the labels means the adapter would learn it again.""")
code(r"""import re
SCAFFOLD = re.compile(r'##+\s*Phase|\*\*Phase\s|Phase\s+[0-9]+[.:]')

bad_scaffold = []
sup_tokens = call_tokens = 0
for r, ids, labels, text, spans in kept:
    dec = tok.decode([i for i, l in zip(ids, labels) if l != -100])
    if SCAFFOLD.search(dec):
        bad_scaffold.append((r.get('instance_id') or '?', SCAFFOLD.search(dec).group(0)))
    sup_tokens += sum(1 for l in labels if l != -100)
    # How much of the signal is the call itself rather than anything around it.
    call_tokens += dec.count('call:')

print('windows whose labels still contain narration scaffolding : %d / %d'
      % (len(bad_scaffold), len(kept)))
for iid, hit in bad_scaffold[:5]:
    print('   ', iid, '->', repr(hit))
print('supervised tokens total: %d  |  tool calls in the labels: %d' % (sup_tokens, call_tokens))
print('mean supervised tokens per call: %.1f' % (sup_tokens / max(1, call_tokens)))

# The manipulation check for the whole arm. If this does not hold, ACTION_ONLY did not take
# and no training run should start: it would reproduce FINDINGS 56 at ~6 GPU-hours.
assert not bad_scaffold, 'narration still supervised in %d windows' % len(bad_scaffold)
assert call_tokens > 0, 'no tool calls in the labels at all - supervision is on the wrong text'

# COVERAGE: the assertion that did not exist, which is why v12 passed at 2.3% supervised.
# Every check above looks for something that must be ABSENT - tool output, the system prompt,
# scaffolding - and none of them notices supervision going missing. Threshold pre-registered
# at 80% of the acting turns present in the sampled rows.
_cov_acting = sum(1 for r, _i, _l, _t, _s in kept
                  for m in r['messages']
                  if m.get('role') == 'assistant' and m.get('tool_calls'))
_cov_rate = 100.0 * call_tokens / max(_cov_acting, 1)
print('calls supervised vs acting turns in the same rows: %d of %d (%.1f%%)'
      % (call_tokens, _cov_acting, _cov_rate))
assert _cov_rate >= 80.0, (
    'span coverage is %.1f%% of acting turns; the label spans miss most of the corpus, so '
    'training would learn from a fraction of the signal' % _cov_rate)
print()
print('ACTION_ONLY OK: scaffolding is absent from every supervised span.')

# --- NARRATION_CHARS gate -------------------------------------------------------------
# The v3 adapter was trained with content emptied outright, passed its check, and then looped
# (FINDINGS 66, 68). NARRATION_CHARS keeps a short tail note instead. The risk specific to
# that change is that most source narration is PURE scaffolding, so stripping it leaves
# nothing and the knob is a no-op - which would spend ~4.3 quota-h to retrain the same
# adapter. The laptop test on one synthetic row kept a note on only 1 of 3 acting turns, so
# this must be measured on the real corpus BEFORE any GPU time.
import importlib
_ct = importlib.import_module('convert_trajectories')
print()
print('NARRATION_CHARS =', getattr(_ct, 'NARRATION_CHARS', 'ABSENT'))
_acting = _notes = _nchars = 0
for _r in rows:
    for _m in _r['messages']:
        if _m.get('role') == 'assistant' and _m.get('tool_calls'):
            _acting += 1
            _t = (_m.get('content') or '').strip()
            if _t:
                _notes += 1
                _nchars += len(_t)
_share = 100.0 * _notes / max(_acting, 1)
print('acting turns carrying a note : %d of %d (%.1f%%)' % (_notes, _acting, _share))
print('mean note length where present: %.0f chars' % (_nchars / max(_notes, 1)))
if getattr(_ct, 'NARRATION_CHARS', 0):
    # Threshold fixed before the run. Below this the change is not materially different from
    # the emptied-content corpus the v3 adapter already learned, and the retrain is not worth
    # the quota - the honest move is then to say so rather than to train and hope.
    assert _share >= 25.0, (
        'only %.1f%% of acting turns carry a note; NARRATION_CHARS is close to a no-op on '
        'this corpus, so retraining would reproduce the v3 adapter' % _share)
    print('NARRATION gate OK: a material share of acting turns carry a progress note.')
else:
    assert _notes == 0, 'NARRATION_CHARS=0 but %d acting turns carry text' % _notes
    print('NARRATION_CHARS=0: reproducing the emptied-content corpus on purpose.')""")

md("""## 5c. Why supervision collapsed: measure span COVERAGE

maskcheck v12 passed every assertion and still reported 2.3% supervised against the
v3 corpus's 22.7%, with 532 tool calls in 400 windows against 5,317. The data did not
change - 13.2 acting turns per row either way, and a supervised ceiling of 29.9% of
characters. So the loss is in the span finder, and coverage is precisely what the
existing assertions never measure: they check for leaks and for scaffolding only.

This section compares acting turns in the data against the markers the template emits
and the calls that land inside spans, then dumps the rendered text so the structure is
visible instead of guessed.""")
code("""
_r = _probe_row
_acting = sum(1 for m in _r['messages'] if m.get('role') == 'assistant' and m.get('tool_calls'))
_text = tok.apply_chat_template(dictify_args(_r['messages']), tools=TOOLS, tokenize=False)
_spans = assistant_char_spans(_text)
print('messages in the row      :', len(_r['messages']))
print('acting turns in the data :', _acting)
print('<|turn>model markers     :', _text.count(TURN_OPEN))
print('<turn|> markers          :', _text.count(TURN_CLOSE))
print('<|tool_response> markers :', _text.count(TR_OPEN))
print('<|tool_call> markers     :', _text.count('<|tool_call>'))
print('spans found              :', len(_spans))
_cov = sum(e - a for a, e in _spans)
print('chars covered by spans   : %d of %d (%.1f%%)'
      % (_cov, len(_text), 100.0 * _cov / max(len(_text), 1)))
print()

# Coverage over the sample. This is the number that decides whether to train: the existing
# assertions check for leaks and scaffolding and never for coverage, which is why v12 passed
# while supervision sat at 2.3%.
_tot_acting = _tot_in_spans = 0
for _r2 in rows[:200]:
    _t2 = tok.apply_chat_template(dictify_args(_r2['messages']), tools=TOOLS, tokenize=False)
    _sp2 = assistant_char_spans(_t2)
    _tot_acting += sum(1 for m in _r2['messages']
                       if m.get('role') == 'assistant' and m.get('tool_calls'))
    _tot_in_spans += sum(_t2[a:b].count('<|tool_call>') for a, b in _sp2)
print('over 200 rows: %d acting turns in the data, %d calls inside spans (%.1f%% covered)'
      % (_tot_acting, _tot_in_spans, 100.0 * _tot_in_spans / max(_tot_acting, 1)))
print()
print('--- rendered text, chars 0-2000 ---')
print(_text[:2000])
print()
print('--- rendered text around the FIRST tool call ---')
_k = _text.find('<|tool_call>')
print(_text[max(0, _k - 300):_k + 1200])
""")

md("""## 6. Is the tool-call surface the one vLLM will parse?

The decoded labels show `call:read_file{{"filepath": ...}}` - **two** brace pairs. That is
what you get if the template writes its own `{ }` around the arguments and we hand it a
pre-serialised JSON *string* instead of a dict. If so, training teaches the model a syntax
one brace deeper than the parser expects, and every tool call at inference is malformed.

Render the same call both ways and read the answer off the template, rather than guessing.""")
code("""CALL = {'name': 'read_file', 'args': {'filepath': '/workspace/setup.py', 'start_line': 1}}

def render(arguments):
    msgs = [{'role': 'user', 'content': 'fix it'},
            {'role': 'assistant', 'content': '',
             'tool_calls': [{'id': 'c0', 'type': 'function',
                             'function': {'name': CALL['name'], 'arguments': arguments}}]}]
    return tok.apply_chat_template(msgs, tools=TOOLS, tokenize=False)

import json as _json
as_str  = render(_json.dumps(CALL['args']))   # what the converter emits today
as_dict = render(CALL['args'])                # arguments as a real dict

def slice_call(t):
    a = t.find('<|tool_call>')
    b = t.find('<tool_call|>', a)
    return t[a:b + len('<tool_call|>')] if a >= 0 else '(no tool_call markers)'

print('arguments = JSON string :', slice_call(as_str))
print('arguments = dict        :', slice_call(as_dict))
print()
print('same rendering?', slice_call(as_str) == slice_call(as_dict))""")

md("""## 7. What does the learning signal cost?

The smoke run measured **380 tokens/sec** on 4x L4. The cost of a training run is set by
*total* tokens, but only the supervised ones teach anything, and those are ~3% here - these
trajectories are almost entirely tool output.

So the question is not "how many windows" but "how much supervised signal per token paid
for". Sort the windows by supervised density and read the trade-off off the data: taking the
densest windows first, how much of the signal survives how much of the bill?""")
code("""RATE = 380.0          # measured, gemma4-train v9, 4x L4
QUOTA_MULT = 2.0      # Kaggle bills GPU kernels at 2x

prof = []
for r in rows:                     # the whole set, not a sample
    out, why = encode(r['messages'])
    if out is None:
        continue
    ids, labels, _, _ = out
    prof.append((sum(1 for x in labels if x != -100), len(ids)))
print(f'{len(prof)} windows encoded of {len(rows)}')

tot = sum(n for _, n in prof)
sup = sum(s for s, _ in prof)
print(f'total {tot/1e6:.2f}M tokens | supervised {sup/1e6:.3f}M ({sup/tot:.1%})')
print(f'everything: {tot/RATE/3600:.1f} h wall, {tot/RATE/3600*QUOTA_MULT:.1f} h quota')

prof.sort(key=lambda p: -p[0] / p[1])          # densest first
print()
print(f'{"windows":>8} {"total tok":>10} {"sup tok":>9} {"share":>6} {"wall h":>7} {"quota h":>8} {"% signal":>9}')
ct_, cs = 0, 0
rowsout = []
for k, (s_, n_) in enumerate(prof, 1):
    ct_ += n_; cs += s_
    rowsout.append((k, ct_, cs))
for frac in (0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0):
    k, ct2, cs2 = rowsout[int(len(rowsout) * frac) - 1]
    w = ct2 / RATE / 3600
    print(f'{k:>8} {ct2/1e6:>9.2f}M {cs2/1e6:>8.3f}M {cs2/ct2:>5.1%} {w:>7.1f} {w*QUOTA_MULT:>8.1f} {cs2/sup:>8.0%}')""")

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
# Write BOTH copies. kaggle/push_mask/ is what `kaggle kernels push` uploads, and a
# hand-copied duplicate is the FINDINGS 25 seam: on Nov 16 kaggle/push/ still carried a
# PROMPT_HASH from two prompts ago while kaggle/ had the current one, so the notebook built
# and the notebook run were different files. build_nb.py was fixed to own both copies then;
# this builder was not, and the first thing I did after editing it was hand-copy the file.
for _dest in (out, ROOT / 'kaggle' / 'push_mask' / 'gemma4-maskcheck.ipynb'):
    _dest.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, str(_dest))
    print('wrote', _dest.relative_to(ROOT))
print(f'{len(nb.cells)} cells, 0 syntax errors')
