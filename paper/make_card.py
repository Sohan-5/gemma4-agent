"""Build the Writeup card image, which Kaggle crops twice from one upload.

    python -I paper/make_card.py

The form takes a 560x280 cover and ALSO cuts a square thumbnail out of the same file, so a
design that fills the full width loses half its words in the thumbnail: the first attempt
previewed as "lete, and Wrong". Everything that has to be readable therefore lives inside the
centred 280x280 square, and the two flanking figures are a bonus the wide crop gets. The script
asserts both: that each number appears in the paper, and that no essential text leaves the
square. A card that looks right in the editor and wrong in the feed is exactly the kind of
defect this paper is about.
"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'card.png')
PAPER = os.path.join(HERE, 'PAPER_HUMAN.md')

W, H = 560, 280
SAFE = ((W - H) / 2, 0, (W + H) / 2, H)          # the square the thumbnail keeps: x 140..420
INK = (26, 61, 107)
BODY = (34, 34, 34)
GREY = (108, 108, 108)
RULE = (203, 210, 220)
WING = (150, 155, 162)

essential = []


def font(name, size):
    for cand in (name, 'times.ttf'):
        path = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', cand)
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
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
    d.rectangle([0, 0, W, 5], fill=INK)

    cx = W / 2
    title = font('timesbd.ttf', 30)
    for i, line in enumerate(('Plausible, Complete,', 'and Wrong')):
        centred(d, cx, 30 + i * 34, line, title, INK)
    centred(d, cx, 104, 'Six measurement failures', font('timesi.ttf', 15), GREY)
    centred(d, cx, 123, 'in a 4B coding agent', font('timesi.ttf', 15), GREY)

    d.line([SAFE[0] + 14, 152, SAFE[2] - 14, 152], fill=RULE, width=1)
    centred(d, cx, 164, '30 \u2192 70%', font('timesbd.ttf', 30), BODY)
    centred(d, cx, 204, 'in-harness hit@3, and the', font('times.ttf', 13), GREY)
    centred(d, cx, 221, 'score did not move', font('times.ttf', 13), GREY)
    d.line([SAFE[0] + 14, 243, SAFE[2] - 14, 243], fill=RULE, width=1)
    centred(d, cx, 250, 'Gemma 4 E4B  \u00b7  129 tasks  \u00b7  8.8%', font('times.ttf', 12), GREY)

    # The wings sit outside the square on purpose: the wide crop gains them, the thumbnail
    # loses nothing it needed.
    for wx, big, l1, l2 in ((SAFE[0] / 2, '237', 'localiser calls,', '0 real hits'),
                            ((W + SAFE[2]) / 2, '8.8%', 'resolved,', 'unmoved')):
        centred(d, wx, 118, big, font('timesbd.ttf', 22), WING, safe=False)
        centred(d, wx, 150, l1, font('times.ttf', 12), WING, safe=False)
        centred(d, wx, 166, l2, font('times.ttf', 12), WING, safe=False)

    img.save(OUT)

    bad = [t for t, x0, x1 in essential if x0 < SAFE[0] + 6 or x1 > SAFE[2] - 6]
    if bad:
        raise SystemExit('leaves the thumbnail square: ' + '; '.join(bad))
    print('wrote %s (%dx%d)' % (OUT, W, H))
    print('  every number on it is quoted in the paper')
    print('  all %d essential lines fit inside the centred %dx%d thumbnail crop'
          % (len(essential), H, H))

    img.crop([int(v) for v in SAFE]).save(os.path.join(HERE, 'card_thumb_preview.png'))
    print('  wrote card_thumb_preview.png: what the square crop will show')


if __name__ == '__main__':
    main()
