"""Seed D1 from the published artifact — row mapping, diff, and write accounting.

Replaces v1's `migrate.js` (23 KB of Node) and `diff-status.js`. The CLI wrapper is in
`cli.py`; everything that decides *what* to write lives here so it can be tested against
a local SQLite file with no credentials.

**The diff baseline is D1 itself.** Every row carries `content_hash` and `qa_hash`;
`seed` reads those 2,448 hashes back and compares. v1 kept the baseline in a committed
648 KB `cards_hash.json`, which can disagree with the database — seed from a second
machine, or crash between the last write and the hash file being saved, and the next run
silently skips cards that were never written. A column cannot desynchronise from the
table it is in. Reading it costs 2,448 rows against a 5M/day budget.

**Two hashes, because Q&A is the only thing that churns.** ADR 0002 established that a
card's printed text does not change once published; Q&A is the exception. It is also 53%
of the translation bytes. Splitting the hash lets `status.json` keep v1's "FAQ-only
update" category, and splitting the *payload* means a new FAQ entry does not rewrite the
card's rules text.

**Writes are gated on measured budget, not a constant.** See `plan()`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated, Any, Iterable, Sequence, get_args, get_origin

from holo_schema import Card, CardCollection
from holo_schema.annotations import Junction
from holo_schema.enums import LOCALE_VALUES, SOURCE_LOCALE

from . import d1
from .glossary import former_spellings


def _junction_fields() -> list[tuple[str, str, str]]:
    """Junction-annotated fields as (field, table, value column).

    Read off the contract rather than restated here — the same annotations
    `generate_ddl.py` builds the tables from, so the seeder cannot write to a table
    shape the DDL did not create.
    """
    found: list[tuple[str, str, str]] = []
    for name in Card.model_fields:
        hint = Card.__annotations__.get(name)
        if get_origin(hint) is not Annotated:
            continue
        for mark in get_args(hint)[1:]:
            if isinstance(mark, Junction):
                found.append((name, mark.table, mark.value_column))
    return found


JUNCTIONS = _junction_fields()

# The `cards` table's own columns, in DDL order. Everything else is payload.
CARD_COLUMNS = (
    "id",
    "card_number",
    "card_type_code",
    "rarity_code",
    "bloom_level_code",
    "image_key",
    "source_image_url",
    "hp",
    "life",
    "baton_touch_count",
    "baton_touch_types",
    "illustrator",
    # Not a `Card` field — a projection of translations['ja'].name, written by
    # `to_row()`. It is a column because the `name` filter needs an index and the name
    # itself lives inside the JSON payload, where no index can reach it. See the comment
    # beside its declaration in schema.sql for why it is the *ja* name specifically.
    "name_ja",
)

# `CARD_COLUMNS` entries that are computed rather than read off the model.
DERIVED_COLUMNS = {"name_ja"}

# What D1 charges per card. Every constant here was measured against the production
# database rather than reasoned about, because the first attempt got two of the three
# wrong in opposite directions and the errors cancelled just enough to look plausible.
#
# Measured on one card with 5 junction rows (`meta.rows_written` per statement group):
#
#     cards upsert       1 statement   ->  5 writes   (1 row + 4 indexes)
#     junction del+ins   8 statements  -> 15 writes   (~3 per row)
#     fts del+ins        2 statements  ->  2 writes
#
# Raised 4 -> 5 in Phase 4 with the addition of idx_cards_name_ja, and 5 -> 6 in Phase 8
# with idx_cards_image_key (ADR 0009 D6 — a card's URL is its image_key, so the column
# needs a unique index or every card page is a full table scan). The other five are
# card_number, card_type_code, rarity_code, bloom_level_code and name_ja.
#
# Measured against today's 2,463-card build rather than extrapolated from Phase 4's
# 2,448-card figure: a full reseed moves **52,059 -> 54,522** writes, 54.5% of the
# 100k/day free tier. `seed --dry` prints the estimate beside the actual, so a wrong
# constant shows up rather than hiding.
#
# A unique index costs the same write per row as a plain one — the uniqueness is checked
# during that write, not by an extra one.
CARD_INDEX_COUNT = 6

# A junction row costs ~3: the WITHOUT ROWID key, the card_id index entry, and the
# delete that precedes it (the seeder replaces a card's rows rather than diffing them).
JUNCTION_WRITE_MULTIPLIER = 3

# FTS5 is the one component that genuinely varies. It batches its index into large
# `data` blobs, so the charge depends on how much text is being merged: inserting into
# an empty table averaged ~11 shadow rows per card, while replacing a row in a populated
# one charged 2. This is the *replace* case, which is what the diff path always does;
# a first seed into an empty table will exceed the estimate, and the CLI prints the
# actual figure next to it so the gap is visible rather than assumed.
FTS_WRITE_MULTIPLIER = 2

# Refuse if the incoming set is dramatically smaller than what is stored. This is the
# empty-or-partial-scrape signature, and unlike a flag it is a fact an agent cannot
# argue with (D4, D10).
SHRINK_REFUSAL_RATIO = 0.10

# How many cards any one `status.json` list carries (ADR 0009 D26). The counts beside
# them stay true, so a reader is told "and N more" rather than shown a wrong total.
#
# 100 because a card entry is ~98 bytes: six capped lists cost ~59 KB worst case against
# a 353-byte core, and in practice far less — a set release is one list of ~60. The
# uncapped artifact was 329 KB, of which 328 KB was a `changed` list no reader ever saw.
# Above ~100 rows a reader is scanning, not reading, and D19 already ruled that the
# answer to a long list is not pagination.
LIST_CAP = 100


class NonNumericCardId(ValueError):
    """A card id that cannot be an FTS rowid.

    Raised rather than worked around, because the fallback — an UNINDEXED `card_id`
    column — costs 2,448 rows read per card to delete, and would appear as a gradual
    read-budget problem months later rather than as an error here.
    """


def rowid_for(card_id: str) -> int:
    """The FTS rowid for a card, which is its id as an integer.

    Every card id in the dataset is a numeric string (verified across all 2,448: unique,
    1..2457, `str(int(x)) == x`). That lets the FTS table address a card by rowid — the
    only key an FTS5 table can look up directly — instead of carrying a duplicate
    UNINDEXED column that cannot be searched by.

    If the official site ever issues a non-numeric id, this fails at seed time with an
    explanation instead of silently building an index the seeder cannot maintain.
    """
    if not card_id.isdigit():
        raise NonNumericCardId(
            f"card id {card_id!r} is not numeric, and the FTS index uses the card id as "
            "its rowid (see packages/schema/sql/schema.sql).\n\n"
            "Give cards_fts its own INTEGER surrogate key and a card_id -> rowid "
            "mapping, or reconsider the FTS shape — but do not fall back to an "
            "UNINDEXED card_id column: deleting by it costs a full table scan per card."
        )
    return int(card_id)


def _canonical(value: Any) -> str:
    """Stable JSON for hashing — sorted keys, no whitespace drift, UTF-8 as-is."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def card_payloads(card: Card) -> tuple[str, str]:
    """Split a card into its stable payload and its volatile Q&A payload.

    Returns (payload, qa_payload) as JSON text. `exclude_none=True` matches what
    `build` writes to cards.json — absent fields are omitted, never null (ADR 0001).
    """
    dumped = card.model_dump(mode="json", exclude_none=True)

    qa: dict[str, Any] = {}
    translations: dict[str, Any] = {}
    for locale, translation in (dumped.get("translations") or {}).items():
        items = translation.get("qa_items")
        if items:
            qa[locale] = items
        translations[locale] = {
            key: value for key, value in translation.items() if key != "qa_items"
        }

    payload = {
        "arts": dumped.get("arts"),
        "keyword": dumped.get("keyword"),
        "oshi_skill": dumped.get("oshi_skill"),
        "sp_oshi_skill": dumped.get("sp_oshi_skill"),
        "oshi_stage_skill": dumped.get("oshi_stage_skill"),
        "translations": translations,
        # Duplicated from the junction tables, deliberately. The junctions are how a
        # card is *found*; the payload is what a card *is*. `localize()` reads both of
        # these, so without them here the Worker would need a second query per list
        # page to reassemble the rows it just selected. Measured at +3.2% payload
        # (2,933 -> 3,027 B/card). `tags` is absent on purpose: LocalizedCard.tags comes
        # from translation.tags, which is already inside `translations` above. ADR 0005.
        "color_codes": dumped.get("color_codes"),
        "card_sets": dumped.get("card_sets"),
    }
    payload = {key: value for key, value in payload.items() if value is not None}

    return _canonical(payload), _canonical(qa)


