"""Rules notices: which entries are notices, and the archive that outlives them (ADR 0015).

The official card list carries two kinds of thing that are not cards: rules notices, and
whatever the site invents next. This module decides which is which, and keeps the
committed record of every notice after the site removes it.

**The archive is updated by `build`, not by a command of its own.** A separate step is a
step someone forgets, and a forgotten one is a notice lost for good. `build` runs in every
card update, and it is where the translations are resolved.

**It may add at any time, but end a notice only on proof.** Adding needs one sighting.
Ending needs a complete read of the official list (`scrape/report.py`), a build that
validated, and nothing set aside, since an unrecognised entry may be the notice itself in
a new format.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable

from holo_schema import ArchivedNotice, Notice, NoticeTranslation
from holo_schema.enums import LOCALE_VALUES, SOURCE_LOCALE

from . import transform
from .glossary import Glossary
from .paths import card_urls_json, notice_archive_json, raw_html_file, set_aside_json
from .scrape.report import SITE_TZ, ScrapeReport
from .translate.cache_v2 import TranslationCacheV2
from .translate.units import Unit

ARCHIVE_COMMENT = (
    "Every rules notice the official card list has carried. Written by `holo-data build`; "
    "commit it with the card update. Entries are never deleted. Correct a translation in "
    "pipeline/corrections/, not here. See docs/adr/0015-event-rules-archive.md."
)


class NoticeArchiveError(ValueError):
    """The committed archive is unreadable or contradicts itself."""


# --- Which entries are what ---------------------------------------------------


@dataclass
class Entries:
    """One scrape, sorted into the three things it can contain."""

    cards: list[dict[str, Any]] = field(default_factory=list)
    notices: list[dict[str, Any]] = field(default_factory=list)
    set_aside: list[dict[str, Any]] = field(default_factory=list)


def classify(
    entries: Iterable[dict[str, Any]], known_card_keys: frozenset[str] = frozenset()
) -> Entries:
    """Sort scraped entries into cards, notices and entries to review.

    **Anything that might be a card is treated as one**, so that it is validated and can
    stop the build. Only an entry that prints no card number can be anything else, and two
    of those are still cards as far as we know:

    - a page that did not load (no name) is a failed read, not a new format;
    - an image key already published as a card is that card with its number unparsed. If a
      markup change broke number parsing, every known card would land here, and setting
      them aside would build an almost empty card set without an error.
    """
    sorted_entries = Entries()
    for entry in entries:
        source = (entry.get("translations") or {}).get(SOURCE_LOCALE) or {}
        if (
            entry.get("card_number")
            or not source.get("name")
            or entry.get("image_key") in known_card_keys
        ):
            sorted_entries.cards.append(entry)
        elif transform.is_notice(entry) and entry.get("image_key"):
            sorted_entries.notices.append(entry)
        else:
            sorted_entries.set_aside.append(entry)
    return sorted_entries


def known_card_keys() -> frozenset[str]:
    """Image keys of every card in the committed URL list, i.e. the last build."""
    path = card_urls_json()
    if not path.exists():
        return frozenset()
    return frozenset(
        entry["image_key"] for entry in json.loads(path.read_text(encoding="utf-8"))
    )


def without_set_aside(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries worth paying to translate: a set-aside one is not going to ship."""
    sorted_entries = classify(entries, known_card_keys())
    return [*sorted_entries.cards, *sorted_entries.notices]


def save_set_aside(entries: list[dict[str, Any]]) -> None:
    path = set_aside_json()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def load_set_aside() -> list[dict[str, Any]]:
    path = set_aside_json()
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


# --- The archive file ---------------------------------------------------------


def load_archive() -> list[ArchivedNotice]:
    path = notice_archive_json()
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    archive = [ArchivedNotice.model_validate(item) for item in raw["notices"]]
    check_archive(archive)
    return archive


def check_archive(archive: list[ArchivedNotice]) -> None:
    keys = [notice.key for notice in archive]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise NoticeArchiveError(f"duplicate archive key: {', '.join(duplicates)}")


