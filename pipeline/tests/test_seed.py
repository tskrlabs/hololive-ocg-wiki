"""Tests for the seeder's mapping, diff and gates.

The seeder writes to production D1, so the properties pinned here are the ones whose
regression is invisible until it has already done damage:

- a card round-trips through the generated DDL unchanged
- the diff separates a Q&A edit from a rules-text edit (v1 shipped this distinction and
  the status page renders it)
- a second run of an unchanged build writes nothing
- each hard gate refuses, and the normal path does not

Everything runs against a real SQLite database built from the *generated* schema.sql, so
these also serve as the test that the DDL generator emits something that works — a
schema that parses but cannot hold a card would otherwise pass `make check`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from holo_schema import CardCollection
from holo_schema.enums import LOCALE_VALUES, SOURCE_LOCALE
from holo_data import build as build_module, d1, seed as seed_module
from holo_data.glossary import former_spellings

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_SQL = REPO_ROOT / "packages" / "schema" / "sql" / "schema.sql"
FIXTURES_JSON = REPO_ROOT / "fixtures" / "cards.json"
FIXTURES_SQL = REPO_ROOT / "fixtures" / "fixtures.sql"

SEEDED_AT = "2026-07-27T00:00:00Z"


@pytest.fixture(scope="module")
def collection() -> CardCollection:
    return CardCollection.model_validate_json(
        FIXTURES_JSON.read_text(encoding="utf-8")
    )


@pytest.fixture()
def db() -> sqlite3.Connection:
    """An empty database with the generated schema applied."""
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
    yield connection
    connection.close()


def apply(connection: sqlite3.Connection, rows) -> None:
    """Run the seeder's own statements against SQLite.

    D1 and SQLite both take `?` placeholders, which is what lets the production write
    path be exercised here without a network or a token.
    """
    for row in rows:
        for statement in seed_module.statements_for(row, SEEDED_AT):
            connection.execute(statement.sql, statement.params)
    connection.commit()


def stored_hashes(
    connection: sqlite3.Connection,
) -> dict[str, seed_module.StoredHashes]:
    """The baseline, read back the way `read_stored_hashes` reads it from D1.

    `source_hash` is passed through as-is rather than coerced: NULL is a meaningful
    third state (no baseline recorded — a row written before migration 0003), and
    `str(None)` would turn it into the string "None", which compares unequal to every
    real hash and would report the card as an official update.
    """
    return {
        str(r[0]): seed_module.StoredHashes(
            content=str(r[1]),
            qa=str(r[2]),
            source=None if r[3] is None else str(r[3]),
            image_key=None if r[4] is None else str(r[4]),
        )
        for r in connection.execute(
            "SELECT id, content_hash, qa_hash, source_hash, image_key FROM cards"
        )
    }


class TestSchema:
    def test_generated_ddl_executes(self, db):
        tables = {
            r[0]
            for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"cards", "card_colors", "card_tags", "card_sets", "cards_fts"} <= tables

    def test_junction_filter_uses_an_index(self, db):
        """The whole point of the junction tables (ADR 0004).

        A JSON column filtered with LIKE cannot use an index — that is what made v1
        read 882 rows per query on a 2,448-row table. If this ever degrades to a SCAN,
        the redesign has silently lost its reason to exist.
        """
        plan = db.execute(
            "EXPLAIN QUERY PLAN "
            "SELECT c.id FROM cards c "
            "JOIN card_colors cc ON cc.card_id = c.id WHERE cc.color_code = 'blue'"
        ).fetchall()
        assert "SCAN" not in plan[0][3], plan

    def test_deleting_one_cards_junction_rows_uses_an_index(self, db):
        """The seeder's write path looks junction rows up by card_id, not by value.

        Caught on the first production seed, not predicted: with only the composite
        `(value, card_id)` key, `DELETE … WHERE card_id = ?` is a skip-scan over the
        whole table — `SEARCH … (ANY(color_code) AND card_id=?)`. That cost 12,515 rows
        read per card and 15.5M for a full reseed, three times the daily read budget,
        on a command that only needed 27,203 writes.

        The read path (`WHERE color_code = ?`) and the write path (`WHERE card_id = ?`)
        want opposite key orders, so both need an index.
        """
        for table in ("card_colors", "card_tags", "card_sets"):
            plan = db.execute(
                f"EXPLAIN QUERY PLAN DELETE FROM {table} WHERE card_id = '1'"
            ).fetchall()
            detail = " ".join(row[3] for row in plan)
            assert "ANY(" not in detail, f"{table} skip-scans: {detail}"
            assert "SCAN" not in detail, f"{table} scans: {detail}"

    def test_a_card_is_found_by_image_key_without_a_scan(self, db):
        """`image_key` is a card's URL from Phase 8 (ADR 0009 D6), so it is looked up.

        `/{locale}/card/{set}/{stem}` is `image_key` verbatim, which turns the column
        from something the frontend composes into an alternate key the Worker resolves
        a row by. Without the index that is a full table scan: ~2,463 rows read per card
        view against ~1-2, on a read tier the site has already breached once (F-014) —
        and card views are billable Worker invocations under D7, with 2,463 of them in a
        sitemap for crawlers to walk.
        """
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT id, payload FROM cards WHERE image_key = 'x'"
        ).fetchall()
        detail = " ".join(row[3] for row in plan)
        assert "SCAN" not in detail, detail
        assert "idx_cards_image_key" in detail, detail

    def test_two_cards_cannot_share_an_image_key(self, db, collection):
        """The index is UNIQUE, so a URL cannot resolve to two cards.

        `CardCollection._keys_unique` already refuses this at build time, and not
        hypothetically — v1's data has two genuine collisions (hBP03-044_SR and
        hBP03-055_SR, the F-006 reprints, where an hCO01 reprint reuses the original
        set's image filename). This states the same rule at the point of *lookup*, so a
        hand-run INSERT or a partially-applied seed cannot introduce an ambiguity the
        pipeline would have refused.

        The failure is the feature: a duplicate must stop the write rather than let two
        cards answer to one URL.
        """
        card = collection.cards[0]
        apply(db, [seed_module.to_row(card)])

        with pytest.raises(sqlite3.IntegrityError, match="image_key"):
            db.execute(
                "INSERT INTO cards (id, card_number, card_type_code, rarity_code, "
                "image_key, source_image_url, name_ja, payload, content_hash, qa_hash, "
                "seeded_at) SELECT '9999999', card_number, card_type_code, rarity_code, "
                "image_key, source_image_url, name_ja, payload, content_hash, qa_hash, "
                "seeded_at FROM cards WHERE id = ?",
                (card.id,),
            )

    def test_fts_rows_are_addressed_by_rowid(self, db, collection):
        """An FTS5 column cannot be indexed for lookup — only the rowid can.

        Deleting by an UNINDEXED `card_id` column scanned the whole FTS table: 2,448
        rows read per card, ~6M for a reseed. By rowid it reads zero. Measured on
        production, not predicted.

        This test pins the consequence: the seeder must never reintroduce a `card_id`
        column here, and every statement it emits for the FTS table must key on rowid.
        """
        assert "card_id" not in SCHEMA_SQL.read_text(encoding="utf-8").split(
            "CREATE VIRTUAL TABLE"
        )[1]

        row = seed_module.to_row(collection.cards[0])
        fts_statements = [
            s
            for s in seed_module.statements_for(row, SEEDED_AT)
            if "cards_fts" in s.sql
        ]
        assert fts_statements
        for statement in fts_statements:
            assert "rowid" in statement.sql, statement.sql

    def test_a_non_numeric_card_id_fails_loudly(self):
        """The FTS rowid *is* the card id, so a non-numeric id has to be caught.

        Falling back to an UNINDEXED column would work but cost a full scan per card —
        a read-budget problem that would surface months later as mysterious growth
        rather than as an error at the point the assumption broke.
        """
        with pytest.raises(seed_module.NonNumericCardId):
            seed_module.rowid_for("hBP01-001")

    def test_every_card_id_in_the_fixture_set_is_numeric(self, collection):
        for card in collection.cards:
            assert seed_module.rowid_for(card.id) == int(card.id)

    def test_a_multi_value_filter_returns_each_card_once(self, db, collection):
        """Pins the query form Phase 4 must use (ADR 0004).

        A *join* against a junction table returns one row per matching value, so
        `colors=blue,red` would return a two-colour card twice and corrupt the
        pagination count. The correlated `EXISTS` form returns one row per card.
        """
        apply(db, [seed_module.to_row(card) for card in collection.cards])

        joined = db.execute(
            "SELECT count(*) FROM cards c "
            "JOIN card_colors cc ON cc.card_id = c.id "
            "WHERE cc.color_code IN ('blue', 'red')"
        ).fetchone()[0]
        scoped = db.execute(
            "SELECT count(*) FROM cards c WHERE EXISTS "
            "(SELECT 1 FROM card_colors j WHERE j.card_id = c.id "
            "AND j.color_code IN ('blue', 'red'))"
        ).fetchone()[0]

        assert scoped <= joined

    def test_a_filtered_page_is_not_sorted_before_its_limit(self, db, collection):
        """The read-budget half of the junction design (#40).

        Returning each card once was never the whole requirement — the form also has to
        let `LIMIT` stop the scan. `id IN (SELECT card_id …)` does not: the id set drives
        the query, so every match is materialised and sorted in a temp b-tree before the
        limit applies, and a filter costs the same rows at `LIMIT 20` as at `LIMIT 200`.
        Measured on production, that was 4–8× more rows read than needed, growing with
        the match set — 3,885 rows for the top tag against 269 for the same filter as
        `EXISTS`.

        The discriminator is in the plan: a full `USE TEMP B-TREE FOR ORDER BY` sorts the
        whole match set, while `FOR LAST TERM OF ORDER BY` sorts only the `id` tiebreak
        within one card number. This asserts both halves — the driver is the ordered walk
        over `cards`, and the junction is probed through the `card_id` covering index
        that Phase 3 added for the seeder's deletes.
        """
        apply(db, [seed_module.to_row(card) for card in collection.cards])

        page = (
            "SELECT c.id FROM cards c WHERE EXISTS "
            "(SELECT 1 FROM card_colors j WHERE j.card_id = c.id "
            "AND j.color_code IN ('blue', 'red')) "
            "ORDER BY c.card_number, c.id LIMIT 50"
        )
        detail = " ".join(
            row[3] for row in db.execute(f"EXPLAIN QUERY PLAN {page}").fetchall()
        )

        assert "USE TEMP B-TREE FOR ORDER BY" not in detail, detail
        assert "idx_cards_card_number" in detail, detail
        assert "idx_card_colors_card_id" in detail, detail

    def test_fts_matches_a_cjk_substring(self, db):
        """findings F-013 — the bug this phase fixes.

        The default unicode61 tokenizer treats an unbroken CJK run as one token, so on
        the live v1 site `白上フブキ` returns 62 cards and `フブキ` returns zero. The
        site's default locale is `tc` and its source locale is `ja`.
        """
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text) VALUES (?, ?, ?)",
            (1, "hBP01-001", "白上フブキ"),
        )
        hits = db.execute(
            "SELECT count(*) FROM cards_fts WHERE cards_fts MATCH ?", ("フブキ",)
        ).fetchone()[0]
        assert hits == 1

    def test_the_oshi_stage_skill_is_searchable(self, collection):
        """A player searching a stage skill's name must find the oshi that carries it."""
        card = next(c for c in collection.cards if c.oshi_stage_skill is not None)
        text = seed_module.search_text(card)
        for translation in card.translations.values():
            if translation.oshi_stage_skill:
                assert translation.oshi_stage_skill.name in text
                assert translation.oshi_stage_skill.effect in text

    def test_trigram_cannot_match_under_three_characters(self, db):
        """Pins the limit the Phase 4 worker's LIKE fallback exists for.

        Trigram returns *no rows* rather than an error below 3 characters, which is the
        dangerous shape: a 2-character query silently looks like "no such card".
        """
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text) VALUES (?, ?, ?)",
            (1, "hBP01-001", "宝鐘マリン"),
        )
        assert (
            db.execute(
                "SELECT count(*) FROM cards_fts WHERE cards_fts MATCH ?", ("宝鐘",)
            ).fetchone()[0]
            == 0
        )
        # ...and the fallback the worker uses instead does find it.
        assert (
            db.execute(
                "SELECT count(*) FROM cards_fts WHERE text LIKE ?", ("%宝鐘%",)
            ).fetchone()[0]
            == 1
        )


    def test_a_ruling_does_not_rank_as_the_card_it_cites(self, db):
        """issue #67 — the reason `qa` is its own column.

        Q&A was concatenated into `text`, where it was 88% of the indexed volume. A card
        number quoted inside an answer therefore matched exactly as loudly as the card
        carrying that number: `hSD01` returned 65 cards of which only 39 were hSD01, the
        rest being cards whose FAQ merely cites `hSD01-001`.

        Both still match — a ruling is worth finding — but `bm25()` can only tell them
        apart because they are in different columns.
        """
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text, qa) VALUES (?, ?, ?, ?)",
            (1, "hBP07-068", "AZKi", "hSD01-001〈ときのそら〉について"),
        )
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text, qa) VALUES (?, ?, ?, ?)",
            (2, "hSD01-001", "hSD01-001 ときのそら", ""),
        )

        ranked = [
            row[0]
            for row in db.execute(
                "SELECT rowid FROM cards_fts WHERE cards_fts MATCH ? "
                "ORDER BY bm25(cards_fts, 2.0, 1.0, 0.1)",
                ("hSD01",),
            ).fetchall()
        ]
        # Both are found; the card itself leads, and the ruling that cites it follows.
        assert ranked == [2, 1], ranked

    def test_the_weights_are_what_order_the_results(self, db):
        """Why the weights are passed explicitly rather than left to `ORDER BY rank`.

        `rank` is `bm25()` with every column at 1.0, so the ordering is decided by term
        frequency alone — and a ruling that repeats a card number beats the one card
        actually numbered that. Inverting the weights inverts the answer, which is what
        makes this a test of the weights rather than of the data: a future change that
        drops them fails here instead of silently restoring #67.
        """
        # The citing card repeats the number in its rulings; the cited card says it once.
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text, qa) VALUES (?, ?, ?, ?)",
            (1, "hBP07-068", "AZKi", "hSD01-001 hSD01-001 hSD01-001"),
        )
        db.execute(
            "INSERT INTO cards_fts (rowid, card_number, text, qa) VALUES (?, ?, ?, ?)",
            (2, "hSD01-001", "hSD01-001 ときのそら", ""),
        )

        def ranked(weights: str) -> list[int]:
            return [
                row[0]
                for row in db.execute(
                    "SELECT rowid FROM cards_fts WHERE cards_fts MATCH ? "
                    f"ORDER BY bm25(cards_fts, {weights})",
                    ("hSD01",),
                ).fetchall()
            ]

        # Card text weighted above rulings: the card itself leads.
        assert ranked("2.0, 1.0, 0.1")[0] == 2
        # Rulings weighted above card text: the citing card leads. Same rows, same query,
        # opposite answer — so the ordering is the weights' doing.
        assert ranked("0.1, 0.1, 2.0")[0] == 1


