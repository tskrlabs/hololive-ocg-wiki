"""Tests for the deterministic spelling pass (#28).

What this has to get right is narrow and sharp: it rewrites 360 strings in a cache that
costs real money to rebuild, using blind substring replacement. Two things can go wrong,
and both are silent.

**It can eat a name.** `โนเอล` is Shirogane Noel, and a bare `เอล` -> `เยล` turns her into
`โนเยล` in nine places. Nothing downstream would notice; a Thai reader would.

**It can invent a fifth variant.** The four spellings nest — `เอล` is a prefix of `เอลล์`
and a substring of `เอール` — so applying the short rule first leaves `ล์` or `ール`
stranded and produces a new wrong string rather than fixing the old ones.

So the tests are mostly about those, not about the happy path.
"""

from __future__ import annotations

import pytest

from holo_data.glossary import Glossary
from holo_data.translate.normalise import (
    PROTECTED,
    QA_RULES,
    RENAMED,
    RULES,
    normalise_locale,
    normalise_text,
    remaining,
    rename,
    substitute_quotes,
)

# The glossary's answer, from all six cheer cards: `黄エール` -> `เยลสีเหลือง`.
CORRECT = "เยล"


class TestTheRules:
    @pytest.mark.parametrize(
        "wrong",
        [
            "เอール",  # Thai เอ + katakana ール — not a word in any language
            "เอลล์",  # a final ล์ on the same word
            "เอล",  # the bare third variant
        ],
    )
    def test_every_variant_becomes_the_glossary_spelling(self, wrong: str):
        text, counts = normalise_text(f"ส่ง{wrong} 1 ใบ", "th")

        assert text == f"ส่ง{CORRECT} 1 ใบ"
        assert sum(counts.values()) == 1

    def test_the_correct_spelling_is_left_alone(self):
        text, counts = normalise_text(f"ส่ง{CORRECT} 1 ใบ", "th")

        assert text == f"ส่ง{CORRECT} 1 ใบ"
        assert counts == {}

    def test_a_locale_with_no_rules_is_untouched(self):
        """Only `th` has rules. Every other locale must pass through byte-identical."""
        original = "Archive 1 Cheer from your Holomem"

        text, counts = normalise_text(original, "en")

        assert text == original
        assert counts == {}

    def test_no_rule_precedes_one_it_is_a_prefix_of(self):
        """The ordering property the module depends on, stated precisely.

        Written first as "longest first" — copying `mask_table` — and it failed: `เอลล์`
        is 5 codepoints and `เอール` is 4, so length ordering ranks them and means
        nothing, because they do not overlap. The real constraint is prefix containment,
        and there is one pair with it: `เอล` ⊂ `เอลล์`. Running the short one first
        leaves `ล์` stranded and yields `เยลล์` — a fifth spelling.

        Every other test here would still pass under a bad order, because each rule in
        isolation is correct. This is the only one that catches it.
        """
        for locale, rules in RULES.items():
            wrongs = [wrong for wrong, _ in rules]
            for index, short in enumerate(wrongs):
                for long in wrongs[index + 1 :]:
                    assert not long.startswith(short), (
                        f"{locale}: {short!r} runs before {long!r}, which it is a "
                        f"prefix of — {long!r} would never match."
                    )


class TestTheProtectedName:
    """`โนเอล` — Shirogane Noel — contains `เอล` and must survive untouched."""

    def test_a_protected_name_is_not_rewritten(self):
        text, _ = normalise_text("ชิโรกาเนะ โนเอล ใช้ความสามารถ", "th")

        assert "โนเอล" in text
        assert "โนเยล" not in text

    def test_the_name_survives_beside_a_real_occurrence(self):
        """The case a naive implementation gets wrong: both in one string."""
        text, _ = normalise_text("ชิโรกาเนะ โนเอล ส่งเอール 1 ใบ", "th")

        assert text == f"ชิโรกาเนะ โนเอล ส่ง{CORRECT} 1 ใบ"

    def test_a_rule_cannot_match_across_a_protected_boundary(self, monkeypatch):
        """Protection is by substitution, and that turns out to be the stronger half.

        Tried to trip the count guard with a rule spanning the phrase's edge (`"ะ โ"`,
        the join between `ชิโรกาเนะ` and `โนเอล`). It does not fire, and the reason is
        the point: the phrase is replaced by a sentinel *before* any rule runs, so the
        boundary a spanning rule would need no longer exists. A protected phrase is not
        merely restored afterwards — it is invisible while the rules execute.

        So the count check in `normalise_locale` is a backstop, not the mechanism. What
        actually protects the name is being in `PROTECTED` at all.
        """
        monkeypatch.setitem(RULES, "th", (("ะ โ", "ะX"),))
        monkeypatch.setitem(PROTECTED, "th", ("โนเอล",))

        text, counts = normalise_text("ชิโรกาเนะ โนเอล", "th")

        assert text == "ชิโรกาเนะ โนเอล"
        assert counts == {}

    def test_removing_a_protection_is_what_the_guard_cannot_see(self, monkeypatch):
        """⚠️ The guard's blind spot, pinned so it is known rather than assumed.

        It compares counts of the phrases in `PROTECTED`. Delete an entry and there is
        nothing left to count, so the corruption it existed to prevent happens silently —
        which is exactly what `PROTECTED` removal looks like in a diff.

        So `PROTECTED` is the load-bearing list, not the guard. This test is the thing
        that fails if `โนเอล` is ever dropped from it.
        """
        monkeypatch.setitem(PROTECTED, "th", ())

        changed, _ = normalise_locale({"card_name:x": "ชิโรกาเนะ โนเอล"}, "th")

        # No exception — the guard is silent, and Shirogane Noel is corrupted.
        assert changed["card_name:x"] == "ชิโรกาเนะ โนเยล"

    def test_shirogane_noel_is_protected(self):
        """The specific entry the above depends on. 9 occurrences in the shipped cache."""
        assert "โนเอล" in PROTECTED["th"]


