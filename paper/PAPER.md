# What Actually Moves a 4B Coding Agent? A Noise Floor, Two Bottlenecks, and Three Bugs That Looked Like Results

**Subtitle:** A measurement-first study of Gemma 4 E4B as a repair agent: seven interventions, six that fail to move the score, and validity checks that mattered more than the interventions.

---

## Abstract

Small open models are attractive as repair agents because they are cheap enough to attempt every issue, and a large literature proposes scaffolding — retrieval skills, procedural prompts, fixed pipelines, distillation — to close the gap to frontier models. We measured seven such interventions on Gemma 4 E4B in one fixed harness, on the 129 public dev tasks of the Gemma 4 Developer Agent benchmark. The anchor is **10.9% resolved (14/129, Wilson 95% CI 6.6–17.4%)**. Almost nothing we did moved it, and the reasons are measurement problems more than modelling problems.

Three results follow. **A noise floor:** two runs of an identical configuration disagree on 3 of 32 tasks for `resolved`, 11 of 32 for gold-file contact and 17 of 32 for failure category, so at a ~10% resolve rate an effect below roughly 11 points is undetectable at n=32 — a size widely used for agent ablations, including four of our own. **A manipulation-check requirement:** an edit-discipline prompt gave p=0.76 on edit failure while the behaviour it targeted moved at p=0.65, so that run tested instruction-following, not the hypothesis. **A class of seam failures** between a component and its harness that yield complete, plausible, wrong results tables: our BM25 localiser scores 60.5% file hit@3 offline, yet across **237 in-harness invocations spanning every live run it returned zero real repository hits**, because the path it addressed does not exist inside a skill subprocess. Our 2×2 retrieval ablation therefore never compared a localiser against none; it compared two empty arms. A fourth result, on distillation, shows the mechanism carrying evidence the headline cannot: resolve rate 3→0 is not significant (p=0.250) while patch production 28→6 (p=3.0e-06) and gold-file contact 18→1 (p=1.5e-05) are.

---

## 1. Introduction

A 4B model that can autonomously fix issues is useful out of proportion to its benchmark score, because it is cheap enough to attempt every issue rather than the triaged few. The Gemma 4 Developer Agent competition makes this concrete: a declarative agent specification is compiled into a tool-using loop and run against repository issues under a budget of about six minutes and 60 tool calls per task. We entered targeting the small-model track with Gemma 4 E4B, using a plan drawn from recent literature: a deterministic localiser, reproduce-then-verify, a fixed find→fix→check pipeline, and distillation from stronger agents' trajectories.

Six of seven interventions failed to move the resolve rate, and the reasons separate into three kinds, only one of which is about the model. Some were **statistical**: we ran four scaffold variants at n=32 and read their equal scores as equivalence, until re-running one configuration against itself showed identical configurations disagreeing on more than half of all failure-category assignments. Some were **behavioural**: three prompt-level instructions measured as having no effect, and where we checked compliance there was none, so the experiment measured instruction-following rather than the mechanism. E4B follows the *shape* of a loop and ignores fine-grained procedural constraints. Some were failures of **integration**, which is why we think this generalises past one model and one harness: a component is validated offline, then runs inside a sandbox where its assumptions about paths, string escaping and metadata validation may silently not hold. All four of our integration defects produced output that looked like a result, and three would have entered this paper as findings about model capability.

Our contributions are a noise floor and power analysis with the minimum detectable effect in task counts (§4.1); a failure decomposition relocating the bottleneck from search to repair, with two gates measured over *tool calls* rather than tasks and therefore testable where `resolved` is not (§4.2); manipulation checks as a hard requirement (§4.3); a characterisation of seam failures, including an audit that invalidates our own retrieval ablation, with the protocol that found it (§4.4); and a negative distillation result with mechanism (§4.5). This paper contains no intervention that improves the resolve rate: the levers our evidence now favours are implemented and unit-tested but unmeasured end-to-end, because the GPU allocation went to the diagnostics above.

---

## 2. Setup

**Model and harness.** Gemma 4 E4B (`gemma-4-e4b-it-qat-w4a16-ct`), served with vLLM at tensor-parallel 4 on 4× NVIDIA L4, temperature 0.2, `max_model_len` 32,768. The submission is declarative: YAML compiled into Google ADK agents and executed by the `swegemma` harness, which supplies shell, file-read, edit, write, call-graph, status and submit tools, plus skills invoked through `run_skill_script`. Budget per task: 6 minutes, 60 tool calls, 90s per command. The sandbox is offline; command output caps at 5,000 characters and file reads at 150 lines. Context compacts every 15 events at a 14,336-token threshold, a number that matters in §3.1.

**Tasks.** 129 public dev tasks: fastapi 67, rich 48, requests 13, httpx 1. The distribution is unbalanced, so our fixed 32-task subset is a repo-proportional round robin, held constant so every comparison is paired. We never train on these tasks.

