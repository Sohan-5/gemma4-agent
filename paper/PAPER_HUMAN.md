# Plausible, Complete, and Wrong

**Subtitle:** Six measurement failures in a 4B coding agent, the protocol that caught the seventh before it cost us a run, and a noise floor that invalidated four of our own experiments.

---

## Abstract

We spent six weeks trying to make Gemma 4 E4B fix software issues on its own, on the 129 public tasks of the Gemma 4 Developer Agent benchmark. We tried seven things: a deterministic localiser, reproduce-before-you-edit, a fixed find-fix-check pipeline, an edit-discipline rule, two distilled LoRA adapters, and line-addressed editing. Three runs of one configuration resolve 14, 10 and 10, pooling to **8.8% (34/387, Wilson 95% CI 6.4–12.0%)**. Nothing moved that number, and almost every failure was a measurement failure rather than a modelling one.

Our localiser scores **60.5% file hit@3** offline. Inside the harness it returned **zero** real results across **237 consecutive calls**, because the directory it searched does not exist inside a skill subprocess — so our 2×2 retrieval ablation compared two identical empty arms. We fixed it and it still did not help: the agent was sending the **example query from our own documentation** in 77 of 119 calls. Six such defects, each yielding a complete, plausible, wrong results table; as a detector with pre-registered predictions they are **77% predictable on runs nobody had examined**.

Fixing the query took in-harness hit@3 from **~30% to 70.0%**, replicated across two baselines — and **no outcome moved detectably**, which is the clearest evidence we have that localisation was never the binding constraint. An exact 129-task repeat explains why we nearly claimed otherwise: two runs of one configuration differ on gold-file contact at **p=0.043**, a noise floor that swallows the intervention.

---

## 1. Introduction

A 4B model that fixes issues by itself is worth more than its benchmark score suggests, because it is cheap enough to attempt every issue instead of the few a human triages. The Gemma 4 Developer Agent competition makes that concrete: you submit a YAML description of an agent, and it gets six minutes and 60 tool calls per issue.

We entered with Gemma 4 E4B and a reading list: deterministic search beats learned retrieval, file hints lift repair rates, reproduce-then-verify helps, distillation teaches format first. We implemented all of it. Nothing worked, and we were wrong about why three times before being right once.

The reasons sort into three kinds, and only one is about the model. Some are **statistical**: four scaffold variants scored identically at 32 tasks each, and we read that as equivalence until one configuration disagreed with *itself* on more than half of all failure-category assignments. Some are **behavioural**: we wrote prompt rules and the model ignored them, so those runs measured instruction-following rather than the idea. The rest are failures of **integration**, which is why we think this generalises past one model and one harness: a component validated offline then runs in a sandbox where its assumptions about paths, escaping, metadata, its own inputs, and even the shape of the results it reads back may quietly not hold. Every one of ours produced output that looked like a result.

---

## 2. What we built, and how we measured it

**The setup.** Gemma 4 E4B (`gemma-4-e4b-it-qat-w4a16-ct`) served with vLLM on an NVIDIA L4 at temperature 0.2, with shell, file, edit, call-graph and submit tools plus skills it invokes by name. Six minutes and 60 tool calls per task, offline. The benchmark is 129 public tasks from fastapi (67), rich (48), requests (13) and httpx (1), never trained on. Comparisons are paired on identical task sets, with McNemar's exact test and discordant pairs reported, two-proportion z-tests for call rates, and Wilson intervals.

**The seven interventions.** A BM25 localiser over `ast`-parsed definitions, as a skill (**I1**); reproduce-first (**I2**); a fixed find → fix → check pipeline (**I3**); an edit-discipline rule asking for the shortest unique snippet (**I4**); a LoRA distilled from the 545 densest trajectory windows (**I5**); the same stratified by action over 900 windows (**I6**); and `edit-lines`, which edits by line number (**I7**). For I5 and I6 we converted 34,269 public agent trajectories (CC BY 4.0) into this harness's tool vocabulary, cut at its 14,336-token compaction threshold rather than trained whole, since the agent never sees the median 44,336-token history at test time. Picking the *densest* windows picked the chattiest: **743 characters of model prose per supervised turn against 105 across the population.**

---

## 3. Results

**The anchor.** No adapter, corrected prompt, all 129 tasks, run three times: resolved 14, 10 and 10, pooling to **8.8% (34/387, Wilson 95% CI 6.4–12.0%)**, with a patch produced 90.7% of the time and the right file touched 60.7%. The agent almost always does *something*, reaches the right file three fifths of the time, and converts that to a passing patch one time in six (Figure 1 shows two of the three).

