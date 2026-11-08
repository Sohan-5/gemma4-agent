# Paper review pack

Companion to `PAPER.md`. Four parts: a claim–evidence map, a reverse outline, an adversarial
self-review in five dimensions, and the word budget. Built from the two public paper-writing
skill repos the owner supplied (`Master-cai/Research-Paper-Writing-Skills` for the
claim–evidence and review discipline, `wanshuiyin/Auto-claude-code-research-in-sleep` for the
plan/matrix structure).

Rule applied throughout: **every claim in the abstract and introduction must be traceable to a
measurement in `FINDINGS.md`.** Anything that is not gets weakened or deleted — not softened in
wording.

Last reconciled against `PAPER.md` on Nov 7 2026, after FINDINGS 29–32.

---

## 1. Claim–evidence map

| # | Claim | Evidence | Source | Status |
|---|---|---|---|---|
| C1 | Two n=129 runs resolve 14 and 10; pooled 9.3% (24/258), Wilson CI 6.3–13.5% | Per-task CSVs, both runs | FINDINGS 21, 29, `runs/v15`, `runs/v21` | **supported** |
| C2 | Identical configurations disagree on 3/32 resolved, 11/32 gold-file, 17/32 band | v8 vs v9, same config, same tasks | FINDINGS 2, `runs/v8`, `runs/v9` | **supported** |
| C3 | Effects below ~11 points are undetectable at n=32 | Binomial SE 5.3pp at ~10% | FINDINGS 2 | **supported** |
| C4 | At n=129 only 7 of the 17 ever-resolved tasks resolve in both runs | Set intersection over both CSVs | FINDINGS 29 + this session's audit | **supported, with a stated confound** (not an exact repeat) |
| C5 | Right-place-wrong-patch is the largest failure band in every run | 11–19 of 32; 62 of 129 at full scale | FINDINGS 2, 29 | **supported** |
| C6 | Localisation gates everything: 13% resolve if a gold file is read, 3% if never | 100 vs 29 tasks; all 82 gold patches from the 100 | FINDINGS 22 | **supported** |
| C7 | ~49% of edit calls fail; 63.0% `old_string not found`, 35.4% not unique | 409 calls, 394 with a status, v21 traces | FINDINGS 30 | **supported, reproducible** |
| C8 | ~~Edit failure scales with edit size, 32%→67%~~ **Edit failure is flat below 9 lines (45.7/42.7/43.8%) and rises to 60.3% above** | v21: 409 calls by size band | FINDINGS 30 | **REWRITTEN.** The monotonic gradient did not replicate; the paper now claims a threshold and says so explicitly |
| C9 | Edit failure is not a read-before-edit problem | 192 of 192 failures on an already-read file | FINDINGS 22, 30 | **supported, replicated** |
| C10 | The edit-discipline prompt is inert; the null is uninterpretable without the manipulation check | Outcome z=-0.31 p=0.76; behaviour z=-0.46 p=0.65 | FINDINGS 23 | **supported** |
| C11 | `locate` returned zero real hits in 237 in-harness calls that reached the script | Per-run audit, v5–v18 | FINDINGS 25, 25a | **supported**; count corrected, see note below |
| C12 | The 2×2 retrieval ablation therefore never tested retrieval | C11 + full vs no_skill McNemar p=1.000 | FINDINGS 2, 25a | **supported** |
| C13 | The cause is `/workspace` not existing in a skill subprocess | Checkout at `/tmp/<sandbox>/workspace`; 35 calls ranked the skill's own source | FINDINGS 25 | **supported** |
| C14 | Literal escape sequences caused 14 of 15 edit-skill refusals | `repr()` of received arguments | FINDINGS 26, `runs/v19` | **supported** |
| C15 | A kebab-case metadata failure killed 32/32 tasks with an empty error column | Harness `ValidationError`; CSV `error` empty | FINDINGS 24a | **supported** |
| C16 | ~~Naive distillation left resolve unchanged but destroyed patch production~~ **The first two LoRA evaluations are void; the adapter re-reads cleanly under the corrected prompt** | v11/v12 ran with an unexecutable `/tmp` step (`edit_file` 15/15 failures); v23 re-ran it under the fixed prompt | FINDINGS 13, 18, 31, 33, `runs/v23` | **partly restored.** The void verdict stands for v11/v12 only. §4.5 now reports v23 |
| C17 | Budget overrun is a live hypothesis for the adapter's behaviour | 115s → 317s against a 300s cap | FINDINGS 13 | **downgraded to hypothesis** (C16's confound touches it) |
| C18 | Density selection biases toward exploratory prose: 743 vs 105 chars | Prose-length measurement over selection rules | FINDINGS 15, 18, 31 | **supported** |
| C19 | Offline localiser quality: file hit@1/3/10 40.3/60.5/78.3% | 129-task CPU benchmark | FINDINGS 1 | **supported** |
| C20 | Embeddings are anisotropic but repairable | Raw cosine 0.760–0.900 → 0.007–0.012 after soft-ZCA | FINDINGS 3 | **supported** |
| C21 | Adapter serving verified by a zero-init no-op landing on the no-adapter mean | `discovered adapters ['main_lora']` | FINDINGS 7, 12 | **supported** |
| **C22** | **The repaired localiser works (95/129 real rankings) and changes nothing: resolved 14→10 p=0.344, gold 82→71 p=0.080** | Paired, same 129 tasks | FINDINGS 29, `runs/v21` | **supported** |
| **C23** | **In-harness hit@3 is 21.1% for a query copied from our docs against 63.2% for one written from the issue, z=3.60 p=0.0003** | 95 tasks with a usable ranking, v21 traces | FINDINGS 29 | **supported**, with the observational caveat stated in the paper |
| **C24** | **A benchmark-input mismatch is a distinct failure class from the four seam defects, with its own one-line detection protocol** | C23 + the offline benchmark's input being the raw problem statement vs 2.4 words deployed | FINDINGS 29 | **supported as a characterisation**, argued not measured |
| **C25** | **I7 (line-addressed editing) is uninvocable: 0 of 31 calls wrote anything, 14 on an API-shape trap** | v22 8-task probe, call-level | FINDINGS 32, `runs/v22` | **supported at call level**; the 0/8 resolve is explicitly *not* claimed |
| **C26** | **Our gold files are mostly large — median 966 lines, 61% at 600+, longest 5,693 — so a concurrent entrant's "retrieval only pays above a context-saturation threshold" does not explain our null** | `total_lines` from every `read_file` observation, 88 of 129 tasks sizeable | `kaggle/audit_filesize.py` on `runs/v21` | **supported for the file-size distribution** |
| **C27** | Resolve falls with gold-file size | `kaggle/audit_filesize.py` | Same audit | **cut from the paper** — 5 and 4 resolved tasks, inside the noise floor, and conditional on having read a gold file; the size *distribution* (C26) is all that survives |
| **C28** | **About 40 tasks ended on a failing test (41 by the canonical classifier) and 30 of those submitted without editing again; 28 further tasks ran only vacuous tests and got no signal at all** | v21 traces, reconciling to all 129 tasks | FINDINGS 36, `kaggle/audit_verification.py`, verified here | **CORRECTED TWICE.** Counts of 72, 52, 41 and 13 came from four implementations; the paper now says “about 40” and names the 13 unclassifiable tasks as the error bar |
| **C29** | **It is behaviour, not budget: all 32 had 15+ of 60 tool calls unspent, median 10 used** | Same, re-measured over the corrected set | `kaggle/audit_rpwp_testing.py` | **supported** |
| **C30** | **About a third of those 32 cite our own prompt as their reason for submitting on a red test** | Thinking immediately before `submit_patch` | `kaggle/audit_submit_reason.py` plus an independent reimplementation here | **supported as self-report only.** Two classifiers over different base sets both land near 31% (19/62 and 10/32), so the share is robust while the absolute count was not. A keyword classifier over model thinking cannot establish causation |
| **C34** | **The band has two distinct mechanisms: of 62 right-place-wrong-patch tasks, 17 saw red and submitted, 21 ran a test that PASSED and still failed, 20 got no verification signal at all (14 collected nothing, 6 never tested), 4 retried** | v21 traces | `kaggle/audit_rpwp_testing.py` | **supported.** Only the first group is addressable by changing how feedback is handled |
| **C35** | A test command that collects zero tests is not a verification signal, however the harness labels its exit | 14 of 62 band tasks, plus 33 of the original 72 | `kaggle/audit_rpwp_testing.py` | **supported, and it is why C28 moved** |
| **C36** | **The harness returns a command’s output in `stdout` on a zero exit and in `error_message`, with no `stdout` key, on a non-zero one — and 76 of 144 test runs take the second shape** | Counted directly over v21: 68 runs (True, status ok) vs 76 (no stdout, status error), disjoint | Verified in this session | **supported, and it is the root cause of every count above.** A run reporting failures is exactly one that exits non-zero, so the failing runs are precisely the ones whose output moves |
| **C37** | 1 of 11 retries resolved, and 3 tasks that submitted on red resolved anyway | `kaggle/audit_verification.py` | Same | **supported.** Replaces the earlier “0 of 8”; a repair loop has something to break as well as to gain |
| **C31** | **The adapter's targeted behaviour moved: median assistant prose 1,200 chars/turn vs 637, seconds 187 vs 84, tool calls DOWN 5.8 vs 8.4** | v23 vs v21, paired on the same 8 tasks | FINDINGS 33, `kaggle/audit_verbosity.py` | **supported, verified independently in this session** |
| **C32** | **Patch production separates completely: 0/8 against 8/8, McNemar exact p=0.0078** | Same pairing | `kaggle/audit_verbosity.py` | **supported.** n=8 cannot measure resolve and the paper says so; complete separation is significant on patch production alone |
| **C33** | The v23 run used the corrected prompt, so it is not subject to the `/tmp` confound that voided v11/v12 | System prompt in the v23 traces: step 4 is reproduce-inline; the only `/tmp` mention is the warning that `write_file` rejects it | Checked directly in `runs/v23/traces` | **verified in this session before C31/C32 were used** |

