"""Rules notices — the non-card entries the official site publishes into its card list.

Every case here is behaviour the 2,464-card refresh actually exercised. Id 2459
(デッキ構築ルール) is a Selection Cup format-legality notice: no card number, no rarity,
and the bare `サポート` card type. It failed `build` loudly on first contact, which is
the contract working; these tests pin the resolution so it stays working.

See `holo_schema.notice` for why a notice is not a `Card`, and docs/archive/findings.md F-020.
"""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from holo_schema import Card, Notice, NoticeCollection
from holo_schema.enums import (
    MAIN_CARD_TYPES,
    NON_CARD_TYPES,
    OSHI_CARD_TYPES,
    YELL_CARD_TYPES,
)
from holo_data import build as build_module
from holo_data import notices as archive
from holo_data import cli, paths, publish, transform
from holo_data.scrape import card_list
from holo_data.scrape import report as scrape_report
from holo_data.scrape.report import ScrapeReport, record_pages
from holo_data.transform import is_notice, to_card, to_notice
from holo_data.translate.cache import TranslationCache
from holo_data.translate.cache_v2 import TranslationCacheV2
from holo_data.translate.units import Unit


# The real shape id 2459 arrives in, reduced to what the transform reads.
NOTICE_SOURCE = {
    "id": "2459",
    "name": "デッキ構築ルール",
    "image_url": (
        "https://hololive-official-cardgame.com/wp-content/images/cardlist/"
        "sele08/sele08_teaching.png"
    ),
    "image_filename": "sele08_teaching.png",
    "info": {
        "カードタイプ": "サポート",
        "能力テキスト": "※本説明用カードはデッキ登録できません。",
        # The site renders a missing number as the literal string "null".
        "カードナンバー": "null",
    },
    "card_set": {"value": ["【使用可能カード】セレクションカップ"]},
}


class TestClassification:
    def test_bare_support_type_becomes_a_rules_notice(self):
        """`サポート` with no subtype is the notice signature.

        No printed card has ever used the bare type — every real support card carries a
        subtype (`サポート・イベント`, `サポート・ツール`, …).
        """
        entry = to_card(NOTICE_SOURCE)
        assert entry["card_type_code"] == "rulesNotice"
        assert is_notice(entry)

    def test_a_real_card_is_not_a_notice(self):
        entry = to_card({"id": "1", "info": {"カードタイプ": "ホロメン"}})
        assert entry["card_type_code"] == "character"
        assert not is_notice(entry)

    def test_literal_null_card_number_is_dropped(self):
        """Storing the string "null" would put it in an indexed column and the FTS
        index, where it would match a search for the word."""
        entry = to_card(NOTICE_SOURCE)
        assert "card_number" not in entry


class TestNoticeIsNotACard:
    def test_card_rejects_a_notice_type(self):
        """The split is enforced at the contract, not only by the caller.

        If a notice ever reached `Card`, it would be stored as a card row with a
        fabricated number and rarity — the silent lie the separate model prevents.
        """
        entry = to_card(NOTICE_SOURCE)
        entry["card_number"] = "hXX-001"
        entry["rarity_code"] = "C"
        with pytest.raises(ValidationError, match="not a card"):
            Card.model_validate(entry)

    def test_card_number_and_rarity_stay_required_for_cards(self):
        """The notice must not have loosened the contract for real cards.

        A scraper regression that stopped parsing rarity across hundreds of cards has to
        keep failing loudly — that is the invariant option C was chosen to protect.
        """
        entry = to_card({"id": "1", "info": {"カードタイプ": "ホロメン"}})
        entry.update(
            image_key="x/y", source_image_url="http://x", card_sets=["s"]
        )
        with pytest.raises(ValidationError):
            Card.model_validate(entry)

    def test_no_deck_section_can_hold_a_notice(self):
        """Structural, not a consumer-side filter (Phase 5's F-019 lesson)."""
        for section in (OSHI_CARD_TYPES, MAIN_CARD_TYPES, YELL_CARD_TYPES):
            for non_card in NON_CARD_TYPES:
                assert non_card not in section


