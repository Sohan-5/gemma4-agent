"""Regenerate kaggle/gemma4-train.ipynb - the LoRA training run.

Run from the project root: python kaggle/build_train_nb.py  (needs: pip install nbformat)

Four things the first smoke run taught us, all of them shaping this file:

* **The machine was 2x Tesla T4, not 4x L4.** T4 is Turing: no bf16. The L4 x4 allocation
  appears to come with the competition attachment, and this kernel had none because
  internet and competition data cannot both be attached. Hence the next point.
* **No PEFT, no internet.** PEFT needed a torchao upgrade from PyPI, which forced internet
  on, which cost us the competition attachment. We already proved our hand-built adapter
  tensors carry exactly PEFT's key names, so LoRA is implemented directly here - about 20
  lines - and both dependencies go. The kernel can then attach the competition data.
* **`compressed_tensors` must be installed.** The model is w4a16 compressed-tensors and
  will not load without it. It is in the wheelhouse; the first version filtered it out.
* **Only 4.0% of tokens were supervised** (0.99M of 25.0M). One target turn per window
  means paying for a 12k-token forward pass to learn from a few hundred tokens of answer.
  Every assistant turn in the window is now supervised.
"""
import nbformat as nbf
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Gemma 4 E4B: train the LoRA

Trains a rank-16 LoRA on the 2,806 next-action windows from the `gemma4-data` kernel
(25.0M tokens, 473 repositories, 35% of the budget on `edit_file`).

**Attach:** the competition data, the `gemma4-data` kernel, the wheelhouse dataset, and
the E4B model. **Internet: OFF** - see below.

### Why no PEFT

PEFT needs `torchao > 0.16` against the image's 0.10, which means a PyPI install, which
means internet on - and a kernel with internet cannot also attach the competition data.
The first smoke run, without that attachment, landed on **2x Tesla T4** rather than 4x L4.

We already verified that our hand-built adapter tensors carry exactly PEFT's key names,
so LoRA here is implemented directly against `nn.Linear`. That removes `peft` and
`torchao`, removes the need for internet, and lets the kernel attach the competition data.

### Why every assistant turn is supervised

The first run supervised only the final turn of each window: **4.0% of tokens**. We paid
for a 12,288-token forward pass to learn from a few hundred tokens of answer. Masking now
covers every assistant turn in the window, so one forward pass trains many decisions.

### What is already proven

Run v10: a zero-init adapter was discovered, served, and left the score unchanged at 3/32
(the same three tasks). The pipeline works; only the weights are new.

### The step cap is pre-committed, and every capped run saves

`STOP_AFTER` caps the optimizer steps and the adapter is saved either way, with a
checkpoint every `CKPT_EVERY` steps. Set the cap from a measured loss curve before
pushing: the Kaggle CLI has no cancel, so a running kernel cannot be stopped from here.""")

md("## 1. Settings")
code("""MODEL_NAME   = 'gemma-4-e4b-it-qat-w4a16-ct'

LORA_RANK    = 16        # proven to load and serve; 128 is the competition ceiling
LORA_ALPHA   = 32
LORA_DROPOUT = 0.05
LR           = 1e-4
EPOCHS       = 1
ACCUM        = 8         # effective batch; per-device batch is 1 at this sequence length
MAX_SEQ      = 14336     # the harness's compaction threshold
LOGIT_CHUNK  = 192       # supervised positions per head call. The logits tensor, not
                         # the sequence, is what OOMs: 192 x 262,144 fp32 is 0.20 GB
                         # whatever the window length. v4 skipped 278 of 544 windows
                         # without this, all of them >= 6,679 tokens.
WARMUP       = 20
SEED         = 0

STOP_AFTER   = 40        # hard cap on optimizer steps; 0 = run all of them. A capped run
                         # now SAVES (it used to discard, which is what made v2's OOM total).
                         #
                         # 40 is pre-committed from v2's own measured loss curve:
                         #   step  1  1.6833     step 15  0.5192     step 25  0.3834
                         #   step  5  1.5197     step 20  0.4046     step 30  0.3934
                         # Flat from ~25, so the 68 steps that N_KEEP=544 implies would pay
                         # ~2.7x past the plateau. The pre-registered question is whether the
                         # adapter ACTS at all, which a step-40 adapter answers. The cap also
                         # has to live here rather than in a decision later: the Kaggle CLI
                         # has no cancel, so a running kernel cannot be stopped from here.
                         #
                         # Sized wrongly once, expensively. STOP_AFTER=40 with ACCUM=8 is
                         # 320 windows - 59% of N_KEEP=544 - so the "smoke test" cost ~1.8 h
                         # wall / ~3.6 quota-h and then threw the adapter away, after which
                         # the full run would cost 6.0 h more. A smoke run is steps x ACCUM
                         # WINDOWS, not steps; at ~7.8k tokens/window and 389 tok/s, budget
                         # roughly 0.9 quota-min per window. 5 steps = 40 windows = ~0.3 h
                         # quota is a smoke test. 40 steps is most of a training run.
