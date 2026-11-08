import json, sys, os, collections, statistics
tdir = sys.argv[1]
qs = []
for f in sorted(os.listdir(tdir)):
    task = f[6:-5]
    t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
    for s in t['steps']:
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') != 'run_skill_script': continue
            a = tc.get('arguments') or {}
            if 'locate' not in json.dumps(a): continue
            pa = a.get('positional_args') or a.get('args') or []
            if isinstance(pa, str): pa = [pa]
            q = ' '.join(str(x) for x in pa)
            qs.append((task, a.get('skill_name'), a.get('file_path'), q))
print('locate invocations:', len(qs))
lens = [len(q[3].split()) for q in qs if q[3]]
print('query length in words: mean %.1f  median %d  min %d  max %d' % (
    statistics.mean(lens), statistics.median(lens), min(lens), max(lens)))
print()
print('first 25 queries:')
for t, sk, fp, q in qs[:25]:
    print(f'  {t:18s} {q[:110]!r}')
print()
print('empty / missing queries:', sum(1 for q in qs if not q[3].strip()))
print('calls missing skill_name:', sum(1 for q in qs if not q[1]))
print('distinct queries:', len({q[3] for q in qs}), 'of', len(qs))
dup = collections.Counter(q[3] for q in qs)
print('most repeated queries:')
for q, c in dup.most_common(5):
    print(f'  x{c}  {q[:100]!r}')
