/**
 * The event rules: which notice explains which filter, and what a reader is shown (ADR 0015).
 *
 * The compatibility cases are the ones worth keeping: the site and the notices file are
 * published separately, so each has to work with the other's previous version.
 */

import { describe, expect, it } from "vitest";
import type { ArchivedNotice, Notice } from "@holo/schema";

import {
  noticeAnchor,
  noticeDates,
  noticeEvent,
  noticesForSet,
  noticeText,
  officialNoticeUrl,
  pastOnly,
} from "../app/composables/notices";

const CUP = "【使用可能カード】セレクションカップ";

/** Exactly the shape published before ADR 0015: no dates, no event names. */
const legacy: Notice = {
  id: "3331",
  image_key: "sele10/sele10_teaching",
  source_image_url: "https://example.invalid/a.png",
  card_sets: [CUP],
  translations: {
    ja: { name: "デッキ構築ルール", body: "※日本語\n二行目" },
    en: { name: "Deck Construction Rules", body: "*English" },
  },
};
const current: Notice = {
  ...legacy,
  event_names: { ja: "セレクションカップ", en: "Selection Cup" },
  first_seen: "2026-12-26",
  last_seen: "2026-12-26",
};
const ended: ArchivedNotice = {
  key: "sele09_teaching",
  official_ids: ["2459"],
  image_key: "sele09/sele09_teaching",
  source_image_url: "https://example.invalid/b.png",
  card_sets: [CUP],
  translations: { ja: { name: "デッキ構築ルール", body: "※以前" } },
  first_seen: "2026-09-18",
  last_seen: "2026-10-24",
  ended_on: "2026-11-18",
};

describe("reading a notice", () => {
  it("reads the file that was live before the archive existed", () => {
    expect(noticeEvent(legacy, "en")).toBe("セレクションカップ");
    expect(noticeDates(legacy, "en")).toBeNull();
    expect(noticeAnchor(legacy)).toBe("sele10_teaching");
    expect(noticeText(legacy, "en").body).toBe("*English");
  });

  it("names the event and the days it was seen", () => {
    expect(noticeEvent(current, "en")).toBe("Selection Cup");
    expect(noticeDates(current, "en")).toBe("Dec 26, 2026");
    expect(noticeDates(ended, "en")).toBe("Sep 18, 2026 – Oct 24, 2026");
  });

  it("says when there is no translation instead of passing Japanese off as one", () => {
    const text = noticeText(ended, "th");
    expect(text.body).toBeNull();
    expect(text.original.body).toBe("※以前");
  });

  it("links an ended notice to the card list, never to an id that may be reused", () => {
    expect(officialNoticeUrl(current)).toContain("?id=3331");
    expect(officialNoticeUrl(ended)).not.toContain("id=");
  });
});

describe("choosing notices", () => {
  it("matches on the official card_sets tag and nothing else", () => {
    expect(noticesForSet([current], CUP)).toHaveLength(1);
    expect(noticesForSet([current], "セレクションカップ")).toEqual([]);
    expect(noticesForSet([current], "")).toEqual([]);
  });

  it("does not list a notice as past while it is current", () => {
    const stale = { ...ended, image_key: current.image_key, translations: current.translations };
    expect(pastOnly([ended, stale], [current])).toEqual([ended]);
  });
});
