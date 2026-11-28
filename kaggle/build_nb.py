"""Regenerate kaggle/gemma4-agent-dev-eval.ipynb from the files in submission/.
Run from the project root: python kaggle/build_nb.py  (needs: pip install nbformat)"""
import nbformat as nbf, pathlib
import hashlib as _bh

# Six hex of the prompt's sha256, computed HERE at build time and injected into the settings
# cell as a literal. The first attempt computed it inside that cell, which runs on Kaggle
# BEFORE cell 1 creates submission/ - FileNotFoundError and one errored kernel (FINDINGS 42).
# Hash NORMALISED content: the Windows working tree stores CRLF but %%writefile lands LF on
# Kaggle, so hashing raw bytes gave 3a1eaf at build time for a prompt that hashes to c43059
# where it actually ran. The name still distinguished runs, but could not be verified against
# the committed file - an identifier that identifies and cannot be checked (FINDINGS 42).
# The hash must cover the prompts the CONDITION actually loads. It used to hash system.md
# unconditionally, so a pipeline run was filed as 'pcb9506' while running find/fix/check and
# never reading system.md at all - the FINDINGS 42 defect again, an identifier that
# misidentifies. CONDITION therefore lives here, in the builder, and is injected into the
# settings cell the same way the hash is.
CONDITION = 'full'       # 'full' | 'no_skill' | 'no_graph' | 'bare' | 'pipeline'

# Swap the single-agent system prompt WITHOUT touching submission/, which must stay at cb9506
# as the Dec 2 pick. Earlier prompt arms edited submission/prompts/system.md in place and relied
# on a revert afterwards (03bfe87); that works until a revert is forgotten, and the shipped
# prompt is the one thing here that cannot afford that. None = ship cb9506.
PROMPT_VARIANT = None    # None | 'spec' (14b3d1, FINDINGS 79b) | 'specscope' (c953d9, the
                         # FINDINGS 81 bundle that supersedes it). Each reads
                         # variants/<name>/prompts/system.md.

SYS_PROMPT_PATH = ('variants/%s/prompts/system.md' % PROMPT_VARIANT if PROMPT_VARIANT
                   else 'submission/prompts/system.md')

_norm = lambda b: b.replace(bytes([13, 10]), bytes([10]))
_prompt_files = (['variants/pipeline/prompts/find.md',
                  'variants/pipeline/prompts/fix.md',
                  'variants/pipeline/prompts/check.md']
                 if CONDITION == 'pipeline' else [SYS_PROMPT_PATH])
PROMPT_HASH_LITERAL = _bh.sha256(
    b''.join(_norm(open(f, 'rb').read()) for f in _prompt_files)).hexdigest()[:6]

ROOT = pathlib.Path(__file__).resolve().parent.parent
sub = ROOT / 'submission'
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Gemma 4 agent: dev evaluation and experiments

Runs our agent on a subset of the 129 public tasks and saves per-task results for both tracks.

**Before running:** attach the competition data, the `gemma-4-developer-agent-wheelhouse` dataset and the Gemma 4 model you pick (same inputs as the official *Getting Started* notebook). Accelerator: **GPU L4 x4**. Internet: **off**.

**Cost:** L4 x4 uses quota at 2x. E4B is fast: expect roughly 1 hour of wall time for 32 tasks, so about 2 hours of quota (31B is 2 to 3 times slower). Start with `N_TASKS = 4` to check everything works.""")

md("## 1. Settings: change these per experiment")
code("""MODEL_NAME = 'gemma-4-e4b-it-qat-w4a16-ct'   # small-model prize: e4b or e2b. Others: gemma-4-12b-it-qat-w4a16-ct, gemma-4-31b-it-qat-w4a16-ct
CONDITION  = '""" + CONDITION + """'      # set in build_nb.py, so the prompt hash matches the arm
PROMPT_VARIANT = """ + repr(PROMPT_VARIANT) + """   # set in build_nb.py; None ships cb9506
N_TASKS    = 129      # 4 for a smoke test, 32 for a real experiment, 129 for everything
CONCURRENCY = 2          # tasks run at the same time; set to 1 if you see errors
REPEAT     = 2           # bump to re-run an identical config and measure run-to-run noise.
                         # LABEL ONLY: it appears in RUN_NAME and nowhere else, so it does not
                         # re-run anything. r2 = the FINDINGS 79 replicate of v31.
