import json, sys, os, re, csv, ast
tdir, csvp = sys.argv[1], sys.argv[2]
meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
def tr(v): return str(v).strip().lower() in ('true','1','yes')
def plist(raw):
    raw = (raw or '').strip()
    if not raw: return []
    try: return [str(x) for x in ast.literal_eval(raw)]
    except Exception: return []
hit1 = hit3 = hit5 = 0; nohit = 0; tasks = []
for f in sorted(os.listdir(tdir)):
    task = f[6:-5]
    t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
    gold = set(plist(meta.get(task, {}).get('gold_files')))
    tops = []
    for s in t['steps']:
        obs = s.get('observation')
        if not obs: continue
        if not any(tc.get('function_name')=='run_skill_script' for tc in (s.get('tool_calls') or [])): continue
        c = obs.get('content')
        try: c = json.loads(c) if isinstance(c,str) else (c or {})
        except Exception: c = {'stdout': str(c)}
        out = c.get('stdout') or ''
        if 'Top files:' not in out: continue
        block = out.split('Top files:')[1].split('Top definitions')[0]
        files = re.findall(r'^\s+(\S+)\s+\(score', block, re.M)
        if files: tops.append(files)
    if not tops or not gold:
        nohit += 1; continue
    best = tops[0]
    r1 = best[0] in gold
    r3 = bool(gold & set(best[:3]))
    r5 = bool(gold & set(best[:5]))
    hit1 += r1; hit3 += r3; hit5 += r5
    tasks.append((task, r1, r3, r5, tr(meta[task]['touched_gold_file']), tr(meta[task]['resolved']),
                  meta[task]['repo'], best[0], sorted(gold)))
n = len(tasks)
print(f'tasks with a usable locate ranking and known gold files: {n}  (skipped {nohit})')
print(f'IN-HARNESS file hit@1 {100*hit1/n:.1f}%  hit@3 {100*hit3/n:.1f}%  hit@5 {100*hit5/n:.1f}%   (n={n})')
print( 'OFFLINE benchmark, raw problem statement, 129 tasks: hit@1 40.3%  hit@3 60.5%')
print()
ok  = [t for t in tasks if t[2]]
bad = [t for t in tasks if not t[2]]
print(f'locate hit@3 CORRECT ({len(ok):3d} tasks): agent touched gold {sum(1 for t in ok if t[4]):3d}  resolved {sum(1 for t in ok if t[5]):2d}')
print(f'locate hit@3 MISSED  ({len(bad):3d} tasks): agent touched gold {sum(1 for t in bad if t[4]):3d}  resolved {sum(1 for t in bad if t[5]):2d}')
print()
import collections
per = collections.defaultdict(lambda: [0,0,0])
for t in tasks:
    per[t[6]][0] += 1; per[t[6]][1] += t[1]; per[t[6]][2] += t[2]
print('per repo  (n, hit@1, hit@3):')
for k, v in sorted(per.items(), key=lambda x: -x[1][0]):
    print(f'  {k:22s} n={v[0]:3d}  hit@1 {v[1]:3d} ({100*v[1]/v[0]:4.1f}%)  hit@3 {v[2]:3d} ({100*v[2]/v[0]:4.1f}%)')
print()
topfiles = collections.Counter(t[7] for t in tasks)
print('most common rank-1 file returned:', topfiles.most_common(6))