**Note on C11's count.** The paper's earlier audit table reported 96 calls for v5/v6/v8/v9. Re-run
from the committed traces this session, the correct figure is **118 calls**: 80 "no matches",
16 self-indexed, and **22 that failed before the script ran** on a malformed invocation, which
the old total silently dropped. The 237 figure counts only calls that reached the script, and
the paper now says so and reports the 22 separately. The zero-real-hits claim is unaffected.

### Claims deliberately **not** made

| Non-claim | Why we refuse it |
|---|---|
| "`locate` does not help E4B" | C22 shows one null under one query distribution, which C23 shows was degenerate. Tested once, not refuted. |
| "Self-written queries cause better retrieval" | C23's split is observational; the agent chose when to write its own query. The offline benchmark corroborates the mechanism, not the causal claim. |
| "Shorter edits do not fail less" | C10: the instruction was never followed, so the hypothesis was never tested. |
| "Short edits are safer than medium ones" | C8 as rewritten: below nine lines the rate is flat. |
| "Scaffolding does not matter for E4B" | C2/C3: variants fall inside the noise band. This was our own earlier error. |
| "`locate` hurts" (9.3% vs 19%) | Confounded: the agent skips localisation when the issue names a path, i.e. on easy tasks. |
| "Naive distillation harms a small repair agent" | C16: both arms confounded by an unexecutable prompt step. |
| "Line-addressed editing does not help" | C25: the skill could not be invoked, so its idea is untested. Third seam defeat, not a refutation. |
| "Large files cause repair failure" | C27 was correlational, underpowered and conditional on having read a gold file; large modules may simply hold harder bugs. Cut rather than hedged. |
| "Our prompt caused 30.6% of premature submissions" | C30 is the model's *stated* reason. Removing the instruction is a better-motivated change than the five inert prompt arms before it, but the causal claim needs the arm. |
| "Adding a repair loop would raise the resolve rate" | 0 of the 10 spontaneous retries resolved. The loop is absent and cheap to add; that it works is untested. |
| **"Exactly N tasks submitted on a red test"** | Four implementations gave 72, 52, 41 and 13. The paper says about 40 and names the 13 unclassifiable tasks; a precise figure is not available. |
| "A retry loop would raise the resolve rate" | 1 of 11 retries resolved, 3 red submissions resolved anyway, and 28 tasks never go red at all. Untested, with a known downside and a bounded target. |
| **"62 tasks submitted on a red test"** | The original 62 and 72 were inflated by vacuous and harness-level errors. The defensible figures are 32 and 40. |
| "The retry fix addresses 62 tasks" | Its target inside the band is 17, and 3 tasks that submitted on red RESOLVED anyway — their chosen test was wrong, not their patch — so a mandatory retry loop has a measured downside. |
| **"4B agents ignore test feedback"** | The run that produced C28 contained an instruction to ignore failures and to submit regardless. It measures our prompt, not the model. The paper says so explicitly; the corrected prompt is unmeasured in-harness, and the competition session is running it as an isolated arm. |
| "Test feedback would gain us 26%→42%" | C28: we already have the channel in 88.4% of tasks. That gain is another entrant's, on their setup. |
| "The context-saturation threshold is wrong" | C26 shows it does not explain *our* null on *our* repositories. Their result stands on their data; ours is one disconfirming setting, not a refutation. |
| Any resolve-rate improvement | None measured. |

