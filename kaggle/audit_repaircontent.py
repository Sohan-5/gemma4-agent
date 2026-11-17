"""Near misses: the agent is on the right LINE. How close is the REPLACEMENT?

FINDINGS 46 measured that ~50% of wrong patches touch a line the gold patch also changes.
That alone does not say whether better repair supervision could close the gap. A model that
deletes the right line and writes something unrecognisable needs comprehension, not repair
training; a model that writes something one token off needs exactly repair training.

So for every edit whose `old_string` hits a line the gold patch removes, this compares the
`new_string` against the lines the gold patch adds to that same file:

  exact  - the agent wrote a line the gold patch also adds (right line, right content,
           task still failed for some other reason)
  close  - best difflib ratio >= 0.80 against some gold-added line
  far    - below that

Failed tasks only: a resolved task's patch is right by definition and says nothing here.

  python -I kaggle/audit_repaircontent.py reference/tasks.jsonl runs/v25 runs/v26

Reads only committed run artifacts and the competition task file.
"""
import csv, glob, json, os, sys, collections, difflib


def gold_sides(patch):
    """{file: (set removed lines, set added lines)}, stripped, short lines dropped."""
    rem, add, cur = collections.defaultdict(set), collections.defaultdict(set), None
    for ln in (patch or '').splitlines():
        if ln.startswith('+++ b/'):
            cur = ln[6:].strip()
        elif ln.startswith(('--- ', 'diff ', 'index ')):
            continue
        elif cur and ln[:1] in '+-' and not ln.startswith(('+++', '---')):
            s = ln[1:].strip()
            if len(s) > 8:
                (add if ln[0] == '+' else rem)[cur].add(s)
    return {f: (rem.get(f, set()), add.get(f, set())) for f in set(rem) | set(add)}


def edits(trace):
    """[(filepath, [old lines], [new lines])] for every edit_file call."""
    out = []
    for s in trace.get('steps', []):
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'edit_file':
                continue
            a = tc.get('arguments') or {}
            fp = str(a.get('filepath') or a.get('file_path') or '')
            keep = lambda t: [x.strip() for x in str(t or '').splitlines()
                              if len(x.strip()) > 8]
            if fp:
                out.append((fp, keep(a.get('old_string')), keep(a.get('new_string'))))
    return out


def tail(path):
    return path.rsplit('/', 1)[-1]


def main(tasks_path, run_dirs):
    gold = {}
    with open(tasks_path, encoding='utf-8') as fh:
        for ln in fh:
            if not ln.strip():
                continue
            t = json.loads(ln)
            iid = t.get('instance_id') or t.get('task_id') or t.get('id')
            gold[iid] = gold_sides(t.get('patch') or t.get('gold_patch') or '')

    for rd in run_dirs:
        res = {}
        for c in glob.glob(os.path.join(rd, 'results_*.csv')):
            with open(c, encoding='utf-8', newline='') as fh:
                for r in csv.DictReader(fh):
                    iid = r.get('id') or r.get('instance_id') or r.get('task_id')
                    v = str(r.get('resolved', r.get('is_resolved', ''))).strip().lower()
                    res[iid] = v in ('1', 'true', 'yes')

        cat = collections.Counter()
        best_examples = []
        for tf in sorted(glob.glob(os.path.join(rd, 'traces', '*.json'))):
            b_ = os.path.basename(tf)[:-5]
            iid = b_[6:] if b_.startswith('trace_') else b_
            if res.get(iid) is not False:
                continue                      # failed tasks only
            g = gold.get(iid)
            if not g:
                continue
            # gold sets keyed by basename, so our paths need not match the repo root
            grem = collections.defaultdict(set)
            gadd = collections.defaultdict(set)
            for f, (r_, a_) in g.items():
                grem[tail(f)] |= r_
                gadd[tail(f)] |= a_
            with open(tf, encoding='utf-8') as fh:
                tr = json.load(fh)
            hit = None
            for fp, olds, news in edits(tr):
                b = tail(fp)
                if b not in grem or not (set(olds) & grem[b]):
                    continue                  # not a near miss
                # Lines gold both removes and adds are untouched context carried inside a
                # rewritten hunk. Matching those scores a hit for copying the surroundings,
                # which is what the first version of this script did: it reported 14-16%%
                # 'exact' repairs that were almost all context. Only genuinely NEW content
                # counts, on both sides.
                pool = gadd.get(b, set()) - grem.get(b, set())
                news = [x for x in news if x not in olds]
                if not pool:
                    continue
                for nl in news:
                    if nl in pool:
                        hit = ('exact', 1.0, nl, nl)
                        break
                    r, g2 = max(((difflib.SequenceMatcher(None, nl, gl).ratio(), gl)
                                 for gl in pool), default=(0.0, ''))
                    if hit is None or r > hit[1]:
                        hit = ('close' if r >= 0.80 else 'far', r, nl, g2)
                if hit and hit[0] == 'exact':
                    break
            if hit is None:
                cat['no near miss'] += 1
            else:
                cat[hit[0]] += 1
                if hit[0] in ('exact', 'close'):
                    best_examples.append((iid, hit[1], hit[2], hit[3]))

        n = sum(cat.values())
        print('=' * 78)
        print('%s   %d failed tasks with a gold patch' % (rd, n))
        for k in ('exact', 'close', 'far', 'no near miss'):
            if n:
                print('  %-13s %3d  (%4.1f%%)' % (k, cat[k], 100.0 * cat[k] / n))
        print('  near misses total: %d (%.1f%% of failures)'
              % (cat['exact'] + cat['close'] + cat['far'],
                 100.0 * (cat['exact'] + cat['close'] + cat['far']) / n if n else 0))
        for iid, r, ours, theirs in sorted(best_examples, key=lambda x: -x[1])[:8]:
            print('  --- %s  ratio %.2f' % (iid, r))
            print('      ours : %s' % ours[:150])
            print('      gold : %s' % theirs[:150])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
