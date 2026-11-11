# Published to Kaggle

    python -m kaggle datasets create -p kaggle/publish/dataset --dir-mode zip
    python -m kaggle kernels push   -p kaggle/publish/notebook

Licence **CC0-1.0** (owner's decision, Nov 10). The tables are our own measurements; the only
competition-derived values are repository file paths and task ids.

`dataset/` is the 19 files the notebook needs, 513 KB: per-task tables for the three anchor
runs, the locate-guard arm and the two pipeline repeats; per-call tables for v21, v25 and v26;
the system prompt each of those three runs actually saw (`system_as_run.md`, which is what makes
the repeat checkable); the offline localiser benchmark; the submitted draft; and the analysis
scripts. It contains **no raw agent traces**: those embed 629 KB of verbatim competition task
text that the data rules do not permit redistributing. `kaggle/export_calls.py` in the
repository is what reduces traces to the per-call form published here. The per-call columns were
re-checked before publication: task ids, tool names, repository file paths and booleans only,
no agent prose and no queries.

`notebook/` is the public notebook, 18 cells, CPU-only and offline. **Verified by running it on
Kaggle** (kernel version 3, status COMPLETE): 52 claims re-derived, 0 disagreements, 5 named as
not re-derivable - the trace-dependent ones, which degrade to a stated gap rather than a silent
skip. It rebuilds both figures and asserts they agree with `PAPER_HUMAN.md`.

Two defects were found only by deploying it, both of them seam failures of the kind the paper
is about:

1. Version 1 ran clean locally and died on Kaggle. The builder wrote nbformat source lines
   with no trailing newline; my local executor joined cell lines with a newline, while Jupyter
   concatenates them, so every cell arrived as a single line. The local harness fed the
   notebook an input the deployed one never produces - section 3.4, exactly.
2. Version 2 could not find its own data. The dataset does not mount at
   `/kaggle/input/<slug>` but at `/kaggle/input/datasets/<owner>/<slug>`, three levels deeper
   than the glob assumed. The resolver now searches for the marker file instead of trusting a
   path, which is the same repair as the locate skill's.

Section 2 of the notebook is the one worth reading: it hashes the system prompt of the two
baseline runs to prove they were the same configuration *before* reporting any noise figure,
then shows gold-file contact differing at p=0.043 between them — and prints the p=0.001 the
paper withdraws, to show it was the baseline choice and not the intervention.

The staged copy that preceded this one was stale: it shipped the older draft and predated the
repeat, so it would have published a verifier for claims the paper no longer makes. Rebuilt
from current artifacts on Nov 10 before pushing.

Kernel collision: these use new slugs, so they cannot overwrite `gemma4-agent-dev-eval` or
`gemma4-train-rand`. A Kaggle kernel keeps only its latest output, so never push either of
those names while a run is in flight.
