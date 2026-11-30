#!/bin/sh
# Poll a Kaggle kernel until it reaches a terminal state, with a hard cap.
#
# Per FINDINGS 54 the log is withheld until a kernel stops, so a kernel far past its estimate is
# presumed FAILED rather than slow, and the cap exists to stop an endless watch.
#
# This lived in the session scratchpad until Nov 29, when a routine cleanup deleted it mid-run
# and the watcher died with exit 127 while the kernel itself was still RUNNING. It is committed
# here so the next run does not lose it.
#
# IMPORTANT: the watcher is not the kernel. Exit 4 (Nov 25) and exit 127 (Nov 29) were both the
# watcher giving up while the kernel was healthy. Always confirm with:
#     kaggle kernels status <ref>
# before concluding anything about the run.
#
# Usage: sh kaggle/watch.sh <user>/<kernel-slug> [max_polls]
#        default cap 40 polls x 90 s = 1 h; a 129-task E4B run needs about 100.

K="${1:?kernel ref required, e.g. sohanw23/gemma4-agent-dev-eval}"
MAX="${2:-40}"
N=0
while [ "$N" -lt "$MAX" ]; do
  S=$(kaggle kernels status "$K" 2>&1 | tr -d '\r')
  echo "$(date +%H:%M) $S"
  case "$S" in
    *COMPLETE*|*ERROR*|*CANCEL*) echo TERMINAL; break;;
  esac
  sleep 90
  N=$((N + 1))
done
echo "watcher done ($K, cap $MAX polls x 90s)"
