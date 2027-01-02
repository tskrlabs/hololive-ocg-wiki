"""Depth art: the character as its own layer, for cards approved by eye (ADR 0017).

An optional step after `images`, run on the maintainer's computer. It is not part of
`make check`, and no card update waits for it: a card that is not approved shows its art.

Two pictures per card. `f` is the character above the line where the printed text begins, and
`b` is the card with the background filled in behind it. The site leans `f` by up to 1.5
degrees around that line, so nothing at or below the line can move.

The cut-out is `isnet-anime`, a free model for drawn characters (Apache-2.0, 170 MB,
downloaded once to `~/.holo-data/models`). Needs `uv sync --extra depth`.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path

import requests
from PIL import Image, ImageDraw

from holo_schema import Card

from . import paths, spotlight

MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-anime.onnx"
MODEL_MD5 = "6f184e756bb3bd901c8849220a83e38e"
MODEL_SIZE = 1024

#: Only these fill the card with art and start their text below the middle. SEC and HR often
#: print a signature or a name across the character, which would lean with it.
RARITY = "OUR"
DEFAULT_LINE = 55
MAX_LEAN = 1.5
#: How far the background is rebuilt past the cut-out, so no outline is left behind.
_GROW = 3


def candidates(cards: list[Card]) -> list[Card]:
    return sorted((c for c in cards if c.rarity_code == RARITY), key=lambda c: c.image_key)


def model_path() -> Path:
    return paths.DEPTH_DIR.parent / "models" / "isnet-anime.onnx"


def fetch_model() -> Path:
    path = model_path()
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    digest = hashlib.md5()
    with requests.get(MODEL_URL, stream=True, timeout=60) as response:
        response.raise_for_status()
        with partial.open("wb") as out:
            for chunk in response.iter_content(1 << 20):
                digest.update(chunk)
                out.write(chunk)
    if digest.hexdigest() != MODEL_MD5:
        partial.unlink()
        raise RuntimeError(f"the model from {MODEL_URL} is not the one expected")
    partial.rename(path)
    return path


class Cutter:
    """The model, loaded once."""

    def __init__(self) -> None:
        import onnxruntime  # the `depth` extra

        self._session = onnxruntime.InferenceSession(
            str(fetch_model()), providers=["CPUExecutionProvider"]
        )

    def mask(self, art: Image.Image) -> Image.Image:
        """How much of each pixel is character, as an `L` image the size of the art."""
        import numpy as np

        small = art.convert("RGB").resize((MODEL_SIZE, MODEL_SIZE), Image.Resampling.LANCZOS)
        x = np.asarray(small, dtype=np.float32)
        x = x / max(float(x.max()), 1e-6) - np.array([0.485, 0.456, 0.406], dtype=np.float32)
        name = self._session.get_inputs()[0].name
        y = self._session.run(None, {name: x.transpose(2, 0, 1)[None]})[0][0, 0]
        y = (y - y.min()) / max(float(y.max() - y.min()), 1e-6)
        mask = Image.fromarray((y * 255).astype("uint8"), "L")
        return mask.resize(art.size, Image.Resampling.LANCZOS)


def _fill(pixels, known):
    """Fill unknown pixels from the known ones around them, coarse to fine (pull-push)."""
    import numpy as np

    h, w = known.shape
    if min(h, w) <= 2 or known.all():
        total = max(float(known.sum()), 1e-6)
        mean = (pixels * known[..., None]).sum((0, 1)) / total
        return np.where(known[..., None] > 0, pixels, mean)
    ph, pw = h + h % 2, w + w % 2
    p = np.pad(pixels * known[..., None], ((0, ph - h), (0, pw - w), (0, 0)))
    k = np.pad(known, ((0, ph - h), (0, pw - w)))
    small_k = k.reshape(ph // 2, 2, pw // 2, 2).sum((1, 3))
    small_p = p.reshape(ph // 2, 2, pw // 2, 2, 3).sum((1, 3)) / np.maximum(small_k, 1e-6)[..., None]
    filled = _fill(small_p, (small_k > 0).astype(np.float32))
    up = np.asarray(
        Image.fromarray(np.clip(filled, 0, 255).astype("uint8")).resize(
            (pw, ph), Image.Resampling.BICUBIC
        ),
        dtype=np.float32,
    )[:h, :w]
    return np.where(known[..., None] > 0, pixels, up)


def layers(art: Image.Image, mask: Image.Image, line: int) -> tuple[Image.Image, Image.Image]:
    """`(background, character)` for one card."""
    import numpy as np
    from PIL import ImageFilter

    rgb = art.convert("RGB")
    width, height = rgb.size
    cut = round(height * line / 100)

    alpha = np.asarray(mask, dtype=np.float32) / 255
    # A narrow ramp: what the model is unsure about is mostly background, and half a character
    # over a rebuilt background looks like a smear.
    alpha = np.clip((alpha - 0.42) / 0.26, 0, 1)
    alpha[cut:] = 0
    front = rgb.copy()
    front.putalpha(Image.fromarray((alpha * 255).astype("uint8"), "L"))

    # Rebuilt only behind what is solid. Elsewhere the printed background stays, so the card at
    # rest looks as printed even where the cut-out is uncertain.
    hole = Image.fromarray(((alpha > 0.6) * 255).astype("uint8"), "L")
    hole = hole.filter(ImageFilter.MaxFilter(_GROW * 2 + 1))
    known = (np.asarray(hole) == 0).astype(np.float32)
    known[cut:] = 1
    filled = _fill(np.asarray(rgb, dtype=np.float32), known)
    back = Image.fromarray(np.clip(filled, 0, 255).astype("uint8"), "RGB")
    # Soften the join. Only inside the hole: the rest of the card stays as printed.
    soft = back.filter(ImageFilter.GaussianBlur(2))
    back = Image.composite(soft, back, hole.crop((0, 0, width, cut)).resize((width, cut))
                           if cut == height else _above(hole, cut))
    return back, front


def _above(mask: Image.Image, cut: int) -> Image.Image:
    out = Image.new("L", mask.size, 0)
    out.paste(mask.crop((0, 0, mask.width, cut)), (0, 0))
    return out


def leaned(back: Image.Image, front: Image.Image, line: int, degrees: float) -> Image.Image:
    """The card as the site draws it at one angle."""
    slope = math.tan(math.radians(degrees))
    pivot = front.height * line / 100
    moved = front.transform(
        front.size,
        Image.Transform.AFFINE,
        (1, -slope, slope * pivot, 0, 1, 0),
        Image.Resampling.BICUBIC,
    )
    out = back.convert("RGBA")
    out.alpha_composite(moved)
    return out.convert("RGB")


def make(card_key: str, cutter: Cutter, line: int = DEFAULT_LINE, force: bool = False) -> bool:
    """Write both layers for a card. False when they were already there."""
    targets = [spotlight.depth_layer(card_key, layer) for layer in spotlight.DEPTH_LAYERS]
    if not force and all(path.exists() for path in targets):
        return False
    with Image.open(paths.webp_path_for_key(card_key)) as image:
        art = image.convert("RGB")
    back, front = layers(art, cutter.mask(art), line)
    targets[0].parent.mkdir(parents=True, exist_ok=True)
    back.save(targets[0], "WEBP", quality=88, method=6)
    front.save(targets[1], "WEBP", quality=88, method=6)
    return True


def preview(card_key: str, line: int) -> Image.Image:
    """The card leaning left, as printed, and leaning right, side by side."""
    back, front = (
        Image.open(spotlight.depth_layer(card_key, layer)) for layer in spotlight.DEPTH_LAYERS
    )
    front = front.convert("RGBA")
    shots = [leaned(back, front, line, a) for a in (-MAX_LEAN, 0, MAX_LEAN)]
    sheet = Image.new("RGB", (sum(s.width for s in shots) + 16, shots[0].height), "#15131a")
    x = 0
    for shot in shots:
        sheet.paste(shot, (x, 0))
        x += shot.width + 8
    return sheet


def contact_sheet(keys: dict[str, int], columns: int = 8, width: int = 300) -> Image.Image:
    """Every approved card leaning left and right, with its name."""
    height = round(width / 2 * 559 / 400)
    rows = math.ceil(len(keys) / columns)
    sheet = Image.new("RGB", (columns * (width + 12), rows * (height + 34)), "#15131a")
    draw = ImageDraw.Draw(sheet)
    for index, (key, line) in enumerate(keys.items()):
        x, y = index % columns * (width + 12), index // columns * (height + 34)
        back, front = (
            Image.open(spotlight.depth_layer(key, layer)) for layer in spotlight.DEPTH_LAYERS
        )
        for side, angle in enumerate((-MAX_LEAN, MAX_LEAN)):
            shot = leaned(back, front.convert("RGBA"), line, angle)
            sheet.paste(
                shot.resize((width // 2, height), Image.Resampling.LANCZOS),
                (x + side * (width // 2 + 4), y),
            )
        draw.text((x, y + height + 6), key.split("/", 1)[1], fill="#fff", font_size=15)
    return sheet


def approve(lines: dict[str, int], today: date | None = None) -> None:
    """Add cards to the committed list. Only ever after looking at the preview."""
    path = paths.depth_approved_json()
    raw = json.loads(path.read_text(encoding="utf-8"))
    for key, line in lines.items():
        raw["cards"][key] = {"line": line, "approved": str(today or date.today())}
    raw["cards"] = dict(sorted(raw["cards"].items()))
    path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
