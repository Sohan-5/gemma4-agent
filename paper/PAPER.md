# What Actually Moves a 4B Coding Agent? A Noise Floor, Two Bottlenecks, and Six Bugs That Looked Like Results

**Subtitle:** A measurement-first study of Gemma 4 E4B as a repair agent: seven interventions, none that move the score, and the validity checks that mattered more.

---

## Abstract

Small open models are attractive as repair agents because they are cheap enough to attempt every issue, and a large literature proposes scaffolding — retrieval skills, procedural prompts, fixed pipelines, distillation — to close the gap to frontier models. We measured seven such interventions on Gemma 4 E4B in one fixed harness, on the 129 public dev tasks of the Gemma 4 Developer Agent benchmark. Two runs resolve 14 and 10 tasks, pooling to **9.3% (24/258, Wilson 95% CI 6.3–13.5%)**; none of the seven moved it, for reasons more about measurement than modelling.

**A noise floor:** identical configurations disagree on 3 of 32 tasks for `resolved` and 17 of 32 for failure category, so at a ~10% rate an effect below roughly 11 points is undetectable at n=32 — the size used for most agent ablations, including four of our own. **A manipulation-check requirement:** an edit-discipline prompt gave p=0.76 on edit failure while the behaviour it targeted moved at p=0.65, so it tested instruction-following, not the hypothesis. **Six validity failures between a component and its harness,** each yielding a complete, plausible, wrong results table. Our BM25 localiser scores 60.5% file hit@3 offline yet returned **zero** real repository hits across 237 in-harness invocations, because the path it addressed does not exist inside a skill subprocess — so our 2×2 retrieval ablation compared two empty arms. Repairing it exposed a distinct second failure: the agent sent the literal example query from our own documentation in 77 of 119 calls, giving in-harness hit@3 of **21.1% against 63.2%** for queries it wrote itself (p=0.0003). The component was never wrong; the benchmark had been feeding it an input the deployed agent never produces.

---

## 1. Introduction

A 4B model that can autonomously fix issues is useful out of proportion to its benchmark score. The Gemma 4 Developer Agent competition makes this concrete: a declarative agent specification is compiled into a tool-using loop and run against repository issues under about six minutes and 60 tool calls per task. We entered it with Gemma 4 E4B and a plan drawn from recent literature — a deterministic localiser, reproduce-then-verify, a fixed pipeline, and distillation from stronger agents.

None of the seven moved the resolve rate, and the reasons separate into three kinds, only one of which is about the model: **statistical**, where effects were smaller than a noise floor we had not measured; **behavioural**, where the model simply ignored a prompt instruction; and **integration**, where a component validated offline then runs in a sandbox in which its assumptions about paths, escaping, metadata — and about the inputs it will be given — silently do not hold. The third kind is why we think this generalises past one model and one harness: all six of our validity defects produced output that looked like a result.

We contribute a noise floor with the minimum detectable effect in task counts (§4.1); a failure decomposition relocating the bottleneck from search to repair, measured over *tool calls* and so testable where `resolved` is not (§4.2); manipulation checks as a hard requirement (§4.3); and a characterisation of seam failures (§4.4).

---

## 2. Setup

**Model and harness.** Gemma 4 E4B (`gemma-4-e4b-it-qat-w4a16-ct`), served with vLLM on NVIDIA L4 at temperature 0.2. The submission is declarative: YAML compiled into Google ADK agents and run by the `swegemma` harness, which supplies shell, file, edit, call-graph and submit tools, plus skills invoked through `run_skill_script`. Budget per task: 6 minutes and 60 tool calls, in an offline sandbox, with context compaction every 15 events at 14,336 tokens.

**Tasks.** 129 public dev tasks: fastapi 67, rich 48, requests 13, httpx 1. The distribution is unbalanced, so our 32-task subset is a repo-proportional round robin, fixed across runs. We never train on these tasks.

**Metrics.** `resolved` (hidden tests pass), *patch produced*, *gold-file contact* (the patch touches a file the reference patch touches), and a four-way band: resolved, right place/wrong patch, wrong place, no patch. We additionally instrument tool-call outcomes (§4.2). Comparisons are paired on identical task sets, using McNemar's exact two-sided test with discordant counts reported, two-proportion z-tests for call-level rates, and Wilson intervals.

---

## 3. Methods

We tested seven interventions: a BM25 localiser over `ast`-parsed definitions, supplied as a skill (**I1**); reproduce-first, a prompt step requiring the failing case be run before editing (**I2**); a fixed `SequentialAgent` pipeline of find → fix → check (**I3**); edit discipline, a prompt asking for the shortest unique `old_string` (**I4**); a LoRA distilled from the 545 densest trajectory windows (**I5**); the same stratified by action over 900 windows (**I6**); and `edit-lines`, a skill replacing edits by line number so no existing text need be reproduced (**I7**).

