"""Regenerate kaggle/gemma4-tokprobe.ipynb - why did the v12 adapter stop making tool calls?

FINDINGS 48 retracted the explanation we had. The delimiters `<|tool_call>` / `<tool_call|>`
are correct and asymmetric by design, the `<|"|>` argument form is correct, and the training
pipeline has rendered the native syntax since Oct 29. So attempt two's behaviour - 0.1 tool
calls per task across 8 tasks - has no identified cause, and retraining would cost ~6 GPU-hours
to reproduce an unexplained failure.

The one hypothesis consistent with output that LOOKS right and was not acted on: the adapter
emits the delimiter as ordinary text tokens rather than as its special token id. Those two
cases decode to byte-identical strings, so every trace we hold is blind to the difference.

vLLM's offline `LLM` API returns `output.token_ids`, so this asks the question directly rather
than inferring it from decoded text. Paired: the same prompts with and without the adapter, in
one kernel, so the comparison is not against a remembered baseline.

Run from the project root: python kaggle/build_tokprobe_nb.py
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Does the v12 adapter emit the tool-call delimiter as a TOKEN or as TEXT?

One GPU kernel, a few minutes of generation after the model loads. No harness, no 129-task
run: this is a token-level diagnostic that decides whether a ~6 GPU-hour retrain is defensible.

Gate 1 (FINDINGS 48) established, from vLLM's own parser source, that:

* `<|tool_call>` is token **48**, `<tool_call|>` is token **49**, `<|"|>` is token **52**;
* all three are single special tokens that round-trip byte-identically;
* the chat template emits exactly the pair the `gemma4` parser expects.

So the format is right. What is not yet known is whether the adapter *generates* those ids.
A model that emits the characters `<|tool_call>` as ordinary text decodes to the same string
and would be invisible in a trace, but the parser is given the decoded text and vLLM's own
`skip_special_tokens` handling differs between the two cases.

**Pre-registered reading of this probe.** Base model emits id 48 and the adapter does not ->
the cause is found and attempt three has a target. Both emit 48 -> this hypothesis is dead and
no GPU hour should go to a retrain until another one exists. Neither emits 48 -> the probe is
broken, not the adapter, and nothing is concluded.""")

md("## 1. Load the model once, with the adapter available but not applied")
code(r"""import glob, os, shutil, subprocess, sys
from pathlib import Path
cands = glob.glob('/kaggle/input/**/vllm-*.whl', recursive=True)
WH = Path(os.path.dirname(cands[0])) if cands else None
print('wheelhouse:', WH)
tmp = Path('/tmp/wheelhouse'); tmp.mkdir(parents=True, exist_ok=True)
if WH:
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

MODEL_NAME = 'gemma-4-e4b-it-qat-w4a16-ct'
MODEL_PATH = glob.glob(f'/kaggle/input/models/google/gemma-4/other/{MODEL_NAME}/2')[0]
print('model :', MODEL_PATH)

# The adapter, by EXACT kernel name and content hash. FINDINGS 39: a substring sort silently
# picked the wrong one of gemma4-train / gemma4-train-rand, and FINDINGS 31 nearly measured
# the competition's own sample adapter instead of ours.
ADAPTER_SHA256 = 'b81116a35e567bb2'   # random_v12
cfgs = [q for q in glob.glob('/kaggle/input/**/adapters/main_lora/adapter_config.json',
                             recursive=True) if 'sample_submission' not in q]
print('adapter candidates:', cfgs)
assert len(cfgs) == 1, cfgs
ADAPTER_DIR = os.path.dirname(cfgs[0])
import hashlib
_sha = hashlib.sha256(open(os.path.join(ADAPTER_DIR, 'adapter_model.safetensors'), 'rb')
                      .read()).hexdigest()
assert _sha.startswith(ADAPTER_SHA256), ('wrong adapter: ' + _sha[:16]
                                         + ' wanted ' + ADAPTER_SHA256)
print('adapter :', ADAPTER_DIR, 'sha', _sha[:16], '(random_v12 confirmed)')""")

md("""## 2. The special token ids, read from the tokenizer

Not hard-coded. If these do not come back as single ids the probe is wrong and nothing below
means anything.""")
code(r"""from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained(MODEL_PATH)
IDS = {}
for s in ('<|tool_call>', '<tool_call|>', '<|"|>', '<|turn>', '<turn|>'):
    ids = tok.encode(s, add_special_tokens=False)
    IDS[s] = ids
    print('%-16s -> %s' % (s, ids))
TOOL_START = IDS['<|tool_call>']
assert len(TOOL_START) == 1, 'tool-call start is not a single token; probe invalid'
TOOL_START_ID = TOOL_START[0]
print('\nwatching for token id', TOOL_START_ID)""")

md("""## 3. Build prompts the agent would actually see

Our own system prompt plus a short issue, rendered through the chat template with the tool
list declared, so a tool call is the natural continuation.""")
code(r"""import json
SYSTEM = open(glob.glob('/kaggle/input/**/system.md', recursive=True)[0],
              encoding='utf-8').read() if glob.glob('/kaggle/input/**/system.md', recursive=True) \
         else 'You fix one issue in the Python repository at /workspace.'
print('system prompt chars:', len(SYSTEM))

TOOLS = [
    {'type': 'function', 'function': {'name': 'run_command', 'description': 'Run a bash command in /workspace.',
     'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}}, 'required': ['command']}}},
    {'type': 'function', 'function': {'name': 'read_file', 'description': 'Read a file.',
     'parameters': {'type': 'object', 'properties': {'filepath': {'type': 'string'},
      'start_line': {'type': 'integer'}, 'end_line': {'type': 'integer'}}, 'required': ['filepath']}}},
]

ISSUES = [
 'Timeout is ignored when passed as a float to Client.request. '
 'Calling client.request("GET", url, timeout=1.5) raises TypeError: '
 "'float' object cannot be interpreted as an integer.",
 'Console.print does not respect the width argument when justify="center".',
]
PROMPTS = []
for iss in ISSUES:
    msgs = [{'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': iss + chr(10) + chr(10) + 'Begin with step 1.'}]
    PROMPTS.append(tok.apply_chat_template(msgs, tools=TOOLS, tokenize=False,
                                           add_generation_prompt=True))
print('prompts:', len(PROMPTS), '| first prompt tail:')
print(repr(PROMPTS[0][-400:]))""")

