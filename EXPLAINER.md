# Project explainer: how all of this works, and why

A plain-language walkthrough of everything we have built, every decision that shaped it,
and the evidence behind each one. Written for someone who knows the shape of the project
but wants the details in one place, assuming no prior background in LLMs or transformers.

Companion files: [`CLAUDE.md`](CLAUDE.md) is the live context handoff (rules, layout,
deadlines). [`FINDINGS.md`](FINDINGS.md) is the measurement log. This file explains the
*reasoning*; those two hold the *facts*. Where a number appears here, it was measured —
see FINDINGS.md for the method.

---

## 0. The one-paragraph version

We are building a program that reads a GitHub bug report and writes the code that fixes
it, automatically. The brain is **Gemma 4 E4B**, a small open model from Google. The
competition grades us on what fraction of hidden bugs our agent actually fixes, where
"fixes" means the project's own hidden tests go from failing to passing. We do not submit
Python; we submit a **configuration file** that describes an agent, and Google's harness
builds and runs it. Our job is therefore to design the agent's instructions, its tools,
its structure, and — the current frontier — a fine-tuned version of the model itself.

---

## 1. The vocabulary, in plain words

You can skip this if the terms are already comfortable.

**Language model.** A program that, given some text, predicts what text comes next. That
is genuinely all it does. "Fixing a bug" is this same next-word prediction, pointed at a
prompt that contains a bug report and a list of available tools.

**Tokens.** Models do not see letters or words; they see tokens, roughly 3–4 characters
each. `max_output_tokens: 4096` means "stop after about 3,000 words of output". Every
limit in this project is counted in tokens, and tokens are the unit of cost and time.

**Context window.** How much text the model can hold at once. Ours is **32,768 tokens**.
A large source file can eat a tenth of that in one read, which is why the agent reads
*line ranges*, not whole files.

**Transformer.** The architecture behind the model. The part that matters for us: it is
built from stacked layers, and each layer is mostly a pile of **matrix multiplications**.
Each of those multiplications has a weight matrix — a grid of numbers learned during
training. E4B has 42 such layers. When we talk about fine-tuning, we are talking about
changing those grids of numbers.

**Attention projections (`q_proj`, `k_proj`, `v_proj`, `o_proj`).** Four weight matrices
per layer that let each token look at other tokens. Q = query ("what am I looking for"),
K = key ("what do I offer"), V = value ("what I pass along"), O = output (mixes the
result back in). You do not need the mechanics; you need to know these are the matrices
LoRA attaches to.

**MLP projections (`gate_proj`, `up_proj`, `down_proj`).** Three more weight matrices per
layer, the model's "thinking" block between attention steps. These are the *biggest*
matrices, which is why most of our adapter's size sits here.

**Quantization, `w4a16`.** The official model name is `gemma-4-e4b-it-qat-w4a16-ct`. The
weights are stored at **4 bits** each instead of 16, making the model roughly four times
smaller and faster, at a small accuracy cost. `qat` means quantization-aware training —
the model was *trained* knowing it would be squeezed, so it loses less than a model
squeezed afterwards. `it` means instruction-tuned: trained to follow instructions rather
than just continue text.

**vLLM.** The serving engine that actually runs the model on GPUs. It handles batching,
memory and the HTTP API. We never call the model directly; we call vLLM.

**Tensor parallel 4.** The model's weight matrices are *sliced across* 4 GPUs so all four
work on every token together. Not four copies — one model, split four ways.

**Google ADK (Agent Development Kit).** The framework that turns our YAML description
into a running agent: it manages the conversation loop, the tool calls, and sub-agents.

**Tool call.** The model cannot run commands by itself. It emits a structured request
("call `read_file` with these arguments"), the harness executes it and feeds the result
back as text. The whole agent loop is: model emits a tool call → harness runs it →
result returns as text → model emits the next one.

**Patch / diff.** The output of the whole exercise: a text description of changed lines.
The harness produces it with `git add -N . && git diff --binary` and applies it in a
clean container to run the hidden tests.

**BM25.** A keyword-ranking formula from the 1990s search-engine world. Given a query and
a pile of documents, it scores each document. Not AI — arithmetic. We use it in `locate`.

**AST (Abstract Syntax Tree).** Python's own parse tree of source code. Using it lets us
split a file into real functions and classes with exact line numbers, instead of guessing
with regular expressions.

**LoRA (Low-Rank Adaptation).** The fine-tuning method we are pursuing. Explained
properly in section 8.

---

## 2. What the competition actually is

**The task.** 129 public practice bugs from four real Python projects (fastapi, rich,
requests, httpx) and about 120 hidden bugs from private repositories. Each gives you a
repository at a specific commit plus the text of a bug report. You must produce a patch.

**The grading.** Your patch is applied in a fresh container and the project's hidden
tests run. Pass = resolved. No partial credit. Our score is the fraction resolved.

**The lifecycle — two containers.** This design detail matters:

- **Container A** is the agent's sandbox: offline, 4 GiB RAM, 2 vCPUs, where our agent
  explores and edits.
- **Container B** is verification: fresh, the patch applied, tests run.

The agent therefore *cannot* see its real grade. It can run tests in A, but the hidden
tests live in B. This is why our prompt tells the agent to write its own reproduction
script — it is the only feedback loop it has.

