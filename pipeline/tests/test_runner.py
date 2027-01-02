"""Tests for the Poe step, with a fake client. No network and no key.

It is the fallback now (ADR 0016), which is when a path like this rots unnoticed.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import openai
import pytest
from test_handoff import reply_to

from holo_data.glossary import Entry, Glossary
from holo_data.translate import runner
from holo_data.translate.cache_v2 import TranslationCacheV2
from holo_data.translate.mask_table import Restorer, combined_table
from holo_data.translate.units import Unit

NAMES = Glossary(
    kind="names",
    entries={"白上フブキ": Entry(key="白上フブキ", translations={"en": "Shirakami Fubuki"})},
)
UNITS = [
    Unit("art_effect", "〈白上フブキ〉のHPを回復する。"),
    Unit("art_effect", "相手のライフを減らす。"),
    Unit("art_name", "こんこん"),
]


class FakePoe:
    """Answers every prompt with `reply(prompt)`, and keeps what it was asked."""

    def __init__(self, reply=lambda prompt: json.dumps(reply_to(prompt))):
        self.reply = reply
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=self)

    async def create(self, *, model, messages):
        self.requests.append({"model": model, "prompt": messages[0]["content"]})
        message = SimpleNamespace(content=self.reply(messages[0]["content"]))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )


@pytest.fixture()
def run(monkeypatch):
    monkeypatch.setenv("POE_API_KEY", "not-a-key")

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(runner.asyncio, "sleep", no_wait)

    def go(client, cache, **kwargs):
        monkeypatch.setattr(openai, "AsyncOpenAI", lambda **_: client)
        return asyncio.run(
            runner.run_locale(
                UNITS, cache, combined_table(NAMES), Restorer(NAMES), "en", **kwargs
            )
        )

    return go


def test_replies_land_with_names_restored_and_the_model_recorded(run):
    cache = TranslationCacheV2()
    report = run(FakePoe(), cache, model="some-model")

    assert report.units_translated == 3
    assert report.total_tokens == 30  # two kinds, two calls
    entry = cache.get("en", UNITS[0].key)
    assert (entry.value, entry.model) == ("T Shirakami Fubuki", "some-model")


def test_the_default_model_is_recorded_too(run):
    cache = TranslationCacheV2()
    client = FakePoe()
    run(client, cache)
    assert cache.get("en", UNITS[2].key).model == client.requests[0]["model"]


def test_the_term_list_is_in_every_prompt(run):
    client = FakePoe()
    run(client, TranslationCacheV2(), terms=[("ライフ", "Life")])
    assert all("ライフ → Life" in request["prompt"] for request in client.requests)


def test_ids_stay_positional(run):
    """An API reply answers its own request, so a longer id would buy nothing."""
    client = FakePoe()
    run(client, TranslationCacheV2())
    assert '"0": ' in client.requests[0]["prompt"]


def test_a_lost_placeholder_leaves_only_that_string_waiting(run):
    cache = TranslationCacheV2()
    report = run(
        FakePoe(lambda p: json.dumps({k: "no name" for k in reply_to(p)})), cache
    )
    assert [u.key for u in cache.stale("en", UNITS)] == [UNITS[0].key]
    assert report.units_failed == 1
    assert "dropped 1 placeholder" in report.failures[0]


def test_an_unusable_reply_is_retried_then_reported(run):
    client = FakePoe(lambda p: "I cannot do that.")
    cache = TranslationCacheV2()
    report = run(client, cache)
    assert len(client.requests) == 2 * runner.DEFAULT_MAX_RETRIES
    assert report.batches_failed == 2
    assert cache.count() == 0


def test_only_waiting_strings_are_sent(run):
    cache = TranslationCacheV2()
    cache.put("en", UNITS[0], "By hand", source="manual")
    client = FakePoe()
    run(client, cache)
    assert cache.get("en", UNITS[0].key).value == "By hand"
    assert not any("[[N0]]のHP" in r["prompt"] for r in client.requests)


def test_no_key_is_an_error(run, monkeypatch):
    monkeypatch.delenv("POE_API_KEY")
    with pytest.raises(ValueError, match="POE_API_KEY"):
        run(FakePoe(), TranslationCacheV2())


def test_korean_particles_fit_the_name(run, monkeypatch):
    """The same step as the file import: both put names back through `unmask`."""
    cache = TranslationCacheV2()
    client = FakePoe(lambda p: json.dumps({k: "〈[[N0]]〉을(를) " for k in reply_to(p)}))
    monkeypatch.setattr(openai, "AsyncOpenAI", lambda **_: client)
    names = Glossary(
        kind="names", entries={"フブキ": Entry(key="フブキ", translations={"ko": "후부키"})}
    )
    unit = Unit("art_effect", "〈フブキ〉を選ぶ。")
    asyncio.run(
        runner.run_locale([unit], cache, combined_table(names), Restorer(names), "ko")
    )
    assert cache.get("ko", unit.key).value == "〈후부키〉를 "
