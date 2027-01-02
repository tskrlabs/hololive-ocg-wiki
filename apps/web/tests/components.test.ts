/**
 * @vitest-environment happy-dom
 *
 * Components with their real composables: the wiring, which no test of a function can see.
 *
 * F-019 is why: one prop was never passed, the list stopped at 200 of 2,448 cards, and every
 * test passed.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, h, nextTick, Suspense } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { $fetch, card, global, reset, router, t } from "./helpers/nuxt";
import { useDecks } from "../app/composables/decks-states";
import { useFilter } from "../app/composables/filter-states";
import { setCardSource, useCardQuery } from "../app/composables/useCardQuery";
import { setLook } from "../app/composables/useLook";
import { useNotice } from "../app/composables/useNotice";
import { usePreferences } from "../app/composables/usePreferences";
import CardFacts from "../app/components/card/CardFacts.vue";
import CardPill from "../app/components/card/CardPill.vue";
import LimitLabel from "../app/components/deck/LimitLabel.vue";
import IconWarning from "../app/components/icons/IconWarning.vue";
import CardResults from "../app/components/home/CardResults.vue";
import CardTile from "../app/components/home/CardTile.vue";
import RuleCard from "../app/components/rules/RuleCard.vue";
import SearchField from "../app/components/site/SearchField.vue";
import StatusPage from "../app/pages/status.vue";

beforeEach(reset);

const options = { global: { ...global, components: { CardPill, LimitLabel, IconWarning } } };
const said = () => useNotice().notice.value?.text ?? "";
const open = () => {
  const decks = useDecks();
  return decks.addDeck(decks.createNewDeck("D"));
};
const button = (wrapper: ReturnType<typeof mount>, label: string) =>
  wrapper.findAll("button").find((found) => found.attributes("aria-label")?.startsWith(label))!;

describe("the card control", () => {
  const mainDeck = () => useDecks().currentDeck.value!.mainCardIds;

  it("starts a deck when none is open, and offers to name it", async () => {
    const pill = mount(CardPill, { ...options, props: { card: card() } });
    await button(pill, "Add one").trigger("click");
    expect(mainDeck()).toEqual([card().image_key]);
    expect(useNotice().notice.value?.action?.label).toBe(t("deck.nameIt"));
  });

  it("adds four at once, then counts up past four with a warning and no stop", async () => {
    open();
    const pill = mount(CardPill, { ...options, props: { card: card() } });
    await pill.findAll("button").find((found) => found.text() === "×4")!.trigger("click");
    expect(mainDeck()).toHaveLength(4);
    expect(pill.text()).not.toContain("limit");
    await button(pill, "Add one").trigger("click");
    expect(mainDeck()).toHaveLength(5);
    expect(pill.text()).toContain("limit 4");
    expect(said()).toContain("5 copies of hBP01-010, 4 allowed");
  });

  it("counts other art of the same number", async () => {
    open();
    useDecks().updateDeck(useDecks().currentId.value!, {
      mainCardIds: Array(4).fill("hBP01/hBP01-010_P"),
    });
    const pill = mount(CardPill, { ...options, props: { card: card() } });
    await button(pill, "Add one").trigger("click");
    expect(pill.text()).toContain("limit 4");
  });

  it("says nothing about a card with no limit", async () => {
    setLook({ spotlight: { generated_at: "", copy_limits: { "hBP01-010": 0 } } });
    open();
    useDecks().updateDeck(useDecks().currentId.value!, {
      mainCardIds: Array(12).fill(card().image_key),
    });
    const pill = mount(CardPill, { ...options, props: { card: card() } });
    expect(pill.text()).not.toContain("limit");
  });

  it("stops at 50, and says which section is full (#49)", async () => {
    open();
    useDecks().updateDeck(useDecks().currentId.value!, {
      mainCardIds: Array(50).fill("hBP01/hBP01-011_U"),
    });
    const pill = mount(CardPill, { ...options, props: { card: card() } });
    await button(pill, "Add one").trigger("click");
    expect(mainDeck()).toHaveLength(50);
    expect(said()).toContain("Main Deck (50/50)");
  });

  it("does not swap the oshi by itself, but offers to", async () => {
    open();
    useDecks().updateDeck(useDecks().currentId.value!, { oshiCardIds: ["hBP01/hBP01-001_OSR"] });
    const other = card({ card_type_code: "oshiCharacter", image_key: "hBP01/hBP01-002_OSR", card_number: "hBP01-002" });
    const pill = mount(CardPill, { ...options, props: { card: other } });
    await button(pill, "Add one").trigger("click");
    expect(useDecks().currentDeck.value!.oshiCardIds).toEqual(["hBP01/hBP01-001_OSR"]);
    useNotice().notice.value!.action!.run();
    expect(useDecks().currentDeck.value!.oshiCardIds).toEqual(["hBP01/hBP01-002_OSR"]);
  });

  it("never lets a near miss through to the card behind it", async () => {
    const behind = vi.fn();
    const pill = mount({ components: { CardPill }, setup: () => ({ card: card(), behind }), template: '<a @click="behind"><CardPill :card="card" /></a>' }, options);
    await pill.find("[data-pill]").trigger("click");
    expect(behind).not.toHaveBeenCalled();
  });
});

describe("a tile", () => {
  const tile = (props = {}) =>
    mount(CardTile, { ...options, props: { card: card(), index: 0, tabbable: true, building: false, ...props } });

  it("is a link to the card's own page (#39), and opens in place on a plain click", async () => {
    const link = tile().find("a");
    expect(link.attributes("href")).toBe("/en/card/hBP01/hBP01-010_C");
    await link.trigger("click");
    expect(router.push).toHaveBeenCalledWith("/en/card/hBP01/hBP01-010_C");
  });

  it("leaves a click for a new tab to the browser", async () => {
    await tile().find("a").trigger("click", { metaKey: true });
    expect(router.push).not.toHaveBeenCalled();
  });

  it("shows the original name only to a player who asked, and at once", async () => {
    const wrapper = tile();
    expect(wrapper.text()).not.toContain("ときのそら");
    usePreferences().showOriginal.value = true;
    await nextTick();
    expect(wrapper.text()).toContain("ときのそら");
    expect(wrapper.find('[lang="ja"]').exists()).toBe(true);
    usePreferences().showOriginal.value = false;
    await nextTick();
    expect(wrapper.text()).not.toContain("ときのそら");
  });

  it("is art alone in compact mode, with its name still read out", async () => {
    usePreferences().density.value = "compact";
    const wrapper = tile();
    expect(wrapper.text()).toBe("");
    expect(wrapper.find("a").attributes("aria-label")).toBe("Tokino Sora hBP01-010 C");
  });

  it("has the control only while a deck is open", () => {
    expect(tile().find("[data-pill]").exists()).toBe(false);
    expect(tile({ building: true }).find("[data-pill]").exists()).toBe(true);
  });
});

describe("the card's facts", () => {
  const facts = (over = {}) => mount(CardFacts, { ...options, props: { card: card(over) } });

  it("names a colour pair as the game does, the same whichever way it is printed", () => {
    for (const codes of [["blue", "red"], ["red", "blue"]] as const) {
      const wrapper = facts({ color_codes: [...codes] });
      expect(wrapper.text()).toContain(t("colors.blue_red"));
      expect(wrapper.findAll('img[src*="type_"]').map((img) => img.attributes("src"))).toEqual(
        codes.map((code) => `/icons/type_${code}.webp`),
      );
    }
  });

  it("shows the official id, which reports need", () => {
    expect(facts({ id: "3207" }).text()).toContain("3207");
  });
});

describe("the search field", () => {
  const source = (codes: string[]) =>
    setCardSource({
      filterOptions: async () => ({ names: [], tags: [], sets: [], set_codes: codes.map((value) => ({ value, label: value })) }),
    } as never);
  const search = async (text: string) => {
    const field = mount(SearchField, options);
    await flushPromises();
    await field.find("input").setValue(text);
    expect(useFilter().filter.value.search).toBe(""); // Not while typing.
    await field.find("form").trigger("submit");
    return field;
  };

  it("turns a set code into the filter, in the panel's draft too (ADR 0010)", async () => {
    source(["hBP01", "hBP03"]);
    const field = await search("hbp03");
    const { filter, draftFilter, hasPendingChanges } = useFilter();
    expect(filter.value).toMatchObject({ setCode: "hBP03", search: "" });
    expect(draftFilter.value.setCode).toBe("hBP03");
    expect(hasPendingChanges.value).toBe(false);
    expect(field.find("input").element.value).toBe("");
  });

  it.each(["フブキ", "hBP"])("leaves %s as a search", async (text) => {
    source(["hBP01"]);
    await search(text);
    expect(useFilter().filter.value).toMatchObject({ search: text, setCode: "" });
  });
});

describe("the card list", () => {
  const page = (number: number, total = 450) => {
    const from = (number - 1) * 200;
    return Array.from({ length: Math.min(200, total - from) }, (_, i) =>
      card({ id: String(from + i), image_key: `hBP01/c${from + i}` }));
  };
  const CardGrid = defineComponent({
    props: ["cards", "hasMore"],
    emits: ["end"],
    setup: (props) => () => h("div", { class: "grid" }, String(props.cards.length)),
  });
  const list = () =>
    mount(CardResults, { global: { ...options.global, stubs: { ...global.stubs, CardGrid, FilterTokens: true } } });
  const use = (filter: (...args: unknown[]) => Promise<unknown>) => {
    const spy = vi.fn(filter);
    setCardSource({ filter: spy } as never);
    return spy;
  };
  const working = () =>
    use(async (_f, _l, number, _n, skip) => ({ cards: page(number as number), ...(skip ? {} : { total: 450 }) }));

  it("goes on to the last card, and not past it", async () => {
    const asked = working();
    const wrapper = list();
    await flushPromises();
    for (let i = 0; i < 5; i++) {
      wrapper.findComponent(CardGrid).vm.$emit("end");
      await flushPromises();
    }
    expect(wrapper.find(".grid").text()).toBe("450");
    expect(asked).toHaveBeenCalledTimes(3);
  });

  it("keeps every loaded page when it comes back from a card (#59)", async () => {
    const asked = working();
    const first = list();
    await flushPromises();
    first.findComponent(CardGrid).vm.$emit("end");
    await flushPromises();
    first.unmount();
    const again = list();
    await flushPromises();
    expect(again.find(".grid").text()).toBe("400");
    expect(asked).toHaveBeenCalledTimes(2);
  });

  it("blames the connection and not the filters when nothing loads, and tries again (#45)", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    let fail = true;
    use(async () => {
      if (fail) throw new Error("offline");
      return { cards: page(1), total: 450 };
    });
    const wrapper = list();
    await flushPromises();
    expect(wrapper.text()).toContain(t("errors.cards.offline.title"));
    expect(wrapper.text()).not.toContain(t("No cards found"));
    fail = false;
    await wrapper.findAll("button").find((found) => found.text() === t("errors.retry"))!.trigger("click");
    await flushPromises();
    expect(wrapper.find(".grid").exists()).toBe(true);
    log.mockRestore();
  });

  it("says so when the filters match nothing, and resets them", async () => {
    use(async () => ({ cards: [], total: 0 }));
    useFilter().filter.value.search = "zzz";
    const wrapper = list();
    await flushPromises();
    expect(wrapper.text()).toContain(t("No cards found"));
    await wrapper.findAll("button").find((found) => found.text() === t("Reset"))!.trigger("click");
    expect(useFilter().filter.value.search).toBe("");
  });

  it("keeps the old results readable while new ones load", async () => {
    let finish = (_: unknown) => {};
    working();
    const wrapper = list();
    await flushPromises();
    use(() => new Promise((resolve) => { finish = resolve; }));
    useFilter().filter.value.search = "x";
    await nextTick();
    expect(useCardQuery().state.value.status).toBe("refiltering");
    expect(wrapper.find(".grid").text()).toBe("200");
    finish({ cards: page(1, 3), total: 3 });
    await flushPromises();
    expect(wrapper.find(".grid").text()).toBe("3");
  });

  it("points to the rules while an event's filter is on", async () => {
    const set = "【使用可能カード】セレクションカップ";
    working();
    $fetch.mockImplementation(async () => ({
      notices: [{ id: "1", image_key: "a/b", card_sets: [set], translations: { ja: { name: "ルール", body: "x" }, en: { name: "Rules", body: "y" } } }],
    }));
    const wrapper = list();
    await flushPromises();
    expect(wrapper.find('a[href="/en/event-rules"]').exists()).toBe(false);
    useFilter().filter.value.set = set;
    await flushPromises();
    expect(wrapper.find('a[href="/en/event-rules"]').exists()).toBe(true);
  });
});

describe("the official rules", () => {
  it("shows their text as text", () => {
    const notice = {
      id: "1", image_key: "a/b", card_sets: ["x"], source_image_url: "",
      translations: { ja: { name: "x", body: "<b>太字</b>" } },
    };
    const wrapper = mount(RuleCard, { ...options, props: { notice, open: true } as never });
    expect(wrapper.find("b b, pre b, .text b").exists()).toBe(false);
    expect(wrapper.text()).toContain("<b>太字</b>");
  });
});

describe("the status page", () => {
  const counts = {
    total: 3337, new: 0, changed: 0, qa_updated: 0, unchanged: 0, removed: 0, missing_from_build: 0,
    source_added: 1, source_changed: 0, faq_changed: 300,
  };
  const keys = (n: number) => Array.from({ length: n }, (_, i) => `hBP01/hBP01-${i}_C`);
  const status = {
    generated_at: "2027-01-02T00:00:00Z", counts, list_cap: 100,
    source_added: [{ id: "1", image_key: "hBP10/hBP10-052_UR" }], source_changed: [],
    faq_changed: keys(100).map((image_key) => ({ image_key })),
  };
  const show = async (updates: unknown) => {
    $fetch.mockImplementation(async (url: string) => {
      if (url === "/api/status") return status;
      if (updates) return updates;
      throw new Error("404");
    });
    const wrapper = mount(
      { render: () => h(Suspense, null, { default: () => h(StatusPage) }) },
      { global: { ...options.global, stubs: { ...global.stubs, TextPage: { template: "<div><slot /></div>" }, StatusTabs: true } } },
    );
    await flushPromises();
    return wrapper;
  };

  it("lists the history, each card with a link", async () => {
    const wrapper = await show({ updates: [
      { date: "2027-01-02", total: 3337, added: 0, changed: 0, qa: 1114, sets: [], qa_keys: keys(1114) },
      { date: "2026-12-26", total: 3337, added: 19, changed: 0, qa: 0, sets: ["hPR"], added_keys: keys(19) },
    ] });
    expect(wrapper.findAll("[data-updates] > li")).toHaveLength(2);
    expect(wrapper.text()).toContain("1,114");
    expect(wrapper.find('a[href="/en/card/hBP01/hBP01-3_C"]').exists()).toBe(true);
    // Never a list that looks complete and is not.
    expect(wrapper.text()).toContain(t("status.source.more", { count: "1,054" }));
  });

  it("tells what the last update did while there is no history yet", async () => {
    const wrapper = await show(null);
    expect(wrapper.findAll("[data-updates] > li")).toHaveLength(1);
    expect(wrapper.find('a[href="/en/card/hBP10/hBP10-052_UR"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("300");
  });
});
