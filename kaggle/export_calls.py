"""Export one row per tool call, with no competition text in it.

    python -I kaggle/export_calls.py runs/v21/traces runs/v21/calls.csv

Why this exists. Every call-level table in the paper (edit failure rate and its reasons, the
old_string size bands, locate hit@k by query source) is computed from the agent traces. But a
trace embeds the task's problem statement verbatim - 629 KB of Google's `tasks.jsonl` text
across v21's 129 traces - and `.gitignore` already refuses to redistribute that data per the
competition rules. So the traces cannot be published, and without them the paper's call-level
claims are not reproducible by a reader.

This resolves both: it writes the *derived* facts each audit actually consumes - tool name,
status, error class, argument sizes, whether a locate query matched the documentation example -
and no free text from the task. A reader can recompute every table from this file. What they
cannot do is re-derive new claims from the raw traces, so the paper should say that plainly
rather than implying full trace availability.

Columns carry no problem statement, no file contents, no model prose: only names, counts,
statuses and the one boolean about query provenance.
"""
import csv, json, os, sys

CANNED = 'session.merge_environment_settings verify'


def classify_edit(msg):
    low = (msg or '').lower()
    if 'old_string not found' in low or 'failed to replace' in low:
        return 'old_string not found'
    if 'occurs' in low and 'times' in low:
        return 'old_string not unique'
    if 'traversal' in low:
        return 'path traversal'
    if 'no such file' in low or 'does not exist' in low:
        return 'file does not exist'
    return 'other' if msg else ''


def main():
    tdir, dest = sys.argv[1], sys.argv[2]
    rows = []
    for f in sorted(os.listdir(tdir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5] if f.startswith('trace_') else f[:-5]
        t = json.load(open(os.path.join(tdir, f), encoding='utf-8'))
        for i, s in enumerate(t.get('steps', [])):
            obs = s.get('observation')
            if not obs:
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {}
            if not isinstance(c, dict):
                c = {}
            for tc in (s.get('tool_calls') or []):
                fn = tc.get('function_name') or ''
                a = tc.get('arguments') or {}
                stdout = c.get('stdout') or ''
                row = {
                    'task': task,
                    'step': s.get('step_id', i),
                    'tool': fn,
                    'status': c.get('status') or '',
                    'error_code': c.get('error_code') or '',
                    'edit_error_class': '',
                    'old_string_lines': '',
                    'match_strategy': '',
                    'skill_name': a.get('skill_name') or '',
                    'skill_script': a.get('file_path') or '',
                    'locate_query_canned': '',
                    'locate_top_files': '',
                    'locate_returned_ranking': '',
                }
                if fn == 'edit_file':
                    row['edit_error_class'] = classify_edit(c.get('error_message'))
                    row['old_string_lines'] = len(str(a.get('old_string') or '').splitlines()) or 1
                    row['match_strategy'] = c.get('strategy') or ''
                if fn == 'run_skill_script' and 'locate' in json.dumps(a):
                    pa = a.get('positional_args') or []
                    if isinstance(pa, str):
                        pa = [pa]
                    q = ' '.join(str(x) for x in pa)
                    row['locate_query_canned'] = str(q.strip().lower() == CANNED)
                    row['locate_returned_ranking'] = str('Top files:' in stdout)
                    if 'Top files:' in stdout:
                        block = stdout.split('Top files:')[1].split('Top definitions')[0]
                        import re
                        hits = re.findall(r'^\s+(\S+)\s+\(score', block, re.M)
                        # file PATHS are the repository's own, public open source, not task text
                        row['locate_top_files'] = '|'.join(hits[:5])
                rows.append(row)
    if not rows:
        sys.exit('no tool calls found in ' + tdir)
    with open(dest, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f'wrote {dest}: {len(rows)} tool calls from {len(set(r["task"] for r in rows))} tasks')
    import collections
    print('  by tool:', dict(collections.Counter(r['tool'] for r in rows).most_common()))


if __name__ == '__main__':
    main()
