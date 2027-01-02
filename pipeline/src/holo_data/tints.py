"""Two colours per card, taken from its art (ADR 0017).

The site lights the page with them. Only hue and chroma are used: lightness is fixed in the
site's stylesheet, so no card can make text hard to read.

Plain Python over a 40 x 56 thumbnail. That is ~2,200 pixels, about 8 ms a card, and images
never change, so `build` only does this for cards it has not seen (`card-tints.json` is its
own cache).
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image

#: Big enough to keep a hair colour, small enough to lose the printed text.
_SIZE = (40, 56)
#: The frame, the name bar and the rules text say nothing about the art.
_CROP = (0.07, 0.07, 0.93, 0.62)
_BINS = 36
#: Two colours closer than this read as one.
_APART = 50

Tint = tuple[int, int, int, int]

_LINEAR = [
    (v / 255 / 12.92) if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4
    for v in range(256)
]


def _oklch(r: int, g: int, b: int) -> tuple[float, float, float]:
    """sRGB bytes to OKLCH (Björn Ottosson's matrices)."""
    lr, lg, lb = _LINEAR[r], _LINEAR[g], _LINEAR[b]
    l = (0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb) ** (1 / 3)
    m = (0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb) ** (1 / 3)
    s = (0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb) ** (1 / 3)
    lightness = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return lightness, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def _gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def tint_of(image: Image.Image) -> Tint:
    """`(hue, chroma, hue, chroma)`, strongest colour first. Chroma in thousandths.

    A hue histogram weighted by chroma, so a small vivid ribbon counts for more than a large
    pale sky, and skin, which is on nearly every card, counts for little.
    """
    w, h = image.size
    box = (int(w * _CROP[0]), int(h * _CROP[1]), int(w * _CROP[2]), int(h * _CROP[3]))
    small = image.convert("RGB").crop(box).resize(_SIZE, Image.Resampling.BOX)

    weight = [0.0] * _BINS
    chroma_sum = [0.0] * _BINS
    x_sum = [0.0] * _BINS
    y_sum = [0.0] * _BINS
    pixels = small.tobytes()
    for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3]):
        lightness, chroma, hue = _oklch(r, g, b)
        if chroma < 0.02 or not 0.15 < lightness < 0.97:
            continue
        value = chroma * chroma
        if 35 < hue < 80 and lightness > 0.7 and chroma < 0.1:
            value *= 0.25  # skin
        i = int(hue / 360 * _BINS) % _BINS
        weight[i] += value
        chroma_sum[i] += value * chroma
        x_sum[i] += value * math.cos(math.radians(hue))
        y_sum[i] += value * math.sin(math.radians(hue))

    if sum(weight) <= 0:
        return (260, 4, 260, 4)  # black and white art: the site's neutral

    def around(values: list[float], i: int) -> float:
        return values[i] + 0.6 * (values[i - 1] + values[(i + 1) % _BINS])

    def colour(i: int) -> tuple[int, int]:
        hue = math.degrees(math.atan2(around(y_sum, i), around(x_sum, i))) % 360
        chroma = around(chroma_sum, i) / around(weight, i)
        return round(hue) % 360, min(400, round(chroma * 1000))

    order = sorted(range(_BINS), key=lambda i: -around(weight, i))
    first = colour(order[0])
    # A second colour that is barely there would light the page with an accident.
    enough = 0.06 * around(weight, order[0])
    second = next(
        (
            c
            for c in (colour(i) for i in order[1:] if around(weight, i) >= enough)
            if _gap(c[0], first[0]) >= _APART
        ),
        ((first[0] + 40) % 360, round(first[1] * 0.8)),
    )
    return (*first, *second)


def tint_of_file(path: Path) -> Tint:
    with Image.open(path) as image:
        return tint_of(image)