CKPT_EVERY   = 10        # save the adapter every N optimizer steps; 0 = only at the end.
                         # v2 reached step 30/40 with the loss down from 1.68 to 0.39, then
                         # OOMed on one window and saved nothing: 3.4 quota-h for a log.
SUBSET       = 0         # windows to encode; 0 = all (encoding is ~2 min for 2,725)
N_KEEP       = 544       # windows kept, stratified by action; 0 = keep everything.
                         # Smallest tier that is decisive for the ACTION_ONLY question, which
                         # is whether the adapter ACTS at all - not whether it scores.
SELECT_BY    = 'random'  # within each action class: 'random' (default) or 'density' (v11).
                         # The mix is preserved exactly at every size (measured locally over
                         # all 2,725 windows), so N_KEEP only buys coverage:
                         #        tokens     wall h   quota h (2x, measured)
                         #   544 -> 4.24M        3.0      6.0   <- this run
                         #   900 -> 7.04M        5.0     10.0
                         #  1100 -> 8.60M        6.1     12.3
                         #  2725 -> 25.0M       17.9     35.9   (over the weekly 30 h)
                         # tokens / 389 tok/s, the rate MEASURED in the v11 train run
                         # (7.23M tokens in 309.5 min = 5.16 h), then DOUBLED.
                         #
                         # The x2 is real and MEASURED: train-ao v1 printed `GPUs: 4`. This
                         # comment used to deny it on the grounds that machine_shape says
                         # NvidiaL4, a single L4. That reasoning is void - FINDINGS 54 showed
                         # machine_shape is not what gets allocated (the tokprobe asked for
                         # one L4 and was handed four), and this is the second confirmation.
                         # L4x4 bills at 2x wall clock, so every row here is 2x the wall
                         # figure. The table that doubled it was right; I "corrected" it the
                         # wrong way.
OUT          = '/kaggle/working/adapters/main_lora'
print(f'rank {LORA_RANK} | lr {LR} | accum {ACCUM} | stop_after {STOP_AFTER or "none"} | ckpt {CKPT_EVERY}')""")

md("""## 2. Install from the wheelhouse

No internet. Install **every** wheel, the way the eval notebook does, rather than a
hand-picked subset: `--no-deps` on a subset silently omits transitive dependencies, which
cost two runs here (`compressed_tensors` missing, then its own `loguru` missing). The
wheelhouse is self-contained, so installing all of it cannot be short of anything.""")
code("""import glob, os, shutil, subprocess, sys
from pathlib import Path
os.environ.update({'TRANSFORMERS_NO_TF': '1', 'TRANSFORMERS_NO_FLAX': '1',
                   'TRANSFORMERS_OFFLINE': '1',
                   'PYTORCH_CUDA_ALLOC_CONF': 'expandable_segments:True'})

cands = glob.glob('/kaggle/input/**/transformers-*.whl', recursive=True)
assert cands, ('wheelhouse not found under /kaggle/input; present: '
               + str(sorted(os.listdir('/kaggle/input'))))
WH = Path(os.path.dirname(cands[0]))
print('wheelhouse:', WH)

# Same preparation the eval notebook uses: drop cutlass, restore the local-version tag on
# cu128 wheels so pip accepts them.
tmp = Path('/tmp/wheelhouse'); tmp.mkdir(parents=True, exist_ok=True)
for w in WH.glob('*.whl'):
    if 'cutlass' in w.name.lower():
        continue
    name = w.name.replace('cu128', '+cu128') if ('cu128' in w.name and '+' not in w.name) else w.name
    t = tmp / name
    if not t.exists():
        try: os.symlink(w, t)
        except OSError: shutil.copyfile(w, t)
wheels = sorted(str(w) for w in tmp.glob('*.whl'))
print('installing', len(wheels), 'wheels')
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps',
                '--force-reinstall', *wheels], check=True)

import importlib
importlib.invalidate_caches()
import torch, transformers, compressed_tensors, loguru
print('torch', torch.__version__, '| transformers', transformers.__version__)
n_gpu = torch.cuda.device_count()
print('GPUs:', n_gpu)
for i in range(n_gpu):
    pr = torch.cuda.get_device_properties(i)
    print(f'  {i}: {pr.name}  {pr.total_memory/1e9:.0f} GB')
BF16 = torch.cuda.is_bf16_supported()
DTYPE = torch.bfloat16 if BF16 else torch.float16
print('bf16 supported:', BF16, '-> dtype', DTYPE)
if n_gpu < 4:
    print()
    print('NOTE: this machine has', n_gpu, 'GPU(s), not the 4 the scoring machine uses.')
    print('Throughput and the projection below describe THIS machine only.')""")

md("## 3. Load the windows")
code("""import json, random
# Find the data rather than hard-code a mount path: the wheelhouse lives under
# datasets/metric/..., and a kernel output under notebooks/<user>/<slug>/.
hits = glob.glob('/kaggle/input/**/train.jsonl', recursive=True)
assert hits, ('train.jsonl not found; /kaggle/input holds: '
              + str(sorted(os.listdir('/kaggle/input'))))