For I5 and I6, public agent trajectories (34,269 rows, CC BY 4.0, generated by a larger model) were converted to this harness's tool vocabulary, giving 2,806 windows over 473 repositories with zero dev-repository leaks, each cut at the harness's 14,336-token compaction threshold rather than trained whole. Selecting the *densest* windows selects for chatty, exploratory ones — **743 characters of assistant prose per supervised turn against 105 for the population** — and I6 stratified by action but still ranked by density within each class, so the bias survived. Construction details are in the artifacts.

---

## 4. Results

**Anchor.** No adapter, corrected prompt, all 129 tasks, run twice: **resolved 14 and 10, pooling to 24/258 = 9.3% (Wilson 95% CI 6.3–13.5%)**; patch produced 89.5%, gold-file contact 59.3%, harness errors 0 (Figure 1). The two runs differ only in whether the localiser functioned (§4.4), a difference inside the noise floor (p=0.344), so we pool them and report both. The agent almost always *acts*, reaches the right file around three fifths of the time, and converts that to a passing patch about one time in six.

![Figure 1: in both runs of 129 tasks the agent produces a patch about 89% of the time, reaches a gold file 55-64% of the time, and resolves 8-11%.](fig1_funnel.png)

### 4.1 The noise floor, and what it invalidates

Two runs of the identical fixed-pipeline configuration, same tasks, same sampling:

| | run 1 | run 2 |
|---|---|---|
| resolved | 3/32 | 4/32 |
| gold-file contact | 19 | 14 |
| right place, wrong patch | 17 | 11 |
| no patch | 4 | 10 |

Those totals hide the churn beneath them: the runs disagree on **3 of 32** tasks for `resolved`, **11 of 32** for gold-file contact and **17 of 32** for failure band, so more than half of all failure-category assignments move between two runs of the same thing. At a ~10% rate the binomial SE on 32 tasks is 5.3 points, so a difference below roughly 11 points, about 3.4 tasks, is not detectable.

**Quadrupling n does not buy stability of the resolved set.** Our two 129-task runs resolve 14 and 10 tasks, but only **7 resolve in both**; 10 of the 17 ever resolved did so in exactly one run. These are not an exact repeat, so some of that churn is the localiser change — but that change is itself inside the noise band, and either way, *which* tasks pass is close to half luck even at n=129, so per-task error analysis on one run is not a stable object.

This invalidates our own earlier reading, that four scaffold variants scoring exactly 3/32 showed scaffolding does not matter for E4B: they fall inside a band n=32 cannot resolve. What survives is the *direction* of the failure decomposition, not its precise shares.

### 4.2 Two bottlenecks, measured over calls rather than tasks

Right place/wrong patch is the largest band in every run (11–19 of 32; 62 of 129 at full scale): the agent reaches the gold file far more often than it fixes it, contradicting the premise we inherited from work on larger models, that search is the bottleneck for small agents.

**Gate 1, localisation.** The 100 tasks that read a gold file resolved at 13% and account for *all* 82 gold-file patches; the 29 that never read one resolved at 3% and produced none, so they are lost before an edit is attempted.

**Gate 2, edit application.** Over 409 edit calls in the run whose traces we retain, 192 of the 394 carrying a status failed — **48.7%**, independently replicating the 45% measured over 395 calls in an earlier run. It is not a read-before-edit problem: all 192 failures were on a file already read in that task. The reasons split two ways, and both are removed by construction if edits are addressed by line number instead of by matching a string — an intervention we built, and which failed for an unrelated reason (§4.4):

| failure reason | calls | share |
|---|---|---|
| `old_string not found` | 121 | 63.0% |
| `old_string not unique` | 68 | 35.4% |
| other | 3 | 1.5% |

Failure is flat in edit size below nine lines (45.7%, 42.7%, 43.8%) and rises to 60.3% above — a **threshold at long edits, not a gradient**, reversing what a single earlier run suggested and withdrawing the prompt rule we built on it. Separately, 19 of the 202 successful edits matched only after the harness unescaped the model's string, independently corroborating the escaping defect of §4.4.

The methodological point is sample size: `resolved` over 32 tasks can detect nothing (3 vs 6 gives p=0.25), but edit failure is measured over hundreds of calls, so a 45%→30% shift *is* testable there. Instrumenting tool-call outcomes buys power that task counts cannot, at no GPU cost.

### 4.3 Null results require manipulation checks

