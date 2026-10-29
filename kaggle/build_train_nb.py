"""Regenerate kaggle/gemma4-train.ipynb - the LoRA training run.

Run from the project root: python kaggle/build_train_nb.py  (needs: pip install nbformat)

Design notes that are not obvious from the code:

* The adapter format is already proven. Run v10 showed `discover_adapters` finds a rank-16
  adapter and vLLM serves it, with the score unchanged by a zero-init no-op. So this
  notebook only has to produce the same file shape with trained numbers in it.
* PEFT works on the pinned image after `pip install --no-deps -U torchao` (0.10 -> 0.18).
  torchao is a transitive dependency we never call; torch and transformers stay put.
* Loss is masked to the **target turn only**. The history is context, not something to
  imitate - training on it would teach the model to reproduce tool output it will be given.
* SMOKE first. The quota estimate for this run is arithmetic, not a measurement, and
  `device_map='auto'` is pipeline-parallel, so four L4s give roughly one L4's throughput.
  The smoke pass measures tokens/sec and projects the real run before it is launched.
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Gemma 4 E4B: train the LoRA

Trains a rank-16 LoRA on the 2,806 next-action windows built by the `gemma4-data` kernel
(25.0M tokens, 473 repositories, 35% of the budget on `edit_file`).

**GPU L4 x4, internet ON.** Attach: the `gemma4-data` kernel output, the
`gemma-4-developer-agent-wheelhouse` dataset, and the E4B model.

### Why this is the lever

Five live 32-task runs moved nothing: two prompts, with and without the `locate` skill,
two budget settings, and a three-agent pipeline all land on 3.2 resolved (sd 0.45). The
failure decomposition says why - `right_place_wrong_patch` is the largest band in every
run. The agent reaches the correct file and writes a fix that fails. That is a capability
gap, and prompts do not close capability gaps.

### What is already proven

Run v10: a zero-init adapter was discovered, served, and left the score unchanged at 3/32
(the same three tasks). The adapter pipeline works end to end, so the only new thing here
is the weights.

### Run SMOKE first

`SMOKE_STEPS` trains a few dozen steps, measures tokens/sec and projects the full run.
The published quota figure for this run is arithmetic from FLOP counts, not a measured
rate - and `device_map='auto'` is pipeline-parallel, so four L4s behave much like one.
Do not start the full run until the projection is in front of you.""")

md("## 1. Settings")
code("""MODEL_NAME   = 'gemma-4-e4b-it-qat-w4a16-ct'

LORA_RANK    = 16        # proven to load and serve; 128 is the competition ceiling
LORA_ALPHA   = 32
LORA_DROPOUT = 0.05
LR           = 1e-4
EPOCHS       = 1
ACCUM        = 8         # effective batch; per-device batch is 1 at this sequence length
MAX_SEQ      = 14336     # the harness's compaction threshold
WARMUP       = 20
SEED         = 0

SMOKE_STEPS  = 30        # 0 = full run. Leave non-zero until you have seen the projection.
SUBSET       = 0         # 0 = all windows
OUT          = '/kaggle/working/adapters/main_lora'
print(f'rank {LORA_RANK} | lr {LR} | accum {ACCUM} | smoke {SMOKE_STEPS or "off"}')""")

md("## 2. Install\n`transformers` from the wheelhouse (PyPI does not know `gemma4`), then PEFT. The only blocker is `torchao 0.10` against PEFT's `>0.16`; we never call torchao, so `--no-deps` upgrades it alone and leaves torch and transformers untouched.")
code("""import glob, os, subprocess, sys
cands = glob.glob('/kaggle/input/**/transformers-*.whl', recursive=True)
assert cands, ('wheelhouse not found under /kaggle/input; present: '
               + str(sorted(os.listdir('/kaggle/input'))))
WH = os.path.dirname(cands[0])
whl = [w for w in glob.glob(WH + '/*.whl')
       if os.path.basename(w).split('-')[0] in ('transformers', 'tokenizers', 'safetensors')]
print('wheelhouse:', WH)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps'] + whl, check=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps', '-U', 'torchao'], check=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps', 'peft'], check=True)

import torch, transformers, peft, torchao
print('torch', torch.__version__, '| transformers', transformers.__version__)
print('peft', peft.__version__, '| torchao', torchao.__version__)
n_gpu = torch.cuda.device_count()
print('GPUs:', n_gpu)
for i in range(n_gpu):
    pr = torch.cuda.get_device_properties(i)
    print(f'  {i}: {pr.name}  {pr.total_memory/1e9:.0f} GB')
if n_gpu < 4:
    print()
    print('NOTE: this machine has', n_gpu, 'GPU(s), not the 4 the scoring machine uses.')
    print('Throughput and the projection below describe THIS machine only.')
""")

