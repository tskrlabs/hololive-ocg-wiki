"""Tests for translating through files: `export-translations` and `import-translations`.

One property matters more than the rest: **a reply never attaches to the wrong text.** The
replies come back as loose files, later, from someone who could not see what the ids mean.
So most of these tests break something between the export and the import, and check that the
cache file is byte for byte what it was.

They run the real commands on a small card set in a temporary directory.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from holo_data import cli, corrections, glossary, paths, transform
from holo_data.translate import cache_v2, handoff
from holo_data.translate.cache_v2 import TranslationCacheV2
from holo_data.translate.units import Unit, collect, unit_key

MODEL = "test-model-1"

QA = {
    "title": "Q1（2026.01.01）",
    "question": "〈白上フブキ〉のアーツは使えますか？",
    "answer": "はい、デッキを引きます。",
    "related_cards": {"raw_html": "[h-1 ： 白上フブキ]", "card_number": ["h-1"]},
}
CARDS = [
    {
        "card_number": "h-1",
        "image_key": "h/1",
        "card_type_code": "character",
        "translations": {
            "ja": {
                "name": "白上フブキ",
                "ability_text": "自分のデッキを1枚引く。",
                "arts": [
                    {"name": "こんこん", "effect": "〈白上フブキ〉のHPを回復する。"},
                    {"name": "きつね", "effect": "相手のライフを減らす。"},
                ],
                "qa_items": [QA],
            }
        },
    }
]


@pytest.fixture()
def work(tmp_path, monkeypatch):
    """A tiny pipeline: scrape, glossary, term list and an empty cache."""
    root = tmp_path / "repo"
    for name in ("DATA_DIR", "LOCALES_DIR", "BUILD_DIR", "NOTICES_DIR", "WEBP_DIR"):
        monkeypatch.setattr(paths, name, root / name)
    monkeypatch.setattr(paths, "REPO_ROOT", root)
    monkeypatch.setattr(cache_v2, "LOCALES_DIR", root / "LOCALES_DIR")
    for module in (paths, corrections):
        monkeypatch.setattr(module, "CORRECTIONS_DIR", root / "corrections")
    monkeypatch.setattr(glossary, "GLOSSARY_DIR", root / "glossary")
    for folder in ("corrections", "glossary"):
        (root / folder).mkdir(parents=True)
    paths.ensure_dirs()

    write_glossary(root, {"en": "Shirakami Fubuki", "tc": "白上吹雪"})
    write_terms(root, "deck")
    transform.save_i18n(CARDS)
    return tmp_path


def write_glossary(root: Path, fubuki: dict[str, str]) -> None:
    for kind, entries in (
        ("names", {"白上フブキ": {"translations": fubuki}}),
        ("tags", {}),
    ):
        (root / "glossary" / f"{kind}.json").write_text(
            json.dumps({"entries": entries}), encoding="utf-8"
        )


def write_terms(root: Path, deck: str) -> None:
    def choice(use, *others):
        return {
            "use": use,
            "wordings": [{"text": use, "listed": True}, *({"text": o} for o in others)],
        }

    (root / "glossary" / "terms.json").write_text(
        json.dumps(
            {
                "terms": [
                    {
                        "id": "deck",
                        "source": "デッキ",
                        "match": "デッキ",
                        "locales": {"en": choice(deck, "pile"), "tc": choice("牌庫", "牌組")},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def run(*args, ok: bool = True) -> str:
    result = CliRunner().invoke(cli.app, [str(a) for a in args])
    assert (result.exit_code == 0) is ok, result.output
    return result.output


def export(work, name="run", *args) -> Path:
    run("export-translations", "--dir", work / name, *args)
    return work / name


def reply_to(prompt: str, say="T") -> dict:
    """A well-formed reply: every placeholder kept, every field returned."""
    sent = json.loads(prompt[prompt.index("```json\n") + 8 : prompt.rindex("```")])

    def translate(value):
        if isinstance(value, dict) and "text" in value:
            value = value["text"]
        if isinstance(value, dict):
            return {
                k: translate(v) if k in ("question", "answer") else v
                for k, v in value.items()
            }
        return " ".join([say, *re.findall(r"\[\[N\d+\]\]", value)])

    return {id_: translate(value) for id_, value in sent.items()}


def prompts(job: Path) -> list[Path]:
    return sorted((job / "job" / "prompts").rglob("*.txt"))


def reply_path(job: Path, prompt: Path) -> Path:
    relative = prompt.relative_to(job / "job" / "prompts").with_suffix(".json")
    return job / "job" / "replies" / relative


def answer(job: Path) -> None:
    for prompt in prompts(job):
        reply = reply_to(prompt.read_text(encoding="utf-8"), prompt.parent.name)
        write(reply_path(job, prompt), reply)


def write(path: Path, reply) -> None:
    path.write_text(json.dumps(reply, ensure_ascii=False), encoding="utf-8")


def find(job: Path, locale: str, kind: str) -> Path:
    return next(p for p in prompts(job) if p.parent.name == locale and kind in p.name)


def do_import(job: Path, *args, ok: bool = True) -> str:
    return run("import-translations", job, "--model", MODEL, *args, ok=ok)


def cache_bytes() -> bytes | None:
    path = cache_v2.cache_v2_file()
    return path.read_bytes() if path.exists() else None


def unit(kind: str, value) -> Unit:
    return Unit(kind=kind, value=value)


def key(kind: str, value) -> str:
    return unit_key(kind, value)


class TestExport:
    def test_it_writes_prompts_for_every_language_and_no_cache(self, work):
        job = export(work)

        assert {p.parent.name for p in prompts(job)} == {"tc", "en", "ko", "id", "th", "es"}
        assert cache_bytes() is None

    def test_the_translators_folder_holds_only_what_it_needs(self, work):
        """Above all, not the manifest: it is ours, and it lists what the ids mean."""
        job = export(work)

        assert {p.name for p in job.iterdir()} == {"job", "manifest.json"}
        assert {p.name for p in (job / "job").iterdir()} == {
            "INSTRUCTIONS.md", "prompts", "replies",
        }
        assert not [p for p in (job / "job" / "replies").rglob("*") if p.is_file()]

    def test_no_existing_translation_reaches_the_folder(self, work):
        cache = TranslationCacheV2()
        cache.put("en", unit("art_name", "こんこん"), "EXISTING-KONKON")
        cache.put("ko", unit("ability_text", "自分のデッキを1枚引く。"), "EXISTING-KO")
        cache.save()

        job = export(work)

        text = "".join(
            p.read_text(encoding="utf-8") for p in (job / "job").rglob("*") if p.is_file()
        )
        assert "EXISTING" not in text
        assert "Shirakami Fubuki" not in text

    def test_q_and_a_is_always_included(self, work):
        """`translate-units` leaves it out by default, and `build` then never passes."""
        assert find(export(work), "en", "qa")

    def test_each_prompt_has_the_term_list_of_its_language(self, work):
        job = export(work)
        assert "デッキ → deck" in find(job, "en", "ability_text").read_text("utf-8")
        assert "デッキ → 牌庫" in find(job, "tc", "ability_text").read_text("utf-8")

    def test_a_translated_string_is_not_exported(self, work):
        cache = TranslationCacheV2()
        for u in collect(CARDS).values():
            cache.put("en", u, "done")
        cache.save()

        assert "en" not in {p.parent.name for p in prompts(export(work))}

    def test_dry_run_counts_and_writes_nothing(self, work):
        output = run("export-translations", "--dir", work / "run", "--dry-run")
        assert "en: 7 text(s) to translate" in output
        assert not (work / "run").exists()

    def test_it_refuses_a_folder_inside_the_repo(self, work):
        """A translator started there could read the cache, and would load repo rules."""
        output = run(
            "export-translations", "--dir", paths.REPO_ROOT / "job", ok=False
        )
        assert "inside the repo" in output

    def test_it_never_replaces_a_job_that_may_hold_replies(self, work):
        export(work)
        assert "already holds a job" in run(
            "export-translations", "--dir", work / "run", ok=False
        )


class TestImport:
    def test_good_replies_land_with_their_names_and_model(self, work):
        job = export(work)
        answer(job)
        do_import(job)

        cache = TranslationCacheV2.load()
        effect = cache.get("en", key("art_effect", "〈白上フブキ〉のHPを回復する。"))
        assert effect.value == "en Shirakami Fubuki"
        assert effect.model == MODEL
        assert effect.source == "machine"
        assert all(not cache.stale(loc, collect(CARDS).values()) for loc in ("en", "th"))

    def test_the_model_name_is_required(self, work):
        job = export(work)
        answer(job)
        run("import-translations", job, ok=False)
        run("import-translations", job, "--model", " ", ok=False)
        assert cache_bytes() is None

    def test_importing_twice_changes_nothing(self, work):
        job = export(work)
        answer(job)
        do_import(job)
        before = cache_bytes()

        output = do_import(job)

        assert cache_bytes() == before
        assert "0 of 7 accepted, 0 rejected, 7 already translated" in output

    def test_a_second_import_does_not_take_a_changed_reply(self, work):
        """The first answer is in the cache, perhaps normalised since. It stands."""
        job = export(work)
        answer(job)
        do_import(job)
        before = cache_bytes()
        prompt = find(job, "en", "ability_text")
        write(reply_path(job, prompt), reply_to(prompt.read_text("utf-8"), "OTHER"))

        run("import-translations", job, "--model", "another-model")

        assert cache_bytes() == before

    def test_dry_run_checks_and_writes_nothing(self, work):
        job = export(work)
        answer(job)
        assert "7 of 7 accepted" in do_import(job, "--dry-run")
        assert cache_bytes() is None
        assert not (job / "rejects.json").exists()

    def test_a_manual_entry_made_meanwhile_is_kept(self, work):
        """Both homes of one: the committed file, and an entry of the cache's own."""
        job = export(work)
        answer(job)
        (corrections.CORRECTIONS_DIR / "en.json").write_text(
            json.dumps(
                {
                    "locale": "en",
                    "corrections": [
                        {"kind": "art_name", "source": "こんこん", "value": "By hand"}
                    ],
                }
            ),
            encoding="utf-8",
        )
        cache = TranslationCacheV2()
        cache.put("tc", unit("art_name", "きつね"), "手寫", source="manual")
        cache.save()

        do_import(job)

        after = TranslationCacheV2.load()
        assert after.get("en", key("art_name", "こんこん")).value == "By hand"
        kept = after.get("tc", key("art_name", "きつね"))
        assert (kept.value, kept.source, kept.model) == ("手寫", "manual", None)

    def test_a_manual_entry_is_kept_even_with_a_stale_hash(self, work):
        """`stale` lists it for a person. A file import must not settle it."""
        job = export(work)
        answer(job)
        cache = TranslationCacheV2()
        cache.put("en", unit("art_name", "こんこん"), "By hand", source="manual")
        cache.get("en", key("art_name", "こんこん")).source_hash = "0" * 64
        cache.save()

        do_import(job)

        after = TranslationCacheV2.load().get("en", key("art_name", "こんこん"))
        assert after.value == "By hand"

    def test_entries_translated_meanwhile_are_kept(self, work):
        job = export(work)
        answer(job)
        cache = TranslationCacheV2()
        cache.put("en", unit("art_name", "こんこん"), "From Poe", model="gpt-5.4")
        cache.put("en", unit("qa", QA), {**QA, "answer": "old"}, source="legacy")
        cache.save()

        do_import(job)

        after = TranslationCacheV2.load()
        assert after.get("en", key("art_name", "こんこん")).value == "From Poe"
        assert after.get("en", key("qa", QA)).value["answer"] == "old"
        assert after.get("en", key("qa", QA)).source == "legacy"