class TestRowMapping:
    def test_every_fixture_card_round_trips(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)

        assert db.execute("SELECT count(*) FROM cards").fetchone()[0] == len(rows)

        for row in rows:
            payload, qa = db.execute(
                "SELECT payload, qa_payload FROM cards WHERE id = ?", (row.id,)
            ).fetchone()
            assert payload == row.payload
            assert qa == row.qa_payload
            # The payloads must survive as JSON, not just as bytes — the Worker parses
            # them at request time.
            json.loads(payload)
            json.loads(qa)

    def test_a_card_reassembles_from_its_row_alone(self, db, collection):
        """The Worker must rebuild a card without touching the junction tables.

        This is the property Phase 4 added `color_codes` and `card_sets` to the payload
        for. `localize()` reads both; they live in junction tables keyed for *filtering*
        (value first), so reading them back per card would mean an extra query per list
        page — the `enrichCardDataBatch` fan-out the payload design exists to delete.

        Asserted as an equality against `localize()` on the original card, so it fails
        if a future field is added to `Card` and reaches `LocalizedCard` without
        reaching the payload.
        """
        from holo_schema.enums import LOCALE_VALUES
        from holo_schema.localize import localize

        for card in collection.cards:
            row = seed_module.to_row(card)
            stored = dict(zip(seed_module.CARD_COLUMNS, row.columns))
            payload = json.loads(row.payload)

            rebuilt = {
                key: value
                for key, value in stored.items()
                if value is not None and key not in seed_module.DERIVED_COLUMNS
            }
            # The one JSON-array column; the Worker decodes it the same way.
            if rebuilt.get("baton_touch_types") is not None:
                rebuilt["baton_touch_types"] = json.loads(rebuilt["baton_touch_types"])
            rebuilt.update(payload)
            for locale, items in json.loads(row.qa_payload).items():
                rebuilt["translations"][locale]["qa_items"] = items

            from_row = CardCollection.model_validate(
                {"generated_at": SEEDED_AT, "cards": [rebuilt]}
            ).cards[0]

            for locale in LOCALE_VALUES:
                assert localize(from_row, locale) == localize(card, locale), (
                    f"card {card.id} does not survive the payload round trip in "
                    f"{locale} — a field reaches LocalizedCard but not the payload"
                )

    def test_name_ja_is_the_source_locale_name(self, db, collection):
        """The `name` filter's key.

        It is the ja name, not the requested locale's: 41% of characters have an
        inconsistent name in at least one locale, so a per-locale match splits a
        character across two filter entries (findings F-015).
        """
        from holo_schema.enums import SOURCE_LOCALE

        card = collection.cards[0]
        row = seed_module.to_row(card)
        index = seed_module.CARD_COLUMNS.index("name_ja")
        assert row.columns[index] == card.translations[SOURCE_LOCALE].name

        apply(db, [row])
        stored = db.execute(
            "SELECT name_ja FROM cards WHERE id = ?", (card.id,)
        ).fetchone()[0]
        assert stored == card.translations[SOURCE_LOCALE].name

    def test_qa_is_split_out_of_the_payload(self, db, collection):
        """Q&A is 53% of the translation bytes and the only part that churns.

        Keeping it in its own column is what stops a new FAQ entry rewriting a card's
        rules text, and what lets list endpoints avoid reading it at all.
        """
        card = next(
            c for c in collection.cards if any(t.qa_items for t in c.translations.values())
        )
        row = seed_module.to_row(card)
        assert "qa_items" not in row.payload
        assert json.loads(row.qa_payload)

    def test_integers_stay_integers(self, db, collection):
        """`hp` and `life` are INTEGER columns.

        D1's REST API binds native JSON types; passing "42" makes SQLite store text,
        which compares wrongly the first time anything sorts on it.
        """
        card = next(c for c in collection.cards if c.hp is not None)
        apply(db, [seed_module.to_row(card)])
        kind = db.execute(
            "SELECT typeof(hp) FROM cards WHERE id = ?", (card.id,)
        ).fetchone()[0]
        assert kind == "integer"

    def test_junction_rows_match_the_card(self, db, collection):
        card = next(c for c in collection.cards if c.color_codes)
        apply(db, [seed_module.to_row(card)])
        colours = {
            r[0]
            for r in db.execute(
                "SELECT color_code FROM card_colors WHERE card_id = ?", (card.id,)
            )
        }
        assert colours == set(card.color_codes)

    def test_a_dual_colour_card_stores_one_row_per_badge(self, db, collection):
        """The property that replaced the query-time expansion (ADR 0013).

        This test used to assert the opposite — that `blue_red` was stored as printed,
        one row, with a `blue` filter widened at query time to find it. Normalising at
        extraction deleted that machinery: two rows means the plain junction filter hits
        a dual-colour card under either of its colours, with nothing to expand.

        Asserted against the junction table rather than the model, because the row is
        what the filter reads and the two could disagree.
        """
        dual = [c for c in collection.cards if c.color_codes and len(c.color_codes) > 1]
        assert dual, "the fixture set should carry the dual-colour cards"

        apply(db, [seed_module.to_row(card) for card in dual])
        for card in dual:
            stored = {
                r[0]
                for r in db.execute(
                    "SELECT color_code FROM card_colors WHERE card_id = ?", (card.id,)
                )
            }
            assert stored == set(card.color_codes)

        # The retired codes must not survive anywhere — a stored `blue_red` would match
        # no filter at all now, which is a card silently missing from every colour.
        every = {r[0] for r in db.execute("SELECT DISTINCT color_code FROM card_colors")}
        assert not every & {"blue_red", "white_green"}


