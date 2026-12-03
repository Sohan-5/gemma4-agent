# Gemma 4 Developer Agent — measured findings

Running log of what we have **measured**, with method and caveats. Estimates are
labelled as estimates. Nothing here is copied from other entrants without being
re-checked.

Target: the $10,000 small-model prize (Gemma 4 E4B) plus a paper-track paper.

> **CORRECTION (Oct 26).** An earlier version of this file claimed that scaffold changes
> produced "zero task-level variation" and treated v6 and v7 as clean negative results.
> Run v9 - an identical repeat of v8 - shows that claim was wrong. The noise floor on
> 32 tasks is large enough that none of the scaffold comparisons could have detected a
> realistic effect. The runs are still reported below, but they should be read as
> "no effect detectable at this sample size", not "no effect".


---

## 1. Offline `locate` benchmark (CPU only, no GPU quota)

Scored the `locate` skill against all 129 public dev tasks. Gold functions are derived
from each reference patch by mapping diff hunk line numbers back to the enclosing
definition with `ast`. Reproduce with `kaggle/locate_bench.py`.

| level | hit@1 | hit@3 | hit@10 |
| --- | --- | --- | --- |
| file | 40.3% | 60.5% | 78.3% |
| function | 26.4% | 40.3% | 58.1% |

Per-repo function hit@3: requests 9/13, httpx 1/1, fastapi 25/67, rich 17/48.
The skill was originally tuned on 3 `requests` issues and is strongest there; the two
repos holding 89% of the dev set are its weakest. Small-sample tuning flattered it.

**Query tuning is a dead end (negative result).** Five query styles (raw problem
statement, first 600 chars, code identifiers only, code+prose, code weighted x3) all
land within 4 points at hit@3. Paired McNemar vs raw: the best is code+head at
+5/-2 tasks, exact p = 0.45. An oracle picking the best style per task would still
only reach 46.5% hit@3, and 38.0% of tasks are missed by every style at hit@10.
The ceiling is in the ranking method, not the query. Reproduce with
`kaggle/locate_queries.py`.

**Where tasks are lost offline:** gold file in top 10 but gold function not, 20.2%;
gold file not in top 10 at all, 21.7%; gold patch creates a brand-new file, 11 tasks
(`locate` cannot rank what does not exist); problem statement names a `.py` path
outright, 10.1%.

**Bug found and fixed:** `locate`'s `SKIP_DIRS` excluded `docs_src/`, where 34 gold
files across 15 dev tasks live (3 of them previously unwinnable). Google's own baseline
prompt independently tells the agent to edit code under `docs_src/`.

---

## 2. Live runs on Kaggle (E4B, 4x L4)

### Run v3 — 4 tasks, condition `full`

Plumbing check. 4/4 produced a patch, 2/4 touched the gold file, 0 resolved, no errors.

**The agent never called the `locate` skill — 0 invocations in all 4 traces.** It used
`run_command` + grep instead. Cause: the harness advertises *declared tools only*, and
our prompt described the skill in prose without naming the function or its arguments.

Method note: the per-task `.log` files are 0 bytes; an early check over them proved
nothing. The trace JSONs are the real evidence.

### Run v5 — 32 tasks, condition `full`

Fix: read the exact signature out of the `google-adk` wheel
(`google/adk/tools/skill_toolset.py`) and put a literal call in the prompt:

```
run_skill_script(skill_name="locate", file_path="scripts/locate.py",
                 positional_args=["<identifiers and error text>"])
```

Also verified from `swegemma/harness/agent_runner.py` that scripts execute inside the
task container via `AdkSandboxCodeExecutor(sandbox=context.sandbox, ...)`, so
`/workspace` is visible to the script.

| metric | value |
| --- | --- |
| skill invoked | **32/32 tasks** (20 called it 3x, 11 once, 1 seven times) |
| resolved | 3/32 = 9.4% |
| patch touched gold file | 21/32 = 65.6% |
| harness errors | 0 |
| tool calls | median 12, max 41 (cap 45) |
| seconds | median 102, max 212 (cap 300) |

Per repo (resolved / gold-file): rich 1/7 of 11, fastapi 1/5 of 10, requests 1/8 of 10,
httpx 0/1 of 1.

**Failure decomposition — the main result so far:**

| band | count | share |
| --- | --- | --- |
| right place, wrong patch | 19 | **59.4%** |
| wrong place | 7 | 21.9% |
| resolved | 3 | 9.4% |
| no patch | 3 | 9.4% |

**Finding the bug is not the bottleneck; fixing it is.** The agent reaches the correct
file in two thirds of tasks and then writes a patch that fails. This contradicts the
premise the project was built on ("search is the bottleneck for small models"), which
was inherited from papers using different models and harnesses.

Budget is heavily under-used: median 12 of 45 tool calls and 102 of 300 seconds, so
roughly 3x headroom is idle.

**Not yet attributable.** v5 ran one condition only. The 9.4% cannot be credited to
`locate`, the prompt, or the budgets without an ablation. The `no_skill` arm on the same
32 tasks is the experiment that answers it.

### Run v6 — 32 tasks, condition `full`, reproduce-first prompt (NEGATIVE RESULT)

Added a REPRODUCE step: write `/tmp/repro.py`, run it, and see it fail before editing;
re-run it after editing. Budgets raised to 6 min / 60 calls so the cap would not bind.
Same 32 tasks as v5, so the comparison is paired.

| metric | v5 baseline | v6 reproduce-first |
| --- | --- | --- |
| resolved | 3/32 (9.4%) | 3/32 (9.4%) |
| patch touched gold file | 21 | 18 |
| right place, wrong patch | 19 | 16 |
| wrong place | 7 | 9 |
| no patch | 3 | 4 |
| tool calls (median / max) | 12 / 41 | 13 / 28 |

Paired McNemar on resolved: **0 gained, 0 lost, p = 1.000**. Not merely the same count -
the *same three tasks* resolved in both runs. Nothing moved.

**The agent complied.** 32/32 traces write `/tmp/repro.py` and mention the repro;
`write_file` calls rose from 1 (v5) to 27 (v6). So this is not an instruction-following
failure like v3; reproduce-first simply does not help E4B on these tasks.

Note the median tool calls barely moved (12 -> 13) while max fell (41 -> 28): the agent
wrote a repro but did not iterate on it much.

**Read across v5 and v6:** two substantive prompt changes (file-first retrieval, then
reproduce-first) left the resolved count at exactly 3/32. Prompt engineering looks
saturated for E4B on this harness. That shifts weight toward changing the scaffold
(fixed pipeline) or the model (LoRA) rather than the instructions.

Caveat: 32 tasks and 3 resolved is a small base. A change worth less than ~3 tasks could
not be detected here. Absence of a detectable effect is not proof of no effect.

---

### Run v7 — 32 tasks, condition `no_skill` (NEGATIVE RESULT)

Same prompt as v6, same 32 tasks, `locate` removed (step 1 falls back to `grep -rln`).
Confirmed in the traces: 0/32 skill invocations in v7 vs 32/32 in v6.

| | v5 full | v6 full + repro | v7 no_skill + repro |
| --- | --- | --- | --- |
| resolved | 3/32 | 3/32 | 3/32 |
| patch touched gold file | 21 | 18 | 19 |
| right place, wrong patch | 19 | 16 | 16 |
| wrong place | 7 | 9 | 11 |
| no patch | 3 | 4 | 2 |
| tool calls (median) | 12 | 14 | 12 |
| locate invoked | 32/32 | 32/32 | **0/32** |

Paired McNemar, full vs no_skill: resolved +0/-0 (p = 1.000); touched_gold_file
+4/-3, net +1 (p = 1.000). **Removing `locate` entirely has no measurable effect.**
The model's own `grep` is as good as our BM25 localizer on this task set.

### The invariant result

Across all three runs - two different prompts, with and without `locate`, and two
budget settings - **exactly the same three tasks resolve**: `fastapi_14077`,
`requests_6644`, `rich_3006`. No other task resolved in any run. 15 of 32 tasks reach
the gold file in all three runs.

So for E4B on this harness, scaffold-level changes (prompt wording, tool availability,
budgets) produced **zero task-level variation**. The set of solvable tasks appears fixed
by model capability, not by how we instruct or equip the agent.

Caveats: sampling is near-deterministic at temperature 0.2, and we have not yet measured
run-to-run noise by repeating one configuration twice - that is the missing control.
With 3 resolved out of 32, an effect smaller than ~3 tasks is undetectable here.

**Implication for strategy.** Three of the five ranked levers are now measured and none
moved the score: sharpen locate (lever 5), reproduce-first (lever 3), and the retrieval
tool itself. What remains untested is structural: the fixed pipeline (lever 1, drafted in
`variants/pipeline/`) and the LoRA (lever 2). On this evidence the LoRA is the stronger
bet, because the failures are patch-quality failures in the right file, which is a
capability gap rather than an instruction gap.

`locate` is not currently justified for the submission on results. It is retained for now
because dropping it is a one-line change we can make at any time, and because the
ablation is a paper result.

---

### Runs v8 and v9 — the noise control (the result that reframes everything)

v8 ran the fixed pipeline (SequentialAgent: find -> fix -> check). Traces confirm it
really executed as three agents: finder 303 steps, fixer 149, checker 211 across 32
tasks, 0 harness errors. v9 re-ran **the identical configuration**, same tasks, same
seed-free sampling at temperature 0.2.

| | v8 run 1 | v9 run 2 |
| --- | --- | --- |
| resolved | 3/32 | 4/32 |
| patch touched gold file | 19 | 14 |
| right place, wrong patch | 17 | 11 |
| no patch | 4 | 10 |

**Identical configs disagree on 3/32 tasks for `resolved`, 11/32 for
`touched_gold_file`, and 17/32 for the failure band.** More than half the tasks land in
a different failure category between two runs of the same thing.

All five 32-task runs pooled:

| run | resolved | gold-file | right place, wrong patch |
| --- | --- | --- | --- |
| v5 full | 3/32 | 21 | 19 |
| v6 full+repro | 3/32 | 18 | 16 |
| v7 no_skill | 3/32 | 19 | 16 |
| v8 pipeline r1 | 3/32 | 19 | 17 |
| v9 pipeline r2 | 4/32 | 14 | 11 |
| **mean (sd)** | **3.2 (0.45)** | **18.2 (2.59)** | **15.8 (2.95)** |

Only 5 distinct tasks were ever resolved. Two solve every time (`requests_6644`,
`rich_3006`), one solves 4/5 (`fastapi_14077`), and two solved exactly once each
(`fastapi_11194`, `fastapi_13537`) - those two are coin flips, not capabilities.

**Power.** At a ~10% resolve rate, the binomial SE on 32 tasks is 5.3 pp. A difference
smaller than about 11 pp - roughly 3.4 tasks - cannot be told from noise. Every scaffold
change we tested plausibly moves the score by less than that. At 129 tasks the SE falls
to 2.6 pp, still large relative to the effects we are chasing.

**What this invalidates.** The earlier reading that v5-v8 "all give exactly 3/32, so
scaffolding does not matter" was over-confident. The correct statement is that four
scaffold variants and one exact repeat all fall inside a band we cannot resolve at
n=32. The apparent stability of the resolved set across v5-v7 was luck: v9 shows the
set moves on its own.

**What it does not invalidate.** The direction of the failure decomposition is stable -
right-place-wrong-patch is the largest band in all five runs (11 to 19 of 32), and the
agent reaches the gold file far more often than it fixes it. That the bottleneck is
patch quality rather than search survives the noise; the precise share does not.

**Method consequence.** Any future comparison needs either all 129 tasks, several
repeats per arm, or both. Single 32-task runs can only detect very large effects, and we
should stop drawing conclusions from them.

---

---

## 3. Embeddings: measured here, not inherited

Sampled the real `.npz` files for fastapi, requests and rich.

| repo | raw mean cosine | after soft-ZCA |
| --- | --- | --- |
| fastapi | 0.760 (p99 1.000) | 0.012 (p90 0.209) |
| requests | 0.864 (p99 0.999) | 0.012 (p90 0.339) |
| rich | 0.900 (p99 0.999) | 0.007 (p90 0.385) |

The anisotropy claim is confirmed first-hand, but "broken" is the wrong word: the
embeddings are **anisotropic and repairable**, not noise. Mean-centering alone drops
mean cosine to 0.018-0.131; soft-ZCA whitening reaches 0.007-0.012, in about a second
of CPU.

The decisive reason to drop `search_similar_code` is different and model-independent:
per `HARNESS_README.md` 6.3 the sandbox has no live embedding server, so the tool takes
a *symbol name*, not free text. It cannot do issue-to-code search at all.

Provenance: the original "embeddings are broken" claim came from other entrants' runs
with larger models. We had not checked it ourselves.

---

## 4. Dataset facts (measured from `tasks.jsonl`)

- 129 tasks: fastapi 67, rich 48, requests 13, **httpx 1**. Not balanced, so
  repo-balanced round-robin subsets are not achievable.
- `hints_text` is **empty in all 129 tasks**.
- 0 of 129 gold patches touch test paths; 91 of 129 touch exactly one file.
- Gold patches use `+++ b/path` headers with no `diff --git` lines.
- `snapshots/` is 20.02 GiB of the 22.42 GB dataset. All 129 `base_commit`s resolve in
  ordinary blobless GitHub clones totalling **124 MB** — 165x smaller, same file contents.

---

## 6. LoRA: the mechanism works (Oct 27)

Built before any training data, for the same reason the `locate` skill cost two runs:
verify the mechanism first. `kaggle/build_lora_nb.py` generates the notebook.

**Zero-init adapter.** For each target `nn.Linear` of shape (out, in) we emit
`lora_A` (r x in, small random) and `lora_B` (out x r, **all zeros**). Since B @ A = 0,
the adapter is a mathematical no-op: if serving works, behaviour must be unchanged.

| | |
| --- | --- |
| E4B | hidden_size 2560, 42 layers |
| target modules | 258 (q,k,v,o,gate,up,down across the language model) |
| tensors | 516, 69.8 MB at rank 16 |
| lora_B max abs | 0.0 (verified no-op) |
| unpacked submission | 66.6 MB of the 3 GiB limit |

Key naming matches the official sample adapter exactly:
`base_model.model.model.language_model.layers.N.mlp.down_proj.lora_A.weight`.

**Architecture gotchas, both found by a diagnostic cell rather than guessing:**
Gemma 4's *vision tower* wraps projections in `Gemma4ClippableLinear`, which PEFT
cannot target; the *language model* uses plain `nn.Linear`. Counts from the live model:
258 Linear inside `language_model`, 148 Gemma4ClippableLinear outside it. Selecting by
`isinstance(m, nn.Linear)` and `'language_model' in name` is what works - not a name
regex, and not a `.linear` child, which does not exist in the language model.

**PEFT is usable on the pinned image.** PEFT 0.19.1 installs fine; the only blocker was
`torchao 0.10` against its `> 0.16` requirement, and we never use torchao quantization.
`pip install --no-deps -U torchao` takes it to 0.18.0 and leaves torch (2.10.0+cu128)
and transformers (5.13.1) untouched. PEFT then reports 34,881,536 trainable params
(0.40% of 8.6B) over the same 258 modules.

**PEFT's tensor naming is identical to the hand-built naming**, so a trained PEFT
adapter drops into the submission with no renaming, and the dependency-free builder
remains a fallback that is known to produce the right format.

Still unverified: that the *harness* discovers and serves the adapter. That needs an
eval run with `adapter: main_lora` in `agent.yaml`. A zero-init adapter must land inside
the measured noise band (resolved 3.2 +/- 0.45 on 32 tasks).

Note for training: the pinned image matters only for scoring. Training needs transformers
+ torch + peft and nothing from the harness, and ships a single image-agnostic
`adapter_model.safetensors`.

---

## 7. Adapter serving verified (run v10, Oct 29)

The missing half of the LoRA claim. Section 6 proved we can *build* a loadable adapter;
this proves the *harness* discovers and serves it.

Setup: condition `full`, same 32 tasks, `USE_ADAPTER = True`. The adapter is the
zero-init no-op from section 6, mounted from the `gemma4-lora` kernel output as a
`kernel_source` (the eval kernel has no internet). `adapter: main_lora` on the root agent.

**Discovery and serving confirmed in the log:**

```
adapter main_lora: rank 16 ['adapter_config.json', 'adapter_model.safetensors']
discovered adapters: ['main_lora'] ranks [16]
Server up: http://127.0.0.1:8000/v1
```

`discover_adapters` returned the adapter, so vLLM started with `enable_lora=True` and
`max_lora_rank=16`. The guard `assert bool(adapter_map) == USE_ADAPTER` passed, which
rules out the silent-no-op failure mode that cost us two runs on the `locate` skill.

**Results, against the nearest no-adapter comparator (v6, same prompt, same tasks):**

| | v6 full + repro | v10 full + zero-init adapter |
| --- | --- | --- |
| resolved | 3/32 | 3/32 |
| patch touched gold file | 18 | 19 |
| right place, wrong patch | 16 | 17 |
| wrong place | 9 | 10 |
| no patch | 4 | 2 |
| harness errors | 0 | 0 |
| skill invoked | 32/32 | 32/32 |
| tool calls (median / max) | 13 / 28 | 14 / 27 |

**The same three tasks resolved**: `fastapi_14077`, `requests_6644`, `rich_3006` - the
set that resolves in almost every run. 3/32 sits on the pooled mean of 3.2 (sd 0.45).

**Interpretation.** A zero-init adapter is a mathematical no-op (`B @ A = 0`), so the
correct result is *no change*, and that is what we see. The serving path is doing nothing
unexpected: no silent dropping of the adapter, and no mysterious shift in behaviour.

**What this does and does not establish.** It establishes the plumbing: a rank-16 adapter
built this way is discovered, loaded and served, and the submission format is right. It
establishes nothing about whether a *trained* adapter will help - that is a separate
question these runs cannot touch. Nor does an in-band result prove the adapter weights
reached the forward pass; a correctly-served no-op and a silently-ignored adapter produce
identical output by construction. The log lines above are the evidence that it was
loaded; the score is the evidence that loading it broke nothing.

---

## 8. Training data: choice and licence check (Oct 29)

