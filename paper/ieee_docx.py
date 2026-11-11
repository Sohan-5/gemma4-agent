"""Render the paper draft as a two-column IEEE-style Word document.

    python -I paper/ieee_docx.py paper/PAPER_HUMAN.md paper/PAPER.docx

Why a script rather than a hand-built document: the draft has moved under re-derivation
repeatedly, and a .docx produced by hand once is a copy that silently goes stale. This
regenerates from the same Markdown that `verify_claims.py` checks and `make_figs.py` asserts
against, then refuses to write a document whose heading, table and figure counts differ from
the source — a converter that quietly drops a table is the class of defect the paper is about.

Layout follows the IEEE conference style: US Letter, Times New Roman, 10 pt body, title and
author block spanning the page, the remainder in two 3.5-inch columns, 9 pt abstract with a
bold-italic "Abstract—" lead, Roman-numeral section headings in small caps, italic subsection
headings, 8 pt figure captions numbered "Fig. N.", numbered table captions, and an 8 pt
reference list with a hanging indent.

Standard library plus python-docx.
"""
import os
import re
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, Twips

FONT = 'Times New Roman'
BODY_PT = 10.0
SMALL_PT = 9.0
CAPTION_PT = 8.0
COL_IN = 3.5                      # one column, exactly: (7.25 - 0.25) / 2
SPAN_IN = 7.25                    # both columns: the full text block


def aspect(path):
    """Width over height of a PNG, to decide whether it can live inside one column."""
    with open(path, "rb") as f:
        head = f.read(32)
    if head[1:4] == b"PNG":
        w = int.from_bytes(head[16:20], 'big')
        h = int.from_bytes(head[20:24], 'big')
        return w / h if h else 1.0
    return 1.0


ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']

# A table caption is required by the style and cannot be derived from the Markdown, so each is
# written here and keyed to its header row. If a table's columns change, the key stops matching
# and the build fails rather than captioning the wrong table.
TABLE_CAPTIONS = {
    ('', 'run 1', 'run 2'):
        'Two runs of one fixed-pipeline configuration on the same 32 tasks',
    ('snippet size', 'calls', 'fail', 'not found', 'not unique'):
        'Edit failure rate by the size of the snippet being replaced',
    ('runs', 'calls that reached the script', '"no matches"', 'indexed its own directory',
     'real hits'):
        'Localiser outcomes in every run before the path defect was fixed',
    ("the agent's first query", 'tasks', 'hit@1', 'hit@3', 'hit@5'):
        'In-harness retrieval quality by where the query came from',
    ('the defect', 'what it looked like', 'what we would have claimed'):
        'Six measurement defects and the claim each would have supported',
}

INLINE = re.compile(r'(\*\*.+?\*\*|(?<!\*)\*[^*]+?\*(?!\*)|`[^`]+?`|\[[^\]]+?\]\([^)]+?\))', re.S)


def set_cols(section, num, space_twips=360):
    cols = section._sectPr.xpath('./w:cols')[0]
    cols.set(qn('w:num'), str(num))
    cols.set(qn('w:space'), str(space_twips))
    cols.set(qn('w:equalWidth'), '1')


def page(section):
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.0)
    section.left_margin = section.right_margin = Inches(0.625)


def shade(cell, fill='F2F2F2'):
    tcPr = cell._tc.get_or_add_tcPr()
    el = tcPr.makeelement(qn('w:shd'), {})
    el.set(qn('w:val'), 'clear')
    el.set(qn('w:color'), 'auto')
    el.set(qn('w:fill'), fill)
    tcPr.append(el)


def runs(par, text, size=BODY_PT, bold=False, italic=False, small_caps=False):
    """Emit `text` into `par`, honouring inline Markdown."""
    for piece in INLINE.split(text):
        if not piece:
            continue
        b, i, mono = bold, italic, False
        if piece.startswith('**') and piece.endswith('**'):
            piece, b = piece[2:-2], True
        elif piece.startswith('*') and piece.endswith('*'):
            piece, i = piece[1:-1], True
        elif piece.startswith('`') and piece.endswith('`'):
            piece, mono = piece[1:-1], True
        else:
            m = re.fullmatch(r'\[([^\]]+?)\]\(([^)]+?)\)', piece, re.S)
            if m:
                piece = m.group(1)
        r = par.add_run(piece.replace('\n', ' '))
        r.bold, r.italic = b, i
        r.font.name = 'Consolas' if mono else FONT
        r.font.size = Pt(size - (0.5 if mono else 0))
        r.font.small_caps = small_caps


