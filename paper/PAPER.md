# What Actually Moves a 4B Coding Agent? A Noise Floor, Two Bottlenecks, and Five Bugs That Looked Like Results

**Subtitle:** A measurement-first study of Gemma 4 E4B as a repair agent: seven interventions, none that move the score, and validity checks that mattered more than the interventions.

---

## Abstract

Small open models are attractive as repair agents because they are cheap enough to attempt every issue, and a large literature proposes scaffolding — retrieval skills, procedural prompts, fixed pipelines, distillation — to close the gap to frontier models. We measured seven such interventions on Gemma 4 E4B in one fixed harness, on the 129 public dev tasks of the Gemma 4 Developer Agent benchmark. Two runs of 129 tasks resolve 14 and 10, pooling to **9.3% (24/258, Wilson 95% CI 6.3–13.5%)**, and nothing we did moved it, for reasons more about measurement than modelling.

Three results follow. **A noise floor:** identical configurations disagree on 3 of 32 tasks for `resolved`, 11 of 32 for gold-file contact and 17 of 32 for failure category, so at a ~10% rate an effect below roughly 11 points is undetectable at n=32 — the size used for most agent ablations, including four of our own. Even at n=129, our two runs share only 7 of the 17 tasks either ever resolved. **A manipulation-check requirement:** an edit-discipline prompt gave p=0.76 on edit failure while the behaviour it targeted moved at p=0.65, so that run tested instruction-following, not the hypothesis. **A class of validity failures in the seam between a component and its harness,** which yield complete, plausible, wrong results tables. Our BM25 localiser scores 60.5% file hit@3 offline, yet across 237 in-harness invocations spanning every live run it returned **zero** real repository hits, because the path it addressed does not exist inside a skill subprocess — so our 2×2 retrieval ablation compared two empty arms. Repairing it exposed a second, distinct failure: the agent sent the literal example query from our own documentation in 77 of 119 calls, giving in-harness hit@3 of **21.1% against 63.2%** for queries it wrote itself (p=0.0003). The component was never wrong; the offline benchmark had been feeding it an input the deployed agent never produces.

---

## 1. Introduction

A 4B model that can autonomously fix issues is useful out of proportion to its benchmark score, because it is cheap enough to attempt every issue rather than the triaged few. The Gemma 4 Developer Agent competition makes this concrete: a declarative agent specification is compiled into a tool-using loop and run against repository issues under a budget of about six minutes and 60 tool calls per task. We entered it with Gemma 4 E4B and a plan drawn from recent literature — a deterministic localiser, reproduce-then-verify, a fixed pipeline, and distillation from stronger agents.

None of the seven interventions moved the resolve rate, and the reasons separate into three kinds, only one of which is about the model. Some were **statistical**: we ran four scaffold variants at n=32 and read their equal scores as equivalence, until re-running one configuration against itself showed identical configurations disagreeing on more than half of all failure-category assignments. Some were **behavioural**: three prompt-level instructions measured as having no effect, and where we checked compliance there was none, so the experiment measured instruction-following rather than the mechanism. Some were failures of **integration**, which is why we think this generalises past one model and one harness: a component is validated offline, then runs inside a sandbox where its assumptions about paths, string escaping, metadata validation — and about the inputs it will be given — may silently not hold. All five of our validity defects produced output that looked like a result, and three would have entered this paper as findings about model capability.

Our contributions are a noise floor and power analysis with the minimum detectable effect in task counts (§4.1); a failure decomposition relocating the bottleneck from search to repair, with two gates measured over *tool calls* rather than tasks and therefore testable where `resolved` is not (§4.2); manipulation checks as a hard requirement (§4.3); a characterisation of seam failures, including an audit that invalidated our own retrieval ablation and a benchmark-input mismatch that survived fixing it (§4.4); and a distillation arm we withdraw as confounded, with the mechanism that confounded it (§4.5). No intervention here improves the resolve rate.

---

## 2. Setup

**Model and harness.** Gemma 4 E4B (`gemma-4-e4b-it-qat-w4a16-ct`), served with vLLM on NVIDIA L4, temperature 0.2. The submission is declarative: YAML compiled into Google ADK agents and executed by the `swegemma` harness, which supplies shell, file-read, edit, write, call-graph, status and submit tools, plus skills invoked through `run_skill_script`. Budget per task: 6 minutes and 60 tool calls, in an offline sandbox where command output caps at 5,000 characters and file reads at 150 lines. Context compacts every 15 events at a 14,336-token threshold, a number that matters in §3.1.

