# What Actually Moves a 4B Coding Agent? A Noise Floor, Two Bottlenecks, and Six Bugs That Looked Like Results

**Subtitle:** A measurement-first study of Gemma 4 E4B as a repair agent: seven interventions, none that move the score, and the validity checks that mattered more.

---

## Abstract

Small open models are attractive as repair agents because they are cheap enough to attempt every issue, and a large literature proposes scaffolding — retrieval skills, procedural prompts, fixed pipelines, distillation — to close the gap to frontier models. We measured seven such interventions on Gemma 4 E4B in one fixed harness, on the 129 public dev tasks of the Gemma 4 Developer Agent benchmark. Two runs resolve 14 and 10 tasks, pooling to **9.3% (24/258, Wilson 95% CI 6.3–13.5%)**; none of the seven moved it, for reasons more about measurement than modelling.

**A noise floor:** identical configurations disagree on 3 of 32 tasks for `resolved` and 17 of 32 for failure category, so at a ~10% rate an effect below roughly 11 points is undetectable at n=32 — the size used for most agent ablations, ours included. **A manipulation-check requirement:** an edit-discipline prompt gave p=0.76 on edit failure while the behaviour it targeted moved at p=0.65, so it tested instruction-following, not the hypothesis. **Six validity failures between a component and its harness,** each yielding a complete, plausible, wrong results table. Our BM25 localiser scores 60.5% file hit@3 offline yet returned **zero** real repository hits in 237 in-harness invocations, because the path it addressed does not exist inside a skill subprocess, so our 2×2 retrieval ablation compared two empty arms. Repairing it exposed a second defect: the agent sent our own documentation's example query in 77 of 119 calls, giving hit@3 of **21.1% against 63.2%** for queries it wrote itself (p=0.0003) — the benchmark had been feeding it an input the deployed agent never produces.

---

## 1. Introduction

A 4B model that can autonomously fix issues is useful out of proportion to its benchmark score. The Gemma 4 Developer Agent competition makes this concrete: a declarative agent specification is compiled into a tool-using loop and run against repository issues under about six minutes and 60 tool calls per task. We entered with Gemma 4 E4B and a plan drawn from recent literature — a deterministic localiser, reproduce-then-verify, a fixed pipeline, and distillation.

None of the seven moved the resolve rate, and the reasons separate into three kinds, only one of which is about the model: **statistical**, where effects were smaller than a noise floor we had not measured; **behavioural**, where the model ignored a prompt instruction; and **integration**, where a component validated offline runs in a sandbox where its assumptions about paths, escaping, metadata and its own inputs silently do not hold. The third kind is why we think this generalises past one model and one harness: all six of our validity defects produced output that looked like a result.

We contribute a noise floor with the minimum detectable effect in task counts (§4.1); a failure decomposition relocating the bottleneck from search to repair, measured over *tool calls* and so testable where `resolved` is not (§4.2); manipulation checks as a hard requirement (§4.3); and a characterisation of seam failures (§4.4).

---

## 2. Setup

**Model and harness.** Gemma 4 E4B (`gemma-4-e4b-it-qat-w4a16-ct`), served with vLLM on NVIDIA L4 at temperature 0.2. The submission is declarative: YAML compiled into Google ADK agents and run by the `swegemma` harness, with shell, file, edit, call-graph and submit tools plus skills invoked via `run_skill_script`. Budget per task: 6 minutes and 60 tool calls, in an offline sandbox, with context compaction every 15 events at 14,336 tokens.

**Tasks.** 129 public dev tasks: fastapi 67, rich 48, requests 13, httpx 1. The distribution is unbalanced, so our 32-task subset is a repo-proportional round robin, fixed across runs. We never train on these tasks.

**Metrics.** `resolved` (hidden tests pass), *patch produced*, *gold-file contact* (the patch touches a file the reference patch touches), and a four-way band: resolved, right place/wrong patch, wrong place, no patch. We additionally instrument tool-call outcomes (§4.2). Comparisons are paired on identical task sets, using McNemar's exact two-sided test with discordant counts reported, two-proportion z-tests for call-level rates, and Wilson intervals.

---

## 3. Methods