![Figure 1: in two of the three 129-task runs the agent produces a patch about 89% of the time, reaches a gold file 55-64% of the time, and resolves 8-11%.](fig1_funnel.png)

### 3.1 How much of this is luck

Run the same fixed-pipeline configuration twice, on the same tasks:

| | run 1 | run 2 |
|---|---|---|
| resolved | 3/32 | 4/32 |
| touched the right file | 19 | 14 |
| right place, wrong patch | 17 | 11 |
| no patch | 4 | 10 |

The totals look stable. Underneath, the two runs disagree on **3 of 32** tasks for `resolved`, **11 of 32** for file contact and **17 of 32** for which bucket a task lands in — more than half the failure-category assignments move between two runs of the same thing. At a ~10% resolve rate the binomial standard error on 32 tasks is 5.3 points, so nothing smaller than about 11 points is detectable.

Quadrupling the sample does not fix it, and an exact repeat shows why. We ran one configuration twice at n=129, byte-identical prompts. `resolved` came out **10 and 10**, 2 tasks discordant — stable. **Gold-file contact came out 71 and 82, 25 discordant, p=0.043.** Two runs of the same thing differ *significantly* on one metric and not at all on another: there is no single noise floor, and an uncorroborated "significant" gold-file difference at this n means little. Four variants scoring 3/32 was never evidence about scaffolding, only about the width of our error bars.

### 3.2 Where the tasks actually die

Right-place-wrong-patch is the biggest bucket in every run — 62 of 129 at full scale. The agent reaches the right file far more often than it fixes it, which is the opposite of the premise we inherited from work on much larger models: that search is the bottleneck. Finding the file still gates everything: the 100 tasks that read a gold file account for *all* 82 gold-file patches and resolved at 13%, against 3% for the other 29. **But applying an edit is where the mass is.** Of 409 `edit_file` calls, 192 of the 394 that returned a status failed — **48.7%**, independently replicating the 45% measured over 395 calls in an earlier run. All 192 were on a file the agent had already read. They split into two opposing modes, and the shape surprised us:

| snippet size | calls | fail | not found | not unique |
|---|---|---|---|---|
| 1 line | 125 | 51.2% | 20.0% | **30.4%** |
| 2–3 lines | 96 | 42.7% | 31.2% | 9.4% |
| 4–8 lines | 105 | 43.8% | 32.4% | 11.4% |
| 9+ lines | 68 | 60.3% | **47.1%** | 13.2% |

One line is often **not unique**; a long snippet **cannot be reproduced exactly**. Our own prompt said keep it to one line — a rule derived from a measurement artifact, shipped, and left in every run for weeks. Acting on the corrected shape did not help either (§5).

### 3.3 We told the agent to ignore failing tests, and it listened

114 of 129 tasks ran a test command. Classifying each by its last informative run, **about 40 ended on a failing test and 30 of those submitted anyway without editing again** — not for lack of budget, since every one had 15+ of its 60 tool calls unspent. About a third explain themselves, and the explanation is ours. Step 7 of our prompt read *"Always submit, even if unsure."* Step 6 ended *"Ignore failures your change did not cause."* We wrote both, and a 4B model follows an instruction literally.

Three caveats: those are *stated* reasons, not verified causes; this measures our prompt rather than the model; and read 40 as approximate, because four implementations of "saw a failing test" gave 72, 52, 41 and 13, for the reason in §3.6.

### 3.4 Six things that looked like results

Our localiser scored 40.3% file hit@1 and 60.5% hit@3 offline, on all 129 tasks. Inside the harness it returned nothing, in every run, from the first:

| runs | calls that reached the script | "no matches" | indexed its own directory | real hits |
|---|---|---|---|---|
| the 2×2 and pipeline arms | 96 | 80 | 16 | 0 |
| three later runs (log only) | 141 | 122 | 19 | 0 |
| **total** | **237** | **202** | **35** | **0** |

The cause is one line. The skill searched `/workspace` if it existed and the current directory otherwise — but `/workspace` exists only inside the harness's own path resolution, so a skill script, an ordinary subprocess, fell through and indexed **its own source code**. A further 22 calls never reached the script. **So our headline retrieval ablation had compared two empty arms**, indistinguishable (p=1.000) because they were the same arm.

Fixing it produced our strongest result, and not the one we wanted. With a layered root resolver 95 of 129 tasks got a real ranking — and nothing changed: resolved 14→10 (p=0.344), file contact 82→71 (p=0.080), both inside the noise. The reason was in the arguments, which nobody had read: the agent sent the literal example query from our own `SKILL.md` in **77 of 119 calls**, making one file rank first for 44 of 48 fastapi tasks.