**Tasks.** 129 public dev tasks: fastapi 67, rich 48, requests 13, httpx 1. The distribution is unbalanced, so our fixed 32-task subset is a repo-proportional round robin, held constant so every comparison is paired. We never train on these tasks.

**Metrics and statistics.** `resolved` (hidden tests pass), *patch produced*, *gold-file contact* (the patch touches a file the reference patch touches), and a four-way band: resolved, right place/wrong patch, wrong place, no patch. We additionally instrument tool-call-level outcomes (§4.2). Comparisons are paired on identical task sets, using McNemar's exact two-sided test with discordant pair counts reported, two-proportion z-tests for call-level rates, and Wilson intervals.

---

## 3. Methods

We tested seven interventions: a BM25 localiser over `ast`-parsed definitions, supplied as a skill (**I1**); reproduce-first, a prompt step requiring the failing case be run before editing (**I2**); a fixed `SequentialAgent` pipeline of find → fix → check (**I3**); edit discipline, a prompt asking for the shortest unique `old_string` and forbidding retyping from memory (**I4**); a LoRA distilled from the 545 densest trajectory windows (**I5**); the same stratified by action type over 900 windows (**I6**); and `edit-lines`, a skill that replaces edits by line number so no existing text need be reproduced (**I7**).

### 3.1 Training data, and a selection bias with a measurable signature

Public agent trajectories (34,269 rows, CC BY 4.0, generated by a larger model on permissive repositories) were converted to this harness's tool vocabulary, giving 2,806 windows / 25.0M tokens / 473 repositories with zero dev-repository leaks. Whole trajectories do not fit (median 44,336 tokens against a 32,768 ceiling), but length was only the symptom: the harness compacts at 14,336 tokens, so the agent is *never* shown a 44k history and whole-trajectory training would have fit a context that cannot occur at test time. We cut each trajectory into (recent history → next action) windows sized to that threshold, and reweighted edits from the natural 5% of target actions to 35% of tokens.

I5 then chose the 545 *densest* windows, maximising supervised characters per token paid. Density is supervised-characters over total-tokens and assistant prose dominates the numerator, so selecting for density selects for chatty, exploratory windows: median assistant prose per supervised turn is **743 characters for densest-in-class against 105 for the population**. I6 stratifies by action, which fixes the action mix but *not* this prose-length bias, because it still ranked by density inside each class — the deeper confound, and one we did not notice until after both adapters were trained.

---

## 4. Results

**Anchor.** No adapter, corrected prompt, all 129 tasks, run twice: **resolved 14 and 10, pooling to 24/258 = 9.3% (Wilson 95% CI 6.3–13.5%)**; patch produced 89.5%, gold-file contact 59.3%, harness errors 0 (Figure 1). The two runs differ only in whether the localiser functioned (§4.4), a difference inside the noise floor (McNemar p=0.344), so we pool them and report both. The n=32 estimate they replace was 9.4% (CI 3.2–24.2%): eight times the tasks left the point estimate alone and halved the interval. The agent almost always *acts* (89%), reaches the right file around three fifths of the time, and converts that to a passing patch about one time in six.

![Figure 1: in both runs of 129 tasks the agent produces a patch about 89% of the time, reaches a gold file 55-64% of the time, and resolves 8-11%.](fig1_funnel.png)

### 4.1 The noise floor, and what it invalidates

Two runs of the identical fixed-pipeline configuration, same tasks, same sampling:

| | run 1 | run 2 |
|---|---|---|
| resolved | 3/32 | 4/32 |
| gold-file contact | 19 | 14 |
| right place, wrong patch | 17 | 11 |
| no patch | 4 | 10 |

Identical configurations disagree on **3 of 32** tasks for `resolved`, **11 of 32** for gold-file contact and **17 of 32** for failure band: more than half of all failure-category assignments move between two runs of the same thing. An independent accidental replicate — a prompt fix that proved inert, making two runs equivalent — gives 0 of 32 discordant on `resolved` and 8 of 32 flipping on patch production while totals landed identically at 28.

Pooled over five 32-task runs, `resolved` is 3.2 (sd 0.45) and gold-file contact 18.2 (sd 2.59). At a ~10% rate the binomial SE on 32 tasks is 5.3 points, so a difference below roughly 11 points — about 3.4 tasks — is not detectable. Only five distinct tasks were ever resolved at n=32: two solve every time, one four times in five, and two exactly once each, making those two coin flips rather than capabilities.