**Metrics and statistics.** `resolved` (hidden tests pass), *patch produced*, *gold-file contact* (the patch touches a file the reference patch touches), and a four-way band: resolved, right place/wrong patch, wrong place, no patch. We additionally instrument tool-call-level outcomes (§4.2). Comparisons are paired on identical task sets, using McNemar's exact two-sided test with discordant pair counts reported, two-proportion z-tests for call-level rates, and Wilson intervals.

---

## 3. Methods

| # | Intervention | Mechanism |
|---|---|---|
| I1 | `locate` skill | BM25 localiser over `ast`-parsed definitions, as a skill |
| I2 | Reproduce-first | Prompt step: run the failing case before editing |
| I3 | Fixed pipeline | `SequentialAgent`: find → fix → check |
| I4 | Edit discipline | Prompt: shortest unique `old_string`, never retype |
| I5 | Naive LoRA | Distil from the 545 densest trajectory windows |
| I6 | Stratified LoRA | Same, 900 windows stratified by action type |
| I7 | `edit-lines` skill | Line-addressed editing replacing `edit_file` |

### 3.1 Training data, and a selection bias with a measurable signature

Public agent trajectories (34,269 rows, CC BY 4.0, generated by a larger model on permissive repositories) were converted to this harness's tool vocabulary, giving 2,806 windows / 25.0M tokens / 473 repositories with zero dev-repository leaks. Whole trajectories do not fit (median 44,336 tokens against a 32,768 ceiling), but length was only the symptom: the harness compacts at 14,336 tokens, so the agent is *never* shown a 44k history and whole-trajectory training would have fit a context that cannot occur at test time. We cut each trajectory into (recent history → next action) windows sized to the inference threshold, and reweighted edits from the natural 5% of target actions to 35% of tokens, since the natural mix buys a model better at `grep` rather than at repair.

I5 then chose the 545 *densest* windows, maximising supervised characters per token paid. Density is supervised-characters over total-tokens and assistant prose dominates the numerator, so selecting for density selects for chatty, exploratory windows: median assistant prose per supervised turn is **743 characters for densest-in-class against 105 for the population**. Stratifying by action (I6) fixes the action mix but *not* this prose-length bias, which is the deeper confound.

---

## 4. Results

**Anchor.** No adapter, corrected prompt, all 129 tasks: **resolved 14/129 = 10.9% (Wilson 95% CI 6.6–17.4%)**, patch produced 115/129 = 89.1%, gold-file contact 82/129 = 63.6%, harness errors 0. The n=32 estimate it replaces was 9.4% (CI 3.2–24.2%): four times the tasks moved the point estimate 1.5 points and halved the interval. Per repository (resolved/patch/gold): fastapi 8/61/39, rich 5/42/31, requests 1/11/11, httpx 0/1/1. The agent almost always *acts* (89%), reaches the right file two thirds of the time, and converts that to a passing patch one time in six.

### 4.1 The noise floor, and what it invalidates

Two runs of the identical fixed-pipeline configuration, same tasks, same sampling:

| | run 1 | run 2 |
|---|---|---|
| resolved | 3/32 | 4/32 |
| gold-file contact | 19 | 14 |
| right place, wrong patch | 17 | 11 |
| no patch | 4 | 10 |

Identical configurations disagree on **3 of 32** tasks for `resolved`, **11 of 32** for gold-file contact and **17 of 32** for failure band: more than half of all failure-category assignments move between two runs of the same thing. An independent accidental replicate — a prompt fix that proved inert for the baseline, making two runs equivalent — gives 0 of 32 discordant on `resolved` and 8 of 32 flipping on patch production (4 each way) while totals landed identically at 28.

Pooled over five 32-task runs, `resolved` is 3.2 (sd 0.45) and gold-file contact 18.2 (sd 2.59). At a ~10% rate the binomial SE on 32 tasks is 5.3 points, so a difference below roughly 11 points — about 3.4 tasks — is not detectable. Only five distinct tasks were ever resolved: two solve every time, one four times in five, and two exactly once each, making those two coin flips rather than capabilities.

This invalidates our own earlier reading that four scaffold variants scoring exactly 3/32 showed scaffolding does not matter for E4B. The correct statement is that four variants and one exact repeat fall inside a band we cannot resolve at n=32, and the apparent stability of the resolved *set* was luck. What survives is the *direction* of the failure decomposition, stable across all five runs; the precise shares are not.

### 4.2 Two bottlenecks, measured over calls rather than tasks

Right place/wrong patch is the largest band in every run (11–19 of 32): the agent reaches the gold file far more often than it fixes it. This contradicts the premise we started from, inherited from work on larger models, that search is the bottleneck for small agents.