class TestAcrossTheCache:
    def test_only_changed_entries_come_back(self):
        """The caller writes these back individually, leaving every other entry's
        `source` and `source_hash` untouched."""
        entries = {
            "a": "ส่งเอール 1 ใบ",
            "b": f"ส่ง{CORRECT} 1 ใบ",
            "c": "ไม่มีคำนี้",
        }

        changed, report = normalise_locale(entries, "th")

        assert set(changed) == {"a"}
        assert report.entries_changed == 1

    def test_qa_dicts_are_rewritten_field_by_field(self):
        """Q&A values are dicts. `title` and `related_cards` must not be touched —
        `related_cards.raw_html` is source markup the site parses."""
        qa = {
            "title": "Q527（2026.06.26）",
            "question": "ส่งเอール ได้ไหม?",
            "answer": "ได้ ส่งเอลล์ ได้",
            "related_cards": {"card_number": ["hSD01-001"], "raw_html": "[x ： เอล]"},
        }

        changed, _ = normalise_locale({"qa:1": qa}, "th")
        out = changed["qa:1"]

        assert out["question"] == f"ส่ง{CORRECT} ได้ไหม?"
        assert out["answer"] == f"ได้ ส่ง{CORRECT} ได้"
        assert out["title"] == qa["title"]
        assert out["related_cards"] == qa["related_cards"]

    def test_nothing_survives_a_completed_pass(self):
        """`remaining` is the check that the pass finished rather than merely ran."""
        entries = {
            "a": "เอール",
            "b": "เอลล์",
            "c": "เอล",
            "d": "ชิโรกาเนะ โนเอล",
        }

        changed, _ = normalise_locale(entries, "th")

        assert remaining({**entries, **changed}, "th") == {}

    def test_the_pass_is_idempotent(self):
        """Re-running must be a no-op — it is re-runnable by design, and a rule that
        matched its own output would loop the corpus into a different string each time."""
        entries = {"a": "ส่งเอール 1 ใบ", "b": "โนเอล"}

        changed, _ = normalise_locale(entries, "th")
        again, report = normalise_locale({**entries, **changed}, "th")

        assert again == {}
        assert report.total_replacements == 0


