"""Did this scrape read the whole official list?

`build` marks a rules notice as ended when it is no longer listed, and "not listed" is only
evidence if the whole list was read. The scraper is tolerant on purpose: a list page that
fails yields no ids, and a card page that raises is skipped. Either way the result looks
like a slightly shorter list. So `scrape` records what it read, and `build` ends nothing
unless the record says the read was complete.

The strongest check comes from the site: the search page prints its own total
(検索結果3338件). If the ids collected do not add up to it, something was missed.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ..paths import ensure_dirs, scrape_report_file

# The official site is Japanese and announces by Japanese date, so "the day we saw it" is
# the day it was there.
SITE_TZ = ZoneInfo("Asia/Tokyo")


@dataclass
class ScrapeReport:
    listed_at: str
    """When the id list was read, UTC ISO. Not when the card pages were."""

    listed: int
    """Distinct ids collected."""

    stated_total: int | None = None
    """What the official site says the total is. None if it no longer prints one."""

    failed_pages: list[int] = field(default_factory=list)

    fetched: int | None = None
    """Entries whose page was read. None until the card pages have been fetched."""

    unread: list[str] = field(default_factory=list)
    """Listed ids whose page did not load."""

    @property
    def seen_on(self) -> date:
        moment = datetime.fromisoformat(self.listed_at.replace("Z", "+00:00"))
        return moment.astimezone(SITE_TZ).date()

    def problems(self) -> list[str]:
        """Why this scrape cannot show that something is gone. Empty means it can."""
        found: list[str] = []
        if not self.listed:
            found.append("the official list came back empty")
        if self.failed_pages:
            found.append(f"{len(self.failed_pages)} list page(s) failed to load")
        if self.stated_total is None:
            # Without the site's own number there is no independent check, and a wrong
            # "ended" is published. Holding is visible and costs nothing.
            found.append("the official site's total could not be read")
        elif self.stated_total != self.listed:
            found.append(
                f"the official site says {self.stated_total} entries, "
                f"{self.listed} were listed"
            )
        if self.fetched is None:
            found.append("the entry pages were not fetched")
        elif self.unread or self.fetched != self.listed:
            missing = max(len(self.unread), self.listed - self.fetched)
            found.append(f"{missing} listed page(s) were not read")
        return found


def now() -> str:
    return (
        datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )


def record_pages(
    report: ScrapeReport, card_ids: list[str], raw: list[dict[str, Any]]
) -> None:
    """Fill in the second half: which listed entries were actually read."""
    read = {entry["id"] for entry in raw if entry.get("name") and entry.get("raw_html")}
    report.fetched = len(read)
    report.unread = sorted(set(card_ids) - read)


def save(report: ScrapeReport) -> None:
    ensure_dirs()
    scrape_report_file().write_text(
        json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8"
    )


def load() -> ScrapeReport | None:
    """The last scrape's record, or None for a scrape made before this existed."""
    path = scrape_report_file()
    if not path.exists():
        return None
    return ScrapeReport(**json.loads(path.read_text(encoding="utf-8")))