class TestImportRefuses:
    """Something moved between the export and the import. All or nothing: nothing."""

    def refuse(self, job: Path, reason: str) -> None:
        before = cache_bytes()
        output = do_import(job, ok=False)
        assert "nothing was written" in output
        assert reason in output
        assert cache_bytes() == before
        assert not (job / "rejects.json").exists()

    @pytest.fixture()
    def job(self, work):
        job = export(work)
        answer(job)
        return job

    def test_a_changed_name_in_the_glossary(self, job):
        """The prompt is identical; only what the placeholder becomes has moved."""
        write_glossary(paths.REPO_ROOT, {"en": "Someone Else", "tc": "白上吹雪"})
        self.refuse(job, "glossary")

    def test_a_changed_term_list(self, job):
        write_terms(paths.REPO_ROOT, "library")
        self.refuse(job, "term list")

    def test_a_changed_string(self, job):
        cards = json.loads(json.dumps(CARDS))
        cards[0]["translations"]["ja"]["ability_text"] = "自分のデッキを2枚引く。"
        transform.save_i18n(cards)
        self.refuse(job, "gone from the scrape or have changed")

    def test_a_removed_string(self, job):
        cards = json.loads(json.dumps(CARDS))
        cards[0]["translations"]["ja"]["arts"].pop()
        transform.save_i18n(cards)
        self.refuse(job, "gone from the scrape or have changed")

    def test_changed_prompt_instructions(self, job, monkeypatch):
        from holo_data.translate import prompts_v2

        monkeypatch.setattr(prompts_v2, "_HEADER", prompts_v2._HEADER + "新規則\n")
        self.refuse(job, "different prompt")

    def test_an_edited_prompt_file(self, job):
        prompt = prompts(job)[0]
        prompt.write_text(prompt.read_text("utf-8") + "be funny", encoding="utf-8")
        self.refuse(job, "was edited")

    def test_ids_that_no_longer_fit(self, job):
        """A manifest whose ids point at each other's strings."""
        path = job / "manifest.json"
        manifest = json.loads(path.read_text("utf-8"))
        ids = next(f["ids"] for f in manifest["files"] if len(f["ids"]) > 1)
        first, second = list(ids)[:2]
        ids[first], ids[second] = ids[second], ids[first]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.refuse(job, "ids no longer match")

    def test_a_missing_manifest(self, job):
        (job / "manifest.json").unlink()
        assert "no manifest" in do_import(job, ok=False)
        assert cache_bytes() is None

    def test_a_string_added_since_is_not_a_reason(self, job):
        """Nothing in the job refers to it. It simply waits for the next export."""
        cards = json.loads(json.dumps(CARDS))
        cards.append(
            {
                "card_number": "h-2",
                "image_key": "h/2",
                "translations": {"ja": {"name": "新しい", "ability_text": "新しい効果。"}},
            }
        )
        transform.save_i18n(cards)

        do_import(job)

        cache = TranslationCacheV2.load()
        assert cache.get("en", key("ability_text", "自分のデッキを1枚引く。"))
        assert cache.get("en", key("ability_text", "新しい効果。")) is None


