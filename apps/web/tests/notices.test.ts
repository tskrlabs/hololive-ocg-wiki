/**
 * @vitest-environment happy-dom
 *
 * The event rules: which notice explains which filter, and what a reader is shown (ADR 0015).
 *
 * The compatibility cases are the ones worth keeping: the site and the notices file are
 * published separately, so each has to work with the other's previous version.
 */

import { mount } from "@vue/test-utils";
import { computed, nextTick, ref, watch } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";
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

const translate = (key: string) => key;
const applied = ref({ set: "" });
const fetched = vi.fn();
const states = new Map<string, unknown>();

Object.assign(globalThis, {
  ref,
  computed,
  watch,
  useState: (key: string, init: () => unknown) => {
    if (!states.has(key)) states.set(key, ref(init()));
    return states.get(key);
  },
  useI18n: () => ({ locale: ref("en"), t: translate }),
  useLocalePath: () => (path: string) => `/en${path}`,
  useFilter: () => ({ filter: applied }),
  $fetch: fetched,
});

const { useNotices } = await import("../app/composables/notices");
Object.assign(globalThis, { useNotices });
const NoticeBox = (await import("../app/components/notices/NoticeBox.vue")).default;
const NoticeText = (await import("../app/components/notices/NoticeText.vue")).default;

const settle = async () => {
  await new Promise((resolve) => setTimeout(resolve));
  await nextTick();
};
const mountBox = () =>
  mount(NoticeBox, {
    global: {
      components: { NoticeText },
      stubs: { NuxtLink: { props: ["to"], template: '<a :href="to"><slot /></a>' } },
      mocks: { $t: translate },
    },
  });

describe("the box above the results", () => {
  beforeEach(() => {
    states.clear();
    applied.value = { set: "" };
    fetched.mockReset();
    fetched.mockResolvedValue({ notices: [current] });
  });

  it("asks for nothing until a set is picked, then appears and goes away with it", async () => {
    const box = mountBox();
    await settle();
    expect(fetched).not.toHaveBeenCalled();
    expect(box.find("aside").exists()).toBe(false);

    applied.value = { set: CUP };
    await settle();
    expect(box.find("aside").exists()).toBe(true);
    expect(box.text()).toContain("*English");
    expect(box.text()).toContain("※日本語");
    expect(box.html()).toContain("cardlist/?id=3331");
    expect(box.html()).toContain("/en/event-rules#sele10_teaching");

    applied.value = { set: "" };
    await settle();
    expect(box.find("aside").exists()).toBe(false);
    box.unmount();
  });

  it("stays away for another set", async () => {
    applied.value = { set: "ブースターパック グローリー・エコー" };
    const box = mountBox();
    await settle();
    expect(box.find("aside").exists()).toBe(false);
    box.unmount();
  });

  it("shows nothing when the fetch fails, and leaves the results alone", async () => {
    fetched.mockRejectedValue(new Error("offline"));
    applied.value = { set: CUP };
    const box = mountBox();
    await settle();
    expect(box.find("aside").exists()).toBe(false);
    box.unmount();
  });

  it("renders notice text as text", async () => {
    const hostile = { ...current, translations: { ja: { name: "x", body: "<b>太字</b>" } } };
    fetched.mockResolvedValue({ notices: [hostile] });
    applied.value = { set: CUP };
    const box = mountBox();
    await settle();
    expect(box.find("b").exists()).toBe(false);
    expect(box.text()).toContain("<b>太字</b>");
    box.unmount();
  });
});
