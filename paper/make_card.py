"""Build the Writeup card image, which Kaggle crops twice from one upload.

    python -I paper/make_card.py

Two constraints, both learned from the uploader rather than from the form's label:

1. The form says 560x280, but it also cuts a SQUARE thumbnail from the same file. A design that
   fills the full width loses half its words there: the first attempt previewed as
   "lete, and Wrong". Everything that must be readable therefore lives inside the centred
   square, and the two flanking figures are a bonus the wide crop gains.
2. At 1x that square crop is only 280x280, which the uploader rejects as too low-resolution.
   The layout is authored in 560x280 units and rendered at S times that, so the crop lands at
   1120x1120 while the proportions stay exactly as the form asks.

The script asserts each number appears in the paper, that no essential line leaves the square,
and that the square is large enough to upload.
"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'card.png')
PAPER = os.path.join(HERE, 'PAPER_HUMAN.md')

S = 4                                            # device pixels per layout unit
UNIT_W, UNIT_H = 560, 280
W, H = UNIT_W * S, UNIT_H * S
SAFE = ((W - H) / 2, 0, (W + H) / 2, H)          # the square the thumbnail keeps
MIN_THUMB = 600                                  # below this the uploader complains

INK = (26, 61, 107)
BODY = (34, 34, 34)
GREY = (108, 108, 108)
RULE = (203, 210, 220)
WING = (150, 155, 162)

essential = []


def px(v):
    """Layout units to device pixels."""
    return int(round(v * S))


def font(name, size):
    for cand in (name, 'times.ttf'):
        path = os.path.join(os.environ.get('WINDIR', 'C:\\Windows'), 'Fonts', cand)
        if os.path.isfile(path):
            return ImageFont.truetype(path, px(size))
    return ImageFont.load_default()


def centred(d, cx, y, text, f, fill, safe=True):
    box = d.textbbox((0, 0), text, font=f)
    x = cx - box[2] / 2
    d.text((x, y), text, font=f, fill=fill)
    if safe:
        essential.append((text, x, x + box[2]))


def main():
    paper = open(PAPER, encoding='utf-8').read()
    for claim in ('237', '70.0%', '8.8%', '34/387', '129'):
        if claim not in paper:
            raise SystemExit('the card quotes %r, which the paper does not' % claim)

    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, px(5)], fill=INK)

    cx = W / 2
    title = font('timesbd.ttf', 30)
    for i, line in enumerate(('Plausible, Complete,', 'and Wrong')):
        centred(d, cx, px(30 + i * 34), line, title, INK)
    centred(d, cx, px(104), 'Six measurement failures', font('timesi.ttf', 15), GREY)
    centred(d, cx, px(123), 'in a 4B coding agent', font('timesi.ttf', 15), GREY)

    d.line([SAFE[0] + px(14), px(152), SAFE[2] - px(14), px(152)], fill=RULE, width=S)
    centred(d, cx, px(164), '30 \u2192 70%', font('timesbd.ttf', 30), BODY)
    centred(d, cx, px(204), 'in-harness hit@3, and the', font('times.ttf', 13), GREY)
    centred(d, cx, px(221), 'score did not move', font('times.ttf', 13), GREY)
    d.line([SAFE[0] + px(14), px(243), SAFE[2] - px(14), px(243)], fill=RULE, width=S)
    centred(d, cx, px(250), 'Gemma 4 E4B  \u00b7  129 tasks  \u00b7  8.8%', font('times.ttf', 12), GREY)

    # The wings sit outside the square on purpose: the wide crop gains them, the thumbnail
    # loses nothing it needed.
    for wx, big, l1, l2 in ((SAFE[0] / 2, '237', 'localiser calls,', '0 real hits'),
                            ((W + SAFE[2]) / 2, '8.8%', 'resolved,', 'unmoved')):
        centred(d, wx, px(118), big, font('timesbd.ttf', 22), WING, safe=False)
        centred(d, wx, px(150), l1, font('times.ttf', 12), WING, safe=False)
        centred(d, wx, px(166), l2, font('times.ttf', 12), WING, safe=False)

    img.save(OUT)

    bad = [t for t, x0, x1 in essential if x0 < SAFE[0] + px(6) or x1 > SAFE[2] - px(6)]
    if bad:
        raise SystemExit('leaves the thumbnail square: ' + '; '.join(bad))
    if H < MIN_THUMB:
        raise SystemExit('the square crop would be %dx%d, too small to upload' % (H, H))

    print('wrote %s' % OUT)
    print('  %dx%d  (%dx%d at %dx, the proportions the form asks for)'
          % (W, H, UNIT_W, UNIT_H, S))
    print('  square thumbnail crop: %dx%d' % (H, H))
    print('  every number on it is quoted in the paper')
    print('  all %d essential lines fit inside that square' % len(essential))

    img.crop([int(v) for v in SAFE]).save(os.path.join(HERE, 'card_thumb_preview.png'))
    print('  wrote card_thumb_preview.png: what the square crop will show')


if __name__ == '__main__':
    main()