class TestProjection:
    def test_ability_text_becomes_the_body(self):
        entry = to_card(NOTICE_SOURCE)
        notice = Notice.model_validate(to_notice(entry))
        assert notice.translations["ja"].name == "デッキ構築ルール"
        assert "デッキ登録できません" in notice.translations["ja"].body

    def test_card_only_fields_are_dropped_not_nulled(self):
        entry = to_card(NOTICE_SOURCE)
        projected = to_notice(entry)
        for field in ("card_number", "rarity_code", "card_type_code", "hp"):
            assert field not in projected

    def test_card_sets_is_kept(self):
        """The shared vocabulary is the join: this value is what the same update added
        to ~660 existing cards, and the notice is what explains it."""
        notice = Notice.model_validate(to_notice(to_card(NOTICE_SOURCE)))
        assert notice.card_sets == ["【使用可能カード】セレクションカップ"]

    def test_source_locale_is_required(self):
        with pytest.raises(ValidationError, match="source locale"):
            Notice.model_validate(
                {
                    "id": "1",
                    "image_key": "x/y",
                    "source_image_url": "http://x",
                    "translations": {"en": {"name": "x"}},
                }
            )


class TestBuildSplit:
    def test_notices_are_split_out_and_not_counted_as_cards(self):
        card = to_card(
            {
                "id": "1",
                "name": "テスト",
                "image_url": (
                    "https://hololive-official-cardgame.com/wp-content/images/"
                    "cardlist/hBP01/hBP01-001_C.png"
                ),
                "image_filename": "hBP01-001_C.png",
                "info": {
                    "カードタイプ": "ホロメン",
                    "レアリティ": "C",
                    "カードナンバー": "hBP01-001",
                },
                "card_set": {"value": ["テストセット"]},
            }
        )
        notice = to_card(NOTICE_SOURCE)

        collection, notices, report = build_module.build(
            [card, notice], TranslationCache(), []
        )

        assert collection is not None and notices is not None
        assert report.total == 1, "the notice must not inflate the card count"
        assert report.notice_count == 1
        assert [c.id for c in collection.cards] == ["1"]
        assert [n.id for n in notices.notices] == ["2459"]

    def test_a_build_with_no_notices_still_produces_a_collection(self):
        """`notices.json` is always written, so a consumer can tell "none" from
        "missing" without treating a 404 as success."""
        card = to_card(
            {
                "id": "1",
                "name": "テスト",
                "image_url": (
                    "https://hololive-official-cardgame.com/wp-content/images/"
                    "cardlist/hBP01/hBP01-001_C.png"
                ),
                "image_filename": "hBP01-001_C.png",
                "info": {
                    "カードタイプ": "ホロメン",
                    "レアリティ": "C",
                    "カードナンバー": "hBP01-001",
                },
                "card_set": {"value": ["テストセット"]},
            }
        )
        _, notices, report = build_module.build([card], TranslationCache(), [])
        assert notices is not None and notices.notices == []
        assert report.notice_count == 0


class TestNoticeCollection:
    def test_duplicate_ids_are_rejected(self):
        entry = to_notice(to_card(NOTICE_SOURCE))
        with pytest.raises(ValidationError, match="duplicate notice id"):
            NoticeCollection(generated_at="2026-07-28T00:00:00Z", notices=[entry, entry])


# --- What is a notice, what is a card, and what is neither (ADR 0015) ---------


def card_source(card_id: str = "1", number: str | None = "hBP01-001", **info) -> dict:
    stem = f"hBP01-{int(card_id):03d}_C"
    return {
        "id": card_id,
        "name": "テスト",
        "image_url": (
            "https://hololive-official-cardgame.com/wp-content/images/cardlist/"
            f"hBP01/{stem}.png"
        ),
        "image_filename": f"{stem}.png",
        "info": {
            "カードタイプ": "ホロメン",
            "レアリティ": "C",
            **({"カードナンバー": number} if number else {}),
            **info,
        },
        "card_set": {"value": ["テストセット"]},
    }


