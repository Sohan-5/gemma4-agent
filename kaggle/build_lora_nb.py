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

md("## 1. Install peft")
code("""import subprocess, sys
subprocess.run([sys.executable,'-m','pip','install','-q','peft'], check=True)
import peft, torch, transformers
print('peft', peft.__version__, '| transformers', transformers.__version__, '| torch', torch.__version__)""")

md("## 2. Inspect the base model\nConfirm the paths and hidden size before building anything.")
code("""import json, os, glob
cfg = json.load(open(os.path.join(MODEL_DIR,'config.json')))
print('model_type :', cfg.get('model_type'))
print('keys       :', sorted(cfg)[:12])
txt = cfg.get('text_config', cfg)
print('hidden_size:', txt.get('hidden_size'), '| layers:', txt.get('num_hidden_layers'))
print('files      :', sorted(os.path.basename(p) for p in glob.glob(MODEL_DIR+'/*'))[:12])""")

md("""## 3. Build the zero-init adapter

We load the model on CPU in low precision only to attach PEFT and save the adapter;
no training happens, so this is cheap.""")
code("""import torch, os
from transformers import AutoModelForCausalLM
from peft import LoraConfig, get_peft_model

model = AutoModelForCausalLM.from_pretrained(
    MODEL_DIR, dtype=torch.bfloat16, device_map='cpu', trust_remote_code=True)
lc = LoraConfig(r=LORA_RANK, lora_alpha=LORA_RANK*2, lora_dropout=0.0,
                bias='none', task_type='CAUSAL_LM', target_modules=TARGETS)
peft_model = get_peft_model(model, lc)
peft_model.print_trainable_parameters()
os.makedirs(OUT, exist_ok=True)
peft_model.save_pretrained('/kaggle/working/adapters', selected_adapters=None)
print(sorted(os.listdir(OUT)) if os.path.isdir(OUT) else sorted(os.listdir('/kaggle/working/adapters')))""")

md("""## 4. Check the adapter against the official sample

The sample submission's adapters use keys like
`base_model.model.model.language_model.layers.0.self_attn.q_proj.lora_A.weight`.
If ours do not match that shape, vLLM will not apply them.""")
code("""import glob, json, struct, os
p = glob.glob('/kaggle/working/adapters/**/adapter_model.safetensors', recursive=True)[0]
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

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
      "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = ROOT / "kaggle" / "gemma4-lora.ipynb"
out.write_text(json.dumps(nb, indent=1), encoding="utf-8")
print(len(cells), "cells ->", out)
