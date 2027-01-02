"""Tests for the term list and the check that reads translations against it.

Two halves. The committed `glossary/terms.json` has to stay usable and has to follow the
maintainer's rule, and the check has to flag wordings without tripping over names.
"""

from __future__ import annotations

import json
import re

import pytest

from holo_data import glossary
from holo_data.glossary import Entry, Glossary
from holo_data.translate.mask_table import Restorer, combined_table
from holo_data.translate.prompts_v2 import LOCALE_NAMES, build_prompt
from holo_data.translate.terms import TermList, TermListError
from holo_data.translate.units import Unit

NAMES = Glossary(
    kind="names",
    entries={
        "デッキの達人": Entry(key="デッキの達人", translations={"tc": "牌組達人"}),
        "白上フブキ": Entry(key="白上フブキ", translations={"tc": "白上吹雪"}),
    },
)
TABLE = combined_table(NAMES)
RESTORER = Restorer(NAMES)


@pytest.fixture(scope="module")
def terms() -> TermList:
    return TermList.load()


def check(terms, source, value, locale="tc", kind="ability_text", quotes=None):
    findings = terms.check(Unit(kind, source), value, locale, TABLE, RESTORER, quotes)
    return {finding.term.id: finding.used for finding in findings}


class TestTheCommittedList:
    def test_every_term_has_every_language(self, terms):
        for term in terms.terms:
            assert term.choices.keys() == LOCALE_NAMES.keys(), term.id

    def test_the_wording_in_the_prompt_passes_its_own_check(self, terms):
        """Otherwise a translator who obeys the list is flagged for it."""
        for term in terms.terms:
            for locale, choice in term.choices.items():
                found, _ = choice.split(choice.use)
                assert [w.listed for w in found] == [True], (term.id, locale, choice.use)

    def test_the_listed_wording_is_the_one_on_most_pages(self, terms):
        """The maintainer's rule (ADR 0016). An exception must say why in a `note`."""
        for term in terms.terms:
            for locale, choice in term.choices.items():
                listed = next(w for w in choice.wordings if w.listed)
                if listed.pages < max(w.pages for w in choice.wordings):
                    assert choice.note, (term.id, locale)

    def test_a_tie_is_marked_exactly_where_there_is_one(self, terms):
        for term in terms.terms:
            for locale, choice in term.choices.items():
                pages = sorted((w.pages for w in choice.wordings), reverse=True)
                close = len(pages) > 1 and round(100 * (1 - pages[1] / pages[0])) <= 5
                assert choice.tie is close, (term.id, locale, pages[:2])
                assert choice.note or not close, (term.id, locale, "who decided?")

    def test_no_wording_to_use_is_partly_japanese(self, terms):
        """`推し技能` once led in Chinese. Kana in a translation is a leftover."""
        for term in terms.terms:
            for locale, choice in term.choices.items():
                assert not re.search("[ぁ-ヿ]", choice.use), (term.id, locale)

    def test_no_wording_hides_a_longer_one(self, terms):
        """Matching order: `Collab` before `Collaboration` would leave `oration`."""
        for term in terms.terms:
            for locale, choice in term.choices.items():
                for wording in choice.wordings:
                    text = wording.text
                    if not wording.pattern.fullmatch(text):
                        continue  # a label for a pattern, not a wording
                    first = next(w for w in choice.wordings if w.pattern.search(text))
                    assert first.pattern.fullmatch(text), (term.id, locale, text)