DATA_PATH = hits[0]
CONVERTER = os.path.dirname(glob.glob('/kaggle/input/**/convert_trajectories.py',
                                      recursive=True)[0])
print('data     :', DATA_PATH)
print('converter:', CONVERTER)

rows = [json.loads(l) for l in open(DATA_PATH, encoding='utf-8')]
N_ALL = len(rows)
random.Random(SEED).shuffle(rows)
if SUBSET:
    rows = rows[:SUBSET]
print(f'{len(rows)} of {N_ALL} windows | {sum(r["n_tokens"] for r in rows)/1e6:.1f}M tokens')

# The validation set must not be in here. Cheap to assert, catastrophic to get wrong.
DEV = {'fastapi', 'rich', 'requests', 'httpx'}
leak = {r['repo'] for r in rows if r['repo'].split('/')[-1].lower() in DEV}
assert not leak, f'dev repo in training data: {leak}'
print('verified: no dev-repo window in the training set')""")

md("""## 4. Tokenize, supervising the assistant's own tokens

Gemma 4's chat template is **not prefix-compositional**: an assistant message carrying
both `content` and `tool_calls` renders its content *after* the following tool response.
Diffing prefix renders therefore fails on 171 of 200 windows, and
`return_assistant_tokens_mask` silently returns an all-zero mask because the template has
no `{% generation %}` markers.

So we render once and find the spans in that string using the template's own markers:
inside `<|turn>model` ... `<turn|>`, minus the nested `<|tool_response>` regions. Validated
on CPU in `gemma4-maskcheck`, including a structural check that no supervised span
overlaps tool output.""")
code("""import time
from pathlib import Path
from transformers import AutoTokenizer
sys.path.insert(0, CONVERTER)   # convert_trajectories.py travels with the data
import convert_trajectories as ct

MODEL_PATH = Path(f'/kaggle/input/models/google/gemma-4/other/{MODEL_NAME}/2')
assert MODEL_PATH.exists(), f'Attach the model input: {MODEL_PATH}'
tok = AutoTokenizer.from_pretrained(str(MODEL_PATH))
TOOLS = ct.tool_schemas()

# Gemma 4 renders tool-call arguments in its own syntax - {k:<|"|>v<|"|>} - so the template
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

TURN_OPEN, TURN_CLOSE = '<|turn>model', '<turn|>'
TR_OPEN, TR_CLOSE = '<|tool_response>', '<tool_response|>'

def assistant_char_spans(text):
    # The model's own output: inside a model turn, outside any tool response.
    spans, i = [], 0
    while True:
        a = text.find(TURN_OPEN, i)
        if a < 0:
            break
        a = text.find(chr(10), a) + 1
        # The model region ends at the next turn OPENER, not at the first `<turn|>`.
        # Gemma emits `<|turn>model` once and runs consecutive assistant messages
        # together, closing each one that carries text. Stopping at the first closer
        # dropped every later turn: 9.9% coverage, supervision 2.3% against the v3
        # corpus's 22.7% (maskcheck v13, section 5c). MUST match build_mask_nb.py -
        # the gate validates that copy while the GPU spends on this one.
        b = text.find('<|turn>', a)
        if b < 0:
            b = len(text)            # window ends mid-turn: supervise to the end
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
            # `<turn|>` closers are already inside [cur, b) and stay supervised.
            spans.append((cur, min(len(text), b)))
        i = b
        if i <= a:            # no forward progress: refuse to spin
            break
    return spans

def encode(messages):
    text = tok.apply_chat_template(dictify_args(messages), tools=TOOLS, tokenize=False)
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    ids, offs = enc['input_ids'], enc['offset_mapping']
    if len(ids) > MAX_SEQ:
        return None
    spans = assistant_char_spans(text)
    if not spans:
        return None
    labels = [-100] * len(ids)
    n = 0
    for k, (cs, ce) in enumerate(offs):
        if ce > cs and any(cs < se and ce > ss for ss, se in spans):
            labels[k] = ids[k]
            n += 1
    return (ids, labels) if n else None

# Probe a row that can actually exercise all four markers, rather than whichever row the
# shuffle put first. This is the SAME brittleness that failed maskcheck v10 and that I fixed
# in build_mask_nb.py - and then did not fix in this builder's own copy, so train-ao v1 died
# on it at 4 minutes. A row whose only call is the closing submit_patch has no tool response
# by design, so the tool-response markers are legitimately absent and the assertion fires on
# its own narrowness, not on the data.
_probe_row = next((r for r in rows
                   if any(m.get('role') == 'tool' for m in r['messages'])), None)
assert _probe_row is not None, 'no row in the data contains a tool response at all'
probe = tok.apply_chat_template(dictify_args(_probe_row['messages']), tools=TOOLS, tokenize=False)
for marker in (TURN_OPEN, TURN_CLOSE, TR_OPEN, TR_CLOSE):
    assert marker in probe, f'marker missing from the rendered text: {marker}'
