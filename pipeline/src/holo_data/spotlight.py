"""The files behind the site's look: newest set, copy limits, colours, soft copies (ADR 0017).

**Everything here is made by `build`, and nothing here can fail a build.** A card update is
about cards. A card whose image is missing gets no colour, a set with no translated name keeps
its Japanese one, and the site draws both without complaint.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from holo_schema import Card, CardCollection, CardTints, FeaturedSet, Spotlight
from holo_schema.enums import LOCALE_VALUES, SOURCE_LOCALE

from . import paths, tints
from .glossary import load_all
from .mappings import USABLE_CARDS_PREFIX
from .translate import units
from .translate.cache_v2 import TranslationCacheV2

#: The sentence a card with no copy limit prints. Read in Japanese: it is one fixed sentence
#: there, and seven free translations everywhere else.
NO_LIMIT = "このホロメンはデッキに何枚でも入れられる"

#: Smaller products (start decks, promos) come out between boosters and would push the newest
#: booster off the page with eight cards to show.
FEATURED_MIN_CARDS = 50
ROW_LIMIT = 28

_ROW_ORDER = ("SEC", "OUR", "UR", "HR", "OSR", "RR", "SR", "R")

SOFT_WIDTH = 320
#: Just out of focus: 1.7 px on a card 400 px wide. More hid what the card was.
SOFT_BLUR = 1.7 / 400


def set_folder(image_key: str) -> str:
    return image_key.split("/", 1)[0]


def copy_limits(cards: Iterable[Card], listed: Mapping[str, int] | None = None) -> dict[str, int]:
    """Card number to its limit, only where it is not 4. 0 is no limit."""
    limits = {
        card.card_number: 0
        for card in cards
        if NO_LIMIT in (card.translations[SOURCE_LOCALE].extra or "")
    }
    limits.update(load_listed_limits() if listed is None else listed)
    return dict(sorted(limits.items()))


def load_listed_limits() -> dict[str, int]:
    path = paths.copy_limits_json()
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {number: entry["limit"] for number, entry in raw["limits"].items()}


def newest_set(
    cards: Iterable[Card], minimum: int = FEATURED_MIN_CARDS
) -> tuple[str, list[Card]] | None:
    """The set folder with the newest cards, among sets large enough to fill the row.

    By the median official id. The site numbers cards as it publishes them, but it has handed
    old ids to new cards before (#83), and one reused id must not decide what is newest.
    """
    folders: dict[str, list[Card]] = defaultdict(list)
    for card in cards:
        folders[set_folder(card.image_key)].append(card)
    large = {f: group for f, group in folders.items() if len(group) >= minimum}
    # `hPR` is every promo ever printed. It is never new and always growing.
    large.pop("hPR", None)
    if not large:
        return None
    folder = max(large, key=lambda f: (statistics.median(int(c.id) for c in large[f]), f))
    return folder, large[folder]


def row_of(group: Iterable[Card]) -> list[str]:
    """The set's rarest cards, in the order the row shows them.

    High rarities are often published a week after the set. Until then the row simply starts
    further down the list, and the next update fills it.
    """
    ranked = [c for c in group if c.rarity_code in _ROW_ORDER]
    ranked.sort(key=lambda c: (_ROW_ORDER.index(c.rarity_code), c.card_number, c.image_key))
    return [c.image_key for c in (ranked or list(group))[:ROW_LIMIT]]


def product_name(group: Iterable[Card]) -> str | None:
    """The product most of the set's cards came in, leaving out event legality."""
    names = Counter(
        name
        for card in group
        for name in card.card_sets
        if not name.startswith(USABLE_CARDS_PREFIX)
    )
    return names.most_common(1)[0][0] if names else None


def set_labels(name: str, cache: TranslationCacheV2 | None = None) -> dict[str, str]:
    """A product's name per locale: the glossary, then the translation cache, then nothing."""
    labels = {SOURCE_LOCALE: name}
    curated = load_all()["sets"].entries.get(name)
    for locale in LOCALE_VALUES:
        if locale == SOURCE_LOCALE:
            continue
        if curated is not None and curated.has(locale):
            labels[locale] = curated.display(locale)
        elif cache is not None:
            value = cache.value_for(locale, units.Unit(kind="set_name", value=name))
            if value:
                labels[locale] = value
    return labels


def featured(
    cards: list[Card],
    cache: TranslationCacheV2 | None = None,
    minimum: int = FEATURED_MIN_CARDS,
) -> FeaturedSet | None:
    found = newest_set(cards, minimum)
    if found is None:
        return None
    code, group = found
    return FeaturedSet(
        code=code,
        name=set_labels(product_name(group) or code, cache),
        card_count=sum(1 for c in cards if c.card_number.split("-", 1)[0] == code) or len(group),
        row=row_of(group),
    )


# --- depth art ---------------------------------------------------------------

DEPTH_LAYERS = ("b", "f")


def approved_depth() -> dict[str, int]:
    """Approved cards and where their printed text begins. Committed, and made by eye."""
    path = paths.depth_approved_json()
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {key: entry["line"] for key, entry in sorted(raw["cards"].items())}


def depth_layer(image_key: str, layer: str) -> Path:
    return paths.DEPTH_DIR / f"{image_key}_{layer}.webp"


# --- soft copies -------------------------------------------------------------


def soft_path(image_key: str) -> Path:
    return paths.SOFT_DIR / f"{image_key}.webp"


def make_soft(source: Path, target: Path) -> None:
    """A blurred copy for the cards beside the middle one, its soft edge included.

    Ready-made because blurring live cost about 6% of the frames on a slow phone. The picture
    is 8% wider than the card so the blur has somewhere to end; the site places it to match.
    """
    with Image.open(source) as image:
        art = image.convert("RGBA")
    width, height = SOFT_WIDTH, round(SOFT_WIDTH * 559 / 400)
    inner = (round(width / 1.08), round(height / 1.0572))
    art = art.resize(inner, Image.Resampling.LANCZOS)
    mask = Image.new("L", (inner[0] * 4, inner[1] * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, mask.width - 1, mask.height - 1), radius=mask.width * 0.046, fill=255
    )
    art.putalpha(mask.resize(inner, Image.Resampling.LANCZOS))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.paste(art, ((width - inner[0]) // 2, (height - inner[1]) // 2))
    blur = ImageFilter.GaussianBlur(inner[0] * SOFT_BLUR)
    # Premultiplied, or the transparent surround darkens the edge.
    r, g, b, a = canvas.split()
    channels = [_times(c, a).filter(blur) for c in (r, g, b)]
    alpha = a.filter(blur)
    blurred = Image.merge("RGBA", (*[_over(c, alpha) for c in channels], alpha))
    target.parent.mkdir(parents=True, exist_ok=True)
    blurred.save(target, "WEBP", quality=72, method=6)


def _times(channel: Image.Image, alpha: Image.Image) -> Image.Image:
    return ImageChops.multiply(channel, alpha)


def _over(channel: Image.Image, alpha: Image.Image) -> Image.Image:
    data = bytes(
        min(255, round(c * 255 / a)) if a else 0
        for c, a in zip(channel.tobytes(), alpha.tobytes())
    )
    return Image.frombytes("L", channel.size, data)


# --- writing -----------------------------------------------------------------


@dataclass
class LookReport:
    featured: FeaturedSet | None = None
    limits: int = 0
    tints: int = 0
    new_tints: int = 0
    no_image: list[str] = field(default_factory=list)
    untranslated: list[str] = field(default_factory=list)
    soft: int = 0
    depth: int = 0


def _known_tints() -> dict[str, tints.Tint]:
    path = paths.card_tints_json()
    if not path.exists():
        return {}
    try:
        return CardTints.model_validate_json(path.read_text(encoding="utf-8")).tints
    except ValueError:
        return {}  # An older shape: count them again.


def save(
    collection: CardCollection,
    cache: TranslationCacheV2 | None = None,
    on_progress=None,
) -> LookReport:
    """Write `spotlight.json`, `card-tints.json` and the newest set's soft copies."""
    paths.ensure_dirs()
    report = LookReport()
    known = _known_tints()
    found: dict[str, tints.Tint] = {}
    for index, card in enumerate(collection.cards):
        key = card.image_key
        if key in known:
            found[key] = known[key]
        else:
            source = paths.webp_path_for_key(key)
            if source.exists():
                found[key] = tints.tint_of_file(source)
                report.new_tints += 1
            else:
                report.no_image.append(key)
        if on_progress:
            on_progress(index + 1, len(collection.cards), key)
    report.tints = len(found)

    stamp = collection.generated_at
    _write(
        paths.card_tints_json(),
        CardTints(generated_at=stamp, tints=dict(sorted(found.items()))),
        indent=None,
    )

    report.featured = featured(collection.cards, cache)
    if report.featured:
        report.untranslated = [
            locale for locale in LOCALE_VALUES if locale not in report.featured.name
        ]
        for key in report.featured.row:
            source, target = paths.webp_path_for_key(key), soft_path(key)
            if source.exists() and not target.exists():
                make_soft(source, target)
                report.soft += 1

    limits = copy_limits(collection.cards)
    report.limits = len(limits)
    keys = {card.image_key for card in collection.cards}
    depth = {key: line for key, line in approved_depth().items() if key in keys}
    report.depth = len(depth)
    _write(
        paths.spotlight_json(),
        Spotlight(
            generated_at=stamp, featured=report.featured, copy_limits=limits, depth=depth
        ),
        indent=2,
    )
    return report


def _write(path: Path, model, indent: int | None) -> None:
    payload = model.model_dump(mode="json", exclude_none=True)
    separators = None if indent else (",", ":")
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=indent, separators=separators) + "\n",
        encoding="utf-8",
    )


def load() -> Spotlight | None:
    path = paths.spotlight_json()
    if not path.exists():
        return None
    return Spotlight.model_validate_json(path.read_text(encoding="utf-8"))


def published_images(look: Spotlight | None) -> dict[str, Path]:
    """Object key to local file, for the pictures `publish` adds beside the card images.

    Under their own prefixes, so no card's `image_key` can name one.
    """
    if look is None:
        return {}
    out: dict[str, Path] = {}
    for key in look.featured.row if look.featured else ():
        if (path := soft_path(key)).exists():
            out[f"soft/{key}.webp"] = path
    for key in look.depth:
        for layer in DEPTH_LAYERS:
            if (path := depth_layer(key, layer)).exists():
                out[f"depth/{key}_{layer}.webp"] = path
    return out


def incomplete_depth(look: Spotlight | None, remote: Iterable[str]) -> list[str]:
    """Approved cards with a layer neither on this computer nor already published."""
    if look is None:
        return []
    have = set(remote) | set(published_images(look))
    return [
        key
        for key in look.depth
        if any(f"depth/{key}_{layer}.webp" not in have for layer in DEPTH_LAYERS)
    ]