def notice_source(notice_id="2459", stem="sele08", body="※本文", **extra) -> dict:
    return {
        **NOTICE_SOURCE,
        "id": notice_id,
        "image_url": NOTICE_SOURCE["image_url"].replace("sele08", stem),
        "image_filename": f"{stem}_teaching.png",
        "info": {**NOTICE_SOURCE["info"], "能力テキスト": body},
        **extra,
    }


def run_build(*sources, **kwargs):
    return build_module.build(
        [to_card(source) for source in sources], TranslationCache(), [], **kwargs
    )


class TestSetAside:
    def new_format(self) -> dict:
        """No number, and a type the site has never printed."""
        source = notice_source("9999", "event01")
        source["info"]["カードタイプ"] = "お知らせ"
        return source

    def test_an_unknown_entry_without_a_number_is_set_aside_and_the_cards_build(self):
        collection, notices, report = run_build(
            card_source(), notice_source(), self.new_format()
        )
        assert [c.id for c in collection.cards] == ["1"]
        assert [n.id for n in notices.notices] == ["2459"]
        assert [entry["id"] for entry in report.set_aside] == ["9999"]
        assert report.total == 1

    def test_a_missing_type_is_set_aside_too(self):
        source = self.new_format()
        del source["info"]["カードタイプ"]
        _, _, report = run_build(card_source(), source)
        assert len(report.set_aside) == 1

    def test_an_unknown_entry_with_a_number_still_stops_the_build(self):
        source = card_source("2", "hBP01-002")
        source["info"]["カードタイプ"] = "新タイプ"
        collection, _, report = run_build(card_source(), source)
        assert collection is None
        assert report.set_aside == []

    def test_a_notice_type_with_a_number_stops_the_build(self):
        """It used to be read as a notice, which dropped the number without a word."""
        source = notice_source()
        source["info"]["カードナンバー"] = "hBP01-003"
        collection, _, report = run_build(card_source(), source)
        assert collection is None
        assert any("not a card" in m or "Field required" in m for m in report.errors)

    def test_a_published_card_that_lost_its_number_stops_the_build(self):
        """A markup change that broke number parsing would otherwise set every card aside
        and build an almost empty set."""
        known = frozenset({"hBP01/hBP01-001_C"})
        collection, _, report = run_build(
            card_source(number=None), known_card_keys=known
        )
        assert collection is None
        assert report.set_aside == []

    def test_a_page_that_did_not_load_stops_the_build(self):
        collection, _, report = run_build(card_source(), {"id": "5", "image_url": None})
        assert collection is None
        assert report.set_aside == []


# --- The archive ---------------------------------------------------------------


def listed(notice_id="2459", stem="sele08", body="※本文") -> Notice:
    return Notice.model_validate(to_notice(to_card(notice_source(notice_id, stem, body))))


def scrape(day: str, listed_count: int = 10, **over) -> ScrapeReport:
    """A complete read of the official list, unless told otherwise."""
    return ScrapeReport(
        **{
            "listed_at": f"{day}T03:00:00Z",
            "listed": listed_count,
            "stated_total": listed_count,
            "fetched": listed_count,
            **over,
        }
    )


