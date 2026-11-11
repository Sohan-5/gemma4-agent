# Pre-registered predictions for the seam audit

Written and committed **before** `kaggle/seam_audit.py` was run against any trace directory.
The detector itself was committed first, in `aaf7363`, and this file is committed next; the
results go in a third commit. The order in git is the evidence that these are predictions
rather than descriptions.

**Why bother.** The paper's weakest point is the obvious objection: six seam failures found in
our own code is a catalogue, not a general claim. If the class is real, a detector built from
those six should find instances in runs **nobody has examined** — and we should be able to say
in advance where. Anything else is hindsight.

**What has and has not been looked at.** Eleven run directories hold traces (325 traces in
total). Of these, v5, v6, v8 and v9 were audited for the locate defect **only** (`audit_locate.py`,
which counts no-match and self-index outcomes); they have never been examined for escapes,
vacuous verification, harness artefacts, prose tool calls, or which query was sent. v3 and v7
have never been audited at all. So the test below is five signatures across six
previously-unexamined runs, plus a check that the detector reproduces what is already known
where it is known.

| signature | what it detects |
|---|---|
| S1 | the skill resolved its search root outside the repository |
| S2 | literal escape sequences arrived in tool arguments |
| S3 | the harness rejected a skill invocation or its metadata |
| S4 | harness-generated files were indexed as repository code |
| S5 | a documentation example was sent as a real argument |
| S6 | a verification step that verified nothing, read as a pass |
| S7 | tool calls emitted as prose rather than as tool calls |

---

## The predictions

`fire` = I expect at least one hit. `none` = I expect zero. **Bold** marks the ones that are
genuinely novel — no one has looked, and I could be wrong.

| run | config | S1 | S2 | S3 | S4 | S5 | S6 | S7 |
|---|---|---|---|---|---|---|---|---|
| v3 | first smoke test, 4 tasks | fire | **none** | **fire** | none | **fire** | **none** | none |
| v5 | full, 32 | fire | **fire** | fire | none | **fire** | **fire** | none |
| v6 | full, 32 | fire | **fire** | fire | none | **fire** | **fire** | none |
| v7 | **no_skill**, 32 | **none** | **fire** | **none** | **none** | **none** | **fire** | none |
| v8 | pipeline, 32 | fire | **fire** | fire | none | **fire** | **fire** | none |
| v9 | pipeline repeat, 32 | fire | **fire** | fire | none | **fire** | **fire** | none |
| v20 | probe after the path fix, 4 | none | none | fire | fire | fire | **none** | none |
| v21 | full, 129 | none | fire | fire | none | fire | fire | none |
| v22 | edit-lines probe, 8 | none | fire | fire | none | none | **fire** | none |
| v23 | density adapter, 8 | none | **none** | **none** | none | none | **none** | **none** |
| v24 | random adapter, 8 | none | **none** | **none** | none | none | **none** | fire |

## The reasoning, so a wrong prediction is diagnostic rather than embarrassing

**S1 should track the `/workspace` defect exactly.** It was present from the first commit and
fixed in `acf01aa`. So it should fire in every pre-fix run that used the skill — v3, v5, v6, v8,
v9 — and be absent from v20 onwards. v7 ran `no_skill`, so the skill was never invoked and
nothing can fire. If S1 fires in v20 or later, the fix did not do what FINDINGS 25 claims.

**S5 is the prediction worth making.** The canned example string was in our first commit, so
every run carried it, but while the localiser was broken the query did not matter and nobody
read it. If the class is real and latent, **S5 should fire in v3, v5, v6, v8 and v9** — meaning
the query defect was present and invisible for five runs before FINDINGS 29 found it in v21.
That would make it a defect we shipped for weeks while looking straight past it, which is a
stronger statement than finding it once. It must not fire in v22–v24, whose prompt carries the
placeholder instead.

**S2 should be a model habit, not a configuration.** The harness has its own unescape fallback,
which rescued 19 of 202 successful edits in v21 — so escaped arguments arrive routinely. I
therefore expect it in every run with a reasonable number of edits (v5–v9, v21, v22) and not in
the 4-task runs, where there may simply be too few edit calls to catch one.

**S4 should be unique to v20.** The harness wrapper file only becomes visible once the skill is
searching the real workspace, which is true from `acf01aa`, and the hidden-file skip landed
immediately after v20. One run wide.

**S6 should be everywhere the agent runs tests.** Pointing pytest at a path that holds no tests
is a model behaviour, not a config, and it was 28 of 129 tasks in v21. I expect it in all the
32-task runs including v7. I expect it absent from v23 and v24, where the adapter barely acted
at all — v24 averaged 0.1 tool calls per task, so it cannot have run a test.

**S7 should be unique to v24.** The mangled `<|tool_call>` delimiters are a training-time
artifact of the random-selection adapter. v23's adapter over-narrated but did emit real tool
calls, 5.8 per task, so prose tool calls should not appear there.

