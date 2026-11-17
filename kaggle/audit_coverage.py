"""How MUCH of the gold patch does the agent write?

audit_repaircontent.py found tasks where the agent writes a line byte-identical to one the
gold patch adds and the task still fails. Two explanations fit: the patch is incomplete (gold
adds several lines, the agent wrote one), or the agent also broke something else. This
separates them by coverage.

For each failed task, over the lines the gold patch genuinely ADDS (added minus removed, so
untouched context inside a rewritten hunk does not inflate the score), what fraction appears
somewhere in the agent's edits?

  python -I kaggle/audit_coverage.py reference/tasks.jsonl runs/v25 runs/v26

Reads only committed run artifacts and the competition task file.
"""
import csv, glob, json, os, sys, collections


def gold_new(patch):
    """{basename: set of lines the patch genuinely adds}"""
    rem, add, cur = collections.defaultdict(set), collections.defaultdict(set), None
    for ln in (patch or '').splitlines():
        if ln.startswith('+++ b/'):
            cur = ln[6:].strip().rsplit('/', 1)[-1]
        elif ln.startswith(('--- ', 'diff ', 'index ')):
            continue
        elif cur and ln[:1] in '+-' and not ln.startswith(('+++', '---')):
            s = ln[1:].strip()
            if len(s) > 8:
                (add if ln[0] == '+' else rem)[cur].add(s)
    return {f: add[f] - rem.get(f, set()) for f in add if add[f] - rem.get(f, set())}


def our_new(trace):
    """{basename: set of lines the agent genuinely writes}"""
    out = collections.defaultdict(set)
    for s in trace.get('steps', []):
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'edit_file':
                continue
            a = tc.get('arguments') or {}
            fp = str(a.get('filepath') or a.get('file_path') or '')
            if not fp:
                continue
            keep = lambda t: {x.strip() for x in str(t or '').splitlines()
                              if len(x.strip()) > 8}
            out[fp.rsplit('/', 1)[-1]] |= keep(a.get('new_string')) - keep(a.get('old_string'))
    return out


def main(tasks_path, run_dirs):
    gold = {}
    with open(tasks_path, encoding='utf-8') as fh:
        for ln in fh:
            if ln.strip():
                t = json.loads(ln)
                gold[t.get('instance_id')] = gold_new(t.get('patch') or '')

    for rd in run_dirs:
        res = {}
        for c in glob.glob(os.path.join(rd, 'results_*.csv')):
            with open(c, encoding='utf-8', newline='') as fh:
                for r in csv.DictReader(fh):
                    res[r.get('id')] = str(r.get('resolved', '')).strip().lower() \
                                       in ('1', 'true', 'yes')

        bands, sizes, partials = collections.Counter(), [], []
        for tf in sorted(glob.glob(os.path.join(rd, 'traces', '*.json'))):
            b_ = os.path.basename(tf)[:-5]
            iid = b_[6:] if b_.startswith('trace_') else b_
            if res.get(iid) is not False:
                continue
            g = gold.get(iid) or {}
            gl = set().union(*g.values()) if g else set()
            if not gl:
                continue
            with open(tf, encoding='utf-8') as fh:
                o = our_new(json.load(fh))
            ol = set().union(*o.values()) if o else set()
            cov = len(gl & ol) / len(gl)
            sizes.append(len(gl))
            if cov == 0:
                bands['0%  (nothing gold adds)'] += 1
            elif cov < 0.5:
                bands['1-49%  partial'] += 1
                partials.append((iid, cov, len(gl)))
            elif cov < 1.0:
                bands['50-99%  partial'] += 1
                partials.append((iid, cov, len(gl)))
            else:
                bands['100%  all of it, still failed'] += 1
                partials.append((iid, cov, len(gl)))

        n = sum(bands.values())
        print('=' * 72)
        print('%s   %d failed tasks' % (rd, n))
        for k in ('0%  (nothing gold adds)', '1-49%  partial', '50-99%  partial',
                  '100%  all of it, still failed'):
            print('  %-32s %3d  (%4.1f%%)' % (k, bands[k], 100.0 * bands[k] / n if n else 0))
        if sizes:
            sizes.sort()
            print('  gold adds per task: median %d lines, max %d'
                  % (sizes[len(sizes) // 2], sizes[-1]))
        for iid, cov, gn in sorted(partials, key=lambda x: -x[1])[:10]:
            print('    %-20s coverage %3.0f%%  of %d gold lines' % (iid, 100 * cov, gn))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