**Gate 1, localisation.** Of 129 tasks, the 100 that successfully read a gold file resolved at 13% and account for *all* 82 gold-file patches; the 29 that never read one resolved at 3% and produced none. So 29 of 129 tasks are lost before an edit is attempted. One confound we declined to act on: the 21 tasks that never called `locate` resolved at 19% against 9.3% for the 108 that did — but the agent skips localisation when the issue names a path outright, which are the easy tasks.

**Gate 2, edit application.** Over 395 edit calls, 177 failed (45%), 150 of them because the `old_string` was not found. It is not a read-before-edit problem: 394 of 395 edits were on an already-read file. Failure scales with how much text the model must reproduce:

| `old_string` size | calls | failed | fail rate |
|---|---|---|---|
| 1 line | 111 | 36 | 32% |
| 2–3 lines | 79 | 32 | 41% |
| 4–10 lines | 151 | 73 | 48% |
| 11+ lines | 54 | 36 | 67% |

The methodological point is sample size. `resolved` over 32 tasks can detect nothing (3 vs 6 gives McNemar p=0.25), but edit failure is measured over 86–395 calls, so a 45%→30% shift *is* testable at n=32. Instrumenting tool-call outcomes buys power that task counts cannot, at no GPU cost.

### 4.3 Null results require manipulation checks

I4 asked for the shortest unique `old_string`, one line where possible. Outcome: edit failure 47%→49%, z=-0.31, **p=0.76**. The tempting conclusion is that shorter edits do not fail less. The manipulation check refutes that reading: edits over three lines went 52%→56%, z=-0.46, **p=0.65**, with the same 86 edit calls and the same median of 4 lines. The instruction did not change the behaviour it targeted, so the run tested whether E4B can be told to shorten its edits — it cannot — and says nothing about whether shorter edits fail less. Without that check we would have reported a wrong claim from a clean p-value. We treat it as a hard gate: **a null result on an outcome is not a measurement until the intervention is shown to have changed the behaviour it targeted.**

### 4.4 Seam failures: results tables that are wrong

Our localiser was validated offline on all 129 tasks: file hit@1/3/10 of 40.3/60.5/78.3%, function hit@3 40.3%, reproducible on CPU in ~0.1s per task. Inside the harness it returned nothing, in every run, from the first:

| run | arm | locate calls | "no matches" | indexed its own directory | real hits |
|---|---|---|---|---|---|
| v5 | full | 20 | 20 | 0 | 0 |
| v6 | full + reproduce | 26 | 25 | 1 | 0 |
| v8 | pipeline r1 | 25 | 18 | 7 | 0 |
| v9 | pipeline r2 | 25 | 17 | 8 | 0 |
| v15 | full, n=129 | 99 | 84 | 15 | 0 |
| v16 | full + edit discipline | 26 | 23 | 3 | 0 |
| v18 | `edit-lines` | 16 | 15 | 1 | 0 |
| **total** | | **237** | **202** | **35** | **0** |

The cause is one line: the skill resolved its search root to `/workspace` if that directory existed and the current directory otherwise. The prompt and every harness tool speak of `/workspace`, but that path exists only inside the harness's own resolution — a skill script is an ordinary subprocess and sees the real filesystem, where the checkout lives at `/tmp/<sandbox-id>/workspace`, one sandbox per task. So the fallback fired and the localiser indexed *its own scripts directory*: 35 of 237 calls returned the localiser's own source as the top result at score 1.0.

**The consequence is severe: our 2×2 retrieval ablation never tested retrieval.** The two arms were indistinguishable (McNemar p=1.000) because they were the same arm — an inert localiser against no localiser. I1 is untested, not refuted.

Two further defects of the same class. **Literal escape sequences:** the line-addressed editing skill refused 14 of 15 edits because the argument arrived containing the characters backslash-n where newlines belonged, so every multi-line replacement was one physical line ending in a backslash — the skill behaving correctly on input mangled before arrival. **Metadata validation:** a skill named `edit_lines` rather than `edit-lines` failed a frontmatter check during skill resolution and killed all 32 tasks in 0.6 minutes with an **empty per-task error column**, the cause visible only in the harness log.

All four share a shape: each sits in the seam between a component and its harness, each is invisible to a test of the component alone, and three produced a complete results table with zero harness errors and plausible per-task variation. The path bug would have been published as "line-addressed editing does not help this model", on 7/32 patch production against a 28/32 baseline. Our protocol now is cheap and general: **assert on every tool's own output, not on task-level metrics.** Each skill prints the root it resolved and how; the build step parses every skill's metadata and refuses to ship on a mismatch; every analysis groups tool calls by outcome code before any task metric is read. Three of the four would have been caught by the first rule alone.

### 4.5 Naive distillation degrades a small agent; the mechanism is the evidence