def source_payload(card: Card) -> str:
    """The card as the **official site** published it — JP only, minus Q&A.

    The baseline behind `source_hash` (ADR 0009 D26), and the reason `/status` can say
    "the official site changed eleven cards" instead of "we rewrote all 2,463".

    `card_payloads` above hashes all seven locales, so anything we do downstream of the
    source — a re-translation, a corrections pass, a new locale — moves it. That is
    correct for deciding what to write and useless for describing what *happened*. This
    keeps only what the scrape produced:

    - `translations['ja']`, which **is** the JP source. `transform` writes it from the
      scraped HTML and `apply_translations` only ever adds other locales beside it, so
      nothing in here has passed through the translation cache.
    - the language-independent nested blobs, which are structure the source dictates
      (an art's cost types and damage, a keyword's type) rather than anything we chose.

    `qa_items` is dropped for the reason `qa_hash` exists: a new FAQ is a different event
    from an errata, and the page reports them separately. The caller pairs this with the
    columns, which is where `card_sets` lives — the field the Selection Cup update moved
    on ~660 cards, and exactly the kind of official change that must not go quiet.
    """
    dumped = card.model_dump(mode="json", exclude_none=True)

    japanese = dict((dumped.get("translations") or {}).get(SOURCE_LOCALE) or {})
    japanese.pop("qa_items", None)

    source = {
        "arts": dumped.get("arts"),
        "keyword": dumped.get("keyword"),
        "oshi_skill": dumped.get("oshi_skill"),
        "sp_oshi_skill": dumped.get("sp_oshi_skill"),
        "oshi_stage_skill": dumped.get("oshi_stage_skill"),
        "color_codes": dumped.get("color_codes"),
        "card_sets": dumped.get("card_sets"),
        SOURCE_LOCALE: japanese,
    }
    return _canonical({key: value for key, value in source.items() if value is not None})