def render_archive(archive: list[ArchivedNotice]) -> str:
    payload = {
        "$comment": ARCHIVE_COMMENT,
        "notices": [
            notice.model_dump(mode="json", exclude_none=True)
            for notice in sorted(archive, key=lambda n: (n.first_seen, n.key))
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def save_archive(archive: list[ArchivedNotice]) -> bool:
    """Write the archive. Returns whether the file changed."""
    check_archive(archive)
    path = notice_archive_json()
    text = render_archive(archive)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


# --- Updating it --------------------------------------------------------------


@dataclass
class SyncReport:
    """What one build did to the archive, and what the artifacts should hold."""

    archive: list[ArchivedNotice] = field(default_factory=list)
    current: list[Notice] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    returned: list[str] = field(default_factory=list)
    ended: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    """Not in this scrape, but not ended either, because the scrape cannot prove it."""

    held_because: list[str] = field(default_factory=list)
    """Why nothing may be ended this time. Empty when a missing notice is really gone."""

    @property
    def past(self) -> list[ArchivedNotice]:
        ended = [notice for notice in self.archive if notice.ended_on is not None]
        return sorted(ended, key=lambda n: (n.last_seen, n.key), reverse=True)


def _identity(notice: Notice | ArchivedNotice) -> tuple[str, str, str | None]:
    source = notice.translations[SOURCE_LOCALE]
    return notice.image_key, source.name, source.body


def _new_key(notice: Notice, taken: set[str]) -> str:
    """`sele10/sele10_teaching` -> `sele10_teaching`, or `…-2` if that is in use."""
    stem = re.sub(r"[^A-Za-z0-9._-]", "-", notice.image_key.rsplit("/", 1)[-1])
    stem = stem.lstrip("._-") or "notice"
    key, number = stem, 1
    while key in taken:
        number += 1
        key = f"{stem}-{number}"
    return key


def _fallback_date() -> date | None:
    """When a scrape made before `scrape_report.json` existed was written to disk."""
    path = raw_html_file()
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, SITE_TZ).date()


def sync(
    archive: list[ArchivedNotice],
    listed: list[Notice],
    scrape: ScrapeReport | None,
    *,
    set_aside: int = 0,
    build_ok: bool = True,
    cache: TranslationCacheV2 | None = None,
) -> SyncReport:
    """Fold this scrape's notices into the archive. Pure: the caller saves.

    Running it twice on one scrape changes nothing the second time, which matters because
    a card update normally builds twice.
    """
    report = SyncReport(archive=[notice.model_copy(deep=True) for notice in archive])

    if scrape is None:
        report.held_because.append("this scrape has no record of being complete")
    else:
        report.held_because.extend(scrape.problems())
    if set_aside:
        report.held_because.append(f"{set_aside} unrecognised entry(ies) need a review")
    if not build_ok:
        report.held_because.append("the build did not pass")

    by_identity = {_identity(notice): notice for notice in report.archive}
    taken = {notice.key for notice in report.archive}
    sightings: dict[str, list[Notice]] = {}

    for notice in listed:
        record = by_identity.get(_identity(notice))
        if record is None:
            seen_on = scrape.seen_on if scrape else _fallback_date()
            if seen_on is None:
                raise NoticeArchiveError(
                    f"cannot date notice {notice.id}: no scrape record and no raw scrape"
                )
            record = ArchivedNotice(
                key=_new_key(notice, taken),
                first_seen=seen_on,
                last_seen=seen_on,
                **notice.model_dump(exclude={"id", "first_seen", "last_seen"}),
            )
            taken.add(record.key)
            by_identity[_identity(record)] = record
            report.archive.append(record)
            report.added.append(record.key)
        sightings.setdefault(record.key, []).append(notice)

    for record in report.archive:
        seen = sightings.get(record.key)
        # A scrape older than what the archive already knows is evidence of the past, not
        # of today. It happens when an old working directory is rebuilt.
        stale = scrape is not None and scrape.seen_on < (
            record.ended_on or record.last_seen
        )

        if seen and not stale:
            record.official_ids = [notice.id for notice in seen]
            record.card_sets = seen[0].card_sets
            record.source_image_url = seen[0].source_image_url
            if scrape is not None:
                record.last_seen = scrape.seen_on
                if record.ended_on is not None:
                    record.ended_on = None
                    report.returned.append(record.key)
        elif not seen and record.ended_on is None:
            if scrape is None or stale or report.held_because:
                report.kept.append(record.key)
            else:
                record.ended_on = scrape.seen_on
                report.ended.append(record.key)

        _refresh_text(record, seen[0] if seen else None, cache)

    # A held notice may have lost its id to another one since. The listed entry wins:
    # `notices` must not carry one official id twice.
    listed_ids = {notice.id for notice in listed}
    for record in report.archive:
        if record.ended_on is None:
            held = record.key in report.kept
            report.current.extend(
                notice
                for notice in _as_current(record)
                if not (held and notice.id in listed_ids)
            )
    return report


def _as_current(record: ArchivedNotice) -> list[Notice]:
    """One `Notice` per official entry, so the list's length matches the site's."""
    shared = record.model_dump(exclude={"key", "official_ids", "ended_on"})
    return [Notice(id=official_id, **shared) for official_id in record.official_ids]


def _refresh_text(
    record: ArchivedNotice, seen: Notice | None, cache: TranslationCacheV2 | None
) -> None:
    """Take the best translation available, and never lose one that is recorded.

    The cache is not in git, so an ended notice's translations have to live in the archive.
    But a correction made after it ended must still reach it, so the cache (which
    corrections are folded into) is asked first, on every build.
    """
    source = record.translations[SOURCE_LOCALE]
    for locale in LOCALE_VALUES:
        if locale == SOURCE_LOCALE:
            continue
        stored = record.translations.get(locale)
        fresh = seen.translations.get(locale) if seen else None
        name = (
            _cached(cache, locale, ("card_name",), source.name)
            or (fresh and fresh.name)
            or (stored and stored.name)
        )
        body = (
            _cached(cache, locale, ("ability_text", "extra"), source.body)
            or (fresh and fresh.body)
            or (stored and stored.body)
        )
        if name:
            record.translations[locale] = NoticeTranslation(name=name, body=body or None)
    record.event_names = event_names(record.card_sets) or record.event_names


def _cached(
    cache: TranslationCacheV2 | None,
    locale: str,
    kinds: tuple[str, ...],
    source: str | None,
) -> str | None:
    if cache is None or not source:
        return None
    for kind in kinds:
        value = cache.value_for(locale, Unit(kind=kind, value=source))
        if value:
            return value
    return None


def event_names(card_sets: list[str]) -> dict[str, str]:
    """The event in each locale: the set's label without its leading bracket.

    `【使用可能カード】セレクションカップ` is the filter value ("usable cards: Selection Cup"),
    and the event is the part after the bracket. A set the glossary does not know keeps its
    Japanese name, as the filter dropdown does.
    """
    if not card_sets:
        return {}
    glossary = Glossary.load("sets")
    names: dict[str, str] = {}
    for locale in LOCALE_VALUES:
        labels = []
        for card_set in card_sets:
            entry = glossary.entries.get(card_set)
            known = entry is not None and entry.has(locale)
            label = entry.display(locale) if known else card_set
            labels.append(re.sub(r"^(?:【[^】]*】|\[[^\]]*\])\s*", "", label) or label)
        names[locale] = " / ".join(labels)
    return names


# --- Reporting ----------------------------------------------------------------


def untranslated(notices: Iterable[Notice | ArchivedNotice]) -> dict[str, list[str]]:
    """`{notice: ["en body", …]}` for text a reader would see only in Japanese.

    Reported because nothing else does: coverage counts cards, and a notice with six
    missing translations is a valid notice.
    """
    missing: dict[str, list[str]] = {}
    for notice in notices:
        source = notice.translations[SOURCE_LOCALE]
        gaps: list[str] = []
        for locale in LOCALE_VALUES:
            if locale == SOURCE_LOCALE:
                continue
            translation = notice.translations.get(locale)
            if translation is None:
                gaps.append(f"{locale} title")
            if source.body and (translation is None or not translation.body):
                gaps.append(f"{locale} text")
        if gaps:
            missing[notice.image_key] = gaps
    return missing


def as_entries(archive: Iterable[ArchivedNotice]) -> list[dict[str, Any]]:
    """The archive in card shape, so `units.collect` can see its strings.

    For `holo-data corrections`, which reports a correction no card prints. An ended
    notice's text is printed by nothing else.
    """
    return [
        {
            "translations": {
                SOURCE_LOCALE: {
                    "name": notice.translations[SOURCE_LOCALE].name,
                    "ability_text": notice.translations[SOURCE_LOCALE].body,
                }
            }
        }
        for notice in archive
    ]
