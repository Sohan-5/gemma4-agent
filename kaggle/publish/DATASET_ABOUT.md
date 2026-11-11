# Paste this into the dataset's About box

The Kaggle CLI cannot set a description: `datasets version` uploads files and version notes
only, and `dataset-metadata.json` is read on create. So this has to be pasted once, by hand,
at https://www.kaggle.com/datasets/sohanw23/gemma4-e4b-agent-measurements/settings

## Subtitle

Per-task and per-call tables behind "Plausible, Complete, and Wrong"

## Description

Measurement artifacts for the paper "Plausible, Complete, and Wrong" (Gemma 4 Developer Agent, paper track).

Everything the paper's reproduction notebook needs, and nothing else:

- Per-task results for three 129-task runs of one configuration (v15, v21, v26), the locate-guard arm (v25), and two repeats of a 32-task pipeline (v8, v9).
- Per-call tables for v21, v25 and v26: one row per tool call, with the outcome, the edit error class, the snippet size and whether the localiser was sent the example query from our own documentation.
- `system_as_run.md` for each of those three runs: the system prompt the run actually saw. This is what makes the exact repeat checkable, because two runs are only a repeat if their prompts hash the same.
- The offline localiser benchmark over all 129 tasks.
- The paper itself and the scripts that check it: `verify_claims.py` re-derives every number and exits non-zero on disagreement, `make_figs.py` rebuilds both figures and fails if they disagree with the text, `wordcount.py` measures length.

No raw agent traces are included. They embed 629 KB of verbatim competition task text that the competition rules do not permit redistributing, so the call-level tables are the published form: task ids, tool names, repository file paths and booleans only.

The notebook that consumes this is CPU-only and offline: https://www.kaggle.com/code/sohanw23/plausible-complete-and-wrong-reproduction