md("""## 4. Generate twice on the same prompts: base, then adapter

`LLM.generate` returns `output.token_ids`, which is the whole point - the decoded string cannot
distinguish a special token from the same characters as text.""")
code(r"""from vllm import LLM, SamplingParams
from vllm.lora.request import LoRARequest
import torch

# Version 1 of this probe died at 8m09s with a CUDA OOM of 20 MiB during cudagraph capture,
# then reported status RUNNING for three more hours. Two causes, both mine:
#
#   tensor_parallel_size=torch.cuda.device_count() -> the kernel was given FOUR L4s, so this
#   set TP=4 for a 4B model that loads in 3.63 GiB on one. It wasted three GPUs and, because
#   L4x4 bills double, roughly doubled the cost of every minute it ran.
#
#   gpu_memory_utilization=0.90 with cudagraph capture on top -> 14.99 GiB of KV cache was
#   claimed first, then capture wanted 4.51 GiB more and the allocator had nothing left.
#
# TP=1 because one L4 is ample. enforce_eager skips capture entirely: this probe generates a
# few hundred tokens twice, so graph capture buys nothing and was the whole failure.
print('CUDA devices visible:', torch.cuda.device_count(), '- using 1')
llm = LLM(model=MODEL_PATH, max_model_len=8192, enable_lora=True, max_lora_rank=64,
          dtype='bfloat16' if torch.cuda.is_bf16_supported() else 'auto',
          gpu_memory_utilization=0.80, enforce_eager=True,
          tensor_parallel_size=1)
sp = SamplingParams(temperature=0.2, top_p=0.95, max_tokens=320)

def run(label, lora):
    outs = llm.generate(PROMPTS, sp, lora_request=lora)
    rows = []
    for i, o in enumerate(outs):
        c = o.outputs[0]
        ids = list(c.token_ids)
        rows.append({'prompt': i, 'text': c.text, 'ids': ids,
                     'has_start_token': TOOL_START_ID in ids,
                     'has_start_text': '<|tool_call>' in c.text})
    print('=' * 72)
    print(label)
    for r in rows:
        print('  prompt %d  token %d present: %-5s   characters present: %-5s'
              % (r['prompt'], TOOL_START_ID, r['has_start_token'], r['has_start_text']))
        print('   first 24 ids:', r['ids'][:24])
        print('   text:', repr(r['text'][:260]))
    return rows

base = run('BASE MODEL (control)', None)
adpt = run('v12 ADAPTER', LoRARequest('v12', 1, ADAPTER_DIR))""")

md("""## 5. The verdict, stated against the pre-registration

The interesting case is characters present but token absent: output that looks correct in every
trace we hold while the parser never sees a tool call.""")
code(r"""def summarise(label, rows):
    tok_n = sum(r['has_start_token'] for r in rows)
    txt_n = sum(r['has_start_text'] for r in rows)
    mismatch = sum(1 for r in rows if r['has_start_text'] and not r['has_start_token'])
    print('%-14s  token id in %d/%d   characters in %d/%d   '
          'characters-without-token: %d' % (label, tok_n, len(rows), txt_n, len(rows), mismatch))
    return tok_n, txt_n, mismatch

bt, bx, bm = summarise('BASE', base)
at, ax, am = summarise('v12 ADAPTER', adpt)

print()
if bt == 0 and at == 0:
    print('PROBE INVALID: neither emitted the token. Nothing is concluded about the adapter.')
elif bt > 0 and at == 0:
    print('CAUSE FOUND: the base model emits token %d and the adapter does not.' % TOOL_START_ID)
    if am > 0:
        print('  and the adapter emits the CHARACTERS without the token, which is exactly the')
        print('  case every decoded trace is blind to. Attempt three has a target.')
elif bt > 0 and at > 0:
    print('HYPOTHESIS DEAD: both emit token %d. The delimiter is not the problem, and no GPU'
          % TOOL_START_ID)
    print('  hour should go to a retrain until some other hypothesis exists.')
else:
    print('UNEXPECTED: adapter emits the token and the base model does not. Re-read the rows.')""")

for _i, _c in enumerate(C):
    if _c.cell_type == 'code':
        try:
            compile(_c.source, '<cell %d>' % _i, 'exec')
        except SyntaxError as _e:
            raise SystemExit('cell %d does not compile: %s' % (_i, _e))

nb = nbf.v4.new_notebook(cells=C)
nb.metadata = {'kernelspec': {'name': 'python3', 'display_name': 'Python 3',
                              'language': 'python'},
               'language_info': {'name': 'python'}}
for dest in (ROOT / 'kaggle' / 'gemma4-tokprobe.ipynb',
             ROOT / 'kaggle' / 'push_tokprobe' / 'gemma4-tokprobe.ipynb'):
    dest.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, dest)
    print('wrote', dest.relative_to(ROOT))
print(len(C), 'cells')