class TestTheBracketRule:
    """#27 part 2 — and it is a rendering fix, not a cosmetic one.

    `ability_text` reaches the page through `v-html`, so a browser parses an ASCII
    `<Hakui Koyori>` as an unknown tag and **drops the name**. 54 character names were
    invisible on 24 live card pages: the rule read "attached to 1st or higher" and then
    stopped. `〈` and `〉` are not HTML metacharacters, so they survive the same path.
    """

    def test_an_ascii_reference_becomes_a_cjk_one(self):
        text, counts = normalise_text("attached to <Hakui Koyori>", "en")

        assert text == "attached to 〈Hakui Koyori〉"
        assert sum(counts.values()) == 1

    def test_it_applies_to_every_locale_not_just_th(self):
        """Unlike RULES, which is per-locale. The source writes 〈〉 6,804 times and ASCII
        zero times, so an ASCII reference is model output whatever the language."""
        for locale in ("en", "tc", "id", "ko", "th", "es"):
            text, _ = normalise_text("<Natsuiro Matsuri>", locale)
            assert text == "〈Natsuiro Matsuri〉", locale

    def test_a_correct_reference_is_left_alone(self):
        text, counts = normalise_text("attached to 〈Hakui Koyori〉", "en")

        assert text == "attached to 〈Hakui Koyori〉"
        assert counts == {}

    def test_several_references_in_one_string_all_convert(self):
        text, counts = normalise_text("<A> and <B> and <C>", "en")

        assert text == "〈A〉 and 〈B〉 and 〈C〉"
        assert sum(counts.values()) == 3

    def test_an_unclosed_bracket_is_left_alone(self):
        """The bound is what stops a stray `<` swallowing the rest of a sentence. No such
        string exists in the cache today — every `<` forms a closed pair in all six
        locales — so this guards against future data, not current."""
        original = "gets Arts +10 if HP < 100 and the holomem is ready"

        text, counts = normalise_text(original, "en")

        assert text == original
        assert counts == {}

    def test_a_reference_longer_than_the_bound_is_left_alone(self):
        original = "<" + "x" * 41 + ">"

        text, _ = normalise_text(original, "en")

        assert text == original

    def test_the_protected_name_survives_the_pattern(self):
        """The pattern runs inside the sentinel substitution, like every literal rule."""
        text, _ = normalise_text("ชิโรกาเนะ โนเอล ส่ง <A> เอール", "th")

        assert "โนเอล" in text
        assert "〈A〉" in text
        assert CORRECT in text

    def test_remaining_reports_an_unconverted_reference(self):
        """`remaining` must cover the global patterns too. A check that silently ignores
        a whole rule kind reports ✓ for a pass that did not finish."""
        left = remaining({"a": "attached to <Hakui Koyori>"}, "en")

        assert sum(left.values()) == 1

    def test_a_completed_bracket_pass_leaves_nothing(self):
        entries = {"a": "<A>", "b": "〈B〉", "c": "plain text"}

        changed, _ = normalise_locale(entries, "en")

        assert remaining({**entries, **changed}, "en") == {}

    def test_the_bracket_pass_is_idempotent(self):
        entries = {"a": "attached to <Hakui Koyori>"}

        changed, _ = normalise_locale(entries, "en")
        again, report = normalise_locale({**entries, **changed}, "en")

        assert again == {}
        assert report.total_replacements == 0


class TestQuoteSubstitution:
    """#27 part 1 — the answer is already in the cache, nothing was looking it up.

    A card's rules text quotes another card's skill or art name in `「…」`. The model
    sometimes leaves that quote in Japanese while translating everything around it, so
    the card says `「人生リセットボタン」` and the skill's own entry says
    `Tombol Reset Kehidupan`.
    """

    QUOTES = {
        "人生リセットボタン": "Tombol Reset Kehidupan",
        "神秘の儀式": "Ritual Misterius",
    }

    def test_a_quoted_name_is_replaced_with_its_canonical_translation(self):
        text, n = substitute_quotes(
            "If you used 「人生リセットボタン」 this game", self.QUOTES
        )

        assert text == "If you used 「Tombol Reset Kehidupan」 this game"
        assert n == 1

    def test_the_brackets_are_kept(self):
        """They are the source's own punctuation, not an artifact of the leak."""
        text, _ = substitute_quotes("「神秘の儀式」", self.QUOTES)

        assert text.startswith("「") and text.endswith("」")

    def test_a_quote_with_no_cache_answer_is_left_exactly_as_it_is(self):
        """Most quoted strings are flavour prose, not names — `あやふぶみの「あや」担当`.
        Leaving them is the normal, permanent case, not a failure."""
        original = "あやふぶみの「あや」担当"

        text, n = substitute_quotes(original, self.QUOTES)

        assert text == original
        assert n == 0

    def test_only_an_exact_match_substitutes(self):
        """A substring or fuzzy match would rewrite one card's quotation into another
        card's name — #78's failure arriving by a different route."""
        original = "「人生リセットボタンのようなもの」"

        text, n = substitute_quotes(original, self.QUOTES)

        assert text == original
        assert n == 0

    def test_a_translation_equal_to_the_source_is_not_counted(self):
        """A name that stays Japanese in this locale is a decision, not a gap.
        Substituting it is a no-op that would inflate the count."""
        text, n = substitute_quotes("「FUWAMOCO」", {"FUWAMOCO": "FUWAMOCO"})

        assert text == "「FUWAMOCO」"
        assert n == 0

    def test_several_quotes_in_one_string(self):
        text, n = substitute_quotes(
            "「人生リセットボタン」 and 「神秘の儀式」", self.QUOTES
        )

        assert "Tombol Reset Kehidupan" in text and "Ritual Misterius" in text
        assert n == 2

    def test_it_runs_through_normalise_locale(self):
        entries = {"a": "If you used 「人生リセットボタン」 this game"}

        changed, report = normalise_locale(entries, "id", quotes=self.QUOTES)

        assert "Tombol Reset Kehidupan" in changed["a"]
        assert report.total_replacements == 1

    def test_it_is_idempotent(self):
        entries = {"a": "「人生リセットボタン」"}

        changed, _ = normalise_locale(entries, "id", quotes=self.QUOTES)
        again, _ = normalise_locale({**entries, **changed}, "id", quotes=self.QUOTES)

        assert again == {}

    def test_no_quotes_map_means_no_substitution(self):
        """The map is optional — `normalise-cache` can run without a build."""
        entries = {"a": "「人生リセットボタン」"}

        changed, _ = normalise_locale(entries, "id")

        assert changed == {}


