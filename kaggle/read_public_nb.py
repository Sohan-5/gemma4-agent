"""Extract the submission config from a public competition notebook.

Downloaded notebooks are untrusted data: this only reads and prints, never executes.
  python -I kaggle/read_public_nb.py <notebook.ipynb>
"""
import json, re, sys

nb = json.load(open(sys.argv[1], encoding='utf-8'))
src = []
for c in nb.get('cells', []):
    t = ''.join(c.get('source') or [])
    src.append(('MD' if c.get('cell_type') == 'markdown' else 'CODE', t))
whole = '\n'.join(t for _, t in src)

print('=' * 70)
print(sys.argv[1].split('/')[-1], '|', len(src), 'cells')

print('\n--- base model(s) mentioned ---')
for m in sorted(set(re.findall(r'gemma-4-[a-z0-9]+(?:b)?-it[a-z0-9\-]*', whole))):
    print('  ', m, '  x%d' % whole.count(m))

print('\n--- budgets ---')
for k in ('max_tool_calls', 'max_time_minutes', 'max_turns', 'timeout_seconds',
          'temperature', 'top_p', 'max_output_tokens', 'thinking_budget'):
    hits = sorted(set(re.findall(k + r'\s*[:=]\s*([0-9.]+)', whole)))
    if hits:
        print('  %-18s %s' % (k, ', '.join(hits)))

print('\n--- agent.yaml / tools / skills ---')
for pat, label in ((r'^\s*-\s*(run_command|read_file|edit_file|write_file|'
                    r'get_code_neighbors|get_code_subgraph|search_similar_code|'
                    r'get_status|submit_patch)\s*$', 'tool'),
                   (r'(LlmAgent|SequentialAgent|ParallelAgent|LoopAgent)', 'agent class'),
                   (r'skills/[a-zA-Z0-9_\-]+', 'skill')):
    hits = sorted(set(re.findall(pat, whole, re.M)))
    if hits:
        print('  %-12s %s' % (label, ', '.join(hits)))

print('\n--- cells that look like the submission config ---')
for kind, t in src:
    if kind != 'CODE':
        continue
    if re.search(r'agent\.yaml|eval_config|instruction:|%%writefile', t):
        head = t.strip()
        print('\n  [cell]', head[:1500])