md("## 3. Load the windows")
code("""import json, random
# Find the data rather than hard-code a mount path. This is the third time an assumed
# /kaggle/input path has been wrong: the wheelhouse mounts under datasets/metric/..., and
# a kernel output does not land where its slug suggests.
hits = glob.glob('/kaggle/input/**/train.jsonl', recursive=True)
assert hits, ('train.jsonl not found; /kaggle/input holds: '
              + str(sorted(os.listdir('/kaggle/input'))))
DATA_PATH = hits[0]
CONVERTER = os.path.dirname(glob.glob('/kaggle/input/**/convert_trajectories.py',
                                      recursive=True)[0])
print('data     :', DATA_PATH)
print('converter:', CONVERTER)
rows = [json.loads(l) for l in open(DATA_PATH, encoding='utf-8')]
random.Random(SEED).shuffle(rows)
if SUBSET:
    rows = rows[:SUBSET]
print(f'{len(rows)} windows | {sum(r["n_tokens"] for r in rows)/1e6:.1f}M tokens')

import collections
acts = collections.Counter(c['function']['name']
                           for r in rows for c in r['messages'][-1].get('tool_calls', []))
print('target actions:', dict(acts))
print('distinct repos:', len({r['repo'] for r in rows}))
# The validation set must not be in here. Cheap to assert, catastrophic to get wrong.
DEV = {'fastapi', 'rich', 'requests', 'httpx'}
leak = {r['repo'] for r in rows if r['repo'].split('/')[-1].lower() in DEV}
assert not leak, f'dev repo in training data: {leak}'
print('verified: no dev-repo window in the training set')""")

md("## 4. Tokenize, masking everything but the target turn\nThe history is context to condition on, not text to imitate: training on it would teach the model to produce tool output that the harness supplies.")
code("""from pathlib import Path
from transformers import AutoTokenizer
sys.path.insert(0, CONVERTER)   # convert_trajectories.py travels with the data
import convert_trajectories as ct

MODEL_PATH = Path(f'/kaggle/input/models/google/gemma-4/other/{MODEL_NAME}/2')
assert MODEL_PATH.exists(), f'Attach the model input: {MODEL_PATH}'
tok = AutoTokenizer.from_pretrained(str(MODEL_PATH))
TOOLS = ct.tool_schemas()

def encode(messages):
    \"\"\"Return (input_ids, labels) with labels = -100 everywhere except the last turn.\"\"\"
    prompt = tok.apply_chat_template(messages[:-1], tools=TOOLS, tokenize=False,
                                     add_generation_prompt=True)
    full   = tok.apply_chat_template(messages, tools=TOOLS, tokenize=False)
    if not full.startswith(prompt):
        return None                       # template did not compose; skip rather than guess
    ids  = tok(full,   add_special_tokens=False)['input_ids']
    pids = tok(prompt, add_special_tokens=False)['input_ids']
    if len(ids) > MAX_SEQ or len(pids) >= len(ids):
        return None
    labels = [-100] * len(pids) + ids[len(pids):]
    return ids, labels

examples, skipped = [], 0
for r in rows:
    e = encode(r['messages'])
    if e is None:
        skipped += 1
        continue
    examples.append(e)
print(f'encoded {len(examples)}, skipped {skipped}')
assert examples, 'nothing encoded - check the chat template'
sup = sum(sum(1 for x in lab if x != -100) for _, lab in examples)
tot = sum(len(i) for i, _ in examples)
print(f'{tot/1e6:.1f}M tokens, {sup/1e6:.2f}M supervised ({100.0*sup/tot:.1f}%)')
print('\\n--- one target turn, decoded ---')
i, lab = examples[0]
print(tok.decode([t for t in lab if t != -100])[:500])""")

md("## 5. Model and adapter\nTargets are selected by `isinstance(m, nn.Linear)` inside `language_model`. Gemma 4's vision tower uses `Gemma4ClippableLinear`, which PEFT cannot wrap - a name-based filter would silently pick up 148 of those and produce an adapter vLLM cannot load.")
code("""import torch.nn as nn
from transformers import AutoModelForCausalLM
from peft import LoraConfig, get_peft_model

torch.manual_seed(SEED)
base = AutoModelForCausalLM.from_pretrained(
    str(MODEL_PATH), torch_dtype=torch.bfloat16, device_map='auto', low_cpu_mem_usage=True)
base.config.use_cache = False

SUFFIX = ('q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj')
targets = [n for n, m in base.named_modules()
           if 'language_model' in n and isinstance(m, nn.Linear) and n.endswith(SUFFIX)]
print('target modules:', len(targets), '| e.g.', targets[0])
assert len(targets) == 258, f'expected 258 language-model projections, got {len(targets)}'

model = get_peft_model(base, LoraConfig(
    r=LORA_RANK, lora_alpha=LORA_ALPHA, lora_dropout=LORA_DROPOUT, bias='none',
    task_type='CAUSAL_LM', target_modules=targets))
model.print_trainable_parameters()
model.gradient_checkpointing_enable()
model.enable_input_require_grads()""")

