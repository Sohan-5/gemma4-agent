"""Render a paper draft as a Word document.

    python -I paper/md_to_docx.py paper/PAPER_HUMAN.md paper/PAPER.docx

Why a script rather than a one-off conversion: the draft has moved five times under
re-derivation, and a .docx produced by hand once is a copy that silently goes stale. This
regenerates the document from the Markdown that `verify_claims.py` checks, so the two cannot
drift apart. It also asserts that every figure the Markdown references exists and that nothing
in the source was silently dropped, because a converter that quietly skips a table is exactly
the class of defect this paper is about.

Markdown supported, which is all this draft uses: `#`/`##`/`###` headings, paragraphs,
pipe tables, `![caption](image.png)`, `---` rules, and inline `**bold**`, `*italic*`,
`` `code` `` and `[text](url)`. Standard library plus python-docx.
"""
import os
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

BODY = 'Georgia'
MONO = 'Consolas'
ACCENT = RGBColor(0x1A, 0x3D, 0x6B)
RULE_GREY = 'BFBFBF'
HEAD_FILL = 'EDF1F7'

INLINE = re.compile(r'(\*\*.+?\*\*|(?<!\*)\*[^*]+?\*(?!\*)|`[^`]+?`|\[[^\]]+?\]\([^)]+?\))', re.S)


def shade(cell, fill):
    el = cell._tc.get_or_add_tcPr().makeelement(qn('w:shd'), {})
    el.set(qn('w:val'), 'clear')
    el.set(qn('w:color'), 'auto')
    el.set(qn('w:fill'), fill)
    cell._tc.get_or_add_tcPr().append(el)


def bottom_border(par, size=6, color=RULE_GREY):
    pbdr = par._p.get_or_add_pPr().makeelement(qn('w:pBdr'), {})
    b = pbdr.makeelement(qn('w:bottom'), {})
    b.set(qn('w:val'), 'single')
    b.set(qn('w:sz'), str(size))
    b.set(qn('w:space'), '1')
    b.set(qn('w:color'), color)
    pbdr.append(b)
    par._p.get_or_add_pPr().append(pbdr)


def runs(par, text, bold=False, italic=False, size=None, color=None):
    """Emit `text` into `par`, honouring inline Markdown. Returns the number of runs added."""
    n = 0
    for piece in INLINE.split(text):
        if not piece:
            continue
        b, i, mono = bold, italic, False
        link = None
        if piece.startswith('**') and piece.endswith('**'):
            piece, b = piece[2:-2], True
        elif piece.startswith('*') and piece.endswith('*'):
            piece, i = piece[1:-1], True
        elif piece.startswith('`') and piece.endswith('`'):
            piece, mono = piece[1:-1], True
        else:
            m = re.fullmatch(r'\[([^\]]+?)\]\(([^)]+?)\)', piece, re.S)
            if m:
                piece, link = m.group(1), m.group(2)
        r = par.add_run(piece.replace('\n', ' '))
        r.bold, r.italic = b, i
        r.font.name = MONO if mono else BODY
        r.font.size = Pt((size or 10.5) - (0.5 if mono else 0))
        if link:
            r.font.color.rgb = ACCENT
            r.underline = True
        elif color is not None:
            r.font.color.rgb = color
        n += 1
    return n


def add_table(doc, rows):
    header, body = rows[0], rows[2:]
    t = doc.add_table(rows=1 + len(body), cols=len(header))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    total = Inches(6.5)
    first = max(2, int(total * 0.34)) if len(header) > 2 else int(total / len(header))
    widths = [first] + [int((total - first) / (len(header) - 1))] * (len(header) - 1) \
        if len(header) > 1 else [total]
    for j, cell_text in enumerate(header):
        c = t.cell(0, j)
        c.paragraphs[0].text = ''
        runs(c.paragraphs[0], cell_text, bold=True, size=9.5)
        c.paragraphs[0].paragraph_format.space_before = Pt(2)
        c.paragraphs[0].paragraph_format.space_after = Pt(2)
        shade(c, HEAD_FILL)
    for i, row in enumerate(body, start=1):
        for j in range(len(header)):
            c = t.cell(i, j)
            c.paragraphs[0].text = ''
            runs(c.paragraphs[0], row[j] if j < len(row) else '', size=9.5)
            c.paragraphs[0].paragraph_format.space_before = Pt(2)
            c.paragraphs[0].paragraph_format.space_after = Pt(2)
    for row in t.rows:
        for j, c in enumerate(row.cells):
            c.width = widths[j]
    return t