def search_text(card: Card, former: Sequence[str] = ()) -> str:
    """What the *card* says, all 7 locales concatenated. Q&A is `qa_text`.

    `former` is appended: names the card used to show and still has to be found by (#106).
    This is the only place they go: the API selects rowids from the index and reads the
    card from `payload`, so they cannot reach a page.

    One FTS row per card rather than one per card-locale: measured at 2,448 rows / 36 MB
    against 17,136 rows / 39.9 MB, and v1 searched across all locales anyway
    (worker.ts:469) despite paying for the partition. See ADR 0004.

    Field weights are recorded on the models via `FullText`, and a trigram index cannot
    apply them *within* a column — so the one weight that can act is the one that decides
    which column a field lands in. Everything here is card text; `qa_text` is the rest.
    """
    parts: list[str] = [card.card_number]
    if card.illustrator:
        parts.append(card.illustrator)
    parts.extend(card.tags or [])

    for locale in LOCALE_VALUES:
        translation = card.translations.get(locale)
        if translation is None:
            continue
        parts.append(translation.name)
        parts.extend(translation.tags or [])
        for value in (translation.ability_text, translation.extra):
            if value:
                parts.append(value)
        for art in translation.arts or []:
            parts.append(art.name)
            if art.effect:
                parts.append(art.effect)
        for skill in (
            translation.oshi_skill,
            translation.sp_oshi_skill,
            translation.oshi_stage_skill,
        ):
            if skill:
                parts.extend([skill.name, skill.effect])
        if translation.keyword:
            parts.extend([translation.keyword.name, translation.keyword.effect])

    parts.extend(former)
    return " ".join(part for part in parts if part)


def qa_text(card: Card) -> str:
    """The card's rulings, all 7 locales concatenated — the `qa` FTS column.

    Separate from `search_text` because a ruling is not the card it cites (issue #67).
    Folded together, Q&A was 88% of the indexed volume, so a card number quoted inside an
    answer matched exactly as loudly as the card carrying that number: `hSD01` returned
    65 cards of which 39 were hSD01, and searching a character's name returned ~40% cards
    that merely mention them.

    It stays indexed rather than dropped — someone looking up a ruling by its wording is
    a real user — but in a column `bm25()` can weight down. The `FullText(weight=0.5)` on
    these fields is what says so, and this split is the first time that number can act.
    """
    parts: list[str] = []
    for locale in LOCALE_VALUES:
        translation = card.translations.get(locale)
        if translation is None:
            continue
        for item in translation.qa_items or []:
            parts.extend([item.title, item.question, item.answer])

    return " ".join(part for part in parts if part)


@dataclass(frozen=True)
class CardRow:
    """One card, reduced to exactly what goes into the database."""

    id: str
    columns: tuple[Any, ...]
    payload: str
    qa_payload: str
    content_hash: str
    qa_hash: str
    # Reporting only — no write decision reads this. See `source_payload`.
    source_hash: str
    junction_values: dict[str, list[str]]
    search_text: str
    qa_text: str

    @property
    def image_key(self) -> str:
        """This card's stable identity, pulled back out of `columns` by name.

        Looked up through `CARD_COLUMNS` rather than by a literal index so that
        reordering the DDL cannot silently repoint this at `source_image_url`.
        """
        return self.columns[CARD_COLUMNS.index("image_key")]


def to_row(card: Card, former: Sequence[str] | None = None) -> CardRow:
    """`former` defaults to the committed glossary's, so that no caller can forget it."""
    payload, qa_payload = card_payloads(card)
    if former is None:
        former = former_spellings().get(card.translations[SOURCE_LOCALE].name, ())

    columns: list[Any] = []
    for name in CARD_COLUMNS:
        if name == "name_ja":
            # SOURCE_LOCALE is guaranteed present by Card's own validator, so this
            # cannot KeyError on a card that validated.
            columns.append(card.translations[SOURCE_LOCALE].name)
            continue
        value = getattr(card, name)
        # SQLite has no array type; these are the lists that are never filtered on.
        if isinstance(value, list):
            value = _canonical(value)
        columns.append(value)

    # The content hash covers the columns and the stable payload — everything except
    # Q&A. A card whose only change is a new FAQ entry keeps its content_hash, which is
    # what lets status.json separate the two and what stops a 73 KB row rewrite.
    #
    # Former spellings reach only the search text, which no hash covers, so they are added
    # here or an edit to them would never be written. Only when there are some: an empty
    # list in every hash would rewrite the whole table.
    hashed = [columns, payload, list(former)] if former else [columns, payload]
    content_hash = hashlib.sha256(_canonical(hashed).encode("utf-8")).hexdigest()
    qa_hash = hashlib.sha256(qa_payload.encode("utf-8")).hexdigest()
    # Same `[columns, …]` pairing as content_hash, over the JP-only payload. The columns
    # are language-independent — that is why they belong in both.
    source_hash = hashlib.sha256(
        _canonical([columns, source_payload(card)]).encode("utf-8")
    ).hexdigest()

    return CardRow(
        id=card.id,
        columns=tuple(columns),
        payload=payload,
        qa_payload=qa_payload,
        content_hash=content_hash,
        qa_hash=qa_hash,
        source_hash=source_hash,
        junction_values={
            table: list(getattr(card, field_name) or [])
            for field_name, table, _value_column in JUNCTIONS
        },
        search_text=search_text(card, former),
        qa_text=qa_text(card),
    )