| the agent's first query | tasks | hit@1 | hit@3 | hit@5 |
|---|---|---|---|---|
| copied from our documentation | 76 | 13.2% | 21.1% | 23.7% |
| written from the issue | 19 | 42.1% | 63.2% | 68.4% |

z=3.60, **p=0.0003** (Figure 2). The 63.2% reproduces the 60.5% measured offline, so the component was never the problem. Being honest: that split is observational, not randomised, and it is the offline benchmark over all 129 tasks that keeps the claim standing. Better retrieval also did not convert — 6.6% resolved with copied queries against 5.3% with self-written.

![Figure 2: with a query copied from the documentation the localiser reaches hit@3 of 21.1%; with a query written from the issue, 63.2%, matching the offline benchmark.](fig2_query_source.png)

Six defects of this kind, and what each would have been published as:

| the defect | what it looked like | what we would have claimed |
|---|---|---|
| skill searched a path that exists only in the harness | 237 calls, 0 hits | retrieval does not help this model |
| arguments arrived holding `\n` as two characters | 14 of 15 edits refused | line-addressed editing does not help |
| skill named `edit_lines`, not `edit-lines` | all 32 tasks dead, error column **empty** | a capability collapse |
| a harness wrapper file indexed as repository code | outranked every real file | a retrieval-quality finding |
| our own example query copied verbatim | hit@3 21.1% vs 63.2% | the localiser is weak in-harness |
| `file_path` names the script, not the file to edit | **0 of 31 calls wrote anything** | line-addressed editing does not help |

Five sit in the seam between a component and the harness. The query defect does not: every path resolved and the skill ranked what it was asked to. Its defect is that **our offline benchmark fed it an input the deployed system never produces** — 60.5% came from the full problem statement, while the live agent sends 2.4 words — and it was *introduced by the fix for the previous defect*, because a worked example is a strong enough prior for a 4B model to copy verbatim.

**Fixing the query finished the story, and confirmed the bottleneck was elsewhere.** We replaced the example with a placeholder, refused copied text, and registered the predictions before the arm ran. The mechanism moved enormously and replicates: copied queries ran at **64.7% in both baselines and 0.0% with the guard**, and in-harness hit@3 at **29.5% and 31.2% against 70.0%** — above the 60.5% measured offline, because an agent writing identifiers beats the raw problem statement. **The outcome did not follow.** Against the fresh baseline, gold-file contact is 90 against 82 (p=0.169) and resolved 13 against 10 (p=0.453) — neither significant. We first measured it against one baseline and reported p=0.001 for gold-file contact — an artifact of the low run, which §3.1's repeat exposed. **Retrieval more than doubled and nothing detectable happened to the score**, so localisation was never the binding constraint.

### 3.5 Two checks on whether a change did what it said

Our edit-discipline rule (I4) asked for the shortest unique snippet. Edit failure went 47%→49%, **p=0.76**. The tempting reading is that shorter edits do not fail less. The check refutes it: edits over three lines went 52%→56% (p=0.65) across the same 86 calls, same median of 4 lines. **The instruction never changed the behaviour it targeted**, so that run measured whether E4B can be told to shorten its edits — it cannot. Without the check we would have published a wrong claim off a clean p-value. The adapters are the same discipline inverted: both early LoRA evaluations are void, since each ran against a prompt step telling the agent to write to `/tmp`, which this harness's `write_file` cannot do; re-run under a corrected prompt the check fires and the outcome is interpretable — **patches 0/8 against 8/8, p=0.0078**.

### 3.6 The protocol works forwards, not only backwards

Everything above is hindsight. Two things suggest the class is predictable.

**An assertion we had written stopped a run.** Retraining left two adapters nothing could distinguish: a renamed kernel still mounts its output at the *original* path, and both are rank 16 with identical file names. A check we had added for this class fired because two candidates matched — without it the glob would have taken the first alphabetically, **the competition's own sample submission adapter**, and produced a plausible, meaningless result. Identity is now by content.

**And the six signatures, written as a detector, predict where they fire.** Predictions committed for 11 run directories, then run: **64 of 77 cells, 23 of 30 where nobody had looked.** The documentation-example defect fired in four earlier 32-task runs, unnoticed because the broken localiser sat in front of it — **one defect had hidden another for weeks.** And the detector shipped with a signature that could never fire: a rejected tool call arrives as `error` and `error_code`, with no `stdout` and no `error_message`, so a reader that knew three field names was blind to a fourth. Predicted in eight runs, it fired in zero, and **only the pre-registration made that visible.** One signature under-detects, so the audit is a floor not a verdict. **Five of our defects sit in measurement code rather than in the agent**, including a run directory named for model, condition and task count but not the prompt, so two differently-configured arms are indistinguishable by filename.

