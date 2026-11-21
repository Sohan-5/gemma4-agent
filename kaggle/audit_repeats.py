"""How often does the agent re-issue a call it has already made in the same task?

FINDINGS 66: the ACTION_ONLY adapter repeats a byte-identical call on 48.5% of its calls,
against 2.7% for no adapter on the same 8 tasks and 8.9-11.1% over all 129 in v21/v25.
`fastapi_11355` issued the same `run_command {'command': 'ls -la /workspace'}` 74 times out
of 75 calls, exhausted its budget and produced no diff. The prompt as run forbids this in
those words ("Do not repeat the same command").

That figure was first computed in a throwaway one-liner, which is not a measurement anyone
can reproduce. This is the same arithmetic as a script.

Counting note that cuts against the headline: prompt step 6 COMMANDS one repeat ("Run the
same `python3 -c` command again"), so a few percent of repeats are obedience. The no-adapter
base rate of 2.7-11.1% bounds that contribution.

  python -I kaggle/audit_repeats.py runs/v29 runs/v21 runs/v25

PRE-REGISTERED for the frequency_penalty arm, fixed before that run exists:
  repeat rate < 15%  -> the loop is a DECODING artefact; the penalty is the fix.
  repeat rate > 30%  -> decoding is NOT the cause; the remaining candidate is that narration
                        was load-bearing as progress state, which needs a converter change
                        and a retrain.
  15-30%             -> partial; report as partial and do not claim either cause.
Secondary guard: patch produced must not fall below the 7/8 the un-penalised adapter managed.
"""
import collections, glob, json, os, sys

LOW, HIGH = 15.0, 30.0


def profile(d, restrict=None):
    per_tool = collections.Counter()
    rep_tool = collections.Counter()
    total = reps = tasks = 0
    worst = []
    for tf in sorted(glob.glob(os.path.join(d, 'traces', '*.json'))):
        iid = os.path.basename(tf)[6:-5]
        if restrict and iid not in restrict:
            continue
        tasks += 1
        seen = collections.Counter()
        tn = 0
        with open(tf, encoding='utf-8') as fh:
            steps = json.load(fh).get('steps', [])
        for s in steps:
            for tc in (s.get('tool_calls') or []):
                fn = tc.get('function_name')
                if not fn:
                    continue
                tn += 1
                per_tool[fn] += 1
                seen[(fn, json.dumps(tc.get('arguments') or {}, sort_keys=True))] += 1
        tr = 0
        for (fn, _a), v in seen.items():
            if v > 1:
                tr += v - 1
                rep_tool[fn] += v - 1
        total += tn
        reps += tr
        worst.append((tr, tn, iid))
    worst.sort(reverse=True)
    return dict(tasks=tasks, total=total, reps=reps,
                rate=100.0 * reps / max(total, 1), worst=worst,
                per_tool=per_tool, rep_tool=rep_tool)


def main(dirs):
    if not dirs:
        print(__doc__)
        return 2
    for d in dirs:
        p = profile(d)
        if not p['total']:
            print('no traces with tool calls under', d)
            continue
        print('=' * 72)
        print('%s   %d tasks   %d calls   %.1f calls/task'
              % (d, p['tasks'], p['total'], p['total'] / max(p['tasks'], 1)))
        # Report BOTH. FINDINGS 67: fp=0.5 moved absolute repeats 142 -> 134 while total
        # calls rose 293 -> 387, so the rate fell 48.5% -> 34.6% on the denominator alone.
        # A rate is fragile whenever the intervention changes the total.
        print('  identical-call repeats: %d of %d  (%.1f%%)  = %.1f per task'
              % (p['reps'], p['total'], p['rate'], p['reps'] / max(p['tasks'], 1)))
        for fn, n in p['per_tool'].most_common():
            print('     %-18s %4d calls, %4d of them repeats' % (fn, n, p['rep_tool'][fn]))
        for tr, tn, iid in p['worst'][:3]:
            print('     worst task: %-16s %d repeats of %d calls' % (iid, tr, tn))
        r = p['rate']
        if r < LOW:
            print('  -> under %.0f%%: consistent with a DECODING cause being fixed.' % LOW)
        elif r > HIGH:
            print('  -> over %.0f%%: decoding is not the cause; the narration-as-state' % HIGH)
            print('     candidate stands and needs a converter change plus a retrain.')
        else:
            print('  -> between %.0f%% and %.0f%%: PARTIAL. Claim neither cause.' % (LOW, HIGH))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