class TestTheManualEntryBlindSpot:
    """`manual` entries are not rewritten, so they must at least be *checked*.

    The pass excludes them deliberately — a human decided that string and a blanket rule
    does not overrule them (ADR 0002). But excluding them from the completeness check as
    well meant a bad variant inside a committed correction was invisible to both the pass
    and its guard, and `normalise-cache` still printed ✓.

    Harmless when it was written — `corrections/` held only `tc` while `RULES` held only
    `th` — but that was a property of the data, not of the code. These pin the reporting
    path so the next correction in a rule-carrying locale is loud.
    """

    def test_remaining_finds_a_variant_in_a_manual_entry(self):
        """What the CLI now runs over the excluded set, so a bad correction is named."""
        manual = {"art_name:x": "ส่งเอール 1 ใบ"}

        assert remaining(manual, "th") == {"เอール": 1}

    def test_a_clean_manual_entry_reports_nothing(self):
        manual = {"art_name:x": f"ส่ง{CORRECT} 1 ใบ"}

        assert remaining(manual, "th") == {}

    def test_the_committed_corrections_are_clean(self):
        """The real files, against the real rules. This is the check that would have
        fired had a correction been written in a locale with rules."""
        from holo_data import corrections as C

        for locale, corrections in C.load_all().items():
            entries = {c.key: c.value for c in corrections.items}
            assert remaining(entries, locale) == {}, locale


