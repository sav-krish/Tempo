#!/usr/bin/env python3
"""Splits Mozart's lower hand (with its cuff) out of the artwork, for the sign-in cutscene only, so it can hold the bow.

    python3 webapp/brand/make_bowhand.py

Reads  webapp/brand/mozart.png (Orchestra's artwork, never modified) and writes
  mozart-bowhand.png   the hand and cuff, exactly as drawn, cut along their own outline
  mozart-play.png      the artwork with that hand lifted out and the space behind it filled from the surrounding colours
and prints the hand's offset for art.js. The hand keeps the artwork's own pixels; nothing is redrawn.
"""
import collections, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
im = np.array(Image.open(os.path.join(HERE, "mozart.png")).convert("RGBA")).astype(np.int16)
H, W = im.shape[:2]
alpha = im[..., 3] > 40
light = alpha & (im[..., :3].min(axis=2) > 150)          # the pale green fill
# 1. The hand and cuff, traced along the outside of their dark outline (artwork pixel coordinates), down to the bust's bottom edge.
OUTLINE = [(200, 1002), (236, 962), (258, 928), (298, 904), (322, 893), (333, 882), (353, 866), (384, 852), (420, 846), (462, 854),
           (489, 867), (504, 887), (508, 910), (505, 927), (501, 943), (491, 962), (476, 975), (476, 1002)]
poly = Image.new("L", (W, H), 0); ImageDraw.Draw(poly).polygon(OUTLINE, fill=255); poly = np.array(poly) > 0
wide = np.array(Image.fromarray((poly * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(15))) > 0
poly |= wide & (np.arange(W)[None, :] > 345)               # widen the trace on the violin side; the peel below takes the violin back out
# The trace is a little generous; peel off any of the violin's pale body it caught, working in from the edge of the trace.
edge = poly & ~(np.array(Image.fromarray((poly * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 0)
peel = np.zeros((H, W), bool); q = collections.deque(zip(*np.nonzero(edge & light & (np.arange(W)[None, :] > 340))))
while q:
    y, x = q.popleft()
    if peel[y, x] or not (poly[y, x] and light[y, x]): continue
    peel[y, x] = True
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)): q.append((y + dy, x + dx))
mask = poly & alpha & ~peel
ys, xs = np.nonzero(mask); print("hand", xs.min(), ys.min(), xs.max(), ys.max(), mask.sum(), "px, peeled", peel.sum())
y0, y1, x0, x1 = ys.min() - 2, H, xs.min() - 2, xs.max() + 3
grow = lambda m, k: np.array(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))) > 0
# The hand keeps its own outline, an even 12 px of dark around its pale fill; stray jacket caught in the trace is dropped,
# and so are the half-tone pixels on the cut edge (they show as a faint fringe on a dark background).
pale_in = mask & light
sprite = pale_in | (mask & ~light & grow(pale_in, 25))
mid = sprite & ~light & (im[..., :3].min(axis=2) > 70)
sprite &= ~(mid & grow(~sprite, 3))
hand = im.copy(); hand[~sprite, 3] = 0
Image.fromarray(hand[y0:y1, x0:x1].astype(np.uint8)).save(os.path.join(HERE, "mozart-bowhand.png"), optimize=True)

# 3. Fill the space behind the hand with what is there: the jacket on the left, the violin's pale body on the right,
#    the bust's dark border along the bottom.
base = im.copy(); yy, xx = np.mgrid[0:H, 0:W]
bottom = np.where(alpha.any(axis=0), H - 1 - np.argmax(alpha[::-1], axis=0), 0)          # last visible row in each column
t = np.clip((yy - 866) / 120, 0, 1); left_edge = (1 - t) ** 2 * 353 + 2 * (1 - t) * t * 326 + t ** 2 * 344   # the violin's lower-left curve
dark_px = np.array([43, 58, 18, 255])
px = im[light & ~mask & (yy > 820) & (xx > 380) & (xx < 560)]; cols, n = np.unique(px, axis=0, return_counts=True)
pale_px = cols[n.argmax()]                                   # the violin's own colour (its most common pixel), not an average
fill = np.where(((xx < left_edge) | (yy > bottom[None, :] - 15))[..., None], dark_px, pale_px)
hole = grow(mask, 5) & alpha                                   # a little wider than the hand, so no anti-aliased ring is left behind
base[hole] = fill[hole]
Image.fromarray(base.astype(np.uint8)).save(os.path.join(HERE, "mozart-play.png"), optimize=True)
print(f"hand offset x={x0} y={y0} size {x1 - x0}x{y1 - y0}")


# 4. High-resolution copies for the sign-in scene, which zooms in close.
#    The artwork is two flat colours (dark green and mint), so it can be enlarged cleanly: enlarge where each pixel sits
#    between the two colours, then sharpen that back to a crisp edge. Every flat area comes out exactly one of the two
#    colours, so the patch filled behind the lifted hand matches its surroundings exactly.
HD = 3
px = im[im[..., 3] > 250][:, :3].astype(float); lum = px.sum(1)
DARK, MINT = np.median(px[lum < lum.mean()], axis=0), np.median(px[lum >= lum.mean()], axis=0)
def hd(arr, out):
    a = arr.astype(float); v = MINT - DARK
    t = np.clip(((a[..., :3] - DARK) @ v) / (v @ v), 0, 1); t[a[..., 3] < 8] = 0          # outside the figure counts as outline colour
    up = lambda ch: np.array(Image.fromarray(ch.astype(np.float32), "F").resize((arr.shape[1] * HD, arr.shape[0] * HD), Image.BICUBIC))
    sharp = lambda x: 1 / (1 + np.exp(-(x - .5) * 14))
    k = np.exp(-np.arange(-6, 7) ** 2 / (2 * (0.9 * HD) ** 2)); k /= k.sum()       # a slight blur first, so stair-steps from the pixel grid come out as smooth curves
    blur = lambda x: np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 0, np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, x))
    T, A = sharp(np.clip(blur(up(t)), 0, 1)), sharp(np.clip(blur(up(a[..., 3] / 255)), 0, 1))
    rgb = DARK + T[..., None] * (MINT - DARK)
    Image.fromarray(np.dstack([rgb, A * 255]).round().clip(0, 255).astype(np.uint8)).save(os.path.join(HERE, out), optimize=True)
hd(im, "mozart-hd.png"); hd(base, "mozart-play.png"); hd(hand[y0:y1, x0:x1], "mozart-bowhand.png")
face = Image.open(os.path.join(HERE, "mozart-hd.png")).crop((21 * HD, 0, 621 * HD, 600 * HD))          # the head, square
face.resize((384, 384), Image.LANCZOS).save(os.path.join(HERE, "mozart-face.png"), optimize=True)
print("high-resolution copies written at", HD, "x")