class TestOneBadReply:
    """Costs its own strings and no others."""

    @pytest.fixture()
    def job(self, work):
        job = export(work)
        answer(job)
        return job

    def test_swapped_files_attach_to_nothing(self, job):
        """With positional ids both files parse, both match, and every text is wrong."""
        one, two = (reply_path(job, find(job, "en", k)) for k in ("art_name", "art_effect"))
        a, b = one.read_bytes(), two.read_bytes()
        one.write_bytes(b)
        two.write_bytes(a)

        output = do_import(job)

        cache = TranslationCacheV2.load()
        assert cache.get("en", key("art_name", "こんこん")) is None
        assert cache.get("en", key("art_effect", "相手のライフを減らす。")) is None
        assert cache.get("en", key("ability_text", "自分のデッキを1枚引く。"))
        assert "this is the reply to en/" in output

    def test_the_same_batch_in_another_language_attaches_to_nothing(self, job):
        en, tc = (reply_path(job, find(job, loc, "ability_text")) for loc in ("en", "tc"))
        tc.write_bytes(en.read_bytes())
        do_import(job)
        cache = TranslationCacheV2.load()
        assert cache.get("tc", key("ability_text", "自分のデッキを1枚引く。")) is None

    @pytest.mark.parametrize("content", [None, "", "sorry, no", '{"0-', b"\xff\xfe"])
    def test_a_missing_or_broken_file(self, job, content):
        path = reply_path(job, find(job, "en", "art_name"))
        if content is None:
            path.unlink()
        else:
            path.write_bytes(content if isinstance(content, bytes) else content.encode())

        output = do_import(job)

        assert "en: 5 of 7 accepted, 2 rejected" in output
        assert "tc: 7 of 7 accepted" in output
        rejects = json.loads((job / "rejects.json").read_text("utf-8"))["rejects"]
        assert {r["japanese"] for r in rejects} == {"こんこん", "きつね"}

    def test_an_id_used_twice_spoils_the_file(self, job):
        """`json.loads` would keep the last one and lose a translation in silence."""
        path = reply_path(job, find(job, "en", "art_name"))
        id_ = next(iter(json.loads(path.read_text("utf-8"))))
        path.write_text(f'{{"{id_}": "A", "{id_}": "B"}}', encoding="utf-8")
        assert "more than once" in do_import(job)
        assert TranslationCacheV2.load().get("en", key("art_name", "こんこん")) is None

    @pytest.mark.parametrize(
        ("text", "reason"),
        [
            ("no name at all", "dropped 1 placeholder"),
            ("[[N0]] and [[N7]]", "invented 1 placeholder"),
            ("  ", "came back empty"),
            (["[[N0]]"], "expected a string"),
        ],
    )
    def test_bad_placeholders_and_values(self, job, text, reason):
        source = "〈白上フブキ〉のHPを回復する。"
        path = reply_path(job, find(job, "en", "art_effect"))
        reply = json.loads(path.read_text("utf-8"))
        bad = next(id_ for id_, value in reply.items() if "[[N0]]" in value)
        write(path, {**reply, bad: text})

        output = do_import(job)

        assert reason in output
        cache = TranslationCacheV2.load()
        assert cache.get("en", key("art_effect", source)) is None
        assert cache.get("en", key("art_effect", "相手のライフを減らす。"))

    @pytest.mark.parametrize(
        ("change", "reason"),
        [
            (lambda r: r.pop("answer"), "missing answer"),
            (lambda r: r.update(text="x"), "unexpected text"),
            (lambda r: r.update(answer=""), "answer came back empty"),
            (lambda r: r.update(related_cards={}), "changed related_cards"),
        ],
    )
    def test_a_damaged_q_and_a_object(self, job, change, reason):
        path = reply_path(job, find(job, "en", "qa"))
        reply = json.loads(path.read_text("utf-8"))
        change(next(iter(reply.values())))
        write(path, reply)
        assert reason in do_import(job)
        assert TranslationCacheV2.load().get("en", key("qa", QA)) is None


