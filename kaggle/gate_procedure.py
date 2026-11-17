"""GATE 2 (FINDINGS 40a): how much of the supervised text is the source dataset's own
procedure rather than task content?

An adapter that recites someone else's agent loop will not follow our prompt however well
its tool calls parse. Run on CPU, costs nothing:

    python -I kaggle/gate_procedure.py <path to train.jsonl> [max_records]
"""
import json, re, sys, collections, statistics

# Scaffolding markers, each seen in the real corpus. Kept separate so the report says which.
MARKERS = {
    '## Phase': re.compile(r'^#+\s*Phase\b', re.M | re.I),
    'numbered step heading (### 1.2)': re.compile(r'^#+\s*\d+\.\d', re.M),
    'Problem Analysis / Understanding': re.compile(
        r'^#+.*\b(problem analysis|understanding the (issue|problem))', re.M | re.I),
    'Let me / I will narration': re.compile(r'^\s*(Let me|I will|I need to|Now I)\b', re.M),
}

path = sys.argv[1]
cap = int(sys.argv[2]) if len(sys.argv) > 2 else 0

n = 0
hits = collections.Counter()
any_hit = 0
prose_chars, call_chars = [], []
no_prose = 0
with open(path, encoding='utf-8') as f:
    for line in f:
        r = json.loads(line)
        msgs = r.get('messages') or []
        # The supervised target is the final assistant turn.
        tgt = next((m for m in reversed(msgs) if m.get('role') == 'assistant'), None)
        if tgt is None:
            continue
        n += 1
        prose = str(tgt.get('content') or '')
        calls = json.dumps(tgt.get('tool_calls') or [])
        prose_chars.append(len(prose))
        call_chars.append(len(calls) if tgt.get('tool_calls') else 0)
        if not prose.strip():
            no_prose += 1
        found = False
        for name, rx in MARKERS.items():
            if rx.search(prose):
                hits[name] += 1
                found = True
        any_hit += found
        if cap and n >= cap:
            break

print(f'supervised assistant turns examined: {n}')
print(f'  carry at least one procedure marker: {any_hit} ({100*any_hit/n:.1f}%)')
for k, v in hits.most_common():
    print(f'    {v:6d} ({100*v/n:5.1f}%)  {k}')
print(f'  no prose at all (pure tool call): {no_prose} ({100*no_prose/n:.1f}%)')
tot_p, tot_c = sum(prose_chars), sum(call_chars)
print(f'  supervised characters: prose {tot_p:,} vs tool-call JSON {tot_c:,}'
      f'  -> prose is {100*tot_p/(tot_p+tot_c):.1f}% of what is trained on')
print(f'  prose chars per turn: median {statistics.median(prose_chars):.0f}, '
      f'mean {statistics.mean(prose_chars):.0f}, max {max(prose_chars)}')