# Gemma 4 renders tool-call arguments in its own syntax, not JSON. If this fires, the
# template was handed a JSON string and is emitting `{{"k": "v"}}` - a surface vLLM's
# gemma4 parser never sees. See ct.dictify_args.
assert '<|"|>' in probe, 'tool-call arguments are not in Gemma 4 native syntax'
assert '{{"' not in probe, 'arguments rendered as JSON inside the template braces'

def first_action(r):
    \"\"\"The tool the supervised turn calls - the thing this window teaches.\"\"\"
    for m in r['messages'][r['n_prompt']:]:
        for c in (m.get('tool_calls') or []):
            return c['function']['name']
    return '(text only)'

examples, skipped, t0 = [], 0, time.time()
for i, r in enumerate(rows):
    e = encode(r['messages'])
    if e is None:
        skipped += 1
    else:
        examples.append((e[0], e[1], first_action(r)))
assert examples, 'nothing encoded - check the chat template'

import collections

def report(xs, label):
    tk = sum(len(i) for i, _, _ in xs)
    sp = sum(sum(1 for x in lab if x != -100) for _, lab, _ in xs)
    mix = collections.Counter(a for _, _, a in xs)
    print(f'{label}: {len(xs)} windows, {tk/1e6:.2f}M tokens, {sp/1e6:.3f}M supervised '
          f'({100.0*sp/tk:.1f}%)')
    print('   ' + '  '.join(f'{k} {v/len(xs):.0%}' for k, v in mix.most_common()))
    return tk

print(f'encoded {len(examples)}, skipped {skipped}, {time.time()-t0:.0f}s')
report(examples, 'all')

# Select STRATIFIED BY ACTION, densest within each action class.
#
# v10 sorted on supervised density alone and it was a disaster. Density is
# supervised-tokens / total-tokens, so a read_file turn - followed by up to 10,000
# characters of file contents - is low-density by construction, and a submit_patch turn sits
# at the end of a trajectory where the history is longest. Sorting by density deleted both:
# read_file went 18.4% -> 0.0% and submit_patch 13.0% -> 1.1%, while median assistant prose
# per turn rose 105 -> 886 characters. The adapter learned to narrate and never to finish,
# and in eval v11 produced a patch in 6 of 32 tasks against the baseline's 28 (McNemar
# p = 3e-06). See FINDINGS.md 13 and 14.
#
# v11 matched the action mix but still sorted by density INSIDE each class, so the verbosity
# bias survived stratification: the selected turns are the wordiest examples of each action.
# Since verbosity is the measured v11 failure mechanism (317s vs 115s, 28 calls vs 15), the
# density preference is dropped entirely and windows are sampled uniformly at random within
# each action class. SELECT_BY = 'density' restores the v11 behaviour for a paired rerun.
if N_KEEP and N_KEEP < len(examples):
    share = {k: v / len(examples)
             for k, v in collections.Counter(a for _, _, a in examples).items()}
    by_act = collections.defaultdict(list)
    for e in examples:
        by_act[e[2]].append(e)
    for v in by_act.values():
        if SELECT_BY == 'density':
            v.sort(key=lambda e: -sum(1 for x in e[1] if x != -100) / len(e[0]))
        else:
            random.Random(SEED + 1).shuffle(v)
    examples = [e for act, sh in share.items()
                for e in by_act[act][:min(round(N_KEEP * sh), len(by_act[act]))]]
    random.Random(SEED).shuffle(examples)       # selection order must not become curriculum
    tk = report(examples, 'stratified')
    print(f'projected at 389 tok/s: {tk/389/3600:.1f} h wall = {tk/389/3600*2:.1f} h quota (L4x4 bills 2x; GPUs:4 measured in train-ao v1)')""")

md("## 5. Model and adapter\nLoRA implemented directly: `base(x) + (dropout(x) @ A.T @ B.T) * alpha/r`, with `B` zero-initialised so the adapter starts as an exact no-op and training moves it away from zero. Targets are chosen by `isinstance(m, nn.Linear)` inside `language_model` - Gemma 4's vision tower uses `Gemma4ClippableLinear`, and a name-based filter would wrongly pick up 148 of those.")
code("""import math
import torch.nn as nn
from transformers import AutoModelForCausalLM

class LoRALinear(nn.Module):
    def __init__(self, base, r, alpha, dropout):
        super().__init__()
        self.base = base
        for p in self.base.parameters():
            p.requires_grad = False
        dev = next(base.parameters()).device
        self.lora_A = nn.Parameter(torch.empty(r, base.in_features, dtype=torch.float32,
                                               device=dev))
        self.lora_B = nn.Parameter(torch.zeros(base.out_features, r, dtype=torch.float32,
                                               device=dev))
        nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5))
        self.scaling = alpha / r
        self.drop = nn.Dropout(dropout)

    def forward(self, x):
        out = self.base(x)
        h = self.drop(x).to(self.lora_A.dtype)
        delta = (h @ self.lora_A.t()) @ self.lora_B.t()
        return out + (delta * self.scaling).to(out.dtype)