**What we submit.** A `submission.zip` with `agent.yaml` at its root. No Python
entrypoint. The harness reads the YAML and builds ADK agents from it. Allowed file
extensions: `.yaml`, `.yml`, `.md`, `.txt`, `.py`, `.json`, `.safetensors`. Under 3 GiB
unpacked.

This is the single most important structural fact about the project: **we are not writing
a program, we are writing a specification.** Our leverage is in prompts, agent structure,
tool selection, budgets, and model weights — not in clever control flow.

**The budget.** 12 hours for all tasks, roughly 6 minutes each.

**Our target.** The $10,000 small-model prize, restricted to E2B or E4B. Far less crowded
than the main board — the small-model leaderboard top was 0.06 (about 3–4 tasks) in late
October, against the main board's 0.24.

---

## 3. The repository map

```
gemma4-agent/
├── CLAUDE.md             # living context: rules, deadlines, status
├── FINDINGS.md           # measurement log, with corrections
├── EXPLAINER.md          # this file
├── LICENSE               # Apache 2.0 (required by competition rule 2.5a)
├── submission/           # the graded artefact — this is what gets zipped
│   ├── agent.yaml        # generated per experiment
│   ├── eval_config.yaml  # per-task budgets
│   ├── configs/sampling.yaml
│   ├── prompts/system.md # the single most important file in the repo
│   └── skills/locate/    # SKILL.md + scripts/locate.py
├── variants/pipeline/    # the three-agent alternative structure
│   ├── prompts/{find,fix,check}.md
│   └── sub_agents/{find,fix,check}.yaml
└── kaggle/               # experiment machinery, never submitted
    ├── build_nb.py             # generates the eval notebook from submission/
    ├── build_lora_nb.py        # generates the LoRA notebook
    ├── simulate_conditions.py  # replays the notebook's config logic locally
    ├── validate_variant.py     # pre-flight checks on a built submission
    ├── locate_bench.py         # offline hit@k scoring, CPU only
    └── locate_queries.py       # query-style ablation, CPU only
```

**Why the split.** `submission/` is the product. `kaggle/` is the laboratory. Nothing in
`kaggle/` ever ships. Keeping them apart means we can be liberal with experiment code and
strict with what goes in the zip.

**Why the notebook is *generated*.** Editing a `.ipynb` by hand is miserable and
error-prone — it is JSON with source code split across string arrays. `build_nb.py` is
the source of truth and the notebook is a build artefact. Every change goes:
edit `submission/` → `python kaggle/build_nb.py` → push.

---

## 4. The submission, file by file

### 4.1 `agent.yaml` — the whole agent in fifteen lines

```yaml
name: swe_coder
model: gemma-4-e4b-it-qat-w4a16-ct
adapter: main_lora                     # only when USE_ADAPTER is on
description: Autonomous software engineer that localizes, fixes and verifies...
instruction: !include prompts/system.md
generate_content_config: !include configs/sampling.yaml
skills:
  - skills/locate
tools:
  - run_command
  - read_file
  - edit_file
  - write_file
  - get_code_neighbors
  - get_status
  - submit_patch
```

Line by line:

- **`model:`** must be one of four allowed models, and **every agent in the submission
  must declare the same one**. The harness enforces this before starting the server.
- **`!include`** is the harness's YAML extension that splices in another file. It keeps
  the prompt in Markdown where it is readable and diffable, instead of embedded in YAML.
- **`skills:`** points at a directory. More on this in 4.5.
- **`tools:`** is a whitelist — and it is **load-bearing in a way that cost us a run**.
  The harness advertises *declared tools only*. A tool not on this list does not exist as
  far as the model is concerned.

**Tool selection decisions.** Nine tools exist; we declare seven.

| Tool | Decision | Why |
| --- | --- | --- |
| `run_command` | keep | bash is the universal escape hatch; the model is good at grep |
| `read_file` | keep | line-range reads; capped at 150 lines / 10,000 chars |
| `edit_file` | keep | exact-match replacement, the primary way to change code |
| `write_file` | keep | needed for new files and for `/tmp/repro.py` |
| `get_code_neighbors` | keep | callers/callees from the AST graph; the bug is sometimes one call away |
| `get_status` | keep | free, tells the agent its remaining budget |
| `submit_patch` | keep | free, ends the task |
| `search_similar_code` | **drop** | see 10.1 — it cannot do issue→code search at all |
| `get_code_subgraph` | **drop** | rarely useful, and every extra tool is a distraction |

The last column matters more than it looks. Each declared tool consumes context in the
system prompt and gives a small model one more way to go wrong. Dropping tools is a real
intervention, not tidiness.

### 4.2 `configs/sampling.yaml` — how the model generates text

```yaml
temperature: 0.2
top_p: 0.95
max_output_tokens: 4096
thinking_config:
  thinking_budget: 1024
  include_thoughts: true
```

- **`temperature: 0.2`** controls randomness. 0 = always the single most likely next
  token; 1.0 = creative and unpredictable. Code repair wants consistency, so we sit low.
  **Important consequence:** low temperature is *nearly* deterministic, which misled us
  into thinking repeat runs would be identical. They are not — see section 9.