def statements_for(row: CardRow, seeded_at: str) -> list[d1.Statement]:
    """Every statement needed to bring one card up to date.

    Returned as one group so the caller can keep it inside a single batch. D1 batches
    are atomic (verified against the live API), so an un-split group means a card is
    either fully written or not written at all — no half-updated rows to reconcile after
    an interrupted run.

    Junction and FTS rows are deleted then re-inserted rather than diffed: a card has at
    most 17 sets and typically 1-3 of anything else, so computing a minimal delta would
    cost more code than it saves writes.
    """
    placeholders = ", ".join("?" for _ in range(len(CARD_COLUMNS) + 6))
    statements = [
        d1.Statement(
            f"INSERT INTO cards ({', '.join(CARD_COLUMNS)}, payload, qa_payload, "
            f"content_hash, qa_hash, source_hash, seeded_at) VALUES ({placeholders}) "
            "ON CONFLICT(id) DO UPDATE SET "
            + ", ".join(
                f"{name} = excluded.{name}"
                for name in (
                    *CARD_COLUMNS[1:],
                    "payload",
                    "qa_payload",
                    "content_hash",
                    "qa_hash",
                    # Written on every card this run touches, including one written only
                    # because its translation moved — the value is the same either way,
                    # and that is what backfills the NULLs left by migration 0003.
                    "source_hash",
                    "seeded_at",
                )
            ),
            (
                *row.columns,
                row.payload,
                row.qa_payload,
                row.content_hash,
                row.qa_hash,
                row.source_hash,
                seeded_at,
            ),
        )
    ]

    for _field_name, table, value_column in JUNCTIONS:
        statements.append(
            d1.Statement(f"DELETE FROM {table} WHERE card_id = ?", (row.id,))
        )
        for value in row.junction_values.get(table, []):
            statements.append(
                d1.Statement(
                    f"INSERT OR IGNORE INTO {table} ({value_column}, card_id) "
                    "VALUES (?, ?)",
                    (value, row.id),
                )
            )

    # By rowid, not by a card_id column. An FTS5 column cannot be indexed for lookup, so
    # `WHERE card_id = ?` scans the table — 2,448 rows read per card, ~6M for a reseed,
    # measured on the first production seed. By rowid it reads zero.
    statements.append(d1.Statement("DELETE FROM cards_fts WHERE rowid = ?", (rowid_for(row.id),)))
    statements.append(
        d1.Statement(
            "INSERT INTO cards_fts (rowid, card_number, text, qa) VALUES (?, ?, ?, ?)",
            (rowid_for(row.id), row.columns[1], row.search_text, row.qa_text),
        )
    )

    return statements


def estimate_writes(rows: Sequence[CardRow]) -> int:
    """How many rows D1 will charge for writing these cards.

    Counts what the platform counts, not what the schema shows: an indexed column adds a
    written row per insert, and FTS5 writes to its shadow tables. v1's estimator counted
    only the visible rows, which is how "a full reseed is ~2,500 writes" came to be off
    by an order of magnitude.
    """
    total = 0
    for row in rows:
        total += 1 + CARD_INDEX_COUNT
        total += (
            sum(len(values) for values in row.junction_values.values())
            * JUNCTION_WRITE_MULTIPLIER
        )
        total += FTS_WRITE_MULTIPLIER
    return total


@dataclass(frozen=True)
class StoredHashes:
    """One card's baseline, as D1 holds it.

    A named triple rather than a tuple because `source` is genuinely optional and
    `existing[2] is None` reads like a bug at the call site.
    """

    content: str
    qa: str
    #: `None` means *no baseline recorded* — a row written before migration 0003 — which
    #: is a different claim from "the source did not change". See `diff`.
    source: str | None = None
    #: The card this id currently *is*, independent of its content. Read so `diff` can
    #: notice the official site handing an existing id to a different card — see
    #: `SeedPlan.identity_shifts`. `None` only in tests that predate the column.
    image_key: str | None = None


@dataclass
class SeedPlan:
    """What `seed` intends to do, computed before it does any of it.

    Two groups of fields that must not be confused (ADR 0009 D26). `new`/`changed`/
    `qa_updated` are the **write plan**: mutually exclusive, priority-ordered, and the
    input to batching and the write estimate. `source_*`/`faq_changed`/`backfill` are
    **report-only**: independent of each other, overlapping freely, and read by nothing
    but `build_status`.

    They are separate because the same card is legitimately in two of them. A card the
    official site errata'd *and* re-FAQ'd is one write and two facts; collapsing that into
    the write plan's `elif` chain is what made `counts.qa_updated` report 0 while the
    source was adding FAQs.
    """

    new: list[CardRow] = field(default_factory=list)
    changed: list[CardRow] = field(default_factory=list)
    qa_updated: list[CardRow] = field(default_factory=list)
    unchanged: int = 0
    missing_ids: list[str] = field(default_factory=list)
    stored_count: int = 0
    incoming_count: int = 0

    #: Cards D1 has never seen. The same rows as `new` — a card id exists only once the
    #: official list publishes it — held separately because `--full` overwrites the write
    #: plan wholesale and the report must survive that.
    source_added: list[CardRow] = field(default_factory=list)
    #: Cards whose JP text or columns moved. The official site edited these.
    source_changed: list[CardRow] = field(default_factory=list)
    #: Cards whose Q&A moved, whether or not anything else did.
    faq_changed: list[CardRow] = field(default_factory=list)
    #: Otherwise-unchanged cards carrying a NULL `source_hash`, needing one UPDATE each.
    backfill: list[CardRow] = field(default_factory=list)

    #: Ids the official site has handed to a *different card* since the last seed, as
    #: `(id, stored_image_key, incoming_image_key)`. Report-only. Not fatal on its own —
    #: `write_order` resolves the collisions they cause; see `unresolvable_cycles`.
    identity_shifts: list[tuple[str, str, str]] = field(default_factory=list)

    #: `image_key` -> the id holding it in D1 *before* this run. The input to `write_order`.
    stored_by_key: dict[str, str] = field(default_factory=dict)

    @property
    def to_write(self) -> list[CardRow]:
        return write_order([*self.new, *self.changed, *self.qa_updated], self.stored_by_key)

    @property
    def estimated_writes(self) -> int:
        # A pruned card costs one delete per table it appears in; approximated as one
        # per junction plus the card row and its FTS row.
        #
        # A backfill is one UPDATE touching one unindexed column: 1 row, no junctions,
        # no FTS. Counted because a first run after 0003 can queue thousands of them.
        return estimate_writes(self.to_write) + len(self.backfill)

    @property
    def is_empty(self) -> bool:
        return not self.to_write and not self.missing_ids and not self.backfill


