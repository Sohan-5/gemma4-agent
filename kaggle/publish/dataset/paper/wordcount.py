"""Measure PAPER.md's length the way the limit is likely to be applied.

    python -I paper/wordcount.py paper/PAPER.md

The 3,000-word limit is on a Kaggle Writeup and it is not documented whether table cells
count, so the three figures are reported separately and the safe target is prose alone
under 3,000. A previous trim predicted -430 words and delivered -189 because replacing a
table with prose moves words rather than deleting them; this script exists so trims are
measured, not estimated. Pass --sections for a per-section breakdown of where the words are.
"""
import re
import sys


def classify(text):
    """Split the document into prose, table and other (code, headings, image alts)."""
    prose, tables, other = [], [], []
    in_code = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('```'):
            in_code = not in_code
            other.append(line)
            continue
        if in_code:
            other.append(line)
        elif s.startswith('|'):
            tables.append(line)
        elif s.startswith('#') or s.startswith('!['):
            other.append(line)
        else:
            prose.append(line)
    return prose, tables, other


def words(lines):
    text = '\n'.join(lines)
    text = re.sub(r'`[^`]*`', ' CODE ', text)           # inline code is one word
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)  # links keep their label only
    text = re.sub(r'[*_>#|-]+', ' ', text)
    return [w for w in text.split() if any(c.isalnum() for c in w)]


def split_references(text):
    """Separate the reference list, which no venue counts toward a word limit."""
    m = re.search(r'^#{1,6}\s*references\s*$', text, re.M | re.I)
    return (text[:m.start()], text[m.start():]) if m else (text, '')


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'paper/PAPER.md'
    text = open(path, encoding='utf-8').read()
    body, refs = split_references(text)
    prose, tables, other = classify(body)
    p, t, o = len(words(prose)), len(words(tables)), len(words(other))
    rp, rt, ro = (len(words(x)) for x in classify(refs))
    r = rp + rt + ro
    print(f'{path}')
    print(f'  body prose       {p:5d}   <- the number that must be under 3,000')
    print(f'  table cells      {t:5d}')
    print(f'  headings/code/alt{o:5d}')
    print(f'  reference list   {r:5d}   (excluded: a bibliography is not prose)')
    print(f'  body + tables    {p+t:5d}')
    print(f'  everything       {p+t+o+r:5d}')
    print(f'  headroom on body prose: {3000-p:+d}')

    if '--sections' in sys.argv:
        print('\nper section (prose words only):')
        cur, buf = '(front matter)', []
        rows = []
        for line in text.splitlines():
            if line.startswith('#'):
                rows.append((cur, buf)); cur, buf = line.lstrip('#').strip(), []
            else:
                buf.append(line)
        rows.append((cur, buf))
        for name, body in rows:
            pr, _, _ = classify('\n'.join(body))
            n = len(words(pr))
            if n:
                print(f'  {n:5d}  {name[:70]}')


if __name__ == '__main__':
    main()
