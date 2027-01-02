"""Tests for giving a Q&A the skill names its cards show (#81).

What can go wrong is silent: a quotation paired with the wrong Japanese name puts another
card's skill, or a skill's name where a rule's words were, into an official ruling. The
text still reads well. So most of these are about pairing, and the sentences are real ones
that an earlier version of the rule got wrong.
"""

from __future__ import annotations

import pytest

from holo_data.translate.normalise import normalise_locale
from holo_data.translate.quoted_names import card_wording, use_card_wording
from holo_data.translate.units import Unit, unit_key


def qa(question: str, answer: str = "はい、できます。") -> dict:
    return {"title": "Q1（2026.01.01）", "question": question, "answer": answer, "related_cards": {}}


def question(source: str, text: str, wording: dict[str, str], locale: str) -> tuple[str, int, list[str]]:
    value, count, left = use_card_wording(qa(source), qa(text, "-"), wording, locale)
    return value["question"], count, left


class TestTheWording:
    def test_it_comes_from_the_cards_arts_skills_and_keywords(self):
        units = [Unit("skill_name", "雨乞い"), Unit("card_name", "うぱお"), Unit("art_name", "新月")]
        translated = {units[0].key: "Memanggil Hujan", units[1].key: "Upao"}

        assert card_wording(units, translated) == {"雨乞い": "Memanggil Hujan"}

    def test_a_name_with_two_answers_is_left_out(self):
        units = [Unit("skill_name", "新月"), Unit("art_name", "新月")]
        translated = {units[0].key: "New Moon", units[1].key: "Crescent"}

        assert card_wording(units, translated) == {}

    def test_the_official_qa_writes_a_name_with_other_width_and_dashes(self):
        units = [Unit("keyword_name", "オリーを見てください！")]
        wording = card_wording(units, {units[0].key: "Look at Ollie!"})

        text, count, _ = question("「オリ－を見てください！」の能力", 'The ability "Please see Ollie!"', wording, "en")
        assert (text, count) == ('The ability "Look at Ollie!"', 1)


class TestPairing:
    def test_a_single_quotation_takes_the_cards_wording(self):
        text, count, left = question(
            "hBP01-008〈こぼ・かなえる〉の推しSPスキル「雨乞い」は使用できますか？",
            "Apakah oshi SP skill 「Amagoi」 milik hBP01-008〈Kobo Kanaeru〉 bisa digunakan?",
            {"雨乞い": "Memanggil Hujan"},
            "id",
        )
        assert text == "Apakah oshi SP skill 「Memanggil Hujan」 milik hBP01-008〈Kobo Kanaeru〉 bisa digunakan?"
        assert (count, left) == (1, [])

    def test_a_rules_phrase_that_moved_ahead_of_the_name_keeps_its_words(self):
        """Q525. Both quotations belong to one card, so the card order proves nothing."""
        text, count, _ = question(
            "hBP06-051〈百鬼あやめ〉のアーツ「新月」の「アーツダメージ」は含まれますか？",
            'Is the "Arts damage" of the Art "Crescent Moon" of hBP06-051 〈Nakiri Ayame〉 included?',
            {"新月": "New Moon"},
            "en",
        )
        assert text == 'Is the "Arts damage" of the Art "New Moon" of hBP06-051 〈Nakiri Ayame〉 included?'
        assert count == 1

    def test_two_skills_that_swapped_places_keep_their_own_cards(self):
        text, count, _ = question(
            "hBP01-001〈天音かなた〉の「ぎゅっぎゅっ」に対してhBP01-027〈ベスティア・ゼータ〉の「クイックガード」を使えますか？",
            'Can "Quick Guarding" of hBP01-027 〈Vestia Zeta〉 be used against "Squeeze" of hBP01-001 〈Amane Kanata〉?',
            {"ぎゅっぎゅっ": "Squeeze Squeeze", "クイックガード": "Quick Guard"},
            "en",
        )
        assert text == (
            'Can "Quick Guard" of hBP01-027 〈Vestia Zeta〉 be used against "Squeeze Squeeze" of hBP01-001 〈Amane Kanata〉?'
        )
        assert count == 2

    def test_an_unrecognisable_name_beside_a_rules_phrase_is_left_and_reported(self):
        """Q540. Length and position alone once turned "cannot be reduced" into the skill."""
        original = 'Apa arti dari "tidak dapat dikurangi" pada Arts "Issho ni Step" milik hBP06-027〈Kazama Iroha〉?'
        text, count, left = question(
            "hBP06-027〈風真いろは〉がアーツ「一緒にすてっぷ」の「軽減されない」とは、どういう意味ですか？",
            original,
            {"一緒にすてっぷ": "Melangkah Bersama"},
            "id",
        )
        assert (text, count, left) == (original, 0, ["一緒にすてっぷ"])

    def test_a_clear_name_does_not_vouch_for_an_unclear_one_beside_it(self):
        """Q393 again. "The number of times you rolled" shares letters with the skill."""
        text, _, left = question(
            "アーツ「全人類兎化計画」の後、アーツ「吾輩最強伝説」で数える「サイコロを振った回数」は？",
            'After the Art "All Mankind Rabbitification Project", what is "the number of times you rolled a die" '
            'counted by the Art "I Am the Strongest Legend"?',
            {"全人類兎化計画": "Project Turn All Humanity into Rabbits", "吾輩最強伝説": "My Overwhelming Legend"},
            "en",
        )
        assert '"the number of times you rolled a die"' in text
        assert "全人類兎化計画" in left

    def test_a_name_the_answer_settles_is_settled_in_the_question_too(self):
        """Q393. Otherwise one ruling calls one skill two different things."""
        source = qa(
            "hBP01-043〈兎田ぺこら〉のアーツ「全人類兎化計画」を使いました。「サイコロを振った回数」は？",
            "アーツ「全人類兎化計画」によります。",
        )
        value = qa(
            'I used hBP01-043 〈Usada Pekora〉\'s Art "Everyone Is a Bunny". What is "the count of dice"?',
            'It comes from the Art "Everyone Is a Bunny".',
        )
        card = "Project Turn All Humanity into Rabbits"
        out, count, left = use_card_wording(source, value, {"全人類兎化計画": card}, "en")

        assert out["question"].count(card) == out["answer"].count(card) == 1
        assert (count, left) == (2, [])

    def test_a_lost_quotation_is_left_and_reported(self):
        original = "Can Crescent be used with 2 cards?"
        assert question("「新月」は使えますか？", original, {"新月": "New Moon"}, "en") == (original, 0, ["新月"])