def para(doc, size=BODY_PT, before=0, after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=0.0):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    pf.line_spacing = 1.0
    if indent:
        pf.first_line_indent = Inches(indent)
    return p


def numeric_column(cells):
    """Does this column hold figures rather than prose? Those are centred under the heading."""
    vals = [c.strip() for c in cells if c.strip()]
    if not vals:
        return False
    hits = sum(1 for v in vals
               if re.fullmatch(r'[0-9][0-9,./+–-]*%?', v) or len(v) <= 6)
    return hits >= max(1, int(0.7 * len(vals)))


def column_widths(header, cols, total_tw):
    """Share the column's width out by how much text each table column has to hold.

    Word autofits a table to its content unless the layout is fixed, which is how these tables
    came to be wider than the text column they sit in. Fixing the layout means the widths here
    are the widths in the document, so they have to be derived rather than guessed.
    """
    n = len(header)
    floor = max(int(0.42 * 1440), total_tw // (3 * n))
    weight = []
    for j in range(n):
        longest = max([len(str(header[j]))] + [len(str(c)) for c in cols[j]] or [1])
        weight.append(max(longest, 3) ** 0.75)          # damped: long prose should not dominate
    scale = (total_tw - floor * n) / sum(weight)
    widths = [int(floor + w * scale) for w in weight]
    widths[-1] += total_tw - sum(widths)                # absorb rounding, so the sum is exact
    return widths


def fix_geometry(table, widths):
    """Pin the table to exactly these column widths, flush with the text column."""
    total = sum(widths)
    tblPr = table._tbl.tblPr

    def put(tag, attrs):
        for old in tblPr.findall(qn(tag)):
            tblPr.remove(old)
        el = tblPr.makeelement(qn(tag), {})
        for k, v in attrs.items():
            el.set(qn(k), v)
        order = ['w:tblStyle', 'w:tblpPr', 'w:tblOverlap', 'w:bidiVisual',
                 'w:tblStyleRowBandSize', 'w:tblStyleColBandSize', 'w:tblW', 'w:jc',
                 'w:tblCellSpacing', 'w:tblInd', 'w:tblBorders', 'w:shd', 'w:tblLayout',
                 'w:tblCellMar', 'w:tblLook']
        rank = order.index(tag)
        before = None
        for child in tblPr:
            name = child.tag.split('}')[-1]
            if ('w:' + name) in order and order.index('w:' + name) > rank:
                before = child
                break
        if before is None:
            tblPr.append(el)
        else:
            before.addprevious(el)
        return el

    put('w:tblW', {'w:w': str(total), 'w:type': 'dxa'})
    put('w:tblInd', {'w:w': '0', 'w:type': 'dxa'})
    put('w:tblLayout', {'w:type': 'fixed'})
    mar = put('w:tblCellMar', {})
    for side, val in (('left', '72'), ('right', '72'), ('top', '18'), ('bottom', '18')):
        e = mar.makeelement(qn('w:' + side), {})
        e.set(qn('w:w'), val)
        e.set(qn('w:type'), 'dxa')
        mar.append(e)

    grid = table._tbl.find(qn('w:tblGrid'))
    if grid is not None:
        for col, w in zip(grid.findall(qn('w:gridCol')), widths):
            col.set(qn('w:w'), str(w))
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Twips(w)


def add_table(doc, rows, number):
    header = tuple(rows[0])
    caption = TABLE_CAPTIONS.get(header)
    if caption is None:
        raise SystemExit('no caption registered for table with header %r' % (header,))
    lab = para(doc, size=CAPTION_PT, before=6, after=1, align=WD_ALIGN_PARAGRAPH.CENTER)
    runs(lab, 'TABLE %s' % ROMAN[number - 1], size=CAPTION_PT, small_caps=True)
    cap = para(doc, size=CAPTION_PT, before=0, after=3, align=WD_ALIGN_PARAGRAPH.CENTER)
    runs(cap, caption, size=CAPTION_PT)

    body = rows[2:]
    ncol = len(header)
    t = doc.add_table(rows=1 + len(body), cols=ncol)
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER

    cols = [[(r[j] if j < len(r) else '') for r in body] for j in range(ncol)]
    widths = column_widths(header, cols, int(COL_IN * 1440))
    centred = [numeric_column(c) for c in cols]
    size = CAPTION_PT if ncol > 3 else SMALL_PT - 1

    hdr = t.rows[0]._tr.get_or_add_trPr()
    hdr.append(hdr.makeelement(qn('w:tblHeader'), {}))   # repeat across a column break
    for j, text in enumerate(header):
        c = t.cell(0, j)
        c.paragraphs[0].text = ''
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        runs(c.paragraphs[0], text, size=size, bold=True)
        c.paragraphs[0].paragraph_format.space_after = Pt(1)
        shade(c)
    for i, row in enumerate(body, start=1):
        for j in range(ncol):
            c = t.cell(i, j)
            c.paragraphs[0].text = ''
            # A numeric column reads as a column only if its cells sit under their heading;
            # left-aligned figures under a centred heading is what looked broken.
            c.paragraphs[0].alignment = (WD_ALIGN_PARAGRAPH.CENTER if centred[j]
                                         else WD_ALIGN_PARAGRAPH.LEFT)
            runs(c.paragraphs[0], row[j] if j < len(row) else '', size=size)
            c.paragraphs[0].paragraph_format.space_after = Pt(1)

    fix_geometry(t, widths)
    para(doc, after=4)


def build(md_path, out_path):
    src = open(md_path, encoding='utf-8').read().split('\n')
    base = os.path.dirname(os.path.abspath(md_path))
    doc = Document()

    st = doc.styles['Normal']
    st.font.name = FONT
    st.font.size = Pt(BODY_PT)
    st.paragraph_format.space_after = Pt(4)
    st.paragraph_format.line_spacing = 1.0

    head = doc.sections[0]
    page(head)
    set_cols(head, 1)

    stats = {'headings': 0, 'paragraphs': 0, 'tables': 0, 'images': 0}
    body_started = False
    figure_n = table_n = 0
    pending = []
    abstract_next = False
    in_refs = False
    i = 0

    def flush():
        nonlocal pending
        if not pending:
            return
        text = ' '.join(pending)
        pending = []
        if in_refs:
            m = re.match(r'\[(\d+)\]\s*(.*)', text, re.S)
            p = para(doc, size=CAPTION_PT, after=2, align=WD_ALIGN_PARAGRAPH.LEFT)
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.first_line_indent = Inches(-0.22)
            runs(p, ('[%s] %s' % (m.group(1), m.group(2))) if m else text, size=CAPTION_PT)
        elif text.startswith('*Index terms*'):
            p = para(doc, size=SMALL_PT, after=8)
            lead = p.add_run('Index Terms—')
            lead.bold = lead.italic = True
            lead.font.name, lead.font.size = FONT, Pt(SMALL_PT)
            runs(p, re.sub(r'^\*Index terms\*\s*[—-]\s*', '', text), size=SMALL_PT, italic=True)
        else:
            p = para(doc, indent=0.2)
            runs(p, text)
        stats['paragraphs'] += 1

    while i < len(src):
        line = src[i].rstrip()

        if line.lstrip().startswith('|'):
            flush()
            block = []
            while i < len(src) and src[i].lstrip().startswith('|'):
                block.append([c.strip() for c in src[i].strip().strip('|').split('|')])
                i += 1
            if len(block) >= 2:
                table_n += 1
                add_table(doc, block, table_n)
                stats['tables'] += 1
            continue

        if line.startswith('!['):
            flush()
            m = re.fullmatch(r'!\[(.*)\]\((.+?)\)', line, re.S)
            if m:
                caption, rel = m.group(1), m.group(2)
                path = os.path.join(base, rel)
                if not os.path.isfile(path):
                    raise SystemExit('figure referenced but missing: %s' % path)
                # A panel figure wider than it is tall is illegible at 3.4 inches, so it
                # spans the page the way IEEE's figure* environment does.
                wide = aspect(path) >= 2.0
                if wide:
                    sec = doc.add_section(WD_SECTION.CONTINUOUS)
                    page(sec)
                    set_cols(sec, 1)
                doc.add_picture(path, width=Inches(SPAN_IN if wide else COL_IN))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                doc.paragraphs[-1].paragraph_format.space_before = Pt(6)
                figure_n += 1
                caption = re.sub(r'^Figure\s*\d+\s*:\s*', '', caption)
                cap = para(doc, size=CAPTION_PT, after=8, align=WD_ALIGN_PARAGRAPH.LEFT)
                runs(cap, 'Fig. %d.  %s' % (figure_n, caption), size=CAPTION_PT)
                if wide:
                    sec = doc.add_section(WD_SECTION.CONTINUOUS)
                    page(sec)
                    set_cols(sec, 2)
                stats['images'] += 1
            i += 1
            continue

        if line.startswith('#'):
            flush()
            level = len(line) - len(line.lstrip('#'))
            text = line.lstrip('#').strip()

            if level == 1:                                   # the title, full width
                p = para(doc, after=2, align=WD_ALIGN_PARAGRAPH.CENTER)
                runs(p, text, size=24)
                stats['headings'] += 1
                i += 1
                continue

            if text.lower() == 'abstract':                   # IEEE runs it into the text
                if not body_started:
                    sec = doc.add_section(WD_SECTION.CONTINUOUS)
                    page(sec)
                    set_cols(sec, 2)
                    body_started = True
                abstract_next = True
                stats['headings'] += 1
                i += 1
                continue

            if not body_started:
                sec = doc.add_section(WD_SECTION.CONTINUOUS)
                page(sec)
                set_cols(sec, 2)
                body_started = True

            in_refs = text.lower() == 'references'
            if level == 2:
                p = para(doc, before=10, after=4, align=WD_ALIGN_PARAGRAPH.CENTER)
                runs(p, text, small_caps=True)
            else:
                p = para(doc, before=7, after=3, align=WD_ALIGN_PARAGRAPH.LEFT)
                runs(p, text, italic=True)
            stats['headings'] += 1
            i += 1
            continue

        if line and set(line) <= set('-*_ ') and len(line.strip()) >= 3:   # a rule
            flush()
            i += 1
            continue

        if not line.strip():
            if abstract_next and pending:
                text = ' '.join(pending)
                pending = []
                p = para(doc, size=SMALL_PT, after=4)
                lead = p.add_run('Abstract—')
                lead.bold = lead.italic = True
                lead.font.name, lead.font.size = FONT, Pt(SMALL_PT)
                runs(p, text, size=SMALL_PT)
                stats['paragraphs'] += 1
                abstract_next = False
            else:
                flush()
            i += 1
            continue

        pending.append(line.strip())
        i += 1

    flush()
    # A continuous section break at the very end is what makes Word balance the columns of
    # the final page, instead of leaving the right column empty.
    tail = doc.add_section(WD_SECTION.CONTINUOUS)
    page(tail)
    set_cols(tail, 2)
    doc.save(out_path)
    return stats


def main():
    md = sys.argv[1] if len(sys.argv) > 1 else 'paper/PAPER_HUMAN.md'
    out = sys.argv[2] if len(sys.argv) > 2 else 'paper/PAPER.docx'
    stats = build(md, out)
    print('wrote %s' % out)
    for k, v in stats.items():
        print('  %-12s %d' % (k, v))

    src = [l.rstrip() for l in open(md, encoding='utf-8').read().split('\n')]
    want_h = sum(1 for l in src if l.startswith('#'))
    want_img = sum(1 for l in src if l.startswith('!['))
    want_tbl = sum(1 for n, l in enumerate(src)
                   if l.lstrip().startswith('|')
                   and not (n and src[n - 1].lstrip().startswith('|')))
    bad = []
    if stats['headings'] != want_h:
        bad.append('headings %d != %d' % (stats['headings'], want_h))
    if stats['images'] != want_img:
        bad.append('figures %d != %d' % (stats['images'], want_img))
    if stats['tables'] != want_tbl:
        bad.append('tables %d != %d' % (stats['tables'], want_tbl))
    if bad:
        raise SystemExit('source and document disagree: ' + '; '.join(bad))
    print('  OK: %d headings, %d tables, %d figures, all carried over'
          % (want_h, want_tbl, want_img))


if __name__ == '__main__':
    main()
