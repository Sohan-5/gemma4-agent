"""Does the agent break the file it is editing, and then get stuck?

Found in rich_4077 (v26): one `edit_file` applied cleanly, left an IndentationError on the
line it touched, and from then on every further edit failed with "old_string not found" -
the file no longer matched the context the agent was reasoning from. The agent spent the rest
of its budget fighting a file it had broken, and submitted anyway.

That failure is not comprehension. The model found the right file, the right method and the
right fix; the edit tool accepted a change that did not compile and reported `status: ok`.
If it is common it is reachable without touching the weights: compile after each edit and
refuse one that introduces a syntax error the file did not already have.

So, per task: how many edits succeed, how many fail to match, and does a syntax error appear
in a file we edited after we edited it?

  python -I kaggle/audit_editfail.py runs/v25 runs/v26

Reads only committed run artifacts.
"""
import csv, glob, json, os, re, sys, collections

SYNTAX = re.compile(r'(IndentationError|SyntaxError|TabError|unexpected indent|'
                    r'unterminated (string|triple-quoted))')


def main(run_dirs):
    for rd in run_dirs:
        res = {}
        for c in glob.glob(os.path.join(rd, 'results_*.csv')):
            with open(c, encoding='utf-8', newline='') as fh:
                for r in csv.DictReader(fh):
                    res[r.get('id')] = str(r.get('resolved', '')).strip().lower() \
                                       in ('1', 'true', 'yes')

        n = ok_tot = bad_tot = 0
        broke = []            # syntax error surfaced AFTER our first successful edit
        stuck = []            # >= 2 no-match failures
        bad_by_res = collections.Counter()
        for tf in sorted(glob.glob(os.path.join(rd, 'traces', '*.json'))):
            b_ = os.path.basename(tf)[:-5]
            iid = b_[6:] if b_.startswith('trace_') else b_
            if iid not in res:
                continue
            with open(tf, encoding='utf-8') as fh:
                tr = json.load(fh)
            n += 1
            ok = bad = 0
            first_ok = None
            syn_after = False
            edited = set()            # basenames of files an edit actually applied to
            for i, s in enumerate(tr.get('steps', [])):
                obs = str(s.get('observation') or '')
                names = [tc.get('function_name') for tc in (s.get('tool_calls') or [])]
                if 'edit_file' in names:
                    applied = '"status": "ok"' in obs or "'status': 'ok'" in obs
                    if applied:
                        ok += 1
                        if first_ok is None:
                            first_ok = i
                        for tc in (s.get('tool_calls') or []):
                            if tc.get('function_name') == 'edit_file':
                                fp = str((tc.get('arguments') or {}).get('filepath') or '')
                                if fp:
                                    edited.add(fp.rsplit('/', 1)[-1])
                    else:
                        bad += 1
                # A syntax error anywhere in the output is not evidence we caused it: a test
                # run prints tracebacks from files we never touched. It counts only when the
                # message names a file one of our edits actually applied to.
                if first_ok is not None and i > first_ok and SYNTAX.search(obs)                         and any(f in obs for f in edited):
                    syn_after = True
            ok_tot += ok
            bad_tot += bad
            if syn_after:
                broke.append((iid, res[iid], ok, bad))
            if bad >= 2:
                stuck.append((iid, res[iid], ok, bad))
                bad_by_res['resolved' if res[iid] else 'failed'] += 1

        print('=' * 72)
        print('%s   %d tasks   %d edits applied, %d rejected (%.0f%% of edit calls fail)'
              % (rd, n, ok_tot, bad_tot, 100.0 * bad_tot / max(1, ok_tot + bad_tot)))
        print('  syntax error in output AFTER our first applied edit: %d tasks (%.0f%%), '
              '%d of them resolved' % (len(broke), 100.0 * len(broke) / max(1, n),
                                       sum(1 for x in broke if x[1])))
        print('  >=2 edits rejected for no match:                     %d tasks (%.0f%%), '
              '%d of them resolved' % (len(stuck), 100.0 * len(stuck) / max(1, n),
                                       bad_by_res['resolved']))
        for iid, r, ok, bad in broke[:10]:
            print('    broke  %-20s resolved=%-5s %d applied %d rejected' % (iid, r, ok, bad))


if __name__ == '__main__':
    main(sys.argv[1:])
