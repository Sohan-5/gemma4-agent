"""Paired comparison between two eval runs on the same task set.

Written BEFORE the FINDINGS 79a replicate ran, so the pre-registered quantity is computed by
code that could not have been tuned to the result. The quantity 79a fixes in advance is the
paired discordance, not the resolve count:

    d = tasks resolved in exactly one of the two runs

and the exact McNemar test on the (b, c) split of those discordant pairs. The test is the
two-sided binomial on b successes of d trials at p=0.5; chi-square with or without continuity
correction is not used, because d here is routinely under 20 where the approximation is poor.

Usage:
    python -I kaggle/paired.py A.csv B.csv              # cross-config comparison
    python -I kaggle/paired.py A.csv B.csv --same       # identical configs: apply the 79a rule

Both CSVs need an `id` column and a `resolved` column. Tasks missing from either run are
reported and excluded, because a pair needs both halves.
"""
import csv
import sys
from math import comb


def load(path):
    out = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for row in csv.DictReader(fh):
            raw = (row.get('resolved') or '').strip().lower()
            out[row['id']] = raw in ('1', 'true', 'yes', 't')
    return out


def mcnemar_exact(b, c):
    """Two-sided exact McNemar: binomial(b + c, 0.5), summing tails no likelier than observed."""
    d = b + c
    if d == 0:
        return 1.0
    obs = comb(d, b)
    total = sum(comb(d, k) for k in range(d + 1) if comb(d, k) <= obs)
    return min(1.0, total / 2.0 ** d)


def main(argv):
    same = '--same' in argv
    paths = [a for a in argv if not a.startswith('--')]
    if len(paths) != 2:
        print(__doc__)
        return 2
    A, B = load(paths[0]), load(paths[1])

    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    if only_a or only_b:
        print('WARNING: task sets differ. excluded %d from A, %d from B' % (len(only_a), len(only_b)))
        for t in (only_a + only_b)[:10]:
            print('   ', t)
    ids = sorted(set(A) & set(B))

    both = [t for t in ids if A[t] and B[t]]
    a_only = [t for t in ids if A[t] and not B[t]]
    b_only = [t for t in ids if B[t] and not A[t]]
    neither = len(ids) - len(both) - len(a_only) - len(b_only)
    d = len(a_only) + len(b_only)

    print('paired on %d tasks' % len(ids))
    print('  A resolved        : %d' % sum(A[t] for t in ids))
    print('  B resolved        : %d' % sum(B[t] for t in ids))
    print('  both              : %d' % len(both))
    print('  A only            : %d  %s' % (len(a_only), a_only))
    print('  B only            : %d  %s' % (len(b_only), b_only))
    print('  neither           : %d' % neither)
    print('  DISCORDANT (d)    : %d' % d)
    print('  exact McNemar p   : %.4f' % mcnemar_exact(len(a_only), len(b_only)))

    if not same:
        return 0

    # FINDINGS 79a decision rule, fixed before the data.
    print()
    print('=== FINDINGS 79a rule (identical configs) ===')
    print('  d_same = %d, against d_cross = 8 measured in FINDINGS 74' % d)
    if d >= 8:
        print('  VERDICT: d_same >= 8.')
        print('    The 8 discordant pairs FINDINGS 74 attributed to a config difference are')
        print('    explained by run-to-run stochasticity. Every config comparison in this')
        print('    project loses its basis; no prompt arm at n=129 can be interpreted.')
        print('    Dec 2 pick is cb9506, on replication. Do NOT run the 79b spec arm.')
    elif d <= 3:
        print('  VERDICT: d_same <= 3. Config comparisons carry signal; 74 cross-config')
        print('    discordance means something; the 79b arm is interpretable per section 73.')
    else:
        print('  VERDICT: 4 <= d_same <= 7. Partial. The arm may run, and its result must be')
        print('    reported with the statement that roughly half its discordance is noise.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