def write_order(
    rows: Sequence[CardRow], stored_by_key: dict[str, str]
) -> list[CardRow]:
    """Order the writes so a renumbering cannot trip the unique index on `image_key`.

    **The problem is ordering, not data.** `cards.image_key` carries a unique index (ADR
    0009 D6) while the upsert keys `ON CONFLICT(id)`, so writing a card whose `image_key`
    is still held by a *different* row fails — even though that other row is about to move
    too. On 2026-08-26 the official site shifted 82 ids and the seed died 19 batches in.

    The fix is to write the end of each chain first. If card A wants the key row B holds,
    B must move before A. `depth` counts how many rows have to move first; ascending depth
    is therefore a valid topological order.

    Verified against the real event: 82 constrained rows in 64 chains, longest 5, **zero
    cycles**, and all 2,686 rows write cleanly with no deletes. Descending order fails —
    both were tried rather than reasoned about.

    Rows with no constraint (2,604 of 2,686 in that run) all sit at depth 0 and keep their
    relative order, so this is a no-op on an ordinary run.

    A genuine cycle cannot be ordered — it needs a temporary key — and is refused by
    `check_gates` rather than silently mis-ordered here. `depth` therefore tracks its own
    path and stops rather than recursing forever.
    """
    ids = {row.id for row in rows}

    # blocker[x] = the row squatting on the key x wants, when that row is *also* being
    # rewritten. A blocker absent from this run never moves, so its key never frees and no
    # order helps — that is `stuck_writes`, refused rather than mis-ordered here.
    blocker: dict[str, str] = {}
    for row in rows:
        holder = stored_by_key.get(row.image_key)
        if holder is not None and holder != row.id and holder in ids:
            blocker[row.id] = holder

    depth: dict[str, int] = {}

    def resolve(card_id: str) -> int:
        """How many rows must be written before this one. The blocker goes first."""
        if card_id in depth:
            return depth[card_id]

        path: list[str] = []
        cursor = card_id
        while cursor in blocker and cursor not in depth and cursor not in path:
            path.append(cursor)
            cursor = blocker[cursor]

        # `cursor` is now the far end: unblocked, already numbered, or a cycle member.
        # Number outward from it, so the row nothing waits on is written first.
        base = depth.get(cursor, 0)
        if cursor not in depth:
            depth[cursor] = base
        for offset, member in enumerate(reversed(path), start=1):
            depth[member] = base + offset
        return depth.get(card_id, 0)

    for row in rows:
        resolve(row.id)

    # Stable sort: the 2,604 unconstrained rows in the real event all sit at 0 and keep
    # the order the caller built them in.
    return sorted(rows, key=lambda row: depth.get(row.id, 0))


def stuck_writes(
    rows: Sequence[CardRow], stored_by_key: dict[str, str]
) -> list[tuple[str, str, str]]:
    """Writes whose `image_key` is held by a row this run never touches.

    `write_order` can only sequence rows that are all moving. If the squatter is not in
    the plan, its key is never released and no order succeeds — the write would fail on
    the unique index exactly as an unordered run does.

    Zero of these in the 2026-08-26 event: every blocker was itself rewritten. Detected
    anyway, because the alternative is `write_order` quietly producing an order that
    cannot work, which is how the original failure looked from the outside.

    Returns `(incoming_id, image_key, holding_id)`.
    """
    ids = {row.id for row in rows}
    found: list[tuple[str, str, str]] = []
    for row in rows:
        holder = stored_by_key.get(row.image_key)
        if holder is not None and holder != row.id and holder not in ids:
            found.append((row.id, row.image_key, holder))
    return found


def unresolvable_cycles(
    rows: Sequence[CardRow], stored_by_key: dict[str, str]
) -> list[list[str]]:
    """Renumbering cycles — the one shape `write_order` cannot fix.

    A chain ends on a row nobody is waiting for, so writing that row first frees its key.
    A *cycle* has no such end: A wants B's key and B wants A's, so whichever moves first
    collides. Resolving it needs a temporary key, which is a bigger change than this
    seeder should make silently.

    The real 2026-08-26 event had none, so this is a guard against a shape that has not
    happened yet rather than a path in regular use.
    """
    successor: dict[str, str] = {}
    ids = {row.id for row in rows}
    for row in rows:
        holder = stored_by_key.get(row.image_key)
        if holder is not None and holder != row.id and holder in ids:
            successor[row.id] = holder

    cycles: list[list[str]] = []
    seen: set[str] = set()
    for start in successor:
        if start in seen:
            continue
        path: list[str] = []
        cursor = start
        while cursor in successor and cursor not in path:
            path.append(cursor)
            cursor = successor[cursor]
        if cursor in path:
            cycles.append(path[path.index(cursor) :])
        seen.update(path)
    return cycles