class TestDiff:
    def test_an_unchanged_build_writes_nothing(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        plan = seed_module.diff(rows, stored_hashes(db))
        assert plan.is_empty
        assert plan.unchanged == len(rows)
        assert plan.estimated_writes == 0

    def test_a_qa_edit_is_not_a_content_change(self, db, collection):
        """The distinction v1's status page renders, preserved."""
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        edited = collection.model_copy(deep=True)
        target = next(
            c for c in edited.cards if any(t.qa_items for t in c.translations.values())
        )
        locale = next(l for l, t in target.translations.items() if t.qa_items)
        target.translations[locale].qa_items[0].answer += " (edited)"

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in edited.cards], baseline
        )
        assert [r.id for r in plan.qa_updated] == [target.id]
        assert not plan.changed

    def test_a_text_edit_is_a_content_change(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        edited = collection.model_copy(deep=True)
        target = edited.cards[0]
        target.translations["ja"].name += "★"

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in edited.cards], baseline
        )
        assert [r.id for r in plan.changed] == [target.id]
        assert not plan.qa_updated

    def test_a_card_absent_from_the_build_is_reported_not_deleted(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        plan = seed_module.diff(rows[1:], stored_hashes(db))
        assert plan.missing_ids == [rows[0].id]
        # Reported only — deleting is gated behind --prune, because it is the one
        # irreversible thing seed can do.
        assert rows[0].id not in {r.id for r in plan.to_write}

    def test_a_renumbered_card_is_detected_as_an_identity_shift(self, db, collection):
        """The official site handing an existing id to a different card.

        Observed for real when the list inserted 36 hEB01 cards mid-sequence and shifted
        82 existing ids by +18 to +21: same card_number, same artwork, new `?id=`. The
        seeder saw it as `UNIQUE constraint failed: cards.image_key` 19 batches into a
        run, because the upsert keys `ON CONFLICT(id)` while `image_key` carries a unique
        index. Caught here instead, before the first write.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        # Card 0's artwork, arriving under card 1's id — the renumbering signature.
        shifted = collection.model_copy(deep=True)
        shifted.cards[0].id = rows[1].id

        plan = seed_module.diff(
            [seed_module.to_row(shifted.cards[0])], baseline
        )
        assert [s[0] for s in plan.identity_shifts] == [rows[1].id]
        _, was, now = plan.identity_shifts[0]
        assert was == rows[1].image_key
        assert now == rows[0].image_key

    def test_an_ordinary_edit_is_not_an_identity_shift(self, db, collection):
        """A card whose text moved keeps its id and its artwork, so it is just changed."""
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        edited = collection.model_copy(deep=True)
        edited.cards[0].translations["ja"].name += "★"

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in edited.cards], baseline
        )
        assert plan.identity_shifts == []
        assert [r.id for r in plan.changed] == [edited.cards[0].id]

    def test_a_renumbering_chain_writes_without_tripping_the_unique_index(
        self, db, collection
    ):
        """The regression test for the 2026-08-26 seed failure.

        Runs the seeder's own statements against the real schema — unique index and all —
        so a wrong order fails here exactly as it failed against D1, rather than being
        argued about. Card 0 takes card 1's id, card 1 takes card 2's, and so on: a chain,
        which is the shape the official site actually produced.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        # The whole set: the renumbered cards plus every untouched one, which is what a
        # real run looks like and keeps the collapsed-set gate quiet.
        #
        # A three-link chain, preserving the invariant that makes it orderable: every
        # stored id stays an incoming id. Cards 0 and 1 shift up one id each, and card 2
        # keeps id 0's slot while taking a brand-new key — the addition that opens the
        # chain, exactly as the 36 new hEB01 cards did.
        shifted = collection.model_copy(deep=True)
        shifted.cards[0].id = rows[1].id
        shifted.cards[1].id = rows[2].id
        shifted.cards[2].id = rows[0].id
        shifted.cards[2].image_key = "hEB01/hEB01-999_SR"

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in shifted.cards], baseline
        )
        assert seed_module.check_gates(plan, collection, 1, 0, prune=False) == []

        # The write itself — this is what raised `UNIQUE constraint failed` in production.
        apply(db, plan.to_write)

        stored = dict(db.execute("SELECT id, image_key FROM cards"))
        assert stored[rows[1].id] == rows[0].image_key
        assert stored[rows[2].id] == rows[1].image_key
        assert stored[rows[0].id] == "hEB01/hEB01-999_SR"

    def test_write_order_leaves_an_ordinary_run_alone(self, db, collection):
        """No renumbering means no reordering — 2,604 of 2,686 rows in the real event."""
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        plan = seed_module.diff(rows, stored_hashes(db))
        assert seed_module.write_order(rows, plan.stored_by_key) == list(rows)

    def test_reseeding_after_an_interrupted_run_resumes(self, db, collection):
        """The property that makes the in-database baseline worth its 2,448 reads.

        A hash file written after the last write would leave a crashed run's cards
        looking already-seeded. Here the baseline *is* the table, so whatever landed is
        what counts as done.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows[:10])  # a run that died a third of the way in
        plan = seed_module.diff(rows, stored_hashes(db))
        assert len(plan.new) == len(rows) - 10
        assert plan.unchanged == 10


class TestSourceDiff:
    """The source-side report (ADR 0009 D26).

    These cover the distinction the whole decision rests on: what *we* did to a row and
    what the *official site* did to the card are different events, and before D26 they
    shared one word. The first test is the one that motivated it.
    """

    def _reseed(self, db, collection, edit):
        """Seed, apply `edit` to a deep copy, and diff the result against the database."""
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        edited = collection.model_copy(deep=True)
        target = edit(edited)
        plan = seed_module.diff(
            [seed_module.to_row(card) for card in edited.cards], baseline
        )
        return plan, target

    def test_a_retranslation_is_not_a_source_change(self, db, collection):
        """The bug D26 exists to fix, in one assertion.

        Production reported `changed: 2463` after the translation rework while the
        official card list had published nothing. `changed` was right — every row really
        was rewritten — and it was the only number the page had, so the page said the
        official site had reissued the entire game.

        Here every non-JP locale moves and nothing else does: the write plan must still
        rewrite every card, and the source report must stay silent.
        """
        def retranslate(edited):
            for card in edited.cards:
                for locale, translation in card.translations.items():
                    if locale != SOURCE_LOCALE:
                        translation.name += " (v2)"
            return None

        plan, _ = self._reseed(db, collection, retranslate)

        assert len(plan.changed) == len(collection.cards)  # our database churned
        assert not plan.source_changed  # the game did not
        assert not plan.source_added
        assert not plan.faq_changed

    def test_a_japanese_edit_is_a_source_change(self, db, collection):
        """The official site errata'ing a card — the signal the page leads with."""
        def errata(edited):
            target = edited.cards[0]
            target.translations[SOURCE_LOCALE].name += "★"
            return target

        plan, target = self._reseed(db, collection, errata)

        assert [r.id for r in plan.source_changed] == [target.id]
        assert [r.id for r in plan.changed] == [target.id]

    def test_a_column_edit_is_a_source_change(self, db, collection):
        """`card_sets` is a column, not prose.

        The Selection Cup update moved it on ~660 cards. A source hash over JP *text*
        alone would have gone quiet on the largest official change the set has seen.
        """
        def reprint(edited):
            target = edited.cards[0]
            target.card_sets = [*target.card_sets, "【使用可能カード】セレクションカップ"]
            return target

        plan, target = self._reseed(db, collection, reprint)

        assert [r.id for r in plan.source_changed] == [target.id]

    def test_a_new_faq_is_reported_apart_from_the_card(self, db, collection):
        """Two facts about one card, and the page says both."""
        def add_faq(edited):
            target = next(
                c for c in edited.cards if any(t.qa_items for t in c.translations.values())
            )
            locale = next(l for l, t in target.translations.items() if t.qa_items)
            target.translations[locale].qa_items[0].answer += " (edited)"
            return target

        plan, target = self._reseed(db, collection, add_faq)

        assert [r.id for r in plan.faq_changed] == [target.id]
        assert not plan.source_changed  # the card itself is untouched

    def test_a_card_edited_and_re_faqd_lands_in_both_reports(self, db, collection):
        """The `elif` chain's blind spot, which is why the report sets are independent.

        The write plan puts this card in `changed` alone — correctly, since a changed
        card rewrites both payloads anyway. Reporting it only as `changed` is what made
        `counts.qa_updated` read 0 while the source was adding FAQs.
        """
        def both(edited):
            target = next(
                c for c in edited.cards if any(t.qa_items for t in c.translations.values())
            )
            locale = next(l for l, t in target.translations.items() if t.qa_items)
            target.translations[locale].qa_items[0].answer += " (edited)"
            target.translations[SOURCE_LOCALE].name += "★"
            return target

        plan, target = self._reseed(db, collection, both)

        assert [r.id for r in plan.changed] == [target.id]
        assert not plan.qa_updated  # the write plan sees one event
        assert [r.id for r in plan.source_changed] == [target.id]
        assert [r.id for r in plan.faq_changed] == [target.id]  # the report sees two

    def test_a_new_card_is_reported_as_added_not_edited(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows[1:])  # everything except the first card

        plan = seed_module.diff(rows, stored_hashes(db))

        assert [r.id for r in plan.source_added] == [rows[0].id]
        assert not plan.source_changed
        assert not plan.faq_changed

    def test_a_missing_baseline_is_unknown_not_changed(self, db, collection):
        """The first run after migration 0003, which every row is in at once.

        NULL means *no baseline recorded*, and reporting 2,463 official updates because
        we added a column would be a worse lie than the one D26 set out to fix. The card
        is queued for backfill instead, so the silence lasts exactly one run.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        db.execute("UPDATE cards SET source_hash = NULL")
        db.commit()

        plan = seed_module.diff(rows, stored_hashes(db))

        assert not plan.source_changed
        assert plan.unchanged == len(rows)
        assert len(plan.backfill) == len(rows)
        # Not "nothing to do" — the backfill is real work, and `is_empty` gating on
        # to_write alone would skip it and leave the NULLs forever.
        assert not plan.is_empty

    def test_the_backfill_writes_the_hash_without_touching_the_card(self, db, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        db.execute("UPDATE cards SET source_hash = NULL")
        db.commit()

        plan = seed_module.diff(rows, stored_hashes(db))
        for row in plan.backfill:
            statement = seed_module.backfill_statement(row)
            db.execute(statement.sql, statement.params)
        db.commit()

        # Every hash is now recorded, and the second run has nothing left to say.
        assert all(h.source is not None for h in stored_hashes(db).values())
        assert not seed_module.diff(rows, stored_hashes(db)).backfill

    def test_a_card_already_being_rewritten_is_not_double_written(self, db, collection):
        """A NULL baseline on a card the upsert is about to touch needs no UPDATE.

        The upsert writes `source_hash` itself, so queueing a backfill too would spend a
        second write on a row already in the batch.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        db.execute("UPDATE cards SET source_hash = NULL, content_hash = 'stale'")
        db.commit()

        plan = seed_module.diff(rows, stored_hashes(db))

        assert len(plan.changed) == len(rows)
        assert not plan.backfill

    def test_the_backfilled_hash_matches_what_a_fresh_seed_would_write(self, db, collection):
        """The backfill and the upsert must agree, or the next run reports a phantom edit.

        Two code paths write this column — `backfill_statement` and `statements_for` —
        and if they disagreed by so much as a key order, every backfilled card would look
        source-changed on the following run.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        from_upsert = {id_: h.source for id_, h in stored_hashes(db).items()}

        db.execute("UPDATE cards SET source_hash = NULL")
        db.commit()
        for row in rows:
            statement = seed_module.backfill_statement(row)
            db.execute(statement.sql, statement.params)
        db.commit()

        assert {id_: h.source for id_, h in stored_hashes(db).items()} == from_upsert

    def test_an_unmigrated_database_is_refused_before_any_write(self, db, collection):
        """Migration 0003 missing, caught by the one query that runs before the writes.

        Deliberately raised rather than degraded: a run that seeds without source tracking
        would report 0 official changes forever, which is indistinguishable from "the
        official site published nothing". The refusal names the file to apply.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        db.execute("ALTER TABLE cards DROP COLUMN source_hash")
        db.commit()

        class Unmigrated:
            """A `d1.query` that fails the way an unmigrated production database does."""

            def __call__(self, _http, _config, sql):
                try:
                    return [dict(zip([c[0] for c in cur.description], r))
                            for cur in [db.execute(sql)] for r in cur.fetchall()]
                except sqlite3.OperationalError as exc:
                    raise d1.D1Error(f"query failed: 7500: {exc}") from exc

        original = d1.query
        d1.query = Unmigrated()
        try:
            with pytest.raises(seed_module.MissingSourceHashColumn):
                seed_module.read_stored_hashes(None, None)
        finally:
            d1.query = original

    def test_an_unrelated_query_failure_is_not_mistaken_for_the_migration(self):
        """A missing token or a typo elsewhere must not print "apply migration 0003"."""
        original = d1.query

        def boom(_http, _config, _sql):
            raise d1.D1Error("query failed: 7403: Authentication error")

        d1.query = boom
        try:
            with pytest.raises(d1.D1Error) as caught:
                seed_module.read_stored_hashes(None, None)
            assert not isinstance(caught.value, seed_module.MissingSourceHashColumn)
        finally:
            d1.query = original