torch.manual_seed(SEED)
# run_compressed=False decompresses the w4a16 weights into ordinary bf16 nn.Linear layers.
# Left compressed, each Linear keeps packed weights and a custom forward that does
# `weight = self.weight` on a module that has no `.weight`, which is where the last run died.
from transformers.utils.quantization_config import CompressedTensorsConfig
model = AutoModelForCausalLM.from_pretrained(
    str(MODEL_PATH), dtype=DTYPE, device_map='auto', low_cpu_mem_usage=True,
    quantization_config=CompressedTensorsConfig(run_compressed=False))
model.config.use_cache = False

SUFFIX = ('q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj')
targets = [n for n, m in model.named_modules()
           if 'language_model' in n and isinstance(m, nn.Linear) and n.endswith(SUFFIX)]
print('target modules:', len(targets), '| e.g.', targets[0])
assert len(targets) == 258, f'expected 258 language-model projections, got {len(targets)}'

for p in model.parameters():
    p.requires_grad = False
for name in targets:
    parent = model.get_submodule(name.rsplit('.', 1)[0])
    child = name.rsplit('.', 1)[1]
    setattr(parent, child, LoRALinear(getattr(parent, child),
                                      LORA_RANK, LORA_ALPHA, LORA_DROPOUT))

trainable = [p for p in model.parameters() if p.requires_grad]
n_tr = sum(p.numel() for p in trainable)
n_all = sum(p.numel() for p in model.parameters())
print(f'trainable params: {n_tr:,} of {n_all:,} ({100.0*n_tr/n_all:.3f}%)')
assert n_tr > 0, 'nothing is trainable'
# use_reentrant=False removes the need for enable_input_require_grads: non-reentrant
# checkpointing tracks the graph itself, so inputs need not require grad.
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
print('vocab size:', model.config.get_text_config().vocab_size)""")

md("""## 6. Train

The loss is computed **only at supervised positions**. Passing `labels=` to the model
materialises logits for every token: at a 12k sequence and a ~256k vocabulary that is
`12288 x 256000 x 2 bytes` = over 6 GB for the forward pass alone, and backward needs it
again. That is what blew up on a 24 GB card.

Since only the assistant spans carry labels, we run the transformer, keep the hidden
states at those positions, and apply the LM head to those alone. The arithmetic is
identical; the tensor is several times smaller.""")
code("""from torch.optim import AdamW
from torch.optim.lr_scheduler import LambdaLR

