"""The pre-registered verdict on the ACTION_ONLY arm. Written BEFORE the data exists.

FINDINGS 56 identified one cause behind both adapter failures: the corpus taught narration
and the adapters stopped producing work. Measured on the SAME 8 tasks (paired, per the
project's validation rules):

    condition                 calls/task   patch produced   touched gold   resolved
    no adapter  (v21, same 8)       8.4          8/8             4/8          1/8
    density_v11 (v23)               5.8          0/8             0/8          0/8
    random_v12  (v24)               0.1          0/8             0/8          0/8

PRE-REGISTERED RULE, fixed here before the run lands:

    PRIMARY   patch produced (patch_chars > 0) on >= 4 of 8 tasks  ->  PASS
    otherwise                                                      ->  FAIL, and lever 2
              closes for good rather than being retried at a larger N_KEEP.

Secondary, reported but not deciding: calls/task, touched-gold, resolved.

*** This criterion was CHANGED before any ACTION_ONLY data existed, and the reason is
recorded so it cannot later look like fitting. ***
The first version made calls/task the primary check with a threshold of 4.2, roughly half
the no-adapter 8.4. Validating that rule against the runs whose answers are already known
showed it would have PASSED density_v11 at 5.8 calls/task - an adapter that produced not one
diff on any of the 8 tasks. A criterion that green-lights a known-dead arm is not a
criterion. `patch_chars > 0` separates all three known conditions perfectly (8/8 vs 0/8 vs
0/8) and is still not resolve rate, so it keeps the reason resolve rate was rejected: 8 tasks
cannot tell a real effect from noise.

Resolve rate remains explicitly NOT the criterion, in either direction. The no-adapter
baseline itself resolved only 1 of these 8.

  python -I kaggle/verdict_ao.py <dir-with-the-downloaded-results-csv>

The directory is the fresh, empty directory a kernel's output was downloaded into, and is
treated as untrusted data: passed as an argument, never imported from.
"""
import csv, glob, io, os, sys

MIN_PATCHES = 4            # of 8 tasks
BASELINE_RUN = 'runs/v21'  # no adapter; restricted to whatever tasks the probe ran
PRIORS = [('density_v11 (v23)', 5.8, 0), ('random_v12  (v24)', 0.1, 0)]


def rows(d, pattern='results_*.csv'):
    out = []
    for c in sorted(glob.glob(os.path.join(d, '**', pattern), recursive=True)):
        with io.open(c, encoding='utf-8', newline='') as fh:
            out.extend(list(csv.DictReader(fh)))
    return out


def truthy(x):
    return str(x or '').strip().lower() in ('1', 'true', 'yes')


def num(x):
    try:
        return float(str(x).strip())
    except Exception:
        return 0.0


def summarise(rs):
    n = len(rs)
    return dict(n=n,
                calls=sum(num(r.get('tool_calls')) for r in rs) / max(n, 1),
                zero=sum(1 for r in rs if num(r.get('tool_calls')) == 0),
                patch=sum(1 for r in rs if num(r.get('patch_chars')) > 0),
                gold=sum(1 for r in rs if truthy(r.get('touched_gold_file'))),
                res=sum(1 for r in rs if truthy(r.get('resolved'))))


def main(dirs):
    if not dirs:
        print(__doc__)
        return 2
    for d in dirs:
        rs = rows(d)
        if not rs:
            print('no results_*.csv under', d)
            continue
        a = summarise(rs)
        ids = {r.get('id') for r in rs}

        # Paired baseline: the no-adapter run restricted to exactly the tasks the probe ran.
        # Reading the whole of v21 instead gives 12.5 calls/task over 129 tasks and is not a
        # comparison - the 8.4 in every table here is v21 on THESE tasks.
        base = [r for r in rows(BASELINE_RUN) if r.get('id') in ids]
        b = summarise(base) if base else None

        print('=' * 72)
        print('%s   %d tasks' % (d, a['n']))
        print('  patch produced    : %d of %d   <- THE pre-registered check'
              % (a['patch'], a['n']))
        print('  tool calls / task : %.1f   (tasks with none: %d)' % (a['calls'], a['zero']))
        print('  touched gold file : %d of %d' % (a['gold'], a['n']))
        print('  resolved          : %d of %d   (reported, NOT the criterion)'
              % (a['res'], a['n']))
        print()
        if b:
            print('  paired no-adapter baseline on the same %d tasks (%s):'
                  % (b['n'], BASELINE_RUN))
            print('    patch produced %d/%d | calls/task %.1f | gold %d/%d | resolved %d/%d'
                  % (b['patch'], b['n'], b['calls'], b['gold'], b['n'], b['res'], b['n']))
        else:
            print('  WARNING: no paired baseline rows found in %s for these task ids,'
                  % BASELINE_RUN)
            print('           so the comparison below falls back to the recorded priors.')
        for name, c, p in PRIORS:
            print('    prior %-18s calls/task %4.1f | patch produced %d/8' % (name, c, p))
        print()
        need = MIN_PATCHES if a['n'] == 8 else max(1, round(MIN_PATCHES * a['n'] / 8.0))
        if a['patch'] >= need:
            print('  VERDICT: PASS - %d patches produced, needed %d.' % (a['patch'], need))
            print('  ACTION_ONLY restored the behaviour FINDINGS 56 identified as lost.')
            print('  Next: size a larger N_KEEP on this, then measure resolve rate on the')
            print('  full 129. Do NOT read the resolve figure above as an effect.')
        else:
            print('  VERDICT: FAIL - %d patches produced, needed %d.' % (a['patch'], need))
            print('  Both prior adapters produced 0/8. Per the pre-registration, lever 2')
            print('  CLOSES rather than being retried at a larger N_KEEP.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
