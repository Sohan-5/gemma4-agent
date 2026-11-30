# Gemma 4 Agent Project: Full Context Handoff

As of Oct 22, 2026 · Owner: Sohan

We are entering Google's Gemma 4 Developer Agent competition on Kaggle, targeting the $10,000 small-model prize with Gemma 4 E4B, and writing a paper for the paper track from the same experiments. This file holds everything a new session needs to continue.

## Working rules for Claude in this project

- The user is new to these topics. Explain every change in plain words: what changed and why, before handing over files.
- Work to a Kaggle-grandmaster standard: validation first, levers ranked by payoff per hour, honest about noise and risk.
- Never present numbers that were not measured. Label estimates as estimates.
- GPU time is scarce (30 h/week Kaggle quota; L4x4 counts double). Ask before proposing anything that spends a lot of it, and give a quota estimate.
- After changing anything in `submission/`, regenerate the notebook with `python kaggle/build_nb.py` and rebuild the zip (see "Common commands").
- Keep this file current: update "What is built so far" and the next-steps checklist when things change.

## Division of work across sessions (set Nov 7, 2026)

Two sessions share this repository. Keep to your own lane; both commit to `main`, so pull
before writing and keep commits scoped to your own files.

| | competition session | paper session |
| --- | --- | --- |
| owns | `submission/`, `kaggle/build*.py`, `runs/`, `FINDINGS.md` | `paper/` |
| spends | Kaggle GPU quota (30 h/week) | **no Kaggle quota, no money** - CPU on the user's laptop |
| goal | resolve rate on the hidden set, Dec 2 | the 3,000-word Writeup, Nov 11 |

- **The competition session does not write the paper.** It records measurements in
  `FINDINGS.md` and the paper session reads them from there.
- **The paper session does not spend Kaggle quota.** Everything it needs is already
  committed: per-task CSVs and traces under `runs/`, and the analysis scripts
  `kaggle/{audit_locate,audit_edits,locqual,split,queries,locate_bench}.py`, all of which
  are CPU-only and run offline against `runs/`.
- Competition work takes priority when the two conflict (user, Nov 7).
- The user's laptop GPU (Lenovo Legion 7 16IAX10) is **still unmeasured**. Nothing in the
  paper's remaining work needs a GPU; a local 129-task E4B run is not a substitute for a
  Kaggle arm and should not be assumed feasible until the VRAM is checked.

## Common commands

```bash
# rebuild the experiment notebook from submission/
pip install nbformat && python kaggle/build_nb.py

# package the submission (agent.yaml must be at the zip root)
cd submission && rm -f ../submission.zip && zip -qr ../submission.zip . -x '*__pycache__*' && cd ..

# same thing without the `zip` binary (Windows dev box has no zip)
python -I -c "import zipfile,os;z=zipfile.ZipFile('submission.zip','w',zipfile.ZIP_DEFLATED);[z.write(os.path.join(r,f),os.path.relpath(os.path.join(r,f),'submission').replace(os.sep,'/')) for r,d,fs in os.walk('submission') if d.__setitem__(slice(None),[x for x in d if x!='__pycache__']) is None for f in fs];z.close()"

# try the locate skill on any Python repo
python3 -I submission/skills/locate/scripts/locate.py --root /path/to/repo "identifiers or 'error message' from the issue"
```

## Project layout

```
gemma4-agent/
├── CLAUDE.md                      # this file
├── submission/                    # what gets zipped and uploaded to Kaggle
│   ├── agent.yaml
│   ├── eval_config.yaml
│   ├── configs/sampling.yaml
│   ├── prompts/system.md
│   └── skills/locate/{SKILL.md, scripts/locate.py}
└── kaggle/
    ├── gemma4-agent-dev-eval.ipynb  # experiment notebook, run on Kaggle L4x4
    └── build_nb.py                  # regenerates the notebook from submission/
```

The competition data, model weights and GPUs live on Kaggle, not locally. Code is written here and run on Kaggle.

## Goal, prizes and deadlines

Primary target: the small-model prize. Secondary: a paper-track paper built from the same experiments.