I4 asked for the shortest unique `old_string`, one line where possible. Outcome: edit failure 47%→49%, z=-0.31, **p=0.76**. The tempting conclusion is that shorter edits do not fail less. The manipulation check refutes that reading: edits over three lines went 52%→56%, z=-0.46, **p=0.65**, with the same 86 edit calls and the same median of 4 lines. The instruction did not change the behaviour it targeted, so the run tested whether E4B can be told to shorten its edits — it cannot — and says nothing about whether shorter edits fail less. Without that check we would have reported a wrong claim from a clean p-value. We treat it as a hard gate: **a null result on an outcome is not a measurement until the intervention is shown to have changed the behaviour it targeted.**

### 4.4 Seam failures: results tables that are wrong

Our localiser was validated offline on all 129 tasks at file hit@1/3/10 of 40.3/60.5/78.3%. Inside the harness it returned nothing, in every run, from the first:

| runs | calls reaching the script | "no matches" | indexed its own directory | real hits |
|---|---|---|---|---|
| v5, v6, v8, v9 — traces committed | 96 | 80 | 16 | 0 |
| v15, v16, v18 — findings log only | 141 | 122 | 19 | 0 |
| **total** | **237** | **202** | **35** | **0** |

The cause is one line: the skill resolved its root to `/workspace` if that existed and the current directory otherwise. But `/workspace` exists only inside the harness's own path resolution; a skill script is an ordinary subprocess, which sees each task's checkout at `/tmp/<sandbox-id>/workspace`. So the fallback fired and the localiser indexed *its own scripts directory*, and **our 2×2 retrieval ablation never tested retrieval:** its arms were indistinguishable (p=1.000) because they were the same arm.

**Repairing it produced our strongest result, and not the one we expected.** With a layered root resolver, 95 of 129 tasks obtained a real ranking — and it changed nothing: resolved 14→10 (p=0.344), gold-file contact 82→71 (p=0.080), both inside the noise floor. The reason is visible only in the arguments: the agent sent the literal example query from our own `SKILL.md` in **77 of 119 calls**, so one file was rank 1 for 44 of 48 fastapi tasks. Splitting the 95 tasks by query source:

| first query | tasks | hit@1 | hit@3 | hit@5 |
|---|---|---|---|---|
| copied from our documentation | 76 | 13.2% | 21.1% | 23.7% |
| written from the issue | 19 | 42.1% | 63.2% | 68.4% |

hit@3, own words against copied: z=3.60, **p=0.0003** (Figure 2). The 63.2% reproduces the 60.5% measured offline: the component was never the problem, and its offline score was achievable but never requested. Two caveats. The split is **observational, not randomised** — the agent may have written its own query on issues handing it good identifiers, so 63.2% is likely confounded upward, and the offline benchmark is what keeps the claim standing. Better retrieval also did not convert: resolved 6.6% for copied queries against 5.3% for self-written.

![Figure 2: with a query copied from the documentation the localiser reaches hit@3 of 21.1%; with a query written from the issue, 63.2%, matching the offline benchmark.](fig2_query_source.png)

The six defects, and what each would have been published as:

| defect | symptom | would have been reported as |
|---|---|---|
| skill root resolved to a path that exists only in the harness | 237 calls, 0 real hits | retrieval does not help this model |
| arguments arrived holding backslash-n where newlines belonged | 14 of 15 edits refused | line-addressed editing does not help |
| skill named `edit_lines`, not `edit-lines`, failed a frontmatter check | all 32 tasks dead, per-task error column **empty** | a capability collapse |
| harness wrapper file indexed as repository code | outranked every real file | a retrieval-quality finding |
| documentation's example query copied verbatim | hit@3 21.1% against 63.2% | the localiser is weak in-harness |
| `file_path` names the script to run, not the file to edit | 14 of 31 calls `SCRIPT_NOT_FOUND`; **0 of 31 wrote anything** | line-addressed editing does not help |

The last cancelled I7 outright: with `edit_file` removed and the skill uninvocable, the model fell back to rewriting whole files at 4–6× normal patch size, trading a per-call failure rate for near-certain whole-task failure. The parameter name invites the substitution it made, on 45% of calls, and more documentation is not the remedy — the defect below is what happens when documentation is made more concrete. **This was the third consecutive intervention defeated by its call shape rather than by its idea.**

Five of the six sit in the boundary between a component and its harness. The query defect does not: every path resolved, every call succeeded, and the skill ranked what it was asked to rank. Its defect is that **the offline benchmark fed the component an input the deployed system never produces** — 60.5% was measured on the raw problem statement, while the deployed agent sends a mean of 2.4 words. A benchmark is a claim about an input distribution as much as about a mechanism. Worse, it was *introduced by the fix for the previous defect*: the example call was added to stop malformed invocations, and a worked example is a strong enough prior for a 4B model to copy verbatim.