- **`top_p: 0.95`** is nucleus sampling: consider only the most likely tokens that
  together make up 95% of probability mass. A second, softer brake on nonsense.
- **`thinking_budget: 1024`** lets the model reason privately before answering. Gemma 4
  emits reasoning inside `<|channel>` markers that vLLM's `gemma4` reasoning parser
  strips out. We allow 1,024 tokens — enough to plan, not enough to spiral. The ceiling
  is 32,768.
- **`include_thoughts: true`** keeps the reasoning in the trace, which is what lets us
  diagnose *why* a run failed rather than just that it did.

### 4.3 `eval_config.yaml` — the budgets

```yaml
evaluation:
  max_time_minutes: 6
  max_tool_calls: 60
  max_turns: 75
  timeout_seconds: 90
```

These were raised from 5 min / 45 calls, and the file carries the reason as a comment:

> In run v5 the agent used a median of 12 calls and 102 s, but the max was 41 calls and
> 212 s — close enough to the old caps that adding a repro step would have made the
> budget bind and masked the effect we are trying to measure.

That is a **research-design decision**, not a performance tweak. If you add a step that
costs tool calls and keep the cap fixed, a null result is uninterpretable: did the step
not help, or did it simply run out of room? Raising the ceiling first makes the
comparison clean.

`timeout_seconds: 90` caps a *single* shell command. Without it, one hung test run eats
the entire six-minute task.

### 4.4 `prompts/system.md` — the most important file in the repo

Seven steps: FIND THE FILE → FIND THE CODE → CHECK THE TESTS → REPRODUCE → EDIT →
VERIFY → SUBMIT. Each line is there for a measured reason.

**Step 1 contains a literal function call:**

```
run_skill_script(skill_name="locate", file_path="scripts/locate.py",
                 positional_args=["Session.merge_environment_settings verify"])
```

This exact string is the fix for our most instructive failure. In run v3 the prompt
*described* the skill in prose, and the agent called it **0 times out of 4**. The harness
advertises declared tools, and `run_skill_script` has a signature the model has to get
exactly right. We read the real signature out of the `google-adk` wheel
(`google/adk/tools/skill_toolset.py`) and pasted a working call into the prompt. Skill
invocations went from 0/4 to **32/32**.

**"Trust the Top files list more than the exact line ranges"** encodes a measured fact:
file-level hit@10 is 78.3% but function-level is 58.1%. The tool is noticeably better at
narrowing to a file than to a function, so the prompt tells the agent exactly how much to
trust each part of the output.

**Step 4, REPRODUCE: "You must SEE IT FAIL before you edit."** The reasoning: in Container
A the agent has no access to the hidden tests, so a self-written failing script is its
only ground truth. If the script does not fail, the agent is in the wrong place.
*This step was measured and did not help* — see 9.2. It is still in the prompt because it
costs nothing at the current budget and the negative result is a paper finding.

**Step 6, "Never run bare `pytest`."** A full suite on fastapi far exceeds the 90-second
command timeout and burns the task for no information.

**Step 7, "Always submit, even if unsure. A patch can pass; no patch never does."**
Expected-value reasoning stated in a form a small model can act on. A wrong patch and no
patch score identically — zero — so there is never a reason to withhold one.

**The rules block** is mostly a list of silent failure modes:

- *No test/config edits* — the harness strips changes to `tests/`, `conftest.py`,
  `pyproject.toml`, etc. before grading. An agent that "fixes" a test has produced an
  empty patch and will never know.
- *`docs_src/` for FastAPI docs examples* — see 10.2; this is where a real bug lived.
- *Scratch in `/tmp`, never `/workspace`* — the patch is `git diff` over `/workspace`, so
  a stray scratch file becomes part of the submitted patch and can break it.
- *Pacing: "Reproduce by call 20 and edit by call 35. After 50, submit immediately."*
  Small models lose track of budgets. Concrete numbers work better than "be efficient".

### 4.5 `skills/locate/` — our deterministic search tool

A **skill** is a directory with `SKILL.md` and `scripts/`. The agent invokes a script via
`run_skill_script`, and the harness executes it **inside the task container** through
`AdkSandboxCodeExecutor`, so `/workspace` is visible to it. We confirmed that by reading
`swegemma/harness/agent_runner.py` rather than assuming.

`scripts/locate.py` is 163 lines of pure standard library — no dependencies, because the
sandbox is offline and `pip install` is forbidden.

**What it does.** Given a query, rank every function and class in the repository.

**Step 1 — build one document per definition.**

```python
for qual, node in iter_defs(tree):
    end = getattr(node, "end_lineno", node.lineno)
    body = "\n".join(lines[node.lineno - 1:end])
    name_toks = tokens(node.name) * 3 + tokens(qual) + tokens(mod)
```

`iter_defs` walks the AST and yields every function and class *including nested ones*,
with a qualified name like `Session.merge_environment_settings`. The `* 3` is a
deliberate weighting: a definition's **own name repeated three times** so that a query
naming the function outranks one that merely mentions it. Bug reports almost always name
the function.

**Step 2 — rank with BM25.**

```python
idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * d["len"] / avg)) * (1 + math.log(qf))
```

In words, this one line says three things:

1. **`idf`** — a word appearing in few definitions is informative; a word in every
   definition (`self`, `return`) is worthless. Rare words score higher.
2. **`tf * (k1+1) / (tf + k1 * ...)`** — more occurrences help, but with diminishing
   returns. Ten mentions is not ten times better than one. `k1=1.4` sets how fast the
   returns flatten.
3. **`b * d["len"] / avg`** — long definitions are penalised. Without this, a 500-line
   function wins every query by sheer surface area. `b=0.75` is the standard strength.

**Step 3 — exact-phrase bonuses.**

```python
if p in d["body"]:
    s += 8.0
if last and (d["name"].endswith("." + last) or d["name"] == last):
    s += 12.0
```

BM25 treats a query as a bag of loose words. But a bug report containing
`Session.merge_environment_settings` or a quoted error message is giving us something
much stronger than a bag of words. So exact phrases get +8 if they appear in a body, and
+12 if they *match the definition's name*. The name match is worth more because it is
near-conclusive.

**Why a deterministic tool at all?** The model already has `grep`. The bet — taken from
LogicLoc — was that structured, repeatable search beats a small model's ad-hoc
exploration. **We measured it, and the bet lost**: removing `locate` entirely changed
nothing (section 9.3). We kept it because dropping it is a one-line change available at
any time, and because the ablation is itself a paper result.

---

## 5. The pipeline variant — the architectural decision

The default agent is one model in a loop, free to do anything in any order. The
alternative, in `variants/pipeline/`, splits the job into three specialists run in fixed
order by a `SequentialAgent`:

```yaml
name: swe_pipeline
agent_class: SequentialAgent
sub_agents:
  - config_path: sub_agents/find.yaml
  - config_path: sub_agents/fix.yaml
  - config_path: sub_agents/check.yaml
```

Two lines inside the sub-agents carry the whole idea.

**The finder is deliberately crippled:**

```yaml
tools:
  - run_command
  - read_file
  - get_code_neighbors
output_key: located
```

No `edit_file`, no `write_file`, no `submit_patch`. It *cannot* edit even if it wants to.
`output_key: located` stores its final answer in session state under `{located}`.

**The fixer starts with a clean slate:**

```yaml
include_contents: none
```

This discards the finder's entire transcript. The fixer sees only the issue and
`{located}` — the conclusion, not the search.

**Why.** This is the Agentless insight. Small models degrade as context fills with their
own exploration: thirty tool results of greps and false starts crowd out the few lines
that matter. Forcing a structure means each stage sees a short, relevant context.
Enforcing it through *tool availability* rather than instructions is the key move — a
small model that is told not to edit may still edit; one with no edit tool cannot.

**Result:** 3/32 and 4/32 across two runs, statistically indistinguishable from the free
agent. See section 9.

---

## 6. The experiment machinery

Roughly half the code we have written exists to stop us fooling ourselves. That ratio is
deliberate.

### 6.1 `build_nb.py` — generate the notebook

Writes every submission file with `%%writefile`, then generates `agent.yaml` for the
chosen condition. Five conditions: `full`, `no_skill`, `no_graph`, `bare`, `pipeline`.

**A formatting gotcha worth knowing.** YAML is indentation-sensitive, and we are
generating YAML from inside an indented Python block inside a generated notebook. Early
on, the `else:` indentation leaked into the YAML and would have broken all four
single-agent arms. The fix was to stop writing YAML as a multi-line string and build it
as a list of lines:

```python
agent_yaml = chr(10).join(lines) + chr(10)
```

`chr(10)` rather than `"\n"` because the string passes through one more layer of
escaping on its way into the notebook JSON, and a literal `\n` gets unescaped one level
too many. This exact bug produced a `SyntaxError` at cell 8 on a real run.

**The condition logic keeps prompt and tools consistent.** When the skill is removed, the
prompt must also stop mentioning it:

```python
txt = chr(10).join(l for l in txt.splitlines()
                   if 'run_skill_script(' not in l and 'Top files' not in l)
shutil.rmtree('/kaggle/working/submission/skills', ignore_errors=True)
```

Otherwise the `no_skill` arm would be testing "no skill *plus* a confusing prompt",
which is two changes, not one. **Clean ablations change exactly one thing.**

### 6.2 `simulate_conditions.py` — run the config logic on the laptop

Pulls the `%%writefile` and config cells out of the notebook JSON and executes them
locally against a temp directory. The point: we can see the *real* generated
`agent.yaml` for each condition without spending a minute of GPU quota. This is what
caught the indented-YAML bug.

### 6.3 `validate_variant.py` — pre-flight checks

Walks a built submission and checks: `!include` targets resolve, every tool name is one
of the nine real ones, exactly one model is declared, skill directories are well-formed,
and every file extension is allowed:

```python
{".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
```

That last check caught a `__pycache__/*.pyc` that would have been rejected at scoring.

### 6.4 `locate_bench.py` — free offline scoring

Scores `locate` against all 129 tasks on CPU, no GPU quota. The clever part is deriving
ground truth: take the reference patch, read its changed line numbers, and map each back
to the **enclosing function** with `ast`. That turns "here is the correct diff" into
"here is the correct function", which is what a localizer can be scored against.

**Two bugs this harness taught us:**