def diff(rows: Sequence[CardRow], stored: dict[str, StoredHashes]) -> SeedPlan:
    """Compare the build against what D1 already holds.

    `stored` maps card id to its `StoredHashes`, as read back from the database.

    **Two comparisons, not one.** The `elif` chain decides what to *write* and is
    unchanged — it is the measured path behind the write estimate, and a changed card
    rewrites both payloads anyway, so refining it would buy nothing. The three `if`
    statements after it decide what to *report*, independently, because a card can
    honestly belong to more than one (ADR 0009 D26).

    A `None` stored `source` is read as **unchanged**, not changed. Every row is in that
    state on the first run after migration 0003, and reporting 2,463 official updates
    because we added a column would be worse than reporting none. The card is queued for
    backfill instead, so the silence lasts exactly one run.
    """
    plan = SeedPlan(stored_count=len(stored), incoming_count=len(rows))
    plan.stored_by_key = {
        hashes.image_key: card_id
        for card_id, hashes in stored.items()
        if hashes.image_key is not None
    }

    for row in rows:
        existing = stored.get(row.id)

        # --- the write plan: exclusive, ordered, unchanged ---
        if existing is None:
            plan.new.append(row)
        elif existing.content != row.content_hash:
            plan.changed.append(row)
        elif existing.qa != row.qa_hash:
            plan.qa_updated.append(row)
        else:
            plan.unchanged += 1

        # --- the report: independent, overlapping ---
        if existing is None:
            plan.source_added.append(row)
        elif existing.source is None:
            # Unknown baseline. Say nothing, and record it so we can say something next
            # time — but only if no upsert is already going to write the hash for us.
            if existing.content == row.content_hash and existing.qa == row.qa_hash:
                plan.backfill.append(row)
        elif existing.source != row.source_hash:
            plan.source_changed.append(row)

        if existing is not None and existing.qa != row.qa_hash:
            plan.faq_changed.append(row)

        # The id is the site's, not ours, and the site reuses them. Compared against the
        # stored `image_key` because that is the one identifier observed to survive a
        # renumbering: when the official list inserted a set mid-sequence, every affected
        # card kept its number and its artwork and changed only its `?id=`.
        if (
            existing is not None
            and existing.image_key is not None
            and existing.image_key != row.image_key
        ):
            plan.identity_shifts.append((row.id, existing.image_key, row.image_key))

    incoming_ids = {row.id for row in rows}
    plan.missing_ids = sorted(id_ for id_ in stored if id_ not in incoming_ids)
    return plan


@dataclass
class Refusal:
    """A gate that failed, with the reason and what to do about it."""

    reason: str
    detail: str


def check_gates(
    plan: SeedPlan,
    collection: CardCollection,
    schema_version: int,
    writes_used: int | None,
    prune: bool,
) -> list[Refusal]:
    """The hard refusals — the ones no flag can override.

    Each is a *fact* rather than a ceremony: an agent driving this CLI (D4) cannot
    satisfy any of them by adding an argument, which is the property D10 asks for. The
    flag-gated actions (`--prune`, `--full`, `--confirm`) are handled by the CLI.
    """
    refusals: list[Refusal] = []

    if collection.schema_version != schema_version:
        refusals.append(
            Refusal(
                "schema version mismatch",
                f"cards.json declares schema_version {collection.schema_version}; "
                f"this seeder understands {schema_version}. Rebuild, or update the "
                "seeder — do not seed a shape it cannot reason about.",
            )
        )

    # The build ran with `--allow-unknown-enums` and left cards out. Seeding it would
    # publish a card set the official site disagrees with, and the missing cards would
    # be announced by nothing — a build log one terminal scroll ago. That is F-001
    # exactly: two cards sat wrong in v1's live data from the day they shipped, found by
    # a census run by hand months later rather than by anything the pipeline said.
    #
    # No flag clears this. The fix is to add the mapping in `mappings.py` and re-run
    # `build`, which is the work the dropped card is asking for.
    if collection.dropped:
        shown = ", ".join(collection.dropped[:5])
        more = f" (+{len(collection.dropped) - 5} more)" if len(collection.dropped) > 5 else ""
        refusals.append(
            Refusal(
                f"cards.json records {len(collection.dropped)} dropped card(s)",
                f"card(s) {shown}{more} carry a value no mapping covers, and "
                "`build --allow-unknown-enums` left them out. Seeding would ship a card "
                "set missing them with nothing announcing it. Add the mapping in "
                "`mappings.py` (the `transform` report names the source value) and "
                "re-run `holo-data build`.",
            )
        )

    # A renumbering *cycle* — the one shape that cannot be written in any order.
    #
    # Renumbering itself is no longer fatal. It was, when decks referenced cards by the
    # site's id: a reused id silently rewrote every saved deck that named it, with nothing
    # raising. ADR 0014 moved decks onto `image_key`, so that damage is gone, and what
    # remains is mechanical — `cards.image_key` is unique (ADR 0009 D6) while the upsert
    # keys `ON CONFLICT(id)`, so a card cannot take a key another row still holds.
    #
    # `write_order` fixes that for chains by writing the end first. A cycle has no end:
    # A wants B's key and B wants A's, so whichever moves first collides. Breaking it
    # needs a temporary key, which is a bigger change than a seeder should improvise.
    #
    # The real 2026-08-26 event was 64 chains and **zero cycles**, so this guards a shape
    # that has not happened yet rather than one in regular use.
    # The key is held by a row this run does not touch, so it never frees. Distinct from a
    # cycle, and distinct from an ordering problem: no order exists at all.
    stuck = stuck_writes(plan.to_write, plan.stored_by_key)
    if stuck:
        shown = ", ".join(
            f"id {card_id} wants {key}, held by id {holder}"
            for card_id, key, holder in stuck[:5]
        )
        more = f" (+{len(stuck) - 5} more)" if len(stuck) > 5 else ""
        refusals.append(
            Refusal(
                f"{len(stuck)} write(s) blocked by a row this run does not rewrite",
                f"{shown}{more}. `image_key` is unique, and the row holding it is not in "
                "this plan, so no write order frees it. Either the build is missing a "
                "card it should carry, or the holder needs pruning first — both are "
                "decisions for a person, not the seeder.",
            )
        )

    cycles = unresolvable_cycles(plan.to_write, plan.stored_by_key)
    if cycles:
        shown = "; ".join(" -> ".join(cycle) for cycle in cycles[:3])
        more = f" (+{len(cycles) - 3} more)" if len(cycles) > 3 else ""
        refusals.append(
            Refusal(
                f"{len(cycles)} renumbering cycle(s) in the incoming set",
                f"{shown}{more}. These cards want each other's `image_key`, so no write "
                "order avoids the unique index — breaking the cycle needs a temporary "
                "key. `write_order` handles chains, which is every case seen so far; this "
                "one needs a person.",
            )
        )

    # The empty-scrape signature. Deleting is already gated behind --prune, but a
    # collapse this large means the *build* is wrong, so even writing the survivors
    # would publish a broken dataset.
    if plan.stored_count and plan.incoming_count < plan.stored_count * (
        1 - SHRINK_REFUSAL_RATIO
    ):
        shortfall = plan.stored_count - plan.incoming_count
        refusals.append(
            Refusal(
                "the incoming card set is much smaller than what is stored",
                f"D1 holds {plan.stored_count} cards, the build has "
                f"{plan.incoming_count} — {shortfall} fewer "
                f"({100 * shortfall / plan.stored_count:.0f}%). That is what a failed "
                "or partial scrape looks like. Re-run `holo-data scrape` and `build`, "
                "and check `holo-data verify`.",
            )
        )

    estimated = plan.estimated_writes
    if writes_used is not None:
        remaining = d1.DAILY_WRITE_LIMIT - writes_used
        if estimated > remaining:
            refusals.append(
                Refusal(
                    "not enough of today's D1 write budget left",
                    f"this run needs ~{estimated:,} writes; {remaining:,} of "
                    f"{d1.DAILY_WRITE_LIMIT:,} remain today "
                    f"({writes_used:,} already used). The budget resets at 00:00 UTC. "
                    "Running anyway would fail partway through and leave the database "
                    "half-updated.",
                )
            )
    elif estimated > d1.DAILY_WRITE_LIMIT:
        refusals.append(
            Refusal(
                "the run exceeds the daily D1 write limit",
                f"~{estimated:,} writes against a {d1.DAILY_WRITE_LIMIT:,}/day limit.",
            )
        )

    if plan.missing_ids and not prune:
        # Not a refusal — reported so the operator knows, and acted on only with
        # --prune. Deleting is the one irreversible thing seed can do (ADR 0004).
        pass

    return refusals