## How this gets scored

Counted as: cells correct / cells predicted, over the whole table, and separately over the
bolded novel cells only. The novel-only figure is the one that matters; the rest mostly checks
that the detector reproduces known results.

**Committed to reporting whatever comes back**, including a poor hit rate. A detector that
cannot predict where its own defect class appears is a weaker contribution than one that can,
and saying so is the point of pre-registering.

---

# Results, scored against the table above

Run in commit order after the predictions: detector `aaf7363`, predictions `d4b998d`, these
results third. Command: `python -I kaggle/seam_audit.py --all`.

| run | predicted to fire | actually fired | cells right |
|---|---|---|---|
| v3 | S1 S3 S5 | S2 S6 | 2/7 |
| v5 | S1 S2 S3 S5 S6 | S2 S3 S5 S6 | 6/7 |
| v6 | S1 S2 S3 S5 S6 | S1 S2 S3 S5 S6 S7 | 6/7 |
| v7 | S2 S6 | S2 S6 S7 | 6/7 |
| v8 | S1 S2 S3 S5 S6 | S1 S2 S3 S5 S6 | **7/7** |
| v9 | S1 S2 S3 S5 S6 | S1 S2 S3 S5 S6 | **7/7** |
| v20 | S3 S4 S5 | S3 S4 S5 | **7/7** |
| v21 | S2 S3 S5 S6 | S1 S2 S3 S5 S6 S7 | 5/7 |
| v22 | S2 S3 S6 | S2 S3 S6 | **7/7** |
| v23 | none | S2 S6 S7 | 4/7 |
| v24 | S7 | S7 | **7/7** |

**64 of 77 cells (83%). Of the 30 cells marked novel, 23 (77%).**

## The three things that matter more than the rate

**1. The S5 prediction held, and it means the defect was live and invisible for four runs.**
The canned documentation query fired in **v5, v6, v8 and v9** — 14 to 16 tasks in each — exactly
as predicted. Nobody had ever read those runs' queries, because the localiser was broken anyway
and returning nothing. So the query defect of FINDINGS 29 was not introduced late: it was shipped
from the first commit, sent on most calls in four consecutive 32-task runs, and masked by a
second defect sitting in front of it. One defect hid another for weeks.

**2. The detector shipped with a signature that could never fire, and only the pre-registration
caught it.** S3 was predicted in eight runs and fired in **zero**. The cause is the defect the
detector exists to find: a tool-level rejection is returned as `error` plus `error_code`, with no
`stdout` and no `error_message`, so the reader — which looked at three field names — was blind to
a fourth. Fixed, S3 fires in seven runs, matching what was independently known (v5: 2 calls,
v6: 3, v8: 8, v9: 9, v21: 22). **Without the prediction, zero hits would have read as "no
metadata defects in those runs": a complete, plausible, wrong answer from a tool built to prevent
exactly that.** Four field names for one concept is now the clearest statement of the class we
have.

**3. S7 pre-dates every adapter, which corrects FINDINGS 40.** Prose-emitted tool calls fire in
v6, v7 and v21 — all with **no adapter at all**. FINDINGS 40 attributed the mangled
`<|tool_call>` delimiters to something learned at training time; v7 predates any training, so the
behaviour is in the base model and the adapter only made it total. Honest magnitude: at n=129 it
is **4 model turns across 4 of 129 tasks**, so it is a real but minor loss channel, not a major
one. The correction to the attribution is the finding, not the size.

## Where the predictions were wrong, and what that says

**v3 scored 0 of 4 novel cells.** I expected the first smoke test to look like the other pre-fix
runs; it looks like nothing else. Four tasks is too few for the signatures that need volume, and
my reasoning about it was simply wrong rather than nearly right.

**v23 scored 1 of 4.** I assumed an adapter that barely acted could not trip anything, and S2,
S6 and S7 all fired. "It did too little to fail" was lazy, and the trace disagreed.

**S1 did not fire in v3 or v5** though the `/workspace` defect was certainly present in both. The
signature detects self-indexing and an explicitly reported root, and in those runs the skill more
often returned a bare "no matches" with nothing to key on. So S1 under-detects: absence of the
signature is not absence of the defect, and the audit output should be read as a floor.

## What this does and does not establish

It establishes that the class is **detectable in runs nobody examined**, and **predictable in
advance** at 77% on the novel cells — which is the answer to the obvious objection that six
defects in our own code is a catalogue rather than a general claim.

It does not establish that the signatures are complete or that absence means safety. S1
under-detects by construction, S3 was dead until a prediction exposed it, and all 11 runs come
from one harness and one model.

---

# Second pre-registration: the locate query guard (written before the arm is run)