We tested seven interventions: a BM25 localiser over `ast`-parsed definitions, supplied as a skill (**I1**); reproduce-first, a prompt step requiring the failing case be run before editing (**I2**); a fixed `SequentialAgent` pipeline of find → fix → check (**I3**); edit discipline, a prompt asking for the shortest unique `old_string` (**I4**); a LoRA distilled from the 545 densest trajectory windows (**I5**); the same stratified by action over 900 windows (**I6**); and `edit-lines`, a skill replacing edits by line number so no existing text need be reproduced (**I7**).

For I5 and I6, public agent trajectories (34,269 rows, CC BY 4.0, from a larger model) were converted to this harness's tool vocabulary, giving 2,806 windows over 473 repositories and no dev-repository leaks, each cut at the harness's 14,336-token compaction threshold rather than trained whole. Selecting the *densest* windows selects for chatty, exploratory ones — **743 characters of assistant prose per supervised turn against 105 for the population** — a bias I6's action stratification did not remove.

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

The totals hide the churn: the runs disagree on **3 of 32** tasks for `resolved`, **11 of 32** for gold-file contact and **17 of 32** for failure band, so more than half of all failure-category assignments move between two runs of the same thing. At a ~10% rate the binomial SE on 32 tasks is 5.3 points, so a difference below 11 points is undetectable.

**Quadrupling n does not buy stability of the resolved set.** Our two 129-task runs resolve 14 and 10 tasks, but only **7 resolve in both**; 10 of the 17 ever resolved did so in exactly one run. These are not an exact repeat, so some churn is the localiser change — itself inside the noise band. Either way, *which* tasks pass is near half luck at n=129, so per-task error analysis on one run is not stable.

This invalidates our own earlier reading that four scaffold variants scoring 3/32 showed scaffolding does not matter for E4B: they fall inside a band n=32 cannot resolve. What survives is the *direction* of the failure decomposition, not its shares.

### 4.2 Two bottlenecks, measured over calls rather than tasks

Right place/wrong patch is the largest band in every run (11–19 of 32; 62 of 129 at full scale): the agent reaches the gold file far more often than it fixes it, against the premise we inherited from larger models that search is the bottleneck.

**Gate 1, localisation.** The 100 tasks that read a gold file resolved at 13% and account for *all* 82 gold-file patches; the other 29 resolved at 3%.

**Gate 2, edit application.** Of 409 edit calls, 192 of the 394 with a status failed — **48.7%**, replicating the 45% over 395 calls in an earlier run. All 192 were on a file already read in that task, so it is not a read-before-edit problem. Both modes vanish if edits are addressed by line number — an intervention we built, which failed for an unrelated reason (§4.4):

| `old_string` size | calls | fail | `not found` | `not unique` |
|---|---|---|---|---|
| 1 line | 125 | 51.2% | 20.0% | **30.4%** |
| 2-3 lines | 96 | 42.7% | 31.2% | 9.4% |
| 4-8 lines | 105 | 43.8% | 32.4% | 11.4% |
| 9+ lines | 68 | 60.3% | **47.1%** | 13.2% |

Failure is **U-shaped in edit size**: one line is often not unique, a long one cannot be reproduced exactly. The safest edit is 2–8 lines, so the rule we shipped — keep `old_string` to one line — was not merely unsupported but counterproductive. An earlier draft reported a monotonic 32→67% gradient, from one run and a denominator that included statusless calls.

The methodological point is sample size: `resolved` over 32 tasks can detect nothing (3 vs 6 gives p=0.25), while edit failure over hundreds of calls can — power task counts cannot buy, at no GPU cost.

**Our own instruction discarded the verification signal.** 114 of 129 tasks ran a test command (88.4%). **40 saw a genuinely failing test, and 32 of those submitted without editing again** — not for want of budget: all 32 had 15+ of their 60 tool calls unspent, median 10 used. About a third cite our own instruction: step 7 read "Always submit, even if unsure", step 6 ended "Ignore failures your change did not cause". We wrote both: a 4B model follows an instruction literally, including one its authors did not think through. **Our first count was 72 and 62**, because the pattern detecting a failing test also matched the harness's own `"status": "error"` envelope — including 33 runs where pytest collected **zero tests**. It survived two reviews before anyone read what it matched — the §4.4 failure again. Three limits: those are *stated* reasons, not verified causes; it measures our prompt, not the model, since this run told the agent to ignore failures; and 0 of 8 spontaneous retries resolved, so a repair loop is absent and cheap, not demonstrated.