class TestEstimate:
    def test_counts_indexes_and_fts_not_just_rows(self, collection):
        """v1's estimator counted visible rows only, and was an order of magnitude out.

        An indexed column costs an extra written row per insert and FTS5 writes to its
        shadow tables; a gate that under-reports is worse than no gate, because it is
        trusted.
        """
        row = seed_module.to_row(collection.cards[0])
        junction_rows = sum(len(v) for v in row.junction_values.values())
        expected = (
            1
            + seed_module.CARD_INDEX_COUNT
            + junction_rows * seed_module.JUNCTION_WRITE_MULTIPLIER
            + seed_module.FTS_WRITE_MULTIPLIER
        )
        assert seed_module.estimate_writes([row]) == expected

    def test_a_full_reseed_fits_inside_the_daily_budget(self, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        per_card = seed_module.estimate_writes(rows) / len(rows)
        assert per_card * 2448 < d1.DAILY_WRITE_LIMIT


class TestGates:
    def _plan(self, collection):
        rows = [seed_module.to_row(card) for card in collection.cards]
        return seed_module.diff(rows, {}), rows

    def test_a_normal_run_is_not_refused(self, collection):
        plan, _ = self._plan(collection)
        assert seed_module.check_gates(plan, collection, 1, 0, prune=False) == []

    def test_a_collapsed_card_set_is_refused(self, collection):
        """The empty-or-partial-scrape signature.

        Not covered by --prune: a collapse this large means the *build* is wrong, so
        even writing the survivors would publish a broken dataset.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        stored = {
            row.id: seed_module.StoredHashes(
                content=row.content_hash, qa=row.qa_hash, source=row.source_hash
            )
            for row in rows
        }
        plan = seed_module.diff(rows[:5], stored)
        refusals = seed_module.check_gates(plan, collection, 1, 0, prune=False)
        assert any("smaller" in r.reason for r in refusals)

    def test_an_exhausted_write_budget_is_refused(self, collection):
        plan, _ = self._plan(collection)
        refusals = seed_module.check_gates(
            plan, collection, 1, d1.DAILY_WRITE_LIMIT - 1, prune=False
        )
        assert any("budget" in r.reason for r in refusals)

    def test_a_schema_version_mismatch_is_refused(self, collection):
        plan, _ = self._plan(collection)
        refusals = seed_module.check_gates(plan, collection, 999, 0, prune=False)
        assert any("schema version" in r.reason for r in refusals)

    def test_a_dropped_card_is_refused(self, collection):
        """A build that left cards out must not reach D1.

        `build --allow-unknown-enums` ships the cards that validate and records the ids
        it dropped. Seeding that artifact would publish a card set the official site
        disagrees with, announced by nothing but a build log — which is F-001's shape:
        two cards sat wrong in v1's live data from the day they shipped and were found
        by a hand-run census, not by the pipeline.

        No flag clears it, deliberately (D4). The fix is to add the mapping and rebuild.
        """
        plan, _ = self._plan(collection)
        short = collection.model_copy(update={"dropped": ["2480"]})
        refusals = seed_module.check_gates(plan, short, 1, 0, prune=False)
        assert any("dropped" in r.reason for r in refusals)
        assert any("mappings.py" in r.detail for r in refusals)

    def test_a_renumbered_chain_is_not_refused(self, db, collection):
        """Renumbering is ordinary now, and ordering handles it.

        It was fatal while decks referenced cards by the site's id — a reused id silently
        rewrote saved decks. ADR 0014 moved decks onto `image_key`, so what is left is the
        unique-index collision, which `write_order` resolves by writing the end of each
        chain first.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        # The real shape, and the invariant that makes it orderable: **every stored id is
        # still an incoming id**. The site added 36 ids on top and reassigned keys among
        # the existing ones, so no row is orphaned holding a key nobody frees.
        #
        # Here: card 0's key moves onto card 1's id, and card 0's own id is taken by a new
        # card. The chain opens on that addition.
        shifted = collection.model_copy(deep=True)
        shifted.cards[0].id = rows[1].id
        shifted.cards[1].id = rows[0].id
        shifted.cards[1].image_key = "hEB01/hEB01-999_SR"

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in shifted.cards], baseline
        )
        assert plan.identity_shifts  # still reported
        assert seed_module.check_gates(plan, collection, 1, 0, prune=False) == []

    def test_a_renumbering_cycle_is_refused(self, db, collection):
        """The one shape no write order can fix.

        A and B swap `image_key`s: whichever is written first collides with the other,
        which has not moved yet. Breaking it needs a temporary key, so the seeder refuses
        rather than improvising one.
        """
        rows = [seed_module.to_row(card) for card in collection.cards]
        apply(db, rows)
        baseline = stored_hashes(db)

        swapped = collection.model_copy(deep=True)
        swapped.cards[0].id, swapped.cards[1].id = rows[1].id, rows[0].id

        plan = seed_module.diff(
            [seed_module.to_row(card) for card in swapped.cards[:2]], baseline
        )
        refusals = seed_module.check_gates(plan, collection, 1, 0, prune=False)
        assert any("cycle" in r.reason for r in refusals)

    def test_unreadable_analytics_does_not_block_a_small_run(self, collection):
        """A missing analytics permission should not stop a legitimate seed.

        `writes_used=None` means we could not read today's usage; the run is allowed but
        the CLI says so. Only an estimate above the whole daily limit is refused.
        """
        plan, _ = self._plan(collection)
        assert seed_module.check_gates(plan, collection, 1, None, prune=False) == []