def build(md_path, out_path):
    src = open(md_path, encoding='utf-8').read().split('\n')
    base = os.path.dirname(os.path.abspath(md_path))
    doc = Document()

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)       # US Letter
    sec.left_margin = sec.right_margin = Inches(1.0)
    sec.top_margin = sec.bottom_margin = Inches(0.9)

    normal = doc.styles['Normal']
    normal.font.name = BODY
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.15
    for name, size, before, after in (('Heading 1', 15, 16, 6),
                                      ('Heading 2', 12.5, 14, 5),
                                      ('Heading 3', 11, 12, 4)):
        st = doc.styles[name]
        st.font.name = BODY
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = ACCENT
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True

    stats = {'headings': 0, 'paragraphs': 0, 'tables': 0, 'images': 0, 'rules': 0}
    i, pending = 0, []
    while i < len(src):
        line = src[i].rstrip()

        if line.lstrip().startswith('|'):                            # a pipe table
            block = []
            while i < len(src) and src[i].lstrip().startswith('|'):
                cells = [c.strip() for c in src[i].strip().strip('|').split('|')]
                block.append(cells)
                i += 1
            if len(block) >= 2:
                add_table(doc, block)
                stats['tables'] += 1
                doc.add_paragraph().paragraph_format.space_after = Pt(4)
            continue

        if line.startswith('!['):                                    # a figure
            m = re.fullmatch(r'!\[(.*)\]\((.+?)\)', line, re.S)
            if m:
                caption, rel = m.group(1), m.group(2)
                path = os.path.join(base, rel)
                if not os.path.isfile(path):
                    raise SystemExit(f'figure referenced but missing: {path}')
                doc.add_picture(path, width=Inches(5.6))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                runs(cap, caption, italic=True, size=9)
                cap.paragraph_format.space_after = Pt(12)
                stats['images'] += 1
            i += 1
            continue

        if line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            text = line.lstrip('#').strip()
            if level == 1:
                p = doc.add_paragraph()
                r = p.add_run(text)
                r.bold = True
                r.font.name = BODY
                r.font.size = Pt(21)
                r.font.color.rgb = ACCENT
                p.paragraph_format.space_after = Pt(4)
            else:
                doc.add_heading(level=min(level - 1, 3)).add_run('')
                h = doc.paragraphs[-1]
                runs(h, text, bold=True, size=15 if level == 2 else 11.5,
                     color=ACCENT)
            stats['headings'] += 1
            i += 1
            continue

        if line and set(line) <= set('-*_ ') and len(line.strip()) >= 3:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(10)
            bottom_border(p)
            stats['rules'] += 1
            i += 1
            continue

        if not line.strip():                                         # flush a paragraph
            if pending:
                p = doc.add_paragraph()
                runs(p, ' '.join(pending))
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                stats['paragraphs'] += 1
                pending = []
            i += 1
            continue

        pending.append(line.strip())
        i += 1

    if pending:
        p = doc.add_paragraph()
        runs(p, ' '.join(pending))
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        stats['paragraphs'] += 1

    doc.save(out_path)
    return stats


def main():
    md = sys.argv[1] if len(sys.argv) > 1 else 'paper/PAPER_HUMAN.md'
    out = sys.argv[2] if len(sys.argv) > 2 else 'paper/PAPER.docx'
    stats = build(md, out)
    print(f'wrote {out}')
    for k, v in stats.items():
        print(f'  {k:12s} {v}')

    # Nothing in the source may be silently dropped: count the same things in the Markdown.
    src = [l.rstrip() for l in open(md, encoding='utf-8').read().split('\n')]
    want_h = sum(1 for l in src if l.startswith('#'))
    want_img = sum(1 for l in src if l.startswith('!['))
    want_tbl = sum(1 for n, l in enumerate(src)
                   if l.lstrip().startswith('|')
                   and not (n and src[n - 1].lstrip().startswith('|')))
    bad = [f'headings {stats["headings"]} != {want_h}'] if stats['headings'] != want_h else []
    bad += [f'images {stats["images"]} != {want_img}'] if stats['images'] != want_img else []
    bad += [f'tables {stats["tables"]} != {want_tbl}'] if stats['tables'] != want_tbl else []
    if bad:
        raise SystemExit('source and document disagree: ' + '; '.join(bad))
    print(f'  OK: {want_h} headings, {want_tbl} tables, {want_img} figures, all carried over')


if __name__ == '__main__':
    main()