**Quadrupling n does not buy stability of the resolved set.** Our two 129-task runs resolve 14 and 10 tasks, but only **7 tasks resolve in both**; 10 of the 17 ever resolved did so in exactly one run. These two runs are not an exact repeat, so part of that churn is the localiser change — but that change is itself inside the noise band, and the implication holds either way: at this resolve rate, *which* tasks pass is close to half luck even at n=129, so per-task error analysis on a single run is not a stable object. A true n=129 repeat has not been run and is the cheapest thing we would do next.

This invalidates our own earlier reading that four scaffold variants scoring exactly 3/32 showed scaffolding does not matter for E4B. The correct statement is that four variants and one exact repeat fall inside a band we cannot resolve at n=32, and the stability of the resolved *set* was luck. What survives is the *direction* of the failure decomposition; the precise shares do not.

### 4.2 Two bottlenecks, measured over calls rather than tasks

Right place/wrong patch is the largest band in every run (11–19 of 32; 62 of 129 at full scale): the agent reaches the gold file far more often than it fixes it. This contradicts the premise we started from, inherited from work on larger models, that search is the bottleneck for small agents.

**Gate 1, localisation.** Of 129 tasks, the 100 that successfully read a gold file resolved at 13% and account for *all* 82 gold-file patches, while the 29 that never read one resolved at 3% and produced none, so 29 of 129 tasks are lost before an edit is attempted.

**Gate 2, edit application.** Over 409 edit calls in the run whose traces we retain, 192 of the 394 carrying a status failed — **48.7%**, independently replicating the 45% measured over 395 calls in the earlier run. Two runs, two trace sets, the same answer: roughly half of this agent's edits do not apply. It is not a read-before-edit problem: all 192 failures were on a file already read in that task. The reasons split two ways, and both vanish under line-addressed editing:

| failure reason | calls | share |
|---|---|---|
| `old_string not found` | 121 | 63.0% |
| `old_string not unique` | 68 | 35.4% |
| other | 3 | 1.5% |

**A correction we owe the earlier draft.** We previously reported edit failure rising monotonically with edit size, 32% at one line to 67% at 11+. It does not replicate. In the retained traces the first three size bands are flat within three points (45.7%, 42.7%, 43.8%) and only edits of 9+ lines are elevated, at 60.3%. The defensible claim is a **threshold at long edits, not a gradient**: short edits are not safer than medium ones, and the prompt rule we built on the gradient reading — keep `old_string` to one line — has no support. Separately, 19 of the 202 successful edits matched only after the harness unescaped the model's string, which corroborates the escaping defect of §4.4 from an independent direction.

The methodological point is sample size. `resolved` over 32 tasks can detect nothing (3 vs 6 gives McNemar p=0.25), but edit failure is measured over hundreds of calls, so a 45%→30% shift *is* testable at n=32. Instrumenting tool-call outcomes buys power that task counts cannot, at no GPU cost.

### 4.3 Null results require manipulation checks

I4 asked for the shortest unique `old_string`, one line where possible. Outcome: edit failure 47%→49%, z=-0.31, **p=0.76**. The tempting conclusion is that shorter edits do not fail less. The manipulation check refutes that reading: edits over three lines went 52%→56%, z=-0.46, **p=0.65**, with the same 86 edit calls and the same median of 4 lines. The instruction did not change the behaviour it targeted, so the run tested whether E4B can be told to shorten its edits — it cannot — and says nothing about whether shorter edits fail less. Without that check we would have reported a wrong claim from a clean p-value. We treat it as a hard gate: **a null result on an outcome is not a measurement until the intervention is shown to have changed the behaviour it targeted.**

### 4.4 Seam failures: results tables that are wrong

Our localiser was validated offline on all 129 tasks: file hit@1/3/10 of 40.3/60.5/78.3%, reproducible on CPU in about 0.1s per task. Inside the harness it returned nothing, in every run, from the first:

| runs | calls reaching the script | "no matches" | indexed its own directory | real hits |
|---|---|---|---|---|
| v5, v6, v8, v9 — traces committed | 96 | 80 | 16 | 0 |
| v15, v16, v18 — findings log only | 141 | 122 | 19 | 0 |
| **total** | **237** | **202** | **35** | **0** |

The cause is one line: the skill resolved its search root to `/workspace` if that directory existed and the current directory otherwise. The prompt and every harness tool speak of `/workspace`, but that path exists only inside the harness's own resolution — a skill script is an ordinary subprocess and sees the real filesystem, where the checkout lives at `/tmp/<sandbox-id>/workspace`, one sandbox per task. So the fallback fired and the localiser indexed *its own scripts directory*: 35 of 237 calls ranked the localiser's own source top, at score 1.0. In the four runs we can still audit, a further 22 calls never reached the script at all, failing on a malformed invocation. **The consequence is severe: our 2×2 retrieval ablation never tested retrieval.** The two arms were indistinguishable (McNemar p=1.000) because they were the same arm — an inert localiser against no localiser.