class TestArchive:
    def first(self):
        return archive.sync([], [listed()], scrape("2026-07-28"))

    def test_a_new_notice_is_recorded_with_its_dates(self):
        report = self.first()
        (record,) = report.archive
        assert report.added == [record.key] == ["sele08_teaching"]
        assert (str(record.first_seen), str(record.last_seen)) == ("2026-07-28",) * 2
        assert record.event_names["en"] == "Selection Cup"
        assert record.event_names["ja"] == "セレクションカップ"

    def test_building_twice_changes_nothing(self):
        once = self.first().archive
        again = archive.sync(once, [listed()], scrape("2026-07-28"))
        assert again.archive == once and not again.added

    def test_a_notice_gone_from_a_complete_scrape_is_ended_and_kept(self):
        report = archive.sync(self.first().archive, [], scrape("2026-08-19"))
        (record,) = report.archive
        assert str(record.last_seen) == "2026-07-28"
        assert str(record.ended_on) == "2026-08-19"
        assert report.current == [] and report.past == [record]

    def test_a_notice_that_returns_is_current_again(self):
        ended = archive.sync(self.first().archive, [], scrape("2026-08-19")).archive
        report = archive.sync(ended, [listed()], scrape("2026-09-01"))
        (record,) = report.archive
        assert report.returned == [record.key]
        assert record.ended_on is None
        assert (str(record.first_seen), str(record.last_seen)) == (
            "2026-07-28",
            "2026-09-01",
        )

    def test_a_renumbered_notice_is_the_same_notice(self):
        report = archive.sync(
            self.first().archive, [listed("2477")], scrape("2026-08-26")
        )
        (record,) = report.archive
        assert record.official_ids == ["2477"]
        assert [n.id for n in report.current] == ["2477"]

    def test_an_id_reused_for_a_new_notice_does_not_overwrite_the_old_one(self):
        report = archive.sync(
            self.first().archive,
            [listed("2459", "sele09", "※新しい本文")],
            scrape("2026-09-18"),
        )
        assert len(report.archive) == 2
        assert [n.key for n in report.past] == ["sele08_teaching"]

    def test_new_rules_behind_an_old_picture_keep_both(self):
        report = archive.sync(
            self.first().archive, [listed(body="※改定")], scrape("2026-08-01")
        )
        assert {n.key for n in report.archive} == {"sele08_teaching", "sele08_teaching-2"}
        assert report.past[0].translations["ja"].body == "※本文"

    def test_two_official_entries_are_two_current_notices(self):
        """`notices` is counted against the official list, so even identical entries
        must not be merged."""
        report = archive.sync(
            [], [listed("1"), listed("2"), listed("3", "sele09")], scrape("2026-09-18")
        )
        assert [n.id for n in report.current] == ["1", "2", "3"]
        assert len(report.archive) == 2

    @pytest.mark.parametrize(
        "evidence",
        [
            None,
            scrape("2026-08-19", 0),
            scrape("2026-08-19", failed_pages=[7]),
            scrape("2026-08-19", stated_total=11),
            scrape("2026-08-19", stated_total=None),
            scrape("2026-08-19", fetched=9),
            scrape("2026-08-19", unread=["8"]),
            scrape("2026-08-19", fetched=None),
        ],
        ids=[
            "no record", "empty", "failed page", "short list", "no total",
            "skipped page", "unread page", "not fetched",
        ],
    )
    def test_an_empty_partial_or_failed_scrape_ends_nothing(self, evidence):
        before = self.first().archive
        report = archive.sync(before, [], evidence)
        assert report.ended == [] and report.kept == ["sele08_teaching"]
        assert report.archive == before
        assert [n.id for n in report.current] == ["2459"], "still served as current"
        assert report.held_because

    @pytest.mark.parametrize("why", [{"set_aside": 1}, {"build_ok": False}])
    def test_a_doubtful_build_ends_nothing(self, why):
        report = archive.sync(self.first().archive, [], scrape("2026-08-19"), **why)
        assert report.ended == [] and report.kept

    def test_rebuilding_an_old_scrape_does_not_rewrite_history(self):
        ended = archive.sync(self.first().archive, [], scrape("2026-08-19")).archive
        report = archive.sync(ended, [listed()], scrape("2026-07-28"))
        assert report.archive == ended

    def test_a_correction_reaches_an_ended_notice(self):
        ended = archive.sync(self.first().archive, [], scrape("2026-08-19")).archive
        cache = TranslationCacheV2()
        cache.put("en", Unit(kind="ability_text", value="※本文"), "*Body")
        cache.put("en", Unit(kind="card_name", value="デッキ構築ルール"), "Deck Rules")
        report = archive.sync(ended, [], scrape("2026-09-01"), cache=cache)
        assert report.archive[0].translations["en"].body == "*Body"
        # And with the cache lost, the archive still has it.
        again = archive.sync(report.archive, [], None, cache=TranslationCacheV2())
        assert again.archive[0].translations["en"].body == "*Body"

    def test_missing_translations_are_named(self):
        gaps = archive.untranslated(self.first().archive)["sele08/sele08_teaching"]
        assert "en text" in gaps and "ko title" in gaps and len(gaps) == 12

    def test_an_ended_notice_cannot_enter_the_current_artifact(self):
        ended = archive.sync(self.first().archive, [], scrape("2026-08-19")).archive
        with pytest.raises(ValidationError):
            NoticeCollection(
                generated_at="x", notices=[ended[0].model_dump(exclude_none=True)]
            )


