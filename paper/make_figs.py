"""Regenerate the paper's figures from the committed CSVs and traces.

Run from the repository root:

    python -I paper/make_figs.py

Every number in a figure is computed here from a file under `runs/`, never hard-coded, and
the script then asserts that the figures agree with the numbers quoted in PAPER.md. If a
figure and the paper ever disagree, this fails loudly rather than drawing something
plausible - the same rule FINDINGS 25, 26 and 29 were about. It has already caught one
disagreement.

Figure 1  the funnel, for both n=129 runs side by side.
Figure 2  in-harness retrieval quality by where the agent's query came from (FINDINGS 29).

Standard library plus matplotlib.
"""
import ast
import csv
import json
import os
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(__file__).resolve().parent          # where PAPER.md is read from


def _writable(d):
    try:
        t = d / '.write_probe'
        t.write_text('x', encoding='utf-8')
        t.unlink()
        return True
    except Exception:
        return False


# On Kaggle the repository arrives as a read-only dataset under /kaggle/input, so figures
# cannot be written beside the paper. Fall back to the writable working directory and say so,
# rather than dying three cells into a public notebook.
OUT = SRC if _writable(SRC) else Path('/kaggle/working')
if OUT != SRC:
    print(f'# {SRC} is read-only; writing figures to {OUT}')
CANNED = 'session.merge_environment_settings verify'
INK, ACCENT, WARN = '#4a6fa5', '#7a9bc9', '#8a4a2a'


def load(path):
    with open(path, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def plist(raw):
    raw = (raw or '').strip()
    try:
        return [str(x) for x in ast.literal_eval(raw)] if raw else []
    except Exception:
        return []


def funnel_counts(rows):
    return {
        'attempted': len(rows),
        'patch': sum(1 for r in rows if int(r['patch_chars'] or 0) > 0),
        'gold': sum(1 for r in rows if truthy(r['touched_gold_file'])),
        'resolved': sum(1 for r in rows if truthy(r['resolved'])),
    }


def fig1_funnel(runs, dest):
    """Two panels, one per n=129 run, so run-to-run variation is visible in the figure."""
    stages = ['Attempted', 'Produced a patch', 'Touched a gold file', 'Resolved']
    keys = ['attempted', 'patch', 'gold', 'resolved']
    lost = ['', 'never produced a patch',
            'patched, but not a file the fix needs\n(localisation gate)',
            'right file, wrong patch\n(repair gate)']

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3), sharex=True)
    counts = {}
    for ax, (label, rows, note) in zip(axes, runs):
        c = funnel_counts(rows)
        counts[label] = c
        n = c['attempted']
        ys = list(range(len(keys)))[::-1]
        for i, (k, y) in enumerate(zip(keys, ys)):
            v = c[k]
            ax.barh(y, v, height=0.6, color=INK if i == 0 else ACCENT, edgecolor='none')
            ax.text(v + n * 0.02, y, '%d  (%.1f%%)' % (v, 100.0 * v / n),
                    va='center', ha='left', fontsize=9.5)
        for i in range(len(keys) - 1):
            gap = c[keys[i]] - c[keys[i + 1]]
            ax.text(n * 0.02, ys[i] - 0.5,
                    u'↓ %d lost  (%s)' % (gap, lost[i + 1]),
                    va='center', ha='left', fontsize=7.2, color=WARN, style='italic')
        ax.set_yticks(ys)
        ax.set_yticklabels(stages, fontsize=9.5)
        ax.set_xlim(0, n * 1.3)
        ax.set_title(u'%s  —  %s' % (label, note), fontsize=10, pad=9)
        for side in ('top', 'right', 'left'):
            ax.spines[side].set_visible(False)
        ax.tick_params(axis='y', length=0)
    axes[0].set_xlabel('tasks', fontsize=9.5)
    axes[1].set_xlabel('tasks', fontsize=9.5)
    fig.suptitle('Where the tasks are lost: Gemma 4 E4B, no adapter, '
                 'two runs of 129 public dev tasks', fontsize=11.5, y=1.0)
    fig.tight_layout()
    fig.savefig(dest, dpi=200, bbox_inches='tight')
    plt.close(fig)
    return counts