order = list(range(len(examples))) * EPOCHS
random.Random(SEED).shuffle(order)
total_steps = STOP_AFTER if STOP_AFTER else len(order) // ACCUM
# 545 windows at accum 8 is only ~68 optimizer steps, so a fixed 20-step warmup would spend
# a third of training ramping up. Scale it, with a floor.
warm = min(WARMUP, max(5, total_steps // 10))
print(f'{total_steps} optimizer steps | warmup {warm}')
opt = AdamW(trainable, lr=LR, weight_decay=0.0)
sched = LambdaLR(opt, lambda s: min(1.0, (s + 1) / max(warm, 1)) *
                 (0.5 * (1 + math.cos(math.pi * min(1.0, s / max(total_steps, 1))))))

dev = trainable[0].device
model.train()
losses, seen_tokens, step, t0 = [], 0, 0, time.time()
oom_skipped = []

# Save mid-run, not only at the end. train-ao v2 reached step 30 of 40 - the loss had
# already fallen 1.68 -> 0.39 - then hit a CUDA OOM on one long window and exited with
# NOTHING saved, so 1.7 h wall / 3.4 quota-h bought a log and no adapter. A run that can
# only deliver by finishing is a run whose whole cost is at risk from its last window.
def save_adapter(path, note=''):
    from safetensors.torch import save_file
    os.makedirs(path, exist_ok=True)
    tensors = {}
    for name in targets:
        mod = model.get_submodule(name)
        tensors[f'base_model.model.{name}.lora_A.weight'] = mod.lora_A.detach().cpu().to(torch.bfloat16)
        tensors[f'base_model.model.{name}.lora_B.weight'] = mod.lora_B.detach().cpu().to(torch.bfloat16)
    save_file(tensors, f'{path}/adapter_model.safetensors')
    json.dump({'peft_type': 'LORA', 'task_type': 'CAUSAL_LM',
               'base_model_name_or_path': f'google/{MODEL_NAME}',
               'r': LORA_RANK, 'lora_alpha': LORA_ALPHA, 'lora_dropout': LORA_DROPOUT,
               'bias': 'none', 'target_modules': list(SUFFIX), 'fan_in_fan_out': False,
               'inference_mode': True, 'init_lora_weights': True, 'modules_to_save': None,
               'rank_pattern': {}, 'alpha_pattern': {}, 'use_dora': False,
               'use_rslora': False, 'revision': None},
              open(f'{path}/adapter_config.json', 'w'), indent=2)
    mx = max(float(v.abs().max()) for n, v in tensors.items() if 'lora_B' in n)
    print(f'  saved {path} ({len(tensors)} tensors, lora_B max abs {mx:.4g}) {note}')
    return mx

import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint as ckpt
body, head = model.model, model.lm_head        # transformer trunk and LM head

def _trunk(ids, lab):
    \"\"\"Hidden states at supervised positions, and their targets.\"\"\"
    h = body(input_ids=torch.tensor([ids], device=dev)).last_hidden_state[0]
    tgt = torch.tensor(lab, device=h.device)[1:]          # predict token i+1 from state i
    sel = (tgt != -100).nonzero(as_tuple=True)[0]
    return h[:-1].index_select(0, sel), tgt.index_select(0, sel)

def supervised_loss(ids, lab):
    \"\"\"One-shot loss. Kept only for the equivalence check: it is what OOMs.\"\"\"
    hs, y = _trunk(ids, lab)
    logits = head(hs)
    # device_map='auto' puts the last decoder layer and lm_head on different cards, so the
    # logits come back somewhere other than where the targets were built.
    return F.cross_entropy(logits.float(), y.to(logits.device)), y.numel()

def _chunk_ce(hc, yc):
    \"\"\"Summed cross-entropy for one slice of supervised positions.\"\"\"
    lg = head(hc)
    return F.cross_entropy(lg.float(), yc.to(lg.device), reduction='sum')

def supervised_backward(ids, lab, scale, chunk=None):
    \"\"\"Same loss and gradient as supervised_loss, with the logits tensor bounded.

    ONE autograd graph, one backward. Each chunk's cross-entropy runs under gradient
    checkpointing, so its `len x 262,144` logits are freed after the forward and recomputed
    during backward: peak memory is one chunk, while the gradient is the ordinary one-graph
    gradient rather than something reassembled by hand.

    The previous attempt detached the trunk output, ran a backward per chunk, and pushed the
    accumulated input gradient through the trunk in a second backward. v5's in-notebook check
    caught it: identical loss, gradient off by 2.84e-01 relative L2, on a window with 33
    supervised positions - a single chunk, so the split was the only difference.
    \"\"\"
    hs, y = _trunk(ids, lab)
    n = y.numel()
    k = chunk or LOGIT_CHUNK
    total = None
    for c in range(0, n, k):
        cl = ckpt(_chunk_ce, hs[c:c + k], y[c:c + k], use_reentrant=False)
        total = cl if total is None else total + cl
    loss = total / n
    (loss * scale).backward()
    return loss.item(), n

# Equivalence check, before the run spends anything. A chunked backward that quietly
# computed the wrong gradient costs hours and leaves a plausible-looking loss curve, so
# both paths are compared here on the real model and the real device map: identical loss,
# and identical gradient on the trainable parameters to bf16 tolerance.
#
# Three parts, all of which must pass:
#   control    - one-shot against ITSELF, dropout off, to measure the noise floor. Without
#                it v5 and v6 both read LoRA dropout (2.8e-01) as a chunking bug.
#   anchor     - one chunk against one-shot, on a window one-shot can afford. Absolute
#                correctness. v5's check used the shortest window and stopped here, so it
#                never tested the chunk loop at all.
#   boundaries - the same window at two chunk sizes. v8 tried to use one-shot as the
#                reference for a long window and the REFERENCE OOMed, 442 MiB short: it is
#                the path whose memory cliff this change removes, so it cannot be the
#                yardstick for the case that OOMs. Comparing chunked against chunked needs
#                no such tensor and tests the thing that actually varies.
GRAD_TOL = 5e-2          # a wrong gradient is O(1); the measured floor is
                         # 1.4e-02 (v7, reproduced 1.38e-02 in v8). Between them.
BOUNDARY_CHUNK = 64      # second chunk size for the boundary test
_nsup = [sum(1 for v in e[1] if v != -100) for e in examples]
_small = min(range(len(examples)), key=lambda j: _nsup[j])
# The boundary test runs the chunked path twice, so there is no one-shot cap to respect;
# pick the SHORTEST window that still crosses a boundary, for the fewest trunk
# activations. v8 died selecting the LARGEST affordable window and handing it to
# one-shot, which is the path that cannot afford it.
_cross = [j for j in range(len(examples)) if _nsup[j] > LOGIT_CHUNK]
assert _cross, ('no window has more than LOGIT_CHUNK=%d supervised positions, so the '
                'boundary test cannot exercise chunking' % LOGIT_CHUNK)
_big = min(_cross, key=lambda j: len(examples[j][0]))

def _grads():
    return [p.grad.detach().float().clone() if p.grad is not None else None
            for p in trainable]

def _reldiff(g1, g2):
    num = den = 0.0
    for a, b in zip(g1, g2):
        if a is None or b is None:
            assert a is None and b is None, 'one path produced a gradient the other did not'
            continue
        num += (a - b.to(a.device)).pow(2).sum().item()
        den += a.pow(2).sum().item()
    return (num ** 0.5) / max(den ** 0.5, 1e-12)

def _run(j, chunked):
    ids, lab = examples[j][0], examples[j][1]
    opt.zero_grad(set_to_none=True)
    if chunked:
        v, n = supervised_backward(ids, lab, 1.0)
    else:
        l, n = supervised_loss(ids, lab)
        l.backward()
        v = l.item()
        del l
    g = _grads()
    opt.zero_grad(set_to_none=True)
    torch.cuda.empty_cache()
    return v, n, g

# LoRA dropout is ON in training mode, and with lora_B zero-initialised it leaves the loss
# identical while changing the gradient - so two passes disagree for reasons that have
# nothing to do with chunking. Compare with it off, then restore.
_was_training = model.training
model.eval()
try:
    # CONTROL FIRST. The one-shot path against itself. If this is not ~0 the comparison
    # below cannot distinguish a real difference from run-to-run noise, and a PASS would
    # mean nothing. v5 and v6 both failed on 2.8e-01 with no control to say whether that
    # number was about the code at all.
    _c1 = _run(_small, False)
    _c2 = _run(_small, False)
    _ctl = _reldiff(_c1[2], _c2[2])
    print(f'control (one-shot vs itself, dropout off): {_ctl:.2e}'
          f'   loss {_c1[0]:.6f} / {_c2[0]:.6f}', flush=True)
    # The floor is nondeterministic reduction order in the backward - w4a16 base, bf16,
    # four devices - and it is real: v7 measured 1.36e-02 here with the loss bit-identical
    # both times. It only has to be comfortably under the tolerance it polices. The same
    # control with dropout ON reads 2.8e-01, which is what v5 and v6 failed on and what I
    # wrongly attributed to the chunked path.
    assert _ctl < GRAD_TOL, (
        'the one-shot path differs from ITSELF by %.2e relative L2, at or above the %.0e '
        'tolerance, so this check cannot distinguish a real difference from noise'
        % (_ctl, GRAD_TOL))
    _bar = max(GRAD_TOL, 3.0 * _ctl)
    print(f'  tolerance for the chunked comparison: {_bar:.2e}', flush=True)
    del _c1, _c2

    # ANCHOR: one chunk against one-shot, on a window one-shot can afford. Establishes
    # that the chunked path computes the right gradient at all.
    _v1, _n1, _g1 = _run(_small, False)
    _v2, _n2, _g2 = _run(_small, True)
    _rel = _reldiff(_g1, _g2)
    print(f'anchor (1 chunk vs one-shot): window {_small}, {len(examples[_small][0])} '
          f'tokens, {_n1} supervised positions')
    print(f'  loss one-shot {_v1:.6f} | chunked {_v2:.6f}')
    print(f'  gradient relative L2 difference: {_rel:.2e}', flush=True)
    assert _n1 == _n2, 'the two paths supervised different numbers of positions'
    assert abs(_v1 - _v2) < 1e-3, 'chunked loss differs from one-shot loss'
    assert _rel < _bar, ('chunked gradient differs from one-shot by %.2e relative L2, '
                         'against a %.2e bar; the chunked path is wrong, do not train on it'
                         % (_rel, _bar))
    del _g1, _g2
    torch.cuda.empty_cache()

    # BOUNDARIES: the same window at two chunk sizes. If where the boundaries fall changes
    # the gradient, the loop is wrong - and this needs no one-shot tensor, so it runs on a
    # window that would OOM the reference.
    _ids, _lab = examples[_big][0], examples[_big][1]
    opt.zero_grad(set_to_none=True)
    _b1, _m1 = supervised_backward(_ids, _lab, 1.0)
    _gb1 = _grads()
    opt.zero_grad(set_to_none=True)
    torch.cuda.empty_cache()
    _b2, _m2 = supervised_backward(_ids, _lab, 1.0, chunk=BOUNDARY_CHUNK)
    _gb2 = _grads()
    opt.zero_grad(set_to_none=True)
    _relb = _reldiff(_gb1, _gb2)
    print(f'boundaries ({LOGIT_CHUNK} vs {BOUNDARY_CHUNK} per chunk): window {_big}, '
          f'{len(_ids)} tokens, {_m1} supervised positions, '
          f'{-(-_m1 // LOGIT_CHUNK)} vs {-(-_m1 // BOUNDARY_CHUNK)} chunks')
    print(f'  loss {_b1:.6f} | {_b2:.6f}')
    print(f'  gradient relative L2 difference: {_relb:.2e}', flush=True)
    assert _m1 > LOGIT_CHUNK, 'the boundary test window does not cross a chunk boundary'
    assert abs(_b1 - _b2) < 1e-3, 'chunk size changed the loss'
    assert _relb < _bar, ('chunk size changed the gradient by %.2e relative L2 against a '
                          '%.2e bar; the chunk loop mishandles its boundaries' % (_relb, _bar))
    del _gb1, _gb2
    torch.cuda.empty_cache()
finally:
    if _was_training:
        model.train()
assert model.training, 'the model must be back in training mode before the loop'
t0 = time.time()        # the check is not training time; do not let it skew tok/s

for k, idx in enumerate(order):
    ids, lab = examples[idx][0], examples[idx][1]
    # One window must not be able to end the run. v2 died in backward asking for 5.74 GiB
    # with 4.07 GiB free on GPU 1: a single near-MAX_SEQ window, with gradient checkpointing
    # already on and expandable_segments already set. Skipping it costs one window out of
    # several hundred; letting it raise costs the entire run.
    try:
        loss_val, n_sup = supervised_backward(ids, lab, 1.0 / ACCUM)
    except torch.cuda.OutOfMemoryError:
        oom_skipped.append((idx, len(ids)))
        opt.zero_grad(set_to_none=True)
        torch.cuda.empty_cache()
        print(f'  OOM on window {idx} ({len(ids)} tokens) - skipped '
              f'({len(oom_skipped)} so far)')
        continue
    losses.append(loss_val)
    seen_tokens += len(ids)

    if (k + 1) % ACCUM == 0:
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
        step += 1
        if step == 1 or step % 5 == 0:
            el = time.time() - t0
            print(f'step {step:4d}/{total_steps}  loss {sum(losses[-40:])/len(losses[-40:]):.4f}'
                  f'  {seen_tokens/el:7.0f} tok/s  {el/60:5.1f} min', flush=True)
        # Checkpoint every CKPT_EVERY steps, so the run's value does not sit entirely on
        # its final window. A later checkpoint overwrites the earlier one; OUT is what
        # section 8 then validates, whether the loop finished or died.
        if CKPT_EVERY and step % CKPT_EVERY == 0:
            save_adapter(OUT, f'checkpoint at step {step}')
        if STOP_AFTER and step >= STOP_AFTER:
            break

elapsed = time.time() - t0
rate = seen_tokens / elapsed
print(f'\\n{step} steps, {seen_tokens/1e6:.2f}M tokens, {elapsed/60:.1f} min, {rate:.0f} tok/s')
print(f'loss: first 40 {sum(losses[:40])/min(40, len(losses)):.4f}  '
      f'last 40 {sum(losses[-40:])/len(losses[-40:]):.4f}')""")

md("## 7. Project the full run before paying for it")
code("""gpu0 = torch.cuda.get_device_properties(0).name
print(f'measured rate : {rate:.0f} tokens/sec on {n_gpu}x {gpu0}')
print(f'this run      : {seen_tokens/1e6:.2f}M tokens, {elapsed/3600:.2f} h wall, '
      f'{2*elapsed/3600:.2f} h quota')
print(f'v9 predicted  : {seen_tokens/380/3600:.2f} h wall at 380 tok/s')
print()
# What the windows we declined would have cost, so the choice stays auditable. The dense
# windows are shorter than average, so scaling this run's per-window mean would understate
# it; use the figure gemma4-maskcheck v7 measured over all 2,725.
ALL_TOKENS = 24.56e6
print(f'for reference, all {N_ALL} windows ({ALL_TOKENS/1e6:.2f}M tokens, measured on CPU): '
      f'{ALL_TOKENS*EPOCHS/rate/3600*2:.1f} h quota')
print()
print(f'windows skipped for OOM: {len(oom_skipped)}'
      + (f'  (largest {max(t for _, t in oom_skipped)} tokens)' if oom_skipped else ''))
print('stopped at the STOP_AFTER cap.' if STOP_AFTER and step >= STOP_AFTER
      else 'ran every step.')""")

md("## 8. Save the adapter\nSaved in the exact layout run v10 proved the harness discovers and serves; the key names and the non-zero `lora_B` are asserted rather than assumed.")
code("""if True:
    # The save itself lives in save_adapter(), defined before the training loop so the
    # checkpoints and this final write are the SAME code. Keeping a second copy here is
    # how five other duplicate-copy bugs in this project started.
    save_adapter(OUT, 'final')
    from safetensors.torch import load_file
    tensors = load_file(f'{OUT}/adapter_model.safetensors')
    k = sorted(tensors)[0]
    size = os.path.getsize(f'{OUT}/adapter_model.safetensors') / 1e6
    print('files  :', sorted(os.listdir(OUT)))
    print('tensors:', len(tensors), f'| {size:.1f} MB')
    print('example key:', k)
    assert len(tensors) == 516, f'expected 516 tensors (258 x A,B), got {len(tensors)}'
    assert k.startswith('base_model.model.model.language_model'), k
    # A trained lora_B must NOT be all zeros - that is the no-op we used as a plumbing
    # test, and it would score inside the noise band while looking like a null result.
    mx = max(float(v.abs().max()) for n, v in tensors.items() if 'lora_B' in n)
    print('lora_B max abs:', mx)
    assert mx > 0, 'lora_B is all zeros - training changed nothing'
    print('\\nadapter OK - matches the format verified in run v10')
""")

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
# A builder that prints "SyntaxError" and writes the file anyway is how three broken
# notebooks reached Kaggle. Fail instead of warning.
if bad:
    raise SystemExit(f'refusing to write a notebook with {bad} syntax error(s)')
# Both copies, for the reason in build_nb.py: a hand-maintained push copy is how a
# two-prompts-old value reached the kernel that actually ran (FINDINGS 25). This is the
# fourth builder in this repo to need the same fix.
for _dest in (out, ROOT / 'kaggle' / 'push_train_ao' / 'gemma4-train.ipynb'):
    _dest.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, str(_dest))
    print('wrote', _dest.relative_to(ROOT))
print(f'{len(nb.cells)} cells, 0 syntax errors')