The band splits further. Of the 62 right-place-wrong-patch tasks, 17 saw red and submitted, 21 ran a test that **passed** and still failed the hidden tests, **20 got no verification signal at all** (14 whose test command collected nothing, 6 that never ran one) and 4 retried. Only the first is addressable by handling feedback differently; the second is test *selection*.

### 4.3 Null results require manipulation checks

I4 asked for the shortest unique `old_string`, one line where possible. Outcome: edit failure 47%→49%, z=-0.31, **p=0.76**. The tempting conclusion is that shorter edits do not fail less. The manipulation check refutes that reading: edits over three lines went 52%→56%, z=-0.46, **p=0.65**, with the same 86 edit calls and the same median of 4 lines. The instruction did not change the behaviour it targeted, so the run tested whether E4B can be told to shorten its edits — it cannot — and says nothing about whether shorter edits fail less. Without that check we would have reported a wrong claim from a clean p-value. We treat it as a hard gate: **a null result on an outcome is not a measurement until the intervention is shown to have changed the behaviour it targeted.**

### 4.4 Seam failures: results tables that are wrong

Our localiser was validated offline on all 129 tasks at file hit@1/3 of 40.3/60.5%. Inside the harness it returned nothing, in every run, from the first:

| runs | calls reaching the script | "no matches" | indexed its own directory | real hits |
|---|---|---|---|---|
| v5, v6, v8, v9 — traces committed | 96 | 80 | 16 | 0 |
| v15, v16, v18 — findings log only | 141 | 122 | 19 | 0 |
| **total** | **237** | **202** | **35** | **0** |

The cause is one line: the skill's root resolved to `/workspace` when that existed and the current directory otherwise — but `/workspace` exists only inside the harness's own path resolution, so the fallback fired and the localiser indexed *its own scripts directory*. **Our 2×2 retrieval ablation never tested retrieval:** its arms were indistinguishable (p=1.000) because they were the same arm.

**Repairing it produced our strongest result, and not the expected one.** With a layered root resolver, 95 of 129 tasks obtained a real ranking — and it changed nothing: resolved 14→10 (p=0.344), gold-file contact 82→71 (p=0.080), both inside the noise floor. The reason is in the arguments: the agent sent the example query from our own `SKILL.md` in **77 of 119 calls**, making one file rank 1 for 44 of 48 fastapi tasks. Splitting the 95 tasks by query source:

| first query | tasks | hit@1 | hit@3 | hit@5 |
|---|---|---|---|---|
| copied from our documentation | 76 | 13.2% | 21.1% | 23.7% |
| written from the issue | 19 | 42.1% | 63.2% | 68.4% |

hit@3, own words against copied: z=3.60, **p=0.0003** (Figure 2). The 63.2% reproduces the 60.5% measured offline: the component was never the problem, and its offline score was achievable but never requested. The split is **observational, not randomised** — the agent may have written its own query on issues handing it good identifiers, so 63.2% is likely confounded upward, and the offline benchmark is what keeps the claim standing. Better retrieval also did not convert: resolved 6.6% for copied queries against 5.3% for self-written.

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

The last cancelled I7 outright: with `edit_file` removed and the skill uninvocable, the model fell back to rewriting whole files at 4–6× normal patch size. **This was the third consecutive intervention defeated by its call shape rather than by its idea.**

Five of the six sit in the boundary between a component and its harness. The query defect does not: every path resolved and the skill ranked what it was asked to rank. Its defect is that **the offline benchmark fed the component an input the deployed system never produces** — 60.5% was measured on the raw problem statement, while the deployed agent sends 2.4 words. Worse, it was *introduced by the fix for the previous defect*: the example was added to stop malformed invocations, and a worked example is a strong enough prior for a 4B model to copy verbatim.

All six are invisible to a test of the component alone, and four produced complete results tables with no harness errors. The protocol is cheap: **assert on every tool's own output, not on task-level metrics**, which catches five of the six, and for the last, **log the arguments your component receives in production and compare their distribution against the benchmark's inputs.**

### 4.5 Distillation, and a manipulation check that worked