class TestFixturesSql:
    def test_it_loads_and_is_idempotent(self, db):
        """D12: a fresh clone must run with zero Cloudflare credentials."""
        script = FIXTURES_SQL.read_text(encoding="utf-8")
        db.executescript(script)
        first = db.execute("SELECT count(*) FROM cards").fetchone()[0]
        db.executescript(script)
        assert db.execute("SELECT count(*) FROM cards").fetchone()[0] == first
        assert first > 0

    def test_sql_escaping_round_trips(self, db, collection):
        """The fixture text carries the official site's raw HTML and 7 languages.

        `fixtures.sql` uses literals rather than bound parameters because it is a file,
        so this is the only thing standing between a stray apostrophe and a corrupt
        local dataset.
        """
        db.executescript(FIXTURES_SQL.read_text(encoding="utf-8"))
        for card in collection.cards:
            row = seed_module.to_row(card)
            payload, qa = db.execute(
                "SELECT payload, qa_payload FROM cards WHERE id = ?", (card.id,)
            ).fetchone()
            assert payload == row.payload
            assert qa == row.qa_payload


class TestBatching:
    def test_a_card_is_never_split_across_batches(self, collection):
        """D1 batches are atomic, so a whole group in one batch means a card is either
        fully written or not written at all."""
        groups = [
            seed_module.statements_for(seed_module.to_row(card), SEEDED_AT)
            for card in collection.cards
        ]
        batches = d1.pack_groups(groups, size=10)
        flat = [statement for batch in batches for statement in batch]
        assert len(flat) == sum(len(g) for g in groups)

        # Every card's statements land contiguously inside exactly one batch.
        for group in groups:
            assert any(
                all(statement in batch for statement in group) for batch in batches
            )

    def test_params_are_bound_never_interpolated(self, collection):
        """The reason the seeder does not generate SQL text (ADR 0004).

        Card data carries the official site's raw HTML; hand-escaping it at each call
        site is where a quoting bug becomes silent data corruption.
        """
        row = seed_module.to_row(collection.cards[0])
        for statement in seed_module.statements_for(row, SEEDED_AT):
            assert "'" not in statement.sql or statement.sql.count("'") % 2 == 0
            payload = statement.as_payload()
            assert payload["params"] == list(statement.params)