class TestRetry:
    def test_only_the_rejects_are_exported_again(self, work):
        job = export(work)
        answer(job)
        reply_path(job, find(job, "en", "art_name")).unlink()
        do_import(job)
        # Also waiting, but not rejected by that import.
        cards = [*CARDS, {"card_number": "h-2", "translations": {"ja": {"name": "新しい"}}}]
        transform.save_i18n(cards)

        again = export(work, "again", "--retry", job)

        manifest = handoff.Manifest.load(again)
        assert manifest.keys() == {
            ("en", key("art_name", "こんこん")), ("en", key("art_name", "きつね")),
        }
        answer(again)
        do_import(again)
        assert json.loads((again / "rejects.json").read_text("utf-8")) == {"rejects": []}
        assert TranslationCacheV2.load().get("en", key("art_name", "きつね")).model == MODEL

    def test_a_late_reply_can_be_imported_from_the_same_job(self, work):
        """A translator that stopped half way can simply go on."""
        job = export(work)
        answer(job)
        path = reply_path(job, find(job, "en", "art_name"))
        late = path.read_bytes()
        path.unlink()
        do_import(job)
        path.write_bytes(late)

        assert "en: 2 of 7 accepted, 0 rejected, 5 already" in do_import(job)
        assert json.loads((job / "rejects.json").read_text("utf-8")) == {"rejects": []}

    def test_a_job_that_was_never_imported_has_no_rejects(self, work):
        job = export(work)
        assert "import that job first" in run(
            "export-translations", "--dir", work / "again", "--retry", job, ok=False
        )


