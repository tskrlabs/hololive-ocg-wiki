"""Assemble the canonical `cards.json` and validate it against the contract.

Replaces v1's `6-merge-translated.py`. This is where the Phase 0 models earn their keep:
every card is validated before anything is written, so a scraper regression or a new
enum value from the official site fails here rather than in production.

Validation is **collect-and-report**: all problems are gathered and printed together,
then the command exits non-zero. Failing on the first error would mean discovering
2,448 cards' worth of problems one run at a time.

`--allow-unknown-enums` ships the cards that validate and **drops** the ones that do
not, recording their ids in `CardCollection.dropped`. It cannot publish them: the
contract's enums are closed `Literal`s, so a card carrying an unmapped value cannot be
constructed at all. The dropped list is what `publish` and `seed` refuse on, so the
hatch unblocks `build` alone and never reaches the site (ADR 0001).
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from holo_schema import (
    ArchivedNotice,
    Card,
    CardCollection,
    Notice,
    NoticeCollection,
    PastNoticeCollection,
)
from holo_schema.enums import SOURCE_LOCALE

from . import notices as notices_module
from . import transform
from .glossary import load_all
from .paths import (
    card_urls_json,
    cards_json,
    ensure_dirs,
    filter_options_json,
    notices_json,
    past_notices_json,
)
from .spotlight import set_labels
from .translate import units
from .translate.cache import TranslationCache, field_keys
from .translate.cache_v2 import TranslationCacheV2


@dataclass
class BuildReport:
    total: int = 0
    valid: int = 0
    # Rules notices are counted separately and excluded from `total`: they are not
    # cards, so folding them in would make the card count disagree with what the site
    # and `status.json` report.
    notice_count: int = 0
    # The validated notices, kept even when a card fails: the archive must be able to
    # record a notice on the build that stops for something else (ADR 0015).
    notices: list[Notice] = field(default_factory=list)
    # Entries with no card number that nothing recognises. Left out and reported.
    set_aside: list[dict[str, Any]] = field(default_factory=list)
    errors: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    enum_violations: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    translation_coverage: dict[str, int] = field(default_factory=dict)

    @property
    def failed(self) -> int:
        return self.total - self.valid

    @property
    def dropped_ids(self) -> list[str]:
        """Cards that failed only on an enum value, sorted.

        What `--allow-unknown-enums` leaves out of the artifact. Derived from
        `enum_violations` rather than tracked separately so the two cannot disagree; a
        card with a non-enum error too is still here, but that case never reaches the
        collection because any `errors` entry blocks the build outright.
        """
        ids = {card_id for ids in self.enum_violations.values() for card_id in ids}
        return sorted(ids, key=lambda value: (len(value), value))

    def add_error(self, card_id: str, message: str, is_enum: bool = False) -> None:
        target = self.enum_violations if is_enum else self.errors
        target[message].append(card_id)


def apply_translations(
    card: dict[str, Any],
    cache: TranslationCache,
    locales: list[str],
    cache_v2: TranslationCacheV2 | None = None,
) -> dict[str, Any]:
    """Fill in each locale's translation from the cache.

    The JP translation is already present from `transform`; this adds the rest. A field
    with no cache entry is simply absent from that locale — better than shipping a
    placeholder, and `localize()` falls back to JP for anything missing.

    **v2 first, v1 as fallback** (ADR 0002 successor, #23 D9). The content-addressed
    cache answers by source string, so every card printing that string gets the same
    translation. A unit it has no entry for falls through to the per-card cache, which
    is what lets a half-migrated locale still produce a complete build.

    The two caches disagree on *shape* for tags: v1 stores the whole list under one key,
    v2 stores each tag separately. So tags are resolved element-wise from v2 and only
    fall back to v1 as a whole list — mixing the two would produce a list with some
    elements translated and some not.
    """
    jp = card.get("translations", {}).get("ja", {})
    if not jp:
        return card

    for locale in locales:
        translation: dict[str, Any] = {}

        for field_key, source_value in field_keys(jp):
            value = _resolve_field(
                cache, cache_v2, locale, card["id"], field_key, source_value
            )
            if value is None:
                continue
            _assign(translation, field_key, value)

        if translation:
            card.setdefault("translations", {})[locale] = translation

    return card


# v1 field paths -> v2 unit kinds. The path carries a card and an index; the kind does
# not, which is the whole difference between the two schemes.
def _kind_for(field_key: str) -> str | None:
    if field_key == "name":
        return "card_name"
    if field_key in ("ability_text", "extra"):
        return field_key
    if field_key.startswith("arts["):
        return "art_" + field_key.rsplit(".", 1)[-1]
    if field_key.startswith("keyword."):
        return "keyword_" + field_key.rsplit(".", 1)[-1]
    if field_key.startswith(("oshi_skill.", "sp_oshi_skill.", "oshi_stage_skill.")):
        return "skill_" + field_key.rsplit(".", 1)[-1]
    if field_key.startswith("qa_items["):
        return units.QA_KIND
    return None


def _resolve_field(
    cache: TranslationCache,
    cache_v2: TranslationCacheV2 | None,
    locale: str,
    card_id: str,
    field_key: str,
    source_value: Any,
) -> Any | None:
    """One field's translation, v2 first then v1. None when neither has it."""
    if cache_v2 is not None:
        if field_key == "tags":
            # Element-wise: v1's single `tags` key holds the whole list, v2 holds one
            # entry per tag. A partial answer here would emit a list where some tags are
            # translated and some are not, which reads as data corruption rather than as
            # a missing translation.
            resolved = [
                cache_v2.value_for(locale, units.Unit(kind="tag", value=tag))
                for tag in (source_value or [])
            ]
            if resolved and all(value is not None for value in resolved):
                return resolved
        else:
            kind = _kind_for(field_key)
            if kind is not None:
                value = cache_v2.value_for(
                    locale, units.Unit(kind=kind, value=source_value)
                )
                if value is not None:
                    return value

    entry = cache.get(locale, card_id, field_key)
    return entry.value if entry is not None else None


def _assign(target: dict[str, Any], field_key: str, value: Any) -> None:
    """Write a value into a nested dict by cache key (`arts[0].effect`)."""
    parts = field_key.split(".")
    node: Any = target

    for index, part in enumerate(parts):
        name, _, bracket = part.partition("[")
        is_last = index == len(parts) - 1

        if bracket:
            position = int(bracket.rstrip("]"))
            container = node.setdefault(name, []) if name else node
            while len(container) <= position:
                container.append({})
            if is_last:
                container[position] = value
            else:
                node = container[position]
        else:
            if is_last:
                node[name] = value
            else:
                node = node.setdefault(name, {})


def build(
    cards: list[dict[str, Any]],
    cache: TranslationCache,
    locales: list[str],
    allow_unknown_enums: bool = False,
    cache_v2: TranslationCacheV2 | None = None,
    known_card_keys: frozenset[str] = frozenset(),
) -> tuple[CardCollection | None, NoticeCollection | None, BuildReport]:
    """Merge translations, validate every entry, and assemble both collections.

    Rules notices are split off here rather than upstream. Everything before this point
    treats them as cards — they are scraped, extracted, transformed and translated
    identically — so the split happens at the one place that knows about the contract.
    See `holo_schema.notice` for why they are not `Card`s.

    An entry with a card number is always a card here, whatever its type says, so one we
    cannot validate stops the build. An entry with no number that nothing recognises is
    set aside: it cannot be a card we already publish, and holding up every real card for
    it would let one new notice format block an update.
    """
    entries = notices_module.classify(cards, known_card_keys)
    cards = entries.cards
    notice_entries = entries.notices

    report = BuildReport(
        total=len(cards),
        notice_count=len(notice_entries),
        set_aside=entries.set_aside,
    )
    validated: list[Card] = []

    for raw in cards:
        merged = apply_translations(dict(raw), cache, locales, cache_v2)
        try:
            validated.append(Card.model_validate(merged))
            report.valid += 1
        except ValidationError as exc:
            for error in exc.errors():
                location = ".".join(
                    str(part) for part in error["loc"] if not isinstance(part, int)
                )
                is_enum = error["type"] == "literal_error"
                message = f"{location}: {error['msg']}"
                report.add_error(str(raw.get("id")), message, is_enum=is_enum)

    validated_notices = report.notices
    # No per-card fallback cache for notices: it is keyed on the official id alone, and
    # the site hands old ids to new entries (#78, #83).
    no_fallback = TranslationCache()
    for raw in notice_entries:
        merged = apply_translations(dict(raw), no_fallback, locales, cache_v2)
        try:
            validated_notices.append(Notice.model_validate(transform.to_notice(merged)))
        except ValidationError as exc:
            # A malformed notice blocks the build exactly as a malformed card does. It
            # states a rule that affects deck legality, so shipping the card set without
            # it would be shipping cards whose format legality nothing explains.
            for error in exc.errors():
                location = ".".join(
                    str(part) for part in error["loc"] if not isinstance(part, int)
                )
                report.add_error(
                    str(raw.get("id")), f"notice {location}: {error['msg']}"
                )

    for locale in ["ja", *locales]:
        report.translation_coverage[locale] = sum(
            1 for card in cards if card.get("translations", {}).get(locale)
        )

    # `--allow-unknown-enums` **drops** the offending cards; it cannot publish them.
    # `CardTypeCode` and friends are closed `Literal`s, so a card carrying an unmapped
    # value has no way to become a `Card` object at all — there is nothing to put in the
    # collection. The flag's promise is therefore "ship the rest", not "ship anyway".
    #
    # This was the bug: the old `len(validated) != len(cards)` clause fired on exactly
    # the cards the flag was supposed to let past, so `build` returned None regardless
    # and the hatch had never once worked. F-008 reasoned that blocking was cheap
    # because this existed — it did not.
    if report.errors or (report.enum_violations and not allow_unknown_enums):
        return None, None, report

    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )
    collection = CardCollection(
        generated_at=generated_at, cards=validated, dropped=report.dropped_ids
    )
    notices = NoticeCollection(generated_at=generated_at, notices=validated_notices)
    return collection, notices, report


