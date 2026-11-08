import json, sys, os, collections, re
d = sys.argv[1]
cats = collections.Counter()
roots = collections.Counter()
tasks_calling = set(); tasks_hit = set()
examples = []
tools = collections.Counter()
for f in sorted(os.listdir(d)):
    task = f[6:-5]
    t = json.load(open(os.path.join(d, f), encoding='utf-8'))
    for s in t['steps']:
        for tc in (s.get('tool_calls') or []):
            tools[tc.get('function_name')] += 1
        obs = s.get('observation')
        if not obs: continue
        name = ((obs.get('extra') or {}).get('tool_name')) or ''
        calls = [tc.get('function_name') for tc in (s.get('tool_calls') or [])]
        if 'run_skill_script' not in calls and name != 'run_skill_script':
            continue
        args = {}
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') == 'run_skill_script':
                args = tc.get('arguments') or {}
        if 'locate' not in json.dumps(args): continue
        tasks_calling.add(task)
        content = obs.get('content')
        try:
            c = json.loads(content) if isinstance(content, str) else (content or {})
        except Exception:
            c = {'stdout': str(content)}
        out = (c.get('stdout') or '') + (c.get('stderr') or '') + str(c.get('error_code') or '') + str(c.get('error') or '')
        m = re.search(r'# searching (\S+) \(found via ([a-z.\-]+)\)', out)
        if m: roots[m.group(2)] += 1
        if 'INVALID_ARGUMENT' in out or "is required" in out or 'not found' in out.lower() and 'Skill' in out:
            cats['invalid_call'] += 1
        elif 'ERROR: cannot find the repository' in out:
            cats['no_root'] += 1
        elif 'No matches' in out:
            cats['no_matches'] += 1
        elif 'Top files:' in out:
            # real hit? is top file inside the sandbox workspace and not the skill's own dir
            top = re.search(r'Top files:\s*\n\s+(\S+)\s+\(score ([\d.]+)\)', out)
            if top and 'skills/' not in top.group(1) and 'locate' not in top.group(1):
                cats['real_hit'] += 1; tasks_hit.add(task)
                if len(examples) < 5: examples.append((task, top.group(1), top.group(2), m.group(2) if m else '?'))
            else:
                cats['self_index'] += 1
        else:
            cats['other'] += 1
            if len(examples) < 8: examples.append((task, 'OTHER', out[:200].replace('\n','|'), ''))
print('locate calls by outcome:', dict(cats))
print('total locate calls:', sum(cats.values()))
print('roots used:', dict(roots))
print('tasks that called locate:', len(tasks_calling), 'of 129')
print('tasks with >=1 real hit:', len(tasks_hit))
print('all tool calls:', dict(tools))
print('examples:')
for e in examples: print('  ', e)