- Our first patch parser looked for `diff --git` headers and found **zero** gold files.
  These patches use `+++ b/path` with no `diff --git` line. A parser that silently finds
  nothing is worse than one that crashes.
- Nine `requests` tasks failed to extract on Windows, which cannot create the symlinks in
  `tests/certs/`. Fixed by tolerating per-entry tar failures as long as the `.py` files
  landed.

### 6.5 The 20 GB avoidance

The competition dataset is 22.42 GB, of which `snapshots/` is **20.02 GiB** — 129
per-commit tarballs. We verified that all 129 `base_commit`s resolve inside ordinary
**blobless GitHub clones** of the four repositories, totalling **124 MB**. Same file
contents, **165× smaller**. This is why the offline benchmarks run on a laptop at all.

---

## 7. How a run actually executes

The notebook, start to finish:

1. **Settings cell** — model, condition, `N_TASKS`, `REPEAT`, `USE_ADAPTER`. These
   compose `RUN_NAME`, so results files never collide.
2. **Write the submission** — `%%writefile` for each file, then generate `agent.yaml`.
3. **Install the harness** from the wheelhouse dataset (no internet).
4. **Pick tasks** — a fixed ordering, sliced to `N_TASKS`, so every run uses *the same
   tasks*. This is what makes comparisons **paired**, which matters enormously at n=32.
5. **Start vLLM** — tensor parallel 4, `max_model_len=32768`, LoRA enabled only if an
   adapter was discovered.
6. **Run the agent** on each task through `Evaluator.evaluate_task`, two at a time.
7. **Collect results** into a CSV.

### The failure bands

The results cell classifies every task:

```python
def band(r):
    if r.resolved:              return 'resolved'
    if r.error:                 return 'harness_error'
    if r.patch_chars == 0:      return 'no_patch'
    if not r.touched_gold_file: return 'wrong_place'
    return 'right_place_wrong_patch'
```

Five lines, and the most valuable analysis code in the project. A bare resolve rate of
9.4% tells you nothing about what to fix next. This tells you whether the agent failed to
*find* the bug or failed to *fix* it — and those point at completely different levers.
It is also why we discovered the project's founding assumption was wrong.

---

## 8. LoRA: fine-tuning the model itself

### 8.1 What LoRA is

Full fine-tuning means updating all 8.6 billion weights: enormous memory, and you get a
whole new model to ship.

LoRA observes that the *change* you want to make is far simpler than the model itself. So
instead of updating a weight matrix `W` (say 2560 × 2560 — about 6.5 million numbers),
you freeze it and learn two thin matrices beside it:

```
output = W @ x  +  (B @ A) @ x
```

where `A` is `r × in` and `B` is `out × r`, with `r = 16`. Instead of 6.5 million
numbers you train about 82,000. The model's behaviour changes; the original weights never
move.

PEFT confirmed the arithmetic on the real model: **34,881,536 trainable parameters,
0.40% of 8.6B.**

Why this fits the competition: adapters are explicitly allowed (`rank ≤ 128`), the file
is small enough to ignore the 3 GiB budget, and different agents in one submission can
use *different* adapters.

### 8.2 The zero-init plumbing test

**The decision that shapes this whole section: build the adapter before having any
training data.**

The reasoning is a direct lesson from the `locate` failure. There we confirmed the skill
*existed* and assumed the agent would call it. It did not, and finding out cost two runs.
"The file is correct" and "the system uses the file" are different claims, and only the
second one matters.

So we build an adapter that is **mathematically guaranteed to do nothing**:

```python
a = torch.empty(LORA_RANK, fan_in, dtype=torch.float32)
a.uniform_(-1.0, 1.0, generator=g).mul_(1.0 / math.sqrt(fan_in))
tensors[f'base_model.model.{name}.lora_A.weight'] = a.to(torch.bfloat16)
tensors[f'base_model.model.{name}.lora_B.weight'] = torch.zeros(fan_out, LORA_RANK, dtype=torch.bfloat16)
```

`lora_B` is **all zeros**, so `B @ A = 0` and the added term vanishes. The model's output
is bit-identical to the base model.

That makes it a perfect test instrument. If serving works, the score must land inside the
noise band. **If the score moves, something in the serving path is doing something we do
not understand** — and we would want to know that *now*, not after training.

This is the general principle worth taking away: **test the plumbing with a payload whose
correct effect is known to be zero.**

Built adapter: 258 modules, 516 tensors, 69.8 MB at rank 16, `lora_B` max abs 0.0.

### 8.3 The architecture gotcha

Gemma 4 is **multimodal** — it has a vision tower as well as a language model. A
diagnostic cell printed what is actually there:

```
Linear                   language_model=True   count=258
Gemma4ClippableLinear    language_model=False  count=148
Linear                   language_model=False  count=12
```

The vision tower wraps its projections in `Gemma4ClippableLinear`, a custom class **PEFT
cannot target**. The language model uses plain `nn.Linear`. Before running that
diagnostic I had the architecture backwards and was targeting a `.linear` child that does
not exist in the language model.

The selection that works:

```python
targets = [(n, m) for n, m in base.named_modules()
           if 'language_model' in n and isinstance(m, nn.Linear) and n.endswith(tuple(TARGETS))]
```