class TestTheSentenceAround:
    @pytest.mark.parametrize(
        ("wording", "before", "after"),
        [
            ("조수군, 음마!", "「조수군, 음~쪽!」을 사용", "「조수군, 음마!」를 사용"),
            ("또 한층 성장한 나를", "「성장한 나」를 사용", "「또 한층 성장한 나를」을 사용"),
            ("정의의 화성", "「정의의 해조」는, 덱", "「정의의 화성」은, 덱"),
            ("보름달의 빛", "「만월의 미소」로 준", "「보름달의 빛」으로 준"),
            ("둘만의 길", "「둘만의 여행」으로 준", "「둘만의 길」로 준"),
        ],
    )
    def test_a_korean_particle_follows_the_new_name(self, wording: str, before: str, after: str):
        assert question("「技」", before, {"技": wording}, "ko")[0] == after

    def test_an_english_comma_stays_inside_the_quotation(self):
        text, _, _ = question("「地図」で", 'With "Spreading Map," draw', {"地図": "An Expanding Map"}, "en")
        assert text == 'With "An Expanding Map," draw'

    def test_a_spanish_quotation_closed_with_the_japanese_mark_is_closed_properly(self):
        text, _, _ = question("「おまたせ～！」で", "el efecto «おまたせ～！」 de", {"おまたせ～！": "¡Perdón~!"}, "es")
        assert text == "el efecto «¡Perdón~!» de"


class TestWhatItMustNotTouch:
    def test_a_card_still_in_japanese_does_not_undo_a_translation(self):
        original = '"Wanna have a youth with me?" can be used'
        text, count, left = question("「青春しよ？」", original, {"青春しよ？": "Wanna have a青春?"}, "en")
        assert (text, count, left) == (original, 0, ["青春しよ？"])

    def test_thai_is_not_reviewed_so_it_is_not_changed(self):
        value = qa('"ก" ใช้ได้', "-")
        assert use_card_wording(qa("「新月」"), value, {"新月": "ข"}, "th") == (value, 0, [])

    def test_card_text_is_not_a_qa(self):
        assert use_card_wording("「新月」", '"Crescent"', {"新月": "New Moon"}, "en") == ('"Crescent"', 0, [])

    def test_the_title_and_related_cards_stay(self):
        value = {**qa('"Crescent"', "-"), "related_cards": {"raw_html": "「新月」"}}
        out, _, _ = use_card_wording(qa("「新月」"), value, {"新月": "New Moon"}, "en")
        assert {k: out[k] for k in ("title", "related_cards")} == {k: value[k] for k in ("title", "related_cards")}


class TestThePass:
    def test_a_second_run_changes_nothing(self):
        source = qa("「変な本の加護」と「新月」は使えますか？")
        key = unit_key("qa", source)
        wording = {"変な本の加護": 'The "Odd Book" Blessing', "新月": "New Moon"}
        entries = {key: qa('Can "Blessing of the Odd Book" and "Crescent Moon" be used?', "-")}

        changed, report = normalise_locale(entries, "en", sources={key: source}, wording=wording)
        assert changed[key]["question"] == "Can \"The 'Odd Book' Blessing\" and \"New Moon\" be used?"
        assert report.total_replacements == 2

        again, report = normalise_locale(changed, "en", sources={key: source}, wording=wording)
        assert (again, report.total_replacements, report.unpaired) == ({}, 0, [])

    def test_what_it_could_not_pair_is_in_the_report(self):
        source = qa("「新月」は使えますか？")
        key = unit_key("qa", source)
        _, report = normalise_locale(
            {key: qa("Can Crescent be used?", "-")}, "en", sources={key: source}, wording={"新月": "New Moon"}
        )
        assert report.unpaired == [(key, "新月")]
