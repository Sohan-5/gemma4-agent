"""Generate kaggle/gemma4-lora.ipynb - the LoRA plumbing test.

Creates a zero-initialised (no-op) LoRA adapter for the chosen Gemma model and
checks that the harness can discover, load and serve it. A no-op adapter is the
point: if the mechanism works, behaviour must be IDENTICAL to running without one.
Any difference means the adapter is not being applied the way we think.

This is the same lesson as the `locate` skill - verify the mechanism before
building a strategy on it.
"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
cells = []
def md(t): cells.append({"cell_type": "markdown", "metadata": {}, "source": t.splitlines(True)})
def code(t): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None,
                           "outputs": [], "source": t.splitlines(True)})

md("""# Gemma 4 LoRA: plumbing test

Builds a **zero-initialised** LoRA adapter and verifies the harness loads it.

A freshly initialised PEFT LoRA has `lora_B = 0`, so `B @ A = 0` and the adapter is a
mathematical no-op. That is exactly what we want for a plumbing test: if adapter loading
works, the agent must behave the same as with no adapter at all. If behaviour changes,
something is wrong - wrong tensor names, wrong base model, or silent fallback.

Needs **internet ON** (to install peft) and a GPU. This notebook does not train.""")

code("""MODEL_NAME = 'gemma-4-e4b-it-qat-w4a16-ct'
LORA_RANK  = 16
TARGETS    = ['q_proj','k_proj','v_proj','o_proj','gate_proj','up_proj','down_proj']
MODEL_DIR  = f'/kaggle/input/models/google/gemma-4/other/{MODEL_NAME}/2'
OUT        = '/kaggle/working/adapters/main_lora'
print(MODEL_NAME, 'rank', LORA_RANK)""")

md("""## 1. Install the wheelhouse transformers

PyPI's `transformers` does not recognise the `gemma4` architecture - only the
wheelhouse build (5.13.1) does.

We deliberately do **not** install `peft`: its current release requires
`torchao > 0.16` and this image ships 0.10. A zero-init LoRA is just two tensors per
target module, so we build it directly and keep the dependency surface at zero.""")
code("""import subprocess, sys, glob, os
# The wheelhouse mounts at different paths depending on how it is attached, so find it.
cands = glob.glob('/kaggle/input/**/transformers-*.whl', recursive=True)
assert cands, 'wheelhouse not found under /kaggle/input - check the dataset is attached'
WH = os.path.dirname(cands[0])
print('wheelhouse:', WH)
need = []
for pat in ('transformers-*.whl', 'tokenizers-*.whl', 'safetensors-*.whl', 'compressed_tensors-*.whl'):
    need += glob.glob(f'{WH}/{pat}')
print('installing:', [os.path.basename(w) for w in need])
assert need, 'no wheels matched'
subprocess.run([sys.executable,'-m','pip','install','-q','--no-deps','--force-reinstall',*need], check=True)
import importlib; importlib.invalidate_caches()
import torch, transformers
print('transformers', transformers.__version__, '| torch', torch.__version__)""")

md("## 2. Inspect the base model\nConfirm the paths and hidden size before building anything.")
code("""import json, os, glob
cfg = json.load(open(os.path.join(MODEL_DIR,'config.json')))
print('model_type :', cfg.get('model_type'))
print('keys       :', sorted(cfg)[:12])
txt = cfg.get('text_config', cfg)
print('hidden_size:', txt.get('hidden_size'), '| layers:', txt.get('num_hidden_layers'))
print('files      :', sorted(os.path.basename(p) for p in glob.glob(MODEL_DIR+'/*'))[:12])""")

md("""## 3a. Inspect the module tree

Gemma 4 wraps its projections in `Gemma4ClippableLinear`, which PEFT does not accept,
and the same `q_proj` names also exist in the vision tower (768-dim). So before
targeting anything, look at what is actually there.""")
code("""import torch, collections
from transformers import AutoConfig, AutoModelForCausalLM

cfg = AutoConfig.from_pretrained(MODEL_DIR, trust_remote_code=True)
if hasattr(cfg, 'quantization_config'):
    del cfg.quantization_config          # shapes only; no weights are loaded
with torch.device('meta'):
    base = AutoModelForCausalLM.from_config(cfg, trust_remote_code=True)

kinds = collections.Counter()
for n, m in base.named_modules():
    if n.endswith(tuple(TARGETS)):
        kinds[(type(m).__name__, 'language_model' in n)] += 1
print('modules whose name ends in a target projection:')
for (cls, is_lm), c in kinds.most_common():
    print(f'   {cls:28s} language_model={is_lm!s:5s} count={c}')

print()
print('example language-model attention module tree:')
for n, m in base.named_modules():
    if n.endswith('language_model.layers.0.self_attn.q_proj'):
        print('  ', n, '->', type(m).__name__)
        for cn, cm in m.named_children():
            print('      child:', cn, '->', type(cm).__name__, getattr(cm, 'in_features', ''), getattr(cm, 'out_features', ''))
        break""")

md("""## 3b. Build the zero-init adapter directly