class TestRename:
    """#106: a glossary spelling decided after the cards were already translated.

    The model had spelled 熱千めら seven ways in English, so there is no list of wrong
    strings to replace. The Japanese source says which citation is whose instead, and the
    risk moves to putting the wrong character into a card's rules.
    """

    NAMES = {"熱千めら": "Achichi Mela", "百灯キョーコ": "Hyakuto Kyoko"}

    def test_a_card_name_is_replaced_whole(self):
        assert rename("熱千めら", "Achi Mela", "card_name", self.NAMES) == (
            "Achichi Mela",
            1,
            True,
        )

    def test_every_citation_changes_whatever_it_was_spelled_as(self):
        text, count, settled = rename(
            "〈熱千めら〉と〈熱千めら〉",
            "〈Nekosei Mera〉 and 〈熱千めら〉",
            "keyword_effect",
            self.NAMES,
        )

        assert text == "〈Achichi Mela〉 and 〈Achichi Mela〉"
        assert (count, settled) == (2, True)

    def test_text_outside_the_brackets_is_untouched(self):
        text, _, _ = rename(
            "〈熱千めら〉のアーツ+20", "Mera: 〈Mera〉 Arts +20", "ability_text", self.NAMES
        )

        assert text == "Mera: 〈Achichi Mela〉 Arts +20"

    @pytest.mark.parametrize(
        ("source", "value"),
        [
            # Two characters, and nothing says which bracket is whose: languages reorder.
            ("〈熱千めら〉か〈百灯キョーコ〉", "〈Kyoko〉 or 〈Mera〉"),
            ("〈熱千めら〉か〈大空スバル〉", "〈Oozora Subaru〉 or 〈Mera〉"),
            # Settled for one of its two citations only.
            (
                "hSD21-001〈熱千めら〉と〈熱千めら〉と〈大空スバル〉",
                "hSD21-001〈Mera〉, 〈Mera?〉, 〈Oozora Subaru〉",
            ),
            # The translation lost or gained a citation.
            ("〈熱千めら〉", "Mera"),
            ("〈熱千めら〉", "〈Mera〉 and 〈Mera〉"),
        ],
    )
    def test_an_ambiguous_unit_is_reported_not_guessed(self, source, value):
        assert rename(source, value, "art_effect", self.NAMES) == (value, 0, False)

    def test_card_numbers_identify_a_citation_in_a_reordered_sentence(self):
        """Taken from hBP08-019's Q&A, where Spanish names the holomem before the tool."""
        text, count, settled = rename(
            "hBP01-114〈石の斧〉が付いているhBP08-019〈ラオーラ・パンテーラ〉",
            "hBP08-019 〈Raora?〉 con hBP01-114 〈石の斧〉",
            "qa",
            {"ラオーラ・パンテーラ": "Raora Panthera"},
        )

        assert text == "hBP08-019 〈Raora Panthera〉 con hBP01-114 〈石の斧〉"
        assert (count, settled) == (1, True)

    def test_the_former_spelling_identifies_a_citation_with_no_number(self):
        text, count, settled = rename(
            "hBP09-094〈大空警察〉で〈ラオーラ・パンテーラ〉を選ぶ",
            "chose 〈Raora Pantera〉 with hBP09-094 〈Oozora Police〉",
            "qa",
            {"ラオーラ・パンテーラ": "Raora Panthera"},
            {"ラオーラ・パンテーラ": "Raora Pantera"},
        )

        assert text == "chose 〈Raora Panthera〉 with hBP09-094 〈Oozora Police〉"
        assert (count, settled) == (1, True)

    def test_the_same_word_elsewhere_is_not_a_name(self):
        """A real art name, `正義のピンクパンサー`: here `pantera` is just a panther."""
        value = "La pantera rosa de la justicia"

        assert rename(
            "正義のピンクパンサー",
            value,
            "art_name",
            {"ラオーラ・パンテーラ": "Raora Panthera"},
            {"ラオーラ・パンテーラ": "Raora Pantera"},
        ) == (value, 0, True)

    def test_other_names_are_left_alone(self):
        value = "〈大空スバル〉 gets +20"

        assert rename("〈大空スバル〉は+20", value, "art_effect", self.NAMES) == (
            value,
            0,
            True,
        )

    def test_qa_changes_only_question_and_answer(self):
        """`related_cards.raw_html` is source markup, and its Japanese is data."""
        markup = {"card_number": ["hSD21-001"], "raw_html": "[hSD21-001 ： 熱千めら]"}
        source = {"question": "〈熱千めら〉は？", "answer": "はい", "related_cards": markup}
        value = {"question": "〈Mera〉?", "answer": "Yes", "related_cards": markup}

        out, count, settled = rename(source, value, "qa", self.NAMES)

        assert out == {**value, "question": "〈Achichi Mela〉?"}
        assert (count, settled) == (1, True)

    def test_the_pass_applies_it_reports_leftovers_and_is_idempotent(self):
        entries = {
            "card_name:a": "Achi Mela",
            "art_effect:b": "〈Kyoko〉 or 〈Mera〉",
            "art_effect:not-in-the-build": "〈Mera〉",
        }
        sources = {
            "card_name:a": "熱千めら",
            "art_effect:b": "〈熱千めら〉か〈百灯キョーコ〉",
        }

        changed, report = normalise_locale(
            entries, "en", names=self.NAMES, sources=sources
        )
        again, _ = normalise_locale(
            {**entries, **changed}, "en", names=self.NAMES, sources=sources
        )

        assert changed == {"card_name:a": "Achichi Mela"}
        assert report.unresolved == ["art_effect:b"]
        assert again == {}

    def test_every_renamed_name_is_decided_in_the_glossary(self):
        """An undecided name displays as Japanese, so listing one would undo a translation."""
        entries = Glossary.load("names").entries

        for name in RENAMED:
            for locale in ("en", "es", "id", "ko", "tc", "th"):
                assert name in entries and entries[name].has(locale), (name, locale)


class TestJapaneseLeftInAChineseRuling:
    """`推し` and `エール` left standing in Chinese Q&A (#81)."""

    def test_a_ruling_gets_the_word_the_cards_use(self):
        entries = {"qa:1": {"question": "自己的推しholomen有2張エール嗎？", "answer": "可以。"}}
        changed, _ = normalise_locale(entries, "tc")

        assert changed["qa:1"]["question"] == "自己的推holomen有2張應援嗎？"
        assert normalise_locale(changed, "tc")[0] == {}

    def test_card_text_is_left_alone(self):
        assert normalise_locale({"ability_text:1": "自己的推しHolomen"}, "tc")[0] == {}

    def test_no_chinese_name_contains_either_word(self):
        """Or the rule would rewrite a name a ruling cites."""
        names = Glossary.load("names")
        spelled = [names.display(key, "tc") for key in names.entries]

        assert not [name for name in spelled for wrong, _ in QA_RULES["tc"] if wrong in name]
