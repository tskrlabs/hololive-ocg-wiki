"""Fetch the list of card ids from the official site.

Ported from v1's `1-grab-card-id-list.py`. The scraping logic — how `max_page` is dug
out of an inline `var max_page = 57;` script, and how ids are pulled from `?id=` hrefs —
is preserved exactly. Only the file I/O and progress reporting changed.
"""

from __future__ import annotations

import json
import re
from typing import Callable

import requests
from bs4 import BeautifulSoup

from ..paths import card_ids_file, ensure_dirs
from .report import ScrapeReport, now

CARD_SEARCH_URL = "https://hololive-official-cardgame.com/cardlist/cardsearch"
CARD_LIST_PAGE_URL = "https://hololive-official-cardgame.com/cardlist/cardsearch_ex?page="


def get_max_page(html: str) -> int:
    """Read the page count out of the card search page's inline script.

    The site renders `var max_page = 57;` into a <script> tag rather than exposing it in
    the markup, so this parses the assignment out of the script body.
    """
    soup = BeautifulSoup(html, "html.parser")

    scripts = soup.find_all("script")
    max_page = 1

    for script in scripts:
        if script.string and "max_page" in script.string:
            script_content = script.string
            max_page_line = [
                line for line in script_content.split("\n") if "max_page" in line
            ]
            if max_page_line:
                max_page = int(max_page_line[0].split("=")[1].strip("; "))
                break

    return max_page


def parse_total(html: str) -> int | None:
    """The total the site prints for the whole list: `検索結果<…>3338<…>件`.

    None if it is not there, which `ScrapeReport` treats as "cannot prove completeness"
    rather than as zero.
    """
    text = BeautifulSoup(html, "html.parser").get_text()
    match = re.search(r"検索結果\s*([\d,]+)\s*件", text)
    return int(match.group(1).replace(",", "")) if match else None


def fetch_card_ids(
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[list[str], ScrapeReport]:
    """Walk every card-list page and collect the card ids.

    Args:
        on_progress: called with (page, max_page) after each page.

    Returns:
        Card ids in site order, and a record of whether the walk saw the whole list. Ids
        are not deduplicated — v1 did not deduplicate either, and they are unique in
        practice. A page that fails is recorded rather than raised, as before: the cards
        that were listed are still good, and only the record needs to know.
    """
    listed_at = now()
    first = requests.get(CARD_SEARCH_URL)
    max_page = get_max_page(first.text)
    card_ids: list[str] = []
    failed_pages: list[int] = []

    for page in range(1, max_page + 1):
        response = requests.get(CARD_LIST_PAGE_URL + str(page))
        if response.status_code != 200:
            failed_pages.append(page)
        soup = BeautifulSoup(response.text, "html.parser")
        for card in soup.find_all("a"):
            href = card.get("href")
            if href and "?id=" in href:
                id_part = href.split("?id=")[1]
                if "&" in id_part:
                    card_id = id_part.split("&")[0]
                else:
                    card_id = id_part
                card_ids.append(card_id)

        if on_progress:
            on_progress(page, max_page)

    return card_ids, ScrapeReport(
        listed_at=listed_at,
        listed=len(set(card_ids)),
        stated_total=parse_total(first.text),
        failed_pages=failed_pages,
    )


def save_card_ids(card_ids: list[str]) -> None:
    ensure_dirs()
    card_ids_file().write_text(
        json.dumps(card_ids, indent=2) + "\n", encoding="utf-8"
    )


def load_card_ids() -> list[str]:
    path = card_ids_file()
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))
