"""Regenerate the paper's figures from the committed per-task CSVs.

Run from the repository root:

    python paper/make_figs.py

Every number in a figure is computed from a CSV in `runs/`, never hard-coded, and the
script asserts the figures still match the numbers quoted in PAPER.md. If a figure and the
paper ever disagree, this fails loudly rather than drawing something plausible - the same
rule FINDINGS 25 and 26 were about.

Standard library plus matplotlib.
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent


def load(path):
    with open(path, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def funnel_counts(rows):
    """attempted -> produced a patch -> touched a gold file -> resolved."""
    return {
        'attempted': len(rows),
        'patch': sum(1 for r in rows if int(r['patch_chars'] or 0) > 0),
        'gold': sum(1 for r in rows if truthy(r['touched_gold_file'])),
        'resolved': sum(1 for r in rows if truthy(r['resolved'])),
    }


def fig1_funnel(rows, dest):
    c = funnel_counts(rows)
    n = c['attempted']
    # The third element describes what is lost *entering* that stage, not the stage itself.
    stages = [
        ('Attempted', c['attempted'], None),
        ('Produced a patch', c['patch'], 'never produced a patch'),
        ('Touched a gold file', c['gold'], 'patched, but not a file the fix needs — localisation gate'),
        ('Resolved', c['resolved'], 'right file, wrong patch — repair gate'),
    ]

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ys = range(len(stages))[::-1]
    labels, values = [], []
    for (name, v, _), y in zip(stages, ys):
        ax.barh(y, v, height=0.62, color='#4a6fa5', edgecolor='none')
        ax.text(v + n * 0.012, y, f'{v}  ({100 * v / n:.1f}%)',
                va='center', ha='left', fontsize=10.5)
        labels.append(name)
        values.append(v)

    # Annotate what is lost at each step: that is where the paper's two gates live.
    for i in range(len(stages) - 1):
        lost = values[i] - values[i + 1]
        y_mid = list(ys)[i] - 0.5
        ax.text(n * 0.015, y_mid, f'↓ {lost} lost  ({stages[i + 1][2]})',
                va='center', ha='left', fontsize=8.5, color='#8a4a2a', style='italic')

    ax.set_yticks(list(ys))
    ax.set_yticklabels(labels, fontsize=10.5)
    ax.set_xlim(0, n * 1.22)
    ax.set_xlabel('tasks', fontsize=10)
    ax.set_title('Where 129 tasks are lost: Gemma 4 E4B, no adapter, 129 public dev tasks',
                 fontsize=11.5, pad=12)
    for side in ('top', 'right', 'left'):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis='y', length=0)
    fig.tight_layout()
    fig.savefig(dest, dpi=200)
    plt.close(fig)
    return c


def main():
    anchor = ROOT / 'runs' / 'v15' / 'results_e4b_full_n129_r1.csv'
    if not anchor.is_file():
        sys.exit(f'missing {anchor}')
    rows = load(anchor)

    dest = OUT / 'fig1_funnel.png'
    c = fig1_funnel(rows, dest)

    # The paper quotes these four numbers in section 4. Keep them in step.
    expected = {'attempted': 129, 'patch': 115, 'gold': 82, 'resolved': 14}
    if c != expected:
        sys.exit(f'figure disagrees with PAPER.md: computed {c}, paper says {expected}')

    print(f'wrote {dest.relative_to(ROOT)}')
    print('  ' + ', '.join(f'{k} {v}' for k, v in c.items()))
    print(f'  resolved {100 * c["resolved"] / c["attempted"]:.1f}%, '
          f'patch {100 * c["patch"] / c["attempted"]:.1f}%, '
          f'gold {100 * c["gold"] / c["attempted"]:.1f}%')


if __name__ == '__main__':
    main()
