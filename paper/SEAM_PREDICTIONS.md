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
