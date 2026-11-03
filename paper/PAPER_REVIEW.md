# Paper review pack

Companion to `PAPER.md`. Three parts: a claim–evidence map, an adversarial self-review in the
five dimensions, and the figure plan. Built from the two public paper-writing skill repos the
owner supplied (`Master-cai/Research-Paper-Writing-Skills` for the claim–evidence and review
discipline, `wanshuiyin/Auto-claude-code-research-in-sleep` for the plan/matrix structure).

Rule applied throughout: **every claim in the abstract and introduction must be traceable to a
measurement in `FINDINGS.md`.** Anything that is not gets weakened or deleted.

---

## 1. Claim–evidence map

| # | Claim | Evidence | Source | Status |
|---|---|---|---|---|
| C1 | E4B resolves 10.9% of the 129 dev tasks, CI 6.6–17.4% | 14/129, Wilson interval; 115 patches, 82 gold-file | FINDINGS 21, `runs/v15/` | **supported** |
| C2 | Identical configurations disagree on 3/32 resolved, 11/32 gold-file, 17/32 band | v8 vs v9, same config, same tasks | FINDINGS 2, `runs/v8`, `runs/v9` | **supported** |
| C3 | Effects below ~11 points are undetectable at n=32 | Binomial SE 5.3pp at ~10%; pooled 3.2 (sd 0.45) over 5 runs | FINDINGS 2 | **supported** |
| C4 | A second, independent noise estimate: 8/32 patch flips, totals identical at 28 | v6 vs v14 (inert prompt fix = free replicate) | FINDINGS 20 | **supported** |
| C5 | Right-place-wrong-patch is the largest failure band in every run | 11–19 of 32 across v5–v9 | FINDINGS 2 | **supported** |
| C6 | Localisation gates everything: 13% resolve if a gold file is read, 3% if never | 100 vs 29 tasks; all 82 gold patches from the 100 | FINDINGS 22 | **supported** |
| C7 | 45% of edit calls fail, 150 of 177 on `old_string not found` | 395 calls, v15 traces | FINDINGS 22 | **supported** |
| C8 | Edit failure scales with edit size, 32% → 67% | 111/79/151/54 calls by size band | FINDINGS 22 | **supported** |
| C9 | Edit failure is not a read-before-edit problem | 394 of 395 edits on an already-read file | FINDINGS 22 | **supported** |
| C10 | The edit-discipline prompt is inert; the null is uninterpretable without the manipulation check | Outcome z=-0.31 p=0.76; behaviour z=-0.46 p=0.65; same 86 calls, same median 4 lines | FINDINGS 23 | **supported** |
| C11 | `locate` returned zero real hits in 237 in-harness calls across every live run | Per-run audit of skill stdout in v5, v6, v8, v9, v15, v16, v18 | FINDINGS 25, 25a | **supported** |
| C12 | The 2×2 retrieval ablation therefore never tested retrieval | C11 + full vs no_skill McNemar p=1.000 | FINDINGS 2 + 25a | **supported** |
| C13 | The cause is `/workspace` not existing in a skill subprocess | Harness log shows checkout at `/tmp/swegemma_sandbox_<id>/workspace`; 35 calls ranked the skill's own source at 1.0 | FINDINGS 25 | **supported** |
| C14 | Literal escape sequences caused 14 of 15 edit-skill refusals | `repr()` of received arguments shows backslash-n characters | FINDINGS 26, `runs/v19/` | **supported** |
| C15 | A kebab-case metadata failure killed 32/32 tasks with an empty error column | Harness log `ValidationError`; CSV `error` empty for all 32 | FINDINGS 24a | **supported** |
| C16 | Naive distillation left resolve unchanged but destroyed patch production | 3→0 p=0.250; 28→6 p=3.0e-06; 18→1 p=1.5e-05 | FINDINGS 13 | **supported** |
| C17 | Mechanism is budget overrun: 115s → 317s against a 300s cap, calls 15 → 28 | Per-task CSV means | FINDINGS 13 | **supported** |
| C18 | Density selection biases toward exploratory prose: 743 vs 105 chars | Prose-length measurement over selection rules | FINDINGS 15, 18 | **supported** |
| C19 | Offline localiser quality: file hit@3 60.5%, function hit@3 40.3% | 129-task CPU benchmark | FINDINGS 1 | **supported** |
| C20 | Embeddings are anisotropic but repairable | Raw cosine 0.760–0.900 → 0.007–0.012 after soft-ZCA | FINDINGS 3 | **supported** |
| C21 | Zero-init adapter serving verified; trained adapter plumbing correct | `discovered adapters ['main_lora'] ranks [16]`; 3/32 on the pooled mean | FINDINGS 7, 12 | **supported** |

### Claims deliberately **not** made

| Non-claim | Why we refuse it |
|---|---|
| "`locate` does not help E4B" | C11/C12: it was never functional in-harness. Untested, not refuted. |
| "Shorter edits do not fail less" | C10: the instruction was not followed, so the hypothesis was never tested. |
| "Scaffolding does not matter for E4B" | C2/C3: four variants fall inside the noise band. This was our own earlier error. |
| "`locate` hurts" (9.3% vs 19%) | Confounded: the agent skips localisation when the issue names a path, i.e. on easy tasks. |
| "Shorter edits cause success" (size gradient) | C8 is correlational; longer edits may be attempted on harder code. |
| "Line-addressed editing does not help" | The arm that would have shown this was void (C13). |
| "The stratified LoRA is worse/better" | Its run was void (C13). Reported as spent compute. |
| Any resolve-rate improvement | None measured. |

---

## 2. Adversarial self-review

### Contribution