For each target `nn.Linear` with shape (out, in) we emit two tensors:

- `lora_A` of shape `(r, in)` - small random values, as PEFT initialises it
- `lora_B` of shape `(out, r)` - **all zeros**

Because `B @ A = 0`, the adapter contributes nothing: the model must behave exactly as
if no adapter were loaded. Key names follow the official sample adapter exactly, which
is what vLLM matches on.""")
code("""import torch, torch.nn as nn, os, json, math
from safetensors.torch import save_file

targets = [(n, m) for n, m in base.named_modules()
           if 'language_model' in n and isinstance(m, nn.Linear) and n.endswith(tuple(TARGETS))]
assert targets, 'no target modules matched - check the module tree printed above'
print('targeting', len(targets), 'modules, e.g.', targets[0][0])

g = torch.Generator().manual_seed(0)
tensors = {}
for name, mod in targets:
    fan_in, fan_out = mod.in_features, mod.out_features
    a = torch.empty(LORA_RANK, fan_in, dtype=torch.float32)
    a.uniform_(-1.0, 1.0, generator=g).mul_(1.0 / math.sqrt(fan_in))   # Kaiming-ish, as PEFT does
    tensors[f'base_model.model.{name}.lora_A.weight'] = a.to(torch.bfloat16)
    tensors[f'base_model.model.{name}.lora_B.weight'] = torch.zeros(fan_out, LORA_RANK, dtype=torch.bfloat16)

OUT = '/kaggle/working/adapters/main_lora'
os.makedirs(OUT, exist_ok=True)
save_file(tensors, os.path.join(OUT, 'adapter_model.safetensors'))

json.dump({
    'peft_type': 'LORA', 'task_type': 'CAUSAL_LM',
    'base_model_name_or_path': f'google/{MODEL_NAME}',
    'r': LORA_RANK, 'lora_alpha': LORA_RANK * 2, 'lora_dropout': 0.0,
    'bias': 'none', 'target_modules': TARGETS,
    'fan_in_fan_out': False, 'inference_mode': True, 'init_lora_weights': True,
    'modules_to_save': None, 'rank_pattern': {}, 'alpha_pattern': {},
    'use_dora': False, 'use_rslora': False, 'revision': None,
}, open(os.path.join(OUT, 'adapter_config.json'), 'w'), indent=2)

print('tensors:', len(tensors))
print('size: %.1f MB' % (os.path.getsize(os.path.join(OUT,'adapter_model.safetensors')) / 1e6))
print('example key:', sorted(tensors)[0])""")

md("""## 4. Check the adapter against the official sample

The sample submission's adapters use keys like
`base_model.model.model.language_model.layers.0.self_attn.q_proj.lora_A.weight`.
If ours do not match that shape, vLLM will not apply them.""")
code("""import glob, json, struct, os
p = '/kaggle/working/adapters/main_lora/adapter_model.safetensors'
with open(p,'rb') as f:
    n = struct.unpack('<Q', f.read(8))[0]
    head = json.loads(f.read(n))
keys = sorted(k for k in head if k != '__metadata__')
print('tensors:', len(keys), '| file: %.1f MB' % (os.path.getsize(p)/1e6))
for k in keys[:4]:
    print('  ', k, head[k]['dtype'], head[k]['shape'])
import collections
print('zero-init check (lora_B should be all zeros): see next cell')
cfgp = os.path.join(os.path.dirname(p),'adapter_config.json')
print(json.dumps({k:v for k,v in json.load(open(cfgp)).items()
                  if k in ('r','lora_alpha','target_modules','peft_type','base_model_name_or_path')}, indent=2))""")

code("""from safetensors import safe_open
import torch
with safe_open(p, framework='pt') as f:
    b = [k for k in f.keys() if 'lora_B' in k][:3]
    for k in b:
        t = f.get_tensor(k)
        print(k.split('.')[-3:], 'max abs =', float(t.abs().max()))
print('All zero means the adapter is a true no-op, as intended.')""")

md("""## 5. Package a submission that uses it

`adapter: main_lora` on the root agent. Everything else is identical to the
current submission, so any behavioural difference is the adapter's doing.""")
code("""import shutil, os
SUB = '/kaggle/working/submission'
os.makedirs(SUB, exist_ok=True)
# copy the adapter in
dst = os.path.join(SUB,'adapters','main_lora')
os.makedirs(os.path.dirname(dst), exist_ok=True)
src = os.path.dirname(p)
shutil.rmtree(dst, ignore_errors=True); shutil.copytree(src, dst)
print(sorted(os.listdir(dst)))
total = sum(os.path.getsize(os.path.join(r,f)) for r,_,fs in os.walk(SUB) for f in fs)
print('unpacked submission: %.1f MB (limit 3072 MB)' % (total/2**20))""")