class TestFormerSpellings:
    """#106: a corrected name is still found by its old spelling, which is never shown.

    The fixture hSD01-016, 春先のどか, was `Harukawa Nodoka` until its reading was corrected.
    """

    FORMER = "Harukawa Nodoka"

    @pytest.fixture()
    def card(self, collection):
        return next(c for c in collection.cards if c.card_number == "hSD01-016")

    def test_the_old_spelling_finds_exactly_that_card(self, db, collection, card):
        apply(db, [seed_module.to_row(c) for c in collection.cards])

        found = db.execute(
            "SELECT rowid FROM cards_fts WHERE cards_fts MATCH ?", (f'"{self.FORMER}"',)
        ).fetchall()

        assert found == [(int(card.id),)]

    def test_it_reaches_the_search_text_and_nothing_else(self, card):
        """Everything the API can serve comes from `columns`, the payloads or a junction."""
        row = seed_module.to_row(card)

        assert self.FORMER in row.search_text
        served = json.dumps(
            [row.columns, row.payload, row.qa_payload, row.junction_values, row.qa_text],
            ensure_ascii=False,
        )
        assert self.FORMER not in served

    def test_the_build_artifacts_never_carry_one(self, collection):
        artifacts = [
            build_module.filter_options(collection, locale) for locale in LOCALE_VALUES
        ]
        artifacts.append(build_module.card_urls(collection))

        text = json.dumps(artifacts, ensure_ascii=False)

        assert "Harusaki Nodoka" in text
        for spellings in former_spellings().values():
            assert not [spelling for spelling in spellings if spelling in text]

    def test_editing_the_list_rewrites_that_card(self, card):
        """No other hash covers the search text, so without this an edit is never written."""
        before = seed_module.to_row(card, ("Old",))
        after = seed_module.to_row(card, ("Old", "Older"))

        assert before.content_hash != after.content_hash
        # Not an official change, and not a FAQ one: /status must not report either.
        assert before.source_hash == after.source_hash
        assert before.qa_hash == after.qa_hash

    def test_a_card_without_one_keeps_the_hash_it_already_has(self, card):
        """Pinned to the formula, or adding this feature would rewrite the whole table."""
        row = seed_module.to_row(card, ())
        content = seed_module._canonical([list(row.columns), row.payload])

        assert row.content_hash == hashlib.sha256(content.encode()).hexdigest()