**`isinstance`, not a name regex.** Class identity is the real property; names are a
proxy that breaks on custom subclasses. A name-based filter would have silently picked up
the 148 vision modules and produced an adapter vLLM could not load.

### 8.4 The torchao fix

PEFT 0.19.1 requires `torchao > 0.16`; the pinned Kaggle image ships 0.10.0.

torchao is PyTorch's quantization library. We use `w4a16` weights **already quantized by
Google**, so we never call torchao ourselves — it is a transitive dependency PEFT
declares but we do not exercise.

```bash
pip install --no-deps -U torchao
```

`--no-deps` is the whole trick: upgrade torchao alone and let nothing else move. Result:

```
before: torchao 0.10.0
after : torchao 0.18.0 | peft 0.19.1
torch unchanged: 2.10.0+cu128 | transformers: 5.13.1
```

torch and transformers untouched, so vLLM and `gemma4` architecture support are
unaffected. **Upgrading a transitive dependency we never call is low-risk; upgrading
torch would not have been.**

### 8.5 Naming compatibility

We verified the hand-built keys match PEFT's exactly:

```
ours : base_model.model.model.language_model.layers.0.mlp.down_proj.lora_A.weight
peft : base_model.model.model.language_model.layers.0.mlp.down_proj.lora_A.weight
identical naming: True
```

So a trained PEFT adapter drops straight into the submission with no renaming, and the
dependency-free builder remains a fallback *known* to produce a loadable file.

### 8.6 Serving the adapter — verified (run v10)

Adding LoRA to the eval run needed three things:

**The files must reach an offline kernel.** The eval kernel has no internet, so we attach
the `gemma4-lora` kernel as a `kernel_source`; its output mounts at
`/kaggle/input/gemma4-lora/`. This is also the route a trained adapter will take.

**The declaration.** `adapter: main_lora` on every `LlmAgent` — the root agent in
single-agent conditions, all three sub-agents in the pipeline.

**The assertions that make it a test rather than a vibe check:**

```python
assert _c['base_model_name_or_path'].endswith(MODEL_NAME)
assert bool(adapter_map) == USE_ADAPTER, (sorted(adapter_map), USE_ADAPTER)
```

The second is the important one. Without it, a silently-empty `adapter_map` produces a
completely normal-looking run that proves nothing — exactly how the `locate` skill fooled
us. **An experiment needs an assertion that fails when the treatment was not applied.**

`USE_ADAPTER = False` removes both the YAML line and the directory, so the two arms stay
comparable.

**Result (Oct 29).** Discovery and serving confirmed in the log — `discovered adapters:
['main_lora'] ranks [16]` — and the score came back **3/32, the same three tasks** that
resolve in nearly every run, sitting on the pooled mean of 3.2 ± 0.45. A no-op adapter
produced no change, which is exactly the correct outcome. The LoRA path is now proven
end to end: build → discover → serve → unchanged behaviour. See FINDINGS.md section 7.

---

## 9. What we have actually measured

### 9.1 The offline localizer

| level | hit@1 | hit@3 | hit@10 |
| --- | --- | --- | --- |
| file | 40.3% | 60.5% | 78.3% |
| function | 26.4% | 40.3% | 58.1% |

Per-repo function hit@3: requests 9/13, httpx 1/1, fastapi 25/67, rich 17/48. The skill
was tuned on three `requests` issues and is strongest exactly there, weakest on the two
repos holding 89% of the data. **Small-sample tuning flattered it** — a lesson about
where you tune versus where you are graded.

### 9.2 The live runs

| run | config | resolved | gold-file | right place, wrong patch |
| --- | --- | --- | --- | --- |
| v5 | full | 3/32 | 21 | 19 |
| v6 | full + repro | 3/32 | 18 | 16 |
| v7 | no_skill | 3/32 | 19 | 16 |
| v8 | pipeline | 3/32 | 19 | 17 |
| v9 | pipeline, repeat | 4/32 | 14 | 11 |
| | **mean (sd)** | **3.2 (0.45)** | **18.2 (2.59)** | **15.8 (2.95)** |

### 9.3 The founding assumption was wrong

The project started from "search is the bottleneck for small models", inherited from
papers using different models and harnesses. The failure decomposition says otherwise:
**`right_place_wrong_patch` is the largest band in all five runs.** The agent reaches the
correct file roughly two thirds of the time and then writes a patch that fails.

Finding the bug is not the bottleneck. Fixing it is.

That single result redirected the entire strategy: away from retrieval work (levers 3 and
5, both since measured as null) and toward changing the model itself (LoRA).

### 9.4 The noise floor — the most important result

v8 and v9 were **the identical configuration run twice**. They disagree on:

- **3 of 32** tasks for `resolved`
- **11 of 32** for `touched_gold_file`
- **17 of 32** for the failure band

More than half the tasks land in a different failure category between two runs of the
same thing. At a ~10% resolve rate the binomial standard error on 32 tasks is **5.3
percentage points**, so a difference under roughly **11 pp — about 3.4 tasks — cannot be
distinguished from noise.**

Only 5 distinct tasks have ever resolved. Two solve every time, one solves 4 times in 5,
and two solved exactly once each — **those two are coin flips, not capabilities.**