Our first two LoRA evaluations are void: both ran against a prompt step telling the agent to write to `/tmp`, which `write_file` cannot do, driving `edit_file` to 15 of 15 failures. They measured an unexecutable instruction, not an adapter. Re-evaluated under the corrected prompt, paired on 8 tasks, it reads cleanly. The check fires: median assistant prose per turn **1,200 characters against 637**, seconds per task 187 against 84, and tool calls per task **down**, 5.8 against 8.4 — budget spent on narration instead of actions, which is §3's training-set prose bias (743 against 105) surfacing as behaviour. The outcome follows: **patch production 0/8 against 8/8, McNemar exact p=0.0078**. At n=8 resolve is unmeasurable, but complete separation is significant by itself. This is §4.3's rule in the other direction — the intervention moved what it targeted, so its outcome is interpretable.

---

## 5. Related work

Deterministic search over parsed code is argued to beat learned retrieval for localisation (LogicLoc, 2026), and terminal-only small agents trained with RL localise competitively (CodeScout, 2026). File-level hints raise pooled repair rates substantially (Loc2Repair, 2026), motivating our localiser-first recipe — though that work uses E4B as a localiser *for* stronger models, the inverse of our setting. Cheaper explorers retain most of the quality of expensive ones (Cost-Effective Repository Exploration, 2026), the source of our paired-statistics design; hop-distance difficulty is characterised in LocAgent (2025), which we cite rather than claim. Two public efforts benchmark static retrieval on these tasks, one reporting 59 of 127 commits without released call graphs and one near-uniform code embeddings, which we re-measured as anisotropic but **repairable** by soft-ZCA whitening (Soft-ZCA, 2024). Concurrent entries report a context-saturation threshold above which code slicing pays, and a large gain from test feedback; our gold files sit mostly above that threshold (median 966 lines) and retrieval still did not pay, while the feedback channel was already present in 88.4% of our tasks.

Our contribution against this literature is twofold: offline localiser quality says nothing about in-harness behaviour unless the seam is instrumented, and an offline benchmark is valid only for the input distribution the deployed system actually produces — which, for a small model reading a worked example, is not the one the benchmark used.

---

## 6. Limitations

**No positive result:** no intervention here improves the resolve rate. **I1 is tested and null** (§4.4), but under a query distribution we have since changed, so it needs one more run before any retrieval claim. **The adapter's n=8 re-evaluation cannot measure resolve** (§4.5), only patch production. **I7 was abandoned** after its skill proved uninvocable; its idea is untested. **Underpowered arms:** everything except the anchor is n=32, which §4.1 shows detects only very large effects. **No exact n=129 repeat**, so our set-instability estimate conflates run-to-run noise with one configuration change. **One model, one harness, public tasks:** four repositories, fastapi and rich holding 89% of them; generalisation to the private test set is untested.

---

## 7. Conclusion

A 4B agent here resolves about 9% of tasks (6.3–13.5%), acts on 89% and reaches the right file on 59%. Seven interventions failed to move that, none because its idea was wrong. Twice the cause was our own prose: an example query the model copied verbatim, and an instruction to submit regardless, obeyed on a red test. Four defaults follow: repeat one configuration against itself before comparing any two; pair every outcome test with a manipulation check; assert on each tool's own output, because a results table with no harness errors is not evidence the agent did what you think; and log what your components are actually asked in production, because a small model handed a worked example will copy it.

**Artifacts.** Per-task CSVs for every run; traces for the scaffold ablations and both 129-task runs; the localiser, its offline benchmark and the audit scripts behind every call-level number here; the figure script, which fails if the figures disagree with this text; and a findings log recording each correction and the claim it replaced. Every call-level number in §4.2 and §4.4 reproduces from the committed traces with one of those scripts, e.g. `python -I kaggle/audit_edits.py runs/v21/traces`. Two gaps we flag rather than hide. Four runs retain per-task CSVs but not traces, because the evaluation kernel keeps only its latest output, so §4.4's second table row rests on the findings log; it has since been replicated from traces we keep. And what we publish is per-call tables rather than raw traces, because the traces embed 629 KB of verbatim task text the competition's data rules forbid redistributing. **A reader can recompute every table here, but cannot derive a new claim from the raw transcripts.** That is weaker than full artifact release, for a rule we chose to respect.