All six are invisible to a test of the component alone, and four produced a complete results table with zero harness errors. Our protocol is cheap: **assert on every tool's own output, not on task-level metrics** — each skill prints the root it resolved and the query it received, the build refuses to ship on a metadata mismatch, and analyses group calls by outcome code before any task metric is read. That catches five of six; the query defect needs one line more — **log the arguments your component receives in production and compare their distribution against the benchmark's inputs.** Both rules are call-level, which is what made I7 decidable at n=8: 31 calls with zero writes settles it, where 0 of 8 resolved would not.

### 4.5 Distillation: an arm we withdraw

Both LoRA arms degraded the agent sharply — I5 gave resolved 3→0 (p=0.250), patch production 28→6 (p=3.0e-06), gold-file contact 18→1 (p=1.5e-05) — and we **withdraw both**, because each ran against a prompt step telling the agent to write a reproduction script to `/tmp`, which `write_file` cannot do. In the I6 run that drove `write_file` to 54 of 56 failures and `edit_file` to **15 of 15**: where no edit can land, no patch can be produced, so these arms measured an unexecutable instruction, not an adapter. One hypothesis survives: wall time rose 115s→317s against a 300s cap, and training labels carry phase headers such as "EXPLORATION: Find Related Files", consistent with teaching a six-minute agent the habits of an agent with hours.

---

## 5. Related work

Deterministic search over parsed code has been argued to beat learned retrieval for issue localisation (LogicLoc, 2026), and terminal-only small agents trained with RL localise competitively (CodeScout, 2026). File-level hints raise pooled repair rates substantially (Loc2Repair, 2026), which motivated our localiser-first recipe — though that work uses E4B as a localiser *for* stronger models, the inverse of our setting. Cheaper explorers retain most of the quality of expensive ones (Cost-Effective Repository Exploration, 2026), the economic case for 4B agents and the source of our paired-statistics design; hop-distance task difficulty is characterised in LocAgent (2025), which we cite rather than claim. Two public efforts benchmark static retrieval on these tasks, one reporting 59 of 127 commits without released call graphs and one near-uniform code embeddings; we re-measured the latter at raw mean pairwise cosine 0.760–0.900, but soft-ZCA whitening (Soft-ZCA, 2024) reaches 0.007–0.012 in a second of CPU, so those embeddings are anisotropic and **repairable**, not broken.

Our contribution against this literature is twofold: offline localiser quality says nothing about in-harness behaviour unless the seam is instrumented, and an offline benchmark is valid only for the input distribution the deployed system actually produces — which, for a small model reading a worked example, is not the one the benchmark used. Noise-floor and manipulation-check results have the least prior coverage for small-model agent ablations, where single runs are common.

---

## 6. Limitations

**No positive result:** no intervention here improves the resolve rate; the levers our evidence favours are implemented and unit-tested but unmeasured. **I1 is now tested and null** (§4.4), but under a query distribution we have since changed, so it needs one more run before any retrieval claim. **I5 and I6 are withdrawn as confounded** (§4.5), not reported as negative results. **I7 was abandoned** after its skill proved uninvocable (§4.4); its idea is untested. **Underpowered arms:** everything except the anchor is n=32, which §4.1 shows detects only very large effects. **No exact n=129 repeat**, so our set-instability estimate conflates run-to-run noise with one configuration change. **One model, one harness, public tasks:** four repositories, with fastapi and rich holding 89% of tasks; generalisation to the private test repositories is untested. **Approximated compaction:** training windows are cut at the inference threshold, whereas the harness *summarises*.

---

## 7. Conclusion

A 4B agent in this harness resolves about 9% of tasks (6.3–13.5%), acts on 89%, and reaches the right file on 59%. Seven interventions failed to move that, and not one failed because its idea was wrong. Four defaults follow: repeat one configuration against itself before comparing any two; pair every outcome test with a manipulation check on the targeted behaviour; assert on each tool's own output, because a results table with zero harness errors is not evidence the agent did what you think; and log what your components are actually asked in production, because an offline benchmark is a claim about an input distribution, and a small model handed a worked example will copy it.

**Artifacts.** Per-task CSVs for every run; traces for the scaffold ablations and both 129-task runs; the localiser, its offline benchmark and the trace-audit scripts behind every call-level number here; the training-data converter; the figure script, which recomputes both figures and fails if they disagree with this text; and a findings log recording each correction with its date and the claim it replaced. The §4.2 tables and the §4.4 split reproduce with `python -I kaggle/audit_edits.py runs/v21/traces` and `python -I kaggle/split.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv`. One gap we flag rather than hide: four runs retain CSVs but not traces, because the evaluation kernel keeps only its latest output, so §4.4's second table row and the earlier 45% edit-failure figure rest on the findings log rather than on reproducible artifacts. Both have since been independently replicated from committed traces.