class TestScrapeReport:
    def test_the_official_total_is_read(self):
        html = '<p>検索結果<span class="num bold">3,338</span>件</p>'
        assert card_list.parse_total(html) == 3338
        assert card_list.parse_total("<p>検索結果</p>") is None

    def test_a_failed_list_page_is_recorded(self, monkeypatch):
        class Reply:
            def __init__(self, text, status_code=200):
                self.text, self.status_code = text, status_code

        def get(url):
            if "cardsearch_ex" not in url:
                return Reply(
                    "<script>var max_page = 2;</script>検索結果<span>3</span>件"
                )
            if url.endswith("=1"):
                return Reply('<a href="?id=1"></a><a href="?id=2&x=1"></a>')
            return Reply("error", 503)

        monkeypatch.setattr(card_list.requests, "get", get)
        ids, report = card_list.fetch_card_ids()
        assert ids == ["1", "2"]
        assert report.failed_pages == [2] and report.stated_total == 3
        assert len(report.problems()) >= 2

    def test_a_page_that_did_not_load_is_not_counted_as_read(self):
        report = scrape("2026-08-19", 2, fetched=None)
        record_pages(report, ["1", "2"], [{"id": "1", "name": "a", "raw_html": "x"}, {"id": "2"}])
        assert report.unread == ["2"] and report.problems()

    def test_dates_are_japanese_dates(self):
        assert str(scrape("2026-08-19", listed_at="2026-08-19T16:00:00Z").seen_on) == (
            "2026-08-20"
        )


class TestCommittedArchive:
    """The real file. Its history cannot be rebuilt, so its shape is worth checking."""

    def test_it_loads_and_is_in_canonical_form(self):
        records = archive.load_archive()
        assert archive.render_archive(records) == (
            paths.notice_archive_json().read_text(encoding="utf-8")
        )

    def test_every_notice_is_translated(self):
        assert archive.untranslated(archive.load_archive()) == {}

    def test_every_notice_points_at_the_official_site(self):
        """No sample data: a made-up notice would have nowhere real to point."""
        for record in archive.load_archive():
            assert record.source_image_url == (
                "https://hololive-official-cardgame.com/wp-content/images/cardlist/"
                f"{record.image_key}.png"
            )

    def test_the_local_dev_split_matches_the_published_one(self, tmp_path):
        script = paths.REPO_ROOT / "apps" / "api" / "scripts" / "split-notices.mjs"
        subprocess.run(
            ["node", str(script), str(paths.notice_archive_json()), str(tmp_path)],
            check=True,
        )
        synced = archive.sync(archive.load_archive(), [], None)
        for name, expected in (
            ("notices.json", synced.current),
            ("past-notices.json", synced.past),
        ):
            written = json.loads((tmp_path / name).read_text(encoding="utf-8"))
            assert written["notices"] == [
                n.model_dump(mode="json", exclude_none=True) for n in expected
            ]


# --- The commands, end to end, in a temporary directory -------------------------


