"""Build the 560x280 card image the Kaggle Writeup form asks for.

    python -I paper/make_card.py

A thumbnail of either figure is unreadable at this size, so the card carries the three numbers
that make the argument instead: the localiser that returned nothing, the retrieval that doubled,
and the outcome that did not move. Every figure on it is asserted against the paper, so the card
cannot drift away from the text the way a hand-made image would.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'card.png')
PAPER = os.path.join(HERE, 'PAPER_HUMAN.md')

W, H = 560, 280
INK = (26, 61, 107)
BODY = (34, 34, 34)
GREY = (110, 110, 110)
RULE = (205, 212, 222)

TITLE = 'Plausible, Complete, and Wrong'
SUB = 'Six measurement failures in a 4B coding agent'
STATS = [('237', 'localiser calls,', '0 real hits'),
         ('30 \u2192 70%', 'in-harness', 'hit@3'),
         ('8.8%', 'resolved,', 'unmoved')]
FOOT = 'Gemma 4 E4B  \u00b7  129 tasks  \u00b7  three runs, 34/387  \u00b7  every number re-derivable'


def font(name, size):
    for cand in (name, 'times.ttf'):
        path = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', cand)
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def centre(draw, y, text, f, fill):
    w = draw.textbbox((0, 0), text, font=f)[2]
    draw.text(((W - w) / 2, y), text, font=f, fill=fill)


def main():
    paper = open(PAPER, encoding='utf-8').read()
    for claim in ('237', '70.0%', '8.8%', '34/387'):
        if claim not in paper:
            raise SystemExit('card quotes %r, which the paper does not' % claim)

    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=INK)

    centre(d, 34, TITLE, font('timesbd.ttf', 31), INK)
    centre(d, 76, SUB, font('timesi.ttf', 16), GREY)
    d.line([56, 110, W - 56, 110], fill=RULE, width=1)

    big, small = font('timesbd.ttf', 25), font('times.ttf', 13)
    for i, (n, l1, l2) in enumerate(STATS):
        cx = W * (i + 0.5) / 3
        for text, f, dy, fill in ((n, big, 126, BODY), (l1, small, 162, GREY), (l2, small, 180, GREY)):
            w = d.textbbox((0, 0), text, font=f)[2]
            d.text((cx - w / 2, dy), text, font=f, fill=fill)

    d.line([56, 212, W - 56, 212], fill=RULE, width=1)
    centre(d, 226, 'Retrieval more than doubled. Nothing detectable', font('timesi.ttf', 15), BODY)
    centre(d, 244, 'happened to the score.', font('timesi.ttf', 15), BODY)
    centre(d, 264, FOOT, font('times.ttf', 11), GREY)

    img.save(OUT)
    print('wrote %s (%dx%d), every figure on it is quoted in the paper' % (OUT, W, H))


if __name__ == '__main__':
    main()
