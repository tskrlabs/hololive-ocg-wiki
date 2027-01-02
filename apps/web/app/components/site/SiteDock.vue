<script setup lang="ts">
/**
 * Search, filters and the deck, in one bar in reach of a thumb (ADR 0017 D5).
 *
 * With a deck open it shows the three totals, and the whole block opens the deck page. Pressing
 * it there closes the page again: it must never walk in a circle (`usePageNav`).
 */
import { ChevronDown, Layers, Search, SlidersHorizontal } from "lucide-vue-next";

import { isActive } from "~/composables/filter-states";
import type { SectionKey } from "~/composables/deckSections";

const { t } = useI18n();
const route = useRoute();
const localePath = useLocalePath();
const decks = useDecks();
const editor = useDeckEditor();
const dialogs = useDialogs();
const { go, closePage } = usePageNav();
const filter = useFilter();
const { handFolded } = usePreferences();

const onDeckPage = computed(() => route.path === localePath("/deck"));
const onList = computed(() => route.path === localePath("/"));

const toggleDeck = () => (onDeckPage.value ? closePage() : go(localePath("/deck")));

/** How many filters are on, search included. */
const active = computed(() => {
  const now = filter.filter.value;
  return Object.values(now).reduce<number>(
    (n, value) =>
      n + (typeof value === "string" ? Number(value.trim() !== "")
        : Object.values(value).filter(Boolean).length),
    0,
  );
});

const totals = computed(() =>
  decks.sections.map((section) => {
    const count = decks.currentDeck.value?.[section.field].length ?? 0;
    const over = section.key === "main" && editor.problems().length > 0;
    return {
      key: section.key,
      count,
      limit: section.limit,
      short: t(`bar.${section.key as SectionKey}`),
      name: editor.sectionName(section.key),
      over,
      done: count === section.limit,
    };
  }),
);
const totalsLabel = computed(() => {
  const parts = totals.value.map((s) => `${s.name} ${s.count}/${s.limit}`).join(", ");
  const over = editor.problems().length ? `. ${t("deck.overLimit")}` : "";
  return `${onDeckPage.value ? t("deck.panel.close") : t("deck.panel.open")}: ${parts}${over}`;
});
</script>

<template>
  <div class="dock" :class="{ building: decks.currentDeck.value }">
    <DeckHand v-if="decks.currentDeck.value && onList && !handFolded" />

    <div class="bar" data-bar>
      <SearchField class="bar-search" />
      <button
        type="button"
        class="bar-btn find"
        :aria-label="$t('Search cards')"
        @click="dialogs.open('find')"
      >
        <Search class="size-5" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="bar-btn"
        :aria-label="isActive(filter.filter.value) ? $t('Filter (active)') : $t('Filter')"
        @click="dialogs.open('filters')"
      >
        <SlidersHorizontal class="size-5" aria-hidden="true" />
        <span class="word">{{ $t("Filter") }}</span>
        <span v-if="active" class="count" data-filter-count>{{ active }}</span>
      </button>

      <button
        v-if="!decks.currentDeck.value"
        type="button"
        class="bar-btn"
        :aria-current="onDeckPage ? 'page' : undefined"
        @click="toggleDeck"
      >
        <Layers class="size-5" aria-hidden="true" />
        <span>{{ $t("Deck") }}</span>
      </button>
      <template v-else>
        <button
          type="button"
          class="totals"
          data-totals
          :aria-label="totalsLabel"
          :aria-current="onDeckPage ? 'page' : undefined"
          @click="toggleDeck"
        >
          <span v-for="section in totals" :key="section.key">
            <small><IconWarning v-if="section.over" />{{ section.done ? "✓ " : "" }}{{ section.short }}</small>
            {{ section.count }}/{{ section.limit }}
          </span>
        </button>
        <button
          v-if="onList"
          type="button"
          class="bar-btn fold"
          :aria-label="$t('bar.foldHand')"
          :aria-expanded="!handFolded"
          @click="handFolded = !handFolded"
        >
          <ChevronDown class="size-5" :class="{ 'rotate-180': handFolded }" aria-hidden="true" />
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.dock {
  -webkit-user-select: none;
  user-select: none;
  position: fixed;
  z-index: 40;
  left: 50%;
  bottom: max(10px, env(safe-area-inset-bottom));
  width: min(780px, calc(100vw - 16px));
  translate: -50% 0;
}
.bar {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 5px;
  border: 1px solid var(--border-strong);
  border-radius: 20px;
  background: var(--card);
  box-shadow: 0 10px 34px rgb(0 0 0 / 0.28);
}
/* Glass: solid enough that its text passes on any art, and only where it can blur. */
@supports (backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px)) {
  .bar {
    background: color-mix(in oklab, var(--card) var(--glass), transparent);
    -webkit-backdrop-filter: blur(14px) saturate(1.5);
    backdrop-filter: blur(14px) saturate(1.5);
  }
  /* Firefox does not blur it while the hand, a box that scrolls by itself, lies behind it. */
  [data-firefox] .building .bar {
    background: color-mix(in oklab, var(--card) 95%, transparent);
  }
}
.bar-search {
  flex: 1;
  min-width: 0;
}
.bar-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-width: 46px;
  min-height: 50px;
  padding: 0 12px;
  border-radius: 14px;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}
.bar-btn:hover,
.totals:hover {
  background: var(--accent);
}
.bar-btn[aria-current],
.totals[aria-current] {
  --mark: var(--foreground);
  background: var(--foreground);
  color: var(--background);
}
.count {
  min-width: 22px;
  padding: 0 6px;
  border-radius: 99px;
  background: var(--foreground);
  color: var(--background);
  font-size: 12px;
  line-height: 22px;
  text-align: center;
}
.totals {
  --mark: var(--card);
  display: flex;
  align-items: stretch;
  min-height: 50px;
  padding: 0 4px;
  border-radius: 14px;
}
.totals > span {
  display: grid;
  align-content: center;
  min-width: 54px;
  padding: 0 4px;
  font-size: 15px;
  font-weight: 800;
  line-height: 1.15;
  text-align: center;
  font-variant-numeric: tabular-nums;
}
.totals small {
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}
.fold svg {
  transition: transform 0.2s;
}
.find {
  display: none;
}
@media (max-width: 767px) {
  .building .bar-search,
  .word {
    display: none;
  }
  .building .find {
    display: inline-flex;
  }
  .bar-btn {
    padding: 0 8px;
  }
  .totals {
    flex: 1;
    justify-content: space-around;
  }
  .totals > span {
    min-width: 48px;
    padding: 0 2px;
  }
}
</style>