md("## 6. Train\nOne example per step at this sequence length, with gradient accumulation for an effective batch of 8. Timing is printed so the smoke run can project the full pass.")
code("""import math, time
from torch.optim import AdamW
from torch.optim.lr_scheduler import LambdaLR

order = list(range(len(examples))) * EPOCHS
random.Random(SEED).shuffle(order)
total_steps = len(order) // ACCUM if not SMOKE_STEPS else SMOKE_STEPS
opt = AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=0.0)
sched = LambdaLR(opt, lambda s: min(1.0, (s + 1) / max(WARMUP, 1)) *
                 (0.5 * (1 + math.cos(math.pi * min(1.0, s / max(total_steps, 1))))))

dev = next(p.device for p in model.parameters() if p.requires_grad)
model.train()
losses, seen_tokens, step, t0 = [], 0, 0, time.time()

for k, idx in enumerate(order):
    ids, lab = examples[idx]
    ids_t = torch.tensor([ids], device=dev)
    lab_t = torch.tensor([lab], device=dev)
    out = model(input_ids=ids_t, labels=lab_t)
    (out.loss / ACCUM).backward()
    losses.append(out.loss.item())
    seen_tokens += len(ids)

    if (k + 1) % ACCUM == 0:
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
        step += 1
        if step % 5 == 0 or step == 1:
            el = time.time() - t0
            print(f'step {step:4d}/{total_steps}  loss {sum(losses[-40:])/len(losses[-40:]):.4f}  '
                  f'{seen_tokens/el:7.0f} tok/s  {el/60:5.1f} min', flush=True)
        if SMOKE_STEPS and step >= SMOKE_STEPS:
            break

elapsed = time.time() - t0
rate = seen_tokens / elapsed
print(f'\\n{step} steps, {seen_tokens/1e6:.2f}M tokens, {elapsed/60:.1f} min, {rate:.0f} tok/s')""")

md("## 7. Project the full run before paying for it")
code("""full_tokens = sum(len(i) for i, _ in examples) * EPOCHS
hours = full_tokens / rate / 3600
print(f'measured rate      : {rate:.0f} tokens/sec')
print(f'full run           : {full_tokens/1e6:.1f}M tokens')
print(f'projected wall time: {hours:.1f} h')
print(f'projected quota    : {2*hours:.1f} h   (L4x4 bills at 2x)')
print()
if SMOKE_STEPS:
    print('This was a SMOKE run - no adapter worth keeping.')
    print('Set SMOKE_STEPS = 0 to train for real, after checking the projection above')
    print('against the quota left this week.')
else:
    print('Full run complete.')""")

md("## 8. Save the adapter\nSaved in the layout run v10 proved the harness discovers and serves; the key names are asserted against it rather than assumed.")
code("""if not SMOKE_STEPS:
    os.makedirs(OUT, exist_ok=True)
    model.save_pretrained(OUT, safe_serialization=True)
    from safetensors.torch import load_file
    t = load_file(f'{OUT}/adapter_model.safetensors')
    cfg = json.load(open(f'{OUT}/adapter_config.json'))
    print('files :', sorted(os.listdir(OUT)))
    print('tensors:', len(t), '|', os.path.getsize(f'{OUT}/adapter_model.safetensors')/1e6, 'MB')
    print('rank  :', cfg['r'])
    k = sorted(t)[0]
    print('example key:', k)
    assert len(t) == 516, f'expected 516 tensors (258 modules x A,B), got {len(t)}'
    assert k.startswith('base_model.model.model.language_model'), k
    assert k.endswith('.weight') and '.default.' not in k, k
    assert cfg['r'] <= 128, cfg['r']
    # A trained lora_B must NOT be all zeros - that was the no-op we used as a plumbing test.
    b = [v for n, v in t.items() if 'lora_B' in n]
    mx = max(float(v.abs().max()) for v in b)
    print('lora_B max abs:', mx)
    assert mx > 0, 'lora_B is all zeros - this adapter would be a no-op'
    print('\\nadapter OK - matches the format verified in run v10')
else:
    print('smoke run: nothing saved')""")

nb = nbf.v4.new_notebook()
nb.cells = C
nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}}
out = ROOT / 'kaggle' / 'gemma4-train.ipynb'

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