md("""## 6. What to check next

Run the dev-eval notebook with this `adapters/` folder and `adapter: main_lora` in
`agent.yaml`. Because the adapter is zero-initialised:

- the run **must complete** (adapter discovered and served), and
- results should match the no-adapter baseline within the noise band we measured
  (resolved 3.2 +/- 0.45 on 32 tasks).

If the run fails, the LoRA path is broken and no amount of training data would help.
If it succeeds, the mechanism is proven and only the data question remains.""")

md("""## 7. Can we use PEFT for training? (torchao upgrade test)

The adapter above was built by hand, which is fine for a no-op. **Training** wants PEFT.
PEFT 0.19.1 installs cleanly here; the only blocker was `torchao 0.10` in the image
against PEFT's `> 0.16` requirement - and we never use torchao quantization at all.

Upgrade `torchao` alone, with `--no-deps` so it cannot drag in a different torch or
transformers, then try the real PEFT path.""")
code("import subprocess, sys, importlib\ndef ver(pkg):\n    out = subprocess.run([sys.executable,'-m','pip','show',pkg], capture_output=True, text=True).stdout\n    return next((l.split(': ',1)[1] for l in out.splitlines() if l.startswith('Version')), 'absent')\nprint('before: torchao', ver('torchao'))\nsubprocess.run([sys.executable,'-m','pip','install','-q','--no-deps','-U','torchao'], check=True)\nsubprocess.run([sys.executable,'-m','pip','install','-q','--no-deps','peft'], check=True)\nimportlib.invalidate_caches()\nimport torch, transformers\nprint('after : torchao', ver('torchao'), '| peft', ver('peft'))\nprint('torch unchanged:', torch.__version__, '| transformers:', transformers.__version__)")
code('# Run in a subprocess so the torchao upgrade is definitely picked up.\nimport subprocess, sys, json\nscript = (\n "import torch, torch.nn as nn, json, sys\\n"\n "from transformers import AutoConfig, AutoModelForCausalLM\\n"\n "from peft import LoraConfig, get_peft_model\\n"\n "import peft, torchao\\n"\n "MODEL_DIR, RANK, TARGETS = sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3])\\n"\n "cfg = AutoConfig.from_pretrained(MODEL_DIR, trust_remote_code=True)\\n"\n "if hasattr(cfg, \'quantization_config\'): del cfg.quantization_config\\n"\n "with torch.device(\'meta\'):\\n"\n "    base = AutoModelForCausalLM.from_config(cfg, trust_remote_code=True)\\n"\n "base = base.to_empty(device=\'cpu\')\\n"\n "targets = [n for n, m in base.named_modules()\\n"\n "           if \'language_model\' in n and isinstance(m, nn.Linear) and n.endswith(tuple(TARGETS))]\\n"\n "lc = LoraConfig(r=RANK, lora_alpha=RANK*2, lora_dropout=0.0, bias=\'none\',\\n"\n "                task_type=\'CAUSAL_LM\', target_modules=targets)\\n"\n "pm = get_peft_model(base, lc)\\n"\n "pm.print_trainable_parameters()\\n"\n "keys = sorted(k for k, _ in pm.named_parameters() if \'lora_\' in k)\\n"\n "print(\'PEFT_OK\', peft.__version__, torchao.__version__, len(keys))\\n"\n "print(\'PEFT_KEY\', keys[0])\\n")\nr = subprocess.run([sys.executable, \'-c\', script, MODEL_DIR, str(LORA_RANK), json.dumps(TARGETS)],\n                   capture_output=True, text=True)\nprint(r.stdout[-1500:])\nif r.returncode:\n    print(\'--- STDERR tail ---\'); print(r.stderr[-1500:])\nPEFT_USABLE = \'PEFT_OK\' in r.stdout\nprint(\'PEFT USABLE:\', PEFT_USABLE)')

md("""## 8. Does PEFT agree with our hand-built naming?

If PEFT produces the same tensor names we wrote by hand, a trained PEFT adapter drops
straight into the submission with no renaming.""")
code("ours = sorted(tensors)[0]\nprint('ours :', ours)\npk = [l.split('PEFT_KEY ', 1)[1] for l in r.stdout.splitlines() if l.startswith('PEFT_KEY')]\nif pk:\n    k = pk[0].replace('.default.weight', '.weight')\n    print('peft :', k)\n    print('identical naming:', k == ours)\nelse:\n    print('PEFT path unavailable - the hand-built adapter stands, and training would')\n    print('move to the default Kaggle image instead.')")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
      "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = ROOT / "kaggle" / "gemma4-lora.ipynb"
out.write_text(json.dumps(nb, indent=1), encoding="utf-8")
print(len(cells), "cells ->", out)