---

## 4. Related work

Three results shaped our design: deterministic search over parsed code is argued to beat learned retrieval for localisation (LogicLoc, 2026); file hints raise pooled repair rates substantially (Loc2Repair, 2026), motivating our localiser-first recipe, though that work uses E4B as a localiser *for* stronger models; and cheaper explorers retain most of the quality of expensive ones (Cost-Effective Repository Exploration, 2026), the source of our paired design. We cite rather than claim hop-distance difficulty (LocAgent, 2025) and RL-trained localisers (CodeScout, 2026), and re-measured a reported near-uniform code embedding space as anisotropic but **repairable** by soft-ZCA whitening (Soft-ZCA, 2024). Concurrent entrants report a context-saturation threshold above which code slicing pays; our gold files sit mostly above it (median 925 lines) and retrieval still did not pay.

Our contribution is twofold: offline component quality says nothing about in-harness behaviour unless the seam is instrumented, and an offline benchmark is valid only for the input distribution the deployed system produces — which, for a small model reading a worked example, is not the one the benchmark used.

---

## 5. What we cannot claim, and what to run next

**No positive outcome result.** **Nothing here moves any task-level metric beyond noise** — not resolve, not patch production, and not gold-file contact once measured against a fresh baseline. What is established is a mechanism: the guard fixes the localiser, replicated, at ~30% → 70% hit@3. **I1 is now tested twice**, and each guard still needs running alone. **I5 and I6's first evaluations are withdrawn as confounded**; **I7 was abandoned**, untested. **Read 41 as roughly 40**: 13 tasks resist classification. **The retry rule is unproven both ways**: 1 of 11 retries resolved, and 3 tasks resolved *while* submitting on a red test. **Everything except the anchor and the repeat is n=32.** **One model, one harness, four public repositories**, fastapi and rich holding 89% of the tasks.

**One prescription is derived, acted on, measured and withdrawn.** We took "2–8 lines" from the U-shape and ran it. The per-band failure rates barely moved; the *distribution* did, and it overshot: single-line calls fell from 31.7% of edits to 10.5%, but the 9+ band, which fails at 61%, grew from 17.3% to **32.8%** — more than the target band gained — and overall edit failure went **48.7% → 51.9%**. **The model cannot be aimed at a length; it overshoots whichever way it is pushed.** The U-shape was correlational and we refused it a causal reading in advance, which is why this reads as a result rather than a surprise.

**And one failure mode we met writing this up:** trimming to the word limit twice removed a qualifier, once leaving a noise figure reading as clean in the body with its confound only here. The paper argues that measurement artifacts survive because every intermediate output looks reasonable. A trimmed hedge looks reasonable too.

**What we would run next.** Each guard alone, the detector against a second harness, and a distillation corpus stripped of procedural scaffolding — our training data's own phase headers appear **40 times across all 8 tasks** of the adapter's evaluation, in place of our prompt, so distilling agent trajectories appears to **overwrite** a prompt rather than support it.

---

## 6. What we would tell the next person

Seven interventions, and not one failed because its idea was wrong. Three times the cause was our own prose: an example query the model copied verbatim, an instruction to submit regardless that it obeyed on a red test, and an edit-size rule derived from a measurement error. Four habits would have saved us six weeks: **run one configuration against itself before comparing any two**; **pair every null with a check that the intervention moved its target**; **assert on each tool's own output, not on task-level metrics**, because a results table with no harness errors is not evidence the agent did what you think; and **log what your components are actually asked in production**. Every number here that moved under re-derivation moved because someone finally read an input, a field name, or an argument that had been in the trace all along.

**Artifacts.** Per-task tables for every run; per-call tables for the 129-task runs; the localiser, its offline benchmark and the audit scripts behind every call-level number; the seam detector with its pre-registered predictions and scored results; the figure script, which fails if the figures disagree with this text; and a findings log recording each correction and the claim it replaced. `verify_claims.py` re-derives every number here and reports what it cannot: **34 claims agree, four do not re-derive at all** — the training-set and embedding statistics, which depend on Kaggle artifacts we do not redistribute; 141 of the 237 zero-hit localiser calls, from runs that kept per-task tables only; and, most awkwardly, **the behavioural half of §3.5's manipulation check**, because the two runs it compares retain no call-level data. The result arguing for checking your work is the least checkable in the paper. We publish per-call tables rather than traces because the traces embed 629 KB of verbatim task text the competition's rules forbid redistributing.