class MissingSourceHashColumn(RuntimeError):
    """D1 has not had migration 0003 applied.

    Raised from `read_stored_hashes`, which is the first thing a seed does after loading
    the build and therefore before a single write — the one place this can be caught
    while the database is still guaranteed untouched.

    Not a `Refusal`: those are computed from a `SeedPlan`, and there is no plan yet
    because building one requires the very column that is missing. The CLI catches this
    and prints it in the same shape as a refusal.

    Letting the seed proceed instead is the bad option, and specifically it is worse than
    it looks. A D1 *batch* is atomic but a *run* is not — the write loop commits batch by
    batch — so an unknown-column error surfaces after earlier batches have already landed,
    leaving the database half-migrated to the new payload with no way to tell how far.
    """


class MissingQaColumn(RuntimeError):
    """D1's `cards_fts` has not had migration 0004 applied.

    The same hazard as `MissingSourceHashColumn` and for the same reason — a run is not
    atomic, so discovering this mid-write leaves the database half-seeded — but it needs
    its own probe: the missing column is on the FTS virtual table, which carries no
    hashes and is therefore untouched by the baseline read.

    It also cannot be fixed the way 0003 was. FTS5 virtual tables reject `ALTER`
    (`virtual tables may not be altered`), so 0004 drops and recreates `cards_fts`,
    leaving it **empty**. That is what makes this probe load-bearing rather than
    defensive: between the migration and the reseed the site has no search index at all,
    and the seed that refills it must be the one that fails loudly if it is talking to
    the old shape.
    """


def assert_fts_has_qa_column(http: Any, config: d1.D1Config) -> None:
    """Fail before the first write if `cards_fts` is still the pre-0004 shape.

    Probed with a zero-row query rather than by reading `sqlite_master`: the column list
    is what the seeder actually depends on, and asking for it directly is one round trip
    that cannot be fooled by a differently-formatted DDL string.
    """
    try:
        d1.query(http, config, "SELECT qa FROM cards_fts LIMIT 0")
    except d1.D1Error as exc:
        message = str(exc)
        if "no such column" in message and "qa" in message:
            raise MissingQaColumn(message) from exc
        raise


def read_stored_hashes(
    http: Any, config: d1.D1Config
) -> dict[str, StoredHashes]:
    """Read every card's hashes back from D1 — the diff baseline.

    2,448 rows read per seed. Against a 5M/day budget that is 0.05%, and it buys a
    baseline that cannot disagree with the database.

    `source_hash` stays `None` when D1 holds NULL — a row last written before migration
    0003. That is *unknown*, not *unchanged*, and `diff` handles the difference.

    Raises `MissingSourceHashColumn` when the column does not exist at all, which is the
    same query failing for an entirely different reason: 0003 has not been applied.
    """
    try:
        rows = d1.query(
            http,
            config,
            "SELECT id, content_hash, qa_hash, source_hash, image_key FROM cards",
        )
    except d1.D1Error as exc:
        # SQLite's wording, surfaced verbatim through D1's error body. Matched on the
        # column name too, so an unrelated typo elsewhere is not silently reported as a
        # missing migration.
        message = str(exc)
        if "no such column" in message and "source_hash" in message:
            raise MissingSourceHashColumn(message) from exc
        raise
    return {
        str(row["id"]): StoredHashes(
            content=str(row["content_hash"]),
            qa=str(row["qa_hash"]),
            source=None if row["source_hash"] is None else str(row["source_hash"]),
            image_key=None if row["image_key"] is None else str(row["image_key"]),
        )
        for row in rows
    }


