import json, sys, os, re, csv, ast, collections
tdir, csvp = sys.argv[1], sys.argv[2]
meta = {r['id']: r for r in csv.DictReader(open(csvp, encoding='utf-8'))}
CANNED = 'session.merge_environment_settings verify'
def plist(raw):
    raw = (raw or '').strip()
    try: return [str(x) for x in ast.literal_eval(raw)] if raw else []
    except Exception: return []
def tr(v): return str(v).strip().lower() in ('true','1','yes')
groups = collections.defaultdict(lambda: {'n':0,'h1':0,'h3':0,'h5':0,'gold':0,'res':0})
for f in sorted(os.listdir(tdir)):
    task = f[6:-5]
    t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
    gold = set(plist(meta.get(task, {}).get('gold_files')))
    if not gold: continue
    pairs = []
    pending = None
    for s in t['steps']:
        q = None
        for tc in (s.get('tool_calls') or []):
            if tc.get('function_name') == 'run_skill_script' and 'locate' in json.dumps(tc.get('arguments') or {}):
                a = tc.get('arguments') or {}
                pa = a.get('positional_args') or []
                if isinstance(pa, str): pa = [pa]
                q = ' '.join(str(x) for x in pa)
        obs = s.get('observation')
        if q is None or not obs: continue
        c = obs.get('content')
        try: c = json.loads(c) if isinstance(c,str) else (c or {})
        except Exception: c = {'stdout': str(c)}
        out = c.get('stdout') or ''
        if 'Top files:' not in out: continue
        block = out.split('Top files:')[1].split('Top definitions')[0]
        files = re.findall(r'^\s+(\S+)\s+\(score', block, re.M)
        if files: pairs.append((q, files))
    if not pairs: continue
    q, files = pairs[0]
    g = 'canned' if q.strip().lower() == CANNED else 'own words'
    d = groups[g]
    d['n'] += 1
    d['h1'] += files[0] in gold
    d['h3'] += bool(gold & set(files[:3]))
    d['h5'] += bool(gold & set(files[:5]))
    d['gold'] += tr(meta[task]['touched_gold_file'])
    d['res'] += tr(meta[task]['resolved'])
print('First locate call per task, split by whether the query was copied from the docs:')
print(f"{'group':12s} {'tasks':>6s} {'hit@1':>8s} {'hit@3':>8s} {'hit@5':>8s} {'gold-file':>10s} {'resolved':>9s}")
for g in ('canned', 'own words'):
    d = groups[g]
    if not d['n']: continue
    print(f"{g:12s} {d['n']:6d} {100*d['h1']/d['n']:7.1f}% {100*d['h3']/d['n']:7.1f}% {100*d['h5']/d['n']:7.1f}% "
          f"{100*d['gold']/d['n']:9.1f}% {100*d['res']/d['n']:8.1f}%")
# two-proportion z on hit@3
import math
a, b = groups['own words'], groups['canned']
if a['n'] and b['n']:
    p1, n1 = a['h3']/a['n'], a['n']; p2, n2 = b['h3']/b['n'], b['n']
    p = (a['h3']+b['h3'])/(n1+n2)
    se = math.sqrt(p*(1-p)*(1/n1+1/n2))
    z = (p1-p2)/se if se else 0
    from math import erf
    pv = 2*(1-0.5*(1+erf(abs(z)/math.sqrt(2))))
    print(f"\nhit@3, own words vs canned: {100*p1:.1f}% vs {100*p2:.1f}%  z={z:.2f}  p={pv:.4f}")