**What this invalidated.** FINDINGS.md carries a dated correction at the top. An earlier
version claimed scaffold changes produced "zero task-level variation" and read v6 and v7
as clean negative results. That was over-confident. The correct statement is that four
scaffold variants and one exact repeat all fall inside a band we cannot resolve at n=32.
The apparent stability across v5–v7 was **luck**; v9 shows the resolved set moves on its
own.

**What survived.** The *direction* of the failure decomposition. Right-place-wrong-patch
is the largest band in all five runs (11 to 19 of 32). That the bottleneck is patch
quality rather than search survives the noise; the precise share does not.

**The methodological consequence**, now a standing rule: any future comparison needs all
129 tasks, several repeats per arm, or both. Single 32-task runs detect only very large
effects.

This is why running the identical configuration twice was worth the quota. Without v9 we
would still believe four clean negative results that were never clean.

---

## 10. Research decisions and the evidence behind them

### 10.1 Dropping `search_similar_code`

The received wisdom was "the embeddings are broken", from other entrants running larger
models. We checked it ourselves against the real `.npz` files:

| repo | raw mean cosine | after soft-ZCA |
| --- | --- | --- |
| fastapi | 0.760 (p99 1.000) | 0.012 (p90 0.209) |
| requests | 0.864 (p99 0.999) | 0.012 (p90 0.339) |
| rich | 0.900 (p99 0.999) | 0.007 (p90 0.385) |

**What this means in plain terms.** Cosine similarity runs 0 (unrelated) to 1 (identical).
A mean of 0.76–0.90 means *everything looks similar to everything*. The p99 at ~1.000
means the top 1% of pairs are indistinguishable. A search tool whose scores are all
roughly equal cannot rank.

But "broken" turned out to be the wrong word. The vectors are squeezed into a narrow cone
— **anisotropic** — and that is reversible. Subtracting the mean alone drops similarity to
0.018–0.131; **soft-ZCA whitening** (rescaling the dimensions so the cloud is round)
reaches 0.007–0.012, in about a second of CPU. The information was there; the geometry
hid it.

**The decisive reason to drop the tool is different and model-independent.** Per
`HARNESS_README.md` 6.3, the sandbox has no live embedding server, so
`search_similar_code` takes a **symbol name**, not free text. It cannot do issue→code
search *at all* — only code-to-similar-code expansion once you already have a candidate.
No amount of embedding repair changes that.

**The lesson, and it is the one I would most want kept:** the original decision was right
for the wrong reason. Had we trusted the inherited claim, we would have "known" something
false and missed the real constraint. The repaired embeddings are now a *paper arm* —
testable value in the sponsor's own resources that others wrote off.

### 10.2 The `docs_src` bug

`locate`'s `SKIP_DIRS` excluded `docs_src/` as documentation. In FastAPI, `docs_src/`
holds **runnable example code** — and **34 gold files across 15 dev tasks** live there.
Three of those tasks were unwinnable before the fix. Google's own baseline prompt
independently tells the agent to edit code under `docs_src/`.

A one-line exclusion made 12% of the dev set unreachable. The comment now reads:

```python
# NOT docs_src: fastapi's gold patches live there (34 gold files / 15 dev tasks).
```

**Lesson:** heuristics that *exclude* data deserve more scrutiny than heuristics that
rank it. A ranking mistake costs you position; an exclusion costs you the task entirely,
and silently.

### 10.3 Query tuning is a dead end

Five query styles — raw problem statement, first 600 characters, code identifiers only,
code + prose, code weighted ×3 — all land within 4 points at hit@3. Paired McNemar
against raw: the best is +5/−2 tasks, exact **p = 0.45**.

More decisively: an **oracle** picking the best style per task would still reach only
46.5% hit@3, and **38.0% of tasks are missed by every style at hit@10**. The ceiling is in
the ranking method, not the query.

**Why the oracle number matters.** It bounds the entire approach. There is no point
tuning queries when the best conceivable query selection still fails more than half the
time. Computing a ceiling before optimising is cheap and saves enormous effort.

### 10.4 Dataset facts that shaped the design

- 129 tasks: fastapi 67, rich 48, requests 13, **httpx 1**. Badly unbalanced, so
  repo-balanced subsets are impossible.
- **`hints_text` is empty in all 129 tasks** — killed a planned lever outright.
- **0 of 129 gold patches touch test paths**, confirming the no-test-edits rule.
- **91 of 129 touch exactly one file** — which is why the prompt says "most fixes touch
  one file". A small model that wanders across files is almost certainly wrong.
- Gold patches use `+++ b/path` with no `diff --git` lines.

---

## 11. The statistics, in plain words

**Paired comparison.** Always run both conditions on *the same tasks*. Then you can ask
"which tasks changed", not just "which score is higher". At n=32 this is the difference
between a usable experiment and noise.

**McNemar's test.** The right test for paired yes/no outcomes. It ignores tasks that
behaved the same in both arms and looks only at the disagreements: how many did A fix
that B did not, and vice versa. Our reproduce-first result was **+0/−0, p = 1.000** —
not merely the same count, but *the same three tasks*.

**p-value.** The probability of seeing a difference this large if there were no real
effect. p = 0.45 means "this pattern happens by chance about half the time" — no
evidence of anything.

