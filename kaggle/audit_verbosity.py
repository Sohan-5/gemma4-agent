"""Manipulation check for the LoRA arm: did the adapter change how the agent behaves?

    python -I kaggle/audit_verbosity.py <traces_A> <csv_A> <traces_B> <csv_B>

The adapter's measured failure mode was verbosity, not capability (FINDINGS 13: 317s against
a 300s cap, 28 tool calls against 15). So before reading resolve on any LoRA arm, check that
the thing the intervention targets actually moved: assistant prose per turn, tool calls per
task, seconds per task. FINDINGS 23 is the precedent - a null outcome with no manipulation
check is not a measurement. Compared only on tasks present in BOTH runs, so the probe's small
subset is paired against the same tasks in the big run.
"""
import csv, json, os, statistics, sys


def prose(tdir, keep):
    """Median and mean assistant prose characters per turn, per task."""
    out = {}
    for f in sorted(os.listdir(tdir)):
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        if task not in keep:
            continue
        t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
        lens = [len(s['message']) for s in t.get('steps', [])
                if s.get('source') == 'agent' and isinstance(s.get('message'), str)]
        out[task] = lens
    return out


def load(p):
    return {r['id']: r for r in csv.DictReader(open(p, encoding='utf-8'))}


def tr(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def main():
    tA, cA, tB, cB = sys.argv[1:5]
    A, B = load(cA), load(cB)
    ids = sorted(set(A) & set(B))
    print(f'paired on {len(ids)} tasks present in both runs')
    pA, pB = prose(tA, set(ids)), prose(tB, set(ids))

    def med(d):
        all_ = [x for v in d.values() for x in v]
        return statistics.median(all_) if all_ else 0, (statistics.mean(all_) if all_ else 0), len(all_)

    print()
    print(f'{"":26s} {"arm A (adapter)":>16s} {"arm B (base)":>16s}')
    mA, aA, nA = med(pA)
    mB, aB, nB = med(pB)
    print(f'{"assistant turns":26s} {nA:16d} {nB:16d}')
    print(f'{"median prose chars/turn":26s} {mA:16.0f} {mB:16.0f}')
    print(f'{"mean prose chars/turn":26s} {aA:16.0f} {aB:16.0f}')
    for label, key in (('mean tool calls/task', 'tool_calls'),
                       ('mean seconds/task', 'seconds'),
                       ('mean patch chars', 'patch_chars')):
        va = statistics.mean(float(A[i][key] or 0) for i in ids)
        vb = statistics.mean(float(B[i][key] or 0) for i in ids)
        print(f'{label:26s} {va:16.1f} {vb:16.1f}')
    for label, fn in (('resolved', lambda r: tr(r['resolved'])),
                      ('produced a patch', lambda r: int(r['patch_chars'] or 0) > 0),
                      ('touched a gold file', lambda r: tr(r['touched_gold_file']))):
        print(f'{label:26s} {sum(1 for i in ids if fn(A[i])):13d}/{len(ids)} '
              f'{sum(1 for i in ids if fn(B[i])):13d}/{len(ids)}')


if __name__ == '__main__':
    main()