---

## 2. Reverse outline

Each section should carry exactly one claim. Read end to end on Nov 7 2026 — the draft had been
written section by section and never checked whole.

| Section | Its one claim | Verdict |
|---|---|---|
| Abstract | Nothing moved the score, and the reasons are measurement failures | ok |
| 1 Introduction | The reasons sort into statistical, behavioural and integration; the third generalises | ok |
| 2 Setup | The harness, tasks and statistics are fixed and paired | ok |
| 3 Methods | Seven interventions, and how the training windows were cut | ok |
| 4 Anchor | ~9% resolved, pooled over two runs that bracket it | ok |
| 4.1 | Effects below ~11 points are invisible at n=32, and the resolved set is unstable even at n=129 | ok |
| 4.2 | The bottleneck is repair, not search, and call-level metrics have the power task counts lack | **now carries four claims** (gates, edit threshold, context saturation, test-ignoring) at 510 words. Accepted for now: the test-ignoring result is the paper’s best repair-gate evidence. It is the next section to split if room appears |
| 4.3 | A null without a manipulation check is not a measurement | ok |
| 4.4 | Six defects produced plausible wrong results; one is a new class; here is the protocol | **carries three claims** — accepted, because splitting it would duplicate the audit table, but it is 21% of the paper and the first thing to cut if more room is needed |
| 4.5 | **Restored.** The adapter re-read under the corrected prompt, with a manipulation check that fired | ok — the paper’s only *successful* manipulation check, which completes §4.3’s argument |
| 5 Related work | Offline quality and offline *inputs* are both unvalidated until instrumented | ok |
| 6 Limitations | No positive result; every arm's status stated | ok |
| 7 Conclusion | Four defaults, and where the artifacts are | ok |