I5 trained to convergence on 3.67M tokens (545 windows, 68 steps, loss 3.29→0.67, one epoch), with `lora_B` max absolute 0.0031 confirming training moved the weights. Serving was verified separately with a zero-initialised no-op adapter, which landed exactly on the pooled no-adapter mean (3/32), as a mathematical no-op must.

| | baseline | LoRA | discordant | p |
|---|---|---|---|---|
| resolved | 3 | 0 | 3 / 0 | 0.250 |
| patch produced | 28 | 6 | 23 / 1 | **3.0e-06** |
| gold-file contact | 18 | 1 | 17 / 0 | **1.5e-05** |
| mean tool calls | 15.0 | 28.2 | — | — |
| mean seconds | 114.8 | 317 | — | — |

The drop from 3 to 0 resolved is **not significant**, as the power analysis predicts; alone it is noise. The significant result is the mechanism: the adapter made the model stop producing patches and stop reaching the gold file, while mean wall time rose to 317s against a 300s cap and tool calls nearly doubled. The agent exhausts its budget exploring and never commits an edit. The source trajectories come from agents with far larger budgets — decoded training labels literally contain phase headers such as "EXPLORATION: Find Related Files". **We taught a six-minute agent the habits of an agent with hours.** Zero malformed tool calls appeared anywhere in the run, so distillation achieved its stated first goal, tool-call syntax, and that was not what mattered.

I6 corrected the selection to stratify by action. Its evaluation is not reportable: the arm ran with the defect of §4.4 and produced 0 resolved, 0 patches and 0 gold-file contacts — uninterpretable rather than informative, and reported here as spent compute.

---

## 5. Related work

Deterministic search over parsed code has been argued to beat learned retrieval for issue localisation (LogicLoc, 2026), and terminal-only small agents trained with RL localise competitively (CodeScout, 2026). File-level hints raise pooled repair rates substantially (Loc2Repair, 2026), which motivated our localiser-first recipe; that work uses E4B as a localiser for stronger models, the inverse of our setting. Cheaper explorers retain most of the quality of expensive ones at far lower cost (Cost-Effective Repository Exploration, 2026), the economic case for 4B agents and the source of our paired-statistics design; hop-distance task difficulty is characterised in LocAgent (2025), which we cite rather than claim. Our contribution against this literature is that offline localiser quality says nothing about in-harness localiser behaviour unless the seam is instrumented.

Two public efforts benchmark static retrieval on these tasks: SWE-GraphBench, reporting 59 of 127 task commits without released call graphs, and a graph-retrieval benchmark reporting near-uniform code embeddings. We re-measured the latter: raw mean pairwise cosine 0.760–0.900 confirms severe anisotropy, but mean-centring drops it to 0.018–0.131 and soft-ZCA whitening (Soft-ZCA, 2024) reaches 0.007–0.012 in a second of CPU, so the embeddings are anisotropic and **repairable**, not broken. We drop the similarity tool for a model-independent reason: the sandbox hosts no embedding server, so it takes a symbol name rather than free text and cannot do issue-to-code search at all. On methodology, our noise-floor and manipulation-check results have the least prior coverage for small-model agent ablations, where single runs without a same-configuration repeat are common.

---

## 6. Limitations

**No positive result:** no intervention here improves the resolve rate; the levers our evidence favours are implemented and unit-tested but unmeasured end-to-end. **I1 is untested, not refuted** (§4.4) and must be re-run before any retrieval claim. **I6 is void.** **Underpowered arms:** everything except the anchor is n=32, which §4.1 shows detects only very large effects; we report discordant counts so readers can judge. **Prose-length bias persists** in the I6 selection (§3.2). **One model, one harness, public tasks:** E4B at temperature 0.2 on four repositories, with fastapi and rich holding 89% of tasks; generalisation to the private test repositories is untested. **Approximated compaction:** training windows are cut at the inference threshold, whereas the harness *summarises*.

---

## 7. Conclusion

A 4B agent in this harness resolves 10.9% of tasks (6.6–17.4%), acts on 89%, and reaches the right file on 64%. Six of seven interventions failed, and the instructive part is the distribution of reasons: one was swamped by noise we had not measured, three were ignored by the model, one was harmful in a way its headline metric could not show, and one was never tested at all because a component silently failed inside its sandbox for 237 consecutive invocations. For small-model agent work we recommend three defaults: repeat one configuration against itself before comparing any two; pair every outcome test with a manipulation check on the targeted behaviour; and assert on each tool's own output, because a results table with zero harness errors is not evidence that the agent did what you think it did.

**Artifacts.** Per-task CSVs and traces for every run, the localiser and its offline benchmark, the training-data converter with unit tests, the notebook builders, and a findings log recording each correction with its date and the claim it replaced.