**Repairing it produced the paper's strongest result, and it is not the one we expected.** With a layered root resolver the localiser works: 95 of 129 tasks obtained a real ranking, against zero in 237 prior calls. It changed nothing. Paired on the same 129 tasks, resolved went 14→10 (p=0.344) and gold-file contact 82→71 (p=0.080) — both inside the noise floor, so this is *not* evidence that localisation hurts, but it is plainly not the gain the fix was for. The reason is visible only in the arguments: the agent sent the literal example query from our own `SKILL.md` in **77 of 119 calls**, so one file was returned as rank 1 for 44 of 48 fastapi tasks. Splitting the 95 tasks by where the query came from:

| first query | tasks | hit@1 | hit@3 | hit@5 |
|---|---|---|---|---|
| copied from our documentation | 76 | 13.2% | 21.1% | 23.7% |
| written from the issue | 19 | 42.1% | 63.2% | 68.4% |

hit@3, own words against copied: two-proportion z=3.60, **p=0.0003** (Figure 2). The 63.2% reproduces the 60.5% the offline benchmark measured on all 129 tasks, so the component was never the problem: the offline number was achievable and simply never requested. Two honesty notes. The split is **observational, not randomised** — the agent may have written its own query precisely on issues that handed it good identifiers, so 63.2% is likely confounded upward; the offline benchmark, measured on all 129 tasks with no selection, is the independent corroboration that keeps the claim standing. And better retrieval still did not convert: resolved was 6.6% for copied queries against 5.3% for self-written ones. Localisation gates the repair gate but does not open it.

![Figure 2: with a query copied from the documentation the localiser reaches hit@3 of 21.1%; with a query written from the issue, 63.2%, matching the offline benchmark.](fig2_query_source.png)

**This is a different failure class, and a worse one.** The path bug, two others of its kind — a skill refusing 14 of 15 edits because the argument arrived holding the characters backslash-n where newlines belonged, and a skill named `edit_lines` rather than `edit-lines` failing a frontmatter check and killing all 32 tasks with an **empty per-task error column** — and a harness wrapper file that outranked every real file in the repository, are all defects in the boundary between a component and its harness. The query defect is not. Every path resolved, every call succeeded, and the skill ranked exactly what it was asked to rank. The defect is that **the offline benchmark fed the component an input the deployed system never produces**: 60.5% was measured on the raw problem statement, while the deployed agent sends a mean of 2.4 words. A benchmark is a claim about an input distribution as much as about a mechanism. Worse, this defect was *introduced by the fix for the previous one* — the concrete example call was added to stop malformed invocations, and a worked example turns out to be a strong enough prior for a 4B model to be copied verbatim. The example string was present from our first commit, inert for as long as the localiser was broken, and became binding the moment it worked.

All five defects share a shape: each is invisible to a test of the component alone, and four produced a complete results table with zero harness errors and plausible per-task variation. The path bug would have been published as "line-addressed editing does not help this model", on 7/32 patch production against a 28/32 baseline. Our protocol is cheap and general: **assert on every tool's own output, not on task-level metrics** — each skill now prints the root it resolved and the query it received, the build step refuses to ship on a metadata mismatch, and every analysis groups tool calls by outcome code before any task metric is read. For the fifth defect that rule is not enough, and the addition is one line: **log the arguments your component receives in production and compare their distribution against the benchmark's inputs.** Four of the five would have been caught by the first rule; only the last needs the second.

### 4.5 Distillation: an arm we withdraw

I5 trained to convergence on 3.67M tokens (545 windows, 68 steps, loss 3.29→0.67), with `lora_B` max absolute 0.0031 confirming training moved the weights, and serving verified separately by a zero-initialised no-op adapter that landed exactly on the pooled no-adapter mean. Against the no-adapter baseline on the same 32 tasks it produced resolved 3→0 (p=0.250), patch production 28→6 (p=3.0e-06) and gold-file contact 18→1 (p=1.5e-05), with mean wall time rising from 115s to 317s against a 300s cap.