**Standard error.** How much a measurement bounces around from pure randomness. At a 10%
rate on 32 tasks, SE = 5.3 pp. At 129 tasks it falls to 2.6 pp — better, still large
against the effects we are chasing.

**Power.** Whether your experiment *could* detect an effect if one existed. Ours could
not: an effect under ~3.4 tasks was invisible at n=32. **An underpowered null result is
not evidence of no effect — it is an absence of evidence.** Confusing the two is the
mistake FINDINGS.md's correction notice exists to record.

---

## 12. Mistakes, and what each taught

These are in the document because the lessons generalise.

| What happened | Lesson |
| --- | --- |
| Agent never called `locate` (0/4 in v3) | Describing a tool is not providing it. Read the real signature; paste a literal call. |
| Grepped per-task `.log` files that were **0 bytes** and concluded from them | Check your evidence source is non-empty before reasoning from it. |
| Patch parser looked for `diff --git`, found 0 gold files | A parser that silently finds nothing is worse than one that crashes. |
| `docs_src` in `SKIP_DIRS` | Exclusions fail silently and cost whole tasks. |
| Indented YAML heredoc would have broken 4 arms | Generated config needs a local simulator, not inspection. |
| `.pyc` in the submission | Automate the rules; a validator is cheaper than a rejected submission. |
| Targeted `.linear` — had the architecture backwards | Print what is actually there before selecting on it. |
| Triple-quote nesting silently produced a **no-op push** (a wasted version) | A command that "succeeds" without doing anything is the worst failure mode. |
| Committed two 66 MB `.safetensors` | Gitignore build artefacts before generating them. |
| Treated the 30 h quota as a project pot, not weekly | Verify resource assumptions; this one changed the entire plan's shape. |
| Put our 9.4% next to the 0.06 leaderboard score | Different test sets are not comparable. |
| Claimed "zero task-level variation" before measuring the noise floor | Measure the noise floor before interpreting *any* difference. |

The thread running through most of these: **a thing that appears to work is not the same
as a thing that works, and the gap is always found by checking rather than reasoning.**

---

## 13. Where the project stands

**Done.** A complete E4B submission; the `locate` skill benchmarked offline; five live
32-task runs; the failure decomposition; the noise floor; the embedding measurement; the
LoRA mechanism proven end to end; a private repo with Apache 2.0.

**Adapter serving: verified (Oct 29).** `full` condition, 32 tasks, zero-init adapter.
Discovered and served; 3/32 resolved, the same three tasks as always. A no-op adapter
changed nothing, as it must. The remaining LoRA risk is now entirely in the training
data, not the mechanism.

**Next.**

1. Pick training data and verify its licence against competition rules 2.6 (publicly
   available, free to all participants) and 2.5 (OSI-licensable).
2. Convert trajectories to this harness's tool names: `bash` → `run_command`,
   `str_replace_editor` → `read_file`/`edit_file`, ending in `submit_patch`.
3. Train the LoRA. **Never on the 129 dev tasks** — those are the validation set.
4. Evaluate on all 129 tasks, twice. 32-task runs cannot detect the effect.

**The honest status of the evidence.** Every claim we hold rests on underpowered n=32
runs. A 129-task baseline is the paper's missing anchor.

**Why LoRA is the remaining bet.** Three of the five ranked levers are measured and none
moved the score: sharpen `locate`, reproduce-first, and the retrieval tool itself. The
failures are patch-quality failures *in the right file* — a capability gap, not an
instruction gap. Prompts cannot close a capability gap; training is the tool that can.

---

## 14. Quick reference

| Term | One line |
| --- | --- |
| Token | ~3–4 characters; the unit of every budget |
| Context window | 32,768 tokens here — everything the model sees at once |
| `w4a16` | weights at 4 bits, activations at 16 |
| `qat` | quantization-aware training: trained knowing it would be squeezed |
| `it` | instruction-tuned |
| vLLM | the engine that serves the model over HTTP |
| Tensor parallel 4 | one model sliced across 4 GPUs |
| ADK | Google's framework; turns our YAML into a running agent |
| LoRA | two thin matrices beside a frozen one; 0.40% of params trained |
| rank (`r`) | the thinness; 16 here, 128 is the cap |
| `lora_A` / `lora_B` | the two matrices; `B` starts at zero so the adapter starts as a no-op |
| BM25 | keyword ranking: rare words count more, long documents penalised |
| AST | Python's parse tree; gives real function boundaries |
| hit@k | was the right answer in the top k |
| McNemar | the paired test for yes/no outcomes |
| Paired | both conditions on the same tasks |
| Noise floor | how much the score moves when nothing changed: 3.2 ± 0.45 here |
| Band | our failure classes: resolved / wrong place / right place wrong patch / no patch |

### Commands

```bash
# rebuild the eval notebook after changing submission/
python kaggle/build_nb.py

# check a condition's generated config locally, no GPU
python kaggle/simulate_conditions.py full /tmp/sim && python kaggle/validate_variant.py /tmp/sim

# try locate on any Python repo
python3 -I submission/skills/locate/scripts/locate.py --root /path/to/repo "identifiers or 'error text'"

# push and run on Kaggle
kaggle kernels push -p kaggle/push
kaggle kernels status sohanw23/gemma4-agent-dev-eval
```