USE_ADAPTER = False     # attach adapters/main_lora and declare `adapter: main_lora` on each LlmAgent
ADAPTER_KERNEL = 'gemma4-train-ao'        # the MOUNT DIRECTORY name under /kaggle/input, which
                         # is the kernel's ORIGINAL slug and does not change when Kaggle renames
                         # the kernel. Pushing the retrain renamed gemma4-train to
                         # gemma4-train-rand, but its output still mounts at
                         # /kaggle/input/gemma4-train, so the directory name no longer says which
                         # adapter is in it. Hence ADAPTER_SHA256 below: identity by content.
ADAPTER_SHA256 = 'e474397e9b1fe37f'    # first 16 hex of sha256(adapter_model.safetensors).
                         # b81116a35e567bb2 = random_v12, uniform-at-random within action class,
                         # 8.12M tokens, 2.9% supervised. ff274747e820d199 = density_v11, the
                         # densest-within-class adapter measured in FINDINGS 33 (0/8 patches).
                         # Both are rank 16 and both mount under the same directory name, so a
                         # name or rank check cannot tell them apart and a hash must.
                         # which training kernel's output to take the adapter
                         # from, by exact name. 'gemma4-train' is the v11 density-selected
                         # adapter (FINDINGS 12); 'gemma4-train-rand' is the random-within-
                         # action-class retrain (FINDINGS 31). Both stay attached so either
                         # can be evaluated without retraining, and the assert below refuses
                         # to guess between them.
EDIT_LINES = False       # replace edit_file with the edit_lines skill, which addresses
                         # lines by number so no existing text has to be reproduced.
                         # edit_file failed 177 of 395 times over the 129 dev tasks, 150 of
                         # them `old_string not found` (FINDINGS 22), and asking the model
                         # to match less text changed nothing (FINDINGS 23). This arm takes
                         # edit_file away rather than asking, because three prompt-level
                         # rules in a row have been measured inert. write_file stays as a
                         # fallback.
NO_REPRO   = False       # drop step 4 (write a repro script to /tmp and see it fail).
                         # Strategy lever 3 was never measured. In v11 the adapter followed it
                         # faithfully and wrote /tmp/reproduce_issue.py 93 times across 32
                         # tasks, producing a patch in 6 of 32 against the base model's 28
                         # (McNemar p = 3e-06). Files in /tmp never enter the patch. This flag
                         # makes that an arm instead of an argument - see FINDINGS 14.
FREQ_PENALTY = 0.0       # frequency_penalty added to configs/sampling.yaml; 0.0 = absent.
                         # CLOSED AT 0.5, AND MUST STAY 0.0 (FINDINGS 67). The penalty did
                         # reduce repeats, and broke the agent doing it: edit_file went from
                         # 7 applied of 13 to 0 applied of 38. `edit_file` matches old_string
                         # character-for-character against text the model has just read, and
                         # a frequency penalty lowers exactly those tokens BECAUSE they just
                         # appeared, so the rejected strings came back with markdown-escaped
                         # underscores, injected regex fragments and super_len -> super_Len.
                         # It fails silently as "old_string not found", and 0/8 tasks produced
                         # a patch. Generalizes: any harness that edits by exact string match
                         # should be expected to break under frequency or presence penalties.
                         # Left at 0.5 after that probe; set back here before the v5 adapter
                         # probe, where leaving it would have reproduced the collapse and been
                         # read as the adapter's failure.
                         # Targets the loop measured in FINDINGS 66: the ACTION_ONLY adapter
                         # repeats a byte-identical call on 48.5% of its calls, against 2.7%
                         # for no adapter on the same 8 tasks, and fastapi_11355 issued the
                         # same `ls -la /workspace` 74 times out of 75 calls. Decoding is one
                         # of the two candidate causes: temperature 0.2 with top_p 0.95 is
                         # near-greedy, which is where degenerate loops live, and the config
                         # carries no penalty at all. HARNESS_README section on
                         # GenerationConstraints permits frequency_penalty and presence_penalty
                         # unrestricted and forwards them to vLLM, so this is testable without
                         # retraining - checked before spending, per FINDINGS 43a.
                         #
                         # Tests DECODING only. If the loop survives a penalty, the other
                         # candidate stands: narration was partly load-bearing as progress
                         # state, and the fix is a converter change plus a retrain.
GEN_BUDGET = 'base'      # 'base' = thinking_budget 1024, max_output_tokens 4096 - what every
                         # run from v3 to v27 used. 'wide' = 4096 / 8192, the values the two
                         # most-voted public 31B notebooks ship (FINDINGS 49). This is the only
                         # config difference from them we have never varied, and the only lever
                         # whose mechanism points at the measured wall: FINDINGS 46 finds the
                         # agent on a gold-changed line in ~40 tasks per run writing the wrong
                         # replacement, and fix CONTENT is what reasoning budget could move.