Two fixes the pass caught: a stale "five defects" after FINDINGS 32 made it six, and a stale
"I7 is unmeasured, its two attempts void" that predated the third attempt.

---

## 3. Adversarial self-review

### Contribution

| Question | Answer | Verdict |
|---|---|---|
| What new knowledge does this give? | A noise floor for this benchmark, two call-level bottlenecks, and two named failure classes with detection protocols | pass |
| Is the failure case meaningful rather than trivial? | 237 consecutive silent no-ops in a shipped component, invalidating a published-style ablation; then a second defect that survived fixing the first | pass |
| Is the idea non-obvious? | Manipulation checks and assert-on-tool-output are standard in experimental psychology and systems testing, rare in agent ablations; the benchmark-input mismatch is the genuinely new part | pass, novelty framed as transfer plus one new class |
| Is the gain surprising? | Yes for C11, C23 and C25 | pass |
| At least one clear novelty type? | New experimental findings plus new methodology, not a new module | pass |

### Writing clarity

| Question | Verdict |
|---|---|
| Could a reader reproduce the method? | pass for the evaluation and the audits, which now ship with exact commands; **weak for the LoRA**, whose hyperparameters are one clause — acceptable since both arms are withdrawn |
| One message per paragraph? | pass except §4.4, noted above |
| Terminology stable? | pass (I1–I7 throughout) |

### Experimental strength