class TestCheckTermsCommand:
    def fill(self, model: str | None, value: str) -> None:
        cache = TranslationCacheV2.load()
        cache.put("en", unit("ability_text", "自分のデッキを1枚引く。"), value, model=model)
        cache.save()

    def test_it_flags_and_changes_nothing(self, work):
        self.fill(MODEL, "Draw from your pile.")
        before = cache_bytes()
        output = run("check-terms", "--locale", "en")
        assert "デッキ → deck: uses pile" in output
        assert cache_bytes() == before

    def test_old_entries_are_left_out_unless_asked_for(self, work):
        self.fill(None, "Draw from your pile.")
        assert "0 text(s) checked" in run("check-terms", "--locale", "en")
        assert "uses pile" in run("check-terms", "--locale", "en", "--all")

    def test_a_job_narrows_it_to_that_update(self, work):
        self.fill("earlier-model", "Draw from your pile.")
        job = export(work)
        answer(job)
        do_import(job)
        assert "uses pile" in run("check-terms", "--locale", "en")
        output = run("check-terms", "--locale", "en", "--job", job)
        assert "uses pile" not in output
        assert "デッキ → deck: not found in 1" in output  # the fake Q&A reply


class TestNormalisingWhatWasImported:
    """`normalise-cache` runs before `build`, so it must not need the new set to be built."""

    NEW = {
        "card_number": "h-2",
        "image_key": "h/2",
        "translations": {
            "ja": {
                "name": "新しい",
                "arts": [{"name": "雨乞い"}],
                "qa_items": [
                    {"title": "Q2", "question": "「雨乞い」は使えますか？", "answer": "はい。"}
                ],
            }
        },
    }

    def test_a_new_q_and_a_gets_the_name_on_its_new_card(self, work):
        transform.save_i18n([self.NEW])
        job = export(work, "run", "--locale", "en")
        art = {"雨乞い": "Rain Dance"}
        for prompt in prompts(job):
            reply = reply_to(prompt.read_text("utf-8"))
            for id_, value in reply.items():
                if "art_name" in prompt.name:
                    reply[id_] = art["雨乞い"]
                elif isinstance(value, dict):
                    value["question"] = 'Can I use "Praying for Rain"?'
            write(reply_path(job, prompt), reply)
        do_import(job)
        assert not paths.cards_json().exists()

        run("normalise-cache", "--write")

        qa = self.NEW["translations"]["ja"]["qa_items"][0]
        entry = TranslationCacheV2.load().get("en", key("qa", qa))
        assert entry.value["question"] == 'Can I use "Rain Dance"?'
        assert entry.model == MODEL
