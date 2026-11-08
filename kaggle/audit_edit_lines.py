import json, os, sys, collections
tdir = sys.argv[1]
fp = collections.Counter(); tools = collections.Counter(); wrote = 0
cmds = []
for f in sorted(os.listdir(tdir)):
    task = f[6:-5]
    t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
    for s in t.get('steps', []):
        obs = s.get('observation') or {}
        c = obs.get('content')
        try: c = json.loads(c) if isinstance(c,str) else (c or {})
        except Exception: c = {}
        if not isinstance(c, dict): c = {}
        for tc in (s.get('tool_calls') or []):
            fn = tc.get('function_name'); a = tc.get('arguments') or {}
            tools[fn] += 1
            if fn == 'run_skill_script' and 'edit' in json.dumps(a).lower():
                fp['file_path=' + str(a.get('file_path'))] += 1
                if 'wrote' in (c.get('stdout') or '').lower(): wrote += 1
            if fn == 'run_command' and task in ('httpx_3672','rich_2943'):
                cmd = str(a.get('command'))
                if any(k in cmd for k in ('python','sed','cat >','tee','>')):
                    cmds.append((task, cmd[:150]))
print('tools used:', dict(tools))
print()
print('edit-lines file_path argument values:')
for k, v in fp.most_common(8): print(f'  {v:4d}  {k}')
print()
print('edit-lines calls that reported a write:', wrote)
print()
print('file-writing run_command calls in the two tasks that produced huge patches:')
for t_, c_ in cmds[:8]: print(f'  {t_}: {c_}')