| Competition | What counts | Prize we target | Deadline (11:59 PM UTC) |
| --- | --- | --- | --- |
| [Gemma 4 Developer Agent](https://www.kaggle.com/competitions/gemma-4-developer-agent) (main) | % of hidden tasks whose patch passes the tests | Small Model Prize, $10,000: best submission using Gemma E2B or E4B; must be one of the team's two final picks | Entry and team merger Nov 25; final submission Dec 2 |
| [Gemma 4 Developer Agent Paper Track](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper) | 5 equal criteria: Novelty, Quality (generality), Relevance, Verifiability, Clarity; ties go to the earlier entry | Best Paper $15k, Best New Resource $10k, Best New Application $10k | Nov 12 |

- Main-track prizes are $37k, $18k and $10k for places 1 to 3; the small-model prize is a bonus on top.
- Paper: a Kaggle Writeup of at most 3,000 words with title, subtitle, abstract, introduction, methods and experiments, and related work. A public notebook is optional but strongly helps Verifiability. The work must be unpublished, and the track is non-archival.
- Plan to submit the paper on Nov 11. 11:59 PM UTC on Nov 12 is 3:59 PM Pacific.
- **Leaderboard as of Nov 17 (measured, 5,998 teams):** top 0.29; 14 teams at 0.24; **median 0.15**.
  Distribution is dense through the middle - 0.20 x539, 0.18 x1147, 0.17 x1084, 0.15 x850 - which
  looks like a widely shared public solution rather than 2,000 independent agents. Our first
  scored submission (ref 58465480, prompt cb9506) is **0.06, about rank 5081 of 5998.**
  **The board cannot resolve our work (FINDINGS 76).** Three BYTE-IDENTICAL submissions of
  cb9506 scored 0.06 (58465480), 0.05 (58653612) and 0.03 (58883664): range 0.03, which is 64%
  of their mean and about 1.8 tasks on a ~60-task split. The 0.01 floor quoted between Nov 21
  and Nov 26 was a range estimated from two points and is withdrawn. Consequence, pre-registered
  before the third score landed: **select on the 129-task dev set, never on the leaderboard**,
  and read our rank as a band rather than a position.
  The Oct 20-21 figures this line used to carry (main top 0.24, small-model top 0.06) are stale:
  0.06 was the small-model *top* then and is far below the main median now.
  Caveat that matters for our actual target: the board does not show which base model a team used,
  so our standing for the **small-model prize** (E2B/E4B only) is unknown from this data.
  Public notebooks worth reading before any further spend: `flexonafft/gemma-4-budget-aware-coding-agent-v2`
  (717 votes), `verracodeguacas/gemma-4-agent-budget-fit-single-agent` (247),
  `romanrozen/gemma-eda-baseline-for-a-start-lb-top-1` (261).

## About the user

- New to these topics but wants expert-level work: act as a Kaggle grandmaster and explain everything in plain words.
- Before handing over any new file, explain what changed and why (chain of thought, not just the result).
- Compute: ~30 hours of Kaggle GPU quota **per week, resetting weekly** - not a project-wide pot.
  L4x4 uses quota at 2x, so about 15 real L4 hours each week. Counting from Oct 25: roughly
  75 quota-hours before the paper (Nov 11) and ~165 before the final submission (Dec 2).
  A full 129-task E4B run is ~4-6 quota-hours, so a complete 2x2 ablation (~20 h) fits inside
  one week. The binding constraint is the weekly ceiling, not the total.
  Unverified: whether submission scoring draws from the same quota, the exact L4x4 multiplier,
  and the per-session cap. Quota is only visible in the Kaggle UI, not the API. A Lenovo Legion 7 16IAX10 laptop; its GPU and VRAM have not been checked yet.
- Playbook lessons from the user's Hackathon project: a novel, specific idea; make the sponsor's technology essential; visible proof a judge can check in a minute; honest limits; submit early.

## Competition rules and harness facts

The submission is a declarative config, not code: a `submission.zip` with `agent.yaml` at its root, compiled into Google ADK agents and run by the `swegemma` harness. Full details are in `HARNESS_README.md` in the competition data.

**Data** (`/kaggle/input/competitions/gemma-4-developer-agent/`)

- `tasks.jsonl`: 129 public dev tasks from fastapi, rich, requests and httpx. Fields: `instance_id`, `repo`, `base_commit`, `problem_statement`, `hints_text`, `patch` (reference fix), `test_patch`, `created_at`.
- `snapshots/`, `graphs/` (NetworkX AST call graphs, node ids like `pkg.module.Class.method`), `embeddings/` (256-d float32 per node), `wheels/`, `docker/`, `sample_submission/`, `HARNESS_README.md`.
- Hidden test set: about 120 tasks from **private repositories**, split evenly between public and private leaderboards. Each was checked to be passable, or within one test of passing, by a frontier model.
- Wheelhouse dataset: `/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse`. Model weights: `/kaggle/input/models/google/gemma-4/other/<model>/2`.

**Models and hardware**

- Allowed: `gemma-4-31b-it-qat-w4a16-ct`, `gemma-4-12b-it-qat-w4a16-ct`, `gemma-4-e4b-it-qat-w4a16-ct`, `gemma-4-e2b-it-qat-w4a16-ct`. One base model per submission; every agent and sub-agent uses it.
- LoRA adapters allowed: `adapters/<name>/adapter_config.json` + `adapter_model.safetensors`, rank up to 128, different adapters per agent, total unpacked submission under 3 GiB.
- Scoring machine: 4× L4 (96 GB), vLLM with tensor parallel 4, `max_model_len` 32,768. The 12B needs `--hf-overrides` (already in the notebook).
- Allowed file extensions: .yaml, .yml, .md, .txt, .py, .json, .safetensors.

**Budgets and limits**

- 12 hours total for all tasks, including sandbox setup but excluding validation: about 6 minutes per task.
- Per-task budgets go in `eval_config.yaml` under `evaluation:`: `max_time_minutes`, `max_tool_calls`, `max_turns`, `timeout_seconds`.
- The sample submission uses 1 minute and 10 tool calls; in the getting-started run both tasks timed out with no patch.
- Sandbox: offline, 4 GiB RAM, 2 vCPUs per container. Command output capped at 5,000 characters. `read_file` capped at 150 lines and 10,000 characters per call.
- Generation: `max_output_tokens` up to 32,768 (default 16,384); `thinking_config.thinking_budget` up to 32,768 (default 4,096).
- Context compaction runs every 15 events, with a token threshold of 14,336.
- One submission per day, plus a limit on pending submissions; scoring queues have taken days.

**Tools available to the agent**

| Tool | Notes |
| --- | --- |
| `run_command(command)` | bash in /workspace; per-command timeout |
| `read_file(filepath, start_line, end_line)` | 1-indexed, inclusive |
| `edit_file(filepath, old_string, new_string, allow_multiple)` | exact, then whitespace-flexible, then regex matching; must be unique |
| `write_file(filepath, content)` | creates parent folders |
| `get_code_neighbors(node, edge_type, max_neighbors)` | callers and callees in the graph |
| `get_code_subgraph(nodes)` | induced subgraph |
| `search_similar_code(query, k)` | embedding search; the embeddings are broken (see findings) |
| `get_status()` | free; budget left |
| `submit_patch()` | free; ends the task after the current turn |

Skills: a directory with `SKILL.md` (YAML frontmatter `name:`) plus `scripts/` and `resources/`, run through `run_skill_script` and `load_skill_resource`. Agent classes: `LlmAgent`, `SequentialAgent`, `ParallelAgent`, `LoopAgent`; `agent_tool` sub-agents; `output_key`; `include_contents: none`. Session state `{problem_description}` and `{hints}` can be used inside instructions.

**Gotchas** (each one silently breaks a patch)

- Edits to tests, `conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg` or `tox.ini` are stripped before grading.
- Any scratch file left in /workspace ends up in the patch. Use /tmp.
- No `pip install`, no internet.
- After 3 consecutive turns without a tool call, the harness nudges the agent, then ends the task.
- The patch is taken from `git diff` even if the agent never calls `submit_patch`.

## What we have learned so far

**Superseded by our own runs — kept for provenance.** This section records what we believed
going in, from other entrants and from papers using different models. Two of the three claims
below did not survive first-hand measurement: search is *not* the bottleneck (the largest
failure band is right-place-wrong-patch in all five live runs), and the embeddings are
anisotropic and repairable rather than broken. See FINDINGS.md and EXPLAINER.md section 9.

- **Embeddings are near-uniform.** Mean pairwise cosine is 0.80, with p90 at 0.99 and p99 at 1.00, per another entrant. The getting-started notebook shows unrelated functions at 0.9996 similarity. So `search_similar_code` is close to useless.
- **59 of the 127 task commits have no released graph** ([SWE-GraphBench](https://github.com/natemeton-hub/swe-graphbench)).
- **Keyword search beats graph methods offline.** BM25 over file contents reaches 69.0% file recall@20; the best graph-node method reaches 53.3% function recall@20. Graphs help only as expansion after a keyword ranking.
- **Dev patches are small.** 128 of 129 modify existing files, and the median patch touches 1 file.
- **The public leaderboard is noisy.** About 60 tasks, so one task is about 1.7 points. Identical submissions get different scores, since LLM inference is not deterministic.
- **Compute matters at the top.** A top competitor believes the main top-10 needs about $1,000 of compute or a private cluster. The small-model board is far less crowded.
- **Prior work on Gemma 4 E4B:** as a localizer it raised other models' resolve rate ([Loc2Repair](https://arxiv.org/abs/2606.30963)). As an explorer it kept about 87% of the best explorer's Hit@3 at 82% less agent time ([IssueLoc](https://arxiv.org/pdf/2608.29675)).
- **Earlier plan dropped:** offline mention-distance tiers plus a PageRank retriever. Hop-distance tiers already exist in LocAgent, and two public entries already benchmark static retrieval on these 129 tasks.

Set aside: the user also looked at the "Name That LLM" Kaggle competition (18-way authorship attribution, balanced accuracy). It is handled elsewhere and is not part of this project.

## What is built so far: files and status

A complete E4B submission and an experiment notebook exist. **Neither has run on Kaggle yet**, so the first job is a 4-task smoke test. Read the files in `submission/` for exact contents.

- **`agent.yaml`**: model `gemma-4-e4b-it-qat-w4a16-ct`; skill `skills/locate`; tools `run_command`, `read_file`, `edit_file`, `write_file`, `get_code_neighbors`, `get_status`, `submit_patch`. `search_similar_code` is dropped (broken embeddings), `get_code_subgraph` is dropped (rarely useful), and `get_code_neighbors` is kept because the bug is sometimes one call away.
- **`eval_config.yaml`**: 6 min, 60 tool calls, 75 turns, 90 s command timeout (raised from
  5 min / 45 calls at v5; the stale figures were corrected Nov 29, FINDINGS 82). 12 hours for about 120 tasks is about 6 minutes each; a tight tool-call cap stops small-model loops.
- **`configs/sampling.yaml`**: temperature 0.2, top_p 0.95, max_output_tokens 4096, thinking_budget 1024, include_thoughts true.
- **`prompts/system.md`**: a 6-step recipe (FIND with locate, READ the line range, CHECK THE TESTS, EDIT minimally, VERIFY with targeted pytest, SUBMIT always). Rules: no test or config edits, no pip, scratch in /tmp, no repeated commands, an edit by 25 tool calls, submit by 40.
- **`skills/locate/`** (`SKILL.md` + `scripts/locate.py`, standard library only):
    - Parses every non-test `.py` file with `ast` and builds one search document per function or class. The name counts triple, plus module path, identifiers, docstrings and string literals.
    - Ranks them with BM25. Exact phrases and dotted identifiers from the query get bonuses (+8 if found in the body, +12 if the name matches).
    - Skips tests, docs, examples and build directories. Prints the top 5 files and the top 12 definitions as `file:start-end kind name (score)`.
    - Tested on `requests` 2.31.0 with 3 real past issues: the right function ranked 1st, 1st and 3rd, in about 0.1 s.
- **`kaggle/gemma4-agent-dev-eval.ipynb`** (generated by `kaggle/build_nb.py` from `submission/`):
    - Settings: `MODEL_NAME` (default E4B), `CONDITION` (`full`, `no_skill`, `no_graph`, `bare`), `N_TASKS`, `CONCURRENCY`.
    - Writes the submission files with `%%writefile`, then generates `agent.yaml` and adjusts the prompt per condition. Checked locally: all 4 conditions produce a consistent config.
    - Installs the harness from the wheelhouse, picks a fixed repo-balanced round-robin task subset so runs are comparable task by task, starts vLLM, and runs `Evaluator.evaluate_task` in a thread pool.
    - Saves `results_<run>.csv` with resolved, tool_calls, seconds, patch_chars, patched_files, gold_files, touched_gold_file and error. Ends by packaging `submission.zip`.
    - Risk: concurrency uses `asyncio.run` inside threads, which differs from the official notebook's single-task loop. If it errors, set `CONCURRENCY = 1`.

## Measured locally (Oct 23, 2026) — no GPU used

Everything below is measured on this laptop against all 129 dev tasks, not estimated.
Reproduce with `kaggle/locate_bench.py` and `kaggle/locate_queries.py`.

**Repos come from GitHub clones, not `snapshots/`.** `snapshots/` is 20.02 GiB of the
22.42 GB dataset (129 per-commit tarballs). All 129 `base_commit`s resolve in ordinary
blobless clones of the four repos totalling 124 MB — 165x smaller, same file contents.
Full dataset breakdown: snapshots 20.02 GiB, embeddings 446 MiB, graphs 403 MiB,
wheels 27 MiB, everything else ~2.5 MiB.

**`locate` baseline hit@k** (query = raw problem statement):

| level | hit@1 | hit@3 | hit@10 |
| --- | --- | --- | --- |
| file | 40.3% | 60.5% | 78.3% |
| function | 26.4% | 40.3% | 58.1% |

Per-repo function hit@3: requests 9/13, httpx 1/1, fastapi 25/67, rich 17/48. The skill
was originally tuned on 3 `requests` issues and is strongest there; the two repos holding
89% of the dev set are its weakest.

**Query tuning is a dead end (negative result).** Five query styles (raw, first 600 chars,
code identifiers only, code+prose, code weighted x3) all land within 4 points at hit@3.
Paired McNemar vs raw: best is code+head at +5/-2, exact p = 0.45. Nothing is significant.
Union ceiling — an oracle picking the best style per task — is only 46.5% at hit@3, and
38.0% of tasks are unfound by *every* style at hit@10. The ceiling is in the ranking, not
the query. This demotes lever 5 as originally conceived.

**Where the 129 tasks are lost:**

| band | share | implication |
| --- | --- | --- |
| gold file in top 10, gold function not | 20.2% | recoverable by grepping inside the right file |
| gold file not in top 10 at all | 21.7% | needs a different retrieval mechanism |
| gold patch creates a brand-new file | 11 tasks | `locate` cannot rank what does not exist |
| problem statement names a `.py` path outright | 10.1% | read the path from the issue first |

**Embeddings: measured here, not inherited (Oct 24).** Sampled the real `.npz` files for
fastapi, requests and rich. Raw mean pairwise cosine 0.760 / 0.864 / 0.900 with p99 ~1.000,
so the anisotropy claim is confirmed first-hand. But "broken" is the wrong word: mean-centering
alone drops mean cosine to 0.018-0.131, and soft-ZCA whitening reaches 0.007-0.012 with p90
0.21-0.39, in about a second of CPU. The embeddings are anisotropic and repairable, not noise.
Provenance note: the earlier "embeddings are broken" claim came from other entrants' runs with
larger models; we had not checked it ourselves.

The decisive reason to drop `search_similar_code` is different and model-independent: per
HARNESS_README.md 6.3 the sandbox has no live embedding server, so the tool takes a *symbol
name*, not free text. It cannot do issue-to-code search at all, only code-to-similar-code
expansion once a candidate already exists.

NOT YET TESTED (parked, CPU-only, ~446 MB download): whether `locate` top-k expanded by
whitened embeddings or call-graph neighbours beats `locate` alone, especially on the 21.7%
of tasks where the gold file is absent from locate's top 10. This is the paper's
embedding-repair arm.

**Other measured facts:** `hints_text` is empty in all 129 tasks (so lever 5's "use
hints_text" has nothing to tune against locally). Repo mix is fastapi 67, rich 48,
requests 13, httpx 1 — not balanced, so repo-balanced round-robin subsets are not
achievable. 0 of 129 gold patches touch test paths. 91 of 129 touch exactly one file.
`docs_src/` held 34 gold files across 15 tasks and was in `locate`'s skip list — fixed;
3 of those tasks were previously unwinnable. Google's own baseline prompt independently
says to edit code under `docs_src/`.

## Strategy: levers ranked, leaderboard plan

Validate locally first, then pull levers in order of payoff per hour; fine-tuning E4B is the one most likely to win.

**Validation rules**

- Choose ideas from local runs on all 129 dev tasks, never from public leaderboard rank.
- Report per repository. The hidden repos are unseen, so favor ideas that help across all four.
- Track the leading indicators for every run: patch submitted, patch touched the gold file, malformed tool calls, budget exhausted, resolved.
- Compare conditions on the same tasks (paired), and repeat key runs twice to measure noise.
- Score `locate` offline for free: on CPU, check whether a gold-patch function is in the top 3 across all 129 tasks.

**Levers, ranked**

| # | Lever | What it means | Cost | Expected gain |
| --- | --- | --- | --- | --- |
| 1 | Fixed pipeline | A `SequentialAgent` running find (read-only, writes `output_key`), then fix (`include_contents: none`, sees issue + located code), then check and retry | YAML and prompts only | Large; long open loops are where small models fail (Agentless) |
| 2 | LoRA fine-tune E4B on successful trajectories | Teaches tool-call format first, then behavior | GPU hours plus data work | Biggest overall |
| 3 | Reproduce the bug first | Repro script in /tmp: see it fail, fix, see it pass | Prompt only | Medium |
| 4 | Retry with undo | If tests fail, `git checkout` the file and try once more within budget | Config | Small to medium |
| 5 | Sharpen `locate` | Parse traceback file:line from the issue, use `hints_text`, tune offline | CPU | Small, free |

**Fine-tuning data**

- **Chosen route:** convert `nvidia/SWE-Hero-openhands-trajectories` (34,269 trajectories, CC BY 4.0, Qwen3-Coder-generated) to this harness's tools: `execute_bash` to `run_command`, `str_replace_editor` view/str_replace/create to `read_file`/`edit_file`/`write_file`, `finish` to `submit_patch`, drop `think`. Exclude fastapi, rich, requests and httpx rows.
- Clean route: run the 31B in this harness on non-dev tasks and keep only resolved runs (rejection sampling). Same family and license as the student.
- Use the exact Gemma 4 chat template and tool-call format that vLLM's `gemma4` parser expects.
- Never train on the 129 dev tasks; they are the validation set.
- Check the Rules tab on external data and every dataset's license first.

**Leaderboard plan**

- One submission per day, used as an experiment. Submit early in the day because of queues.
- Final two picks: the best E4B (keeps small-prize eligibility) plus the best overall, even if 31B.
- Expect a large public-to-private reshuffle at scores of 0.03–0.06.

## Paper plan

Working title: *What actually helps a 4B coding agent? Scaffolding, deterministic localization and distillation for Gemma 4 E4B.*

**Core experiment: a 2×2 ablation**, already wired into the notebook.

| Condition | locate skill | get_code_neighbors |
| --- | --- | --- |
| full | on | on |
| no_skill | off | on |
| no_graph | on | off |
| bare | off | off |

- **Extra arms:** fixed pipeline vs free agent; LoRA vs none; repaired embeddings (mean-centering or Soft-ZCA whitening, CPU-only) vs original. The last arm gives the sponsor's resources a fair, load-bearing test.
- **Failure decomposition:** for each failed task, classify it as wrong place, right place but wrong patch, budget exhausted, or malformed tool calls.
- **Statistics:** paired comparisons on the same tasks, McNemar tests, bootstrap confidence intervals, per-repo breakdowns and 2 repeats for noise. Borrow the design from the IssueLoc paper.
- **Proof artifacts:** public Kaggle notebook, per-task CSVs, `locate` hit@k benchmark, submission config.
- **Novelty claim:** nobody has published an in-harness ablation of these tools on Gemma's small models. Cite LocAgent for hop-distance difficulty and the two prior entries (SWE-GraphBench, Graph-Retrieval Benchmark) for offline retrieval.
- **Outline, 3,000 words:** abstract 150, introduction 400, related work 300, setup and data 400, methods 500, results 650, failure analysis 300, limitations and artifacts 300.

## Timeline and next steps

The paper is due Nov 11, a day early; main-track work continues to Dec 2.

| Dates | Work |
| --- | --- |
| Oct 23–24 | 4-task smoke test; offline `locate` benchmark on CPU; check rules on external data |
| Oct 25–28 | Baseline E4B on all 129 tasks plus the first leaderboard submission; build the fixed pipeline; assemble fine-tuning data |
| Oct 29–Nov 5 | Train the E4B LoRA; run paper comparisons, twice each |
| Nov 6–11 | Write the paper; submit Nov 11 |
| Nov 12–Dec 2 | Improve the LoRA with the 31B as teacher; choose the final two submissions |

GPU estimate, until real timings exist: about 4–6 hours of quota per full 129-task E4B run.

**Immediate next steps**

- [ ] Build the offline `locate` benchmark notebook (Kaggle CPU): score hit@1/3/10 against gold-patch functions across 129 tasks
- [ ] Build the fixed-pipeline submission variant (find, fix, check), explained before the files are delivered
- [ ] User runs the notebook with `N_TASKS = 4`, `CONDITION = 'full'` and reports errors
- [ ] Check the Rules tab on external data and dataset licenses
- [ ] Check the laptop GPU (Task Manager, Performance, GPU) and whether submission scoring uses quota

## Open questions and risks

- **Skill calls are unverified.** The exact way the agent calls `run_skill_script` (script path, how the argument is passed) has not been seen working. Check it in the smoke-test logs.
- **Concurrency is untested.** The thread-pool concurrency in the notebook has not been tested. Fallback: `CONCURRENCY = 1`.
- **Running past 12 hours** probably fails the whole submission. Keep about 20% margin.
- **Quota for scoring:** unknown whether submission scoring uses the user's GPU quota. Compare the quota before and after the first submission.
- **External data: resolved.** Rule 6a allows it if publicly available and free to all
  participants. Chosen: `nvidia/SWE-Hero-openhands-trajectories` (CC BY 4.0, generated by
  Qwen3-Coder, permissive source repos). `SWE-smith-trajectories` rejected: Claude-generated,
  so proprietary output terms sit upstream of its MIT licence. See FINDINGS.md section 8.
- **E4B may not follow the 6-step recipe reliably.** That is the main reason for the fixed pipeline and LoRA.
- **The 12-hour estimate assumes about 6 minutes per task;** real setup time per task is unknown.

## Research references

| Study | One-line finding | Used for |
| --- | --- | --- |
| [LogicLoc](https://arxiv.org/pdf/2604.16021) (Apr 2026) | Benchmarks are full of keyword hints; deterministic Datalog search is more accurate and cheaper | Core idea behind `locate` |
| [CodeScout](https://arxiv.org/abs/2603.17829) (Mar 2026) | RL-trained small agents with only a terminal localize well; 4B reached 68.5 file F1 on SWE-bench Verified | Simple tools; fine-tuning plan |
| [Loc2Repair](https://arxiv.org/abs/2606.30963) (Jun 2026) | File hints raised pooled resolve rate from 44.7% to about 49%; gold hints 52.4%; E4B was a localizer | Find-first recipe |
| [Cost-Effective Repository Exploration](https://arxiv.org/pdf/2608.29675) (Oct 2026) | Cheaper explorers keep 78–94% of quality at far lower cost; E4B tested | Choosing E4B; paired statistics |
| [Role of Fault Localization Context](https://arxiv.org/pdf/2604.05481) (Apr 2026) | Context quality beats quantity | Read only the located line ranges |
| [Gemma 4 Graph-Retrieval Benchmark](https://huggingface.co/datasets/HIMANSHUKUMARJHA/gemma4-graph-retrieval-benchmark) | Embeddings near-uniform; BM25 beats graph methods | Dropping embeddings |
| [SWE-GraphBench](https://github.com/natemeton-hub/swe-graphbench) | 59 of 127 commits lack graphs; rebuilt graphs | Graph gaps |
| [SWE-Explore](https://www.emergentmind.com/papers/2606.07297) (Jun 2026) | Line-level coverage separates the best explorers | Line ranges in `locate` |
| [LocAgent](https://arxiv.org/pdf/2503.09089) (2025) | Hop-distance task difficulty | Cite, do not claim |
| [SWE-Router](https://arxiv.org/abs/2607.00053) (Jun 2026) | Route on a partial trajectory, not the prompt | Related work |
| [Soft-ZCA whitening](https://arxiv.org/abs/2411.17538v2) | Whitening improves code embeddings | Embedding-repair arm |

Related docs (claude.ai): [Research Landscape](https://claude.ai/artifact/K1eoGntZC8huY7LTBjza7y), [Research Behind Our Small-Model Agent](https://claude.ai/artifact/GHBe4NT1RwPPUSswvdoSh5), [Winning Strategy](https://claude.ai/artifact/Cmxz5KdBSketMkYfLdroaZ), [Full Context Handoff](https://claude.ai/artifact/YRBvn1a3Ggmy3nXrnCLEza).
