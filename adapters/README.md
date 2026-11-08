# Trained adapters: local copies, because Kaggle does not keep them

Both adapters cost GPU hours that cannot be re-spent cheaply, and **Kaggle has already destroyed
one of them once**. These directories are the authoritative copies.

| directory | selection | windows | tokens | cost | loss | measured |
| --- | --- | --- | --- | --- | --- | --- |
| `density_v11/` | densest within each action class | 900 | 7.23M | 5.16 h | 3.74 -> 0.76 | FINDINGS 33: 0/8 patches, prose 1,200 vs 637 |
| `random_v12/` | **uniform at random** within each action class | 900 | 8.12M | 5.92 h | 5.24 -> 0.78 | pending |

`random_v12` supervises 0.232M of 8.12M tokens (2.9%) against `density_v11`'s 0.434M of 3.67M
(11.8%) - a 4x drop in supervised share, which is the data-level confirmation that dropping the
density preference actually changed the selection.

## How the v11 adapter was nearly lost

`gemma4-train` held it as its kernel output. Pushing the retrain, I set `id` to
`sohanw23/gemma4-train-rand` in metadata copied from `gemma4-train`, believing that would create
a **separate** kernel and leave v11 intact. Kaggle instead treated it as the next version of the
same kernel and renamed it: the push reported "Kernel version **12** successfully pushed", not
version 1, and `sohanw23/gemma4-train` now returns 404. The v11 adapter's only surviving copy was
a download taken earlier in the session for an unrelated check.

So: a kernel's identity on Kaggle follows the metadata file it was pulled with, not the `id` you
write into it. To create a genuinely new kernel, write the metadata from scratch rather than
editing a pulled copy - and never treat a kernel's output as storage for anything irreplaceable.

`.gitignore` excludes `*.safetensors` with the note "rebuild from kaggle/build_lora_nb.py, do not
commit". That rule is right for adapters that can be rebuilt from committed code. It is wrong for
these two, which require 5.16 and 5.92 GPU-hours and a weekly quota, so they are force-added.
