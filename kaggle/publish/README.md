# Prepared for publication - NOT pushed

Two Kaggle pushes, both CPU-only, neither run:

    python -m kaggle datasets create -p kaggle/publish/dataset
    python -m kaggle kernels push   -p kaggle/publish/notebook

`dataset/` is the 12 files the notebook needs, 260 KB. It holds per-task result tables, one
per-call table, the offline localiser benchmark, and the reproduction scripts. It contains
**no raw agent traces**, because those embed 629 KB of verbatim competition task text that the
data rules do not permit redistributing; `kaggle/export_calls.py` in the repository is what
reduces traces to the per-call form published here.

`notebook/` is the public notebook. It re-derives every call-level number in the paper, rebuilds
both figures, and runs `verify_claims.py`, which prints each claim beside the paper's figure and
exits non-zero on disagreement. Verified against exactly this file set: 16 cells, all run,
24 claims re-derived and agreeing, 5 named as not re-derivable.

Two things to confirm before pushing, both the owner's call rather than ours:

1. **Licence.** CC0-1.0 is a placeholder. The tables are our own measurements; the only
   competition-derived values are repository file paths and task ids.
2. **Kernel collision.** These use new slugs, so they cannot overwrite `gemma4-agent-dev-eval`
   or `gemma4-train-rand`. A Kaggle kernel keeps only its latest output, so never push either of
   those names while a run is in flight.
