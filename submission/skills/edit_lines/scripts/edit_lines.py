"""Replace a range of lines in a file, addressed by line number.

Usage:
    python3 edit_lines.py <path> <start_line> <end_line> <new_text> [--root /workspace]

`edit_file` asks for the existing text as `old_string` and fails when the model does not
reproduce it exactly. Measured over the 129 dev tasks: 395 edit_file calls, 177 failures,
150 of them `old_string not found`, and the failure rate rises with how much text is
matched - 32% at one line, 67% at eleven or more (FINDINGS 22). Telling the model to match
less did not change its behaviour at all (FINDINGS 23).

Line numbers remove the failure mode: the caller never has to reproduce existing text, only
supply the replacement. `read_file` already returns start_line and end_line, so the numbers
are in front of the model when it decides to edit.

Both line numbers are 1-indexed and inclusive, matching read_file. To insert without
deleting anything, pass end_line = start_line - 1.

The edit is checked before it lands: for a .py file the result must still parse, or nothing
is written and the original lines are printed back. A patch that does not compile cannot
pass a hidden test, so refusing is strictly better than writing it.

Pure standard library.
"""
import argparse
import ast
import os
import sys


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('start_line', type=int)
    ap.add_argument('end_line', type=int)
    ap.add_argument('new_text')
    ap.add_argument('--root', default='/workspace')
    a = ap.parse_args(argv)

    path = a.path if os.path.isabs(a.path) else os.path.join(a.root, a.path)
    if not os.path.isfile(path):
        print(f'ERROR: no such file: {path}')
        return 2

    with open(path, encoding='utf-8') as f:
        src = f.read()
    lines = src.splitlines(keepends=True)
    n = len(lines)

    # end < start means "insert before start", so end may legitimately be start - 1.
    if a.start_line < 1 or a.start_line > n + 1:
        print(f'ERROR: start_line {a.start_line} is outside 1..{n + 1} for {a.path}')
        return 2
    if a.end_line > n or a.end_line < a.start_line - 1:
        print(f'ERROR: end_line {a.end_line} is outside {a.start_line - 1}..{n} for {a.path}')
        return 2

    i, j = a.start_line - 1, a.end_line           # j is exclusive, and == i for an insert
    new = a.new_text if a.new_text.endswith('\n') else a.new_text + '\n'
    out = ''.join(lines[:i]) + new + ''.join(lines[j:])

    if path.endswith('.py'):
        try:
            ast.parse(out)
        except SyntaxError as e:
            print(f'REFUSED: the result would not parse: {e.msg} at line {e.lineno}')
            print('Nothing was written. These are the exact lines you asked to replace:')
            for k in range(i, min(j, n)):
                print(f'{k + 1:>6}  {lines[k].rstrip()}')
            print('Check the indentation of your replacement against them and try again.')
            return 1

    with open(path, 'w', encoding='utf-8') as f:
        f.write(out)

    removed, added = j - i, len(new.splitlines())
    print(f'OK: {a.path} lines {a.start_line}-{a.end_line}: '
          f'{removed} line(s) removed, {added} added.')
    lo, hi = max(0, i - 2), min(len(out.splitlines()), i + added + 2)
    print('Result, with context:')
    for k, l in enumerate(out.splitlines()[lo:hi], start=lo + 1):
        print(f'{k:>6}  {l}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