class TestTheCheck:
    def test_the_listed_wording_passes(self, terms):
        assert check(terms, "デッキを引く。", "抽牌庫。") == {}

    def test_another_known_wording_is_flagged(self, terms):
        assert check(terms, "デッキを引く。", "抽牌組。") == {"deck": ("牌組",)}

    def test_it_is_flagged_beside_the_listed_one_too(self, terms):
        assert check(terms, "デッキを引く。", "抽牌庫，再洗牌組。") == {"deck": ("牌組",)}

    def test_a_term_with_no_known_wording_is_reported_as_not_found(self, terms):
        assert check(terms, "デッキを引く。", "抽1張。") == {"deck": ()}

    def test_a_term_the_japanese_does_not_have_is_ignored(self, terms):
        assert check(terms, "カードを引く。", "從牌組抽。") == {}

    def test_a_longer_term_is_not_counted_as_the_short_one(self, terms):
        """`應援牌組` is a wrong Cheer deck. The deck beside it is fine."""
        found = check(terms, "デッキとエールデッキ。", "牌庫與應援牌組。")
        assert found == {"cheer_deck": ("應援牌組",)}

    def test_official_names_do_not_count(self, terms):
        assert check(terms, "デッキの達人を選ぶ。", "選擇牌組達人。") == {}
        assert check(terms, "デッキの達人のデッキ。", "牌組達人的牌庫。") == {}

    def test_card_names_in_brackets_do_not_count(self, terms):
        assert check(terms, "〈謎のデッキ〉を使う。", "使用〈神秘牌組〉。") == {}

    @pytest.mark.parametrize("quoted", ["「最強牌組」", "『最強牌組』", '"最強牌組"', "“最強牌組”"])
    def test_quoted_skill_names_do_not_count(self, terms, quoted):
        assert check(terms, "「最強デッキ」のデッキ。", f"{quoted}的牌庫。") == {}

    def test_a_quoted_name_that_lost_its_quotes_does_not_count(self, terms):
        quotes = {"最強デッキ": "最強牌組"}
        source, value = "「最強デッキ」のデッキ。", "最強牌組的牌庫。"
        assert check(terms, source, value, quotes=quotes) == {}

    def test_quote_marks_hide_nothing_when_the_source_has_none(self, terms):
        assert check(terms, "デッキを引く。", "抽「牌組」。") == {"deck": ("牌組",)}

    def test_titles_are_not_checked(self, terms):
        assert check(terms, "デッキ！", "牌組！", kind="art_name") == {}

    def test_q_and_a_is_read_in_question_and_answer_only(self, terms):
        qa = {"title": "Q1", "question": "デッキは？", "answer": "はい。"}
        good = {"title": "牌組", "question": "牌庫呢？", "answer": "是。"}
        assert check(terms, qa, good, kind="qa") == {}
        bad = {**good, "question": "牌組呢？"}
        assert check(terms, qa, bad, kind="qa") == {"deck": ("牌組",)}


    def test_my_is_right_where_a_player_asks(self, terms):
        """Live Indonesian Q&A says `saya` on 587 pages and `milikmu` on 85."""
        ja = "自分のステージに出せますか？"
        qa = {"title": "Q1", "question": ja, "answer": "はい。"}
        mine = {**qa, "question": "Can I put it on my Stage?", "answer": "Yes."}
        assert check(terms, qa, mine, locale="en", kind="qa") == {}
        assert check(terms, ja, mine["question"], locale="en") == {"your": ()}

    def test_indonesian_tanganmu_is_not_a_slip_and_deckmu_is(self, terms):
        """`tangan milikmu` is on no live card, `tanganmu` on 289 pages."""
        ja = "自分の手札とデッキ。"
        assert check(terms, ja, "tanganmu dan Deck milikmu.", locale="id") == {}
        found = check(terms, ja, "tanganmu dan Deck-mu.", locale="id")
        assert found == {"your": ("-mu",)}

    def test_indonesian_verbs_that_lose_their_first_letter(self, terms):
        """`pulihkan` with the active prefix is `memulihkan`: the p is gone."""
        ja = "HPを回復する。"
        assert check(terms, ja, "Kamu dapat memulihkan HP.", locale="id") == {}
        found = check(terms, "1枚を公開する。", "Kamu menunjukkan 1 kartu.", locale="id")
        assert found == {"reveal": ("tunjukkan",)}


class TestLoading:
    def test_a_missing_list_is_an_error(self, tmp_path):
        """Translating without it would bring the mixed wordings back, silently."""
        with pytest.raises(TermListError, match="no term list"):
            TermList.load(tmp_path)

    def test_exactly_one_wording_is_listed(self):
        raw = json.loads((glossary.GLOSSARY_DIR / "terms.json").read_text("utf-8"))
        for wording in raw["terms"][0]["locales"]["tc"]["wordings"]:
            wording.pop("listed", None)
        with pytest.raises(TermListError, match="exactly one"):
            TermList.from_json(raw)


class TestThePrompt:
    def test_the_list_stands_before_the_input(self, terms):
        prompt = build_prompt("ability_text", "tc", "{}", False, terms.pairs("tc"))
        assert prompt.index("デッキ → 牌庫") < prompt.index("**輸入**")

    def test_without_a_list_the_prompt_is_unchanged(self):
        prompt = build_prompt("ability_text", "tc", "{}", False)
        assert "固定用語表" not in prompt
