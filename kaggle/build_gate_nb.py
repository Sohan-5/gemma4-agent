"""Regenerate kaggle/gemma4-gate1.ipynb - GATE 1, CPU only, no GPU quota.

FINDINGS 40a: the v12 adapter learned `<|tool_call>` and `<tool_call|>` instead of the real
delimiters, so vLLM's `gemma4` parser saw plain text and the agent made 0.1 tool calls per
task. That cost 5.92 GPU-hours to discover from behaviour. A decoded sample would have shown
it in minutes.

The check is deliberately not "do the delimiters look right to me". It reads the expected
delimiters out of vLLM's own gemma4 tool parser, in the same image that serves the model, and
compares them against what the chat template actually emits for a training record. Both sides
come from the environment rather than from anyone's memory of the format.

Run from the project root: python kaggle/build_gate_nb.py
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Gate 1: do our training tool calls round-trip to the tokens vLLM accepts?

**CPU kernel, no GPU quota.** This is the gate FINDINGS 40a requires before any third LoRA
attempt spends a GPU hour.

Three questions, each answered from the environment rather than from memory:

1. What delimiters does vLLM's `gemma4` tool parser actually look for?
2. What does the chat template emit when it renders a training record's `tool_calls`?
3. Do those delimiters tokenize to single special-token ids, or to ordinary text?

Question 3 is the one that matters. A delimiter that tokenizes as ordinary text is learnable
as a near-miss spelling, which is exactly what v12 learned.""")

md("## 1. Install and load (same wheelhouse route as the mask check)")
code(r"""import glob, os, shutil, subprocess, sys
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

import json, re
from transformers import AutoTokenizer
DATA = glob.glob('/kaggle/input/**/train.jsonl', recursive=True)[0]
MODEL = glob.glob('/kaggle/input/models/google/gemma-4/other/*/2')[0]
tok = AutoTokenizer.from_pretrained(MODEL)
print('model :', MODEL)
print('data  :', DATA)""")

md("""## 2. What does vLLM's gemma4 parser expect?

Read the delimiters out of the installed parser source rather than assuming them. If vLLM is
not importable on a CPU box we still read the file off disk: the string literals are what we
need, not the runtime.""")
code(r"""DELIM = re.compile(r'<\|?[a-z_]+\|?>')
found = []
base = None
try:
    import vllm
    base = os.path.dirname(vllm.__file__)
except Exception as e:
    print('vllm not importable here:', type(e).__name__, e)

if base is None:
    for p in glob.glob('/tmp/wheelhouse/vllm*.whl'):
        print('  wheel present:', os.path.basename(p))
        import zipfile
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                if 'gemma' in n.lower() and n.endswith('.py') and 'tool' in n.lower():
                    found.append(('zip:' + p + '::' + n,
                                  z.read(n).decode('utf-8', 'replace')))
else:
    for root, _, files in os.walk(base):
        for f in files:
            if 'gemma' in f.lower() and f.endswith('.py'):
                p = os.path.join(root, f)
                found.append((p, open(p, encoding='utf-8', errors='replace').read()))

print('gemma parser sources found:', len(found))
EXPECTED = set()
for path, src in found:
    hits = sorted(set(DELIM.findall(src)))
    if not hits and 'tool' not in src.lower():
        continue
    print('\n--- ' + os.path.basename(path) + ' ---')
    print('  delimiter-shaped literals:', hits)
    EXPECTED.update(h for h in hits if 'tool' in h)
    for line in src.splitlines():
        if 'tool_call' in line and ('=' in line or 'token' in line.lower()):
            print('   |', line.strip()[:160])
print('\nparser expects these tool delimiters:', sorted(EXPECTED) or '(none found - see cell 3)')""")

md("""## 3. What does the chat template emit, and does it tokenize as special tokens?

The decisive test. For each delimiter the template produces, encode it without adding special
tokens and check whether it comes back as ONE id. A delimiter that needs several ordinary-text
tokens is one the model can learn to misspell, which is precisely the v12 failure.""")
code(r"""rec = None
with open(DATA, encoding='utf-8') as fh:
    for line in fh:
        r = json.loads(line)
        tgt = next((m for m in reversed(r['messages']) if m.get('role') == 'assistant'), None)
        if tgt and tgt.get('tool_calls'):
            rec = r
            break
assert rec is not None, 'no record with tool_calls'

text = tok.apply_chat_template(rec['messages'], tokenize=False)
i = text.find('tool_call')
print('--- rendered window around the first tool call ---')
print(repr(text[max(0, i - 220): i + 320]))

emitted = sorted(set(DELIM.findall(text)))
print('\n--- every delimiter-shaped literal the template emitted ---')
ok = True
for d in emitted:
    ids = tok.encode(d, add_special_tokens=False)
    single = len(ids) == 1
    back = tok.decode(ids)
    flag = 'OK   single special token' if single else 'TEXT splits into %d tokens' % len(ids)
    if 'tool' in d and not single:
        ok = False
    print('  %-24s ids=%-40s decode=%-28r %s' % (d, str(ids)[:38], back, flag))

tool_emitted = {d for d in emitted if 'tool' in d}
print('\ntemplate emits tool delimiters:', sorted(tool_emitted))
if EXPECTED:
    missing = EXPECTED - tool_emitted
    extra = tool_emitted - EXPECTED
    print('  expected by parser but NOT emitted:', sorted(missing) or 'none')
    print('  emitted but NOT expected by parser:', sorted(extra) or 'none')
    if missing:
        ok = False

print('\nGATE 1 (tokenization):',
      'PASS - every tool delimiter is a single special token'
      if ok else 'FAIL - a tool delimiter is ordinary text or does not match the parser')""")

md("""## 4. Round-trip the whole rendered window

Encode then decode the full text and assert the tool-call delimiters survive byte-identically.
This is the check whose absence cost 5.92 GPU-hours.""")
code(r"""ids = tok.encode(text, add_special_tokens=False)
rt = tok.decode(ids)
allok = True
for d in sorted(tool_emitted):
    a, b = text.count(d), rt.count(d)
    if a != b:
        allok = False
    print('  %-24s in template %3d  after round-trip %3d  %s'
          % (d, a, b, 'OK' if a == b else 'LOST'))
print('\nexact round-trip:', 'YES' if rt == text else 'NO')
if rt != text:
    for n, (x, y) in enumerate(zip(text, rt)):
        if x != y:
            print('  first difference at char', n)
            print('   template:', repr(text[max(0, n-60):n+60]))
            print('   decoded :', repr(rt[max(0, n-60):n+60]))
            break
print('\nGATE 1 (round-trip):', 'PASS' if allok else 'FAIL - a tool delimiter did not survive')""")

nb = nbf.v4.new_notebook(cells=C)
nb.metadata = {'kernelspec': {'name': 'python3', 'display_name': 'Python 3',
                              'language': 'python'},
               'language_info': {'name': 'python'}}
for dest in (ROOT / 'kaggle' / 'gemma4-gate1.ipynb',
             ROOT / 'kaggle' / 'push_gate' / 'gemma4-gate1.ipynb'):
    dest.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, dest)
    print('wrote', dest.relative_to(ROOT))
print(len(C), 'cells')
