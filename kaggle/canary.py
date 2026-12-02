"""Throughput canary: was a run throttled by Kaggle's hardware, or is it a real measurement?

Written BEFORE the pipeline arm landed, so the gate cannot be tuned to the result. It reads
`seconds`, `tool_calls` and `patch_chars` and **never reads `resolved`** - the validity of a run
must not depend on whether we liked its outcome. FINDINGS 82 is why this exists: v33 was a
byte-identical replicate of cb9506 that came back with 6 resolved instead of 13, and the cause
was not sampling but 39 of 129 tasks hitting the 360 s wall against 5-9 in four healthy runs.
Launched blind, any arm would return a depressed score indistinguishable from a prompt that hurts.

The comparator must share the ARCHITECTURE. FINDINGS 82's 109-120 s / 12.1-13.3-call band comes
from single-agent runs; the pipeline runs three stages per task and is slower by design, so
judging it against that band would flag a healthy pipeline run as throttled. For the pipeline the
baseline is v32, whose prompts hash to the same 94be3f, compared on the SAME 8 tasks
(FINDINGS 51a: an 8-task probe's comparator must be those same 8 tasks, never a full-set figure).

Pre-registered gate (FINDINGS 83), for the pipeline arm against v32:
    VOID if >= 3 of the baseline's 8 tasks reach >= 350 s   (v32 had 0)
    VOID if the median seconds across those 8 exceeds 208 s (v32 had 104)
    THROTTLED (estimate, no pipeline n=129 baseline exists) if > 20% of all tasks reach >= 350 s

Usage:
    python -I kaggle/canary.py <run.csv> --baseline runs/v32/results_e4b_pipeline_n8_r1_p94be3f.csv
    python -I kaggle/canary.py <run.csv>        # whole-run view only, no paired gate
"""
import csv
import io
import os
import sys

WALL = 350.0          # the 360 s max_time_minutes cap plus harness overhead
VOID_AT_WALL = 3      # of the baseline's 8 tasks
VOID_MEDIAN = 208.0   # twice v32's 104 s
THROTTLE_FRAC = 0.20  # estimate, labelled as such

# Columns this script is allowed to touch. `resolved` and `band` are deliberately absent.
ALLOWED = ('id', 'seconds', 'tool_calls', 'patch_chars', 'repo')


def load(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        rows = list(csv.DictReader(fh))
    out = {}
    for r in rows:
        out[r['id']] = {k: r.get(k) for k in ALLOWED if k in r}
    return out


def num(d, k):
    v = (d.get(k) or '').strip()
    try:
        return float(v)
    except ValueError:
        return 0.0


def median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if s else 0.0


def describe(name, rows):
    n = len(rows)
    secs = [num(r, 'seconds') for r in rows.values()]
    calls = [num(r, 'tool_calls') for r in rows.values()]
    empty = sum(1 for r in rows.values() if num(r, 'patch_chars') == 0)
    at_wall = sum(1 for x in secs if x >= WALL)
    print('  %-22s n=%-4d mean s %6.0f  median s %6.0f  max s %6.0f  mean calls %5.1f'
          % (name, n, sum(secs) / n, median(secs), max(secs), sum(calls) / n))
    print('  %-22s at/over %.0fs: %d (%.0f%%)   empty patch: %d (%.0f%%)'
          % ('', WALL, at_wall, 100.0 * at_wall / n, empty, 100.0 * empty / n))
    return at_wall, n


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    run_path = argv[0]
    base_path = None
    if '--baseline' in argv:
        i = argv.index('--baseline')
        if i + 1 < len(argv):
            base_path = argv[i + 1]

    run = load(run_path)
    print('=== canary: %s ===' % os.path.basename(run_path))
    at_wall, n = describe('whole run', run)

    verdicts = []
    if at_wall > THROTTLE_FRAC * n:
        verdicts.append('THROTTLED (whole-run: %.0f%% at the wall, over the %.0f%% line - '
                        'ESTIMATED threshold, no pipeline n=129 baseline exists)'
                        % (100.0 * at_wall / n, 100.0 * THROTTLE_FRAC))

    if base_path:
        base = load(base_path)
        ids = sorted(base)
        missing = [t for t in ids if t not in run]
        shared = [t for t in ids if t in run]
        print()
        print('=== paired against %s on its own %d tasks ==='
              % (os.path.basename(base_path), len(ids)))
        if missing:
            print('  WARNING: %d baseline tasks absent from the run: %s' % (len(missing), missing))
        if not shared:
            print('  no shared tasks: the paired gate cannot be applied')
            return 1
        print('  %-16s %>0s' % ('', '') if 0 else
              '  %-16s %9s %9s %8s %8s' % ('task', 'base s', 'run s', 'base tc', 'run tc'))
        for t in shared:
            print('  %-16s %9.0f %9.0f %8.0f %8.0f'
                  % (t, num(base[t], 'seconds'), num(run[t], 'seconds'),
                     num(base[t], 'tool_calls'), num(run[t], 'tool_calls')))
        b_secs = [num(base[t], 'seconds') for t in shared]
        r_secs = [num(run[t], 'seconds') for t in shared]
        b_wall = sum(1 for x in b_secs if x >= WALL)
        r_wall = sum(1 for x in r_secs if x >= WALL)
        print()
        print('  median seconds : baseline %.0f -> run %.0f  (void above %.0f)'
              % (median(b_secs), median(r_secs), VOID_MEDIAN))
        _lim = (VOID_AT_WALL if len(shared) <= 16
                else max(VOID_AT_WALL, THROTTLE_FRAC * len(shared)))
        print('  tasks >= %.0fs  : baseline %d -> run %d  (void at %.1f or more)'
              % (WALL, b_wall, r_wall, _lim))
        # FINDINGS 83 pre-registered "3 or more of those same 8", an ABSOLUTE count tied to an
        # 8-task baseline. Applied to a 129-task baseline the same 3 would void nearly any run,
        # so the absolute rule is kept only for the small baseline it was written for and the
        # proportional rule takes over above that. The pre-registration is not being loosened:
        # for the v32 baseline this arm actually uses, the threshold is still exactly 3 of 8.
        SMALL = 16
        limit = VOID_AT_WALL if len(shared) <= SMALL else max(VOID_AT_WALL,
                                                              THROTTLE_FRAC * len(shared))
        if r_wall >= limit:
            verdicts.append('VOID: %d of %d baseline tasks reached the wall (baseline had %d; '
                            'threshold %.1f)' % (r_wall, len(shared), b_wall, limit))
        if median(r_secs) > VOID_MEDIAN:
            verdicts.append('VOID: median %.0f s on the shared tasks exceeds %.0f s'
                            % (median(r_secs), VOID_MEDIAN))

    print()
    print('=== PRE-REGISTERED VERDICT (FINDINGS 83) ===')
    if verdicts:
        for v in verdicts:
            print('  ' + v)
        print('  => The run measures Kaggle hardware, not our change. Treat it as v33 was:')
        print('     the outcome is not interpretable and the Dec 2 pick stays cb9506.')
        return 1
    print('  PASS: no throttling signature. The outcome may be read against FINDINGS 83.')
    print('  (A pass means the run is VALID, not that the arm worked.)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
