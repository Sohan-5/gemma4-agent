"""Replace a range of lines in a file, addressed by line number.

Usage:
    python3 edit_lines.py <path> <start_line> <end_line> <new_text> [--root DIR]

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


def candidate_roots():
    """Every plausible repository root, best guess first.

    The agent's prompt and the harness tools all speak of `/workspace`, but that path only
    exists inside the harness's own resolution: a skill script is an ordinary subprocess and
    sees the real filesystem, where the task's checkout lives at
    /tmp/swegemma_sandbox_<id>/workspace. Hard-coding /workspace is why every edit-lines
    call in v18 failed with `no such file` and why locate indexed its own scripts directory
    (FINDINGS 25).

    Each sandbox builds its own venv, so when the script is run with that venv's
    interpreter, sys.executable names the task's sandbox exactly - no guessing between the
    sandboxes of tasks running in parallel. The later entries are fallbacks in case it is
    not, and the caller prints which one it used, so the traces say which layer fired.
    """
    import glob
    out = []

    exe = os.path.realpath(sys.executable)          # .../<sandbox>/venv/bin/python3
    parts = exe.split(os.sep)
    if 'venv' in parts:
        box = os.sep.join(parts[:parts.index('venv')])
        out.append(('sys.executable', os.path.join(box, 'workspace')))

    here = os.path.realpath(os.getcwd())            # walk up looking for a workspace/
    while True:
        out.append(('cwd-walk', os.path.join(here, 'workspace')))
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent

    out.append(('literal', '/workspace'))
    for w in sorted(glob.glob('/tmp/*sandbox*/workspace')):
        out.append(('tmp-glob', w))

    seen, uniq = set(), []
    for how, p in out:
        if p not in seen and os.path.isdir(p):
            seen.add(p)
            uniq.append((how, p))
    return uniq


def resolve(rel, explicit=None):
    """Return (abs_path, note). `rel` decides between roots: it must exist under one."""
    if os.path.isabs(rel):
        return rel, 'absolute path as given'
    if explicit:
        return os.path.join(explicit, rel), 'root given on the command line'

    roots = candidate_roots()
    hits = [(how, r) for how, r in roots if os.path.exists(os.path.join(r, rel))]
    if len(hits) == 1 or (hits and hits[0][0] in ('sys.executable', 'cwd-walk')):
        how, r = hits[0]
        return os.path.join(r, rel), f'root {r} (found via {how})'
    if not hits:
        tried = ', '.join(r for _, r in roots) or 'none'
        return None, f'{rel} is not under any root I can see. Roots that exist: {tried}'
    tried = ', '.join(r for _, r in hits)
    return None, f'{rel} exists under more than one root ({tried}); pass --root to choose'


def loose_int(s):
    """Accept 123, "123" and '123'.

    The model sometimes passes the line number already quoted, and argparse then rejects the
    whole call with `invalid int value: '"123"'`, a message that tells it nothing about what
    to do differently. Stripping the quotes costs nothing and keeps the edit alive.
    """
    return int(s.strip().strip('"').strip("'"))


def unescape(text):
    r"""Turn literal backslash escapes into the characters they stand for.

    Measured in v19: the model passes `new_text` with its escape sequences written out as
    text, so what arrives is one physical line holding the two characters backslash and n
    where a newline belongs, and backslash-quote where a quote belongs. Every multi-line
    replacement therefore ended as a single line ending in a backslash, and the parse check
    refused it with `unexpected character after line continuation character`: 14 of the 15
    refusals in that run (FINDINGS 26).

    This is not applied blindly. main() keeps whichever reading of the argument leaves the
    file parsing, so a replacement that really does contain a backslash-n inside a string
    literal is left alone.
    """
    simple = {'n': '\n', 't': '\t', 'r': '\r', '"': '"', "'": "'", '\\': '\\'}
    out, i = [], 0
    while i < len(text):
        if text[i] == '\\' and i + 1 < len(text) and text[i + 1] in simple:
            out.append(simple[text[i + 1]])
            i += 2
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('start_line', type=loose_int)
    ap.add_argument('end_line', type=loose_int)
    ap.add_argument('new_text')
    ap.add_argument('--root', default=None)
    a = ap.parse_args(argv)

    path, note = resolve(a.path, a.root)
    if path is None or not os.path.isfile(path):
        print(f'ERROR: cannot find {a.path}: {note}')
        return 2
    print(f'# editing {path} ({note})')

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

    def assemble(text):
        return ''.join(lines[:i]) + (text if text.endswith('\n') else text + '\n') + ''.join(lines[j:])

    # Two readings of the same argument: as given, and with literal backslash escapes turned
    # into the characters they stand for. Keep whichever one leaves the file parsing, so
    # neither the model's escaping habit nor a genuine backslash in the replacement can
    # break the edit. With no .py to parse, the text is used exactly as given.
    out = assemble(a.new_text)
    decoded = unescape(a.new_text)
    if path.endswith('.py') and decoded != a.new_text:
        try:
            ast.parse(out)
        except SyntaxError:
            try:
                ast.parse(assemble(decoded))
            except SyntaxError:
                pass
            else:
                print('# read the escape sequences in new_text as real newlines')
                out = assemble(decoded)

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

    # Count the lines that actually went in, which is the whole file minus what it kept.
    removed, added = j - i, len(out.splitlines()) - (len(lines) - (j - i))
    print(f'OK: {a.path} lines {a.start_line}-{a.end_line}: '
          f'{removed} line(s) removed, {added} added.')
    lo, hi = max(0, i - 2), min(len(out.splitlines()), i + added + 2)
    print('Result, with context:')
    for k, l in enumerate(out.splitlines()[lo:hi], start=lo + 1):
        print(f'{k:>6}  {l}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
