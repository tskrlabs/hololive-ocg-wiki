"""Tests for choosing the Korean particle once the name before it is known."""

from __future__ import annotations

import json

import pytest

from holo_data.glossary import GLOSSARY_DIR, Entry, Glossary
from holo_data.translate import particles
from holo_data.translate.mask_table import Restorer, combined_table
from holo_data.translate.masking import mask, mask_fields, unmask, unmask_fields
from holo_data.translate.particles import with_particle

# A vowel, a consonant, a final ㄹ, letters with a known reading, and without one.
VOWEL, CONSONANT, RIEUL = "하지메", "노엘님", "노엘"
KNOWN, UNKNOWN = "FLOW GLOW", "miComet"


def fit(name: str, rest: str) -> str:
    return with_particle(name, rest, official=True)


class TestBothForms:
    @pytest.mark.parametrize(
        ("written", "vowel", "consonant", "rieul"),
        [
            ("을(를) ", "를 ", "을 ", "을 "),
            ("를(을) ", "를 ", "을 ", "을 "),
            ("을/를 ", "를 ", "을 ", "을 "),
            ("이(가) ", "가 ", "이 ", "이 "),
            ("은(는) ", "는 ", "은 ", "은 "),
            ("과(와) ", "와 ", "과 ", "과 "),
            ("와(과)의 ", "와의 ", "과의 ", "과의 "),
            ("(으)로 ", "로 ", "으로 ", "로 "),
            ("(으)로도 ", "로도 ", "으로도 ", "로도 "),
            ("으로(로) ", "로 ", "으로 ", "로 "),
            ("(이)라면 ", "라면 ", "이라면 ", "이라면 "),
            ("(이)나 ", "나 ", "이나 ", "이나 "),
            ("(이)고 ", "고 ", "이고 ", "이고 "),
            ("(이)어야 ", "여야 ", "이어야 ", "이어야 "),
            ("(이)었다면", "였다면", "이었다면", "이었다면"),
        ],
    )
    def test_the_fitting_one_is_kept(self, written, vowel, consonant, rieul):
        assert fit(VOWEL, written) == vowel
        assert fit(CONSONANT, written) == consonant
        assert fit(RIEUL, written) == rieul

    def test_both_stay_where_the_reading_is_not_known(self):
        for written in ("을(를) ", "(으)로 ", "(이)라면 "):
            assert fit(UNKNOWN, written) == written


class TestOneForm:
    @pytest.mark.parametrize(
        ("name", "written", "right"),
        [
            (VOWEL, "을 쓴다", "를 쓴다"),
            (CONSONANT, "를 쓴다", "을 쓴다"),
            (RIEUL, "으로 Bloom", "로 Bloom"),
            (CONSONANT, "로 Bloom", "으로 Bloom"),
            (CONSONANT, "라면, ", "이라면, "),
            (VOWEL, "이라면, ", "라면, "),
            (KNOWN, "을 가진", "를 가진"),
            ("EN", "를 가진", "을 가진"),
        ],
    )
    def test_one_that_does_not_fit_is_changed(self, name, written, right):
        assert fit(name, written) == right

    @pytest.mark.parametrize("rest", ["를 쓴다", "가 ", "와의 ", "로도 ", "라면 ", "는"])
    def test_one_that_fits_is_kept(self, rest):
        assert fit(VOWEL, rest) == rest

    @pytest.mark.parametrize(
        "rest", ["이고 ", "이며 ", "이면 ", "이어야 ", "의 ", "에게 ", "일 때", "나무 ", "로켓 ", " 이 카드"]
    )
    def test_what_is_not_a_particle_is_left_alone(self, rest):
        """`이고` is the verb "is". As `이` plus `고` it would become `가고`."""
        assert fit(VOWEL, rest) == rest

    def test_an_unknown_reading_changes_nothing(self):
        assert fit(UNKNOWN, "를 쓴다") == "를 쓴다"


class TestReadings:
    def test_only_official_names_are_looked_up(self):
        assert with_particle("Final PC", "을 쓴다") == "을 쓴다"
        assert with_particle("Final PC", "을 쓴다", official=True) == "를 쓴다"

    def test_every_reading_belongs_to_an_official_name(self):
        """The list is for names we have, not for names in general."""
        shown = set()
        for kind in ("names", "tags"):
            raw = json.loads((GLOSSARY_DIR / f"{kind}.json").read_text("utf-8"))
            for key, entry in raw["entries"].items():
                shown.add(entry["translations"].get("ko") or key)
        for word, reading in particles.READINGS.items():
            assert "가" <= reading[-1] <= "힣"
            assert any(
                particles._final(name, True) is not None and name.rstrip("-!").endswith(word)
                for name in shown
            ), word


class TestPuttingNamesBack:
    """Through `unmask`, which the Claude import and the Poe step both use."""

    @pytest.fixture()
    def names(self):
        entries = {"はじめ": VOWEL, "ノエル": RIEUL, "先輩": CONSONANT}
        return Glossary(
            kind="names",
            entries={k: Entry(key=k, translations={"ko": v, "en": k}) for k, v in entries.items()},
        )

    @pytest.fixture()
    def tags(self):
        return Glossary(
            kind="tags", entries={"FG": Entry(key="FG", translations={"ko": KNOWN})}
        )

    def restore(self, source, reply, names, tags=None, locale="ko"):
        masked = mask(source, combined_table(names, tags))
        return unmask(reply, masked, Restorer(names, tags), locale)

    def test_past_a_closing_bracket(self, names):
        text = self.restore("〈はじめ〉と〈先輩〉", "〈[[N0]]〉을(를), 〈[[N1]]〉를 ", names)
        assert text == f"〈{VOWEL}〉를, 〈{CONSONANT}〉을 "

    def test_the_last_name_in_a_group_decides(self, names):
        reply = "[〈[[N0]]〉이나 〈[[N1]]〉]을(를) "
        text = self.restore("[〈はじめ〉か〈先輩〉]を", reply, names)
        assert text == f"[〈{VOWEL}〉나 〈{CONSONANT}〉]을 "

    def test_a_tag(self, names, tags):
        text = self.restore("#FGを持つ", "[[N0]]을(를) 가진", names, tags)
        assert text == f"#{KNOWN}를 가진"

    def test_the_same_name_twice(self, names):
        text = self.restore("はじめ はじめ", "[[N0]]이(가) [[N0]]은(는) ", names)
        assert text == f"{VOWEL}가 {VOWEL}는 "

    def test_q_and_a(self, names):
        qa = {"question": "〈はじめ〉は？", "answer": "〈ノエル〉へ"}
        _, masks = mask_fields(qa, combined_table(names))
        reply = {"question": "〈[[N0]]〉은(는)?", "answer": "〈[[N1]]〉(으)로"}
        out = unmask_fields(reply, masks, Restorer(names), "ko")
        assert out == {"question": f"〈{VOWEL}〉는?", "answer": f"〈{RIEUL}〉로"}

    def test_other_languages_are_untouched(self, names):
        assert self.restore("はじめ", "[[N0]]을(를) ", names, locale="en") == "はじめ을(를) "