| Question | Verdict |
|---|---|
| Improvements over strong baselines? | **not applicable — we report no improvement**, stated in the abstract, §1, §6 and §7 |
| Absolute performance competitive? | ~9% is on par with the small-model leaderboard at time of writing; stated as context, not a claim |
| Strengths and failures reported honestly? | pass — six of our own defects, three withdrawn arms and three corrected claims are in the paper |

### Evaluation completeness

| Question | Verdict |
|---|---|
| Ablations for every design claim? | **needs new experiment** for I1 under the corrected query distribution; I5/I6 need a re-run under a working scaffold; I7 needs a simpler call shape |
| Metrics sufficient? | pass, and call-level instrumentation is what makes the underpowered arms decidable |
| Datasets challenging enough? | partial — four public repositories, fastapi and rich at 89%; private-repo generalisation untested |
| Protocols documented? | pass |

### Method design soundness

| Question | Verdict |
|---|---|
| Realistic setting? | pass — the competition harness and budgets, unmodified |
| Hidden technical defects? | six found and documented; the detection protocol is the response |
| Could a reviewer argue net benefit is negative? | For our scaffolding, yes, and we agree — that is the finding. For the methodology, the counter-argument is cost, and three probes that each cost ~0.3 GPU-hours and each caught a defect answer it |

### Top rejection risks, and the response

1. **"No positive result."** Real and unavoidable. Mitigation: framed as a measurement-validity
   contribution from the first sentence, with negative results that are specific, mechanised and
   paired rather than "we tried X and it didn't work".
2. **"The main finding is a bug in the authors' own code."** Mitigation: the generalisable claim
   is the *class* and the protocol, evidenced over six defects with five different root causes;
   the 237-call audit and the 31-call I7 audit are what make these measurements rather than
   anecdotes. The strongest version of this answer is C24 — one defect is not a coding mistake
   at all, but a benchmark whose input distribution was never validated.
3. **"n=32 everywhere."** Mitigation: that is the paper's own first result; the anchor is two
   n=129 runs and every underpowered comparison reports discordant counts.
4. **"Single model."** Acknowledged in §6. The protocol claims are harness-level.

---

## 4. Word budget

Measured with `python -I paper/wordcount.py paper/PAPER.md`, never estimated.

| | at handover | after the rewrite | after C26 and C28-C30 |
|---|---|---|---|
| prose | 3,014 | 2,995 | **2,998** |
| table cells | 128 | 222 | 222 |
| **prose + tables** | 3,142 | 3,217 | 3,239 |
| limit | 3,000 | 3,000 | 3,000 |