@pytest.fixture()
def workdir(tmp_path, monkeypatch):
    """Every path the commands write to, including the committed ones."""
    for name in ("DATA_DIR", "LOCALES_DIR", "BUILD_DIR", "NOTICES_DIR", "WEBP_DIR"):
        monkeypatch.setattr(paths, name, tmp_path / name)
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    # `cache_v2` folds in the committed corrections by default; harmless here.
    monkeypatch.setattr(cli.poe, "target_locales", lambda: [])
    paths.ensure_dirs()
    return tmp_path


def run_cli(day: str, *sources, ok: bool = True) -> str:
    transform.save_i18n([to_card(source) for source in sources])
    scrape_report.save(scrape(day, len(sources)))
    result = CliRunner().invoke(cli.app, ["build"])
    assert (result.exit_code == 0) is ok, result.output
    return result.output


def artifact(path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["notices"]


class TestBuildCommand:
    def test_a_notice_moves_from_one_artifact_to_the_other(self, workdir):
        run_cli("2026-07-28", card_source(), notice_source())
        assert len(artifact(paths.notices_json())) == 1
        assert artifact(paths.past_notices_json()) == []

        output = run_cli("2026-08-19", card_source())
        assert "ended: sele08_teaching" in output
        assert artifact(paths.notices_json()) == []
        assert len(artifact(paths.past_notices_json())) == 1

        cards = json.loads(paths.cards_json().read_text(encoding="utf-8"))["cards"]
        assert [card["id"] for card in cards] == ["1"]
        options = (paths.BUILD_DIR / "filter-options" / "ja.json").read_text("utf-8")
        assert "デッキ構築ルール" not in options

    def test_a_set_aside_entry_is_reported_and_published_nowhere(self, workdir):
        odd = notice_source("9999", "event01")
        odd["info"]["カードタイプ"] = "お知らせ"
        output = run_cli("2026-07-28", card_source(), notice_source(), odd)
        assert "1 entry(ies) with no card number were not recognised" in output
        assert "id 9999" in output
        assert [n["id"] for n in artifact(paths.notices_json())] == ["2459"]
        assert "9999" not in paths.notice_archive_json().read_text(encoding="utf-8")

    def test_a_build_that_fails_still_records_the_notice(self, workdir):
        broken = card_source("2", "hBP01-002")
        broken["info"]["カードタイプ"] = "新タイプ"
        run_cli("2026-07-28", broken, notice_source(), ok=False)
        assert not paths.cards_json().exists()
        assert len(archive.load_archive()) == 1

    def test_untranslated_notice_text_is_reported(self, workdir):
        output = run_cli("2026-07-28", card_source(), notice_source())
        assert "no translation" in output and "en text" in output


class TestPublishPlan:
    def plan(self, monkeypatch, remote=()):
        monkeypatch.setattr(
            publish.r2,
            "list_objects",
            lambda _s3, bucket: (
                {key: publish.r2.RemoteObject(key, 1, "x") for key in remote}
                if bucket == "images"
                else {}
            ),
        )
        config = SimpleNamespace(images_bucket="images", artifacts_bucket="artifacts")
        return publish.build_plan(None, config)

    def test_an_ended_notices_image_may_live_only_in_the_bucket(
        self, workdir, monkeypatch
    ):
        run_cli("2026-07-28", card_source(), notice_source())
        run_cli("2026-08-19", card_source())
        card = paths.webp_path_for_key("hBP01/hBP01-001_C")
        card.parent.mkdir(parents=True)
        card.write_bytes(b"x")

        assert self.plan(monkeypatch).missing_images == ["sele08/sele08_teaching"]
        plan = self.plan(monkeypatch, remote=["sele08/sele08_teaching.webp"])
        assert plan.missing_images == []
        assert (plan.cards, plan.current_notices, plan.past_notices) == (1, 0, 1)
        assert "past-notices.json" in {item.key for item in plan.artifact_uploads}

    def test_a_notice_missing_from_the_archive_is_refused(self, workdir, monkeypatch):
        run_cli("2026-07-28", card_source(), notice_source())
        paths.notice_archive_json().unlink()
        with pytest.raises(publish.r2.R2Error, match="commit the archive"):
            self.plan(monkeypatch)