# RUN_NAME carries six hex of the prompt's sha256, injected at build time: without it two arms
# with different prompts share a results directory, and v25 and a v21 repeat would both be
# 'e4b_full_n129_r1' (FINDINGS 41).
PROMPT_HASH = '""" + PROMPT_HASH_LITERAL + """'
RUN_NAME   = f'{MODEL_NAME.split("-")[2]}_{CONDITION}{("_" + PROMPT_VARIANT) if PROMPT_VARIANT else ""}{"_lora" if USE_ADAPTER else ""}{"_norepro" if NO_REPRO else ""}{"_el" if EDIT_LINES else ""}{"_gw" if GEN_BUDGET == "wide" else ""}{f"_fp{FREQ_PENALTY}" if FREQ_PENALTY else ""}_n{N_TASKS}_r{REPEAT}_p{PROMPT_HASH}'
print(RUN_NAME)""")

md("## 2. Write the submission files\nEdit the prompt or budgets here, then re-run. The same folder is zipped at the end, ready to submit.")
code("import os\nfor d in ['prompts', 'configs', 'sub_agents', 'skills/locate/scripts', 'skills/edit-lines/scripts']:\n    os.makedirs(f'/kaggle/working/submission/{d}', exist_ok=True)")
for rel in ['prompts/system.md', 'configs/sampling.yaml', 'eval_config.yaml', 'skills/locate/SKILL.md', 'skills/locate/scripts/locate.py',
            'skills/edit-lines/SKILL.md', 'skills/edit-lines/scripts/edit_lines.py']:
    code(f"%%writefile /kaggle/working/submission/{rel}\n" + ((ROOT / SYS_PROMPT_PATH) if rel == "prompts/system.md" else (sub / rel)).read_text())

# Fixed-pipeline variant (CONDITION == 'pipeline'); written always, used only by that arm.
var = ROOT / 'variants' / 'pipeline'
for rel in ['prompts/find.md', 'prompts/fix.md', 'prompts/check.md',
            'sub_agents/find.yaml', 'sub_agents/fix.yaml', 'sub_agents/check.yaml']:
    code(f"%%writefile /kaggle/working/submission/{rel}\n" + (var / rel).read_text())
code('''import glob, os, shutil
if CONDITION == 'pipeline':
    # SequentialAgent: find (read-only) -> fix (clean context) -> check (test and submit).
    agent_yaml = chr(10).join([
        'name: swe_pipeline',
        'agent_class: SequentialAgent',
        'description: Locates the issue, fixes it, then verifies and submits.',
        'sub_agents:',
        '  - config_path: sub_agents/find.yaml',
        '  - config_path: sub_agents/fix.yaml',
        '  - config_path: sub_agents/check.yaml']) + chr(10)
    open('/kaggle/working/submission/agent.yaml', 'w').write(agent_yaml)
    # every agent in a submission must declare the same base model
    for f in ('find', 'fix', 'check'):
        q = '/kaggle/working/submission/sub_agents/' + f + '.yaml'
        y = open(q).read()
        repl = 'model: ' + MODEL_NAME + ((chr(10) + 'adapter: main_lora') if USE_ADAPTER else '')
        y = chr(10).join((repl if l.startswith('model:') else l)
                         for l in y.splitlines() if not l.startswith('adapter:')) + chr(10)
        open(q, 'w').write(y)
    txt = open('/kaggle/working/submission/prompts/find.md').read()
else:
    use_skill = CONDITION in ('full', 'no_graph')
    use_graph = CONDITION in ('full', 'no_skill')
    tools = (['run_command', 'read_file']
             + ([] if EDIT_LINES else ['edit_file'])
             + ['write_file']
             + (['get_code_neighbors'] if use_graph else [])
             + ['get_status', 'submit_patch'])
    lines = ['name: swe_coder',
             'model: ' + MODEL_NAME] + (['adapter: main_lora'] if USE_ADAPTER else []) + [
             'description: Autonomous software engineer that localizes, fixes and verifies a single repository issue.',
             'instruction: !include prompts/system.md',
             'generate_content_config: !include configs/sampling.yaml']
    if use_skill:
        lines += ['skills:', '  - skills/locate']
        if EDIT_LINES:
            lines += ['  - skills/edit-lines']
    lines += ['tools:'] + ['  - ' + t for t in tools]
    agent_yaml = chr(10).join(lines) + chr(10)
    open('/kaggle/working/submission/agent.yaml', 'w').write(agent_yaml)

    # the pipeline's files must not ship in a single-agent arm
    shutil.rmtree('/kaggle/working/submission/sub_agents', ignore_errors=True)
    for extra in ('find.md', 'fix.md', 'check.md'):
        try:
            os.remove('/kaggle/working/submission/prompts/' + extra)
        except OSError:
            pass

    # Keep the prompt consistent with the tools the agent actually has.
    p = '/kaggle/working/submission/prompts/system.md'
    txt = open(p).read()
    if not use_graph:
        txt = txt.replace(' To see who calls a function, use `get_code_neighbors` with its dotted name.', '')
    if not use_skill:
        txt = txt.replace(
            'Otherwise call the `locate` skill exactly like this, putting identifiers and error text from the issue in the query:',
            'Otherwise search for identifiers and error text from the issue: `grep -rln "<identifier>" --include=*.py . | grep -v /tests/ | head -10`.')
        txt = chr(10).join(l for l in txt.splitlines()
                           if 'run_skill_script(' not in l and 'Top files' not in l)
        shutil.rmtree('/kaggle/working/submission/skills', ignore_errors=True)
    if EDIT_LINES:
        # Line-prefix again, not full-text: v13 died because prompt text with quotes in it
        # had to survive two levels of string literal.
        out, hits = [], 0
        for l in txt.splitlines():
            if l.startswith('5. EDIT'):
                l = ('5. EDIT. Replace code with the `edit-lines` skill, which addresses '
                     'lines by number so you never retype existing code: '
                     'run_skill_script(skill_name=' + chr(34) + 'edit-lines' + chr(34) +
                     ', file_path=' + chr(34) + 'scripts/edit_lines.py' + chr(34) +
                     ', positional_args=[' + chr(34) + 'fastapi/params.py' + chr(34) + ', ' +
                     chr(34) + '120' + chr(34) + ', ' + chr(34) + '124' + chr(34) + ', ' +
                     chr(34) + '    new code' + chr(92) + 'n' + chr(34) + ']). '
                     'The two numbers are the line numbers `read_file` printed, 1-indexed '
                     'and inclusive, and they replace those lines entirely. Put the leading '
                     'indentation on every line of your replacement. To insert without '
                     'deleting, pass a last line one less than the first. If it answers '
                     'REFUSED your replacement would not parse: it prints the original '
                     'lines, so fix the indentation and call it again. There is no '
                     '`edit_file` tool. If the issue asks for a new parameter or feature, '
                     'implement every part it asks for. Most fixes touch one file.')
                hits += 1
            out.append(l)
        assert hits == 1, 'EDIT_LINES: expected 1 prompt edit, made ' + str(hits)
        txt = chr(10).join(out) + chr(10)
    if NO_REPRO:
        # Matched by line prefix, not by full text. Quoting the whole of step 4 meant its
        # embedded quotes had to survive this builder's triple-quoted string as well as the
        # notebook's, and in v13 they did not: the cell died with a SyntaxError before the
        # run started. Counting the edits still catches a prompt rewrite that moves them.
        out, hits = [], 0
        for l in txt.splitlines():
            if l.startswith('4. REPRODUCE'):
                l = ('4. DO NOT REPRODUCE. You have read the code and a related test; that '
                     'is enough to edit. Do not try to run the failing case first.')
                hits += 1
            elif l.startswith('6. VERIFY.') and 'Then run' in l:
                l = '6. VERIFY. Run ' + l.split('Then run', 1)[1].strip()
                hits += 1
            elif l.startswith('- You have about 60 tool calls.'):
                l = ('- You have about 60 tool calls. Edit by call 15. After 50, call '
                     '`submit_patch` immediately.')
                hits += 1
            out.append(l)
        assert hits == 3, 'NO_REPRO: expected 3 prompt edits, made ' + str(hits)
        txt = chr(10).join(out) + chr(10)
    open(p, 'w').write(txt)

# configs/sampling.yaml: the generation-budget arm. Rewritten by line prefix with a counted
# assert, the same shape as the prompt arms above, so a renamed key fails the build instead of
# silently leaving the budget at its default and labelling the run '_gw'.
# frequency_penalty is APPENDED, not substituted: the key is absent from the base file, so a
# prefix rewrite would make 0 edits and pass silently. Asserted present afterwards by reading
# the file back, which is the only check that cannot pass on an unchanged file.
if FREQ_PENALTY:
    _sp = '/kaggle/working/submission/configs/sampling.yaml'
    _txt = open(_sp).read()
    assert 'frequency_penalty' not in _txt, 'frequency_penalty already present; refusing to double it'
    _lines = _txt.splitlines()
    _ins = next((i for i, l in enumerate(_lines) if l.startswith('thinking_config:')), len(_lines))
    _lines.insert(_ins, 'frequency_penalty: ' + repr(float(FREQ_PENALTY)))
    open(_sp, 'w').write(chr(10).join(_lines) + chr(10))
    _back = open(_sp).read()
    assert ('frequency_penalty: ' + repr(float(FREQ_PENALTY))) in _back,         'frequency_penalty did not land in sampling.yaml'
    print('sampling.yaml ->', _back)

if GEN_BUDGET == 'wide':
    _sp = '/kaggle/working/submission/configs/sampling.yaml'
    _out, _hits = [], 0
    for _l in open(_sp).read().splitlines():
        if _l.startswith('max_output_tokens:'):
            _l = 'max_output_tokens: 8192'
            _hits += 1
        elif _l.strip().startswith('thinking_budget:'):
            _l = '  thinking_budget: 4096'
            _hits += 1
        _out.append(_l)
    assert _hits == 2, 'GEN_BUDGET: expected 2 sampling edits, made ' + str(_hits)
    open(_sp, 'w').write(chr(10).join(_out) + chr(10))
    print('sampling.yaml ->', open(_sp).read())
# adapters/: mounted from a training kernel's output. Globbed rather than hard-coded - four
# fixed /kaggle/input paths have broken runs here - but selected by EXACT kernel name, not by
# a substring sort. With two training kernels attached, the old 'gemma4-train' not in q sort
# key ranked gemma4-train and gemma4-train-rand equally (the first is a substring of the
# second) and alphabetical order then silently picked the older adapter. Naming the kernel and
# asserting a single match makes a wrong mount fail loudly instead of producing a clean,
# plausible, wrong results table - the FINDINGS 25-29 lesson.
_cands = sorted(glob.glob('/kaggle/input/**/adapters/main_lora/adapter_config.json',
                          recursive=True))
if USE_ADAPTER:
    # Match the slug anywhere in the path, not directly under /input/. A kernel_sources
    # mount is '/kaggle/input/notebooks/<user>/<slug>/', so '/input/<slug>/' matches nothing
    # and eval-ao v1 failed its own identity assertion with the adapter present and correct.
    # Loosening this is safe because identity is pinned by ADAPTER_SHA256 below, on content -
    # the path was never what established which adapter this is (FINDINGS 39).
    _want = [q for q in _cands
             if ('/' + ADAPTER_KERNEL + '/') in q.replace(os.sep, '/')]
    _want = [q for q in _want if 'sample_submission' not in q]
    assert len(_want) == 1, (
        'expected exactly one adapter from kernel ' + repr(ADAPTER_KERNEL)
        + '; attached candidates: ' + repr(_cands))
    _cands = _want
    # Verify WHICH adapter this is by content. The mount directory keeps a renamed kernel's
    # original slug, so the path cannot identify it, and both adapters we have are rank 16.
    import hashlib as _hl
    _sha = _hl.sha256(open(os.path.join(os.path.dirname(_want[0]),
                                        'adapter_model.safetensors'), 'rb').read()).hexdigest()
    assert _sha.startswith(ADAPTER_SHA256), (
        'mounted adapter is not the one this run names: sha256 starts ' + _sha[:16]
        + ', expected ' + ADAPTER_SHA256 + ' (see adapters/README.md for which is which)')
    print('adapter identity verified by sha256:', _sha[:16])
ADAPTER_SRC = os.path.dirname(_cands[0]) if _cands else '(none attached)'
ADAPTER_DST = '/kaggle/working/submission/adapters/main_lora'
shutil.rmtree('/kaggle/working/submission/adapters', ignore_errors=True)
if USE_ADAPTER:
    assert _cands, ('no adapters/main_lora found; attach a training kernel. /kaggle/input: '
                    + str(sorted(os.listdir('/kaggle/input'))))
    print('adapter source:', ADAPTER_SRC)
    shutil.copytree(ADAPTER_SRC, ADAPTER_DST)
    import json as _json
    _c = _json.load(open(ADAPTER_DST + '/adapter_config.json'))
    assert _c['base_model_name_or_path'].endswith(MODEL_NAME), (_c['base_model_name_or_path'], MODEL_NAME)
    assert _c['r'] <= 128, _c['r']
    print('adapter main_lora: rank', _c['r'], sorted(os.listdir(ADAPTER_DST)))
print(agent_yaml)
print(txt)''')

md("## 3. Install the harness (from the official starter)")
code('''import glob, importlib, logging, shutil, subprocess, sys, re, json, time
from pathlib import Path
os.environ.update({
    'TRANSFORMERS_NO_TF': '1', 'TRANSFORMERS_NO_FLAX': '1', 'TRANSFORMERS_OFFLINE': '1',
    'VLLM_NO_USAGE_STATS': '1', 'VLLM_WORKER_MULTIPROC_METHOD': 'spawn',
    'VLLM_ENGINE_READY_TIMEOUT_S': '1200', 'VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS': '1',
    'NCCL_DEBUG': 'WARN', 'LITELLM_LOCAL_MODEL_COST_MAP': 'True', 'LITELLM_TELEMETRY': 'False',
    'LITELLM_LOG': 'WARNING', 'PYTORCH_CUDA_ALLOC_CONF': 'expandable_segments:True',
    'OTEL_SDK_DISABLED': 'true', 'OTEL_PYTHON_DISABLED': 'true'})
os.environ.setdefault('OPENAI_API_KEY', 'EMPTY'); os.environ.setdefault('LOCAL_API_KEY', 'EMPTY')

def quiet():
    for name in ('LiteLLM', 'LiteLLM Router', 'LiteLLM Proxy', 'litellm', 'httpx', 'httpcore',
                 'openai', 'urllib3', 'opentelemetry', 'opentelemetry.context'):
        lg = logging.getLogger(name); lg.setLevel(logging.WARNING)
        if 'litellm' in name.lower():
            lg.propagate = False; lg.handlers.clear()
quiet()

WHEELHOUSE_DIR = Path('/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse')
for pat in ('/usr/local/lib/python*/dist-packages/*cutlass*.pth', '/usr/local/lib/python*/site-packages/*cutlass*.pth'):
    for pth in glob.glob(pat):
        try: os.unlink(pth)
        except OSError: pass
tmp_whl = Path('/tmp/wheelhouse'); tmp_whl.mkdir(parents=True, exist_ok=True)
for w in WHEELHOUSE_DIR.glob('*.whl'):
    if 'cutlass' in w.name.lower(): continue
    name = w.name.replace('cu128', '+cu128') if ('cu128' in w.name and '+' not in w.name) else w.name
    t = tmp_whl / name
    if not t.exists():
        try: os.symlink(w, t)
        except OSError: shutil.copyfile(w, t)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps', '--force-reinstall',
                *sorted(str(w) for w in tmp_whl.glob('*.whl'))], check=True)
importlib.invalidate_caches(); quiet()
print('Harness installed.')''')

md("## 4. Pick tasks\nA fixed, repo-balanced subset, so every experiment uses the same tasks. That makes paired comparisons possible.")
code('''from swegemma.models import load_tasks
DATA_DIR = Path('/kaggle/input/competitions/gemma-4-developer-agent')
WORKING_DIR = Path('/kaggle/working')
TASKS_PATH = DATA_DIR / 'tasks.jsonl'
all_tasks = load_tasks(TASKS_PATH)

# Round-robin across repos in a fixed order, so the first N always means the same tasks.
by_repo = {}
for t in sorted(all_tasks, key=lambda t: t.instance_id):
    by_repo.setdefault(t.repo, []).append(t)
ordered, i = [], 0
while len(ordered) < len(all_tasks):
    for repo in sorted(by_repo):
        if i < len(by_repo[repo]):
            ordered.append(by_repo[repo][i])
    i += 1
TASKS = ordered[:N_TASKS]
print(f'{len(TASKS)} tasks:', [t.instance_id for t in TASKS])''')

md("## 5. Start the model server (takes a few minutes)")
code('''import litellm, torch
from adk_submission import VllmConfig, VllmServer, discover_adapters
from adk_submission.discovery import discover_declared_models
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
litellm.drop_params = True
AGENT_DIR = WORKING_DIR / 'submission'
declared = discover_declared_models(AGENT_DIR)
assert set(declared) == {MODEL_NAME}, declared
MODEL_PATH = Path(f'/kaggle/input/models/google/gemma-4/other/{MODEL_NAME}/2')
assert MODEL_PATH.exists(), f'Attach the model input: {MODEL_PATH}'
adapters = discover_adapters(str(AGENT_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
adapter_map = getattr(adapters, 'adapters', None) or {}
ranks = [r for a in adapter_map.values() if (r := getattr(a, 'rank', None))]
# The point of the adapter arm: discovery must actually find it, or we are testing nothing.
print('discovered adapters:', sorted(adapter_map), 'ranks', ranks)
assert bool(adapter_map) == USE_ADAPTER, (sorted(adapter_map), USE_ADAPTER)
gpus = torch.cuda.device_count()
extra = {'gemma-4-12b-it-qat-w4a16-ct': ('--hf-overrides', '{"architectures": ["Gemma4ForCausalLM"], "model_type": "gemma4"}')}
cfg = VllmConfig(model=str(MODEL_PATH), port=8000, host='127.0.0.1', tool_call_parser='gemma4',
    reasoning_parser='gemma4', max_model_len=32768,
    dtype='bfloat16' if torch.cuda.is_bf16_supported() else 'auto', gpu_memory_utilization=0.90,
    enable_auto_tool_choice=True, enable_lora=bool(adapter_map), max_loras=max(1, len(adapter_map)),
    max_lora_rank=max(ranks) if ranks else 128, scheduler_reserve_full_isl=False,
    tensor_parallel_size=4 if gpus >= 4 else (2 if gpus >= 2 else 1), startup_timeout=1200,
    extra_args=extra.get(MODEL_NAME, ()))
server = VllmServer(cfg, adapter_manifest=adapters)
server.start()
models = server.create_model_registry(aliases=[MODEL_NAME], model_prefix='openai/',
                                      api_key=os.environ['LOCAL_API_KEY'])
print('Server up:', server.base_url)''')

md("## 6. Run the agent on the tasks")
code('''import asyncio, threading, yaml, pandas as pd
from concurrent.futures import ThreadPoolExecutor
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps._configs import EventsCompactionConfig
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.evaluate import Evaluator

ev = yaml.safe_load(open(AGENT_DIR / 'eval_config.yaml'))['evaluation']
RESULTS_DIR = WORKING_DIR / 'results' / RUN_NAME
limits, gen_constraints = build_submission_limits()
eval_config = EvalConfig(
    tasks_path=TASKS_PATH, snapshots_dir=DATA_DIR / 'snapshots', results_dir=RESULTS_DIR,
    submission_dir=AGENT_DIR, models=models, sandbox='subprocess',
    timeout_seconds=int(ev.get('timeout_seconds', 300)), verification_timeout_seconds=300,
    max_time_minutes=float(ev.get('max_time_minutes', 60)), max_tool_calls=int(ev.get('max_tool_calls', 100)),
    max_turns=ev.get('max_turns'), limits=limits, generation_constraints=gen_constraints,
    adapter_manifest=adapters,
    context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
    events_compaction_config=EventsCompactionConfig(compaction_interval=15, overlap_size=2,
                                                    token_threshold=14336, event_retention_size=5),
    graph_dir=str(DATA_DIR / 'graphs'), embeddings_dir=str(DATA_DIR / 'embeddings'),
    wheels_dir=DATA_DIR / 'wheels', verbose=False)
evaluator = Evaluator(eval_config)

DIFF_FILES = re.compile(r'^\\+\\+\\+ b/(\\S+)', re.M)
def gold_files(task):
    return sorted(set(DIFF_FILES.findall(getattr(task, 'patch', '') or '')))

rows, lock = [], threading.Lock()
def run_one(idx, task):
    t0 = time.time()
    try:
        r = asyncio.run(evaluator.evaluate_task(task=task, task_index=idx, total_tasks=len(TASKS)))
        patch = (r.agent_patch or '').strip()
        row = dict(id=task.instance_id, repo=task.repo, resolved=bool(r.resolved),
                   tool_calls=r.tool_calls, seconds=round(r.duration_seconds, 1),
                   patch_chars=len(patch), patched_files=sorted(set(DIFF_FILES.findall(patch))),
                   gold_files=gold_files(task), error=None)
    except Exception as e:
        row = dict(id=task.instance_id, repo=task.repo, resolved=False, tool_calls=None,
                   seconds=round(time.time() - t0, 1), patch_chars=0, patched_files=[],
                   gold_files=gold_files(task), error=repr(e)[:300])
    row['touched_gold_file'] = bool(set(row['patched_files']) & set(row['gold_files']))
    with lock:
        rows.append(row)
        print(f"[{len(rows)}/{len(TASKS)}] {row['id']}: resolved={row['resolved']} "
              f"tools={row['tool_calls']} {row['seconds']}s {row['error'] or ''}")

t_start = time.time()
with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
    list(pool.map(lambda a: run_one(*a), enumerate(TASKS, 1)))
print(f'Done in {(time.time() - t_start) / 60:.1f} min')''')

md("## 7. Results\nThe CSV in the Output tab is what we compare across experiments.")
code('''df = pd.DataFrame(rows).sort_values('id')
df['model'], df['condition'] = MODEL_NAME, CONDITION

# Did the agent actually call the locate skill? Read it back from the traces.
def skill_calls(task_id):
    f = RESULTS_DIR / 'traces' / f'trace_{task_id}.json'
    if not f.exists():
        return -1          # -1 = unknown, so it is never confused with a real zero
    return json.loads(f.read_text()).__str__().count('run_skill_script')
df['skill_calls'] = df['id'].map(skill_calls)

# Failure decomposition: where do we actually lose tasks?
def band(r):
    if r.resolved:                       return 'resolved'
    if r.error:                          return 'harness_error'
    if r.patch_chars == 0:               return 'no_patch'
    if not r.touched_gold_file:          return 'wrong_place'
    return 'right_place_wrong_patch'
df['band'] = df.apply(band, axis=1)

df.to_csv(WORKING_DIR / f'results_{RUN_NAME}.csv', index=False)
print(f"Resolved:                {df.resolved.sum()}/{len(df)} = {df.resolved.mean():.1%}")
print(f"Patch touched gold file: {df.touched_gold_file.mean():.1%}")
print(f"Called the locate skill: {(df.skill_calls > 0).sum()}/{len(df)}  (-1 means no trace found)")
print(f"Budget: tool_calls median {df.tool_calls.median():.0f}, seconds median {df.seconds.median():.0f}")
print()
print("Failure decomposition:")
print(df.band.value_counts().to_string())
print()
print(df.groupby('repo').resolved.agg(['sum', 'count']))
df[['id', 'band', 'resolved', 'touched_gold_file', 'skill_calls', 'tool_calls', 'seconds', 'error']]''')

md("## 8. Package submission.zip\nDownload it from the Output tab and upload it on the competition's *Submit Predictions* page.")
code('''from adk_submission import validate_directory
validate_directory(AGENT_DIR, limits=limits)
zip_path = shutil.make_archive(str(WORKING_DIR / 'submission'), 'zip', root_dir=AGENT_DIR)
print('Created', zip_path)
server.stop()''')

nb.cells = C
nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}}

# Same gate the training builder has had since three broken notebooks reached Kaggle. This
# builder did not, and v13 died on a SyntaxError in a generated cell after burning startup
# quota - the one failure mode a free local check catches every time.
import ast
bad = 0
for i, c in enumerate(C):
    if c.cell_type != 'code':
        continue
    lines = c.source.splitlines()
    # Cell magics (%%writefile) are not Python at all; line magics and shell escapes are
    # dropped so the rest of the cell is still checked.
    if lines and lines[0].lstrip().startswith('%%'):
        continue
    src = chr(10).join(l for l in lines if not l.lstrip().startswith((chr(33), chr(37))))
    try:
        ast.parse(src)
    except SyntaxError as e:
        bad += 1
        print('CELL', i, 'SyntaxError:', e)
if bad:
    raise SystemExit(f'refusing to write a notebook with {bad} syntax error(s)')

# Skill frontmatter is validated by the harness with pydantic and a failure kills every
# task in the run: v17 lost all 32 to `name must be lowercase kebab-case`, from the one
# character difference between edit_lines and edit-lines. Check it here, where it is free.
import re as _re
for _sk in sorted((ROOT / 'submission' / 'skills').iterdir()):
    _md = _sk / 'SKILL.md'
    if not _md.is_file():
        raise SystemExit(f'skill {_sk.name} has no SKILL.md')
    _fm = dict(_l.split(':', 1) for _l in _md.read_text(encoding='utf-8').split('---')[1].strip().splitlines() if ':' in _l)
    _name = _fm.get('name', '').strip()
    if not _re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', _name):
        raise SystemExit(f'skill name {_name!r} is not lowercase kebab-case ({_md})')
    if _name != _sk.name:
        raise SystemExit(f'skill name {_name!r} does not match its directory {_sk.name!r}')
    print(f'skill ok: {_name}')

# Write BOTH copies. kaggle/push/ is what `kaggle kernels push` uploads, and for months it
# was a hand-copied duplicate: on Nov 16 it still carried PROMPT_HASH 3a1eaf, the CRLF-buggy
# value from two prompts ago, while kaggle/ had the current one. A build that writes one and
# not the other is the FINDINGS 25 seam - the artifact measured is not the artifact run - so
# the build owns both and they cannot drift.
# push_eval_ao/ is the ACTION_ONLY probe's own kernel (gemma4-eval-ao), kept separate so it
# cannot overwrite the baseline eval's output and so the adapter it mounts is unambiguous.
# It is a THIRD copy of the same notebook, so the build owns it for the same reason.
for _dest in (ROOT / 'kaggle' / 'gemma4-agent-dev-eval.ipynb',
              ROOT / 'kaggle' / 'push' / 'gemma4-agent-dev-eval.ipynb',
              ROOT / 'kaggle' / 'push_eval_ao' / 'gemma4-agent-dev-eval.ipynb'):
    nbf.write(nb, _dest)
    print('wrote', _dest.relative_to(ROOT))
print(len(C), 'cells, 0 syntax errors')
