"""How close is a wrong patch to the right one?

Decides whether a repair-focused adapter is worth any GPU hours. If our wrong patches edit
the same lines the gold patch edits and merely change them differently, the model is making
a near miss and better repair supervision is plausible. If they edit unrelated code, the
problem is comprehension and no repair training reaches it.

  python -I kaggle/audit_nearmiss.py reference/tasks.jsonl runs/v25 runs/v26

Reads only committed run artifacts and the competition task file.
"""
import csv, glob, json, os, re, sys, collections


def gold_hunks(patch):
    """{file: set(stripped source lines the gold patch removes or adds)}"""
    out, cur = collections.defaultdict(set), None
    for ln in (patch or '').splitlines():
        if ln.startswith('+++ b/'):
            cur = ln[6:].strip()
        elif ln.startswith('--- ') or ln.startswith('diff ') or ln.startswith('index '):
            continue
        elif cur and ln[:1] in '+-' and not ln.startswith(('+++', '---')):
            s = ln[1:].strip()
            if len(s) > 8:           # skip blank lines and lone punctuation
                out[cur].add(s)
    return out


def our_edits(trace):
    """[(filepath, [stripped lines of old_string])] for every edit_file call."""
    out = []
    for s in trace.get('steps', []):
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'edit_file':
                continue
            a = tc.get('arguments') or {}
            fp = str(a.get('filepath') or a.get('file_path') or '')
            old = str(a.get('old_string') or '')
            lines = [x.strip() for x in old.splitlines() if len(x.strip()) > 8]
            if fp:
                out.append((fp, lines))
    return out


def main():
    tasks = {}
    for ln in open(sys.argv[1], encoding='utf-8'):
        r = json.loads(ln)
        tasks[r['instance_id']] = r
    for run in sys.argv[2:]:
        meta = {r['id']: r for r in
                csv.DictReader(open(glob.glob(os.path.join(run, 'results_*.csv'))[0],
                                    encoding='utf-8'))}
        tab = collections.Counter()
        for tid, m in meta.items():
            if m['band'] != 'right_place_wrong_patch':
                continue
            t = tasks.get(tid)
            tp = os.path.join(run, 'traces', f'trace_{tid}.json')
            if not t or not os.path.exists(tp):
                tab['no trace or task'] += 1
                continue
            gold = gold_hunks(t.get('patch'))
            goldlines = set().union(*gold.values()) if gold else set()
            hit = False
            for fp, lines in our_edits(json.load(open(tp, encoding='utf-8'))):
                base = fp.split('/workspace/')[-1].lstrip('/')
                cand = goldlines if not gold else set().union(
                    *[v for k, v in gold.items()
                      if k.endswith(base.split('/')[-1]) or base.endswith(k)] or [set()])
                if any(l in cand for l in lines):
                    hit = True
                    break
            tab['touched a line the gold patch changes' if hit
                else 'edited elsewhere in the right file'] += 1
        tot = sum(tab.values())
        print(f'{run}: {tot} right_place_wrong_patch tasks')
        for k, v in tab.most_common():
            print(f'   {v:4d} ({100*v/tot:4.1f}%)  {k}')


main()