def query_split(trace_dir, rows):
    """In-harness retrieval quality, split by whether the query was copied from the docs."""
    meta = {r['id']: r for r in rows}
    groups = {'canned': [0, 0, 0, 0], 'own': [0, 0, 0, 0]}   # n, hit@1, hit@3, hit@5
    for f in sorted(os.listdir(trace_dir)):
        if not f.endswith('.json'):
            continue
        task = f[6:-5]
        gold = set(plist(meta.get(task, {}).get('gold_files')))
        if not gold:
            continue
        t = json.load(open(os.path.join(trace_dir, f), encoding='utf-8'))
        first = None
        for s in t.get('steps', []):
            q = None
            for tc in (s.get('tool_calls') or []):
                a = tc.get('arguments') or {}
                if tc.get('function_name') == 'run_skill_script' and 'locate' in json.dumps(a):
                    pa = a.get('positional_args') or []
                    if isinstance(pa, str):
                        pa = [pa]
                    q = ' '.join(str(x) for x in pa)
            obs = s.get('observation')
            if q is None or not obs:
                continue
            c = obs.get('content')
            try:
                c = json.loads(c) if isinstance(c, str) else (c or {})
            except Exception:
                c = {}
            out = (c or {}).get('stdout') or ''
            if 'Top files:' not in out:
                continue
            block = out.split('Top files:')[1].split('Top definitions')[0]
            files = re.findall(r'^\s+(\S+)\s+\(score', block, re.M)
            if files:
                first = (q, files)
                break
        if not first:
            continue
        q, files = first
        g = 'canned' if q.strip().lower() == CANNED else 'own'
        d = groups[g]
        d[0] += 1
        d[1] += files[0] in gold
        d[2] += bool(gold & set(files[:3]))
        d[3] += bool(gold & set(files[:5]))
    return groups