**We withdraw this as a result about distillation.** Both adapter evaluations ran against a prompt step instructing the agent to write a reproduction script to `/tmp`, which the harness's `write_file` cannot do; in the I6 run that drove `write_file` to 54 of 56 failures and `edit_file` to **15 of 15**. A run in which no edit can land cannot produce a patch, so what those arms measured is an unexecutable instruction, not the adapter. The adapter has never been evaluated under a scaffold whose tools work. What survives is narrower and still useful: the *mechanism* visible in the traces — budget overrun, 317s against a 300s cap, tool calls 15→28 — together with decoded training labels containing phase headers such as "EXPLORATION: Find Related Files", is consistent with having taught a six-minute agent the habits of an agent with hours, and zero malformed tool calls anywhere show distillation achieved its stated first goal of tool-call syntax, which was not what mattered. Whether naive distillation harms a small repair agent remains open here.

---

## 5. Related work

Deterministic search over parsed code has been argued to beat learned retrieval for issue localisation (LogicLoc, 2026), and terminal-only small agents trained with RL localise competitively (CodeScout, 2026). File-level hints raise pooled repair rates substantially (Loc2Repair, 2026), which motivated our localiser-first recipe; that work uses E4B as a localiser for stronger models, the inverse of our setting. Cheaper explorers retain most of the quality of expensive ones at far lower cost (Cost-Effective Repository Exploration, 2026), the economic case for 4B agents and the source of our paired-statistics design; hop-distance task difficulty is characterised in LocAgent (2025), which we cite rather than claim.

Two public efforts benchmark static retrieval on these tasks, one reporting 59 of 127 task commits without released call graphs and one reporting near-uniform code embeddings. We re-measured the latter: raw mean pairwise cosine 0.760–0.900 confirms severe anisotropy, but soft-ZCA whitening (Soft-ZCA, 2024) reaches 0.007–0.012 in a second of CPU, so the embeddings are anisotropic and **repairable**, not broken.

Our contribution against this literature is twofold: offline localiser quality says nothing about in-harness behaviour unless the seam is instrumented, and an offline benchmark is only valid for the input distribution the deployed system actually produces — which, for a small model reading a worked example, is not the distribution the benchmark used. On methodology, our noise-floor and manipulation-check results have the least prior coverage for small-model agent ablations, where single runs without a same-configuration repeat are common.

---

## 6. Limitations

**No positive result:** no intervention here improves the resolve rate; the levers our evidence favours are implemented and unit-tested but unmeasured end-to-end. **I1 is now tested and null** (§4.4), but under a query distribution we have since changed, so it needs one more run before any retrieval claim. **I5 and I6 are withdrawn as confounded** (§4.5), not reported as negative results. **I7 is unmeasured**, its two attempts void. **Underpowered arms:** everything except the anchor is n=32, which §4.1 shows detects only very large effects; we report discordant counts throughout. **No exact n=129 repeat**, so our set-instability estimate conflates run-to-run noise with one configuration change. **One model, one harness, public tasks:** E4B at temperature 0.2 on four repositories, with fastapi and rich holding 89% of tasks; generalisation to the private test repositories is untested. **Approximated compaction:** training windows are cut at the inference threshold, whereas the harness *summarises*.

---

## 7. Conclusion

A 4B agent in this harness resolves about 9% of tasks (6.3–13.5%), acts on 89%, and reaches the right file on 59%. Seven interventions failed to move that, and the instructive part is the distribution of reasons: one was swamped by noise we had not measured, three were ignored by the model, two are withdrawn because the scaffold they ran under could not execute an instruction they depended on, and one was never tested at all because a component silently failed inside its sandbox for 237 consecutive invocations — and then, once repaired, was asked the wrong question in 77 of 119 calls.

We therefore recommend four defaults for small-model agent work: repeat one configuration against itself before comparing any two; pair every outcome test with a manipulation check on the targeted behaviour; assert on each tool's own output, because a results table with zero harness errors is not evidence that the agent did what you think it did; and log what your components are actually asked in production, because an offline benchmark is a claim about an input distribution, and a small model handed a worked example will copy it.

**Artifacts.** Per-task CSVs for every run; full per-task traces for the scaffold ablations and for both 129-task runs; the localiser, its offline benchmark and the trace-audit scripts behind every call-level number here; the training-data converter with unit tests; the notebook builders; the figure script, which recomputes both figures from the CSVs and traces and fails if they disagree with this text; and a findings log recording each correction with its date and the claim it replaced. The call-level tables in §4.2 and the query-source split in §4.4 reproduce with `python -I kaggle/audit_edits.py runs/v21/traces` and `python -I kaggle/split.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv`. One gap we flag rather than hide: four runs (v15, v16, v18, v19) retain per-task CSVs but not traces, because the evaluation kernel keeps only its latest output and these were not downloaded in time, so the second row of §4.4's audit table and the earlier 45% edit-failure figure stand as recorded in the findings log rather than as reproducible artifacts. Both have since been independently replicated from traces that are committed.
