/**
 * @vitest-environment happy-dom
 *
 * The dialog appears from what the list knows, without waiting for the network (ADR 0017 D3).
 */
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { computed, nextTick, ref, watch } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Card } from "../app/types/card";

const KEY = "hBP01/hBP01-006_SEC";
const listed = { image_key: KEY, locale: "en", name: "Kiara", qa_items: [] } as unknown as Card;
const full = { ...listed, qa_items: [{ title: "Q1" }] } as unknown as Card;

const openKey = ref<string | null>(null);
const isOverlay = ref(true);
const preview = ref<Card | null>(null);
const locale = ref("en");
const getCardByKey = vi.fn();
const restoreTileFocus = vi.fn();

Object.assign(globalThis, {
  computed,
  nextTick,
  ref,
  watch,
  useI18n: () => ({ locale }),
  useCardQuery: () => ({ getCardByKey }),
  useCardRoute: () => ({ openKey, closeCard: vi.fn(), isOverlay, restoreTileFocus, preview }),
});

enableAutoUnmount(afterEach);

async function mountDialog() {
  const component = (await import("../app/components/card-list/CardRouteDialog.vue")).default;
  return mount(component, {
    global: {
      stubs: {
        Dialog: { template: "<div><slot /></div>" },
        CardItemDialogContent: {
          props: ["item"],
          template: "<p class='card'>{{ item.name }}/{{ item.qa_items.length }}</p>",
        },
      },
    },
  });
}

const shown = (wrapper: Awaited<ReturnType<typeof mountDialog>>) =>
  wrapper.find(".card").exists() ? wrapper.find(".card").text() : null;

describe("CardRouteDialog", () => {
  beforeEach(() => {
    openKey.value = null;
    preview.value = listed;
    locale.value = "en";
    getCardByKey.mockReset();
    restoreTileFocus.mockReset();
  });

  it("shows the listed card at once, then the full one", async () => {
    let answer!: (card: Card) => void;
    getCardByKey.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    const wrapper = await mountDialog();

    openKey.value = KEY;
    await nextTick();
    expect(shown(wrapper)).toBe("Kiara/0");

    answer(full);
    await flushPromises();
    expect(shown(wrapper)).toBe("Kiara/1");
  });

  it("does not reopen a card that was closed while it was loading", async () => {
    let answer!: (card: Card) => void;
    getCardByKey.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    const wrapper = await mountDialog();

    openKey.value = KEY;
    await nextTick();
    openKey.value = null;
    await nextTick();
    expect(restoreTileFocus).toHaveBeenCalledOnce();

    answer(full);
    await flushPromises();
    expect(shown(wrapper)).toBeNull();
  });

  it("keeps the listed card when the request fails", async () => {
    getCardByKey.mockRejectedValue(new Error("offline"));
    const wrapper = await mountDialog();
    openKey.value = KEY;
    await flushPromises();
    expect(shown(wrapper)).toBe("Kiara/0");
  });

  it("does not show a preview of another card or another language", async () => {
    getCardByKey.mockReturnValue(new Promise(() => {}));
    const wrapper = await mountDialog();
    openKey.value = "hBP01/other";
    await nextTick();
    expect(shown(wrapper)).toBeNull();

    locale.value = "ja";
    openKey.value = KEY;
    await nextTick();
    expect(shown(wrapper)).toBeNull();
  });
});