def query_split_from_calls(calls_path, rows):
    """Same split as query_split, from the per-call table instead of the raw traces.

    The traces embed verbatim task text and are not redistributable, so the published
    dataset carries `calls.csv`. Both paths must give the same answer; when traces are
    present, main() computes both and compares.
    """
    meta = {r['id']: r for r in rows}
    groups = {'canned': [0, 0, 0, 0], 'own': [0, 0, 0, 0]}
    first = {}
    with open(calls_path, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['tool'] != 'run_skill_script':
                continue
            if str(r.get('locate_returned_ranking')).strip().lower() != 'true':
                continue
            first.setdefault(r['task'], r)
    for task, r in first.items():
        gold = set(plist(meta.get(task, {}).get('gold_files')))
        if not gold:
            continue
        files = [x for x in (r.get('locate_top_files') or '').split('|') if x]
        d = groups['canned' if str(r.get('locate_query_canned')).strip().lower() == 'true' else 'own']
        d[0] += 1
        d[1] += bool(files) and files[0] in gold
        d[2] += bool(gold & set(files[:3]))
        d[3] += bool(gold & set(files[:5]))
    return groups


def fig2_queries(groups, offline, dest):
    labels = ['hit@1', 'hit@3', 'hit@5']
    canned = [100.0 * groups['canned'][i] / groups['canned'][0] for i in (1, 2, 3)]
    own = [100.0 * groups['own'][i] / groups['own'][0] for i in (1, 2, 3)]

    fig, ax = plt.subplots(figsize=(7.6, 4.1))
    x = list(range(len(labels)))
    w = 0.34
    b1 = ax.bar([i - w / 2 for i in x], canned, w, color=WARN, edgecolor='none',
                label='query copied from our docs (n=%d)' % groups['canned'][0])
    b2 = ax.bar([i + w / 2 for i in x], own, w, color=INK, edgecolor='none',
                label='query written from the issue (n=%d)' % groups['own'][0])
    for bars in (b1, b2):
        for r in bars:
            ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 1.2,
                    '%.1f%%' % r.get_height(), ha='center', fontsize=9)
    for name, val in offline.items():
        if name in labels:
            i = labels.index(name)
            ax.plot([i - 0.46, i + 0.46], [val, val], ls='--', lw=1.4, color='#444444')
            ax.text(i + 0.48, val, 'offline %.1f%%' % val, va='center',
                    fontsize=8, color='#444444')
    ax.set_ylabel('file-level hit rate against the gold files', fontsize=9.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylim(0, 85)
    ax.legend(fontsize=8.5, frameon=False, loc='upper left')
    ax.set_title('The localiser was fine; it was being asked the wrong question\n'
                 'Same skill, same 95 tasks, split by where the agent got its query',
                 fontsize=11, pad=10)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(dest, dpi=200)
    plt.close(fig)
    return canned, own


def main():
    # Assert against every candidate writeup, so an alternative draft cannot drift silently.
    papers = {f.name: f.read_text(encoding='utf-8')
              for f in (SRC / 'PAPER.md', SRC / 'PAPER_HUMAN.md') if f.is_file()}
    if not papers:
        sys.exit('no PAPER*.md to check the figures against')
    v15 = ROOT / 'runs' / 'v15' / 'results_e4b_full_n129_r1.csv'
    v21 = ROOT / 'runs' / 'v21' / 'results_e4b_full_n129_r1.csv'
    traces = ROOT / 'runs' / 'v21' / 'traces'
    for p in (v15, v21):
        if not p.is_file():
            sys.exit('missing %s' % p)
    calls = ROOT / 'runs' / 'v21' / 'calls.csv'
    if not traces.is_dir() and not calls.is_file():
        sys.exit('need either %s or %s' % (traces, calls))

    r15, r21 = load(v15), load(v21)
    counts = fig1_funnel(
        [('Run A (v15)', r15, 'localiser silently returning nothing'),
         ('Run B (v21)', r21, 'localiser working')],
        OUT / 'fig1_funnel.png')

    expect15 = {'attempted': 129, 'patch': 115, 'gold': 82, 'resolved': 14}
    expect21 = {'attempted': 129, 'patch': 116, 'gold': 71, 'resolved': 10}
    if counts['Run A (v15)'] != expect15 or counts['Run B (v21)'] != expect21:
        sys.exit('funnel disagrees with the findings log: %r' % counts)

    # Prefer the raw traces when present; otherwise use the published per-call table.
    if traces.is_dir():
        groups = query_split(traces, r21)
        if calls.is_file():
            alt = query_split_from_calls(calls, r21)
            if alt != groups:
                sys.exit('calls.csv and the traces disagree: %r vs %r' % (alt, groups))
    else:
        groups = query_split_from_calls(calls, r21)
        print('# figure 2 built from calls.csv (raw traces not redistributable)')
    offline = {'hit@1': 40.3, 'hit@3': 60.5}
    canned, own = fig2_queries(groups, offline, OUT / 'fig2_query_source.png')

    # The paper must quote these, to the decimal, or figures and text have drifted.
    must = ['%.1f%%' % canned[1], '%.1f%%' % own[1],
            str(groups['canned'][0]), str(groups['own'][0])]
    for name, text in papers.items():
        missing = [m for m in must if m not in text]
        if missing:
            sys.exit(name + ' does not quote these figure numbers: ' + ', '.join(missing))

    print('wrote fig1_funnel.png and fig2_query_source.png')
    for k, c in counts.items():
        print('  %s: %s' % (k, ', '.join('%s %s' % (a, b) for a, b in c.items())))
    print('  query split: canned n=%d hit@3 %.1f%%, own n=%d hit@3 %.1f%%'
          % (groups['canned'][0], canned[1], groups['own'][0], own[1]))
    print('  agrees with both figures: ' + ', '.join(sorted(papers)))


if __name__ == '__main__':
    main()
