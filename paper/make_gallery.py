"""Letterbox the figures for the Writeup media gallery.

    python -I paper/make_gallery.py

The gallery's preview crop is a fixed ~16:9 frame, and Figure 1 is 2.63:1, so the crop cuts the
left-hand bar labels and the right-hand counts: the thumbnail reads "n A (v15)" and "71 (55.05".
Padding each figure onto a 16:9 canvas means a crop that fills the frame contains the whole
plot, with white bands instead of lost text. The figures themselves are untouched; this only
changes the canvas they sit on.
"""
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = 16 / 9

FIGURES = ['fig1_funnel.png', 'fig2_query_source.png']


def letterbox(src, dst):
    im = Image.open(src).convert('RGB')
    w, h = im.size
    if w / h >= TARGET:                      # too wide: add bands above and below
        cw, ch = w, int(round(w / TARGET))
    else:                                    # too tall: add bands left and right
        cw, ch = int(round(h * TARGET)), h
    canvas = Image.new('RGB', (cw, ch), 'white')
    canvas.paste(im, ((cw - w) // 2, (ch - h) // 2))
    canvas.save(dst)
    return (w, h), (cw, ch)


def main():
    for name in FIGURES:
        src = os.path.join(HERE, name)
        if not os.path.isfile(src):
            raise SystemExit('missing figure: %s' % src)
        dst = os.path.join(HERE, name.replace('.png', '_gallery.png'))
        (w, h), (cw, ch) = letterbox(src, dst)
        assert cw >= w and ch >= h, 'letterboxing must never crop'
        print('%-26s %dx%d (%.2f:1)  ->  %dx%d (%.2f:1)  %s'
              % (name, w, h, w / h, cw, ch, cw / ch, os.path.basename(dst)))
    print('nothing cropped: the whole plot survives a crop that fills the 16:9 frame')


if __name__ == '__main__':
    main()