The paper's one outstanding experiment. §3.4 shows the localiser working and not helping, because
the agent sent our documentation's example query in 77 of 119 calls; the split says a
self-written query is worth 63.2% hit@3 against 21.1%. The guard — a placeholder in `SKILL.md`
and `prompts/system.md` instead of a copyable example, plus a refusal in `locate.py` when the
query matches the documented example — has been built and unit-tested, and **never measured
in-harness**. This records what we expect, before the run exists.

**Configuration that would test it.** v21's config plus the query guard and nothing else. The
current `submission/` carries four unmeasured changes, so an arm built from it cannot attribute
a gain; the single-variable build is v21's tree (`acf01aa`) with only the guard applied.

## Predictions

| # | prediction | what would refute it |
|---|---|---|
| P1 | **canned-query rate falls from 77/119 to under 10%** | the model copies the placeholder instead, or invents another fixed string |
| P2 | **in-harness file hit@3 rises from 29.5% pooled to above 45%** | queries become self-written but no better — the 63.2% was selection, not causation |
| P3 | gold-file contact rises from 71/129, but stays inside the noise band | a move beyond ~11 points either way |
| P4 | **resolved does not move** (10/129, ±11 points) | a real gain, which would be the paper's first |
| P5 | the vacuous-verification class stays near 28/129 | the guard changes test selection too, which it should not |

**P1 is the manipulation check and P2 is the outcome.** If P1 fails, P2 is uninterpretable and
the arm measures nothing — the same structure as the edit-discipline null in §3.5, which is why
it is registered first rather than reconstructed afterwards.

**P4 is the honest expectation, and it is unflattering.** Better retrieval did not convert in
the data we have: 6.6% resolved with copied queries against 5.3% with self-written. So we expect
the guard to fix the *localiser* and not the *score*, which would make it the fourth intervention
to move its mechanism without moving the outcome. We would rather say that now than claim the
gain afterwards if it appears.

**What each outcome gives the paper.** P1 and P2 confirmed: a measured, predicted improvement in
retrieval quality, detectable at call level where `resolved` could never detect it — the paper's
own methodological argument used constructively. P1 confirmed and P2 refuted: the 63.2% was
selection bias, and §3.4's honesty note was right to flag it. P1 refuted: a 4B model copies
whatever example it is shown, including a placeholder, which is a stronger version of the
finding than the paper currently makes.

## Results of the second pre-registration

The arm that ran was **not** the single-variable build requested: it carries all four prompt
changes (locate guard, collected-nothing guard, 2–8-line edit rule, retry rule), because it was
already running before the request was sent. So P1, P2 and P5 remain valid as manipulation
checks — each targets a different change — while P3 and P4 cannot be attributed to any single
one. Config difference verified from the traces before anything was analysed
(`kaggle/audit_repeat.py`): the prompt is 4,759 characters against v21's 3,294.

| # | prediction | result | verdict |
|---|---|---|---|
| P1 | canned-query rate below 10% | the canned string is **gone**; 143 distinct queries of 188, mean length 6.8 words against 2.4 | **confirmed** |
| P2 | in-harness hit@3 above 45% | **29.5% → 70.0%** (hit@1 18.9% → 50.0%), above the 60.5% offline benchmark | **confirmed, and exceeded** |
| P3 | gold-file contact rises, inside the noise | **71 → 90 of 129, McNemar p=0.001** | **refuted — it is significant** |
| P4 | resolved does not move | 10 → 13, p=0.508 | **confirmed** |
| P5 | vacuous class stays near 28 | **28 → 8** | refuted, by the collected-nothing guard, which the P5 counterfactual did not include |

### What this establishes, and what it does not

**The paper's first significant outcome.** Gold-file contact 71 → 90 at p=0.001, with its
mechanism confirmed in advance: the queries stopped being copied (P1), retrieval quality roughly
doubled (P2), and contact with the right file followed. The other three changes do not plausibly
affect retrieval, so the chain is attributable to the query guard even though the arm is not
isolated.

**And it confirms the repair gate rather than refuting it.** Retrieval quality went from 29.5% to
70.0% hit@3 — better than the offline benchmark, because an agent writing identifiers beats the
raw problem statement — and **resolved still did not move** (10 → 13, p=0.508). Localisation was
never the binding constraint. That is the paper's central empirical claim, now tested by
intervention rather than inferred from a decomposition.

**The edit-size rule moved its target and made things slightly worse.** Single-line edits fell
from 125 of 394 calls to 45 of 430, and non-uniqueness failures fell from 68 to 26 — the
mechanism the U-shape predicted. But overall edit failure went **48.7% → 51.9%**, because
`old_string not found` rose from 121 to 196: the model traded uniqueness failures for
reproduction failures at no net gain. The U-shape was correlational, we said so in the
claims-not-made table, and acting on it has now been measured and did not pay. That is the
fourth intervention in this project to move its mechanism without moving its outcome.

**A new minor defect.** 15 of 188 locate calls sent an **empty** query. The guard removed the
copied example without giving the model a rule for what to send when it has no identifiers.
