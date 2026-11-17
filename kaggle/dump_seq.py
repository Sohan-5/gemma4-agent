"""Print the raw tool sequence per task, so a disagreement between two audits can be settled."""
import json, os, sys, re
tdir = sys.argv[1]
for f in sorted(os.listdir(tdir)):
    if not f.endswith('.json'):
        continue
    t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
    seq = []
    for s in t.get('steps', []):
        for tc in (s.get('tool_calls') or []):
            fn = tc.get('function_name')
            a = tc.get('arguments') or {}
            if fn == 'run_command':
                cmd = str(a.get('command') or '')
                tag = ('REPRO' if re.search(r'python3?\s+-c', cmd) else
                       'PYTEST' if re.search(r'\b(pytest|unittest)\b', cmd) else 'cmd')
                seq.append(tag)
            elif fn == 'edit_file':
                seq.append('EDIT')
            elif fn == 'write_file':
                seq.append('WRITE')
            elif fn == 'read_file':
                seq.append('read')
            elif fn == 'run_skill_script':
                seq.append('locate')
            elif fn == 'submit_patch':
                seq.append('SUBMIT')
            else:
                seq.append(fn or '?')
    print(f'{f[6:-5]:22s} {" ".join(seq)}')
