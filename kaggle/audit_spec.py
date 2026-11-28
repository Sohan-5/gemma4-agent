"""Manipulation check for the FINDINGS 79b specification arm.

Written BEFORE the arm ran. The arm's prompt (variants/spec/prompts/system.md, 14b3d1) adds a
step 0 that tells the agent to write a fixed SPEC block before any tool call. The intervention
is only PRESENT if the agent actually writes it, so this counts that and nothing else. It does
not look at `resolved`: per 79b the gate is read before any outcome.

The pre-registered threshold is in 79b: the block must appear in at least 7 of 8 tasks.
0-2 of 8 closes the lever (the compliance wall extends to framing, not just action gates).
3-6 of 8 is a diluted dose and no n=129 arm follows.

Run it against the BASELINE traces too. cb9506 never mentions SPEC, so a non-zero count there
would mean this script produces false positives and its verdict on the arm is worthless.

Usage:
    python -I kaggle/audit_spec.py runs/v31                    # negative control, expect 0
    python -I kaggle/audit_spec.py <spec-run-dir>              # the real check
"""
import json
import os
import re
import sys

# SITES is the seventh field, added for the specscope bundle (FINDINGS 81). The six-field spec
# variant can still reach FULL_MIN, so one detector serves both arms.
FIELDS = ('TARGET', 'EXCEPTION', 'MESSAGE', 'RETURNS', 'TRIGGER', 'EDGES', 'SITES')
FULL_MIN = len(FIELDS) - 1   # allow the model to drop one field and still count as a block

# A line may be indented, bulleted and/or bolded before the token. The bullet alternative is
# not cosmetic: the first version of this file omitted it, and the positive control below
# scored a bold-markdown SPEC block (`- **TARGET:** ...`) as header-only. At n=8 that would
# have reported the pre-registered gate as FAIL on a successful manipulation and closed the
# lever on a formatting detail. Zero false positives on 137 real traces did not catch it,
# because a detector that always returns 0 also has zero false positives.
# ASCII only on purpose: this file is read on Windows and on Kaggle, and a literal bullet
# character here is one encoding mismatch away from changing what the gate counts.
_LEAD = '(^|\\n)[ \\t]*(?:[-*+]|\\u2022|\\d+[.)])?[ \\t]*\\**[ \\t]*'
HEADER = re.compile(_LEAD + r'SPEC[ \t]*:[ \t]*\**[ \t]*(\n|$)')


def agent_text(trace):
    """Every message the agent produced, in order. The SPEC block is prose, not a tool call."""
    for step in trace.get('steps') or []:
        if (step.get('source') or '') != 'agent':
            continue
        msg = step.get('message')
        if isinstance(msg, str) and msg.strip():
            yield msg


def score(trace):
    """(header_found, fields_found, step_index_of_first_hit or None)."""
    best = (False, 0, None)
    for i, msg in enumerate(agent_text(trace)):
        head = bool(HEADER.search(msg))
        n = sum(1 for f in FIELDS
                if re.search(_LEAD + r'%s[ \t]*\**[ \t]*:' % f, msg))
        if (head, n) > (best[0], best[1]):
            best = (head, n, i)
    return best


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    for run in argv:
        tdir = os.path.join(run, 'traces')
        if not os.path.isdir(tdir):
            print('%s: no traces/ directory' % run)
            continue
        rows = []
        for name in sorted(os.listdir(tdir)):
            if not name.endswith('.json'):
                continue
            with open(os.path.join(tdir, name), encoding='utf-8', errors='replace') as fh:
                trace = json.load(fh)
            task = name[6:-5] if name.startswith('trace_') else name[:-5]
            rows.append((task,) + score(trace))

        n = len(rows)
        if not n:
            print('%s: no traces' % run)
            continue
        full = [r for r in rows if r[1] and r[2] >= FULL_MIN]
        header_only = [r for r in rows if r[1] and r[2] < FULL_MIN]
        none = [r for r in rows if not r[1]]
        first_step = [r[3] for r in full if r[3] is not None]

        print('=== %s ===' % run)
        print('  traces                          : %d' % n)
        print('  SPEC block, >=%d of %d fields     : %d  (%.0f%%)'
              % (FULL_MIN, len(FIELDS), len(full), 100.0 * len(full) / n))
        print('  SPEC header but <%d fields       : %d' % (FULL_MIN, len(header_only)))
        print('  no SPEC block at all            : %d' % len(none))
        if first_step:
            print('  median agent step of the block  : %d (0 = before any tool call)'
                  % sorted(first_step)[len(first_step) // 2])
        if n == 8:
            print('  PRE-REGISTERED GATE (79b, >=7 of 8): %s' % ('PASS' if len(full) >= 7 else 'FAIL'))
            if len(full) <= 2:
                print('    0-2 of 8: lever closes. The compliance wall covers framing too.')
            elif len(full) < 7:
                print('    3-6 of 8: diluted dose. No n=129 arm; report as inconclusive.')
        if none and len(none) <= 10:
            print('  tasks with no block: %s' % [r[0] for r in none])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