def save(collection: CardCollection) -> int:
    """Write `cards.json`, returning the byte size.

    `exclude_none=True` matters: absent fields are omitted rather than serialised as
    null, which is what the census over 2,448 cards showed the data actually does, and
    what the generated TypeScript claims (`hp?: number`, not `hp?: number | null`).
    """
    ensure_dirs()
    payload = collection.model_dump(mode="json", exclude_none=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    cards_json().write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def save_notices(collection: NoticeCollection) -> int:
    """Write `notices.json`, returning the byte size.

    Always written, even when empty: a consumer distinguishing "no notices" from "the
    artifact is missing" otherwise has to guess, and `/api/notices` would 404 on a
    perfectly valid build.
    """
    ensure_dirs()
    payload = collection.model_dump(mode="json", exclude_none=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    notices_json().write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def save_past_notices(collection: PastNoticeCollection) -> int:
    """Write `past-notices.json`, returning the byte size. Always written, as above."""
    ensure_dirs()
    payload = collection.model_dump(mode="json", exclude_none=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    past_notices_json().write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def card_urls(collection: CardCollection) -> list[dict[str, str]]:
    """Every card's `image_key` and `card_number`, sorted by key.

    This is the whole sitemap input: `image_key` is the URL's two path segments verbatim
    (D6), so `/{locale}/card/{image_key}` needs no lookup and no second source of truth.
    `card_number` rides along because it is what a human reads in a diff — `hBP05` gaining
    100 keys says nothing, `hBP05-001…` says which cards.

    **Sorted by `image_key`** so a new card set appears as an insertion rather than
    reshuffling 2,463 lines. Card order in `cards.json` is scrape order, which is not
    stable across runs.

    Nothing else is included. Names would be seven locales of churn for a file whose only
    consumer emits `<loc>`, and `lastmod` per card is not knowable — the pipeline has no
    per-card modification date, only the build's own timestamp.
    """
    return sorted(
        (
            {"image_key": card.image_key, "card_number": card.card_number}
            for card in collection.cards
        ),
        key=lambda entry: entry["image_key"],
    )


def save_card_urls(collection: CardCollection) -> int:
    """Write the committed `card-urls.json`, returning the byte size.

    Unlike its neighbours this writes into `packages/schema/`, not `BUILD_DIR` — see
    `paths.card_urls_json()`. `make check` fails if the committed copy disagrees.
    """
    path = card_urls_json()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(card_urls(collection), ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def _best_label(ja_name: str, labels: dict[str, int]) -> str:
    """Pick one display name for a character from the spellings its cards carry.

    **Fallback only.** The glossary is consulted first; this runs for keys it has no
    decision for — 81 of 296 names at the time of writing.

    A spelling that differs from the ja name wins, because that is the one that was
    actually translated; among equals, the most common, then the text itself so the
    result does not depend on dict ordering. See `filter_options` for the measurements.
    """
    return max(
        labels.items(), key=lambda item: (item[0] != ja_name, item[1], item[0])
    )[0]


def set_code_of(card_number: str) -> str:
    """The set code a card number belongs to — the part before the dash.

    `hBP03-004` → `hBP03`. Verified across all 2,463 cards: every card number matches
    `PREFIX-DIGITS` with no exceptions, so this never has to guess.

    A set code is **not** the same thing as a product set (`card_sets`), and conflating
    them is the trap this function exists to avoid. hBP03 is 283 cards; the "Elite Spark"
    product is 244, and only 229 are in both — the rest are `hY0x` cheer cards bundled
    into the product, while 54 hBP03-numbered cards appear only in PR, Wafers or the
    Selection Cup. The official card list and the other fan databases both filter on the
    *code*, which is also the thing users type.
    """
    return card_number.split("-", 1)[0]


def filter_options(
    collection: CardCollection,
    locale: str,
    cache: TranslationCacheV2 | None = None,
) -> dict[str, Any]:
    """The dropdown values for one locale: names, tags, sets and set codes.

    Each entry is `{value, label}` — `value` is what the API filters on, `label` is what
    the dropdown shows.

    **Names key on the source locale.** `value` is the ja name and `label` is this
    locale's, because the ja name is the stable per-character identity while the
    localised one is not: 122 of 296 characters (41%) have an inconsistent name in at
    least one locale, so keying on the displayed text splits a character into two
    entries that each return a subset of their cards (findings F-015).

    Where a character's cards disagree on the label, a spelling that **differs from the
    ja name wins** over the most common one. Most cards leave the character name
    untranslated — only 6 of Shirakami Fubuki's 44 cards romanise it in `en` — so
    picking the majority would show Japanese text to an English reader while a perfectly
    good "Shirakami Fubuki" sat in the data. This recovers a readable label for 103 of
    296 characters in `en` and 65 in `ko`. Ties break on the label text so the artifact
    is deterministic.

    **Tags key on the identity too, and this was a live bug.** `Card.tags` holds the
    unprefixed source tag (`"0期生"`) and feeds the `card_tags` junction; `Translation.tags`
    holds the localised display text with its prefix (`"#0期生"`). This function used to
    emit the *display* spelling as `value`, so every dropdown selection sent `#0期生` to a
    `WHERE tag = ?` matching `0期生` and **the tag filter returned zero cards for every
    tag, in every locale** (#26). Verified against the deployed site before the fix: 0
    rows for the prefixed value, 165 for the unprefixed one.

    Sets are language-independent, so identity and label coincide unless the glossary
    supplies a translation.

    **Set codes are their own dimension, and are deliberately not translated.** The code
    *is* the label — it is what the printed card says, what the official card list keys
    its `?expansion=` on, and what users type into the search box. Deriving a product
    name for it was rejected because the data does not support one: hBP07's most common
    product is "[Usable Cards] Selection Cup" rather than "Diva Fever", and every `hY0x`
    cheer code spans 11–15 products with no majority (top share 18–42%). Two of the 36
    codes — `hBD24` and `hPR` — have no entry in the official picker at all.

    **Labels come from the glossary first.** It is the curated, committed source of truth
    for proper nouns; `_best_label` is the fallback for keys it has no decision for.
    """
    glossaries = load_all()
    label_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    tag_labels: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    sets: set[str] = set()
    set_codes: set[str] = set()

    for card in collection.cards:
        source = card.translations[SOURCE_LOCALE]
        translation = card.translations.get(locale) or source
        label_counts[source.name][translation.name] += 1
        sets.update(card.card_sets)
        set_codes.add(set_code_of(card.card_number))

        # `Card.tags` and `Translation.tags` are positional pairs — verified across all
        # 2,463 cards in all 7 locales, zero length mismatches. A card that somehow
        # disagreed would contribute its identities with no display text rather than
        # silently pairing the wrong ones.
        identities = card.tags or []
        shown = translation.tags or []
        for index, identity in enumerate(identities):
            tag_labels[identity][
                shown[index] if index < len(shown) else identity
            ] += 1

    def labelled(kind: str, key: str, counts: dict[str, int] | None) -> dict[str, str]:
        curated = glossaries[kind].entries.get(key)
        if curated is not None and curated.has(locale):
            label = curated.display(locale)
        elif kind == "sets":
            label = set_labels(key, cache).get(locale, key)
        else:
            label = _best_label(key, counts) if counts else key

        # The `#` is presentation and belongs in exactly one place. All 5,481 tag
        # occurrences carry it in every locale, while the curated glossary stores the
        # bare text ("0th Gen", not "#0th Gen") — so without this, a tag's label would
        # have a prefix or not depending on whether someone had curated it. Normalising
        # here keeps the artifact uniform without putting a `#` in the glossary, where
        # it would be one more thing to get wrong on every future entry.
        if kind == "tags" and not label.startswith("#"):
            label = f"#{label}"

        return {"value": key, "label": label}

    return {
        "locale": locale,
        "generated_at": collection.generated_at,
        "names": [
            labelled("names", key, counts)
            for key, counts in sorted(label_counts.items())
        ],
        "tags": [
            labelled("tags", key, counts) for key, counts in sorted(tag_labels.items())
        ],
        "sets": [labelled("sets", key, None) for key in sorted(sets)],
        # Plain `sorted()` is already the right order: the numbers are zero-padded
        # (`hBP01`, not `hBP1`), so lexicographic and numeric agree, and it groups the
        # families — hBD, hBP, hPR, hSD, hY, hYS — as a side effect.
        #
        # No `labelled()` call: the code is the label, so there is no glossary key and
        # nothing to translate. Sent as `{value, label}` anyway, because it feeds the
        # same picker component as the other three and a second shape would be a second
        # code path in the UI for no gain.
        "set_codes": [{"value": code, "label": code} for code in sorted(set_codes)],
    }


def save_filter_options(
    collection: CardCollection,
    locales: list[str],
    cache: TranslationCacheV2 | None = None,
) -> dict[str, int]:
    """Write `filter-options/{locale}.json` for every locale. Returns byte sizes."""
    ensure_dirs()
    written: dict[str, int] = {}
    for locale in locales:
        path = filter_options_json(locale)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(
            filter_options(collection, locale, cache), ensure_ascii=False, indent=2
        ) + "\n"
        path.write_text(text, encoding="utf-8")
        written[locale] = len(text.encode("utf-8"))
    return written


def load() -> CardCollection | None:
    path = cards_json()
    if not path.exists():
        return None
    return CardCollection.model_validate_json(path.read_text(encoding="utf-8"))


def load_notices() -> list[Notice]:
    """The built notices, or none if this working directory predates them.

    Returns a bare list rather than the collection: every caller wants the notices
    themselves, and an absent artifact is not an error — it is what a build from before
    F-020 looks like.
    """
    path = notices_json()
    if not path.exists():
        return []
    return NoticeCollection.model_validate_json(
        path.read_text(encoding="utf-8")
    ).notices


def load_past_notices() -> list[ArchivedNotice]:
    """The built past notices, or none if this working directory predates them."""
    path = past_notices_json()
    if not path.exists():
        return []
    return PastNoticeCollection.model_validate_json(
        path.read_text(encoding="utf-8")
    ).notices