def backfill_statement(row: CardRow) -> d1.Statement:
    """Give one already-current card its missing `source_hash`.

    Only reached for a card that is otherwise **unchanged**, so the ordinary upsert never
    runs for it and the NULL that migration 0003 left would survive every future seed.

    That NULL is harmless for *this* run's report — `source_payload`'s inputs are a strict
    subset of `content_hash`'s, so a card whose content is unchanged cannot have changed at
    the source — but it is not harmless later: the first run in which the official site
    *does* touch that card would compare against NULL, read "unknown", and stay quiet about
    a real update. One column, one row, ~1 write, and the hole is closed permanently.

    `AND source_hash IS NULL` rather than a bare id match, so a concurrent or re-run seed
    cannot overwrite a hash that is already correct.
    """
    return d1.Statement(
        "UPDATE cards SET source_hash = ? WHERE id = ? AND source_hash IS NULL",
        (row.source_hash, row.id),
    )


def prune_statements(ids: Iterable[str]) -> list[list[d1.Statement]]:
    """Delete cards that vanished from the source. One group per card."""
    groups: list[list[d1.Statement]] = []
    for card_id in ids:
        group = [d1.Statement("DELETE FROM cards WHERE id = ?", (card_id,))]
        for _field_name, table, _value_column in JUNCTIONS:
            group.append(
                d1.Statement(f"DELETE FROM {table} WHERE card_id = ?", (card_id,))
            )
        group.append(
            d1.Statement("DELETE FROM cards_fts WHERE rowid = ?", (rowid_for(card_id),))
        )
        groups.append(group)
    return groups


def build_status(
    plan: SeedPlan,
    collection: CardCollection,
    report: d1.WriteReport | None,
    mode: str,
    pruned: Sequence[str] = (),
) -> dict[str, Any]:
    """The `status.json` artifact — what this run actually did.

    D11 moved this from `publish` to `seed` because it describes a *database diff*,
    which is knowledge `publish` cannot have. It records D1's own `rows_written` rather
    than the estimate, so it is an audit record of the run and not a restatement of what
    we hoped would happen.

    Entry shape follows v1's so the Phase 5 status page needs no reshaping, minus
    `imagePath` — D9 replaced it with `image_key`, and the page composes the URL.

    **Two vocabularies, deliberately.** `new`/`changed`/`qa_updated` describe what the
    *database* did — they are the write plan, and `changed: 2463` after a re-translation
    is a true statement about our rows. `source_*`/`faq_changed` describe what the
    *official site* did (ADR 0009 D26). The page reads the second set for its headline
    and the first for the honest footnote about a full re-seed.

    **The lists are capped** at `LIST_CAP`, with the true totals kept in `counts`. This
    artifact was 329 KB and 99.9% of it was a 2,463-entry `changed` list that nothing
    read — the page dropped it at D19 and the maintainer has the seeder's stdout — while
    the about dialog downloaded all of it to read two fields.
    """
    by_id = {card.id: card for card in collection.cards}

    def entry(row: CardRow) -> dict[str, Any]:
        card = by_id.get(row.id)
        name = None
        if card is not None:
            for locale in ("en", "ja"):
                translation = card.translations.get(locale)
                if translation is not None:
                    name = translation.name
                    break
        return {
            "id": row.id,
            "card_number": row.columns[1],
            "image_key": card.image_key if card else None,
            "name": name,
        }

    def by_number(item: dict[str, Any]) -> tuple[str, str]:
        return (item.get("card_number") or f"~{item['id']}", item["id"])

    def entries(rows: Sequence[CardRow]) -> list[dict[str, Any]]:
        """Up to `LIST_CAP` entries, lowest card number first.

        Sorted before slicing, not after: the cap must yield the *same* first hundred
        cards every run, or a reader refreshing the page sees the list reshuffle.
        """
        return sorted((entry(row) for row in rows), key=by_number)[:LIST_CAP]

    status: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "built_at": collection.generated_at,
        "mode": mode,
        "counts": {
            "total": plan.incoming_count,
            # What the database did.
            "new": len(plan.new),
            "changed": len(plan.changed),
            "qa_updated": len(plan.qa_updated),
            "unchanged": plan.unchanged,
            "removed": len(pruned),
            "missing_from_build": len(plan.missing_ids),
            # What the official site did (D26). `source_added` equals `new` by
            # construction — a card id appears only when the source publishes it — and is
            # named separately because the page speaks the source vocabulary, and because
            # `--full` rewrites the write plan while leaving these alone.
            "source_added": len(plan.source_added),
            "source_changed": len(plan.source_changed),
            "faq_changed": len(plan.faq_changed),
        },
        #: The number of entries each list is truncated to. Readers compare a list's
        #: length against its count to decide whether to render "and N more".
        "list_cap": LIST_CAP,
        "new": entries(plan.new),
        "changed": entries(plan.changed),
        "qa_updated": entries(plan.qa_updated),
        "source_added": entries(plan.source_added),
        "source_changed": entries(plan.source_changed),
        "faq_changed": entries(plan.faq_changed),
        # Uncapped: an id is ~10 bytes, and a prune large enough to matter is a fact the
        # maintainer wants in full.
        "removed": [{"id": card_id} for card_id in sorted(pruned)],
    }

    if report is not None:
        status["writes"] = {
            "estimated": plan.estimated_writes,
            "actual": report.rows_written,
            "rows_read": report.rows_read,
            "statements": report.statements,
            "batches": report.batches,
            "database_bytes": report.size_after,
        }

    return status
