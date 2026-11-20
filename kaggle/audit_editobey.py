"""Does the agent obey the edit-retry rule it is already given?

FINDINGS 53 proposed a prompt rule - after a rejected edit, re-read the region before
retrying, and never resend a rejected `old_string`. Checking `system_as_run.md` for both runs
first (FINDINGS 43a: a compliance detector is written against the prompt that actually ran,
never against the working tree) shows the rule was ALREADY THERE in v25 and v26. So the ~50%
rejection rate happened with the instruction in place, and the lever is not "add the rule".

The remaining question is compliance. After a rejected edit the agent either re-reads, as told,
or fires another edit. And the strongest violation is resending a byte-identical `old_string`
that was already rejected, which the prompt forbids in those words.

  python -I kaggle/audit_editobey.py runs/v25 runs/v26

Reads only committed run artifacts.
"""
import glob, json, os, sys, collections


def main(run_dirs):
    for rd in run_dirs:
        nxt = collections.Counter()
        resend_same = resend_tot = 0
        tasks_resending = set()
        for tf in sorted(glob.glob(os.path.join(rd, 'traces', '*.json'))):
            iid = os.path.basename(tf)[6:-5]
            with open(tf, encoding='utf-8') as fh:
                steps = json.load(fh).get('steps', [])
            rejected = []          # (filepath, old_string) of every rejected edit so far
            pending = False        # last edit call was rejected
            for s in steps:
                calls = [tc for tc in (s.get('tool_calls') or []) if tc.get('function_name')]
                if not calls:
                    continue
                name = calls[0].get('function_name')
                if pending:
                    nxt[name] += 1
                    pending = False
                obs = str(s.get('observation') or '')
                for tc in calls:
                    if tc.get('function_name') != 'edit_file':
                        continue
                    a = tc.get('arguments') or {}
                    key = (str(a.get('filepath') or ''), str(a.get('old_string') or ''))
                    applied = '"status": "ok"' in obs or "'status': 'ok'" in obs
                    if not applied:
                        if key in rejected:
                            resend_same += 1
                            tasks_resending.add(iid)
                        resend_tot += 1
                        rejected.append(key)
                        pending = True
        tot = sum(nxt.values())
        print('=' * 70)
        print('%s   %d rejected edits followed by another call' % (rd, tot))
        for k, v in nxt.most_common(6):
            mark = '  <- obeys the rule' if k == 'read_file' else ''
            print('   next call: %-20s %4d (%4.1f%%)%s' % (k, v, 100.0 * v / max(1, tot), mark))
        print('   byte-identical old_string resent after rejection: %d of %d rejections '
              '(%.0f%%), across %d tasks'
              % (resend_same, resend_tot, 100.0 * resend_same / max(1, resend_tot),
                 len(tasks_resending)))


if __name__ == '__main__':
    main(sys.argv[1:])