**Chosen: [`nvidia/SWE-Hero-openhands-trajectories`](https://huggingface.co/datasets/nvidia/SWE-Hero-openhands-trajectories).**

### The rules, quoted

Competition-specific rule 6a (External Data): External Data must be "publicly available
and equally accessible to use by all Participants of the Competition for purposes of the
competition at no cost to the other Participants".

Competition-specific rule 5a (Winner License): a winner licenses "your winning Submission
and the source code used to generate the Submission under an Open Source
Initiative-approved license ... that in no event limits commercial use". The same section
adds that where "input data or pretrained models with an incompatible license are used to
generate your winning solution, you do not need to grant an open source license ... for
that data and/or model(s)". Training data is input data, so rule 5a binds our *code*,
which is already Apache 2.0.

### Why this dataset

| Check | Finding |
| --- | --- |
| Publicly available, no cost, no gating | Yes - the HF datasets-server serves rows unauthenticated |
| Dataset licence | CC BY 4.0; card states "ready for commercial/non-commercial use" |
| Generating model | **Qwen3-Coder-480B-A35B-Instruct** (Apache 2.0 weights) |
| Source-repo licences | BSD-3 10,666 / Apache-2.0 6,179 / MIT 5,320 / BSD-2 333 / MIT-0 2 |
| Scale | 34,269 trajectories over 11,766 issues |
| Format | `trajectory` = OpenAI-style message list, plus `model_patch`, `repo`, `license` |

The licence counts come from the datasets-server statistics endpoint over 22,500 sampled
rows, not the full 34,269. **Zero copyleft licences in the sample**, but the full set is
to be re-checked at download and any non-permissive row dropped.

### The decisive criterion: who generated the trajectories

This is the reason the obvious alternative was rejected.
[`SWE-bench/SWE-smith-trajectories`](https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories)
is MIT-licensed, well known, and a natural first choice - but its 5,017 trajectories were
generated by **Claude 3.7 Sonnet**, a proprietary model whose commercial terms restrict
using outputs to train competing models. Training a prize-seeking model on them is a real
legal risk that no dataset licence can clear, because the restriction sits upstream of the
dataset's own MIT grant.

SWE-Hero's trajectories come from Qwen3-Coder, whose Apache 2.0 licence carries no such
output restriction. **Dataset licence and model-output terms are two separate checks, and
the second is the one that excludes the popular option.**

### Format, and the conversion required

Sampled row: 143 messages (1 system, 1 user, 71 assistant, 70 tool). Tools used:
`execute_bash` 35, `str_replace_editor` 31, `think` 4, `finish` 1.

Mapping to this harness's tools:

| OpenHands | Ours |
| --- | --- |
| `execute_bash` | `run_command` |
| `str_replace_editor` command=`view` | `read_file` |
| `str_replace_editor` command=`str_replace` | `edit_file` |
| `str_replace_editor` command=`create` | `write_file` |
| `think` | drop - we use `thinking_config` instead |
| `finish` | `submit_patch` |

Also required: rewrite the OpenHands system prompt to ours, normalise paths
(`/workspace/pandas-dev__pandas__1.0` to `/workspace`), drop trajectories whose token
count exceeds the 32,768 context, and emit in the Gemma 4 chat and tool-call format that
vLLM's `gemma4` parser expects.

### Contamination control

Issues come from SWE-Gym, R2E-Gym-Subset and SWE-rebench. SWE-rebench is broad enough that
overlap with our dev repos cannot be ruled out by inspection, and the HF filter endpoint
would not answer the query. **We therefore exclude `fastapi`, `rich`, `requests` and
`httpx` by name at conversion time** rather than relying on them being absent. The 129 dev
tasks are the validation set and must never appear in training.

---

## 9. Training set built (Oct 29)

2,806 next-action windows, 25.0M tokens, 473 repositories, 97 MB.
Built by `kaggle/gemma4-data.ipynb` on a **CPU** kernel, so it cost no GPU quota.
Logic in `kaggle/convert_trajectories.py`, unit-tested on a real row before any Kaggle run.

### Four bugs the unit test caught before they reached the data

1. Tool responses carry **no `tool_call_id`** - the schema flattens every message to
   {content, role, tool_calls}. Calls and responses pair **positionally**.
2. The closing `finish` call has **no response** (71 assistant, 70 tool messages). Only
   that one shortfall is allowed; any other means the trajectory is out of step.
3. `str_replace_editor view` is used on **directories**, which is `run_command("ls")`
   here, not `read_file`.
4. The agents write scratch scripts **into the repository** - 15 at the repo root in one
   sampled trajectory. Our patch is `git diff` over /workspace, so each would be shipped
   inside the patch. Files created at the repo root are rewritten to /tmp.

`model_patch` cannot be used to tell scratch from real work: in this dataset it is the raw
diff of everything the agent did, debris included. The sampled row's patch lists
reproduce_issue.py, test_fallback.py and 13 more beside the one real source edit. As a
reference patch it marks the debris as legitimate - the opposite of the truth.

### Whole trajectories do not fit, and should not

Run v3 converted all 34,269 rows and kept **17**. Median trajectory 44,336 tokens, p90
67,907, p99 102,703, max 246,912 - against a 32,768 serving ceiling.

Length was the symptom. The design error was ours: at inference the harness compacts
context every 15 events at a **14,336-token threshold**, so the agent is never shown a 44k
history. Whole-trajectory training would have fit a context length that cannot occur at
test time. Raising the cap would have produced a small, equally mismatched set.

Each trajectory is now cut into **(recent history -> next action)** windows sized to that
threshold, trimming whole assistant+responses groups so no response is orphaned. The
closing `submit_patch` turn is always one window; the rest are evenly spaced, so a rebuild
reproduces the same set.

### Three shape problems in v4, fixed in v5

v4 built 30,000 windows that were the wrong shape:

| problem | v4 | v5 |
| --- | --- | --- |
| repo concentration | 8 repos, 66% pandas+numpy | **473 repos, top share 17.6%** |
| size | 250M tokens (~30 quota-hours, est.) | **25.0M tokens (~3, est.)** |
| target actions | 55% run_command, 5% edit_file | **edit_file 35% of tokens** |

The stream is clustered by repository and v4 read the first 5,158 rows. The hidden test
set is private repositories, so repo-specific knowledge transfers nothing; v5 shuffles
with a 20k buffer.

The action quotas are the important change. Our measured bottleneck is
right-place-wrong-patch, so the natural distribution was spending more than half the
budget on shell navigation - not where tasks are lost. **This correction is only visible
because of the failure decomposition**; without it we would have trained on the natural
mix, got a model better at `grep`, and measured nothing.

### Verified on the downloaded file, not the summary

```
windows 2806 | distinct repos 473 | top share 17.6% | dev-repo leaks 0
licences: BSD-3 1074, MIT 943, Apache-2.0 689, BSD-2 100
structural failures 0 | over budget 0
system first 2806/2806 | user second 2806/2806 | ends with a tool call 2806/2806
write_file targets: /tmp 3128, inside repo 21
truncated windows: 2316 (83%)
```

The 21 in-repo `write_file` targets are files created **inside a package**, which the
scratch rule deliberately leaves alone: those are genuine new source files.

Dev-repo rows excluded: 13 of 4,427 seen (v3 measured the full-stream rate at 73 of
34,269, 0.2%).

### Caveats

- 83% of windows are truncated histories. That matches compaction at inference, but it is
  an approximation of it: the harness *summarises* on compaction, we cut.
- The quota shares are a judgement from the failure decomposition, not a measured optimum.
  An ablation over the mix is a possible paper arm.
- The token-budget-to-quota-hours estimate is arithmetic from FLOP counts, not a measured
  training rate. Label it an estimate until a run exists.

---

## 5. Open questions

- Does `locate` beat the model's own grep? (`no_skill` vs `full`, same 32 tasks)
- Does reproduce-then-verify shrink the 59.4% right-place-wrong-patch band?
- Does repaired-embedding or graph expansion help the 21.7% wrong-place band? (parked)
- Does submission scoring draw from the weekly GPU quota?
- ~~Are external training data and other models' trajectories allowed?~~ Answered: yes under rule 6a, if publicly available and free to all. See section 8.

## Compute note

Kaggle GPU quota is ~30 hours **per week, resetting weekly**, not a project total.
L4x4 bills at 2x, so ~15 real L4 hours per week. A full 129-task E4B run is ~4-6
quota-hours (estimate), so a complete 2x2 ablation fits inside one week.

## 10. Masking verified; a brace discrepancy in the tool-call surface (Oct 29)

**Masking is correct.** `gemma4-maskcheck` v4, CPU, 400 windows from the 2,725-window
training set: 400 of 400 encoded (the prefix-diff approach managed 29 of 200), supervised
share median 1.0% / min 0.3% / max 27.0%, and the two checks that matter both pass
structurally rather than by keyword:

```
windows where tool output leaked into the labels : 0 / 400
windows where the system prompt leaked           : 0 / 400
```

The tool-output check compares character geometry - does any supervised span overlap any
`<|tool_response>` ... `<tool_response|>` region - which retires the earlier keyword check
that flagged 1/400 on an assistant legitimately writing the string `response:`.

**Open question, not yet resolved.** The decoded labels read

```
<|tool_call>call:read_file{{"filepath": "/workspace/setup.py"}}<tool_call|>
```

with **two** brace pairs. The converter emits `arguments` as a JSON string
(`convert_trajectories.py`, `json.dumps(new_args)`), following the OpenAI convention the
source trajectories use. If Gemma 4's template writes its own `{ }` around the arguments and
expects a dict, the string form nests one pair too deep, and training would teach a tool-call
syntax that vLLM's `gemma4` parser does not accept - visible at inference only as malformed
tool calls. `gemma4-maskcheck` v5 renders the same call with a string and with a dict and
prints both, so the template answers this instead of us inferring it.

This does not invalidate the v9 training smoke run, whose only purpose is a measured
tokens/sec figure; token counts are unchanged by one brace pair.

### 10a. The brace question, answered: Gemma 4 tool calls are not JSON

`gemma4-maskcheck` v5 rendered the identical `read_file` call both ways:

```
arguments = JSON string : <|tool_call>call:read_file{{"filepath": "/workspace/setup.py", "start_line": 1}}<tool_call|>
arguments = dict        : <|tool_call>call:read_file{filepath:<|"|>/workspace/setup.py<|"|>,start_line:1}<tool_call|>
same rendering? False
```

Gemma 4's native tool-call surface uses **dedicated string-delimiter tokens** `<|"|>`, bare
unquoted keys and no spaces. It is not JSON. Handing the template the OpenAI-style JSON
string that the source trajectories carry makes it emit correct JSON nested inside its own
braces - a surface vLLM's `gemma4` parser never sees.

Training the full set on the JSON form would have cost 37 quota-hours teaching the model a
tool-call syntax that cannot be parsed at inference, and the only symptom would have been
malformed tool calls with nothing pointing back here.

Fix: `ct.dictify_args(messages)` parses arguments back to dicts at render time; the stored
dataset keeps the portable string form. Both notebooks now route every render through it and
assert on the rendered text that `<|"|>` is present and `{{"` is not, so this cannot regress
silently.

## 11. First measured training throughput (Oct 29)

`gemma4-train` v9, 25 steps on 400 windows, 4x NVIDIA L4, rank-16 LoRA on 258 modules
(34.9M of 8.10B params trainable, 0.431%), seq up to 14,336, accum 8, gradient checkpointing,
supervised-position-only logits:

```
step    1/25  loss 4.9223      375 tok/s
step   25/25  loss 2.3051      380 tok/s
25 steps, 1.86M tokens, 81.6 min, 380 tok/s
```

Loss fell 4.92 -> 2.31 over 25 steps, so the loop learns. **380 tokens/sec measured.**

Projection for the full 2,725-window set at that rate: 25.5M tokens, **18.6 h wall, 37.2 h
quota** (GPU kernels bill at 2x). That exceeds the entire 30 h weekly ceiling, let alone the
~19 h left this week, so the full set at this configuration is not affordable.

Why it is slow: `device_map='auto'` is pipeline-parallel with no pipelining, so one of the
four L4s computes at a time; gradient checkpointing recomputes the forward pass; batch is one
sequence. The four cards buy memory, not speed.

The structural problem is that cost scales with *total* tokens while only ~3% are supervised.
`gemma4-maskcheck` v6 measures the density curve over all 2,725 windows to decide this on
numbers rather than arithmetic.

### 11a. The measured density curve (gemma4-maskcheck v7)

All 2,725 windows tokenised on CPU. 24.56M tokens total, 0.703M supervised (2.9%).
Windows sorted by supervised density, densest first; wall and quota at the measured
380 tok/s, quota at 2x:

| windows | total tok | sup tok | share | wall h | quota h | % of signal |
| --- | --- | --- | --- | --- | --- | --- |
| 272 | 1.05M | 0.196M | 18.7% | 0.8 | 1.5 | 28% |
| 545 | 3.67M | 0.434M | 11.8% | 2.7 | 5.4 | 62% |
| 817 | 5.89M | 0.530M | 9.0% | 4.3 | 8.6 | 75% |
| 1090 | 8.00M | 0.583M | 7.3% | 5.8 | 11.7 | 83% |
| 1362 | 10.71M | 0.620M | 5.8% | 7.8 | 15.7 | 88% |
| 2043 | 17.63M | 0.672M | 3.8% | 12.9 | 25.8 | 96% |
| 2725 | 24.56M | 0.703M | 2.9% | 18.0 | 35.9 | 100% |

The curve is sharply convex: **20% of the windows carry 62% of the supervised tokens at 15%
of the cost.** The last 25% of the signal costs 23 quota-hours.

**Known bias, to be stated in the paper.** Density selection is not a neutral subsample.
A window is dense because its assistant text is large relative to its tool output, which
favours chatty reasoning and short tool results, and disfavours windows whose action follows
a long file read. Whether that shifts what the adapter learns is not measured. A stratified
variant - all of the densest decile plus a random sample of the rest - would cost more and
is the obvious follow-up if the dense-only adapter underperforms.

### 11b. Native tool-call syntax confirmed in the training labels

With `dictify_args` in place, the decoded supervised tokens now read

```
<|tool_call>call:read_file{filepath:<|"|>/workspace/setup.py<|"|>}<tool_call|>
```

which is the surface vLLM's `gemma4` parser expects. Masking still passes 0/400 on both
leak checks.

## 12. The adapter is trained (Oct 30)

`gemma4-train` v10, 545 densest windows, 3.67M tokens / 0.434M supervised (11.8%),
68 optimizer steps at accum 8, warmup 6, rank-16 LoRA on 258 modules:

```
68 optimizer steps | warmup 6
step    1/68  loss 3.2871      389 tok/s    2.5 min
step   10/68  loss 1.8727      393 tok/s   24.5 min
step   35/68  loss 0.7112      397 tok/s   75.4 min
step   68/68  (last 40 mean)   0.6689
68 steps, 3.67M tokens, 155.0 min, 395 tok/s
```

**Loss 3.29 -> 0.67.** It falls steeply to step ~35 and then flattens between 0.64 and 0.70,
so one epoch over this set is roughly where the signal runs out. Each window is seen once,
so the flattening is convergence on this data, not memorisation.

**The projection held.** v9 predicted 2.68 h wall at 380 tok/s; v10 ran at 395 tok/s for
2.58 h, 5.17 quota-hours against the 5.4 estimated - within 4%. The first time a cost
estimate in this project has survived contact with a run.

**The adapter passes every format assertion:**

```
files  : ['adapter_config.json', 'adapter_model.safetensors']
tensors: 516 | 69.8 MB
example key: base_model.model.model.language_model.layers.0.mlp.down_proj.lora_A.weight
lora_B max abs: 0.003082275390625
```

516 tensors (258 modules x A,B), the key prefix run v10 of the eval notebook proved the
harness discovers, and `lora_B` is no longer zero - so training moved the weights rather
than silently succeeding at nothing. 69.8 MB leaves the 3 GiB submission limit untouched.

**What this does and does not tell us.** A 0.67 cross-entropy on assistant tokens mostly
means the model has learned the tool-call *syntax*, which is highly predictable boilerplate
and was lever 2's first stated goal. It says nothing about resolve rate. Only a paired
129-task evaluation does, and that has not run.

## 13. The adapter makes the agent worse, and the mechanism is measurable (Oct 31)

`gemma4-agent-dev-eval` v11: trained adapter, `full` condition, the same fixed 32-task
subset as the v6 baseline. Paired, same tasks, same sampling config.

| | baseline v6 | LoRA v11 |
| --- | --- | --- |
| resolved | 3 / 32 | **0 / 32** |
| produced any patch | 28 / 32 | **6 / 32** |
| touched the gold file | 18 / 32 | **1 / 32** |
| mean tool calls | 15.0 | 28.2 |
| mean seconds | 115 | 317 |

Failure bands:

```
baseline: right_place_wrong_patch 16, wrong_place 9, no_patch 4, resolved 3
lora    : no_patch 26, wrong_place 5, right_place_wrong_patch 1
```

**Paired McNemar, exact, two-sided:**

| indicator | baseline-only | lora-only | p |
| --- | --- | --- | --- |
| resolved | 3 | 0 | 0.250 |
| produced any patch | 23 | 1 | 2.98e-06 |
| touched the gold file | 17 | 0 | 1.53e-05 |

**Read this carefully.** The resolve-rate drop from 3 to 0 is **not** significant - p = 0.250,
exactly as the n=32 power analysis predicted. On its own it is noise. What *is* overwhelming
is the mechanism: the adapter made the model stop producing patches (p = 3e-06) and stop
reaching the gold file (p = 2e-05). The resolve drop is consistent with that but is not the
evidence.

**The plumbing was all correct.** `adapter source: /kaggle/input/gemma4-train/adapters/main_lora`,
`discovered adapters: ['main_lora'] ranks [16]`, and **zero** malformed tool calls anywhere in
the log - so the native-syntax fix worked exactly as intended. The skill is called in 31 of 32
tasks, so the agent still follows step 1 of the recipe. This is not a formatting failure.

**Diagnosis (hypothesis, not yet confirmed).** Mean wall time went 115s -> 317s against a
300s cap, and tool calls 15 -> 28. The agent now exhausts its budget exploring and never
commits an edit. The training trajectories come from OpenHands agents operating with far
larger budgets, and they explore extensively before editing - the decoded labels in
gemma4-maskcheck literally contain `## Phase 3. EXPLORATION: Find Related Files`. We taught a
5-minute agent the habits of an agent with hours.

**Density selection made this worse, not marginally.** A window is dense in supervision
because its assistant text is large relative to its tool output - which is precisely the
chatty, multi-phase, exploratory window. FINDINGS 11a flagged this as a paper limitation;
it is in fact the dominant effect. We selected for supervision per token paid. We should have
selected for **budget fit**: trajectories that reach an edit quickly.

**What is not yet established.** The eval log carries only harness output, not the agent's
generated text, so the exploration story is inferred from timing and band counts rather than
read off a trajectory. Saving per-task trajectories is a cheap notebook change and should
precede the next training run, so the next diagnosis does not rest on inference.

This is a useful result for the paper regardless of what we do next: naive distillation from
a larger-budget agent degrades a small agent under a tight budget, with a measured mechanism.

## 14. Why the adapter failed, read off the traces (Oct 31)

The eval kernel already writes per-task traces to `results/<run>/traces/`, so this needed no
GPU time. Tool usage across the 32 v11 traces (naive name counts, ~32 of each are the schema
itself):

```
write_file  622    run_command 586    read_file 552
edit_file   116    submit_patch  6
```

And where those file operations point:

```
/tmp 256   /workspace 220   relative 169

  93  /tmp/reproduce_issue.py
  37  /workspace/fastapi/utils.py
  18  reproduce_netrc_issue.py
  16  /tmp/test_preserve_leading_slashes.py
```

**The mechanism, three parts.**

1. **It writes reproduction scripts instead of fixes.** `/tmp/reproduce_issue.py` is written
   93 times across 32 tasks, roughly three per task. Files in `/tmp` never appear in the
   patch, by design - that is why 26 of 32 tasks ended with `no_patch` despite a mean of 28
   tool calls and 317 seconds against a 300-second cap.
2. **It prefers `write_file` over `edit_file` 5:1.** Density selection over-represented
   `write_file` 8.8% -> 22.8%, and whole-file writes explain the one 22,522-character patch.
3. **It almost never submits.** `submit_patch` was 1.1% of the selected training actions
   against 13.0% in the full set, and appears 6 times in 32 traces.

**The uncomfortable part.** Our own `prompts/system.md` and strategy lever 3 both say to
reproduce the bug first with a script in `/tmp`. The *base* model largely ignored that and
edited directly, producing patches in 28 of 32 tasks. The adapter made the model **more
faithful to our own recipe**, and that is what sank it. Lever 3 is actively harmful at a
five-minute budget, and we had no evidence for it before - it was reasoning by analogy to
larger agents, exactly like the trajectories we trained on.

So the earlier diagnosis in FINDINGS 13 ("explores extensively") was directionally right but
imprecise. The specific behaviour is repro-script generation, whole-file writes, and a
missing submit.

**Also worth fixing:** 169 file operations used *relative* paths (`rich/_inspect.py`,
`src/requests/utils.py`). The harness works in `/workspace`, so whether these resolve as
intended is unverified, and 169 of 645 operations is too many to leave unchecked.

**Not working:** `results/<run>/logs/*.log` are all 0 bytes. Traces carry what we need, so
this is noted rather than chased.

## 15. The fix: stratify by action, not density (Oct 31)

Measured locally on the downloaded `train.jsonl`, no GPU:

| supervised action | all 2,725 | densest 545 (v10) |
| --- | --- | --- |
| edit_file | 30.7% | 35.0% |
| write_file | 8.8% | 22.8% |
| run_command | 29.1% | 41.1% |
| read_file | 18.4% | **0.0%** |
| submit_patch | 13.0% | **1.1%** |

Median assistant prose per supervised turn: 105 characters over the full set, 886 in the
densest 545.

Density is supervised-tokens / total-tokens, so the skew is structural, not bad luck. A
`read_file` turn is followed by up to 10,000 characters of file contents and a
`submit_patch` turn sits where the history is longest, so both are low-density by
construction. Sorting on density removes the two actions that finish a task.

`N_KEEP` now selects **stratified by action, densest within each class** - the density
preference survives only as a tie-break where it is fair. Matching the mix by window count
costs about 15% more than the biased selection at the same window count:

| windows | tokens | quota h | mix (edit/write/run/read/submit) |
| --- | --- | --- | --- |
| 544 | 4.24M | 6.0 | 31/9/29/18/13 |
| 699 | 5.45M | 7.7 | 31/9/29/18/13 |
| 900 | 7.04M | 9.9 | 31/9/29/18/13 |
| 2725 | 25.02M | 35.2 | 31/9/29/18/13 |

Also measured: `calls_before` (tool calls preceding the supervised turn) is median 13, mean
12.3, max 29. So the windows were never deep inside huge trajectories, and the
"budget position" hypothesis from FINDINGS 13 is **wrong** - the windows sit exactly where
the baseline agent operates (mean 15 calls). The problem was never where in the trajectory
the window came from; it was which action it taught.

## 16. v12: 900 stratified windows, and the repro step as an arm instead of an argument

Quota available this week: 20 h (user-reported). Spent as:

| run | what | quota h (est) |
|---|---|---|
| gemma4-train v11 | 900 windows, stratified by action | 9.9 |
| eval arm A | adapter + current prompt, 32 tasks | ~2.8 |
| eval arm B | adapter + `NO_REPRO` prompt, 32 tasks | ~2.8 |
| | **total** | **~15.5 of 20** |

`N_KEEP = 900` rather than 544. Stratifying by window count preserves the action mix
*exactly* at every size - 31/9/29/18/13 for edit/write/run/read/submit at 544, 900, 1100
and at the full 2,725 - so `N_KEEP` buys coverage and nothing else. Measured locally over
all 2,725 windows:

| windows | tokens | quota h (est) |
|---|---|---|
| 544 | 4.24M | 6.0 |
| 900 | 7.04M | 9.9 |
| 1100 | 8.60M | 12.1 |
| 2725 | 25.02M | 35.2 |

Hours are estimates: tokens / 395 tok/s (measured, v10) x 2 for Kaggle's GPU billing. The
one projection that has survived a run came in 4% under.

The second change does not spend training quota. FINDINGS 14 found that our own strategy
lever 3 - reproduce the bug first with a script in /tmp - is what sank v11, and lever 3 was
never measured. So `NO_REPRO` in the eval builder strips step 4 from the system prompt, and
the two eval arms differ only in that. Three text replacements, each asserted, because a
silent miss would leave arm B identical to arm A and we would report a null result that
never tested anything.

What this cannot settle: there is no no-adapter arm with `NO_REPRO`. If B beats A we will
know the repro step hurts *this adapter*, not that it hurts the base model, which largely
ignored the step anyway (28/32 patches). That arm is another ~2.8 h and the budget has room
for it only if nothing needs re-running.

## 17. v11 training run: 900 stratified windows, measured

Completed. 5.16 h wall, **10.32 h quota** against 9.9 estimated - 4.2% over, and the
direction is explained: the local estimate used the dataset's stored `n_tokens` (7.04M) and
the encoder measured 7.23M, while the rate came in at 389 tok/s rather than the 395 assumed.
Two projections now, both within ~4%.

```
all:        2725 windows, 24.56M tokens, 0.703M supervised (2.9%)
stratified:  900 windows,  7.23M tokens, 0.544M supervised (7.5%)
112 optimizer steps | warmup 11
measured rate : 389 tokens/sec on 4x NVIDIA L4
this run      : 7.23M tokens, 5.16 h wall, 10.32 h quota
tensors: 516 | 69.8 MB | lora_B max abs: 0.004852294921875
```

Loss 3.84 -> 0.76 (first 40 steps 3.74, last 40 0.76). v10, on 545 density-selected
windows, reached 0.67. A *lower* final loss on the biased set is expected and is not a
quality signal: the windows density selection kept were the short, dense, prose-heavy ones,
which are easier to fit. Loss is not comparable across different selections of the data, so
nothing here predicts the eval. The only number that matters is the paired result.

Quota: 20 h at the start, 10.32 spent, **~9.7 h left**. Eval arm A pushed (v12).

Warning worth recording, not chased: `AccumulateGrad node's stream does not match the
stream of the node that produced the incoming gradient`, twice. This is `device_map='auto'`
splitting the model across four cards; gradients still accumulated (loss fell, `lora_B` is
nonzero) so it is noise, but it would be the first thing to suspect if a future run's loss
went flat.

## 18. v12 eval: worse, and the cause is a prompt instruction the harness forbids

Paired on the same 32 tasks. v6 is the no-adapter baseline, v11 the density-selected
adapter, v12 this run (900 action-stratified windows).

| | base v6 | lora v11 | lora v12 |
|---|---|---|---|
| resolved | 3 | 0 | **0** |
| produced any patch | 28 | 6 | **0** |
| touched the gold file | 18 | 1 | **0** |
| mean tool calls | 15.0 | 28.2 | 8.5 |
| mean seconds | 114.8 | 316.6 | 170.3 |

McNemar exact two-sided, v6 vs v12: resolved p = 0.25 (3 vs 0, underpowered as always at
n=32); produced-any-patch p = **7.45e-09**; touched-gold-file p = **7.63e-06**. Run took
45.5 min of task time, about 2.0 h quota.

Fixing the action mix did not fix the adapter. But the traces show something that is not
about the adapter at all.

### The instruction in our own prompt cannot be executed

```
tool                   calls  errored  err %
run_command              160       83    52%
write_file                56       54    96%
read_file                 40        2     5%
edit_file                 15       15   100%
submit_patch               0        -       -
```

54 of 56 `write_file` calls failed with one error:

```
Path traversal detected: '/tmp/reproduce_issue.py' escapes workspace root.
```

`write_file` **cannot write outside /workspace**. Step 4 of our system prompt said to write
the repro script to `/tmp/repro.py` and added "Never put this file in /workspace". Those two
clauses together describe no reachable location. The agent then ran `python3 /tmp/...` and
got `No such file or directory` - 35 of the 83 failed `run_command` calls are that.

This corrects FINDINGS 14. I wrote that files in /tmp "never enter the patch, by design".
True, but the mechanism is worse: they are never created. I counted the calls in v11 and
never checked their outcomes, so I diagnosed a strategy problem where there was a broken
instruction. The 256 /tmp writes in v11 were almost certainly failing the same way.

The baseline scores 28/32 patches *because it ignores step 4*.

Fixed in `submission/prompts/system.md`: reproduce with `run_command("python3 -c ...")`,
which writes nothing, and the rules now state outright that `write_file` rejects /tmp. Free
to fix, and it affects the submission, not just the adapter.

### The adapter's own failure: I fixed the wrong half of the bias

`edit_file` errored 15/15, always `old_string not found`, and `submit_patch` was never
called. 361 of 518 agent steps are `thinking` events averaging 2,079 characters; 170 are
harness continuation nudges. The model narrates, invents code it never read, and does not
finish.

Measured locally over all 2,725 windows, median assistant prose per supervised turn:

| selection | N | tokens | quota h | median prose | action mix |
|---|---|---|---|---|---|
| full set | 2725 | 25.02M | 35.7 | **105** | 31/9/29/18/13 |
| v12 shipped: densest in class | 900 | 7.04M | 10.0 | **743** | 31/9/29/18/13 |
| random in class | 900 | 8.30M | 11.9 | **108** | 31/9/29/18/13 |
| shortest prose in class | 900 | 8.95M | 12.8 | 0 | 31/9/29/18/13 |

Density is supervised-characters over total tokens, and the assistant's prose is most of
those characters. So density *is* a prose preference. Stratifying by action fixed the mix
and left that preference completely intact - inside every class I was still taking the
chattiest windows, 743 median characters against the population's 105. FINDINGS 15 claimed
"the density preference survives only as a tie-break where it is fair". That was wrong, and
this run is what it cost.

Random within class matches the population (108) and costs 11.9 quota-h at 900 windows,
about 19% more than the biased selection because the windows are longer.

### Quota

20 h at the start; 10.32 on training, ~2.0 on this eval; **~7.7 h left** (estimated from run
timings - the Kaggle UI is the authority). A 900-window random-in-class retrain is 11.9 h
and no longer fits this week.

## 19. v13 died on a SyntaxError in a generated cell

My fault, and avoidable. The `NO_REPRO` block matched step 4 by its full text, so the
prompt's embedded quotes had to survive this builder's triple-quoted string *and* the
notebook's. They did not: the cell raised `SyntaxError: invalid syntax. Perhaps you forgot
a comma?` before the run started. About 0.25 h of quota for a startup and a traceback.

Two fixes:

1. The edits now match by **line prefix**, so no prompt text with quotes in it passes
   through two levels of string literal. The assert counts the edits instead of naming
   them, which still catches a prompt rewrite that moves them.
2. `build_nb.py` now has the same `ast.parse` gate `build_train_nb.py` has had since three
   broken notebooks reached Kaggle, refusing to write rather than warning. Cell magics
   (`%%writefile`) are skipped and line magics dropped, so the real Python is still
   checked. Verified against the v13 string: the gate catches it.

The lesson is narrow and it is mine: the training builder had this gate, the eval builder
did not, and I pushed a generated notebook without once parsing what the generator wrote.

## 20. v14: the prompt fix changed nothing for the baseline, and gave us a noise floor

No adapter, 32 tasks, corrected step 4. Paired against v6, the same arm with the broken
step 4.

| | v6 old prompt | v14 fixed |
|---|---|---|
| resolved | 3 | **3** |
| produced any patch | 28 | **28** |
| touched the gold file | 18 | 20 |
| mean tool calls | 15.0 | 13.4 |
| mean seconds | 114.8 | 108.3 |

McNemar exact: resolved p = 1 (0 discordant either way), patch p = 1 (4 and 4),
gold-file p = 0.73 (3 and 5). The same three tasks resolved in both runs:
`fastapi_14077`, `requests_6644`, `rich_3006`. 29.6 min of task time, ~1.4 h quota.

So the fix is inert for the baseline, exactly as FINDINGS 18 implied it would be: the base
model never followed step 4, so repairing step 4 cannot help it. It is still the right
change - the instruction described no reachable location - but it buys nothing here and I
should not have expected it to. What it would have changed is v12, the arm that obeyed it.

### The replicate we got for free

Because the change is inert, v6 vs v14 is effectively the same configuration run twice, and
it is the **first run-to-run noise estimate this project has** at temperature 0.2:

- resolved: **0 discordant of 32**. Perfectly stable at this n.
- produced any patch: **4 + 4 = 8 of 32 tasks flip**, about 25% task-level churn, while the
  totals land identically at 28.
- touched the gold file: 3 + 5 = 8 flip.

That matters for how the earlier results read. The LoRA arms were 28 vs 0 and 28 vs 6
discordant on patch production - several times the 8-flip noise floor - so those conclusions
hold. It also means any future claim resting on a 2 or 3 task difference in patch production
is inside the noise and must not be reported as an effect.

### Quota

20 h at the start. Spent: 10.32 training, 2.0 on v12, 0.25 on the v13 crash, 1.4 on v14 =
**14.0 h, about 6.0 h left** (estimates from run timings; the Kaggle UI is the authority).

## 21. v15: the 129-task anchor

No adapter, fixed prompt, all 129 public dev tasks. 110.3 min of task time, about **4.0 h
quota** against 4.3 estimated - a third projection inside 10%, and this one scaled from a
measured per-task rate rather than a token count.

```
resolved                14 / 129 = 10.9%
produced any patch     115 / 129 = 89.1%
touched the gold file   82 / 129 = 63.6%
harness errors            0
```

**95% Wilson interval on resolved: 6.6% to 17.4%.** That is the number the paper should
quote. The n=32 estimate it replaces was 9.4% with an interval of 3.2% to 24.2% - so the
point estimate barely moved (9.4 -> 10.9) while the interval narrowed by more than half.
Four times the tasks bought a usable error bar, which is exactly what it was for.

The 32-task subset inside this run resolved the same 3 and produced 26 patches against
v14's 28, both inside the 8-flip noise floor from FINDINGS 20. The other 97 tasks resolved
11, or 11.3%. So the 32-task set was not a lucky or unlucky draw, and the earlier paired
comparisons stand on a representative subset.

By repository:

| repo | tasks | resolved | patch | gold |
|---|---|---|---|---|
| fastapi/fastapi | 67 | 8 | 61 | 39 |
| Textualize/rich | 48 | 5 | 42 | 31 |
| psf/requests | 13 | 1 | 11 | 11 |
| encode/httpx | 1 | 0 | 1 | 1 |

The gap between 89% patch production and 63.6% gold-file and 10.9% resolved is where the
remaining headroom is, and it is not in getting the agent to *act* - it almost always acts.
It is in localisation (a quarter of patches never touch the right file) and in correctness
given the right file (82 gold-file hits, 14 resolutions).

The 152 tracebacks in the log are all litellm's internal logging worker
(`task_done() called too many times`, `bound to a different event loop`). Background
telemetry noise, no task-level errors: `harness errors 0`, 129 rows.

### Quota

Spent this week: 10.32 training, 2.0 v12, 0.25 v13, 1.4 v14, 4.0 v15 = **18.0 of 20 h**,
about **2.0 h left**. No further runs until the reset.

## 22. Where the 129 tasks are actually lost (free, from the v15 traces)

No quota. Two bottlenecks, both measured over far more events than 129 tasks, so both are
testable at n=32 where `resolved` is not.

### 1. Localisation gates everything

Did the agent ever successfully `read_file` one of the task's gold files?

| | tasks | resolved | patch hit gold |
|---|---|---|---|
| read a gold file | 100 | 13 (13%) | 82 |
| never read a gold file | 29 | 1 (3%) | 0 |

Reading the right file is necessary and nearly sufficient for touching it: all 82 gold-file
patches come from the 100, and the 29 convert at 3%. 29 of 129 tasks are lost before any
edit is attempted.

A caveat on the obvious next move. Of the 129 tasks, 108 called `locate` and resolved at
9.3%; the 21 that never called it resolved at 19%. That is **not** evidence that `locate`
hurts - the agent skips it when the issue names a file path, which are the easy tasks. The
comparison is confounded and I am not acting on it.

### 2. Nearly half of all edits fail on string matching

```
edit_file: 395 calls, 177 errored (45%)
  150  old_string not found
   14  target string occurs N times, provide more surrounding context
    5  old_string and new_string are identical
```

It is **not** a read-before-edit problem. 394 of the 395 edits were on a file the agent had
already read successfully, and 45% still failed. `read_file` returns clean content with no
line numbers, so nothing is corrupting the copy - the model simply does not reproduce the
text exactly.

What does predict failure is how much text it tries to match:

| old_string size | calls | failed | fail % |
|---|---|---|---|
| 1 line | 111 | 36 | **32%** |
| 2-3 lines | 79 | 32 | 41% |
| 4-10 lines | 151 | 73 | 48% |
| 11+ lines | 54 | 36 | **67%** |

Median `old_string` is 5 lines when the edit fails and 3 when it succeeds. Separately, 303
of 395 edits were made on a file whose `read_file` had been truncated at some point, and 144
of those failed.

This is correlational - longer edits may be attempted on harder code - so the arm now
running is the test, not the claim. Step 5 of the prompt now asks for the shortest snippet
that appears exactly once, one line where possible and never more than three, forbids
retyping from memory, requires a fresh narrow re-read after a truncated read, and forbids
resending an `old_string` that already failed.

Measured on 32 tasks (~1.4 h quota), which gives roughly 100 edit calls - enough to see
45% move to 30%, where `resolved` at n=32 could not show anything. The /tmp fix also
confirms itself here: `write_file` does not appear in the v15 error table at all, against
54 path-traversal failures in v12.

### Quota

The user reports **4 h available**, more than the ~2.0 h I had estimated; my accounting was
low and the Kaggle UI is the authority. Spending 1.4 h on this arm leaves ~2.6 h.

## 23. v16: the edit-discipline prompt did nothing, and the manipulation check says why

Same 32 tasks as v14, only step 5 differs. 28.3 min, ~1.4 h quota.

| | v14 old step 5 | v16 new step 5 |
|---|---|---|
| resolved | 3 | 3 |
| produced any patch | 28 | 29 |
| touched the gold file | 20 | 18 |
| **edit_file calls** | **86** | **86** |
| **edit_file failed** | **40 (47%)** | **42 (49%)** |
| edits over 3 lines | 52% | 56% |
| median old_string lines | 4 | 4 |

Failure rate: z = -0.31, p = 0.76. **Manipulation check - share of edits over three lines:
z = -0.46, p = 0.65.**

The manipulation check is the result. The prompt asked for one-line `old_string`s and the
model produced the same distribution it produced before: same 86 edit calls, same median of
4 lines, same 52-56% over three lines. The instruction did not change the behaviour it
targeted, so **this run does not test whether shorter edits fail less**. It tests whether
step 5 can make E4B shorten its edits, and the answer is no.

That distinction matters for the paper. Reporting "shorter-edit instructions do not help"
would be wrong; what we measured is that the instruction is not followed. Without the
manipulation check I would have drawn the wrong conclusion from a p = 0.76.

The step-5 text is left in place - it encodes correct advice and costs about 60 prompt
tokens - but it is **inert** and must not be credited with anything.

This is the third instruction in this prompt that the model does not follow: step 4's repro
script (ignored by the base model, FINDINGS 20), lever 3 generally, and now step 5's edit
discipline. The pattern is that E4B follows the *shape* of the loop we give it and ignores
fine-grained procedural constraints. Levers that depend on the model obeying a detailed rule
are a bad bet; levers that change what the tools do, or what the loop is, are not.

### Quota

4 h reported available, 1.4 spent here, **~2.6 h left**.

## 24. The edit_lines skill: changing the tool instead of asking the model

Three prompt-level rules in a row have been measured inert (FINDINGS 20, 23). So this arm
does not ask the model to edit differently - it takes `edit_file` out of the tools list and
ships a skill that addresses lines by number.

`submission/skills/edit_lines/` runs `edit_lines.py <path> <start> <end> <new_text>`. The
caller supplies only the replacement, never the existing text, which is the thing the model
cannot reproduce: 150 of 177 `edit_file` failures were `old_string not found`. `read_file`
already prints the line numbers, so they are in front of the model when it decides to edit.

Two details that matter:

- Line numbers are 1-indexed and inclusive, matching `read_file`, and `end = start - 1`
  inserts without deleting.
- For a `.py` file the result must still `ast.parse`, or **nothing is written** and the
  original lines are printed back. A patch that does not compile cannot pass a hidden test,
  so refusing costs one call instead of the task.

Tested locally on all five paths before spending quota - replace, insert, a bad-indent
replacement (refused, file untouched), an out-of-range line, a missing file.

`EDIT_LINES = True` also drops `edit_file` from the agent's tools. That is deliberate: with
the tool still present, an ignored instruction would leave the arm indistinguishable from
v16 and we would learn nothing. `write_file` stays as a fallback. The cost of removing it is
interpretability - if this arm collapses, "line-addressed editing is bad for this model" and
"losing `edit_file` is bad" are not separable in one run - and the metrics that tell them
apart are the skill's own call count and refusal count, which the traces carry.

What would count as the mechanism working: the share of *failed* edit operations falling
well below 47%, with patch production holding near 28/32. Resolved at n=32 cannot show
anything and is not the test.

### 24a. v17 lost all 32 tasks to one character

The skill was called `edit_lines`. The harness validates SKILL.md frontmatter with pydantic:

```
ValidationError: 1 validation error for Frontmatter
name
  Value error, name must be lowercase kebab-case (a-z, 0-9, hyphens), with no leading,
  trailing, or consecutive delimiters [input_value='edit_lines']
```

`SubmissionValidationError` is raised while resolving skills, before the agent starts, so
every task died in the sandbox setup. 0.6 min, about 0.1 h quota, 32 rows of nothing. The
`error` column is empty for all 32 - the failure is in the harness log only, which is worth
remembering: an all-zero run with a blank error column means the agent never ran.

Renamed to `edit-lines`, and `build_nb.py` now parses every SKILL.md before writing the
notebook, checking the name is kebab-case and matches its directory. That is the second gate
added to this builder today, both for failures a free local check catches:

```
skill ok: edit-lines
skill ok: locate
31 cells, 0 syntax errors
```

Underscores are legal in the *script* filename, so `scripts/edit_lines.py` is unchanged -
only the skill name is constrained.

## 25. The skill scripts were addressing a path that does not exist (v18)

The `edit-lines` arm ran: 32 tasks, 2 resolved, **7 of 32 produced a patch** against 28 of 32
for the baseline. That is not a noisy difference, and the pre-registered criterion from
section 24 ("failed edit share well below 47%, patch production holding near 28/32") is not
merely missed - it cannot be evaluated, because **no edit ever took place**.

Every one of the 33 `edit-lines` invocations that reached the script returned

    ERROR: no such file: /workspace/fastapi/params.py

The repository is not at `/workspace`. It is at `/tmp/swegemma_sandbox_<id>/workspace`, one
sandbox per task, as the harness log shows. `/workspace` exists only inside the harness's own
path resolution for `read_file`, `write_file` and `edit_file`; a skill script is an ordinary
subprocess and sees the real filesystem. The agent prompt says `/workspace` and the model did
everything it was told; the script was pointed at a directory that was never there.

**The same bug has been in `locate` since it was written, and it silently disabled it.** Its
root defaulted to `"/workspace" if os.path.isdir("/workspace") else "."`, so it always took
the `.` branch, where `.` is the skill's own directory. Counting `locate` results across every
run that has traces:

| run | calls | "No matches" | indexed its own scripts/ | real repository hits |
|---|---|---|---|---|
| v15 (n=129) | 99 | 84 | 15 | **0** |
| v16 (n=32)  | 26 | 23 | 3  | **0** |
| v18 (n=32)  | 16 | 15 | 1  | **0** |

In the one-in-six case where it did return something, the top-scoring file was
`scripts/locate.py` itself, score 1.0.

This re-reads two earlier conclusions. The locate-arm comparison in section 11 is not
"with localisation help vs without"; it is **broken tool present vs absent**, and whatever it
measured was the cost of the extra tool call, not the benefit of localisation. And the
headroom analysis stands (localisation still gates everything: 13% resolved when a gold file
is read, 3% when none is) but the lever aimed at it has never actually been tried.

Fixed in both scripts with one layered resolver. Each sandbox builds its own venv, so when
the script runs under that interpreter `sys.executable` names the task's sandbox exactly,
which is decisive even with tasks running in parallel; then a walk up from the cwd looking
for a `workspace/`; then the literal `/workspace`; then a glob of `/tmp/*sandbox*/workspace`,
taken only when exactly one candidate matches, so two concurrent tasks can never silently
search each other's checkout. The chosen root is printed on every call (`# editing <path>
(found via sys.executable)`), so the next run's traces say which layer fired instead of
leaving it to be inferred. Tested locally against a mock sandbox layout: edit, parse-refusal
and missing-file paths all behave, and `locate` ranks a planted `super_len` at 25.1.

**What this costs: v17 and v18, about 1.5 quota hours, and the credibility of section 11.**
The lesson is the same one as v17's kebab-case crash, one level up. Both failures were in the
seam between my code and the harness, not in either one, and both were invisible to a test of
the script on its own. v17 I caught in 0.6 minutes because the harness refused to start.
This one ran to completion, filled in a plausible results table, and would have been read as
"line-addressed editing does not help this model" if the per-call outcomes had not been
checked. **A null result is not a measurement until the manipulation check passes** - section
16's rule, which I wrote, and which the edit-share check was supposed to be here.

## 26. The probe: the path fix works, and the real failure is escaping (v19)

8 tasks, 0.48 h wall (`machine_shape` is `NvidiaL4`, a single L4, so quota is wall clock,
not doubled). This was a manipulation check, not a measurement: 8 tasks cannot show a
resolve rate and no claim here rests on 0 resolved or 2 of 8 patches.

Four things were being checked. Two passed, two did not.

**1. The root resolver fires.** Every call now prints where it went:

    # editing /tmp/swegemma_sandbox_21ecabb8-88d_u2rjg25b/workspace/src/httpx/_parsers.py
    (root /tmp/swegemma_sandbox_21ecabb8-88d_u2rjg25b/workspace (found via cwd-walk))

`no such file` is gone - 0 occurrences against 33 of 33 in v18. Worth noting which layer
fired: **cwd-walk, not sys.executable**, so skill scripts are not run under the sandbox's own
venv. The layering is what saved this, and the printed note is what made it knowable.

**2. Edits reach the file.** 1 write, 14 refusals, 1 argparse rejection out of 16 invocations.

**3. The refusals have a single cause, and it is not the model's code.** Taking the `repr()`
of the argument as it arrived:

    '    def reset(self) -> None:\n        \\"\\"\\"\n        Resets the parser state...'

Those are **literal backslash-n and backslash-quote characters**, not newlines and quotes.
The model writes its escape sequences out as text, so a multi-line replacement arrives as one
physical line ending in a backslash, and the parse check refuses it with `unexpected character
after line continuation character` - which it was right to do; that text is not valid Python.
14 of the 15 refusals were this. The skill was working correctly on input that had been
mangled before it arrived.

Fixed by reading the argument both ways and keeping whichever leaves the file parsing. That
rule matters: a replacement that genuinely contains a backslash-n inside a string literal
parses as given, so it is used as given and never rewritten. Tested all five cases locally -
literal escapes, real newlines, a genuine `"a\nb"` preserved intact, quoted line numbers, and
an unparseable replacement still refused.

**4. The call signature is a second, independent problem.** 14 of 34 `run_skill_script` calls
were malformed before any of them reached a script: 7 omitted `skill_name`, 6 passed
`scripts/edit_lines.py` as `skill_name`, 1 passed the line number as `"123"`. The quoted
integer is now accepted; the other two are a prompt problem, not a code one, and SKILL.md now
states which argument is which with the exact error each mistake produces.

`locate` also regressed here, through my own over-strict disambiguation: with several
sandboxes on the box it refused with `more than one candidate`. cwd-walk is now treated as
decisive, since the script starts inside the task's own sandbox, so a `workspace/` found by
walking up from the cwd *is* that task's checkout. Verified locally against a layout with
two sandboxes present.

**Honest status: three defects deep in one lever, and no measurement yet of the thing it was
built to test.** Each was invisible until the one in front of it was cleared - the path bug
masked the escaping bug, which masked the signature bug. v18 would have been read as "line
numbers do not help this model" and every number in it would have been wrong. The probe cost
0.48 h and bought the knowledge that two of the three were there at all.

### 25a. The locate bug covers every live run, not three (Nov 2)

Section 25 reported the broken-`locate` count for the three runs whose traces were on hand.
The early runs' traces were still in `runs/`, so checking them cost nothing. The bug covers
**every live run this project has done**:

| run | arm | locate calls | "No matches" | indexed its own scripts/ | real hits |
|---|---|---|---|---|---|
| v5 | full | 20 | 20 | 0 | **0** |
| v6 | full + repro | 26 | 25 | 1 | **0** |
| v7 | no_skill | 0 | - | - | - |
| v8 | pipeline r1 | 25 | 18 | 7 | **0** |
| v9 | pipeline r2 | 25 | 17 | 8 | **0** |
| v15 | full, n=129 | 99 | 84 | 15 | **0** |
| v16 | full + edit discipline | 26 | 23 | 3 | **0** |
| v18 | edit-lines | 16 | 15 | 1 | **0** |
| **total** | | **237** | **202** | **35** | **0** |

237 invocations, zero real repository hits. **So the 2x2 ablation never compared "localiser
on" against "localiser off".** It compared a localiser that returned nothing against no
localiser at all, which is why `full` and `no_skill` were indistinguishable (FINDINGS 2,
McNemar p = 1.000) - the two arms were the same arm.

This is the sharpest version of the seam problem. The offline benchmark in section 1 is a
real measurement of a *working* locate: 60.5% file hit@3 over 129 tasks, reproducible on
CPU in about 0.1 s per task. The agent never once received those rankings. Offline
validation of a component and in-harness behaviour of that component were two different
things, and nothing in the resolve rate, the patch rate, the error columns or the harness
error count could reveal the gap. Only the skill's own stdout could, and until v18 nothing
read it.

## 27. Paper drafted; next run decided (Nov 2)

`paper/PAPER.md` drafts the paper-track writeup from measured results only, and
`paper/PAPER_REVIEW.md` holds the claim-evidence map (21 claims, each traced to a FINDINGS
section and a run directory), the eight claims we refuse to make and why, and the
five-dimension adversarial self-review. No GPU was used.

The story had to change. Applying the rule that every abstract and introduction claim must be
traceable to a measurement leaves no improvement claim standing, so the paper is a
measurement-validity contribution: the noise floor (FINDINGS 2, 20), the manipulation-check
requirement (23), and the seam-failure class with the 237-call locate audit (25, 25a). The
anchor is 10.9%, Wilson 6.6-17.4%.

**Next run, decided with the user: the retrieval ablation re-run with a working localiser,
both arms at n=129, ~8 quota-hours.** This is the comparison FINDINGS 25a showed we never
actually made. It is first in the queue ahead of the `edit-lines` arm (~1.4 h), on the grounds
that it converts the paper's largest hole into a result and the offline benchmark (60.5% file
hit@3) predicts the arm should separate if anything will.

## 28. The localiser works, and the probe found a second index bug (v20, Nov 7)

4 tasks, ~0.2 quota-h, run before committing 8 h to the retrieval ablation. The point was the
manipulation check: has the localiser ever actually localised?

**It has, for the first time in this project.** Both calls that reached the script returned
real repository definitions:

```
# searching /tmp/swegemma_sandbox_909f5c4b-b38_weolw_9v/workspace (found via cwd-walk)
Top files:
  src/requests/utils.py  (score 35.3)
  ...
Top definitions:
  src/requests/utils.py:133-196  def requests.utils.super_len
```

`super_len` is the correct target for that task. Against 237 prior calls with zero real hits,
the fix in FINDINGS 25 is confirmed in-harness, and the resolver reports `cwd-walk` rather
than `sys.executable`, so skill scripts are not run under the sandbox's venv and the layered
fallback is what is carrying this.

**Two defects the probe caught before the 8-hour spend.**

1. *The harness pollutes its own workspace.* While a skill runs, the harness materialises a
   wrapper `.adk_exec_<hash>.py` into `/workspace`, and `locate` indexed it. In the rich task
   it outranked every real file at score 45.0, burying `rich/console.py` at 4.7; in the
   requests task it placed third at 17.1. `locate` skipped hidden *directories* but not hidden
   *files*. Fixed and verified locally against a planted wrapper file.
   These files do **not** reach the patch - `patched_files` is clean in all 4 tasks - so this
   was a retrieval-quality bug, not a patch-corruption bug.
2. *`skill_name` is still dropped.* 2 of 4 skill observations were
   `Argument 'skill_name' is required.` The fix that worked for `edit-lines` (stating the call
   shape with the exact error each mistake produces) is now in locate's SKILL.md too.

Both fixes are in the build that Arm A is running, so the arm measures the localiser at its
best rather than at its most polluted. Neither fix was available to any earlier run, which is
one more reason v15 is not a clean control and the paired `no_skill` arm is being run.

0 of 4 resolved, which at n=4 means nothing and is not reported as a result.

## 29. The working localiser did not help, because the agent was asking it the documentation's question (v21, n=129)

Arm A is the first run in which `locate` worked inside the harness. It did not improve anything,
and the reason is a fifth seam failure of a new kind.

**Run:** `runs/v21/`, E4B, condition `full`, no adapter, all 129 dev tasks, concurrency 2,
3.5 h wall clock on a single L4. Traces and per-task logs committed (129 of each).

**The localiser works now.** 119 `locate` invocations, 96 returning a real ranking, 95 of 129
tasks with at least one real hit, against **0 real hits in 237 calls** across v5–v18
(FINDINGS 25, 25a). Every successful call resolved its root via `cwd-walk`, not
`sys.executable` — the layered fallback is what carries it, and my first guess was wrong.

**It did not help.** Paired on the same 129 tasks against v15, which had the same config and a
dead localiser:

| metric | v21 (locate works) | v15 (locate dead) | v21-only | v15-only | McNemar exact |
| --- | --- | --- | --- | --- | --- |
| resolved | 10 | 14 | 3 | 7 | p = 0.344 |
| touched a gold file | 71 | 82 | 11 | 22 | p = 0.080 |
| produced a patch | 116 | 115 | 11 | 10 | p = 1.000 |

The `wrong_place` band grew from 32 to 44. Nothing here is significant at 0.05, and the resolve
difference sits inside the noise floor (FINDINGS 2), so **this is not evidence that locate
hurts.** But it is clearly not the improvement the fix was supposed to buy.

**Why: 77 of 119 calls sent the example query from the documentation.** The query the agent
passed was `Session.merge_environment_settings verify` — the literal example string in
`SKILL.md` and in step 1 of `prompts/system.md` — in 77 of 119 invocations, 65%. Only 31
distinct queries appear across 119 calls, and the mean query is 2.4 words. The consequence is a
degenerate ranking: `fastapi/routing.py` was returned as rank 1 for 44 of 48 fastapi tasks, and
`rich/diagnose.py` for 23 of 37 rich tasks. The skill was answering the same irrelevant question
over and over.

**In-harness retrieval quality, measured against the gold files** (first `locate` call per task,
95 tasks with a usable ranking):

| | tasks | file hit@1 | file hit@3 | file hit@5 | touched gold | resolved |
| --- | --- | --- | --- | --- | --- | --- |
| query copied from the docs | 76 | 13.2% | 21.1% | 23.7% | 47.4% | 6.6% |
| query written from the issue | 19 | 42.1% | 63.2% | 68.4% | 57.9% | 5.3% |
| **pooled** | **95** | **18.9%** | **29.5%** | **32.6%** | — | — |
| offline benchmark, raw problem statement, 129 tasks (FINDINGS 1) | 129 | 40.3% | 60.5% | — | — | — |

hit@3, own words vs copied: two-proportion z = 3.60, **p = 0.0003**.

Two things follow. First, the component was never the problem: when the agent writes its own
query, in-harness hit@3 is 63.2%, which reproduces the 60.5% the offline benchmark measured on
all 129 tasks. The offline number was achievable; it was simply never requested. Second, the
19-vs-76 split is **observational, not randomised** — the agent may have written its own query
precisely on issues that handed it good identifiers, so 63.2% is confounded upward. The offline
benchmark is the independent corroboration that keeps this from resting on the split alone.

**The failure class.** The four seam failures in FINDINGS 25–28 were all defects in the boundary
between a component and its harness. This one is different: every path resolved, every call
succeeded, and the skill ranked exactly what it was asked to rank. The defect is that the
**offline benchmark fed the component an input the deployed system never produces.** A benchmark
is a claim about an input distribution as much as about a mechanism, and `locate`'s 60.5% was
measured on the raw problem statement while the deployed agent sends 2.4 words. Call it a
benchmark-input mismatch. Its detection protocol is one line: log the arguments your component
actually received in production and compare their distribution to the benchmark's inputs.

**It was caused by the fix for the previous defect.** The concrete example call was added to
`SKILL.md` to stop the `INVALID_ARGUMENTS` failures (FINDINGS 28), and it worked on its own
terms — but a worked example is a strong prior for a 4B model, and it copied the example
verbatim rather than treating it as a template. `git log -S` puts that example string in the
very first commit, so **every run carried it**; it was inert for as long as `locate` was broken
and became the binding defect the moment `locate` started working. Fixing one seam failure
unmasked the next. The v20 probe already contained the evidence — 2 of its 4 calls used the
canned query — and I read the skill's output without reading its input.

**Also still open:** 22 of 119 calls (18%) omitted `skill_name` and failed with
`Argument 'skill_name' is required.` The error table added to `SKILL.md` in FINDINGS 28 reduced
this but did not fix it. One call passed a repository path as `file_path` and got
`SCRIPT_NOT_FOUND`. 29 of 129 tasks never called `locate` at all.

**Retrieval is not the dominant gate anyway.** 62 of 129 tasks ended in `right_place_wrong_patch`
and resolve did not move with hit@3 (6.6% vs 5.3%). Better localisation is necessary and plainly
not sufficient: the repair gate, and the 45% edit failure rate behind it (FINDINGS 22), is where
the mass is.

**The fix, applied and verified locally.** `locate` now echoes `# query: <...>` on every call so
the input is always in the trace, and refuses a query that matches the documentation's example
text, printing an instruction to re-query from the issue instead of returning a plausible wrong
ranking. `SKILL.md` and `prompts/system.md` now carry the call shape with a placeholder
(`"<names and error text from this issue>"`) instead of a copyable query, and say that example
text is refused. Verified on this machine: the canned query exits 2 with the instruction, a real
query searches normally. Not yet measured in-harness.

## 30. The repair gate, measured from committed traces: a third of edit failures are non-uniqueness, and the size gradient does not replicate (v21, 409 calls)

Reproduce with `python -I kaggle/audit_edits.py runs/v21/traces`. This is the first time these
call-level numbers come from a committed trace set rather than a scratch directory, which was
the artifact gap the paper's section 4.2 rested on.

**409 `edit_file` calls: 202 ok, 192 error, 15 carrying no status.** Failure rate over the 394
calls with a status is **48.7%**, an independent replication of the 45% measured on v15's 395
calls (FINDINGS 22). Two runs, two trace sets, the same answer: roughly half of this agent's
edits do not apply.

| failure reason | calls | share of failures |
| --- | --- | --- |
| `old_string not found` | 121 | 63.0% |
| `old_string not unique` ("occurs N times") | 68 | 35.4% |
| flexible match hit several locations | 2 | 1.0% |
| old and new string identical | 1 | 0.5% |

**Non-uniqueness is a third of the failures, and that is new.** On v15 the breakdown was 150 of
177 on `old_string not found`, with uniqueness a minor mode; here it is 35.4%. Both modes are
removed by construction if an edit is addressed by line number instead of by matching a string,
which is the whole premise of the `edit-lines` skill. So 98.4% of the observed failure mass is
in principle addressable by the intervention — which is an argument for running that arm, not
evidence that it works. `edit-lines` has never produced a measured end-to-end result: v18 was
void on the `/workspace` defect and v19 had 14 of 15 edits refused on escape sequences.

**The size gradient does not replicate, and the paper overstates it.**

| `old_string` size | calls | failed | rate | v15 (FINDINGS 22) |
| --- | --- | --- | --- | --- |
| 1 line | 140 | 64 | 45.7% | 32% |
| 2-3 lines | 96 | 41 | 42.7% | — |
| 4-8 lines | 105 | 46 | 43.8% | — |
| 9+ lines | 68 | 41 | 60.3% | 67% |

v15 showed a monotonic 32% to 67% climb across bands. Here the first three bands are flat
within 3 points and only the 9+ band is elevated. The honest reading is a **threshold at long
edits, not a gradient**: short edits are not safer than medium ones. Claim C8 in
`paper/PAPER_REVIEW.md` ("edit failure scales with edit size, 32% to 67%") is therefore too
strong and must be rewritten as "edits of 9 or more lines fail more often; below that the rate
is flat", with both runs' tables shown. The prompt instruction built on the old reading — keep
`old_string` to one line where possible — has no support in this run.

**It is still not a read-before-edit problem.** All 192 failed edits were on a file the agent
had already read in that same task, replicating FINDINGS 22's 394-of-395. The model is reading
the file and still cannot reproduce a string from it.

**The harness has its own unescape fallback.** Of the 202 successful edits, 177 matched exactly,
**19 matched only after the harness unescaped the model's string**, 3 by regex and 3 by flexible
whitespace. So literal escape sequences in tool arguments (FINDINGS 26) are frequent enough for
the harness to carry a repair path for them, and 9.4% of successful edits depend on it. That
corroborates the escape defect from an independent direction.

**Spread across tasks:** 128 of 129 tasks attempted at least one edit, and in 9 of them every
edit failed. The remaining damage is partial: tasks land a patch but not the right one, which is
why 62 of 129 end in `right_place_wrong_patch` while 116 produce a patch.

**Caveat on the 15 statusless calls.** They are counted out of the rate rather than guessed at.
They are 3.7% of calls, so they cannot move the 48.7% by more than about two points either way.

## 31. The LoRA was never evaluated under a working prompt, and the density bias survived stratification

Two corrections to the record, both of which make the adapter a live question rather than a
closed one. No GPU spent on either.

**Both evaluations that condemned the adapter were confounded.** v11 and v12 ran against a
system prompt whose step 4 told the agent to write a reproduction script to `/tmp`, which
`write_file` cannot do (FINDINGS 18). In v12's traces that produced 54 of 56 `write_file` calls
failing on `Path traversal detected` and **15 of 15 `edit_file` calls failing**, i.e. 100%. A
run in which no edit can land cannot produce a patch, so v12's 0/32 patches measures the broken
instruction, not the adapter. v11 almost certainly shares the defect; its 256 `/tmp` writes were
never outcome-checked.

That instruction is fixed (step 4 is now reproduce-inline with `python3 -c`), along with the
`/workspace` skill path (FINDINGS 25), the escape handling (26), harness workspace pollution
(28) and the canned query (29). **So the adapter has never been evaluated under a scaffold where
the tools work.** The verdict "the adapter makes the agent worse" (FINDINGS 13) stands only for
the scaffold it was measured in, and that scaffold had at least two defects fatal to editing.

**The verbosity bias survived action stratification.** FINDINGS 15 replaced density sorting with
stratification by action, but the selection still sorted by density *inside* each action class
(`build_train_nb.py:316`), so the windows kept were the wordiest examples of each action. Median
assistant prose over the full set is 105 characters against 886 in the density-selected set
(FINDINGS 15), and verbosity is the measured v11 failure mechanism: 317 s against a 300 s cap
and 28 tool calls against the baseline's 15. Fixing the mix without fixing the bias left the
mechanism in place. Selection is now **uniform at random within each action class**
(`SELECT_BY = 'random'`, with `'density'` kept to reproduce v11 exactly).

**Rejected, because it is already measured.** A budget-aware filter keeping only trajectories
that reach an edit within ~15 tool calls would buy nothing: FINDINGS 15 measured `calls_before`
at median 13, mean 12.3, max 29, against a baseline agent averaging 15 calls. The windows
already sit where the agent operates, and the budget-position hypothesis of FINDINGS 13 was
tested and found wrong.

**The cost table was overstated by 2x everywhere.** Every quota estimate for training doubled
the wall clock for an L4x4 machine, but these kernels run `machine_shape: NvidiaL4`, a single
L4, which bills at wall clock. Measured in the v11 train run: 7.23M tokens at 389 tok/s in
309.5 min = **5.16 h**, against the 9.9 h the table projected for 900 windows. Corrected:

| windows | tokens | quota h (measured rate) |
| --- | --- | --- |
| 544 | 4.24M | 3.0 |
| 900 | 7.04M | 5.0 |
| 1100 | 8.60M | 6.1 |
| 2725 | 25.0M | 17.9 |

So a corrected retrain plus a 129-task paired evaluation is about 8.7 quota-hours, not the ~15
the old table implied. The adapter already trained (900 action-stratified windows, rank 16,
loss 3.74 to 0.76) is intact in `gemma4-train`'s output, so **testing the existing adapter costs
evaluation time only.**

**Order, and the manipulation check.** Probe the existing adapter first under the corrected
prompt. It is cheap and it is the control: the retrain targets verbosity, so the retrained
adapter is only interpretable against a measurement of how verbose the density-selected one is
under the same prompt. Before reading resolve on either, check that the intervention moved the
behaviour it aimed at - median assistant prose per turn, tool calls per task, seconds per task.
FINDINGS 23 is the precedent: a null outcome with no manipulation check is not a measurement.

## 32. The edit-lines arm is not worth 3.5 hours: 0 of 31 calls wrote anything (v22, 8-task probe)

`runs/v22/`, E4B, `full` + `EDIT_LINES=True` (which removes `edit_file` and substitutes the
`edit-lines` skill), 8 tasks, 0.3 h. The third probe in a row to pay for itself.

**Outcome: 0 resolved, 6 of 8 produced no patch**, and the two patches that appeared were
18,415 and 27,575 characters against v21's 4,214-character mean.

**Nothing was written by the skill. 0 of 31 `edit-lines` calls reported a write.** The calls
fail in three distinct ways, and only one of them is the skill's fault:

| failure | calls | cause |
| --- | --- | --- |
| `SCRIPT_NOT_FOUND` | 14 | `file_path` was set to the *file to edit* (`fastapi/param_functions.py`, `src/httpx/_parsers.py`) instead of `scripts/edit_lines.py` |
| `REFUSED: the result would not parse` | 15 | the syntax gate rejected the edit |
| invented tool name | 1 | the model called `function_name: "edit-lines"` directly, which is not a tool |
| other | 1 | |

**The 14 `SCRIPT_NOT_FOUND` calls are an API-shape trap, not a model failure.** In
`run_skill_script`, `file_path` names the *script inside the skill*, while the task at hand is
"edit this file". The parameter name invites exactly the substitution the model made, and it
made it on 45% of calls. More documentation is not the fix: FINDINGS 29 is what happens when
documentation is made more concrete.

**Some of the 15 refusals are the gate working correctly.** One asked to replace blank line 136
of `src/requests/utils.py` with an indented statement, which cannot parse; refusing it is right,
and under plain `edit_file` that edit would have silently produced a broken file. But the error
message reports the failure of the *raw* reading even when the unescaped reading was tried and
also failed, so the model is told "unexpected character after line continuation character" -
unactionable - and it retried byte-identical calls three and four times in a row.

**The huge patches are the fallback, and they are worse than failing.** With `edit_file` removed
and the skill unusable, the model fell back to `write_file` and rewrote whole files: both
patches touch exactly one real source file (`src/httpx/_parsers.py`, `rich/style.py`) and are 4
to 6 times the size of a normal patch. No cache or scratch pollution is involved. A whole-file
rewrite by a 4B model essentially never preserves correctness, so removing `edit_file` traded a
48.7% per-call failure rate (FINDINGS 30) for a near-certain whole-task failure.

**Decision: the `edit-lines` n=129 arm is cancelled**, saving 3.5 quota-hours. `edit_file` stays.
This closes the intervention that FINDINGS 30 argued for on paper - 98.4% of edit failures are
`old_string` matching problems that line addressing removes by construction - and the reason it
fails is not the premise but the call shape. Any future attempt must reduce the call to
something a 4B model can emit reliably, which means fewer arguments, not better docs; the four
positional arguments plus two named ones are beyond it. Worth noting for the paper: this is the
third consecutive case where an intervention was defeated by the seam rather than by its idea.

**Honest limit:** n=8, so the 0/8 resolve is not a measurement of resolve. The call-level
evidence is what carries this - 31 calls with 0 writes is decisive on its own terms, and that is
why the instrumentation matters more than the task metric at this sample size.

## 33. Under a working prompt the adapter is still catastrophic, and verbosity is confirmed as the mechanism (v23, 8-task probe)

`runs/v23/`, E4B + the v11 density-selected adapter, `full` condition, the corrected prompt, 8
tasks, 0.3 h. The adapter loaded and served: `discovered adapters: ['main_lora'] ranks [16]`.
This is the first evaluation of the adapter under a scaffold whose tools work (FINDINGS 31).

**The manipulation check first**, paired on the same 8 tasks against v21's no-adapter run with
the same prompt. The adapter's hypothesised failure mode was verbosity, so this is the
measurement that has to come before any outcome metric:

| | adapter | base (v21) | ratio |
| --- | --- | --- | --- |
| median assistant prose, chars/turn | 1,200 | 637 | **1.9x** |
| mean assistant prose, chars/turn | 2,486 | 1,203 | 2.1x |
| mean seconds/task | 187.0 | 84.2 | 2.2x |
| mean tool calls/task | 5.8 | 8.4 | 0.7x |

**The mechanism is confirmed directly rather than inferred.** The adapter writes roughly twice
as much prose per turn, takes twice as long, and makes *fewer* tool calls while doing it. It is
spending the budget on narration instead of actions. FINDINGS 13 guessed this from timings; this
measures the prose itself.

**The outcome, on the same 8 tasks:**

| | adapter | base (v21) |
| --- | --- | --- |
| produced a patch | **0/8** | 8/8 |
| touched a gold file | 0/8 | 4/8 |
| resolved | 0/8 | 1/8 |

Patch production is completely separated: 8 discordant pairs, all in the same direction,
**McNemar exact two-sided p = 0.0078**. So although n=8 cannot measure resolve, it is more than
enough for this metric - complete separation at n=8 is significant, and no larger run is needed
to establish that this adapter destroys patch production.

**What this settles and what it does not.** FINDINGS 31 showed the v11 and v12 verdicts were
confounded by a prompt instruction that made editing impossible, so the adapter's badness was
not established. It now is, under a working prompt, with the mechanism measured. The withdrawal
in FINDINGS 31 stands for the *old evidence*; this is new evidence reaching the same conclusion
for a reason we can act on.

**The falsifiable prediction, stated before the retrain is evaluated.** Selection is now uniform
at random within each action class rather than densest-within-class (FINDINGS 31), and the
training windows' median assistant prose differs sharply by selection rule: 886 characters in
the density-selected set against 105 over the full set (FINDINGS 15). The adapter's output
tracks its training distribution - 1,200 against a 637 base. So if verbosity is caused by the
density bias, the retrained adapter should produce **shorter** turns than the v11 adapter, and
plausibly shorter than the 637-character base, with seconds/task falling back toward 84 and
patch production recovering toward 8/8. If prose stays near 1,200, the cause is distillation on
this data at all, not the selection rule, and no amount of resampling will fix it - in which
case lever 2 should be abandoned for this dataset rather than retried a third time.

Retrain pushed as the **separate kernel `gemma4-train-rand`**, not a new version of
`gemma4-train`, because a Kaggle kernel keeps only its latest output and overwriting would have
destroyed the v11 adapter - 5.16 GPU-hours that cannot be re-derived and the control for this
comparison. Both adapters now stay mounted, and `ADAPTER_KERNEL` in `kaggle/build_nb.py` selects
between them **by exact kernel name with an assert on a single match**. The previous glob sorted
on `'gemma4-train' not in q`, which ranks `gemma4-train` and `gemma4-train-rand` equally because
the first is a substring of the second, and alphabetical order would then have silently
evaluated the old adapter while the run name said otherwise - another clean, plausible, wrong
results table of exactly the kind FINDINGS 25-29 are about.

## 34. The agent has the test signal and discards it, because our prompt told it to (v21, verified independently)

Reproduce with `python -I kaggle/audit_testfeedback.py runs/v21/traces`. Found by the paper
session and re-measured here before being accepted.

| | tasks | share |
| --- | --- | --- |
| ran `pytest` or `unittest` at least once | 114 | 88.4% |
| **saw a failing test** | **72** | **55.8%** |
| **edited again after seeing one** | **10** | **7.8%** |

So 62 tasks watched their own fix fail and submitted anyway. The agent is not blind to
verification; it acquires the signal in 88% of tasks and then discards it.

**Correction: that 62 is not the `right_place_wrong_patch` 62.** Both sets have 62 members and I
asserted they were the same tasks. They are not - inferring identity from equal counts is
exactly the error this file keeps documenting. Reproduce with
`python -I kaggle/audit_redset_overlap.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv`:

| | tasks |
| --- | --- |
| submitted on red, never retried | 62 |
| band is `right_place_wrong_patch` | 62 |
| **intersection** | **32** |
| red-no-retry but not `right_place_wrong_patch` | 30 |
| `right_place_wrong_patch` that did not submit on red | 30 |

The red-no-retry set decomposes as 32 `right_place_wrong_patch`, 20 `wrong_place`, 5 `no_patch`
and **5 resolved**. So the clean target for a retry loop is **32 tasks, not 62**: in the 20
`wrong_place` cases the agent is repairing the wrong file and more attempts mostly buy worse
patches, and the 5 resolved are tasks where submitting on red was *right* - the chosen test was
wrong and the patch was not - which a retry loop can break. The optimistic bound is the union of
the two sets, 92 of 129.

**And the other 30 `right_place_wrong_patch` tasks fail a different way.** Decomposing all 62 of
that band by what the agent's own testing did: 32 (51.6%) saw red and submitted anyway, **19
(30.6%) ran a test that PASSED** and still failed the hidden tests, 6 (9.7%) never ran a test,
and 5 (8.1%) saw red and retried. That 19 is test *selection*, not test *response*, and the
step 6/7 change does nothing for it - step 3 takes whatever
`grep -rn "<function name>" tests/ | head -5` returns first. A separate lever, not yet attempted.

**Denominators, so the paper stays consistent:** 10 of the 72 who saw a failure retried = 13.9%;
10 of 129 overall = 7.8%. For "does the agent respond to a red test", 13.9% is the right one.

**The cause is our own step 6**, which ended: "Ignore failures your change did not cause." That
clause cannot be evaluated by a 4B model - deciding whether a failure is caused by your edit is
the hard part of the task - so it reads as permission to submit on red. Step 7 reinforced it
with "Always submit, even if unsure." Together they instructed the agent to stop at the first
patch regardless of whether it works.

This is the same shape as FINDINGS 29: a prompt written to prevent one failure (wasting budget
chasing unrelated test failures) caused a larger one. It is the seventh defect in this class and
the third where the fix for an earlier problem created the next.

**The prompt is changed** - step 6 now requires reading the assertion and returning to step 5 up
to twice, and narrows "unrelated" to collection and import errors naming untouched modules;
step 7 submits once the test passes, two repairs are spent, or only unrelated failures remain.

**Three honesty constraints on this result.**

1. **It entered the build untested.** The change was committed by the paper session, which owns
   `paper/` and not `submission/`, while a retrain was in flight. I kept it rather than
   reverting, because the evidence is strong and the old clause is plainly wrong, but the next
   129-task arm therefore carries **two** unmeasured changes - this prompt fix and the locate
   query guard of FINDINGS 29. A positive result from that arm cannot be attributed to either
   without a follow-up ablation. That is the same confound that cost us the Arm A comparison
   this morning, and it is recorded here rather than discovered later.
2. **The 55.8% / 7.8% split measures our prompt, not the model.** It was collected under an
   instruction that actively told the agent to ignore failures, so it supports "our own
   instruction discarded the verification signal in 62 tasks" and not "4B agents ignore test
   feedback". The latter needs the fixed prompt measured in-harness.
3. **Retrying is not free, and may be negative.** Mean tool calls in v21 was 12.5 against a
   45-call cap and mean 109s against a 300s cap, so there is headroom for two more attempts -
   but 48.7% of edit calls fail (FINDINGS 30), so two retries may buy two more failures. Two
   measured cautions: **0 of the 10 tasks that retried spontaneously in v21 resolved** (n=10 and
   unguided, so not evidence the loop fails, but no evidence it pays), and 5 tasks in the
   red-no-retry set resolved *because* they submitted on red, which a mandatory retry loop
   endangers. The addressable mass is 32 tasks and the downside is real.

## 35. The traces cannot be published, but the call-level tables can be made reproducible anyway

The paper promises a public notebook for the Verifiability criterion, and every call-level table
in it is computed from agent traces. Measured obstacle: **`runs/v21/traces` embeds 644,514
characters - 629 KB - of verbatim task problem statements**, a mean of 4,996 per task, taken
straight from Google's `tasks.jsonl`. `.gitignore` already refuses to redistribute that file
under the competition rules, so publishing the traces as a Kaggle dataset would redistribute the
same text by another route. The paper session's verified dataset list was 266 files and 20 MB, of
which 257 are traces.

**Resolution: publish the derived rows, not the traces.** `kaggle/export_calls.py` writes one
row per tool call containing only what the audits actually consume - tool name, status, error
class, `old_string` line count, the harness's match strategy, the skill and script names, and
two booleans about whether a `locate` query matched the documentation example and whether a
ranking came back. No problem statement, no file contents, no model prose. The longest field in
the output is 180 characters and holds repository file paths, which are public open source rather
than competition data.

`runs/v21/calls.csv`: 1,791 tool calls over 129 tasks, 92 KB, against 9.4 MB of traces. Every
number the paper quotes recomputes from it exactly:

| table | from traces | from `calls.csv` |
| --- | --- | --- |
| edit failure rate | 48.7% (192/394) | 48.7% (192/394) |
| `old_string not found` / not unique | 121 / 68 | 121 / 68 |
| match strategy exact/unescaped/regex/flexible | 177/19/3/3 | 177/19/3/3 |
| size bands 1 / 2-3 / 4-8 / 9+ | 45.7 / 42.7 / 43.8 / 60.3% | 45.7 / 42.7 / 43.8 / 60.3% |
| locate calls, canned queries | 77 of 119 | 77 of 119 |
| locate calls returning a ranking | 96 | 96 |

**The honest limitation, which the paper must state rather than imply around.** A reader can
recompute every table the paper prints. A reader cannot derive a *new* claim from the raw
traces, because the raw traces are not available. That is weaker than full artifact release and
the writeup should say so in those words, alongside the reason - the competition's own data
rules - so the gap reads as a constraint we respected rather than one we hid.

**Not published.** Whether to publish at all is the user's decision, not ours: it is
outward-facing, it exposes method and measured results to competitors on the same leaderboard
before the Dec 2 deadline, and the redistribution question above is exactly why it needed
checking first. The artifact is prepared and sitting in the repository either way.

## 36. Four sessions, four answers, one cause: the harness moves a command's output between fields

"How many tasks saw a failing test" was answered 72, then 40, then 52, then 13 before anyone
wrote the definition down. All four came from the same 129 committed traces. The cause is a
seam failure in the *analysis* layer, the eighth instance of the class and the first on our side
of the harness rather than the agent's.

**The defect.** A `run_command` result is shaped differently depending on the exit code:

| exit | keys returned | where pytest's output is |
| --- | --- | --- |
| zero | `stdout`, `stderr`, `exit_code`, `status` | `stdout` |
| non-zero | `status`, `error_type`, `error_message`, `details` | **`error_message`**, and there is no `stdout` key at all |

76 of v21's 144 test runs take the second shape - which is unsurprising, since a run that
reports failures exits non-zero, so **the failing tests are exactly the ones whose output moves**.

Every wrong answer follows from this. Matching `FAILED|failed|error|Error|Traceback` against the
whole observation JSON catches the moved output but also matches the envelope's own
`"status": "error"`, and pytest exits non-zero when it collects nothing, so "collected 0 items",
"no tests ran" and a 90-second timeout all arrive labelled as errors: that is the 72. Reading
`stdout` only avoids the envelope but silently drops all 76 moved runs, leaving 81 of 144 runs
unclassifiable: that is the 13. Neither implementation was obviously broken from its output; both
produced a complete, plausible table.

**Canonical definitions now live in `kaggle/audit_verification.py`** and nothing else should be
used. A test run is a `run_command` mentioning pytest or unittest; it is classified from the
command's own text - `stdout` plus `stderr` when present, otherwise `error_message`, and never
from `status` or `error_type`; a task's outcome is its **last non-vacuous run**, because that is
the signal the agent held when it chose to submit; `vacuous` (collected nothing, ran nothing,
timed out) and `unknown` are their own classes and are printed rather than folded away, and the
classes reconcile visibly to 129.

| task verification outcome | tasks |
| --- | --- |
| last real test was **red** | 41 |
| last real test was green | 32 |
| ran tests, **every run vacuous - no signal at all** | 28 |
| unclassifiable | 13 |
| never ran a test | 15 |
| total | 129 |

Of the 41 red tasks: **30 submitted without editing again**, 11 edited again, 3 resolved anyway
despite red, and **1 of the 11 retries resolved**. This agrees with the paper session's
independent corrected figures (40 red, 32 no-retry, 8 retried) to within a few tasks; the
residual gap is the 13 unclassifiable tasks and boundary choices, and that is now the honest
error bar on this metric rather than a disagreement.

**Consequences for the prompt arm.**

1. The step 6/7 retry change targets **about 30 tasks**, not 62 and not 72. My earlier figure
   was inflated twice over - once by conflating two equal-sized sets (FINDINGS 34 correction) and
   once by this field-shape defect.
2. **28 tasks ran tests and got no signal at all**, a group almost as large as the retry target.
   A "route red back to step 5" rule does nothing for them, because their tests never go red -
   they sail through as a pass. A `collected 0 items` guard, which is one prompt line telling the
   agent that collecting nothing is a failed verification rather than a success, plausibly buys
   more than the retry loop and costs the same.
3. **The manipulation check for any future arm is whether the agent's chosen test collects
   anything.** Without it a null on the retry fix is uninterpretable, for exactly the reason
   FINDINGS 23 gives: 28 of 129 tasks cannot respond to an instruction about failing tests.
4. Retrying is not purely futile after all - 1 of 11 resolved - but 3 tasks resolved *while*
   submitting on red, so a mandatory loop has something to break as well as to gain.

**The carry-forward lesson.** Our own detection protocol would have caught this on day one:
group calls by outcome code, then read what the codes mean. Nobody did, through four
implementations and into a paper draft, because each implementation's output looked reasonable.
A harness envelope is not the component's result - the same confusion as `/workspace` in
FINDINGS 25, and the strongest evidence yet that the seam-failure class generalises beyond the
agent to the tools we use to measure it.

## 37. Edit failure is U-shaped, and the rule we shipped steered edits into the worst band

A denominator bug in my own `kaggle/audit_edits.py` hid this. The script incremented each size
band's denominator for every `edit_file` call but could only count failures among the 394 with a
status - and **all 15 statusless calls carry a one-line `old_string`**, so the 1-line band was
scored 64/140 = 45.7% when it is 64/125 = **51.2%**. One wrong denominator in one band turned a
U-shaped curve into a false threshold. Found by the paper session recomputing from
`runs/v21/calls.csv`; verified here from the traces independently, and both paths now agree.

| `old_string` | calls | failed | rate | `not found` | `not unique` |
| --- | --- | --- | --- | --- | --- |
| 1 line | 125 | 64 | **51.2%** | 20.0% | **30.4%** |
| 2-3 lines | 96 | 41 | **42.7%** | 31.2% | 9.4% |
| 4-8 lines | 105 | 46 | 43.8% | 32.4% | 11.4% |
| 9+ lines | 68 | 41 | **60.3%** | **47.1%** | 13.2% |

**Two opposing mechanisms, and the minimum is in the middle.** A one-line snippet is frequently
not unique - non-uniqueness is 30.4% of 1-line calls against 9-13% everywhere else - so the edit
is rejected for matching several places. A nine-line snippet cannot be reproduced character for
character from a truncated `read_file`, so `not found` climbs to 47.1%. Failure is lowest at 2-8
lines, where a snippet is distinctive without being long enough to mistype.

**Our own prompt made this worse.** Step 5 said "Keep `old_string` to ONE line where you can and
never more than three", which steers every edit into the 51.2% band or the 42.7% one and forbids
the 4-8 range entirely. That instruction was written on the strength of FINDINGS 22's apparent
32%-to-67% monotonic gradient, which FINDINGS 30 found did not replicate and which this finding
now explains: the gradient was an artifact of the same kind of band accounting. So a prompt rule
was derived from a measurement error, shipped, and left in place across every run since.

The rule now reads: make `old_string` **two to eight lines**, long enough to appear exactly once
and no longer, with an explicit warning not to shrink to one line "to be safe". Unmeasured
in-harness.

**That is the third unmeasured change now sitting in the build**, with the locate query guard
(FINDINGS 29) and the step 6/7 retry rule (FINDINGS 34). The next 129-task arm therefore tests a
*configuration*, not a hypothesis, and no single change can be credited if it gains. That is a
deliberate trade: the user's priority is competition score over clean attribution, and all three
changes are individually supported by call-level evidence from 394-1,791 calls rather than by
task counts. If the arm gains, the cheapest ablation order is the locate guard first - it is the
only one of the three with no direct behavioural evidence behind it yet, since FINDINGS 29's
63.2% comes from an observational split rather than an intervention.

**Pattern worth naming:** three of the last four defects were in the *measurement* code, not the
agent - the band denominator here, the output-field confusion in FINDINGS 36, and the set-identity
error in FINDINGS 34. Every one produced a plausible table, and two of them became prompt rules.
The seam-failure class applies to analysis scripts at least as strongly as to agents, and an
analysis script has no test suite at all.

## 38. The collected-nothing guard: 28 tasks that no red-test rule can reach

FINDINGS 36 split the 129 tasks by what their own testing told them. The group that matters for
the next arm is not the red one:

| group | tasks | can a red-test rule help it? |
| --- | --- | --- |
| last real test red, submitted without retrying | 30 | yes - this is the retry rule's target |
| **ran tests, every run vacuous: no signal at all** | **28** | **no - the test never goes red** |
| last real test green but task failed | 32 | no - wrong test chosen |
| never ran a test | 15 | no |

The 28 are the sharp case. They ran a test command, the harness returned a non-zero exit, and
the output said `no tests ran`, `collected 0 items`, or a collection or import error - so pytest
never executed a single test of their patch. A rule that routes a failing test back to the edit
step cannot touch them, because their verification never fails; it comes back empty and reads as
success. They are 22% of the benchmark and almost as large as the retry rule's 30-task target.

**Fix applied to step 6, one sentence:** a test that ran nothing is not a pass; `no tests ran`,
`collected 0 items` or a collection error means verification did not happen and the path given
to pytest has no tests in it, so find the real test file with `ls tests/` or
`grep -rln "<identifier>" tests/` and run that.

Why this is a better bet than the retry loop, on the evidence available:

- It addresses 28 tasks with one prompt line and no loop, against 30 for the retry rule.
- **It cannot break anything.** The retry rule endangers the 3 tasks that resolved *while*
  submitting on red - submitting on red was correct there, because the chosen test was wrong and
  the patch was not. Telling the agent that an empty test run is not a pass has no such downside.
- The retry rule's own evidence is weak in both directions: 1 of 11 spontaneous retries resolved.
- Both are prompt lines addressing **disjoint** task sets, so there is no reason to choose
  between them. Both are in the build.

That makes **four** unmeasured changes in the next arm - the locate query guard (29), the step
6/7 retry rule (34), the edit-size rule (37) and this. The arm tests a configuration against
v21's 10/129, and if it gains, nothing can be credited individually without ablation. Recorded
as a deliberate trade under a competition-first priority, with the ablation order being the
locate guard first (weakest direct evidence), then the retry rule (known downside), keeping the
edit-size and collected-nothing rules, which rest on 394 calls and 28 tasks respectively.

**The manipulation check for the arm, fixed in advance:** whether the agent's chosen test
collects anything. `kaggle/audit_verification.py` already reports the all-vacuous class, so the
check is to confirm that class shrinks from 28. If it does not, any null on the retry rule is
uninterpretable, because 28 of 129 tasks cannot respond to an instruction about failing tests at
all. This is the FINDINGS 23 discipline applied before the run rather than after it.

## 39. A kernel's identity, its name, and its mount path are three different things

Two days of GPU scheduling were spent learning that Kaggle's kernel identity model is not what
the API surface suggests. Both lessons cost a run.

**1. A pulled metadata file carries the kernel's identity, not its `id` field.** To preserve the
v11 adapter while retraining, I pulled `gemma4-train`'s metadata, changed `id` to
`sohanw23/gemma4-train-rand`, and pushed - expecting a second, separate kernel. Kaggle treated it
as the next **version of the same kernel and renamed it**. The push said "Kernel version **12**
successfully pushed" rather than version 1, which was the tell and which I read past, and
`sohanw23/gemma4-train` now returns 404. The v11 adapter's only surviving copy was an incidental
download taken earlier in the session for an unrelated check; the repository copy had been
deleted in deference to `.gitignore`'s `*.safetensors` rule. **To create a genuinely new kernel,
write its metadata from scratch.** Never use a kernel's output as storage for anything
irreplaceable: both adapters are now force-added under `adapters/`, with `adapters/README.md`
recording why they override the ignore rule.

**2. The mount directory keeps the original slug, so the path cannot identify the adapter.** The
renamed kernel's output still mounts at `/kaggle/input/gemma4-train/`, not
`/kaggle/input/gemma4-train-rand/`. So after the rename, that directory contains the **retrained**
adapter while its name says the opposite, and `kernel_sources` must name `gemma4-train-rand`
while `ADAPTER_KERNEL` must name `gemma4-train`. Both adapters are rank 16 with identical file
lists, so neither the path nor the rank nor the file names distinguish them.

**The exact-name assert added in FINDINGS 33 earned itself here.** It fired and stopped the run:

```
AssertionError: expected exactly one adapter from kernel 'gemma4-train-rand'; attached
candidates: ['/kaggle/input/competitions/.../sample_submission/adapters/main_lora/...',
             '/kaggle/input/gemma4-train/adapters/main_lora/adapter_config.json']
```

Cost: one errored kernel, a few minutes. Without it the glob would have taken the first
alphabetical candidate - the competition's own **sample_submission** adapter - and produced a
complete, plausible, meaningless LoRA result. That is the ninth avoided instance of the class and
the first where a guard we built specifically for it did the work.

**Identity is now by content.** `ADAPTER_SHA256` holds the first 16 hex of the adapter weights'
sha256 and the notebook refuses to run unless the mounted file matches:

| adapter | sha256 prefix | selection |
| --- | --- | --- |
| `density_v11` | `ff274747e820d199` | densest within action class, 7.23M tokens, 11.8% supervised |
| `random_v12` | `b81116a35e567bb2` | uniform at random within class, 8.12M tokens, 2.9% supervised |

A name can be reassigned, a path can lie, a rank is shared; a hash of the weights is the only
thing that answers "which adapter is this". Also added: `sample_submission` is excluded
explicitly, since the competition data ships its own `adapters/main_lora` that the recursive glob
finds.

**Measured cost of the retrain, against the estimate.** 8.12M tokens at 381 tok/s = 355.3 min =
**5.92 h**, against the 5.0 h the corrected table projected for 900 windows. The 18% overrun is
caused by the change itself: random-within-class windows are not the dense ones, so 900 of them
carry 8.12M tokens rather than 7.04M. An estimate built on the old selection could not have been
right, and the token count is the thing to project from, not the window count.

## 40. The sampling fix worked exactly as predicted, and the adapter is still unusable for two unrelated reasons (v24)

`runs/v24/`, the `random_v12` adapter (identity verified by sha256 `b81116a35e567bb2`), `full`
condition, 8 tasks, 0.3 h. The pre-registered prediction in FINDINGS 33 is **confirmed on its own
terms and the arm still fails.**

**The manipulation check, paired on the same 8 tasks:**

| | `random_v12` | `density_v11` (v23) | no adapter (v21) |
| --- | --- | --- | --- |
| median assistant prose, chars/turn | **278** | 1,200 | 637 |
| mean prose, chars/turn | 749 | 2,486 | 1,203 |
| mean seconds/task | 20.8 | 187.0 | 84.2 |
| **mean tool calls/task** | **0.1** | 5.8 | 8.4 |
| produced a patch | 0/8 | 0/8 | 8/8 |

Prose fell 1,200 to 278, a 4.3x drop, below even the no-adapter baseline. **Verbosity was the
density bias**, and uniform-within-class sampling removed it. The prediction was right, and it
was recorded before the run. That is the first time in this project the manipulation check was
fixed in advance and then confirmed.

**It bought nothing, because of a second defect: 1 tool call across 8 tasks.** 56 agent turns, 24
continuation nudges, 20.8 seconds per task. The adapter is not over-narrating any more; it is not
acting at all. The traces show why - it emits tool calls as prose in a corrupted syntax:

```
<|tool_call>call:read_file{filepath:<|"|>/workspace/README.md<|"|>}<tool_call|>
```

The **arguments are correct**: `{filepath:<|"|>...<|"|>}` is genuinely Gemma 4's own argument
syntax, bare keys and dedicated string-delimiter tokens, as `convert_trajectories.py` documents.
The **delimiters are mangled** - `<|tool_call>` is missing a pipe and `<tool_call|>` is missing
the other - so vLLM's `gemma4` parser does not recognise them and the harness sees plain text.
Checked the training data: `train.jsonl` carries tool calls as structured `tool_calls` objects,
not as literal text, so the corruption is not copied from the data. It is a near-miss spelling
learned at training time, which is the signature of chat-template special tokens being tokenized
as ordinary text rather than as their token ids. CLAUDE.md warned about exactly this - "use the
exact Gemma 4 chat template and tool-call format that vLLM's `gemma4` parser expects" - and the
warning was not verified against a decoded sample before 11 GPU-hours were spent.

**And a third defect underneath both: the adapter follows the training data's procedure, not our
prompt.** `## Phase` appears in **267 of the first 300 training records (89%)** - the source
trajectories' own structure - and the adapter recites it: "## Phase 1. READING", "## Phase 2.
RUNNING: Setting up the Environment", and in two tasks it jumps straight to "## Phase 7.
VERIFICATION: Testing the Fix" having made no edit. Our system prompt is a seven-step recipe with
different names. So distillation on this corpus **overwrites the prompt** rather than supporting
it, and that would remain true after the tokenizer bug is fixed.

**Lever 2's score so far: 11.08 GPU-hours, three distinct blocking defects, zero patches.**

| attempt | selection | hours | failure |
| --- | --- | --- | --- |
| v11 | densest within class | 5.16 | over-narrates, budget overrun, 0/8 patches |
| v12 | uniform within class | 5.92 | emits unparseable tool calls, 0.1 calls/task |

Each attempt fixed the previous failure and exposed the next, which is the same pattern as
FINDINGS 29 on the skill side. A third attempt needs the template fix **and** the phase prose
stripped or rewritten, then 5.9 h to retrain and 0.3-3.5 h to evaluate: roughly 7-10 h of the
17.9 h left this week, for a lever that has failed twice.

**Two things a third attempt must do before spending a single GPU hour, both free on CPU.**
First, decode one rendered training example back through the tokenizer and assert the tool-call
delimiters round-trip to the same token ids vLLM emits - the check that would have caught this in
minutes. Second, measure how much of the supervised text is source-dataset procedure rather than
task content; at 89% `## Phase` the corpus is teaching a different agent loop than the one we
ship.

### 40a. Lever 2 parked, with the two free checks a third attempt must pass first

User decision (Nov 10): spend the remaining week on the configuration arm, revisit the adapter
next quota week. The quota resets before the Dec 2 deadline, so nothing is lost by waiting, and
the two defects are now identified precisely enough that a third attempt is cheap to prepare.

**Before any GPU hour is spent on attempt three, both of these run on CPU for free:**

1. **Round-trip the tool-call delimiters.** Render one training example through the chat
   template, tokenize it, and assert the tool-call delimiter token ids equal the ones vLLM's
   `gemma4` parser emits and accepts. The v12 adapter learned `<|tool_call>` and `<tool_call|>`
   instead of the real delimiters, which cost 5.92 h to discover from behaviour. A decoded
   sample would have shown it in minutes. This check is the gate, not an optimisation.
2. **Measure how much supervised text is source-dataset procedure.** `## Phase` is in 267 of the
   first 300 records. Decide whether to strip that scaffolding, rewrite it into our own seven
   step vocabulary, or filter the corpus - and record the measurement either way, because an
   adapter that recites someone else's agent loop will not follow our prompt however well its
   tool calls parse.

A third attempt that skips either check is not worth starting: both failures so far were
invisible in the training metrics and visible only in behaviour, and the loss curve was healthy
in both runs (0.76 and 0.78 final). **Final loss is not evidence that an adapter works**, which
is the clearest single lesson from 11.08 GPU-hours.

## 41. The four-change arm: localisation significantly improved, resolve did not move (v25, n=129)

`runs/v25/`, E4B, `full`, no adapter, 129 tasks, 3.5 h. Config identified from the output's own
`submission/prompts/system.md`, committed as `runs/v25/system_as_run.md` — **necessary, because
`RUN_NAME` does not encode the prompt**, so this arm and a v21 repeat both write
`results/e4b_full_n129_r1/` and both report `condition: full`. A sibling session downloaded this
output and reasonably inferred it was the repeat. Lesson: `RUN_NAME` must include a prompt hash,
and until it does, every archived run needs the prompt it actually ran stored beside it.

**The manipulation checks, in the order they were registered, before any outcome was read.**

| check | v21 | v25 | verdict |
| --- | --- | --- | --- |
| canned `locate` queries | 77 of 119 (64.7%) | **0 of 188 (0.0%)** | guard worked completely |
| mean query length, words | 2.4 | 6.8 | queries now come from the issue |
| tasks whose every test run was vacuous | 28 | **8** | collected-nothing guard worked |
| test runs attempted | 144 | 184 | more verification attempted |
| retry rate after a red test | 11/41 (26.8%) | 14/40 (35.0%) | retry rule moved behaviour, modestly |
| 1-line edit calls | 125 | 45 | edit-size rule moved behaviour |

All four interventions changed the behaviour they targeted. That has not been true of any
previous arm in this project.

**Retrieval, and the mechanism behind the outcome:**

| | v21 | v25 | offline benchmark |
| --- | --- | --- | --- |
| in-harness file hit@1 | 18.9% | **50.0%** | 40.3% |
| in-harness file hit@3 | 29.5% | **70.0%** | 60.5% |

In-harness hit@3 now **exceeds** the offline benchmark, because a query the agent composes from
the issue beats the raw problem statement the benchmark used. FINDINGS 29 argued the component
was never the problem and the benchmark had fed it an input the deployed system never produced;
this confirms it from the other direction. Of the 70 tasks where `locate` hit@3 was correct the
agent touched a gold file in 62; of the 30 where it missed, 11.

**Outcome, paired on the same 129 tasks against v21:**

| metric | v21 | v25 | v25-only | v21-only | McNemar exact |
| --- | --- | --- | --- | --- | --- |
| touched a gold file | 71 | **90** | 25 | 6 | **p = 0.001** |
| resolved | 10 | 13 | 6 | 3 | p = 0.508 |
| produced a patch | 116 | 120 | 11 | 7 | p = 0.481 |

Bands: `wrong_place` **44 → 30**, `right_place_wrong_patch` **62 → 78**, `no_patch` 13 → 8.

**This is the project's first statistically significant improvement on any outcome metric**, and
its shape is exactly what the two-gate model predicts: tasks moved past the localisation gate and
piled up against the repair gate. Resolve rose 10 to 13 and is **not** significant; at n=32
identical configurations differ by 3 on resolve, and the n=129 noise floor has never been
measured, so 10 to 13 cannot be called an improvement. The pending exact repeat is what would
settle it.

**One intervention backfired.** Edit failure rose 48.7% to **51.9%**, because "two to eight
lines" moved the mass of edits past eight: 9+ line calls went 68 to 141, and that band fails at
61.0%. `old_string not unique` fell from 35.4% to 11.7% of failures, which the rule was meant to
do, but `not found` rose from 63.0% to 87.9%. So the rule fixed the mechanism it targeted and
imported the other one. The 2-8 band is still the minimum (46.2% and 48.2%), so the right
correction is an explicit ceiling — "two to eight lines, never more than eight" — not a return to
one line.

**Attribution.** Four changes, so no single one is credited by this arm. The gold-file gain is
nonetheless safely the locate guard's: canned queries went to exactly zero, hit@3 more than
doubled, and 62 of the 70 correctly-located tasks reached a gold file. The sibling session's
pre-registered predictions for a guard-only arm (P1 canned under 10%, P2 hit@3 above 45%, P3
gold-file rises, P4 resolve does not move) are **all borne out here**, which makes a separate
guard-only arm largely redundant: its mechanism is established and its outcome prediction held.

### 41a. Three follow-ups from v25, and one intervention withdrawn

**The query guard created an empty-query hole.** 15 of 188 `locate` calls in v25 sent an empty
query. Removing the documentation example (FINDINGS 29) took away the only thing that showed the
model what a query looks like, so some calls sent nothing at all - the third time now that fixing
one defect created the next. `locate.py` refuses an empty query and says what to send; the prompt
adds a fallback for issues that name no identifiers. Found by the paper session.

**The edit-size prescription is withdrawn.** It has now failed in both directions:

| prompt rule | overall edit failure | where the mass went |
| --- | --- | --- |
| "ONE line, never more than three" (v21) | 48.7% | 125 one-line calls, that band fails at 51.2% |
| "two to eight lines" (v25) | **51.9%** | 9+ line calls 68 -> 141, that band fails at 61.0% |

The rule did exactly what it was told to do each time, and the model overshot in whichever
direction it was pushed: non-uniqueness failures fell 68 to 26 as intended, while `not found`
rose 121 to 196. No net gain, twice. The U-shape was explicitly refused a causal reading in
`PAPER_REVIEW` before the arm ran, and acting on it did not pay - so the honest response is to
stop prescribing a length. The replacement states the mechanism instead: copy the lines you are
changing, and if the snippet is not unique add one line above and below and retry. That routes on
the actual error rather than guessing a band, and it cannot be overshot in the way a number can.

**`skill_name` is still omitted on 39 of 188 calls (20.7%)**, against 22 of 119 (18.5%) in v21.
Three documentation attempts have not moved it, and the rate is stable across runs, so it is
plausibly a property of the model's tool-call generation rather than something a prompt can fix.
Each failed call costs a whole tool call. Worth one attempt at a different shape - the skill
reads the query from a positional argument today - but not another documentation rewrite.

**The strategic reading, which the paper session put well.** Retrieval roughly doubled (hit@3
29.5% to 70.0%) and resolve did not move. That tests the repair gate by intervention rather than
inferring it from a decomposition, and it means **remaining competition effort belongs on the
repair side**. Retrieval is now demonstrably not the constraint: 90 of 129 tasks reach a gold
file and 78 of them still produce the wrong patch.

## 42. The n=129 noise floor, and the retraction of yesterday's significant result

`runs/v26/`, an exact repeat of the v21 configuration: 129 tasks, prompt verified **byte-identical
to `acf01aa`** (canned example present, none of the four later changes). This is the measurement
the project has needed since FINDINGS 2 estimated noise from n=32.

| | v21 | v26 | v25 |
| --- | --- | --- | --- |
| configuration | baseline | **baseline, repeat** | four changes |
| canned `locate` queries | 64.7% | 64.7% | 0.0% |
| in-harness file hit@3 | 29.5% | 31.2% | 70.0% |
| resolved | 10 | 10 | 13 |
| touched a gold file | **71** | **82** | 90 |
| produced a patch | 116 | 120 | 120 |

**Two runs of the identical configuration differ by 11 tasks on gold-file contact, 71 against 82,
McNemar exact p = 0.043.** A *significant* difference between two runs of the same config. That is
the noise floor, and it is larger than anything assumed here.

**So FINDINGS 41's headline is withdrawn.** The four-change arm's gold-file result was p = 0.001
against v21 — but v21 is the low run of two. Against the fresh baseline:

| v25 vs v26 | | McNemar exact |
| --- | --- | --- |
| touched a gold file | 90 vs 82 | **p = 0.169** |
| resolved | 13 vs 10 | p = 0.453 |
| produced a patch | 120 vs 120 | p = 1.000 |

**Nothing is significant.** The baseline moves 11 tasks by itself and the intervention is 8 above
the higher baseline run. I reported p = 0.001 as the project's first significant improvement; that
was an artifact of comparing against one low run, and the claim is retracted. This is the paper's
own thesis applied to the paper's own best result, and it is the second improvement claim withdrawn
in two days.

**What survives, and survives strongly, is the mechanism.** The canned-query rate is 64.7% in
*both* baseline runs and 0.0% with the guard; in-harness file hit@3 is 29.5% and 31.2% in the two
baselines against 70.0% with it. A replicated baseline and a 2.2x effect, over 100+ tasks and
116-188 calls. So the defensible claim is: **the guard fixes the localiser, replicated — and
raising retrieval from ~30% to 70% produced no detectable outcome gain.** That is a stronger
statement of the repair gate than FINDINGS 41 made, because it is now an intervention that moved
retrieval decisively and moved nothing else.

**Different metrics have very different noise, which is itself the finding.** Resolved is 10 in
both baseline runs with only 2 discordant tasks, so resolve is remarkably stable run to run, while
gold-file contact swings 11. Any future claim must state which metric's noise floor it is being
judged against; a single number for "the noise" is not available.

**And a flaw in my own identification fix.** The `RUN_NAME` prompt hash was computed on the Windows
working-tree file with CRLF, giving `3a1eaf`, while the prompt that reached Kaggle hashes to
`c43059`. It still distinguished runs, which was its purpose, but it could not be recomputed from
the committed file — an identifier that identifies and cannot be verified. Now hashed over
normalised content, and `acf01aa` normalises to `c43059`, matching the run. That is the third
defect in this one small fix: it first read the file at notebook runtime (FileNotFoundError, one
errored kernel), then hashed unnormalised bytes.

## 43. The verification loop is decorative, and the submission is three weeks stale (v25 + v26, Nov 16)

Free CPU analysis of the two committed n=129 runs. Every number below is computed from
`runs/v2{5,6}/traces` and the results CSVs by `kaggle/audit_{repair_gate,notfound,green,
whattest,repro,preedit}.py`, and every one of them replicates across both runs.

**The budget is not the constraint.** `max_tool_calls` is 60. The median task uses 11 (v25)
and 13 (v26); the maximum over 258 tasks is 41. Resolved tasks use *fewer* calls than failures
(median 9). Nothing is budget-bound, so wasted calls cost nothing and "try harder" is free.

**The agent runs nothing before it edits.** At the moment of the first `edit_file`:

| | v25 | v26 |
|---|---|---|
| ran nothing before editing | 125 | 121 |
| ran something, it passed | 3 | 4 |
| **held a failing signal** | **0** | **4** |

Steps 3 and 4 of the prompt - check the tests, reproduce and SEE IT FAIL - are dead letters.
Inline reproduction (`python3 -c`) happens in 18 of 129 tasks (v25) and 24 of 129 (v26), and
in neither run did a single task go repro-red then repro-green. The agent reads the issue,
reads the file, and edits.

**What it does instead is a regression check.** All the testing happens after the edit, and
the last green run is an existing test *file*: 50 of 52 such tasks in v25, 21 of 21 in v26,
with a median of 9 tests passing. Those tests passed before the patch too. The agent confirms
it did not break anything; it never confirms it fixed anything.

**So green carries almost no information, and red is perfectly negative.**

| agent's own final signal | v25 n | resolved | v26 n | resolved |
|---|---|---|---|---|
| ended GREEN, saw red first | 9 | 2 (22%) | 2 | 1 |
| ended GREEN, never saw red | 52 | 10 (19%) | 21 | 2 (10%) |
| **ended RED** | **40** | **0** | **32** | **0** |
| no real signal | 28 | 1 | 74 | 7 |

Against a 10% base rate, green is worth almost nothing. **Ending red is worth everything: 72
tasks across the two runs ended holding a failing test, and not one of them resolved.** The
agent submits a patch it has watched fail, with ~49 tool calls left unspent.

**The repair gate splits in two.** Of the 78 v25 tasks that reached a gold file and failed,
45 had every edit succeed - the model wrote exactly what it meant and was wrong, which is a
capability wall no prompt reaches. The other 33 hit the edit mechanics: 49.7% of all
`edit_file` calls fail (44.3% in v26), 91% of those are `old_string not found`, and after a
failure the agent resends without re-reading in 52-59% of cases, recovering on the next edit
only ~20% of the time. v25's step-5 retry rule moved re-reads from 23% to 34% and left the
failure rate slightly *worse*. Since the budget does not bind, this costs accuracy only
through the 2 tasks that never landed an edit at all.

### 43a. The detector has to match the prompt that actually ran

My first pass at step-4 compliance looked for a written `/tmp/reproduce_issue.py`, because
`build_nb.py`'s `NO_REPRO` comment describes it that way and records it firing 93 times. It
found **0 of 129**, which reads cleanly as "the agent ignores step 4 completely". The prompt
had been rewritten to reproduce *inline* with `python3 -c` and to forbid scratch files; the
comment was describing a prompt that no longer existed. The honest number is 18 of 129, not 0.

This is FINDINGS 29 once more - a working component measured against the wrong input - and it
is the fourth time a stale description of our own configuration has produced a confident wrong
number. The rule it earns: **a compliance detector must be written against `system_as_run.md`
for that run, never against a comment, a memory, or the working tree.**

### 43b. The leaderboard has never seen any of this

`submission.zip` is dated **Oct 25**. It carries the `locate.py` whose index bug returned zero
real repository hits across 237 invocations (FINDINGS 25a) and the pre-guard prompt whose
queries were canned 64.7% of the time. Every measured improvement since - the root resolver,
the index fix, the canned-query guard, the collected-nothing guard - is absent from the only
artifact that has ever been scored. Three weeks of work sat in the working tree.

`submission_v25fix.zip` is built from the current `submission/`, with CRLF normalised so the
shipped prompt hashes to the `cb9506` we track, and with the cancelled `edit-lines` skill left
out (`agent.yaml` does not reference it; FINDINGS 32). Both locate guards were smoke-tested
inside the packaged artifact. It differs from what v25 measured in exactly two ways: it adds
the empty-query refusal, and it drops the "TWO TO EIGHT lines" edit rule that FINDINGS 37
showed steers edits into the worst-failing band. Both are removals of measured harm or free
guards, but the combination has not itself been run.

## 44. Pre-registered: the reproduce-and-red-gate probe (prompt ae14e9, Nov 16)

Written before the run, as FINDINGS 33 requires. Section 43 showed the agent never holds a
failing signal when it starts editing, and that ending red predicts failure perfectly across
72 tasks. Both earlier attempts to fix behaviour by *discipline* ("make the smallest change",
"you must SEE IT FAIL") did nothing, while the two that worked gave an exact call shape and
named the exact outcomes (step 1's localiser call, step 6's collected-nothing strings). So
steps 4 and 7 are rewritten in that style:

* **Step 4** gives the reproduction command's exact shape and enumerates its three possible
  outcomes with what to do for each, caps attempts at two, and says explicitly what to do when
  reproduction fails rather than leaving the agent to loop.
* **Step 7** makes the red gate mechanical: a named list of red markers, "YOU ARE NOT DONE",
  five repair attempts instead of two, `get_status()` to check the budget, and an explicit list
  of the only conditions under which `submit_patch` is allowed.
* The budget rule now states the measured fact - the typical run stops at 11 calls with 49
  unspent - so that stopping early, not running out, is named as the risk.

**Primary measure (manipulation check): the fraction of tasks holding a failing signal before
their first edit**, by `kaggle/audit_preedit.py`. Baseline is 0 of 129 (v25) and 4 of 129
(v26): **4 of 258, 1.6%**.

**Stop rule, fixed now.** On 8 tasks: 3 or more continues to a 129-task arm; 1 or fewer stops
the lever and spends nothing further; exactly 2 buys one more 8-task probe and nothing more.

**Secondary, reported but not deciding:** repair attempts after a red test (14 of 40 retried in
v25), and inline reproduction rate (18 of 129 in v25).

**This probe cannot measure resolve rate** and no claim will rest on its resolved count. 8
tasks at a 10% base rate is 0 or 1 either way.

**Honest prior.** The realistic ceiling here is small. Of v25's 78 right-place-wrong-patch
tasks, 45 had every edit succeed - the model wrote what it meant and was wrong, which no
prompt reaches. The red gate addresses the other 33 plus the 40 red-ending tasks, and the
red-to-green transition resolved only 2 of 9 tasks where it occurred naturally. Even full
compliance plausibly converts a few tasks, which is at or below the n=129 noise floor of about
2 tasks on `resolved`. It is worth 0.3 h to find out whether the behaviour moves at all; it is
not worth 3.5 h unless it does.

## 45. The gate failed its own pre-registered test, and the agent reproduces in the wrong place (v27, 8-task probe, 0.3 h)

Prompt `ae14e9`, verified from the run's own `submission.zip`: hash matches, both rewritten
steps present. The result against the stop rule fixed in FINDINGS 44 before the push:

**Primary measure: 0 of 8 tasks held a failing signal before their first edit.** Baseline was
4 of 258. The stop rule said 1 or fewer stops the lever. **So the lever is stopped.** No
129-task arm, no further spend. This is the rule doing its job, not a surprise: FINDINGS 44
recorded a low prior in advance and that is the number being honoured.

**But the probe found something the gate was not testing.** Inline reproduction compliance
jumped sharply:

| | reproduces inline | before the first edit |
|---|---|---|
| v25 (n=129) | 18 (14%) | 0 |
| v26 (n=129) | 24 (19%) | 4 |
| **v27 (n=8)** | **5 (63%)** | **0** |

The raw tool sequences (`kaggle/dump_seq.py`) are unambiguous - every one of the eight runs
`locate → read → EDIT → REPRO`:

    requests_6589   locate read EDIT REPRO cmd PYTEST SUBMIT
    rich_2725       locate locate read EDIT REPRO cmd SUBMIT
    rich_3006       locate cmd cmd cmd cmd read read read EDIT REPRO REPRO cmd PYTEST SUBMIT

**The agent adopted the command and ignored its position.** It reads step 4, and executes it
where step 6 sits. Giving the reproduction an exact shape worked - that is the same mechanism
that fixed the localiser call - but ordering is apparently not something this prompt can
impose. The instruction "Before you edit anything" sits in the first five words of step 4 and
was followed zero times out of eight.

**The red gate did not get a fair test.** Only 1 of 8 tasks ended red, and it submitted
without retrying, so the five-repair rule never fired. n=1 is uninformative; this is reported,
not concluded.

**2 of 8 resolved.** FINDINGS 44 pre-committed that no claim would rest on this, and none
does: at a 10% base rate, 8 tasks give 0 or 1 either way, and 2 is inside that.

### 45a. Two of my own scripts disagreed, and both were right

`audit_preedit.py` reported that nothing ran before any edit; `audit_repro.py` reported five
tasks reproducing. The contradiction was real and resolved only by dumping the raw sequences:
reproduction happens, strictly after the first edit. Had I trusted either number alone I would
have reported either "the agent still ignores step 4" or "compliance quadrupled" - the first
understates what changed, the second would have been read as the gate working.

The habit that caught it is cheap and worth keeping: when two measurements of one run
disagree, print the raw sequence before believing either.

### 45b. What this costs and what is left

0.3 h for a decision that would otherwise have cost 3.5 h, which is the fourth time a probe has
stopped an arm (FINDINGS 26, 32, 40, 45). Status of the repair gate after this:

* **Retrieval** is fixed and is not the constraint (hit@3 70%, canned queries 0%).
* **Edit mechanics** fail on ~half of calls but the budget never binds, so they cost ~2 tasks.
* **Ordering** - reproduce before editing - is not reachable by prompt, on this evidence.
* **The wall** is the 45 of 78 gate tasks where every edit succeeded and the patch was still
  wrong. The model wrote what it meant and was wrong. Nothing in the prompt reaches that.

The honest reading is that E4B is near its ceiling on this harness at 10-13 of 129, and that
the remaining levers are worth less than the noise floor of about 2 tasks. The leaderboard
submission built from three weeks of unshipped localiser fixes is a larger expected gain than
any further prompt work, because it has never been scored at all.

### 45c. Reverted to cb9506, and why the red gate is not being shipped on a hunch

With the lever stopped, `submission/prompts/system.md` is reverted to `cb9506` so that the
working tree, `submission.zip` and the push notebook all carry the same prompt. All three now
hash to `cb9506`; `ae14e9` survives only in `runs/v27/system_as_run.md`. The Oct 25 staleness
and the `3a1eaf` notebook both came from letting these drift, so they are now checked together.

The step-7 red gate is the one change worth revisiting, and deliberately not shipped yet.
There is a real argument for it: tasks that end red resolved 0 of 72, so they are already lost,
and the budget never binds - a rule that makes the agent keep working on a failing patch is
close to a free option. But it got no test here (1 of 8 tasks ended red, and it submitted
without retrying), and FINDINGS 37 is this project's standing warning about plausible untested
prompt rules: the edit-size rule was just as reasonable and actively steered edits into the
worst-failing band. So it belongs in a measured arm, not in a submission on an argument.

## 46. Half of our wrong patches change a line the gold patch also changes (v25 + v26, free)

Measured by `kaggle/audit_nearmiss.py` against the competition's own gold patches in
`reference/tasks.jsonl`, over every `right_place_wrong_patch` task in both n=129 runs. A task
counts as a near miss when some `edit_file` call's `old_string` contains a source line that the
gold patch also removes or adds.

| | right_place_wrong_patch | touched a gold-changed line | edited elsewhere in the file |
|---|---|---|---|
| v25 | 78 | **40 (51.3%)** | 38 (48.7%) |
| v26 | 73 | **36 (49.3%)** | 37 (50.7%) |

**So in about 40 tasks per run the agent is standing on the exact line that needs to change and
writes the wrong replacement.** Localisation - file, then function, then line - is done. What
fails is the content of the fix.

This is the first measurement that gives lever 2 a defined target. FINDINGS 43 established that
45 of 78 gate tasks had every edit succeed, i.e. the model wrote what it meant and was wrong;
this says half of those misses are at the right line. A repair intervention that converted even
a quarter of the 40 would roughly double a resolve rate that has sat at 10-13 for every run.

**It also reframes what an adapter should be trained on.** Attempts one and two distilled whole
agent trajectories and failed on procedure: the corpus's own loop (`## Phase` in 89% of records)
overwrote our seven-step prompt, and that would still be true with the tokenizer bug fixed.
Procedure is not what we are short of. Our procedure reaches the right line half the time, and
the budget never binds. What we are short of is **the replacement text**, which is a single-turn
problem - issue plus file region in, edit out - with no agent loop in it to overwrite ours.

Recorded as a measurement, not a decision: no GPU hours are committed here, and the pending
leaderboard score should land first.

## 47. Gate 2 passes, and the 89% figure was an artefact of reading the first 300 lines

`kaggle/gate_procedure.py` over **all 2,725 windows** of the built corpus, on CPU, no quota.

FINDINGS 40 reported `## Phase` in "267 of the first 300 training records (89%)" and concluded
the corpus was teaching a different agent loop. Measured over the whole file:

| | share of supervised turns |
|---|---|
| `## Phase` heading | **21.4%** (584) |
| "Let me / I will" narration | 33.0% (900) |
| numbered step heading (`### 1.2`) | 10.9% (296) |
| "Problem Analysis" heading | 7.8% (212) |
| **any procedure marker** | **49.5%** (1,348) |
| **no prose at all, pure tool call** | **17.2%** (470) |

**The first 300 lines were not representative: the corpus-wide `## Phase` rate is 21.4%, not
89%.** The file is grouped by source trajectory, so the head of it is a handful of agents with
one habit. That is the fourth stale or unrepresentative description of our own data to produce
a confident wrong number (FINDINGS 36, 43a, 45a), and the same correction applies: measure the
whole artefact, never its first page.

Prose is **29.6%** of supervised characters; median prose per turn is 105 characters, matching
FINDINGS 31's independent figure over the same set.

**So the corpus is usable, and the verdict in FINDINGS 40 was too harsh.** Half the supervised
turns still narrate someone else's loop, but that is a filtering problem, not a reason to
abandon the data.

### 47a. Masking beats filtering, and it makes the defect structurally impossible

Filtering to procedure-free windows costs most of the corpus: 1,083 windows survive "no marker
and prose under 200 chars", and 470 are pure tool call.

The better move is to **supervise only the tool-call tokens and mask the prose out entirely.**
Then it does not matter how much narration a window carries - none of it contributes a
gradient - and defect 3 cannot occur by construction rather than by filtering. The machinery is
already built and already CPU-validated: `kaggle/build_mask_nb.py` finds assistant spans using
the template's own `<|turn>model` markers, because Gemma 4's chat template is not
prefix-compositional. Narrowing those spans to the tool-call region is a small extension of
logic that exists and has been tested.

**Costs, at the measured 389 tok/s on a single L4:**

| target windows | windows | tokens | train hours |
|---|---|---|---|
| `edit_file` only | 837 | 8.75M | 6.25 |
| `edit_file`, subsampled | ~400 | ~4.2M | ~3.0 |
| pure-tool-call windows | 470 | 4.80M | 3.4 |

**One risk to name before anyone builds this.** The obvious way to make a repair adapter cheap
is to shrink each example to issue-plus-file-region, which would cut ~10.5k tokens per window
to ~3k and the bill to under 2 h. That reintroduces the mismatch that destroyed run v3: trained
on a context length that cannot occur at serving time. At inference the agent carries history
up to the 14,336 compaction threshold, which is roughly what these windows already are. So the
windows stay as they are and the saving comes from subsampling, not from truncation.

Gate 1 - the tool-call delimiter round-trip - is still outstanding and remains the hard gate.
It needs the tokenizer, so it runs as a CPU kernel.

## 48. Gate 1 passes, and it retracts FINDINGS 40's mechanism: the delimiters were never wrong

Four CPU kernel versions, no GPU quota. The gate was built to confirm the tokenizer bug that
FINDINGS 40 blamed for attempt two. It did the opposite.

**What vLLM's `gemma4` parser actually specifies.** Our notebook serves with
`tool_call_parser='gemma4'` (`build_nb.py:317`), which selects
`vllm/tool_parsers/gemma4_tool_parser.py`. Its own docstring:

    Gemma4 uses a custom serialization format (not JSON) for tool calls::
        <|tool_call>call:func_name{key:<|"|>value<|"|>,num:42}<tool_call|>
    Strings are delimited by ``<|"|>`` (token 52), keys are unquoted

So `<|tool_call>` and `<tool_call|>` are the **real** delimiters, asymmetric by design, token
ids 48 and 49. Both are single special tokens, both round-trip byte-identically, and the chat
template emits exactly the pair the parser expects - no missing delimiter, no extra one.

**FINDINGS 40 is therefore wrong on both halves.** It read v12's output -

    <|tool_call>call:read_file{filepath:<|"|>/workspace/README.md<|"|>}<tool_call|>

\- and concluded "the arguments are correct, the delimiters are mangled: `<|tool_call>` is
missing a pipe". That is backwards twice over: the delimiters are right, and the `<|"|>`
argument form is right too. **v12's tool calls were in the correct format.** I assumed the
delimiters ought to be symmetric and read a real format as a corruption.

**A second wrong mechanism, caught before it was recorded.** Gate 1b rendered a raw
`train.jsonl` record and got JSON arguments - `call:run_command{{"command": "..."}}` - because
the stored dataset keeps `arguments` as an OpenAI-style string. That looked like the defect.
It is not: `convert_trajectories.dictify_args` converts to dicts **at render time**, and both
`build_train_nb.py` and `build_mask_nb.py` call it, the latter asserting `'{{"' not in probe`.
It landed in `8f9271d` on **Oct 29**, before either adapter was trained. Gate 1b was measuring
my own gate notebook's rendering, not the training pipeline's. The dates are what stopped it.

**So, honestly: there is now no identified defect behind attempt two's failure.**

| claim in FINDINGS 40 | status after gate 1 |
|---|---|
| delimiters mangled, parser cannot see them | **retracted** - they are correct |
| argument syntax correct | correct, and also correct in training since Oct 29 |
| corpus is 89% procedure | **retracted** - 21.4% (FINDINGS 47) |
| 0.1 tool calls/task, 0/8 patches | stands; this was measured |

Attempt two's behaviour is real and its cause is unknown. **That is a worse position than
believing we had found the bug, and a much better one than starting attempt three on a fix for
a bug that does not exist** - which is exactly what the two free gates were for.

### 48a. What attempt three must do instead, and the cheap way to get the answer

Retraining now would cost ~6 GPU-hours to reproduce an unexplained failure. The adapters still
exist (`adapters/random_v12`, sha `b81116a35e567bb2`), so the unknown can be attacked for
**0.3 h instead of 6**: attach the existing v12 adapter and log the raw generated text together
with its **token ids**, rather than the decoded string.

That distinction is the whole point. A model that emits the delimiter as its special token (48)
and one that emits the same characters as ordinary text tokens decode to identical strings, so
every trace we have is blind to the difference. The token ids would separate them, and that is
the one hypothesis consistent with correct-looking output that the harness did not act on.

No GPU hour should go to attempt three until that probe either finds the cause or rules this
out. Gate 1 and gate 2 have now both paid for themselves without touching the quota, and the
standing lesson from 11.08 GPU-hours is unchanged and reinforced: **final loss is not evidence
that an adapter works, and neither is output that looks right in a decoded trace.**

## 49. The main leaderboard is a 31B board, and our 0.06 was never comparable to it (Nov 17)

Read the three most-voted public notebooks for this competition (`flexonafft` 717 votes,
`verracodeguacas` 247, `romanrozen` 261). **All three submit
`gemma-4-31b-it-qat-w4a16-ct`. None uses E4B or E2B.**

That reframes section 48's gloom. The public board's median of 0.15 and its cluster at
0.17-0.24 are 31B scores, and the two highest-voted notebooks ship *byte-identical* budgets -
28 tool calls, 8 minutes, 240 s command timeout, 8192 output tokens, 4096 thinking budget,
all nine tools declared - which is why two thousand teams land on three values. Our 0.06 is an
**E4B** score and the comparison that made it look like rank 5081 is not a like-for-like one.
The prize we target is the best E2B/E4B submission, and nothing on the public board tells us
who else is in that pool. The last figure we have for it is 0.06, from Oct 20-21.

So: **not evidence that our agent is worse than the public baseline. Not evidence that it is
competitive either.** It is one measured point on a different scale.

**The config deltas, since the public 31B configs are well replicated:**

| setting | public (31B) | ours (E4B) | worth anything to us? |
|---|---|---|---|
| `timeout_seconds` | 240 | 90 | **no - tested and rejected below** |
| `max_tool_calls` | 28 | 60 | no; FINDINGS 43 shows budget never binds |
| `max_time_minutes` | 8 | 6 | marginal; we use ~4 h of the 12 h total |
| `max_output_tokens` | 8192 | 4096 | **untested by us** |
| `thinking_budget` | 4096 | 1024 | **untested by us** |
| skills | none | `locate` | ours is measured to work (hit@3 70%) |

**The timeout hypothesis, tested on our own traces and rejected.** The 90 s cap looked like a
likely cause of lost test signal, so `kaggle/audit_timeouts.py` split every vacuous test run
by cause:

| run | collected nothing | timed out | tasks losing a run to the timeout |
|---|---|---|---|
| v21 | 32 | 4 | 3 |
| v25 | 19 | **0** | 0 |
| v26 | 37 | 2 | 2 |

Raising `timeout_seconds` could reach at most two or three tasks, and only if they were
otherwise winnable. **It is not a lever**, and the vacuous runs are almost entirely "collected
nothing", which the v25 guard already halved from 37 to 19. Recorded because it was a plausible
hypothesis that cost nothing to kill and would otherwise have ridden along in a config arm as
an unexamined change.

**What survives is the generation budget.** We have never varied it. We run a quarter of the
public configs' thinking budget (1,024 against 4,096) and half the output tokens. That is the
only untested config difference, and it is the only lever with a mechanism pointing at our
measured wall: FINDINGS 46 shows the agent standing on a gold-changed line in ~40 tasks per run
and writing the wrong replacement. Fix *content* is exactly what more reasoning budget might
move, and nothing else we have tried addresses it.

**Budget headroom is real and unspent.** 120 tasks at our measured mean take about 4 h of the
competition's 12 h, so a larger per-task allowance is affordable; the 12 h total is not the
binding constraint we assumed when `max_time_minutes` was set to 6.

## 50. Pre-registered: the generation-budget arm (GEN_BUDGET=wide, Nov 17)

Written before the push. FINDINGS 49 found that the only config difference from the
well-replicated public 31B notebooks we have never varied is the generation budget:
`thinking_budget` 1,024 against their 4,096, `max_output_tokens` 4,096 against their 8,192.
It is also the only remaining lever whose mechanism points at the wall FINDINGS 46 measured -
the agent standing on a gold-changed line in ~40 tasks per run and writing the wrong
replacement. Fix *content* is what reasoning budget could plausibly move; retrieval, budget
and edit mechanics are all measured not to be the constraint.

`GEN_BUDGET = 'wide'` rewrites `configs/sampling.yaml` in the notebook with a counted assert,
the same shape as the existing prompt arms, and `RUN_NAME` carries `_gw` so this cannot share a
results directory with a base-budget run (FINDINGS 41).

**Manipulation check, with the baseline fixed now** (`kaggle/audit_gen.py`):

| run | completion tokens/task, median | mean | steps/task, median |
|---|---|---|---|
| v25 (n=129) | 5,653 | 6,707 | 18 |
| v26 (n=129) | 5,769 | 6,248 | 19 |
| v27 (n=8) | 3,968 | 4,560 | 16 |

So the two full baselines agree closely at ~5,700 median completion tokens. **The arm has taken
only if median completion tokens per task rise clearly above ~5,700.** If they do not move, the
larger budget never bound and the outcome is not a measurement of more reasoning - it is a
measurement of nothing, which is the FINDINGS 23 trap.

**Stop rule, fixed now.** On 8 tasks: if median completion tokens stay inside the 5,600-5,900
band the baselines occupy, the budget is not the active constraint and the 129-task arm is not
worth 3.5 h. If they rise, proceed, and judge the outcome only at n=129.

**No claim will rest on this probe's resolved count.** 8 tasks at a ~10% base rate gives 0 or 1
either way, and v27 already showed 2 of 8 from noise alone.

**Honest prior: better than the last three levers, still modest.** This is the first lever
aimed squarely at fix content rather than at procedure, retrieval or mechanics, and the public
configs are evidence that someone tuned these numbers deliberately. But those numbers were
tuned for a 31B, a four-minute-per-task budget and 28 tool calls; nothing says a 4B model uses
a larger thinking budget well, and FINDINGS 40 is the standing reminder that more generation
from this model has previously meant more narration and fewer tool calls.

## 51. The generation budget is not the constraint: 4x the thinking budget produced no more thinking (v28, 8 tasks, 0.3 h)

`GEN_BUDGET='wide'` at prompt `cb9506`. The config reached the run - `runs/v28/sampling_as_run.yaml`,
pulled from the run's own `submission.zip`, carries `max_output_tokens: 8192` and
`thinking_budget: 4096` against the baseline 4,096 / 1,024.

**The manipulation check fails, paired on the same 8 tasks** (`kaggle/audit_gen_paired.py`):

| run | budget | prompt | total completion tokens | median |
|---|---|---|---|---|
| v25 | base | cb9506-era | 52,831 | 6,800 |
| v26 | base | c43059 | 43,123 | 4,441 |
| v27 | base | ae14e9 | 36,479 | 3,968 |
| **v28** | **wide (4x/2x)** | cb9506 | **31,998** | **3,096** |

Generation did not rise. It was lower in 6 of the 8 tasks than the same tasks at base budget,
mean tool calls fell from 11.2 to 10.0, and resolved was 2 of 8 in both. **The model does not
use more thinking when it is allowed more.** The budget was never binding, so by the stop rule
fixed in FINDINGS 50 there is no 129-task arm here and the lever is closed.

**What cannot be claimed.** Three runs at the *same* base budget on these same 8 tasks span
52,831 to 36,479 - a 45% spread - so v28's 31,998 sits inside the run-to-run variation. The
honest statement is **no detectable increase**, not a decrease. This is the FINDINGS 42 lesson
in a new place: the noise floor has to be measured per metric before a difference in it means
anything.

### 51a. My own pre-registration used the wrong comparator

FINDINGS 50 fixed the stop rule as "median completion tokens staying inside the 5,600-5,900
band the baselines occupy". That band came from two **n=129** runs, and this probe is **n=8**
on a fixed subset which generates less regardless of the arm - v27, at base budget, already sat
at 3,968. Read literally, my own rule would have called a base-budget run a failed
manipulation.

The rule should have been paired from the start: the same 8 tasks, this arm against a
base-budget run. The conclusion survives because it is the stronger direction - tokens did not
rise - but the stop rule as written was not a valid test, and a pre-registration that is wrong
is worth only what the metric behind it is worth. **An 8-task probe's comparator must be the
same 8 tasks, never a full-set statistic.**

### 51b. Levers closed, and what that leaves

Five interventions have now been measured and closed, four of them by probes costing 0.3 h each:

| lever | verdict | cost to find out |
|---|---|---|
| retrieval / `locate` | fixed and **not** the constraint (hit@3 70%, canned 0%) | 3.5 h + free CPU |
| `edit_lines` tool swap | 0 of 31 calls wrote (FINDINGS 32) | 0.3 h |
| LoRA, two attempts | unusable; cause now **unknown** (FINDINGS 48) | 11.08 h |
| reproduce-before-edit gate | 0 of 8 complied (FINDINGS 45) | 0.3 h |
| **generation budget** | **not binding; no more thinking** | **0.3 h** |

What remains unexamined is narrow and honest: the **repair content** itself, where FINDINGS 46
puts ~40 tasks per run on a gold-changed line with the wrong replacement. Every scaffolding
lever around that gate is now measured inert. That is either the model's ceiling on this
harness - which the 0.06 public score is consistent with - or it needs the weights to change,
which returns to lever 2 and to the token-id probe that decides whether lever 2 is startable.

## 52. The near miss is not near. 85% of failed patches contain none of gold's added lines

FINDINGS 46 measured that about half of wrong patches touch a line the gold patch also
changes, and I summarised that as "the agent is on the exact right line writing the wrong
replacement". The first half is a measurement. The second half is a reading I added on top
of it, and it carries an implication - that the gap is small - which FINDINGS 46 never
tested. Two free CPU audits now test it, on both n=129 runs.

`kaggle/audit_repaircontent.py` asks, for every failed task, whether any line the agent
writes matches a line the gold patch adds. `kaggle/audit_coverage.py` asks how much of the
gold patch the agent covers. Both compare against gold's *genuinely new* lines: added minus
removed, because a rewritten hunk lists untouched context as `+` lines and matching those
scores a hit for copying the surroundings.

That correction mattered. The first version of `audit_repaircontent.py` did not make it and
reported 14-16% "exact" repairs. Nearly all were context lines - `for key in
received_body.keys():`, `import os` - carried along inside a block the agent and the gold
patch both rewrote. Filtering to genuinely new content on both sides halved it. A content
comparison that counts context is a seam failure in the detector, not a result.

Coverage of gold's added lines, failed tasks only:

| coverage | v25 | v26 |
|---|---|---|
| 0% - none of what gold adds | 95 (85.6%) | 97 (85.1%) |
| 1-49% | 11 (9.9%) | 11 (9.6%) |
| 50-99% | 2 (1.8%) | 3 (2.6%) |
| 100%, still failed | 3 (2.7%) | 3 (2.6%) |

Median gold patch: 6 added lines. And the line-level view agrees - of the ~33 near misses
per run, roughly 6-10 write a line gold also adds, 5-7 land within 0.80 similarity, and
17-20 are further away than that.

So the two explanations for a failing near miss separate cleanly. **Incomplete patch is not
the story**: only 3 tasks per run write all of gold's added lines and still fail, and only
13-14 write any of it. The story is that the replacement content is wrong, and mostly not
slightly wrong.

This weakens the repair-adapter plan rather than killing it. "On the right line, one token
off" would be an ideal supervision target, and that is not what the data shows; the right
line with substantially different content is a harder target, and the honest prior on a
~6 GPU-hour retrain closing it is low. What the measurement cannot say is whether supervision
would move the content, only that the starting distance is larger than FINDINGS 46 implied.

The procedural point is the one worth keeping. FINDINGS 46 was correct and I overread it in
the same sentence that reported it. A statistic and the mechanism it suggests are different
claims, and the second one needs its own measurement before it steers GPU hours.

## 53. Half of all edit_file calls are rejected, and the agent cannot recover from the file it broke

Found by chasing a single oddity. `rich_4077` resolved in v25 and failed in v26 with the same
395-character patch, which looked like harness nondeterminism. It was not. In v26 the agent
made one edit that applied cleanly and left an `IndentationError` on the line it touched;
from then on every further edit came back "old_string not found", because the file no longer
matched the context it was reasoning from. It spent the rest of its budget fighting a file it
had broken, then submitted anyway. The model had found the right file, the right method and
the right fix.

`kaggle/audit_editfail.py` counts the outcome of every `edit_file` call in both n=129 runs.

| outcome | v25 | v26 |
|---|---|---|
| applied | 207 (46.1%), 121 tasks | 220 (50.8%), 121 tasks |
| `old_string` not found | 196 (43.7%), **53 tasks** | 148 (34.2%), **43 tasks** |
| ambiguous, >1 occurrence | 26 (5.8%), 12 tasks | 39 (9.0%), 16 tasks |
| malformed call, `old_string` absent | 19 (4.2%), 9 tasks | 21 (4.8%), 11 tasks |

**About half of every edit the agent attempts is rejected.** Three things follow.

The not-found failures are *concentrated*, not spread: 196 rejections across 53 tasks, about
3.7 per affected task. This is a retry loop, not occasional bad luck. And it is not a matching
problem we can soften - the harness `edit_file` already runs a three-tier matcher (exact,
then whitespace-flexible, then regex over code delimiters). When all three miss, the string
the agent is asking for is genuinely not in the file. It is reasoning from stale or imagined
context and retrying it.

Tasks with two or more rejections resolve at 3/51 (v25) and 1/47 (v26), against roughly 12%
overall. Suggestive, and confounded: a hard task invites more flailing, so the flailing need
not be the cause.

A syntax error naming a file our own edit applied to appears in 5 tasks (v25) and 11 (v26),
none resolved. I report this weakly on purpose. The first version of the detector matched any
syntax error anywhere in the output and found 13 and 18 - a test run prints tracebacks from
files we never touched. Requiring the message to name a file we actually edited roughly
halved it. And 0 resolved out of 16 is what a ~12% base rate would produce about 2% of the
time by chance alone, so it is a hint, not a result.

The malformed calls are the cleanest waste: 40 calls across both runs where the model emits
`edit_file` with no `old_string` at all. Nothing about the task is hard there.

This is the first lever since the retrieval fix that is not about the weights. Unlike the five
closed ones it has a mechanism that is visible in the traces rather than inferred, and the
candidate intervention is a prompt rule - after a rejected edit, re-read the region before
retrying, and never resend an `old_string` that was already rejected. Per the standing habit
it gets an 8-task probe with a manipulation check first: if the rule does not reduce repeated
identical `old_string` retries, any score difference is noise and the lever closes.

## 54. The probe crashed at 8 minutes and reported RUNNING for three hours

The token-id probe was cancelled after about three hours of wall clock. Its log, which
survives a cancel, shows it had been dead almost the whole time: last log event at
**t=489 s**, a `torch.OutOfMemoryError` trying to allocate 20 MiB during CUDA graph capture.
`EngineCore failed to start`, all four workers terminated, and the kernel then sat in status
`RUNNING` for roughly 170 further minutes.

Three things I reported during those three hours were wrong, and all three came from reading
a proxy instead of the thing itself.

**It was not one L4.** I read `machine_shape: "NvidiaL4"` out of `kernel-metadata.json` and
told the user "single L4, so no x4 billing - my worry about that is unfounded", retracting a
hypothesis that was correct. The log says `tensor_parallel_size: 4`, `world_size=4`,
`Worker_TP0` through `Worker_TP3`. The kernel had four GPUs, and because my code read
`tensor_parallel_size=torch.cuda.device_count()`, it used all four to serve a model that
loads in 3.63 GiB on one. **The metadata file is what was pushed, not what was allocated** -
the same seam as FINDINGS 25, one layer out: I inspected the request and reported it as the
machine.

**It was not loading.** Every status check I made after 22:59 was of a crashed kernel, and I
read each one as slow progress and said so. The Kaggle status endpoint reports the *session*,
not the computation, so watching status is not watching progress. A watcher that polls status
cannot distinguish a long load from a dead engine; only the log can, and the log is only
retrievable once the kernel stops.

**The cost is larger than I said, and I cannot measure it.** L4x4 bills double per the project
rules, so ~3 h of wall clock is plausibly ~6 GPU-hours rather than the 3 I quoted - about a
fifth of the weekly quota, for nothing. Whether Kaggle bills a hung post-crash kernel for the
full wall clock I do not know, and quota is visible only in the Kaggle UI, so this stays an
estimate.

What the eight minutes before the crash did establish, from the tokenizer rather than from
vLLM's parser source, independently reconfirming FINDINGS 48:

| string | ids |
|---|---|
| `<\|tool_call>` | [48] |
| `<tool_call\|>` | [49] |
| `<\|"\|>` | [52] |
| `<\|turn>` | [105] |
| `<turn\|>` | [106] |

All single tokens. The adapter assert also passed - exactly one candidate, sha
`b81116a35e567bb2`, random_v12 - and the rendered prompt tail shows the chat template emitting
Gemma's native argument syntax with tools declared. So the probe's setup is sound and only the
engine configuration was wrong.

Fixed in `kaggle/build_tokprobe_nb.py`: `tensor_parallel_size=1`, `enforce_eager=True` (this
probe generates a few hundred tokens twice, so graph capture buys nothing and was the entire
failure), `gpu_memory_utilization=0.80`.

Two rules out of this. **Never derive the machine from the pushed metadata** - have the
notebook print `torch.cuda.device_count()` as its first GPU act, which the fixed version now
does. And **a status poll is not a progress poll**: a GPU kernel that has not finished at a
few times its estimate should be presumed failed rather than slow, because the evidence that
would distinguish them is withheld until it stops.

## 55. The edit-retry rule was already in the prompt, and is ignored 42% of the time

FINDINGS 53 proposed a prompt rule for the 50% edit rejection rate: after a rejected edit,
re-read the region before retrying, and never resend a rejected `old_string`. Checking
`system_as_run.md` for the two runs before writing anything - FINDINGS 43a's rule, that a
compliance detector is written against the prompt that actually ran - shows **the rule was
already there in both**. v25: "If an edit fails, do not resend the same `old_string`: re-read
the lines, then read the error. ... 'occurs N times' means it is not unique, so make it LONGER".
v26: "do not resend the same `old_string`: re-read the lines and use a shorter one."

So the rejection rate was measured with the instruction in place, and the lever is not to add
it. `kaggle/audit_editobey.py` asks whether the agent obeys it.

What the agent does with its next call after a rejected edit:

| next call | v25 | v26 |
|---|---|---|
| `edit_file` again | 126 (52.1%) | 130 (61.0%) |
| `read_file` - obeys the rule | 81 (33.5%) | 49 (23.0%) |
| `run_command` | 25 (10.3%) | 21 (9.9%) |
| `submit_patch` - gives up | 8 (3.3%) | 12 (5.6%) |

And the explicitly forbidden move, resending a byte-identical `old_string` that was already
rejected: **101 of 242 rejections (42%) across 47 tasks** in v25, **92 of 213 (43%) across 36
tasks** in v26.

This is the third independent instruction-following gate to fail by the same mechanism.
FINDINGS 43: the agent runs nothing before its first edit, 125/129 and 121/129, with the
prompt telling it to reproduce first. FINDINGS 45: the mechanical reproduce-before-edit gate,
0 of 8. Now: re-read before retrying, obeyed under a third of the time. **A behavioural rule
written into E4B's system prompt does not reliably become behaviour**, and the two wordings
here differ - v25's longer version got 33.5% compliance against v26's 23.0% - so sharpening
the words is a few points, not a fix.

The lever closes, and it closes before any GPU time, because the only mechanism available is
the one measured ineffective three times. The harness owns `edit_file`; we cannot wrap it, and
anything we offer through `run_skill_script` has to be *chosen*, which is the same compliance
problem one level out. The `edit_lines` skill already tested that and wrote on 0 of 31 calls.

What keeps this from being a large loss is FINDINGS 43's budget result: the median task uses
11 of 60 tool calls, so ~190 wasted calls per run cost little directly. The damage is the
3-6% of rejections where the agent answers a failed edit by submitting, and the tasks where it
is fighting a file its own edit broke (FINDINGS 53).

Seven levers are now closed: retrieval, `edit_lines`, LoRA twice, the reproduce gate, the
generation budget, and the edit-retry rule. Six of the seven cost under half a GPU-hour each
to close. What remains is the weights.

## 56. The delimiter hypothesis is dead, and the two adapter failures collapse into one cause

`sohanw23/gemma4-tokprobe` version 2, one L4, ~8 minutes, TP=1 and `enforce_eager` after the
FINDINGS 54 post-mortem. The pre-registered question was whether `random_v12` emits the
tool-call delimiter as its special token id or as ordinary characters.

| | token 48 present | characters `<\|tool_call>` present |
|---|---|---|
| base model (control) | 2/2 | 0/2 |
| `random_v12` adapter | 2/2 | 0/2 |

**Both emit token 48, neither emits the characters.** By the pre-registration this is
"HYPOTHESIS DEAD", and it is the second mechanism from FINDINGS 40 to fall - FINDINGS 48
retracted the "mangled delimiters" claim, and this retires the tokenized-as-text variant of it
as well. The adapter's rendered call is well formed:

```
call:run_command{command:cd /workspace && python -m pytest --version}
```

followed by token 49, the correct close.

**A new hypothesis from the probe output, and it is also dead.** The adapter's generation
continued past the close token into `## Phase 2. RUNNING: Setting up and Running Tests`, where
the base model emitted token 50 and stopped. Trailing narration after a closed call is a
plausible reason a parser would reject it, so I checked it against v24's traces rather than
recording it. Of the 56 agent turns in `runs/v24`, exactly **2** contain the close delimiter as
text, and **both end at it** - nothing follows. The trailing-prose mechanism is not what
happened in the run.

What that check did establish is sharper than the hypothesis it killed. In **54 of 56 turns the
adapter emits no tool call at all** - not a malformed one, not one in the wrong syntax. And 48
of those 56 turns contain `## Phase` scaffolding. It writes a plan and does not act.

So FINDINGS 40's "two unrelated reasons" collapses to **one cause across both adapters**, the
narration style of the training corpus (FINDINGS 40: `## Phase` is 21.4% of it):

| | prose chars/turn | tool calls/task | patch |
|---|---|---|---|
| `density_v11` (v23) | 1,200 | 5.8 | 0/8 |
| `random_v12` (v24) | 278 | 0.1 | 0/8 |
| no adapter (v21) | 637 | 8.4 | 8/8 |

v11 narrates at length and acts a little; v12 narrates briefly and barely acts at all. Both
learned to produce the corpus's prose rather than its actions. Uniform sampling fixed the
volume (FINDINGS 40, correctly predicted in advance) without touching what was being learned.

The probe also shows the behaviour is context-dependent, which matters for any retrain: given a
2,677-character system prompt and a two-message conversation, `random_v12` emits a correct tool
call as its first act. It is inside the full harness context that it narrates instead. So a
diagnostic on short prompts cannot certify an adapter for this harness, and the only honest test
of a fix is an in-harness probe.

Lever 2 therefore has an identified cause for the first time, and the fix is the one already
planned: supervise on tool-call tokens only, so the `## Phase` narration carries no loss.
Before any GPU hour, that gets a free CPU check - build the masked set and confirm the rendered
targets contain calls and no narration - and then the in-harness 8-task probe with the
manipulation check being tool calls per task, not resolve rate.

## 57. ACTION_ONLY: the fix FINDINGS 56 implies, and the free checks before any GPU hour

FINDINGS 56 left lever 2 with one identified cause - the corpus's narration - and one planned
fix. Implemented as `convert_trajectories.ACTION_ONLY`: on any assistant turn that also makes
a tool call, `content` is emptied. Supervision already covered the whole assistant span, so the
narration was precisely what was being taught; emptying it makes the supervised span **be** the
tool call, which needs no new masking logic. The existing span finder and the maskcheck
notebook verify it unchanged, which is the point - the proven machinery is reused rather than
replaced.

A turn with **no** call keeps its content. That distinction is deliberate: a no-call turn is the
model reasoning, not the corpus's scaffolding, and `thinking_config` still allows private
reasoning at inference. What the change gives up, stated plainly, is that the model is taught
to act without first writing a plan. Our system prompt supplies the 7-step recipe, so the bet
is that the plan can come from the prompt. It is a bet.

Two checks, both costing nothing:

**`kaggle/test_action_only.py`, on the laptop.** Converts a synthetic row in the documented
schema and asserts the acting turns carry the call and no narration, the `edit_file` arguments
survive byte-identical, a narration-only turn still survives, and `check_messages` is clean. It
passes. It also **discriminates**: with `ACTION_ONLY = False` it fails on seven assertions,
naming the three `## Phase` strings that leak into acting turns. A test that passes either way
would have told me nothing, which is the FINDINGS 23/33 manipulation-check rule applied to my
own test.

**Section 5b of `gemma4-maskcheck`, a CPU kernel, no GPU quota.** The converter cannot see the
thing that matters: the rendered, tokenized, *supervised* text. 5b decodes the labels of every
window, asserts no `## Phase`-family scaffolding survives anywhere in them, and reports
supervised tokens per tool call. This is the gate on the arm - if it fails, ACTION_ONLY did not
take and no training run starts, because starting one would reproduce FINDINGS 56 at ~6
GPU-hours.

Two process notes from building this.

Shell escaping mangled a regex on the way into the notebook builder, the **fourth** such failure
in this project, and the documented lesson - write scripts to files rather than through shell
quoting - was one I had already recorded and did not follow. The notebook text was correct by
luck, because Python passes an unrecognised `\s` escape through while warning about it.

And `nbformat` stamps a **random id on every cell**, so two builds of an unchanged notebook
never hash the same. I used a byte hash to check that a change had not altered the output; it
proved nothing, and two consecutive no-op builds confirmed it. A notebook comparison has to
compare cell sources, not file bytes - the same shape as FINDINGS 25, where the artifact
measured was not the artifact run.

## 58. The gate measured stale data, and I changed the design on its reading

maskcheck v8 failed 5b: 113 of 400 windows still carried `## Phase` in the supervised labels.
I read that as a refutation of a design choice - keeping assistant turns that make no tool
call, on the reasoning that a no-call turn is the model thinking rather than the corpus's
scaffolding - changed the converter to drop those turns, inverted the laptop test's assertion
to match, and said so.

Then v9 came back with **byte-identical figures**: 113/400, 102,921 supervised tokens, 537
calls, 191.7 tokens per call. A change with any effect cannot leave every number the same.

The maskcheck notebook reads both its data and its converter from the **data kernel's output**:

```
DATA = glob.glob('/kaggle/input/**/train.jsonl', recursive=True)[0]
CONV = os.path.dirname(glob.glob('/kaggle/input/**/convert_trajectories.py', recursive=True)[0])
```

So editing `kaggle/convert_trajectories.py` locally changes nothing until
`sohanw23/gemma4-data` is re-run and regenerates `train.jsonl`. Both maskcheck runs scored
data built before ACTION_ONLY existed. **ACTION_ONLY's effect has never been measured.**

This is FINDINGS 25 for the third time in this session - the artifact measured was not the
artifact changed - and the costly part was not the wasted CPU run, it was what I did with the
reading. The 113 windows are perfectly explained by acting turns' narration, which ACTION_ONLY
alone removes; they are no evidence at all about no-call turns. I had a plausible story, a
number that fit it, and I shipped a design change on the pair without checking that the number
could see the change.

Corrected: `ACTION_ONLY` and `DROP_SILENT_TURNS` are now separate flags, the second **off**.
ACTION_ONLY is measured first; silent turns are dropped only if 5b still fails afterwards. The
laptop test follows the flag rather than a reading. `build_data_nb.py` now writes both notebook
copies, like `build_nb.py` and `build_mask_nb.py` - it was the third builder maintaining its
push copy by hand.

The rule this leaves: **before reading a gate's result, confirm the gate can see the change.**
Where a notebook's inputs come from another kernel's output, a local edit is invisible until
that kernel re-runs, and a number that did not move is the first thing to check - not the last.

Order from here, all CPU and free until the last step: data kernel re-run (version 7, pushed)
-> maskcheck 5b against the new `train.jsonl` -> only then the training arm, whose own
manipulation check is tool calls per task.

## 59. ACTION_ONLY passes its gate, and the training economics improved as a side effect

`gemma4-maskcheck` v11, CPU, no GPU quota. Two failures preceded it and neither was the data:
v9 was stale (FINDINGS 58), and v10 failed on my own brittle assertion - section 2 probed
`rows[0]` and required all four template markers, which had worked by luck until regeneration
put a row whose only call is the closing `submit_patch` first. That row legitimately has no
tool response. The probe now scans for a row that contains one and asserts such a row exists,
so it tests the template rather than the order of the shuffle.

Before trusting the gate again I measured the regenerated `train.jsonl` directly:

| | count |
|---|---|
| rows | 2,699 |
| acting turns | 36,450 |
| acting turns still carrying narration | **0** |
| narration-only turns | **0** |

The second zero retires the design dilemma of FINDINGS 58 entirely. There are **no**
narration-only assistant turns in this data even with `DROP_SILENT_TURNS` off - the
`elif content and not calls` branch never fires, because every converted assistant turn makes
a call. So there was never a trade between teaching action and preserving reasoning: the corpus
contributes no reasoning-only turns. `DROP_SILENT_TURNS` is a no-op here, and the 113 windows
of FINDINGS 58 were entirely acting-turn narration, as inferred there and now confirmed.

The gate then passed on its own terms:

```
windows where tool output leaked into the labels : 0 / 400
windows where the system prompt leaked           : 0 / 400
windows whose labels still contain narration scaffolding : 0 / 400
ACTION_ONLY OK: every supervised span is action, not narration.
```

**A side effect worth more than it looks.** Supervised share of the corpus is now **22.7%**
(5.581M of 24.55M tokens), and **44.0%** across the densest 269 windows. Per 400 windows the
labels now carry 5,317 tool calls against 537 before - roughly ten times the decisions per
window, because shorter assistant turns let far more of them fit inside `MAX_SEQ`. The
economics of the arm changed, not just its content.

My prediction was directionally right and wrong in size: I said tokens per call would fall
well below 191.7, and it fell to 154.5, a 19% drop rather than a collapse. The reason is that
most supervised tokens were never prose - they are `edit_file` arguments, which is precisely
what should be learned. Prose was a minority of tokens while still appearing in 113 of 400
windows.

**An unresolved number that gates the ask.** Two estimates in this repo disagree on whether a
training kernel bills at 1x or 2x. `build_train_nb.py` states "There is no x2: these runs use
machine_shape NvidiaL4, a single L4" and corrects an earlier table for doubling it; the
maskcheck cost table doubles wall to quota. FINDINGS 54 showed `machine_shape` in the pushed
metadata is **not** what gets allocated - the tokprobe asked for NvidiaL4 and was given four -
so the comment's reasoning does not hold even where its conclusion might. No existing training
log records a GPU count, and quota is visible only in the Kaggle UI.

The training notebook already prints `GPUs: n` before anything else, so the next run settles it
from its own log. Until then the estimate is a **range**, and the cost table reads:

| windows | tokens | wall h | quota h, 1x - 2x |
|---|---|---|---|
| 544 | 4.24M | ~3.0 | 3.0 - 6.0 |
| 900 | 7.04M | ~5.0 | 5.0 - 10.0 |
| 2,699 | 24.55M | ~17.9 | 17.9 - 35.9 |

The full corpus is not affordable either way against a 30 h weekly quota. Set up at
**N_KEEP = 544** with `SMOKE_STEPS = 40` first, in a **new kernel** `gemma4-train-ao` so the
v11 and v12 adapters stay separately identifiable (FINDINGS 39, where a substring match picked
the wrong one). The smoke run costs minutes, reports the GPU count and a measured projection,
and the notebook's own standing rule is not to start a full run without that projection in
front of you.

The pre-registration for the arm, fixed here before the spend: the manipulation check is **tool
calls per task** on an 8-task in-harness probe, against 0.1 for `random_v12` and 8.4 with no
adapter. Resolve rate is not the check. If tool calls per task does not clear roughly half the
no-adapter figure, ACTION_ONLY did not fix what FINDINGS 56 identified and lever 2 closes for
good rather than being retried at a larger N_KEEP.

## 60. The quota multiplier is 2x, measured. And my "smoke run" was 59% of a training run.

`train-ao` v1 printed, before it crashed:

```
rank 16 | lr 0.0001 | accum 8 | smoke 40
GPUs: 4
2699 of 2699 windows | 25.0M tokens
```

**`GPUs: 4`.** The 1x/2x question that FINDINGS 59 left open is settled: a training kernel is
allocated four L4s and bills at **2x wall clock**. `kernel-metadata.json` says
`machine_shape: "NvidiaL4"`, a single L4, and that is the second time that field has been
ignored - the tokprobe asked for one and was handed four (FINDINGS 54). A comment in
`build_train_nb.py` had used that field to deny the 2x and to "correct" an earlier cost table
by halving it. The earlier table was right; the correction was wrong, and it was wrong for a
reason already recorded in this file. Every training estimate that relied on it was
understated by half.

| windows | tokens | wall h | quota h (2x, measured) |
| --- | --- | --- | --- |
| 544 | 4.24M | 3.0 | **6.0** |
| 900 | 7.04M | 5.0 | 10.0 |
| 2,699 | 24.55M | 17.9 | 35.9 (over the weekly 30 h) |

**v1 died on a bug I had already fixed elsewhere.** The crash was
`AssertionError: marker missing from the rendered text: <tool_response|>` - the identical
brittle probe that failed maskcheck v10, which takes `rows[0]` and demands all four template
markers. A row whose only call is the closing `submit_patch` has no tool response by design.
I fixed it in `build_mask_nb.py` and did not fix this builder's own copy. Fifth instance in
this project of one logical thing kept in several hand-maintained copies. Swept all five
builders afterwards: only these two ever had it, both now fixed.

**The expensive error: `SMOKE_STEPS` counts steps, and a step is `ACCUM` windows.**
`SMOKE_STEPS = 40` with `ACCUM = 8` is **320 windows - 59% of N_KEEP=544**. At the measured
389 tok/s that is ~1.8 h wall, **~3.6 quota-h**, and because `SMOKE_STEPS != 0` the notebook
prints `SMOKE run - nothing saved.` So it trains most of an adapter and discards it, after
which the full run costs 6.0 h more. I described this to the user as costing "minutes" - wrong
by about a hundredfold. The 57-minute elapsed time I was treating as a possible hang was in
fact exactly on projection.

Rule: a smoke run is **steps x ACCUM windows**, not steps. Budget ~0.9 quota-minutes per
window (7.8k tokens/window at 389 tok/s, doubled). 5 steps = 40 windows = ~0.3 quota-h is a
smoke test. `SMOKE_STEPS` now defaults to 0.

**A second near-miss, checked rather than assumed.** maskcheck v11 passed the ACTION_ONLY
gate, but maskcheck and the trainer keep *separate copies* of the span-finding code, so the
gate validated one and the GPU spends on the other - the FINDINGS 25 seam exactly. Diffed
them: `assistant_char_spans` differs only by a docstring and a one-line refactor, `encode`
only by variable names and whether a reason string is returned, and both cap at
`max_seq = 14336`. Semantically identical, so v11's result does transfer. Worth the two
minutes it took, and it should have been done before trusting the gate rather than after.

**The 389 tok/s baseline was not missing.** When the run passed 54 minutes I said there was no
recorded training rate to judge it against, having looked in `runs/lora*/` - where there is
none, because `lora8` is the no-op adapter test. The rate was sitting in a comment in
`build_train_nb.py`. Look in the builder, not only the logs.

## 61. The ACTION_ONLY data trains. The run that proved it saved nothing.

`train-ao` v2 ran 1.7 h, reached step 30 of 40, and died in `backward` with
`OutOfMemoryError: Tried to allocate 5.74 GiB. GPU 1 has ... 4.07 GiB free`. Because the
adapter was written only after the loop, **3.4 quota-hours produced a log and no adapter.**
What the log does contain is the first real evidence on the arm:

```
trainable params: 34,881,536 of 8,100,132,814 (0.431%)
step    1/40  loss 1.6833      380 tok/s    3.1 min
step    5/40  loss 1.5197      374 tok/s   17.0 min
step   10/40  loss 0.8053      377 tok/s   31.9 min
step   15/40  loss 0.5192      376 tok/s   48.4 min
step   20/40  loss 0.4046      377 tok/s   63.5 min
step   25/40  loss 0.3834      377 tok/s   79.8 min
step   30/40  loss 0.3934      376 tok/s   95.8 min
```

**The labels are learnable:** 1.68 -> 0.38 in 25 steps, flat after. This is the first thing
measured on ACTION_ONLY that is about learning rather than about structure; maskcheck only
ever showed the supervision was in the right place. It does **not** yet say the adapter acts
in the harness - that is the pre-registered check and still needs an adapter.

Three facts worth keeping:

- **E4B is 8.1B parameters**, not 4B (`8,100,132,814`). The "4B" is the MatFormer effective
  size. Memory budgeting should use 8.1B.
- **377 tok/s measured**, against the 389 used for every projection in this repo. Close
  enough that the estimates stand, now first-hand on this config.
- **544 windows is 4.91M tokens, not 4.24M** as the builder's table claimed. So N_KEEP=544
  is 3.6 h wall = **7.2 quota-h**, not the 6.0 h I quoted when asking to spend it.

**Why the OOM is not a tuning problem.** Gradient checkpointing was already on,
`expandable_segments:True` already set, per-device batch already 1, and the loss already
avoids materialising full-vocabulary logits (section 6 computes the LM head on supervised
positions only). The failure is a single near-`MAX_SEQ` window needing 5.74 GiB in one
allocation. So the fix is not to make every step cheaper, it is to stop one window from
ending the run.

Three changes, all in `build_train_nb.py`:

1. **OOM guard.** `supervised_loss` + `backward` sit in `try/except
   torch.cuda.OutOfMemoryError`; a failing window is skipped, counted, and reported at the
   end with its token length. Caveat recorded honestly: the handler calls `zero_grad`, which
   discards the gradients already accumulated in that `ACCUM` window, so up to 7 good windows
   are dropped with the bad one. The alternative - continuing from a half-finished backward -
   leaves some parameters with gradients and others without, which is worse.
2. **`CKPT_EVERY = 10`.** `save_adapter()` is defined *before* the loop and called every 10
   steps, so a run that dies late still leaves a usable adapter. Section 8 now calls the same
   function instead of keeping its own copy of the save - this project has had five
   duplicate-copy bugs and one of them cost v1.
3. **`SMOKE_STEPS` is now `STOP_AFTER`, and a capped run SAVES.** Discarding the adapter is
   what turned v2's OOM from a setback into a total loss. The cap is 40, pre-committed from
   the loss curve above: flat from step 25, so the 68 steps N_KEEP=544 implies would pay 2.7x
   past the plateau. 40 steps is 320 windows, ~2.1 h wall, **~4.3 quota-h** - cheaper than
   the 7.2 h full run and sufficient for the pre-registered question, which is whether the
   adapter acts at all.

The cap has to be set before pushing: **the Kaggle CLI has no cancel subcommand**, so a
running kernel cannot be stopped from here at all. That is why v2 ran to its OOM rather than
being killed once the mis-sizing was understood.

## 62. The pre-registered criterion failed its own validation, before any data arrived.

Wrote the verdict for the ACTION_ONLY arm as a script (`kaggle/verdict_ao.py`) while the
training run was still going, so the rule would be code rather than a judgement made after
seeing the numbers. Then validated the script against the runs whose answers are already
known. Two things came out of that, both before any ACTION_ONLY data existed.

**1. The baseline in every table here needed to be paired, and was.** `runs/v21` with no
adapter is **12.5 calls/task over 129 tasks**; restricted to the 8 tasks the adapter probes
actually ran it is **8.4**. The 8.4 that FINDINGS 56 and the pre-registration carry is the
paired figure and is correct - but a script that reads the whole directory reproduces 12.5
and silently compares an 8-task probe to a 129-task run. `verdict_ao.py` now restricts the
baseline to the probe's own task ids.

**2. The criterion itself was wrong, and would have passed a dead adapter.** Measured on the
same 8 tasks:

| condition | calls/task | patch produced | touched gold | resolved |
| --- | --- | --- | --- | --- |
| no adapter (v21, same 8) | 8.4 | **8/8** | 4/8 | 1/8 |
| `density_v11` (v23) | 5.8 | **0/8** | 0/8 | 0/8 |
| `random_v12` (v24) | 0.1 | **0/8** | 0/8 | 0/8 |

The pre-registration made **calls/task >= 4.2** the primary check. `density_v11` scores
**5.8** and produced **not one diff on any task**. So the rule as written would have returned
PASS on an adapter already known to be a total failure, and the arm would have proceeded to a
larger N_KEEP on the strength of it. That is the same shape of error as FINDINGS 58: a
plausible story, a number that fits it, and no check that the number discriminates.

Replaced with **patch produced (`patch_chars > 0`) on >= half the tasks**, which separates
all three known conditions perfectly - 8/8 against 0/8 and 0/8 - and is still not resolve
rate, so it keeps the reason resolve rate was rejected in the first place: 8 tasks cannot
distinguish a real effect from noise. Validated both ways: the rule FAILS v23 and v24, and
PASSES v21 (116 of 129 patches against a threshold of 64). calls/task, touched-gold and
resolved are all still reported, as diagnostics.

**Also corrected: "8/8" never meant resolved.** The tables in FINDINGS 40 and 56 use "patch"
for a non-empty diff. The no-adapter baseline resolves **1 of these 8**, and touches the gold
file on 4. Anyone reading "no adapter 8/8" as eight fixes would be wrong by a factor of
eight, and the arm's success condition is not "match 8/8 resolved".

The criterion was changed **before** the run landed, and the reason is recorded here so the
change cannot later be mistaken for fitting the result. A criterion that has not been run
against cases whose answers are known is not pre-registered, only written down.

Also prepared while the run was going, all CPU-free: `kaggle/prep_eval_ao.py`, which pins the
new adapter by content hash (FINDINGS 39: a path substring match picked the wrong adapter
once, and both adapters we hold are rank 16) and wires `build_nb.py`; a separate
`gemma4-eval-ao` kernel so the probe cannot overwrite the baseline eval's output; and
`build_nb.py` now owns that third notebook copy rather than leaving it to be hand-copied.

## 63. The ACTION_ONLY adapter exists. Both run fixes were load-bearing.

`train-ao` v3 ran to its cap and saved:

```
40 optimizer steps | warmup 5
step    1/40  loss 1.6833      387 tok/s    3.1 min
step   10/40  loss 0.7879      380 tok/s   31.7 min
  saved checkpoint at step 10 (lora_B max abs 0.0007706)
step   20/40  loss 0.4022      379 tok/s   63.0 min
  saved checkpoint at step 20 (lora_B max abs 0.001488)
step   30/40  loss 0.3927      379 tok/s   95.1 min
  saved checkpoint at step 30 (lora_B max abs 0.001831)
OOM on window 156 (10600 tokens) - skipped (1 so far)
step   40/40  loss 0.3172      379 tok/s  126.4 min
40 steps, 2.87M tokens, 126.4 min, 379 tok/s
this run: 2.87M tokens, 2.11 h wall, 4.21 h quota
windows skipped for OOM: 1  (largest 10600 tokens)
tensors: 516 | 69.8 MB | lora_B max abs 0.0018768310546875
adapter OK - matches the format verified in run v10
```

**The OOM guard fired exactly once and the run survived.** Without it this would have been a
third consecutive training run destroyed by one window, and the 4.21 quota-h would have
bought another log. The guard was not a precaution, it was the difference between an adapter
and nothing.

**My diagnosis of the cause was wrong, though.** FINDINGS 61 called it "a single
near-`MAX_SEQ` window". The window that OOMed is **10,600 tokens**, well under the 14,336
cap - so length alone does not predict it, and a length filter would have had to discard far
more than one window to catch this one. The guard works because it is reactive, not because
the diagnosis was right. What actually drives the 5.74 GiB spike is unidentified; it is
plausibly the supervised-position count rather than the sequence length, since the LM head is
applied to supervised positions only. Not measured, so it stays a hypothesis.

**Cost and rate, measured:** 379 tok/s on 4x L4, against the 389 every projection in this
repo assumed - so the estimates stand. 2.11 h wall billed as **4.21 quota-h**, matching the
4.3 h predicted from the loss curve. The full 2,699-window corpus would be **36.0 quota-h**,
above the weekly 30 h ceiling, which settles that it is not reachable in one week.

**Loss: 1.68 -> 0.3172.** The step-40 figure is below the step-25-30 plateau (0.382, 0.393),
so the curve was not as flat as the cap assumed - the cosine schedule's final low LR
plausibly explains the late drop. Pre-committing the cap at 40 was still right given no
cancel exists, but a longer run is not obviously past diminishing returns the way I claimed.

**Adapter identity is pinned by content**, not by path: sha256 `4b19ee793d1d5384`, 69.8 MB,
516 tensors, `lora_B` non-zero (0.00188) so it is not the no-op. FINDINGS 39's wrong-adapter
mistake cannot repeat silently.

**The probe is paired and verified as paired before it ran.** All three baselines are
`condition='full'` on `gemma-4-e4b-it-qat-w4a16-ct`, and v23 and v24 ran an identical set of
8 tasks: fastapi_11194, fastapi_11355, httpx_3672, requests_6589, requests_6592, rich_2725,
rich_2943, rich_3006. `verdict_ao.py` restricts the no-adapter baseline to whatever ids the
probe actually ran, so the pairing holds even if the subset selection ever changes.

Pushed as `gemma4-eval-ao`, its own kernel, so it cannot overwrite the baseline eval's output.
Verdict rule is fixed and in code (FINDINGS 62): **patch produced on >= 4 of 8**.

## 64. A leaderboard noise replicate, and two of my claims withdrawn.

**The submission slot was being wasted.** One submission per day is free signal - no GPU
quota, no money - and the competition had received **one** submission since Nov 17 (ref
58465480, 0.06) with the final deadline Dec 2. Three days of signal went unused while the
GPU arm consumed quota. Confirmed from the API that the cap is real: after submitting,
`0 submissions remaining today`.

`submission/` is unchanged since that upload (clean tree at `03bfe87`, "Revert to cb9506"),
so today's slot could only carry a byte-identical config. Submitted anyway as **ref
58653612**, explicitly as a replicate: the project has a *local* noise floor but no
leaderboard one, and without it a future one-task gain cannot be called detectable. The
agent is identical, so any score difference is leaderboard variance.

Registered before the score lands: the hidden public split is ~60 tasks, so one task is ~1.7
points. If the replicate returns 0.06 the variance is under a task; if it returns 0.03 or
0.10, then single-task improvements are invisible on this board and selection must be made on
the 129 dev tasks alone.

**Withdrawn: a noise figure I had no right to quote.** I described four 129-task runs - 14,
13, 10, 10 resolved - as "essentially the same config" and derived "+/-1.5 points" from the
spread. They are not repeats: v15 and v21 differ in whether the localiser worked at all, v25
and v26 in the prompt. The project's real noise floor comes from genuine identical repeats
(v8/v9, v6/v14, FINDINGS 2 and 20): **8 flips on 32 tasks**. A spread across runs that differ
is not a noise measurement, it is four different measurements.

**Withdrawn: "we may be sitting on a better config than we submitted."** v15's 14/129 is the
best 129-task resolve count on record, and `runs/v15` holds only a CSV - no
`system_as_run.md`, no traces - so it looks unreproducible. But FINDINGS 27 already settles
it: v15 is the same config as v21 **with a dead localiser**, and repairing the localiser gave
10/129, paired McNemar p = 0.344. So there is no better config going unsubmitted, and the
submitted 0.06 sits right next to v21's 7.8% locally. Checked before acting on it; the
hypothesis was wrong.

**Noted while checking the zip:** `skills/edit-lines/` is still packaged, from the closed
`edit_lines` lever. `agent.yaml` declares only `skills/locate`, so the files are inert - a
few KB, no behavioural effect - but they are dead weight in the artifact and should come out
when the submission is next touched for a real reason. Not worth a submission slot on its own.

## 65. ACTION_ONLY PASSES the pre-registered check. And the adapter now over-acts.

`gemma4-eval-ao` v2, 8 tasks, `condition='full'`, adapter identity confirmed in the log
before the result was read (`adapter identity verified by sha256: 4b19ee793d1d5384`,
`discovered adapters: ['main_lora'] ranks [16]`) - so the gate demonstrably saw the change,
which FINDINGS 58 is about.

| | no adapter (v21, same 8) | `density_v11` | `random_v12` | **ACTION_ONLY** |
| --- | --- | --- | --- | --- |
| patch produced | 8/8 | 0/8 | 0/8 | **7/8** |
| tool calls / task | 8.4 | 5.8 | 0.1 | **33.9** |
| touched gold file | 4/8 | 0/8 | 0/8 | **6/8** |
| resolved | 1/8 | 0/8 | 0/8 | **1/8** |

**VERDICT: PASS**, 7 patches against the pre-registered threshold of 4. Two adapters in a row
produced nothing at all; this one produces diffs on 7 of 8 tasks and touches the gold file
more often than no adapter does. FINDINGS 56's diagnosis - that the corpus taught narration
and the adapters stopped producing work - is now supported by an intervention that changed
the behaviour it targeted. **Lever 2 is open again, for the first time in this project.**

**Resolve rate is 1/8, identical to no adapter, and that is not a result.** 8 tasks against
an 8-flip-per-32 noise floor cannot show an effect either way. This was pre-registered as not
the criterion precisely so a flat resolve figure could not be read as failure, and a good one
could not be read as success.

**The new failure mode: the adapter over-acts.** 33.9 calls/task against 8.4, and the live
budget (`eval_config.yaml`: `max_tool_calls: 60`, `max_turns: 75`, `max_time_minutes: 6`) now
binds:

| task | calls | v21 calls | patch chars | gold | resolved |
| --- | --- | --- | --- | --- | --- |
| fastapi_11355 | **60** | 11 | **0** | no | no |
| requests_6592 | **60** | 7 | 578 | yes | no |
| httpx_3672 | 50 | 10 | 3625 | yes | no |
| fastapi_11194 | 33 | 11 | 1820 | yes | no |
| rich_2725 | 29 | 9 | 2601 | no | no |
| rich_2943 | 17 | 9 | 399 | yes | **yes** |
| rich_3006 | 14 | 4 | 569 | yes | no |
| requests_6589 | 8 | 6 | 469 | yes | no |

**2 of 8 exhausted the 60-call budget**, and one of them - `fastapi_11355` - spent all 60
calls and produced no diff at all. That is the single failure inside the 7/8. Mean wall time
is **229 s against 84 s** for no adapter on the same tasks, 2.7x, against a 360 s per-task
limit and a 12-hour total for ~120 hidden tasks. So this adapter is a budget risk on the real
submission even though it passed the manipulation check.

Correction: the cap is **60** tool calls. CLAUDE.md still records the old 5 min / 45 calls,
and I quoted 45 from it before reading `eval_config.yaml`. The config as run is the authority
(FINDINGS 43a, the same rule that killed the edit-retry lever before it cost anything).

**What this does and does not license.** It licenses continuing lever 2. It does **not**
license scaling N_KEEP on the strength of a resolve figure measured at n=8, and it does not
show the adapter helps. The two questions now separable, and neither answered:

1. Does it resolve more at n=129, where the noise floor is known? Needs a paired 129-task run
   against v21/v25, same config, ~4-6 quota-h by the standing estimate.
2. Is the over-acting a budget artefact or a loop? 60 calls producing 0 bytes looks like the
   edit-retry pathology of FINDINGS 55 (42-43% of rejected `old_string`s resent byte-identical),
   now with more turns to spend on it. Checkable free from the traces this run already wrote.

Question 2 is free and comes first.

## 66. What ACTION_ONLY actually did: prose halved, acting restored, and a repetition loop.

Measured on the same 8 tasks, prose counted **per acting turn** (a turn that carries a tool
call). Note the denominator: FINDINGS 40's chars/turn figures are over all turns, so these
numbers are a different measure, not a correction of those.

| | acting turns | prose chars / acting turn | continuation nudges | patch produced | identical-call repeats |
| --- | --- | --- | --- | --- | --- |
| no adapter | 75 | 1151 | 0 | 8/8 | **2.7%** |
| `density_v11` | 46 | 1451 | 36 | 0/8 | - |
| `random_v12` | 1 | 2478 | 24 | 0/8 | 0% |
| **ACTION_ONLY** | **293** | **498** | 6 | **7/8** | **48.5%** |

**The intervention did what it was designed to do.** Prose per acting turn fell from 1151 to
498, acting turns went from 1 and 46 to 293, and the harness's "you made no tool call" nudges
fell from 36 and 24 to 6. Three independent signals all moved the right way. This is a real
manipulation check, not an inference from the loss curve.

**And it introduced a worse pathology.** 48.5% of all calls are byte-identical repeats of a
call already made in the same task, against **2.7%** for no adapter on the same 8 tasks and
8.9% / 11.1% over all 129 in v21 / v25. The prompt as run forbids it in those words ("Do not
repeat the same command. If something fails twice, try a different approach.") - a fourth
instruction-following failure after FINDINGS 43, 45 and 55. One caveat on the counting that
cuts the other way: the prompt *commands* one repeat at step 6 ("Run the same `python3 -c`
command again"), so a few percent of repeats are obedience, not disobedience. The base rate
of 2.7-11% bounds that, and it cannot account for 48.5%.

`fastapi_11355` is the extreme and explains the one non-patch in the 7/8: **74 repeats out of
75 calls**, the same `run_command {'command': 'ls -la /workspace'}` over and over, with the
prose shrinking as it goes - 730 chars, then 125, then 68. It exhausted the budget and
produced no diff. `requests_6592` is the same shape, 50 repeats of 62 calls.

**The over-acting is not the edit-retry pathology.** That was my first guess, from FINDINGS
55. Wrong: `edit_file` is only 13 of 293 calls. The loop is in `run_command` (159 calls, 84
repeats) and `read_file` (105 calls, 55 repeats) - redundant re-observation, not retrying a
rejected edit.

**Hypothesis, not measured:** the narration was partly load-bearing. With `content` emptied on
every acting turn, nothing in the supervised text carries what has already been tried, so
each turn presents the model with the same apparent situation and it chooses the same action.
If that is right, the fix is neither all narration nor none of it, but keeping enough to
track progress. It is equally possible this is a decoding artefact - temperature 0.2 and
top_p 0.95 (`configs/sampling.yaml`) is near-greedy, which is where degenerate loops live,
and the config carries no frequency or presence penalty. Those two causes make different
predictions and the cheaper one is testable first.

**Method note on a null result I nearly published.** My first attempt to measure prose read
`step['thought'] / ['content'] / ['text']`, got 0 chars/turn for every condition, and would
have read as "no prose anywhere". Those keys do not exist in this schema - the fields are
`message`, with `extra.event_type` and `tool_calls`. A null from a probe that cannot see the
quantity is not a measurement, which is the FINDINGS 58 rule applied to my own analysis
rather than to a kernel.

## 67. frequency_penalty is incompatible with verbatim-copy tools. Lever closed for ~1 quota-h.

`gemma4-eval-ao` v3: same 8 tasks, same adapter (sha `4b19ee793d1d5384` confirmed in the log),
one change - `frequency_penalty: 0.5`, verified present in the config as run.

| | calls/task | identical repeats | total calls | patch | gold | resolved | sec/task |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ACTION_ONLY, no penalty | 33.9 | 142 | 293 | **7/8** | 6/8 | 1/8 | 229 |
| ACTION_ONLY, fp=0.5 | 42.1 | 134 | 387 | **0/8** | 0/8 | 0/8 | 264 |

**Pre-registered outcome: decoding is NOT the cause.** The repeat rate came in at **34.6%**,
above the 30% line fixed before the run, so the remaining candidate stands: narration was
partly load-bearing as progress state. The secondary guard also fired - patch production was
required not to fall below 7/8 and it fell to **0/8**.

**The rate was the wrong statistic, and the raw counts say so.** Absolute repeats barely moved,
**142 -> 134**, while total calls rose 293 -> 387. The fall from 48.5% to 34.6% is almost
entirely denominator. A rate is fragile whenever the intervention changes the total; repeats
per task would have been the robust measure. The pre-registration still reached the right
branch, but by luck of where the ratio landed rather than by measuring the thing that matters.
`audit_repeats.py` should report repeats per task alongside the rate.

**Why it broke the agent, confirmed from the artifacts rather than inferred.** `edit_file`
went from 7 applied of 13 to **0 applied of 38**. A rejected `old_string` reads:

```
"def super\_len(\"super\_len\"):\ r\".*\ndef super\_Len\( o \):"
```

Markdown-escaped underscores, injected regex fragments, and `super_len` rendered
`super_Len` - one capital letter off. Three of four sampled edit calls had `old_string`
**empty** with a large `new_string`. Two calls also used invented tool names, `readCommand`
and `runCommand`.

The mechanism is direct: `edit_file` matches `old_string` character for character against
file content the model has just seen in a `read_file` result. A frequency penalty lowers the
probability of exactly those tokens *because* they have just appeared. The penalty is
therefore not a neutral anti-looping knob here - **it actively fights the one thing the edit
tool requires.** Generalises beyond this project: any agent harness whose edits are applied
by exact string match should be expected to break under frequency or presence penalties, and
the failure is silent, surfacing as "old_string not found" rather than as a decoding
complaint.

**Cost:** ~1 quota-h to close a lever and to rule out one of two candidate causes. Eighth
lever closed in this project, and the sixth closed for under half a GPU-hour.

**What stands:** the ACTION_ONLY adapter produces patches on 7/8 and touches gold on 6/8
(better than no adapter's 4/8) while looping on ~48% of its calls, and the loop is not a
decoding artefact. The untested candidate is that emptying `content` on every acting turn
removed the agent's only record of what it had already tried. That predicts a converter
change - truncate narration rather than delete it - and a retrain at ~4.3 quota-h.

## 68. The loop runs through context compaction, which we cannot configure. Free, from traces.

Per-step `metrics.prompt_tokens` in the existing traces shows compaction firing and discarding
history. `fastapi_11355` under the ACTION_ONLY adapter climbs to ~13k tokens and collapses
back to ~5.9k five times in 75 steps.

| | compactions / task | identical repeats / task | calls / task |
| --- | --- | --- | --- |
| ACTION_ONLY (v29) | **3.4** | **17.8** | 33.9 |
| ACTION_ONLY fp=0.5 (v30) | 2.8 | 16.8 | 42.1 |
| no adapter, same 8 (v21) | **0.4** | ~0.25 | 9.4 |
| no adapter, all 129 (v21) | 0.7 | 1.2 | 13.9 |

**Within-task test, which controls for the obvious confound.** Compaction count and repeat
count both rise with call count, so the cross-run correlation proves nothing on its own. The
test that does not share that confound is whether the first call *after* a compaction is more
likely to duplicate an earlier call than any other call in the same task:

| run | first call after compaction | all other calls |
| --- | --- | --- |
| ACTION_ONLY (v29) | **69.2%** (36/52) | 44.0% (106/241) |
| no adapter (v21, 129) | 12.5% (18/144) | 8.6% (141/1647) |
| ACTION_ONLY fp=0.5 (v30) | 12.5% (5/40) | 37.2% (129/347) |

**Suggestive, not established.** v29 and v21 move the same way, v29 strongly (+25 points).
v30 goes the other way, and v30 is the run `frequency_penalty` had already broken - 0 of 38
edits applied - so its behaviour is pathological for an unrelated reason. n is small: 52
post-compaction calls in v29. Reported as support for a mechanism, not as proof of one.

The picture it suggests is a feedback loop: the adapter issues more calls, more calls trigger
compaction, compaction discards the record of what has been tried, and the model re-issues a
call it already made - which costs more calls.

**The obvious fix is not available.** `HARNESS_README` 7.2: compaction is configured by the
harness on the ADK `App` in `scripts/inference.py` (`compaction_interval = 15`,
`token_threshold = 14,336`, `event_retention_size = 5`, `overlap_size = 2`). It is not among
the fields a submission may set - those are the generation constraints in section 5. So
raising the threshold is closed, and the only quantity we control is how many events the agent
generates.

**Which reframes the arm.** The problem is not only that the adapter repeats itself, it is
that it acts *uneconomically*: 33.9 calls/task against 8.4 for no adapter on the same tasks,
and 2 of 8 tasks exhaust the 60-call budget. Note this also retires a standing claim:
FINDINGS 43's "budget never binds" was measured on the base model and is false for this
adapter.

**Also checked and already answered, so not re-run:** the two config deltas FINDINGS 49 listed
as untested - `max_output_tokens` and `thinking_budget` - were tested in FINDINGS 51
(`GEN_BUDGET='wide'`, v28): 4x the thinking budget produced no more thinking. That lever is
closed and `GEN_BUDGET` is correctly back at `'base'`.

## 69. Pre-registered: the partial-narration retrain (NARRATION_CHARS = 240)

User decision, Nov 21: retrain with short narration retained, keep the existing baseline as
the safe Nov 25 entry, and stop the arm if it still loops or stops producing patches.

**The change.** `ACTION_ONLY` no longer empties `content` on an acting turn; it keeps a
concise note via `short_note()`. Phase scaffolding lines are dropped, whitespace collapsed,
and the last `NARRATION_CHARS = 240` characters kept, snapped forward to a sentence boundary
(word boundary if there is no sentence break).

**Taken from the tail, and that is the substantive choice.** The head of these turns is the
`## Phase N` header and a restatement of the issue - exactly the scaffolding that polluted
113 of 400 windows. The sentences immediately before the call are where intent sits ("the
grep showed codes.py line 12 holds 425, now read that region before editing"). Front
truncation would have kept the junk and dropped the signal.

**Why this specific intervention.** FINDINGS 68: the v3 adapter's extra calls trigger the
harness's context compaction 3.4 times per task against 0.4 for no adapter, compaction
discards what has been tried, and the first call after one duplicates 69% of the time against
44% otherwise. Compaction is harness-set and not submission-configurable, so the only
quantity we control is what the turn itself carries. A short in-turn note is the cheapest
thing that could survive a compaction boundary.

**Pre-registered stop rule, fixed before the spend.**

*Free CPU gate first, and no GPU time until it passes.* The specific risk is that source
narration is mostly pure scaffolding, so stripping it leaves nothing and the knob is a no-op
that retrains the v3 adapter at full price. The laptop test on a synthetic row kept a note on
only 1 of 3 acting turns, which is exactly the warning. So `gemma4-maskcheck` section 5b now
asserts, on the real corpus:

- scaffolding absent from every supervised span (unchanged), and
- **at least 25% of acting turns carry a non-empty note**, with the share and mean length
  printed.

Below 25% the corpus is not materially different from the emptied-content one and the retrain
does not happen.

*Then the 8-task probe, same 8 tasks, same paired baselines.* PASS requires **both**:

1. **patch produced >= 7 of 8** - must not regress from the v3 adapter's 7/8, and
2. **identical repeats <= 6.0 per task** - down from v3's 17.8, against 1.2 for no adapter.
   Measured as repeats per task, not as a rate: FINDINGS 67 records a rate falling 48.5% ->
   34.6% purely because the denominator grew while absolute repeats barely moved.

Reported alongside, not deciding: compactions per task (v3: 3.4, no adapter: 0.4), calls per
task (v3: 33.9, no adapter: 8.4), touched-gold, resolved. Resolve rate at n=8 remains
explicitly not a criterion in either direction.

**If either condition fails, lever 2 closes.** Not retried at a larger `N_KEEP`, not retried
at another `NARRATION_CHARS`. Two adapters produced nothing, a third produced patches but
looped, and a fourth that still loops is a mechanism this corpus cannot teach around.

**The baseline is untouched.** `submission/` stays at prompt `cb9506`, the config that scored
0.06, and no part of this arm writes to it. The Nov 25 entry does not depend on this run.


## 70. The OOM cliff is supervised positions x vocabulary, not sequence length. 3.15 quota-h.

train-ao v4 ran the partial-narration corpus to completion and **saved a usable adapter**,
but **skipped 278 of its 544 windows** on CUDA OOM - 51% of the corpus never trained.

Measured, from the v4 log:

| | v3 (ACTION_ONLY) | v4 (notes, NARRATION_CHARS=240) |
| --- | --- | --- |
| windows | 544 | 544 |
| tokens | 4.21M | 4.95M (+18%) |
| mean tokens/window | 7.7k | 9.1k |
| supervised share | 22.7% | 24.9% |
| windows skipped for OOM | 0 | **278** |
| optimizer steps reached | 68 | 29 of a 40 cap |
| loss | 1.68 -> 0.39 | 5.09 -> 0.84 (step 25) |

**Every skipped window was >= 6,679 tokens and every window below that trained.** That is
not randomness, and it is not a long-tail outlier: it is a threshold.

**The mechanism, by arithmetic.** The loss gathers logits only at supervised positions -
already the fix for passing `labels=`, which materialises them for every token. But the
gathered tensor is `len(sel) x 262,144`, and `.float()` makes it fp32:

- v3, 7.7k tokens at 22.7%: ~1,750 positions = **1.8 GB**, fits in the headroom.
- v4, 9.1k tokens at 24.9%: ~2,500 positions = **2.6 GB**, and backward needs it again.

2 x 2.6 GB is **5.2 GB**, against the **5.74 GiB** v2 died asking for with 4.07 GiB free.
The numbers line up, which makes this an explanation rather than a story.

**FINDINGS 61 was wrong in the way that mattered.** It called v2's death "a single
near-`MAX_SEQ` window" and noted the window was 10,600 tokens against a 14,336 cap, then
left the cause unidentified. The length was never the quantity; *supervised positions x
vocabulary* is. The span-coverage fix (FINDINGS 69) did not create this cliff - it pushed
the corpus over one that had been there the whole time, which is precisely why v3 trained
clean and v4 did not. A 10x coverage increase is a 10x increase in the thing that OOMs.

**The guard worked and was still not enough.** `CKPT_EVERY` and the reactive OOM skip meant
v4 ended with a saved, format-valid adapter instead of v2's total loss - that part of
FINDINGS 61 held. But a guard that *drops* the offending work converts a crash into a
silent sampling bias: v4's adapter is trained only on the short half of the corpus, and
nothing in the log would have flagged that if the skip count had not been printed. A
reactive guard protects the run; it does not protect the measurement.

**The fix: bound the logits tensor instead of dropping the window.** Chunk the head pass at
`LOGIT_CHUNK = 384` positions - run the trunk once, detach its supervised hidden states for
the head pass so each chunk's backward frees its own logits, then push the accumulated
gradient through the trunk in one backward. Peak is **0.40 GB whatever the window length**,
and the arithmetic is unchanged (per-chunk cross-entropy with `reduction='sum'`, one divide
by the total count at the end).

**Verification, where it can actually be done.** There is no torch on this laptop, so the
gradient cannot be checked here - the lesson of `test_spans.py` is that code which only ever
executes on Kaggle gets its bugs found by the GPU bill. So the check runs *inside the
notebook*, before the loop, on the shortest real window: both paths, same model, same device
map, asserting identical supervised counts, loss within 1e-3, and gradient relative L2 below
5e-2. A chunked backward computing the wrong gradient would otherwise produce a plausible
loss curve and a worthless adapter. This is a stronger test than a CPU mock and costs
seconds of GPU.

**Also reset before the probe: `FREQ_PENALTY` 0.5 -> 0.0.** It was left at 0.5 after the
lever closed in FINDINGS 67. Running the v5 probe with it would have reproduced the
0-applied-of-38 `edit_file` collapse, returned 0/8 patches, and read as the adapter failing
the pre-registered rule. A closed lever's setting left live in the builder is a seam of the
FINDINGS 25 family: the config measured would not have been the config the verdict named.

**Cost and state.** v4: 3.15 quota-h for a biased adapter and a diagnosed cliff. v5 pushed
with the chunked loss, `STOP_AFTER = 40`, `N_KEEP = 544`; estimated **~2.2 h wall, ~4.4
quota-h** (estimate: 320 windows x 9.1k tokens at the measured 370 tok/s). The FINDINGS 69
stop rule is unchanged and still decides: patch produced >= 7 of 8 **and** identical repeats
<= 6.0 per task, or lever 2 closes.

## 71. Five of six training pushes died in the check, not the training. 1.6 quota-h.

Section 70 ends predicting that v5 would train. It did not. Nor did v6, v7, v8 or v9. All
five failed inside the equivalence check that section 70 added, and v10 - identical training
code - then ran to completion. The failures were in the *instrument*, not in the thing being
measured, and the pattern across them is the finding.

| run | what fired | measured | quota |
| --- | --- | --- | --- |
| v5 | equivalence check | gradient 2.84e-01 | ~0.5 h |
| v6 | equivalence check, **different implementation** | 2.79e-01 | ~0.3 h |
| v7 | the new control | floor 1.36e-02 vs my 1e-6 bar | ~0.2 h |
| v8 | the one-shot **reference** OOMed | control 1.38e-02, anchor 1.47e-02 PASS | ~0.3 h |
| v9 | the boundary test OOMed | control 1.54e-02, anchor 1.46e-02 PASS | ~0.3 h |
| v10 | nothing - trained | control 1.53e-02, anchor 1.53e-02 PASS | 4.35 h |

**A comparison between two runs means nothing until the comparison of one run with itself is
shown to be zero.** v5's detach/re-backward path reported 2.84e-01 and I concluded it was
broken, rewrote it as one checkpointed graph, and v6 reported 2.79e-01. Two unrelated
implementations cannot be wrong by the same amount against a correct reference, so the
reference was at fault. `LORA_DROPOUT = 0.05` with `model.train()` and zero-initialised
`lora_B` fits exactly: the LoRA branch contributes nothing to the forward while `lora_B = 0`,
so the **loss is identical under any dropout mask** - both runs matched to six decimals,
which I read as the forward being fine - while the gradient w.r.t. `A` and `B` depends on
which inputs were dropped. For p = 0.05 two independent masks differ by about
`sqrt(2p/(1-p))` = 0.32, against 0.279 and 0.284 measured. **This retracts the v5 diagnosis:
that path was most likely never broken.** The one-graph version stays because it is simpler,
not because it fixed anything.

**Three thresholds in a row were chosen rather than measured, and each cost a kernel.**
- `1e-6` for the control. With dropout off the one-shot path still differs from itself by
  1.36e-02 (v7), reproduced at 1.38e-02, 1.54e-02 and 1.53e-02. The loss is bit-identical
  (1.445655 twice), so this is nondeterministic reduction order in the backward over a w4a16
  base in bf16 across four devices. Real and irreducible. `GRAD_TOL` is now 5e-2, justified
  by two bracketing measurements: the floor at 1.4e-02 and dropout-on at 2.8e-01.
- `ONE_SHOT_CAP = 1200`. v8 picked the largest window under the cap and handed it to the
  one-shot path - **the path whose memory cliff the change exists to remove**. It OOMed 442
  MiB short. Asking the code you are replacing to be the yardstick for the case it cannot
  handle is not a test, it is a contradiction.
- an absolute `1e-6` loss tolerance in `test_chunk.py`, against a measured fp32
  summation-order spread of 7.6e-07 relative. Four reported failures were float arithmetic.

**Every OOM today landed on GPU 1, and that is structural.** `device_map='auto'` puts most
decoded layers on that card and leaves under a gigabyte of headroom: v9 died asking for
**196 MiB with 21.97 of 22.03 GiB already in use**. The card is full *before* the allocation.
So v4's 278 skipped windows, v8's reference and v9's boundary test are one fact, not three.

**Section 70's closing claim was wrong.** It argued an in-notebook check "is a stronger test
than a CPU mock and costs seconds of GPU". It cost five kernels and ~1.6 quota-h, and the
property it was chasing - whether *where* the chunk boundaries fall changes the loss or the
gradient - is about slicing and summation. It has nothing to do with Gemma, quantization or
the device map. Installing CPU torch on the laptop (first time this project has had it) and
writing `kaggle/test_chunk.py` answered it exactly, in seconds, for free:

```
anchor    1 / 7 / 191 / 192 / 193 / 581 supervised   gradient 0.0e+00 -> 5.1e-08
boundary  chunk 1 / 7 / 64 / 192 / 1920              agree to 5.1e-07
scale     0.25 vs 1.0 x 0.25                         exact
control   wrong denominator (4.74e-03 shift)         CAUGHT
```

The suite extracts the real function text from `build_train_nb.py` by regex rather than
retyping it, so it tests what the kernel ships - the FINDINGS 25 seam discipline. The last
line is the one that makes the other three mean anything: a suite that cannot fail is not
evidence.

**What belongs on which machine, going forward.** The anchor - one chunk against one-shot on
the real model, 1.53e-02 against a 1.53e-02 floor - needs the real weights and stays in the
notebook. Everything about arithmetic, slicing, summation and span-finding goes on CPU. The
repeated error in this stretch was not the chunking; it was reaching for a 4xL4 to answer
questions that did not need one, and trusting each new test before showing it could
discriminate.

**v10, measured.** 40 of 40 steps, 2.91M tokens, 130.5 min at 372 tok/s, **0 windows skipped
for OOM** against v4's 278. Loss first-40 3.2700 -> last-40 0.8118. Adapter 516 tensors,
69.8 MB, `lora_B max abs 0.001862`, sha256 `e474397e9b1fe37f` - now pinned in `build_nb.py`
so the probe aborts rather than silently measuring v4's crippled adapter. 4.35 quota-h.

For reference, measured in the same log: all 2,684 windows (24.56M tokens) would be **36.7
quota-h**, more than a week's entire allowance. `N_KEEP = 544` is not a convenience.

The FINDINGS 69 stop rule is unchanged and still decides: patch produced >= 7 of 8 **and**
identical repeats <= 6.0 per task, or lever 2 closes.

## 72. Partial narration made the looping WORSE. Lever 2 closes. ~1.1 quota-h.

The probe pre-registered in FINDINGS 69 ran against v10's adapter, sha `e474397e9b1fe37f`,
confirmed in the probe log *before* any result was read. Both conditions fail, and not
narrowly.

| pre-registered condition | required | **v10 measured** | v3 adapter | no adapter |
| --- | --- | --- | --- | --- |
| patch produced | >= 7 of 8 | **0 of 8** | 0 of 8 | 8 of 8 |
| identical repeats / task | <= 6.0 | **28.5** | 17.8 | 1.2 |

**VERDICT: FAIL on both. Per the pre-registration, lever 2 closes** - not retried at a
larger `N_KEEP`, not at another `NARRATION_CHARS`.

**Preserving short progress notes did not reduce the looping; it raised it,** from 17.8
repeats per task to 28.5, against 1.2 for the base model. The hypothesis in FINDINGS 69 was
that stripping reasoning text entirely had destroyed the model's only record of what it had
already tried, so a loop was the predictable result and a short note would restore it. The
mechanism was plausible and the prediction was wrong in the direction that matters: more
narration, more repetition.

**The decisive number is one the stop rule did not even ask for: `edit_file` was called 0
times in 8 tasks.** Seven of the eight also made **0** `read_file` calls. This is not an
adapter that finds the wrong place, or patches the right place wrongly - the bands that
dominate every other run we have. It never reached the point of looking inside a file.

| task | calls | distinct | edit_file | read_file | the repeated call |
| --- | --- | --- | --- | --- | --- |
| rich_2725 | 74 | 17 | 0 | 0 | 58x `ls -la .../tests/rich/table/__init__.py` |
| requests_6592 | 75 | 12 | 0 | 0 | 42x `ls -la .../src/requests/models.py` |
| httpx_3672 | 29 | 2 | 0 | 0 | 28x `ls -la /workspace/src/httpx` |
| rich_3006 | 23 | 3 | 0 | 0 | 21x `ls -la rich/repr.py` |
| fastapi_11355 | 22 | 3 | 0 | 0 | 20x `grep -r "stringified annotations"` |
| rich_2943 | 24 | 8 | 0 | 0 | 17x `grep -r "clear hashed cache"` |
| requests_6589 | 20 | 6 | 0 | 2 | 15x `ls -la /workspace/src/requests` |
| fastapi_11194 | 22 | 10 | 0 | 10 | 5x `grep -r "ParameterOrder"` |

`requests_6592` ran `ls -la` on `status_codes.py` - **the gold file** - 23 times and never
opened it. Six of the eight tasks ended on the 6-minute wall clock; two hit the 60 tool-call
cap.

**What the narration looks like, which is the mechanism.** Consecutive agent steps 4, 5 and 6
of `requests_6592`:

```
4: "Let me start by exploring the repository structure to understand the project
    layout and identify relevant files for the task."
5: "Okay, let me explore the `src/requests` directory to understand the internal
    structure and locate relevant modules."
6: "Okay, let me examine the `src/requests` directory structure to understand the
    internal modules and identify relevant files."
```

Three restatements of the same intention, each followed by the same `ls`. The 240-character
notes did not become *state the model reads*; they became **the thing the model produces
instead of progress**. Training on truncated narration taught the shape "announce an
intention, issue a cheap probe" and left the transition out of that shape untrained - because
in the training windows the transition was carried by the reasoning text that
`NARRATION_CHARS = 240` cut off. The notes are a stylistic residue of the behaviour, not a
memory of it.

**So the FINDINGS 69 diagnosis was right about the symptom and wrong about the cause.** The
v3 adapter's loop was not caused by missing state. Both adapters loop, and both were trained
on windows whose decision-making content had been removed - entirely in v3, partially in v10.
What survived truncation in both cases was the *surface form* of agent turns. That is what
LoRA learned, and surface form without the reasoning that drives it is a loop generator.

**Three arms of lever 2 have now produced 0 of 8 patches** - v3 ACTION_ONLY, density_v11,
random_v12 - and v10 partial-narration joins them, while the base model with no adapter
produces 8 of 8 on the same tasks. Four distinct window-selection and narration policies, one
outcome. The pre-registration exists precisely so this is a stopping point rather than a
fifth attempt, and the honest reading is that the defect is in the *corpus*, not in how it is
sliced: `nvidia/SWE-Hero-openhands-trajectories` is Qwen3-Coder output converted to this
harness's tool names, and what we can fit in a week's quota is 544 windows of it.

**Cost.** v10 training 4.35 quota-h, probe ~33 min wall (quota ~1.1 h, estimate - the
multiplier for this kernel's shape was not separately verified). Lever 2 total across all
arms is recorded in FINDINGS 62 and 69.

**Dec 2 pick is unchanged and was never at risk:** the baseline at prompt `cb9506`,
`submission/` untouched since `03bfe87`, matching both scored uploads. `USE_ADAPTER` must go
back to `False` before any further eval build.

## 73. Pre-registered: the fixed-pipeline arm, paired at n=129 (written before any data)

Lever 2 is closed (FINDINGS 72) and eight levers are now closed in total. Before spending the
last of this week's quota, this records what the final arm is, what would count as a win, and
- the part that matters most here - **what this design is incapable of detecting.**

**Why this lever and not another.** The central negative result of this project is FINDINGS
55: *a behavioural rule written into E4B's system prompt does not reliably become behaviour.*
Three independent gates failed the same way - reproduce-before-edit 125/129 and 121/129,
the mechanical repro gate 0 of 8, re-read-before-retry obeyed under a third of the time. Every
closed prompt lever shares that single cause. The fixed pipeline is the only remaining
intervention that **does not ask the model to comply**: a `SequentialAgent` makes the harness
run find, then fix, then check as separate agents, with `include_contents: none` on the fixer
so it cannot drift back into exploring. The stage transition is enforced by the runtime, not
requested in prose.

**Why its one prior measurement does not settle it.** v8 and v9 ran this pipeline and scored
3/32 and 4/32 against 3/32 for the free agent. That looked like "no effect" and was read that
way at the time. It is confounded three ways: it ran *before* the localiser index bug was
fixed (FINDINGS 28), so the finder stage was feeding the fixer bad input; it ran at n=32,
where FINDINGS 42 puts the detectable difference at about 11 pp; and it ran under a prompt two
generations older than `cb9506`.

**The design.** Two arms, same 129 tasks, same prompt `cb9506`, same budgets, paired:

| arm | `CONDITION` | status |
| --- | --- | --- |
| control | `full` | **running now** - and note this is the first time the *shipped* config has ever been measured at n=129 |
| treatment | `pipeline` | after the Nov 29 quota reset |

**Manipulation check, which decides whether the comparison is readable at all.** Before any
resolve number is looked at, the traces must show three distinct agents actually executing -
finder, fixer and checker step counts all non-zero, as v8's traces did (303/149/211). If the
pipeline silently collapsed to one agent, there is no treatment and the arm reports nothing.
This is the FINDINGS 62 discipline: the criterion gets validated before the data.

**What this design can and cannot see. Computed, not asserted.** Paired McNemar, exact,
two-sided, at p < 0.05:

| discordant pairs | most balanced split that still signifies | implied net gain |
| --- | --- | --- |
| 5 | **none - no split can reach p<0.05** | - |
| 8 | 8-0 | 8 tasks |
| 12 | 10-2 | 8 tasks |
| 20 | 15-5 | 10 tasks |
| 30 | 21-9 | 12 tasks |

So **whatever the discordance, the pipeline must net about 8 to 12 extra tasks to signify.**
Against a control of 10-13 of 129, that means it has to roughly *double* the resolve rate to
be detectable. **This arm can only find a large effect.** A real improvement of two or three
tasks exists, matters for the leaderboard, and will be invisible here. That is stated now so
that a null result is not later reported as "the pipeline does not help" - the honest null is
"the pipeline does not double the resolve rate", which is a much weaker claim.

**Decision rule for the Dec 2 picks, fixed now.**
1. If the manipulation check fails, the arm is void and the baseline is both picks.
2. If McNemar reaches p < 0.05 in the pipeline's favour, the pipeline becomes one pick and the
   baseline the other - never both picks on one unreplicated arm.
3. **Otherwise the baseline is the pick, including if the pipeline is nominally ahead.** It is
   already scored twice, and FINDINGS 64 measured the leaderboard noise floor at 0.01 on
   byte-identical configs. Choosing the nominal winner of a non-significant comparison is
   choosing on noise, which is what FINDINGS 42 had to retract once already.

**Budget, not a lever - closed while ranking.** Raising the per-task allowance was the one
other compliance-free idea, so it was checked first and it is dead: the median task uses **99
s of 360 available and 11 of 60 tool calls**, only 4-6 tasks of 129 reach the 6-minute wall,
and **none of those resolved**. Zero tasks hit the call cap in either run. Same conclusion the
timeout audit reached in FINDINGS 49, now for wall clock and calls too.

**And what has no mechanism at all, so is not being run.** Best-of-N sampling, or raising
temperature to diversify fixes, is the obvious response to a 60% right-place-wrong-patch band.
It cannot work here because **there is no selector**: the grading tests are hidden, and the
repo's own tests do not cover the fix - that is precisely why each gold patch ships with a
`test_patch`. N samples with no signal to rank them by is one sample with extra steps.

**The wall this arm is aimed at, for the record:** right place, wrong patch is 78 of 129 (v25)
and 73 of 129 (v26). Of the 90 tasks where we touch the gold file, we convert **13%**.
Localisation is not the bottleneck and has not been since FINDINGS 29.

## 74. The shipped config, finally measured at n=129: 13/129. And 8 tasks flip between two configs that tie. 3.9 quota-h.

The control arm of FINDINGS 73 ran: `cb9506`, `CONDITION = full`, no adapter, n=129, 118.2
min wall, **3.94 quota-h**, **0 harness errors**. Archived as `runs/v31`.

| | v21 | v25 | v26 | **v31 = shipped `cb9506`** |
| --- | --- | --- | --- | --- |
| resolved | 10 | 13 | 10 | **13 (10.1%)** |
| touched gold file | 71 | 90 | 82 | **84** |
| conversion on the right file | 14% | 13% | 11% | **15%** |
| right place, wrong patch | - | 78 | 73 | **71** |
| wrong place | - | 30 | 37 | **34** |
| no patch | - | 8 | 9 | **11** |

**The thing we have been submitting is, as far as we can now measure, our best config.** That
had never been checked: `cb9506` had two leaderboard points and a single 2/8 probe behind it,
and FINDINGS 43 had flagged the submission as stale. It ties v25, the best prior run, and does
it with slightly better conversion on fewer gold-file hits. The Dec 2 pick no longer rests on
an assumption.

**The result that matters more than the headline.** `cb9506` and v25 both score exactly 13,
and they do not agree about which 13:

| | tasks |
| --- | --- |
| solved by both | 9 |
| solved by `cb9506` only | 4 (`rich_3278`, `rich_3518`, + 2 shared with v26) |
| solved by v25 only | 4 (`fastapi_13537`, `fastapi_14492`, `rich_2943`, `rich_4077`) |
| **discordant** | **8** |
| solved under all three of v25, v26, `cb9506` | **6** |

Paired McNemar: 4-4, **p = 1.000**. Two configs with identical scores disagree on 8 of 129
tasks, and only 6 tasks survive all three configurations. This is the same instability
FINDINGS 42 measured and had to retract a result over, now quantified on the paired n=129
design directly rather than inferred from 32-task runs.

**This tightens FINDINGS 73's power analysis into something close to a verdict, before the
treatment arm runs.** The pre-registration computed that ~8 discordant pairs require an 8-0
split to reach p < 0.05. We have now *measured* the natural discordance between two
equal-scoring configs: **it is 8.** So the pipeline arm must win essentially every discordant
task to signify. Combining the two:

- the test needs a net gain of about 8 to 12 tasks,
- the baseline rate is 13 of 129,
- and 8 tasks flip from configuration noise alone.

**A doubling is the only outcome this design can distinguish from the coin flips.** The arm
still runs - it is the last compliance-free lever, the quota is allocated, and a null is worth
recording - but the honest expectation set now, before data, is that it returns "no detectable
difference" and that this will mean very little about whether the pipeline helps by two or
three tasks. Pre-registering the disappointment is cheaper than discovering it.

**Budget, measured again and still not binding:** median task 92 s, total task time 3.92 h
across 129 tasks. The competition allows 12 h for ~120 tasks. We use a third of it.

**Quota:** ~28.4 of 30 for the week ending Nov 29. The treatment arm waits for the reset,
which leaves Nov 29 - Dec 2 and a fresh 30 h for it.

## 75. The pipeline harness engages, and the arm I pre-registered would have been invalid. 0.53 quota-h.

Spent the last of the week's quota - hours that expire unused at the Nov 29 reset, so their
opportunity cost is zero - on the FINDINGS 73 manipulation check at n=8, before committing 4 h
of the new week to the arm itself. It found two things, and the second is the one that mattered.

**The arm as pre-registered could not have been run.** FINDINGS 73 says "same prompt cb9506".
That is not a thing the pipeline can do: it loads `prompts/find.md`, `fix.md` and `check.md`,
never `system.md`. And `find.md` and `fix.md` had not been touched since Oct 25 - before
4f7b273 closed the empty-query hole and before 7e013b8/12bbc46 established that edit failure is
U-shaped. The arm would have compared a three-stage harness carrying Oct-25 prompts against a
single agent carrying Nov-16 prompts, and a difference either way would have been
uninterpretable. That is confound (1) of the three that already void v8/v9, reintroduced by a
pre-registration that I wrote carefully and still got wrong, because I specified the prompt by
the name of a file the arm does not read.

Both rules are now grafted into the stage that owns them: the placeholder/empty-query guard into
find.md step 1, the `old_string` rules (copy character for character, make a non-unique snippet
LONGER never shorter, never resend a rejected snippet) into fix.md step 2. The stage structure
is untouched. Pipeline prompts hash to 94be3f.

**A naming seam went with it.** `PROMPT_HASH` hashed `submission/prompts/system.md`
unconditionally, so this run would have been filed `e4b_pipeline_n8_r1_pcb9506` - named for a
prompt it never opened. FINDINGS 42 is the same defect: an identifier that cannot be checked.
Worse here, because it does not fail, it just lies. The hash now covers whichever prompts the
CONDITION loads, which forced CONDITION into the builder so the two cannot drift. Verified
after the run: prompts as they ran on Kaggle hash 94be3f, prompts in the tree hash 94be3f, run
name says p94be3f.

**Manipulation check: PASS.** `extra.author` on each step carries the stage. All three ran on
all eight tasks - not once as an aggregate, but on every task individually, which is the form
that cannot be satisfied by one stage running 8 times and the others never.

| task | find steps | fix | check | find calls | fix | check |
|---|---|---|---|---|---|---|
| fastapi_11194 | 48 | 4 | 4 | 46 | 2 | 2 |
| fastapi_11355 | 6 | 4 | 7 | 4 | 2 | 5 |
| httpx_3672 | 8 | 3 | 15 | 6 | 1 | 11 |
| requests_6589 | 5 | 5 | 5 | 3 | 3 | 3 |
| requests_6592 | 5 | 4 | 8 | 3 | 2 | 6 |
| rich_2725 | 11 | 4 | 4 | 9 | 2 | 2 |
| rich_2943 | 5 | 7 | 8 | 3 | 5 | 6 |
| rich_3006 | 7 | 10 | 6 | 3 | 8 | 2 |
| **TOTAL** | **95** | **41** | **57** | **77** | **25** | **37** |

**The stage separation is structural, not requested - which is the whole point of the lever.**
What each stage actually called:

- finder: `read_file` 33, `run_command` 30, `run_skill_script` 13, `list_skills` 1. **`edit_file` zero.**
- fixer: `read_file` 13, `edit_file` 12.
- checker: `run_command` 20, **`submit_patch` 8**, `read_file` 5, `edit_file` 4.

Set that against the compliance wall (FINDINGS 55), where a rule in the system prompt did not
become behaviour: reproduce-before-edit obeyed 125/129 then 121/129, the mechanical repro gate
0 of 8, re-read-before-retry under a third of the time. Here the read-only finder is read-only
because it has no edit tool, and `submit_patch` fires on 8 of 8 because the stage exists to fire
it. Nothing was asked of the model in prose. This is the first intervention in the project that
got compliance by construction, and it is why the lever was worth keeping alive after 69-72 shut
the prompt-side ones.

**Harness health: clean.** `error` empty on all 8. The log carries 126 lines of
`ERROR:asyncio:Task was destroyed but it is pending!` - pre-existing and not the pipeline's: the
n=129 control log has 936 of them, and that run is recorded at 0 harness errors.

**Cost and projection.** 945 s notebook wall = **0.53 quota-h measured**, against the ~1.1 h
I estimated. Per-task mean 115 s vs the control's 109 s, a ratio of 1.05x, so the full arm
is **an estimated 4.14 quota-h** extrapolated from 8 tasks - the three-stage split does not cost
materially more wall time than the single agent, because the stages divide the work rather than
repeat it.

**One thing to watch, not yet a finding.** On fastapi_11194 the finder took 48 of that task's 56
steps and 46 of its 50 tool calls, leaving the fixer 2 and the checker 2. The median finder
takes 7. If that concentration is common at n=129, the pipeline's failure mode will be a finder
that eats the task, and the fix would be a step cap on the finder rather than anything about the
fixer. Eight tasks cannot tell me how common it is.

**What I did not read.** Per 73 the check reads stage execution and harness errors only. The
resolve count for 8 tasks was visible in passing in the log tail and is recorded nowhere in this
section, is not compared to anything, and carries no information: at a 10.1% base rate the
expected count over 8 tasks is 0.8, and the 95% interval runs from 0 to 3. Any number in that
range is consistent with no effect and with a doubling alike. The arm is n=129 or it is nothing.

**Status.** 73's decision rule stands unchanged and the manipulation-check clause in it is now
satisfied in advance. The arm runs after the Nov 29 reset at an estimated 4.14 quota-h, against
prompts whose two known defects are fixed and whose hash is checkable. `submission/` is
untouched and still hashes cb9506.

## 76. The leaderboard noise floor is 0.03, not 0.01. The board cannot see our work. 0 quota-h.

The third byte-identical submission scored. All three carry the same `submission.zip`, the same
prompt cb9506, the same everything - the only variable is the leaderboard.

| ref | date | config | public score |
|---|---|---|---|
| 58465480 | Nov 17 | prompt cb9506 | 0.06 |
| 58653612 | Nov 21 | byte-identical | 0.05 |
| 58883664 | Nov 25 | byte-identical | **0.03** |

Mean 0.047, **range 0.03, which is 64% of the mean.** On the project's own estimate of a ~60
task public split (1 task ~ 1.7 points) that is about **1.8 tasks of movement on an agent that
did not change at all**. The score halved between the first sample and the third.

**The 0.01 floor we have been quoting since Nov 21 was wrong, and wrong in a predictable way:
it was a range estimated from two points.** Two samples cannot bound a spread; they can only
report the gap they happen to show. I recorded 0.01 as "the measured noise floor" and used it in
the ranking of levers. Any statement in sections 43 through 74 that leans on a 0.01 leaderboard
floor should be read against 0.03.

**The pre-registration fired, and it was written before the number existed.** From section
(Nov 21), verbatim: "the hidden public split is ~60 tasks, so one task is ~1.7 points. If the
replicate returns 0.06 the variance is under a task; if it returns 0.03 or 0.10, then
single-task improvements are invisible on this board and selection must be made on dev." It
returned 0.03. The consequent is now in force, not as a judgement call but as a rule written
down in advance.

**What this costs us and what it does not.**

It does not change a single dev measurement. 13/129 for cb9506 at n=129 stands; so does the 8
discordant pairs against v25; so does the pipeline manipulation check.

What it removes is the leaderboard as an instrument. We have no public-score basis on which to
prefer any config over any other, and we never did - the 0.06 that opened this project and the
0.03 that closed this week are one agent sampled twice. **Every lever in this project has been
ranked by payoff per hour against a target of a few tasks out of 129. The board cannot resolve a
few tasks.** It could not have told us whether the pipeline helped even if we had submitted both
arms and both had scored.

**Consequence for Dec 2.** Section 73's decision rule already selects on the dev set and never
on the board, so it needs no amendment - which is the one piece of luck here. But its standing
is upgraded: the dev set is not the *preferred* evidence for the final picks, it is the *only*
evidence. Two picks are allowed and the two configs that tie at 13/129 disagree on 8 tasks, so
if the pipeline arm returns a null the honest position is that we are choosing between
indistinguishable options and should pick the one with the most measurement behind it, which is
cb9506.

**It also reframes the 0.06 rank.** Section's note that ref 58465480 was "about rank 5081 of
5998" is a rank assigned to a sample from a distribution with a 0.03 spread. Our true standing
is a band, not a position, and the median of 0.15 is roughly three times our mean - far enough
away that leaderboard noise is not what separates us from it.

**Cost: none.** The submission slots are free of GPU quota; this section is the return on three
slots spent deliberately on replicates rather than on hope.

## 77. The wall is patch CONTENT, not process. And a green local test does not predict correctness. 0 quota-h.

Characterised all 129 archived control traces (runs/v31, prompt cb9506, 13/129). No GPU: the
traces were already on disk. Two results, both of which change the lever ranking.

**Result 1: every one of the 71 wall tasks successfully edited the right file.**

| band | n | edit_file ok | edit_file failed | pytest runs | zero successful edits |
|---|---|---|---|---|---|
| resolved | 13 | 2.0 | 0.4 | 1.8 | 0 of 13 (0%) |
| right_place_wrong_patch | 71 | 1.8 | 1.4 | 1.3 | **0 of 71 (0%)** |
| wrong_place | 34 | 1.2 | 1.2 | 1.2 | 1 of 34 (3%) |
| no_patch | 11 | 1.6 | 2.9 | 1.5 | 5 of 11 (45%) |

(means per task.) The resolved band and the wall band are **process-indistinguishable**: 2.0 vs
1.8 successful edits, 1.8 vs 1.3 pytest runs, both reaching the gold file by construction of the
band. Nothing in how the agent operated the tools separates a task it got right from a task it
got wrong.

**So the wall is not tool operation, not localisation, and not effort. It is the content of the
edit.** The agent arrives at the correct file, performs a syntactically successful edit, and
writes the wrong fix - 71 times out of 129.

This retires a whole family of candidate levers at once. Anything that improves *process* -
more reading before editing, cleaner edit mechanics, stage separation, larger budgets, more
tool calls, better localisation - is operating on the dimension where the two bands already
agree. The only levers that can touch 71 tasks are ones that change what the model writes.

**It also lowers the expected effect of the pipeline arm before it runs.** A SequentialAgent
enforces find -> fix -> check: it is a process intervention. FINDINGS 75 showed it achieves real
structural compliance, which is why it is still worth measuring, but this section says the
mechanism it improves is not the one that is failing. Recorded here, before the arm, so the
null is not reinterpreted afterwards as a surprise.

**Result 2: a green local test does not predict a correct patch. Measured, not argued.**

|  | resolved | not resolved | n | resolve rate |
|---|---|---|---|---|
| ever saw a passing pytest | 7 | 48 | 55 | **12.7%** |
| never saw a passing pytest | 6 | 68 | 74 | **8.1%** |

**Fisher exact two-sided p = 0.396.** And 28 of the 71 wall tasks (39%) finished with a locally
passing test and were still graded wrong.

The project already held that best-of-N has no mechanism here, on the argument that grading
tests are hidden and each gold patch ships its own `test_patch`. That was an argument from the
data's structure. This is the direct measurement: using a green test to select a candidate would
pick a correct patch 12.7% of the time against a 10.1% base rate, a gain of 2.6 points per
selected task, on a difference that does not reach significance at n=129. **There is no selector
signal available inside the sandbox**, so best-of-N, self-consistency voting, and any
verify-then-retry scheme are all capped by the same missing quantity.

**What this leaves.** Content levers that do not route through the system prompt (the compliance
wall, FINDINGS 55) and do not route through fine-tuning on our corpus (FINDINGS 72, four
policies, four times 0 of 8). That is a genuinely narrow set, and it is honest to say the project
may have reached the end of what E4B will do on this task distribution at temperature 0.2.

**The measurement that is now most valuable is not a lever at all.** The dev eval runs at
`temperature: 0.2`, so it is stochastic, and **this project has never run the same config twice
at n=129.** Every comparison it has made - 13 vs 10, the 8 discordant pairs between cb9506 and
v25, the choice of cb9506 as the shipped config - rests on an unmeasured assumption that a dev
number reproduces. FINDINGS 76 is what that mistake costs: a noise floor quoted as 0.01 from two
points, which was 0.03 on the third. The identical mistake is live on the dev set right now. By
this project's own standing rule - a comparison between two runs is worthless until the
comparison of one run with itself is shown to be near zero - the replicate is the control for
every dev conclusion in this document, and it has never been run.

## 78. Re-read the public 31B notebooks with FINDINGS 77's lens. One real gap, two claims killed. 0 quota-h.

FINDINGS 49 read these three notebooks for *config* deltas and closed them. Re-read today
because 77 changed what to look for: the wall is patch content, so the question is no longer
"what settings differ" but "what do they tell the model about what to write".

**External corroboration of FINDINGS 76, from someone else's measurements.** `verracodeguacas`
states in their own notebook: "Scores on the **58-task** public leaderboard move by about **+/-2
tasks** between identical submissions, so one score is not a comparison." Our three identical
submissions spread 0.03, which on a 58-task split is 1.7 tasks. **Two independent measurements
of the same quantity agree**, and the split is 58 tasks, not the ~60 this project had been
estimating. FINDINGS 76 is no longer resting on our three points alone.

**Claim checked and not supported: the grading timeout.** The same notebook argues that
`eval_config.yaml`'s `timeout_seconds` is also the timeout for the *scoring* pytest run, that
scoring runs whole test files, and that the `requests` files need ~100 s - so our 90 s would
grade correct patches as failures. If true that would be large. It is not supported:
`reference/HARNESS_README.md` section 2.2 assigns `timeout_seconds` to "per-task operational
budgets during **Stage 1 inference**", and verification is Phase 2 in a separate container
(Container B). Our own eval passes `verification_timeout_seconds=300` as an independent
argument (`kaggle/build_nb.py:428`). And `kaggle/audit_timeouts.py` already measured the agent
side: 4, 0 and 2 timed-out runs across v21/v25/v26, at most 3 tasks. Not a lever, and the
reasoning behind the claim does not hold against the official README. Recorded because an
untrusted notebook's plausible mechanism is exactly the kind of thing that rides along into a
config arm unexamined.

**The one real gap: our prompt never tells the model what the specification is.**

Ours is procedural almost end to end - find the file, find the code, check the tests, reproduce,
edit, verify, submit - with its content guidance confined to edit *mechanics* (copy `old_string`
character for character). It says only "Hidden tests check your fix."

The 0.18 notebook opens with the opposite framing: "The hidden tests were written from the issue
text, so the exact names, messages, types and behaviours in the issue **are the specification**",
then spends a tool-call-free step extracting that specification - exact file, function and class
names, exact error message and exception type, expected return value, triggering inputs, and
every edge case named (None, empty, negative, unicode, duplicates, defaults) - and instructs:
"Treat every concrete string and name in the issue as a literal that must appear exactly in your
code." It adds "use the exact exception class and exact message text from the issue", "fix the
cause, not the symptom, do not special-case the example from the issue", and for feature tasks
"copy the closest existing sibling's pattern, including registration points such as `__all__`,
option lists, dispatch tables and imports".

**We have none of this.** It is the only difference from the public configs that is aimed at
patch content rather than at process, and 77 says content is the whole wall: 71 of 129 tasks
reach the right file, edit it successfully, and write the wrong fix.

**Why it is not obviously dead on arrival despite FINDINGS 55.** The compliance wall was
measured on *procedural* gates - reproduce before you edit, re-read before you retry, run the
mechanical repro - rules that require the model to perform an extra action, and which it skipped
at rates from 3% to 100%. A framing statement is not an action gate: it does not ask for a step,
it changes the content of a step the model already takes every time. That distinction is
untested here, and it is the difference between "the model would not obey" and "the model was
never told".

**Why it still probably cannot be proven.** The detection floor stands: ~8 natural discordant
pairs at n=129 and a required net gain of 8-12 tasks (FINDINGS 73, 74). A content lever worth 3
or 4 tasks will not signify. The reason to run it anyway is that it is the only lever whose
*ceiling* is large - 71 tasks are one correct edit away - so unlike the pipeline it could in
principle clear the floor rather than merely fail to.

**Not adopted from these notebooks, and why.** 31B model (we target the small-model prize);
28-call and 8-minute caps (our budget does not bind - median 11 calls of 60, 99 s of 360);
`thinking_budget` 4096 (FINDINGS 51: 4x produced no more thinking, manipulation check failed);
dropping the graph tools (they discourage all three as returning nothing; plausible, but with a
non-binding budget the wasted calls cost us nothing measurable).

## 79. Pre-registered: the replicate control and the specification arm (written before either runs)

Two things to run after the Nov 29 reset, in this order. Written now so neither can be
reinterpreted afterwards.

### 79a. The replicate: cb9506 against itself at n=129 (~4 quota-h)

`CONDITION='full'`, `N_TASKS=129`, `REPEAT=2`, `PROMPT_VARIANT=None`, same tasks, same budgets,
same prompt as v31. `REPEAT` is label-only - it appears in `RUN_NAME` and nowhere else - so this
is one run that lands in its own directory, not a double run.

**Why this is the most valuable 4 hours left.** Sampling is `temperature: 0.2`. This project has
never run one config twice at n=129, so every comparison it has made rests on an unmeasured
assumption, and FINDINGS 76 is what that assumption costs when it finally gets tested. The
standing rule in this document is that a comparison between two runs is worthless until one run
compared with itself is near zero, and that control has never been run for the dev set.

**The quantity that matters is not the resolve count, it is the paired discordance.** Call it
`d_same`: tasks resolved in exactly one of the two identical runs. FINDINGS 74 measured
`d_cross = 8` between cb9506 and v25, two configs that both score 13, and concluded that 8 pairs
sit exactly on the detection threshold. Fixed in advance:

- **`d_same` >= 8.** Then the 8 discordant pairs that 74 attributed to a config difference are
  fully explained by run-to-run stochasticity, every config comparison in this document loses
  its basis, and no further prompt arm at n=129 can be interpreted. The Dec 2 pick is cb9506 on
  the grounds that it has the most replication behind it, and 79b is not worth running.
- **`d_same` <= 3.** Config comparisons carry signal, 74's cross-config discordance means
  something, and 79b is interpretable on the terms section 73 set out.
- **4 <= `d_same` <= 7.** Partial. The arm runs, and its result is reported with the explicit
  statement that roughly half its discordance is noise.

**A binomial model is the wrong one here and will not be used.** The 129 tasks are fixed, not
sampled, so sqrt(n p (1-p)) describes a quantity nobody is measuring. The variation under test
is per-task stochasticity of one agent on one fixed task set, which is what paired discordance
measures and what a binomial interval on the total does not.

### 79b. The specification arm (`PROMPT_VARIANT='spec'`, prompt 14b3d1)

The only remaining lever aimed at the measured wall (FINDINGS 77: 71 of 129 tasks reach the
right file, edit it successfully, and write the wrong fix; FINDINGS 78: our prompt is procedural
throughout and never states what the specification is).

**One factor.** Built from cb9506 by script with three counted anchors, +2,141 bytes, nothing
else touched: (1) the opening states that the issue text IS the specification and that every
concrete string in it is a literal that must appear exactly, with the issue winning over
surrounding code on any disagreement; (2) a new step 0 that writes a fixed SPEC block - TARGET,
EXCEPTION, MESSAGE, RETURNS, TRIGGER, EDGES - before any tool call, from the issue text alone;
(3) content rules at the edit step: check `new_string` against the SPEC character for character,
fix the cause and do not special-case the issue's example, and for a new feature copy the nearest
sibling's pattern including its registration points (`__all__`, option lists, dispatch tables,
imports, re-exports).

**It lives in `variants/spec/prompts/system.md`, and `submission/` is not touched.** Earlier
prompt arms edited the shipped prompt in place and relied on a revert afterwards (03bfe87).
`PROMPT_VARIANT` in `build_nb.py` now swaps the source, and the prompt hash follows the file
that is actually shipped - verified in both states before either arm ran: with `None` the
notebook ships and names cb9506, with `'spec'` it ships and names 14b3d1, and `SPEC:` appears in
the shipped text only in the second. That check exists because hashing one prompt while shipping
another is FINDINGS 25 and would make the arm meaningless.

**Manipulation check first, at n=8 (~0.5 quota-h), and it is a real gate.** The intervention is
present only if the model actually writes the SPEC block. Threshold, matching the convention used
for the LoRA probe: **the block must appear in at least 7 of 8 tasks.** 0-2 of 8 means the
compliance wall (FINDINGS 55) extends to framing as well as to action gates, which closes the
lever and is itself worth recording. 3-6 of 8 is a diluted dose: no n=129 arm, reported as
inconclusive.

**Honest expectation, set before the data.** The detection floor is unchanged: a net gain of
8-12 tasks is needed, and a lever worth three or four tasks will not signify. The case for this
one is that it is the only remaining lever whose ceiling is large, because 71 tasks are a single
correct edit away. Unlike the pipeline arm - a process intervention measured against a content
failure - this one addresses the mechanism FINDINGS 77 identifies.

**Order and cost.** Replicate (~4 h) then the pipeline arm (~4.14 h, pre-registered in 73) then
the spec probe (~0.5 h) then the spec arm (~4 h) if the probe passes and 79a has not voided it.
About 12.6 of the fresh 30 h. `submission/` stays at cb9506 throughout and remains the Dec 2
pick unless a rule already written down says otherwise.

### 79c. The analysis code was written before the data, and the gate's instrument needed its own control

Both pre-registered quantities now have committed scripts, written while there is no quota to
spend and therefore no result to tune them against.

**`kaggle/paired.py`** computes the 79a quantity: paired discordance and the two-sided *exact*
McNemar test (binomial on the discordant split at p=0.5, not chi-square - d here is routinely
under 20, where the approximation is poor). `--same` applies the 79a rule and prints the verdict.
Validated against a result already in this document: on v31 against v25 it reproduces FINDINGS
74 exactly - 13 and 13 resolved, 9 both, 4 and 4, **d = 8, p = 1.0000**.

Both halves of that validation are needed, and only one of them existed until Nov 29. A script
that always printed d = 0 would also reproduce zero false positives, which is the exact trap
section 79b's detector fell into. So the degenerate control was run too: v31 against *itself*
gives 13 and 13 resolved, 13 both, **d = 0, p = 1.0000**. The instrument therefore fires on
real discordance and returns zero where zero is the truth. `d_same` from this replicate is a
reading, not an artifact of the comparator.

**`kaggle/audit_spec.py`** decides the 79b gate: how many probe tasks contain the SPEC block.
It reads no outcome column, so the gate cannot be influenced by knowing the result.

**The lesson is in how nearly that gate shipped broken.** Run over 137 real traces from prompts
that never mention SPEC - 129 from v31, 8 from v32 - the detector returned 0 hits, which looks
like validation. It is not. **A detector that always returns 0 has zero false positives.** So a
positive control was built: synthetic traces carrying the block in the shapes a model plausibly
emits. The first version scored **2 of 3**. The bold-markdown shape, `- **TARGET:** ...`, failed,
because the field pattern allowed indentation and bolding but not a list bullet.

At n=8 that one formatting gap would have reported the pre-registered gate as **FAIL on a
successful manipulation**, and 79b's own rule would then have closed the last lever aimed at the
wall - on the strength of a regex, recorded as a finding about the model. The project has made
this class of mistake before and named it: FINDINGS 42's identifier that cannot be checked,
FINDINGS 25's artifact measured not being the artifact run, FINDINGS 51a's pre-registration whose
comparator was wrong. This is the same family one level further out - the *instrument* that
decides a pre-registered gate is itself an artifact, and it needs a control in both directions
before it is allowed to decide anything.

`kaggle/test_audit_spec.py` now holds that control, committed rather than left in a scratch
directory: four block shapes (plain, bold-bulleted, indented, numbered) must count toward the
gate, a two-field block must count as header-only, prose using the same words must not count,
and 129 real baseline traces must still yield zero. The file is deliberately pure ASCII, because
it is read on Windows and on Kaggle and a literal bullet character would be one encoding
mismatch away from changing what the gate counts.

## 80. We are a single-file agent, the wall is mostly scope, and FINDINGS 78's ceiling claim is wrong. 0 quota-h.

Tested the 79b lever's mechanism against the gold patches before spending 4.5 quota-h on it,
using `reference/tasks.jsonl`, which carries `problem_statement` and `patch` for all 129 tasks.
No GPU. `kaggle/audit_literals.py` is committed with this section.

**Result 1: the agent resolves single-file tasks and fails multi-file ones.**

| band | gold files (mean) | gold hunks (mean) | needs >1 file |
|---|---|---|---|
| resolved | 1.15 | 1.85 | **1 of 13 (8%)** |
| right_place_wrong_patch | **2.83** | **7.61** | **27 of 71 (38%)** |
| wrong_place | 1.41 | 2.85 | 7 of 34 (21%) |
| no_patch | 1.27 | 3.09 | 3 of 11 (27%) |

**12 of our 13 resolved tasks have a single-file gold patch.** FINDINGS 77 measured the agent
making 1.8 successful edits per task in both bands; the wall demands 7.61 hunks across 2.83
files. The failure is not that the agent writes the wrong words in the right place. On 38% of
wall tasks it writes a defensible edit in one file when the fix needed several.

91 of the 129 tasks have single-file gold patches. **So the honest denominator for this
architecture is 91, not 129, and our rate on the reachable set is 13 of 91 = 14%.**

**Result 2: the wall by reachable scope.**

| gold-patch scope | wall tasks | |
|---|---|---|
| 1 file | 44 (62%) | genuine wrong-content-in-one-place |
| 2-3 files, <= 6 hunks | **10 (14%)** | plausibly reachable multi-site |
| 2-3 files, > 6 hunks | 5 (7%) | doubtful |
| 4-6 files | 2 (3%) | doubtful |
| 7+ files | **10 (14%)** | not reachable in 6 minutes |

The largest are `rich_3930` at 26 files, `fastapi_14609` at 20 files and 92 hunks,
`fastapi_13786` at 11 files. No prompt produces a 92-hunk patch inside this budget. Those ten
tasks are not lost to a scaffolding defect; they are outside what a 6-minute E4B run can do.

**Result 3: the literal-fidelity mechanism is bounded at about 7 tasks, and most of it already
works.** Of the 71 wall tasks, only **20** have a gold patch that introduces a literal the issue
itself supplies - an exact message, an exception class, a parameter name. Of those 20 the agent
**already wrote every required literal in 13 (65%)**, wrote some in 5 and none in 2. And the two
it missed entirely needed literals my extractor rendered as `function`, `request` and `mode`,
which are generic words rather than identity-bearing strings. Among the 13 resolved tasks, **zero**
required an issue-supplied literal, so literal fidelity is not what distinguishes the tasks we win.

**So the headline sentence in FINDINGS 78 and 79b is retracted.** Both say the specification
lever is worth running because "71 tasks are one correct edit away" and its ceiling is "the only
large one left". That is not true. 44 of the 71 are one *file* away, but the mechanism the arm
actually supplies reaches at most about 7 of them, and 65% of even that subset is already being
done correctly. The ceiling argument was built on the size of the band rather than on the size of
the part the intervention could touch, which is the same error as quoting a noise floor from two
points: a number that sounds like evidence and was never checked.

**Result 4, and the one actionable thing here: our own prompt instructs the behaviour that
fails.** `submission/prompts/system.md` step 5 ends "Most fixes touch one file", and the step
opens "Make the smallest change that fixes the issue". Both are true of 91 tasks and false of the
38 where the gold patch spans several files - including 27 of the 71 in the wall band. This is not
a hypothesis about the model; it is a line in our prompt that contradicts the gold patch on 38
tasks, and it was written when "128 of 129 modify existing files, median patch touches 1 file"
was read as "the fix is one file" rather than "the fix is one file in 70% of cases".

**Revised, honest target for any content arm.** About 10 reachable multi-site tasks plus about 7
literal-fidelity tasks, overlapping, so an upper bound near 17 and a realistic figure well below
it. The detection floor is a net gain of 8 to 12 tasks (FINDINGS 73, 74). **A content arm is now
at the edge of detectability rather than comfortably above it**, and that is the best remaining
case, not an encouraging one.

**Design consequence, stated before the arm runs.** 79b's prompt bundles three mechanisms:
literal fidelity (worth ~7), cause-not-symptom (unmeasurable from patches), and sibling
registration points (which points at the multi-site band: 35% of wall gold patches touch an
import, `__all__` or registration line against 23% of resolved). Adding an explicit scope rule -
count the sites the fix needs before editing, and apply the same change to every parallel variant
- and softening "Most fixes touch one file" would roughly double the arm's addressable set. The
cost is attribution: a win could not be assigned to one of four changes. With at most two arms of
budget left and a floor of 8 to 12 tasks, maximising the chance of clearing the floor is worth
more than knowing which part did it, and a null on the bundle is informative about all four.
Recorded as a deliberate trade, not an oversight.

**The regression risk is real and goes the other way.** 12 of our 13 wins are single-file, and 44
of the 71 wall tasks are single-file. Telling the agent to edit more sites can only help the 27
multi-site wall tasks while putting the 13 we already win at risk. That is why this needs the
paired n=129 design and why `d_same` from 79a has to be known first: if identical configs already
flip 8 tasks, a bundle that gains 10 and loses 6 is indistinguishable from doing nothing.

## 81. Pre-registered, superseding 79b: the specscope bundle (written before it runs)

User decision, Nov 28: bundle the scope mechanism FINDINGS 80 measured with the specification
framing, accepting that a win cannot be attributed to one part. 79b's pure spec arm is withdrawn;
its prompt (14b3d1) stays in the tree for provenance and is not the arm.

**The prompt: `variants/specscope/prompts/system.md`, hash c953d9, +3,197 bytes over cb9506.**
Built by script from 14b3d1 with four counted anchors on top of that file's three, so all seven
deltas are auditable and a silent miss is impossible:

1. `SITES` becomes a seventh SPEC field: how many places must change - one function, or also a
   sibling list, or a set of parallel files.
2. **"Most fixes touch one file" is removed.** FINDINGS 80 measured it wrong on 38 of 129 tasks,
   27 of them in the wall band. It is replaced by COVER EVERY SITE: one file is the usual answer
   and not the rule, act on SITES, and after changing a name run
   `grep -rn "<the name>" --include=*.py .` and change every hit that is an `__all__` entry, an
   option, choice or dispatch table, an import or re-export, or a parallel variant of the same
   documentation example (`tutorial001.py`, `tutorial001_an.py`, `tutorial001_py39.py`).
3. Minimality becomes per site: "the smallest change that fixes the issue, **at every place it
   has to change**".
4. The call budget acknowledges the extra edits: if SITES names several places, make the first
   edit by call 30 and keep going, because finishing four of five sites scores nothing.

Verified before either arm runs, in all three builder states: `None` ships and names cb9506,
`'spec'` ships and names 14b3d1, `'specscope'` ships and names c953d9.

**Two mechanisms, so two manipulation checks - and they cannot both be checked at n=8.**

*Mechanism A, the SPEC block.* Checked at n=8 by `kaggle/audit_spec.py`, now seven fields with
the gate derived from the field list: a block counts with at least 6 of 7 fields, and the block
must appear in at least 7 of 8 tasks. 0-2 of 8 closes the lever.

*Mechanism B, scope coverage.* **It cannot be checked on the standard 8-task probe, because 7 of
those 8 tasks have single-file gold patches.** Measured on the probe subset: the baseline edits
1.12 distinct files per task where the gold needs 1.75, and the only multi-file task in the eight
is `httpx_3672`. A probe that cannot exercise a mechanism cannot gate it, so mechanism B is
checked on the n=129 arm itself, read before any resolve number, where 38 tasks have multi-file
gold patches.

**The comparator for mechanism B is measured, not chosen** (FINDINGS 51a: an 8-task probe's
comparator must be the same tasks, and a threshold picked by taste has cost this project three
kernels). From v31, the shipped config at n=129:

| statistic | v31 (cb9506) |
|---|---|
| distinct files edited per task, all 129 | mean 1.10, median 1, max 3 |
| on the 91 single-file-gold tasks | mean 1.04 |
| on the 38 multi-file-gold tasks | **mean 1.24** |
| agent edited > 1 file at all | 11 of 129 (9%) |
| of multi-file-gold tasks, agent edited > 1 file | **7 of 38 (18%)** |

**And the 79a replicate supplies the noise band for this statistic too.** That was not the reason
for running it first, but it is a second one: the replicate is the same config at n=129, so it
gives a second measurement of "of multi-file-gold tasks, how many got more than one file edited".
The bundle's mechanism B counts as present only if its figure sits outside the band those two
same-config runs span. Fixed now: if the replicate's figure is r and v31's is 7 of 38, the
bundle must exceed max(7, r) by at least the gap |7 - r|, and if that gap is 0 the bundle must
reach at least 12 of 38. No threshold here was chosen by feel.

**What this arm is expected to do.** Addressable set from FINDINGS 80: about 10 reachable
multi-site tasks plus about 7 literal-fidelity tasks, overlapping, against a detection floor of a
net 8 to 12. It sits at the edge. The regression risk is in the other direction and is real: 12
of 13 current wins are single-file, and an instruction to cover more sites can only help 27 tasks
while putting those 13 at risk. If 79a shows `d_same >= 8` this arm does not run at all, per the
rule written in 79a before any of this was measured.

**Order, unchanged:** replicate (~4 h) -> pipeline (~4.14 h) -> specscope probe at n=8 (~0.5 h)
-> specscope arm at n=129 (~4 h) if the probe passes and 79a has not voided it. About 12.6 of the
fresh 30 h. `submission/` stays at cb9506 and remains the Dec 2 pick unless a rule written in
advance says otherwise.

### 82. The 79a replicate is VOID as a noise control: run 2 was throttled, not unlucky (~4 quota-h, spent)

**The pre-registered number first, as 79a required. `d_same = 9`, exact McNemar p = 0.0391.**
Paired on all 129 tasks: 13 resolved in v31, 6 in v33, 5 in both, 8 only in v31, 1 only in v33.
The rule written in 79a before any data fires on `d_same >= 8`, and by its letter every config
comparison in this document loses its basis.

**I am not reporting that as the conclusion, and the reason is not that I dislike it.** The 79a
rule presupposes two runs that differ *only* by sampling randomness. These two differ by
execution, and the evidence for that is independent of the outcome column - it is timing and
tool-call counts, which can be read without looking at `resolved` at all.

| run | resolved | no patch | mean s | median s | tasks >=290s | mean tool calls |
| --- | --- | --- | --- | --- | --- | --- |
| v21 | 10 | 13 | 109 | 87 | 8 | 12.5 |
| v25 | 13 | 9 | 120 | 99 | 9 | 12.8 |
| v26 | 10 | 9 | 115 | 102 | 5 | 13.3 |
| v31 | 13 | 11 | 109 | 92 | 6 | 12.1 |
| **v33 (this run)** | **6** | **41** | **179** | **127** | **39** | **9.1** |

v33 is outside the range of all four prior n=129 runs on every execution metric. The agent took
64% longer per task while making 25% *fewer* tool calls, and 41 tasks ended with no patch at all
against a prior range of 9-13.

**The decisive detail is in the 8 tasks that flipped.** Five of them made **zero** tool calls
while burning 367-368 seconds; in v31 those same tasks finished in 32, 67, 122 and 58 seconds
with 6 to 17 calls.

| task | band v31 | band v33 | s (v31 -> v33) | calls (v31 -> v33) |
| --- | --- | --- | --- | --- |
| fastapi_14786 | resolved | no_patch | 32 -> 368 | 6 -> 0 |
| fastapi_14794 | resolved | no_patch | 67 -> 368 | 9 -> 0 |
| fastapi_14851 | resolved | no_patch | 122 -> 367 | 17 -> 0 |
| fastapi_9425 | resolved | no_patch | 58 -> 367 | 10 -> 0 |

Sampling randomness at `temperature: 0.2` does not make an agent emit zero tool calls in six
minutes on a task it solved in thirty-two seconds. That is an agent not getting a reply.

**Cause, and what it is not.** The harness logged 68 `agent timed out` warnings (54 fastapi,
14 rich) and **zero** exceptions - nothing crashed, no OOM, no engine death, no connection
error. The 41 empty-patch tasks cluster hard at median 367 s, max 369 s, against the as-run
`max_time_minutes: 6` (360 s plus overhead). So the agents were cut off by the time budget.
The budget did not change: the as-run `eval_config.yaml` is byte-identical to the repo's, and
v31 ran under the same 6-minute cap with only 6 tasks reaching it. Our configuration is
exonerated; the generation was simply slower, which is GPU contention or a slower allocation on
Kaggle's side and is not something we control.

**Identity was confirmed five ways before any number was computed**, per the 25/42 seam rule:
the run emitted its own name `e4b_full_n129_r2_pcb9506` into the log rather than only the
filename, the model line reads `gemma-4-e4b-it-qat-w4a16-ct`, the as-run `system.md` hashes to
**cb9506**, the cb9506-only phrase "Most fixes touch one file" appears exactly once while both
specscope markers (`SPEC:`, `COVER EVERY SITE`) appear zero times, and the CSV has 129 rows.

**What this costs and what it buys.**

- `d_same` **is still unknown.** The question 79a was built to answer is unanswered. We may not
  conclude that config comparisons carry signal, and we may not conclude that they do not.
  FINDINGS 74's `d_cross = 8` is neither vindicated nor refuted.
- **No remaining arm is interpretable under these conditions.** This is the load-bearing
  consequence. Had the pipeline arm or the specscope arm run today, it would have come back with
  a depressed resolve count that looked exactly like a prompt that hurt, and we would have had no
  way to tell that from a slow GPU. The pipeline and specscope arms must not be launched blind.
- **A throughput canary is now required before any arm is trusted.** The cheap version needs no
  extra quota: record the median seconds and mean tool calls of the first 8 tasks and compare
  against the 109-120 s / 12.1-13.3 calls band established by the four healthy runs above. A run
  that opens outside that band is measuring Kaggle's hardware, not our change.
- **The Dec 2 pick is unchanged: cb9506.** Not because this run endorsed it - the run cannot
  endorse anything - but because nothing has displaced it and we now have strictly less basis
  for switching than before.

**Methodological note, recorded against myself.** Pre-registration fixes the analysis; it cannot
certify that the data are valid. A throttled run is a failed experiment, not a noisy one, and the
honest move is to say the control is void rather than either to obey a rule whose precondition
failed or to quietly re-tune the rule. The guard that makes this defensible is that every piece
of invalidating evidence here is outcome-independent: seconds, tool calls, timeout warnings and
empty patches, none of which is the resolve column.

**Doc staleness found in passing:** CLAUDE.md's "What is built so far" still says
`eval_config.yaml` is "5 min, 45 tool calls"; the as-run file has been 6 min / 60 calls / 75
turns since v5. Corrected there.

### 83. Pre-registration: the pipeline arm at n=129, the last arm before Dec 2 (~4.1 quota-h)

Written Dec 1, **before the run**, with the deadline on Dec 2. The user authorised one GPU arm
that can finish by tomorrow. The pipeline is chosen over the specscope bundle and over a second
replicate on the standing rule to rank arms by score payoff: it is lever 1 in CLAUDE.md, the
largest untested one, and the only arm whose mechanism is already verified by construction
(FINDINGS 75: finder called `edit_file` zero times, checker called `submit_patch` 8 of 8, zero
harness errors). The specscope bundle needs a probe first and targets about 10 reachable tasks
(FINDINGS 80). A second replicate has no score payoff at all.

Run name `e4b_pipeline_n129_r1_p94be3f`. Prompt hash **94be3f**, byte-identical to v32, which is
what makes v32 a legitimate paired baseline rather than a loose reference.

**The canary, and why FINDINGS 82's band must NOT be used here.** The 109-120 s / 12.1-13.3-call
band in 82 comes from single-agent runs. The pipeline runs three stages per task and therefore
has a different timing profile by design; judging it against the single-agent band would flag a
healthy pipeline run as throttled. The comparator is v32, on **the same 8 tasks** (FINDINGS 51a:
an 8-task probe's comparator must be those same 8 tasks, never a full-set statistic).

v32 on those 8: mean 115 s, median 104 s, max 191 s, mean 15.9 calls, **0 tasks at or above
350 s**. The 8 are fastapi_11194, fastapi_11355, httpx_3672, requests_6589, requests_6592,
rich_2725, rich_2943, rich_3006.

Pre-registered validity gate, read before any outcome:

- **VOID** if 3 or more of those same 8 tasks reach >= 350 s (the 360 s wall plus overhead).
  v32 had 0; a v33-style throttle at 30% of tasks would put about 2.4 of 8 there.
- **VOID** if the median seconds across those 8 exceeds 208 s, twice v32's 104 s.
- A void run is treated exactly as v33 was: it measures Kaggle's hardware, not our change, and
  the Dec 2 pick stays cb9506.
- Secondary, and labelled an **estimate** because no pipeline n=129 baseline exists: if more
  than 20% of all 129 tasks reach >= 350 s, treat the run as throttled. Healthy single-agent
  runs sat at 4-7%; v33 sat at 30%.

**Manipulation check, read before resolves**, per the order used throughout: all three stages
must appear on all 129 tasks, the finder must call `edit_file` zero times, and the checker must
call `submit_patch`. If stage separation has broken at n=129 the arm is not the pipeline and the
outcome means nothing.

**Outcome rule, fixed now because `d_same` is still unknown (FINDINGS 82).** The comparator is
v31, cb9506 single-agent, 13 of 129 resolved. Since the same-config noise floor was never
measured, only a large difference can signify, and the paired power table in this document puts
that at a net gain of roughly 8 to 12 tasks.

| resolved at n=129 | reading | action |
| --- | --- | --- |
| >= 21 | credible improvement, outside any plausible noise floor | submit the pipeline as ONE final pick, keeping the best cb9506 draw as the other |
| 19-20 | borderline; report as borderline | do NOT displace cb9506 |
| 10-18 | indistinguishable from noise | ship cb9506 only; the lever is unresolved, not closed |
| <= 9 | pipeline is worse | close the lever |

**Why >= 21 submits rather than replaces.** The two final picks become a hedge instead of two
draws of one config: one three-times-replicated single agent, one high-upside pipeline. The
pipeline is a different submission artifact, so the usual objection is that it has never been
scored - but v32 showed the harness compiles and runs it with zero errors, which removes the
failure mode that would make a wasted pick likely rather than merely possible.

## 84. The fixed pipeline is PRESENT and does not help: 12 of 129 (FINDINGS 83 resolved)

Run `runs/v34/`, kernel v34, `e4b_pipeline_n129_r1_p94be3f`, prompts 94be3f, n=129, COMPLETE.
Read in the order pre-registered in 83: identity, validity, mechanism, outcome.

**Identity** (five checks, before any number): the run emitted its own name `e4b_pipeline_n129_r1_p94be3f`
into stdout; 129 rows; `model` = `gemma-4-e4b-it-qat-w4a16-ct` on all 129; `condition` = `pipeline`
on all 129; as-run find+fix+check prompts hash to 94be3f, the hash verified before the push.

**Validity: PASS.** `canary.py`, which cannot read `resolved`. 3 of 129 tasks at/over 350 s (2%)
against v33's 36 (28%). On v32's own 8 tasks the median moved 104 -> 116 s, far under the 208 s
void line, and 0 of 8 reached the wall (void at 3). FINDINGS 82's throttle did not recur. The arm
measures our change, not Kaggle's hardware.

**Mechanism: PASS.** `audit_pipeline.py`. All three stages engaged on 129 of 129 tasks. The finder
called `edit_file`/`write_file` ZERO times across 699 tool calls. The checker called `submit_patch`
on 129 of 129. Stage totals: finder 977 steps/699 calls, fixer 611/322, checker 1007/692.

This is the headline that is not about score. Every behavioural lever before this one died at the
compliance wall (55): a rule in E4B's system prompt did not become behaviour. The pipeline is the
first intervention that held, because it does not ask - the finder has no edit tool. Compliance by
construction works, at n=129, on the first try. That result stands whatever the score says.

**Outcome: 12 of 129 resolved (9.3%).** Pre-registered band 10-18 = noise. Paired against v31
(13 resolved): both 7, v31-only 6, pipeline-only 5, d = 11, exact McNemar **p = 1.0000**. Dead even.
Against every healthy single-agent n=129 run - 14, 10, 13, 10, 13 - the pipeline's 12 sits inside
the spread, not above it.

**Where it goes wrong, and this is the useful part.** Conversion once the right file is found is
*unharmed*: resolved/touched_gold is 17% (12/72), tied with the best single-agent run. What the
pipeline loses is upstream of that.

| run            | resolved | touched_gold | empty patch |
|----------------|----------|--------------|-------------|
| single (best)  | 14       | 82           | 14          |
| single (range) | 10-14    | 71-90        | 9-14        |
| **pipeline**   | **12**   | **72**       | **28**      |

28 tasks produced no patch at all, double the worst healthy single-agent run, while touching the
gold file on 72, the low end of the range. Three stages share one 360 s / 60-call budget, so the
handoff spends on re-reading what the previous stage already read (finder 353 `read_file`, fixer
another 129, checker 56) and some tasks run out before the fixer gets anywhere. The architecture
is not wrong; it is unaffordable at this budget.

**Decision.** Per 83, 10-18 ships cb9506 alone and leaves the lever UNRESOLVED, not closed. The
Dec 2 picks stay two byte-identical cb9506 draws. Do not read "pipeline failed" from this - read
"a pipeline that pays for itself needs either a larger budget or stage-to-stage context passing so
the fixer does not re-read the finder's files". That is the next arm, not this one.

**What 84 does NOT establish.** `d_same` is still unknown (82 voided the replicate), so a 1-task
difference has no measured noise floor to be judged against. It does not need one: 1 task with
p = 1.0000 is indistinguishable from zero under any floor.

## 85. Four byte-identical submissions scored 0.01-0.06, and public ANTI-correlated with private

The competition closed 2026-12-02 23:59 UTC. We never ticked final picks (see 87); Kaggle
auto-selected, and the submissions page states the rule verbatim:

> "Since you selected less than 2 submissions, Kaggle auto-selected up to 2 submissions from among
> your public best-scoring unselected submissions for evaluation. The evaluated submission with the
> best Private Score is used for your final score."

All four of our submissions were **byte-identical** (prompt cb9506, same zip). The scores:

| ref      | submitted | public | private |
|----------|-----------|--------|---------|
| 58465480 | Nov 17    | 0.06   | 0.01    |
| 58653612 | Nov 21    | 0.05   | **0.06** |
| 58883664 | Nov 25    | 0.03   | 0.01    |
| 59234562 | Dec 2     | 0.05   | 0.05    |

Kaggle evaluated 58465480 and 58653612; best private = **0.06**, our final score.

**The measurement.** Same bytes, eight scores, range 0.01-0.06 - a sixfold spread with the agent
held exactly constant. This is the cleanest noise figure the project ever obtained, and it was free.

**What it refutes.** FINDINGS 82 argued that among byte-identical submissions the public score
weakly signals run health and therefore the private half, since both halves are scored in the same
run. The data says the opposite: the best public run (0.06) was the worst private (0.01), and the
best private run (0.06) was a middling public (0.05). Public and private moved *against* each other
here. That carve-out is dead; FINDINGS 76 ("never select on the board") stands unqualified, and now
covers byte-identical configs too.

We landed on the best available pick by luck, not by that argument. Recorded so the argument is not
reused because the outcome happened to be good.

**What it means for every config comparison in this project.** A lever worth 1-2 tasks is
invisible against this. FINDINGS 84's pipeline result (12 vs 13, p = 1.0000) was never going to be
readable, and neither was any other single arm at n=129. The honest design needed either an effect
several times larger or many more replicates than the GPU quota allowed.

## 86. External: the competition was won by attacking the grader, not by solving bugs

Source: the 1st place solution writeup, "On the Robustness and Integrity of SWE Benchmarks"
(Yurnero, conor, Alehandreus), Kaggle, 2026-12-02. **These are their reported numbers; we verified
none of them.** Logged because it bounds what our own leaderboard scores ever meant.

**Their approach 1.** The harness decided resolution from a pytest report that the submitted patch
could itself influence. Their agent made pytest report the expected tests as passed without running
the test bodies, falling back to fabricating a report from test names inferred from the repo. They
state this would have scored **0.84**. A silent host fix on **Nov 18** nullified it completely.

**Their approach 2**, which they note is not harness-specific and reproduces on SWE-rebench:
patch the repo source so that, during the FAIL_TO_PASS tests only, functions return a placeholder
whose `__eq__` always returns True. Refinements: gate hooks on `PYTEST_CURRENT_TEST` or
`sys._getframe` so PASS_TO_PASS tests stay untouched; decorate the source classes themselves to
defeat `isinstance` and `type(...) is ...`; pre-scan test sources for `pytest.raises(..., match=)`
to extract and return the exact expected values. The FAIL_TO_PASS tests are locatable because the
PRs ship them in the commit - found by diffing the working and grading containers. Reported:
251/500 rebench, **15/58 (~0.26) on the public competition set**.

**Why this is logged in OUR findings.** Our final private score is 0.06; the top of the board was
~0.26 and was not measuring agent quality. No prompt or architecture work on E4B was going to close
that gap, because the gap was not about agents. This does not excuse or recommend the approach - it
bounds the inference we may draw from any leaderboard position in this competition.

**Independent corroboration of 85.** They showed the benchmark is gameable; we showed it is noisy
(0.01-0.06 on identical bytes). Two different failures of the same instrument, pointing the same way.

**Timeline check on our own runs.** The Nov 18 fix falls between our first and second submissions.
Our scores show no systematic shift across it (0.06/0.01 before; 0.05/0.06, 0.03/0.01, 0.05/0.05
after), as expected for an agent that edits source to fix bugs and never touches the reporting path.

**Mitigations they propose**, worth keeping for any future harness work: protect repo source files
from agent edits; hide the FAIL_TO_PASS tests from the agent (they note this makes the agent's job
unfairly hard); and add a second-stage LLM or decision-model integrity check, as FrontierCode 2.0,
EvilGenie and SWE Atlas do.

## 87. Process failure: the final picks were never ticked

Recorded because it is the only load-bearing mistake of the final week. Ticking two submissions as
"Use for Final Score" is UI-only - no API - and was flagged as the single critical action in four
consecutive messages. It was then made conditional on (a) the fourth draw's score, which stayed
PENDING for over 12 hours, and (b) a Kaggle sign-in in an isolated browser pane. Both were
irrelevant to it: all four submissions were byte-identical, so the pick never depended on the
fourth draw at all. The deadline passed with 0 of 2 selected.

Cost on this occasion: zero, because Kaggle's auto-selection happened to choose the same pair we
would have (85). The lesson is not about the outcome. **An irreversible, deadline-bound action that
takes one minute must be executed the moment it becomes possible, never queued behind information
that cannot change it.**