| Question | Answer | Verdict |
|---|---|---|
| What new knowledge does this give? | A noise floor for this benchmark, two call-level bottlenecks, and a named failure class (seam failures) with a detection protocol | pass |
| Is the failure case meaningful rather than trivial? | 237 consecutive silent no-ops in a shipped component, invalidating a published-style ablation | pass |
| Is the idea non-obvious? | The manipulation-check and assert-on-tool-output rules are standard in experimental psychology and systems testing respectively, but rare in agent ablations | pass, with the novelty framed as transfer not invention |
| Is the gain surprising? | Yes for C11/C16; the noise floor is unsurprising in direction but was unquantified here | pass |
| At least one clear novelty type? | New experimental findings + new methodology, not a new module | pass |

### Writing clarity

| Question | Verdict |
|---|---|
| Could a reader reproduce the method? | pass for the evaluation and the audit; **needs revision** for the LoRA, where hyperparameters are compressed to one clause |
| Technical detail per module? | borderline — training-data construction was cut for length; detail lives in FINDINGS 9 |
| Motivation of every module explicit? | pass |
| Terminology stable? | pass (I1–I7 used throughout) |
| One message per paragraph? | pass after the §4.4 restructure |

### Experimental strength

| Question | Verdict |
|---|---|
| Improvements over strong baselines? | **not applicable — we report no improvement**, and say so in the abstract, §1 and §6 |
| Absolute performance competitive? | 10.9% is on-par with the small-model leaderboard at time of writing; stated as context, not a claim |
| Gains consistent across settings? | n/a; the *failure decomposition* direction is consistent across all five runs |
| Strengths and failures reported honestly? | pass — four of our own defects and three of our own invalidated conclusions are in the paper |

### Evaluation completeness

| Question | Verdict |
|---|---|
| Ablations for every design claim? | **needs new experiment** for I1 (void) and I6 (void) and I7 (unmeasured) |
| Strong baselines under fair settings? | pass — all comparisons paired on identical task sets |
| Metrics sufficient? | pass, strengthened by call-level instrumentation |
| Datasets challenging enough? | partial — four public repositories, fastapi and rich at 89%; private-repo generalisation untested |
| Protocols documented? | pass |

### Method design soundness

| Question | Verdict |
|---|---|
| Realistic setting? | pass — the competition harness and budgets, unmodified |
| Hidden technical defects? | four found and documented; the detection protocol is the response |
| Robust without per-case tuning? | pass for the evaluation harness; the LoRA is not robust and we say it degrades the agent |
| Benefits outweigh complexity? | for the paper's methodology, yes; for our own scaffolding, **no**, which is the finding |
| Could a reviewer argue net benefit is negative? | For the scaffolding, yes, and we agree. For the methodology, the counter-argument is cost, and the 0.1 GPU-hour fail-fast case answers it |

### Top rejection risks, and the response

1. **"No positive result."** Real and unavoidable. Mitigation: the paper is framed as a measurement-validity contribution from the first sentence of the abstract, not as an improvement paper, and the negative results are specific, mechanised and paired rather than "we tried X and it didn't work".
2. **"The main finding is a bug in the authors' own code."** Mitigation: the generalisable claim is the *class* and the detection protocol, evidenced over four independent defects with three different root causes; the 237-call audit is what makes it a measurement rather than an anecdote.
3. **"n=32 everywhere."** Mitigation: that is the paper's own first result; the anchor is n=129 and every underpowered comparison reports discordant pair counts.
4. **"Single model."** Acknowledged in §6. The protocol claims are harness-level, not model-level.

---

## 3. Figure plan

| # | Type | Content | Status |
|---|---|---|---|
| Fig 1 | Funnel | 129 tasks → 115 patches → 82 gold-file → 14 resolved, with the two gates annotated | to draw (matplotlib, data in `runs/v15/`) |
| Fig 2 | Paired dot plot | v8 vs v9 per-task outcome, showing the 17 band flips | to draw |
| Fig 3 | Bar | Edit failure rate by `old_string` size, 32→67% | to draw |
| Table 1 | Interventions I1–I7 | in paper | done |
| Table 2 | Noise floor | in paper §4.1 | done |
| Table 3 | Edit failure by size | in paper §4.2 | done |
| Table 4 | locate audit, 237 calls | in paper §4.4 | done |
| Table 5 | LoRA paired result | in paper §4.5 | done |

Figures are optional for the writeup and would displace words against the 3,000 limit; Fig 1 is
the one worth the space.

---

## 4. Word budget

| | before trim | after trim |
|---|---|---|
| prose | 3,016 | **2,985** |
| tables | 404 | 246 |
| **total** | **3,420** | **3,231** |
| limit | 3,000 | 3,000 |

The ranked trim has been applied: the I1–I7 table became inline prose, §4.5's narrative was
compressed to its table plus three sentences, §5's second paragraph was cut to the embedding
result, and the 7-row locate audit was pooled to 4 rows. All 21 claims survive.

**It delivered less than estimated.** The plan predicted −430 words and produced −189, because
replacing a table with prose moves words rather than deleting them, and because several
"cuts" merged sentences instead of dropping content.

**Where it now stands: prose is under the limit at 2,985; the total is 3,231.** Whether that
passes depends on whether Kaggle counts table cells, which we have not verified. If it does,
the cheapest remaining fix is to delete the §4.5 LoRA table (**−55**) and the §4.2 edit-size
table (**−45**), whose numbers both already appear in the adjacent prose, and then cut ~130
words from §4.4's narrative, which is the longest section at 460. That reaches ~3,000 without
losing a claim — the per-band call counts would move to the artifacts, where FINDINGS 22 holds
them.
