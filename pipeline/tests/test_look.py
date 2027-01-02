"""Newest set, copy limits, colours, soft copies and the update history (ADR 0017)."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from PIL import Image

from holo_data import depth, paths, publish, spotlight, tints, updates
from holo_data.translate import units
from holo_schema import Card, CardCollection, CardUpdate, UpdateLog


def card(key: str, id: int = 1, rarity: str = "C", extra: str | None = None, sets=("Product",)):
    ja = {"name": "x", **({"extra": extra} if extra else {})}
    return Card.model_validate(
        {
            "id": str(id),
            "card_number": key.split("/")[1].split("_")[0],
            "card_type_code": "character",
            "rarity_code": rarity,
            "image_key": key,
            "source_image_url": "https://example.test/x.png",
            "card_sets": list(sets),
            "translations": {locale: ja for locale in ("ja", "en", "tc", "id", "ko", "th", "es")},
        }
    )


def a_set(code: str, first_id: int, size: int = 60, **kwargs) -> list[Card]:
    return [card(f"{code}/{code}-{n:03d}_C", first_id + n, **kwargs) for n in range(size)]


@pytest.fixture
def folders(tmp_path, monkeypatch):
    for name in ("BUILD_DIR", "IMAGES_DIR", "WEBP_DIR", "SOFT_DIR", "DEPTH_DIR", "CONTENT_DIR",
                 "DEPTH_APPROVED_DIR", "PNG_DIR", "DATA_DIR", "LOCALES_DIR"):
        monkeypatch.setattr(paths, name, tmp_path / name.lower())
        (tmp_path / name.lower()).mkdir()
    return tmp_path


class TestNewestSet:
    def test_is_the_large_set_numbered_last(self):
        cards = [*a_set("hBP09", 100), *a_set("hBP10", 300), *a_set("hSD21", 900, size=8)]
        assert spotlight.newest_set(cards)[0] == "hBP10"

    def test_one_reused_id_does_not_decide_it(self):
        # The site has handed old ids to new cards, and new ids to old ones (#83).
        old = a_set("hBP09", 100)
        old[0] = card("hBP09/hBP09-000_C", 99_999)
        assert spotlight.newest_set([*old, *a_set("hBP10", 300)])[0] == "hBP10"

    def test_promos_are_never_the_newest_set(self):
        assert spotlight.newest_set([*a_set("hBP09", 1), *a_set("hPR", 500)])[0] == "hBP09"

    def test_there_may_be_none(self):
        assert spotlight.featured(a_set("hSD21", 1, size=8)) is None

    def test_the_row_starts_with_the_rarest(self):
        group = [
            *a_set("hBP10", 1),
            card("hBP10/hBP10-070_UR", 70, "UR"),
            card("hBP10/hBP10-071_SEC", 71, "SEC"),
            card("hBP10/hBP10-072_R", 72, "R"),
        ]
        assert spotlight.row_of(group) == [
            "hBP10/hBP10-071_SEC", "hBP10/hBP10-070_UR", "hBP10/hBP10-072_R",
        ]

    def test_a_set_with_no_rare_cards_yet_still_has_a_row(self):
        assert len(spotlight.row_of(a_set("hBP11", 1))) == spotlight.ROW_LIMIT

    def test_its_name_is_the_product_not_an_event(self):
        group = a_set("hBP10", 1, sets=("【使用可能カード】セレクションカップ", "ブースターパック グローリー・エコー"))
        found = spotlight.featured(group)
        assert found.name["ja"] == "ブースターパック グローリー・エコー"
        assert found.name["en"] == "Booster Pack Glory Echo"

    def test_an_unnamed_product_keeps_its_japanese_name(self):
        found = spotlight.featured(a_set("hBP99", 1, sets=("ブースターパック 新商品",)))
        assert found.name == {"ja": "ブースターパック 新商品"}


class TestSetNamesAreTranslated:
    def test_a_product_the_glossary_lacks_is_in_the_export(self):
        found = units.collect([{"card_sets": ["ブースターパック 新商品", "【使用可能カード】大会"]}])
        assert [u.value for u in found.values() if u.kind == "set_name"] == ["ブースターパック 新商品"]

    def test_one_a_person_named_is_not(self):
        assert units.collect([{"card_sets": ["ブースターパック グローリー・エコー"]}]) == {}


class TestCopyLimits:
    def test_no_limit_is_read_from_the_japanese(self):
        cards = [card("hBP01/hBP01-001_C", extra=spotlight.NO_LIMIT), card("hBP01/hBP01-002_C", 2)]
        assert spotlight.copy_limits(cards, {}) == {"hBP01-001": 0}

    def test_the_listed_ones_are_the_official_ones(self):
        raw = json.loads(paths.copy_limits_json().read_text("utf-8"))
        assert spotlight.load_listed_limits() == {"hBP01-030": 1, "hBP07-101": 1}
        assert raw["source"].startswith("https://hololive-official-cardgame.com/")


class TestTints:
    def solid(self, *colours):
        image = Image.new("RGB", (400, 559))
        step = 400 // len(colours)
        for i, colour in enumerate(colours):
            image.paste(colour, (i * step, 0, 400, 559))
        return image

    def test_finds_both_colours(self):
        hue, chroma, hue2, _ = tints.tint_of(self.solid("#d02030", "#2040d0"))
        red, blue = sorted((hue, hue2))
        assert 15 <= red <= 35 and 255 <= blue <= 275
        assert chroma > 150

    def test_one_colour_gets_a_neighbour_rather_than_an_accident(self):
        hue, _, hue2, _ = tints.tint_of(self.solid("#d02030"))
        assert hue2 == (hue + 40) % 360

    def test_black_and_white_art_is_neutral(self):
        assert tints.tint_of(self.solid("#777777"))[1] < 10


class TestSave:
    def test_a_card_with_no_image_does_not_stop_the_others(self, folders):
        cards = a_set("hBP10", 1)
        source = paths.webp_path_for_key(cards[0].image_key)
        source.parent.mkdir(parents=True)
        Image.new("RGB", (400, 559), "#d02030").save(source)
        report = spotlight.save(CardCollection(generated_at="t", cards=cards))
        assert (report.tints, len(report.no_image)) == (1, 59)
        assert report.soft == 1 and spotlight.soft_path(cards[0].image_key).exists()
        assert spotlight.load().featured.code == "hBP10"

        again = spotlight.save(CardCollection(generated_at="t", cards=cards))
        assert (again.tints, again.new_tints, again.soft) == (1, 0, 0)

    def test_a_soft_copy_is_clear_at_its_edge(self, folders):
        source = folders / "a.webp"
        Image.new("RGB", (400, 559), "#ffffff").save(source)
        target = folders / "soft.webp"
        spotlight.make_soft(source, target)
        with Image.open(target) as soft:
            assert soft.size == (320, 447)
            assert soft.getpixel((0, 0))[3] == 0
            middle = soft.getpixel((160, 223))
            assert middle[3] == 255 and min(middle[:3]) > 245


class TestDepth:
    def test_only_approved_cards_are_published(self, folders, monkeypatch):
        cards = a_set("hBP10", 1)
        paths.depth_approved_json().write_text('{"cards": {}}')
        depth.approve({cards[0].image_key: 58, "gone/gone-001_OUR": 55}, date(2027, 1, 3))
        spotlight.save(CardCollection(generated_at="t", cards=cards))
        look = spotlight.load()
        assert look.depth == {cards[0].image_key: 58}
        # Approved, but made on another computer and never published.
        assert spotlight.incomplete_depth(look, []) == [cards[0].image_key]
        remote = [f"depth/{cards[0].image_key}_{layer}.webp" for layer in "bf"]
        assert spotlight.incomplete_depth(look, remote) == []

    def test_every_committed_approval_names_a_real_card(self):
        urls = json.loads(paths.card_urls_json().read_text("utf-8"))
        assert set(spotlight.approved_depth()) <= {u["image_key"] for u in urls}


class TestUpdates:
    def test_a_second_run_on_one_day_joins_the_first(self):
        day = date(2027, 1, 3)
        log = updates.record(UpdateLog(), updates.entry(day, 10, added=["hBP10/a", "hPR/b"]))
        log = updates.record(log, updates.entry(day, 11, added=["hBP10/c"], qa=["hPR/b"]))
        assert len(log.updates) == 1
        only = log.updates[0]
        assert (only.total, only.added, only.qa, only.sets) == (11, 3, 1, ["hBP10", "hPR"])

    def test_a_run_that_changed_nothing_is_not_news(self):
        log = UpdateLog()
        assert updates.record(log, updates.entry(date(2027, 1, 3), 10)) is log

    def test_it_reads_the_source_side_of_a_seed(self):
        # A re-translation touches every row and is not an update to a player (D26).
        rows = [SimpleNamespace(id="1")]
        plan = SimpleNamespace(
            incoming_count=1, source_added=[], source_changed=[], faq_changed=rows, changed=rows
        )
        found = updates.from_plan(
            plan, [card("hBP10/hBP10-001_C")], datetime(2027, 1, 3, tzinfo=timezone.utc)
        )
        assert (found.changed, found.qa, found.qa_keys) == (0, 1, ["hBP10/hBP10-001_C"])

    def test_the_file_reads_back(self, folders):
        log = UpdateLog(updates=[CardUpdate(date="2027-01-03", total=5, added=1, added_keys=["a/b"])])
        updates.save(log)
        assert updates.load() == log

    def test_the_committed_history_is_valid(self):
        log = updates.load()
        assert log.updates[-1].date == date(2026, 8, 19)
        for update in log.updates:
            assert update.added == len(update.added_keys)


def test_publish_uploads_the_look_when_it_exists(folders, monkeypatch):
    """And says nothing when it does not: an older working directory has none of it."""
    cards = a_set("hBP10", 1, size=50)
    for c in cards:
        path = paths.webp_path_for_key(c.image_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 56), "#d02030").save(path)
    collection = CardCollection(generated_at="t", cards=cards)
    paths.cards_json().write_text(json.dumps(collection.model_dump(mode="json", exclude_none=True)))
    monkeypatch.setattr(publish.r2, "list_objects", lambda *_: {})
    monkeypatch.setattr(publish, "check_archived", lambda: None)
    config = SimpleNamespace(images_bucket="i", artifacts_bucket="a")

    plan = publish.build_plan(None, config)
    assert plan.look_images == []

    spotlight.save(collection)
    plan = publish.build_plan(None, config)
    assert len(plan.look_images) == spotlight.ROW_LIMIT
    assert {"spotlight.json", "card-tints.json"} <= {i.key for i in plan.artifact_uploads}
    assert all(k.startswith("soft/") for k in plan.look_images)