Two rounds of additions were paid for without losing a claim: the file-size test (237 words) by
deleting §4.5, which carried no claim since both its arms are withdrawn, and by trimming §4.4,
the section the reverse outline flagged as overweight; then the test-feedback result (~190
words) by cutting C27 to its distribution, compressing §5's citation clauses and dropping the
compaction limitation, which only constrained the withdrawn LoRA arms. The test-feedback
finding displaced weaker material, which is the trade a hard limit should force. A third round added §4.5 (the adapter's manipulation check, ~145 words) against trims to §4.4's protocol paragraph, §6 and §3.

**The paper is now AT the limit, 2,999 of 3,000, with one word of margin.** Any further addition must displace something. In priority order, the next cuts are: §4.4's audit-table second row and its surrounding clause (not reproducible anyway, −40), the §4.2 reasons table (−20, its numbers are in the adjacent prose), and then §4.2's context-saturation sentence (−25), which is the weakest content remaining now that §5 also states it.

**What the rule actually says.** The competition's Submission Details read, verbatim: "Scope:
3,000 words maximum, reporting original, unpublished research." It does **not** say whether
table cells, figure captions or references count. Prose alone is therefore the number we hold
under 3,000; if Kaggle counts table cells the submission is ~217 over, and the cheapest
remaining cuts are §4.4's audit table second row (not reproducible anyway, −40) and the §4.2
reasons table (−20, its numbers are in the adjacent prose), then ~160 words from §4.4's
narrative, which the reverse outline already flags as the section carrying three claims.

**Two lessons recorded, because this trim was also mishandled at first.** Replacing a table with
prose *moves* words rather than deleting them — on this pass converting the §4.1 noise-floor
table to prose pushed the count up by 15, so it was reverted. And rewording does not cut:
successive passes of sentence-level tightening yielded −161, −238, −48 and −16 words against
targets of several hundred, and real progress only came from deleting content (a methods
paragraph for a withdrawn arm, a results subsection's narrative, the introduction's preview of
§4). Measure after every pass.

---

## 5. Open items for the paper

1. **No public Kaggle notebook.** Verifiability is one of five equal criteria and the competition
   explicitly invites an optional public notebook. A CPU-only notebook that loads the committed
   CSVs and traces and regenerates §4.2's tables, §4.4's split and both figures needs no GPU and
   no new measurement. This is the single cheapest remaining score.
2. **Figures 1 and 2 exist and are asserted against the text** by `make_figs.py`. A third figure
   (edit failure by size band) was planned and dropped: the threshold reading is two numbers and
   does not need a panel.
3. **If an arm lands before Nov 11**, the two places to update are §4.4 (I1 under the corrected
   query distribution) and §6's status list. Nothing else depends on a pending run.


---

## 6. Publishing the reproduce notebook

**The raw traces cannot be published.** `runs/v21/traces` embeds **644,514 characters (629 KB)
of verbatim task problem statements**, a mean of 4,996 per task, taken from the competition's
`tasks.jsonl` - which `.gitignore` line 2 already refuses to redistribute. Shipping the traces
as a Kaggle dataset would redistribute the same text by another route. Measured, not assumed:
129 `task_prompt` blocks, counted directly.

**What goes in the dataset instead** - verified by staging exactly these files in an empty
directory and running every notebook cell against them:

| path | files | why |
|---|---|---|
| `runs/v21/calls.csv` | 1 | one row per tool call; every call-level table in the paper |
| `runs/v21/results_e4b_full_n129_r1.csv` | 1 | the anchor, bands, gold files |
| `runs/v15/results_e4b_full_n129_r1.csv` | 1 | the second n=129 run, for the pooled anchor and Figure 1 |
| `kaggle/audit_from_calls.py` | 1 | reproduces 4.2 and 4.4 and asserts against the paper |
| `paper/{make_figs,wordcount}.py`, `paper/PAPER.md` | 3 | both figures, the word count, the text they assert against |

**8 files, 404 KB** including the generated figures, against 266 files and 20 MB for the
trace-based version. `calls.csv` carries no problem statement, no file contents and no model
prose; its longest field is 180 characters of open-source repository paths.

**Both paths were cross-checked.** `make_figs.py` now computes Figure 2 from the traces when
they are present *and* from `calls.csv`, and exits non-zero if the two disagree. They agree.
`audit_from_calls.py` prints each computed value beside the paper's and exits non-zero on any
mismatch; all pass. One cell degrades honestly rather than failing: the 2x2 zero-hit audit needs
those runs' traces, so without them it prints why and points at section 4.4.

**The limitation the paper now states in plain words** (section 7, Artifacts): a reader can
recompute every table, but cannot derive a *new* claim from the raw transcripts, because the
transcripts are not published. That is weaker than full artifact release, and the reason is a
data rule we chose to respect rather than a gap we concealed.

Nothing has been published. Uploading is outward-facing and the user's decision; both sessions
agreed neither of us should do it unasked. If the answer is no, `reproduce.ipynb` still runs
from a checkout, which the Artifacts section should then say.

---

## 7. The red-test count, and why four implementations disagreed

Worth recording, because it is the paper's own thesis landing on the paper twice more.

The claim began as "62 tasks submitted on a red test, and 62 is exactly the
`right_place_wrong_patch` count". Two errors were stacked in it.

**First, set identity inferred from equal counts.** The two 62s are different sets; the
intersection is 32. Caught by a third session, verified with `kaggle/audit_redset_overlap.py`.

**Second, and larger: the red-test detector was matching the wrong thing.** Its pattern was
`FAILED|failed|error|Error|Traceback` over the whole observation, which matches the harness's
own `"status": "error"` envelope. pytest exits non-zero when it collects nothing, so the harness
wraps "collected 0 items" and "no tests ran" — and a 90-second timeout — as errors. **33 of the
original 72 had no genuine test failure at all.** Corrected: 40 saw a failing test, 32 submitted
without retrying.

Both errors are the class §4.4 is about: an output read without checking its input. The first
count was quoted in a commit message, relayed between three sessions and written into a draft of
this paper before anyone looked at what the regex matched. The fix that would have caught it is
the one the paper already recommends — group tool calls by outcome code, and read what the codes
mean — and the specific lesson to carry is that **a harness's error envelope is not the
component's result**, which is the same confusion as `/workspace` in FINDINGS 25.

What survived: the share citing our instruction (~31%, from two independent classifiers over
different base sets), the budget finding (all 32 had headroom), and the direction. What did not:
the magnitudes, and the claim that the retry fix addresses 62 tasks.


### 7a. The root cause, found after the draft had already shipped the number twice

The harness returns a command's output in **`stdout`** when it exits zero, and in
**`error_message`, with no `stdout` key at all**, when it exits non-zero. Over v21's 144 test
runs the two shapes are disjoint: 68 and **76**. A run that reports test failures is exactly one
that exits non-zero, so **the failing runs are precisely the ones whose output moves.**

That single fact explains four different answers to one question:

| implementation | reads | answer | why it is wrong |
|---|---|---|---|
| broad regex over the whole record | everything | 72 | also matches the envelope's own `"status": "error"`, and pytest exits non-zero when it collects nothing |
| broad regex, loosened | everything | 52 | same, differently tuned |
| strict markers plus a vacuous filter | stdout, stderr, error_message | 41 | closest, but 13 tasks resist classification |
| strict markers, stdout only | stdout | 13 | silently blind to all 76 moved runs |

None of the four looked broken from its output. Each printed a complete, plausible table, which
is the §4.4 signature exactly — and this instance is on the **measurement** side rather than the
agent's, which is the strongest evidence in the paper that the class is not about agents at all.
It cost four implementations, three sessions and two published numbers to find, and the rule that
would have caught it immediately is one the paper already states: read what the outcome codes
mean before counting them.

The canonical classifier is `kaggle/audit_verification.py`, and its definitions are written into
the script so this stops moving: a test run is a `run_command` mentioning pytest or unittest;
classify from the command text plus stdout and stderr when present, otherwise `error_message`,
never from `status` or `error_type`; a task's outcome is its last non-vacuous run, because that is
the signal it held when it chose to submit; vacuous and unknown are printed as their own classes
rather than folded away. It reconciles to all 129 tasks, which no earlier count did.


---

## 8. If the pending arm lands before submission

The competition session's next 129-task arm carries **four unmeasured prompt and config changes
at once**: the locate query guard, the step 6/7 retry rule, the edit-size rule, and the
collected-nothing guard. It is a test of a configuration against v21's 10/129, **not a test of
any hypothesis**, and a gain cannot be attributed to any single change.

So if it lands in time, the paper may report it **only** in that form: as a configuration
result with the four changes named, against the two-run pooled anchor and inside the §4.1 noise
band unless it moves by more than roughly 11 points. It must not be written as evidence for any
one of the rules. The ablation order the competition session recorded, if it ever runs one, is
the locate guard first (its 63.2% is observational), then the retry rule (known downside: 3
tasks resolved while submitting on red), keeping the edit-size and collected-nothing rules,
which rest on 394 calls and 28 tasks respectively.

**The manipulation check is pre-registered for once, rather than reconstructed afterwards.** The
arm's check is whether the all-vacuous class shrinks from 28, which `audit_verification.py`
already reports. If it does not shrink, a null on the retry rule is uninterpretable, because 28
of 129 tasks cannot respond to an instruction about failing tests at all. That is §4.3's rule
applied before the run instead of in hindsight, and it is the first time on this project that
has happened.

**Default if it does not land:** say nothing. The paper is complete without it, and §6 already
records I1 as tested-and-null under a query distribution we have since changed.

### A third instance for the conclusion's thesis

Two of our shipped prompt rules trace back to our own bad numbers rather than to the model:
the edit-size rule ("keep `old_string` to one line") came from a monotonic gradient that was an
artifact of counting statusless calls in the denominator, and it pushed edits into the band with
the highest failure rate; and the canned example query was added to fix a real defect and became
the next one. The conclusion now names three instances where the cause was our own prose, which
is a stronger and more specific claim than the two it carried before.
