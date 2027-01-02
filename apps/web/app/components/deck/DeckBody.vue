<script setup lang="ts">
/**
 * A deck's oshi, totals and cards: the same for a deck being built and one from a link, which
 * has no controls (ADR 0017 D6).
 */
import { Trash2 } from "lucide-vue-next";

import type { Card } from "~/types/card";
import type { Deck } from "~/types/deck";

const props = defineProps<{ deck: Deck; readonly?: boolean }>();

const { groups, oshi, unresolvedCards, isLoading } = useDeckGroups(() => props.deck);
const editor = useDeckEditor();
const filter = useFilter();
const { showResults } = useResults();
const { cardPath, openCard } = useCardRoute();
const { deckView } = usePreferences();
const { shine } = useLight();
const { tintOf } = useLook();

const isPhone = useMediaQuery("(max-width: 767px)");
const asList = computed(
  () => !props.readonly && (deckView.value === "auto" ? isPhone.value : deckView.value === "list"),
);
const rest = computed(() => groups.value.filter((group) => group.key !== "oshi"));
const everyCard = computed(() => groups.value.flatMap((group) => group.cards));
const isEmpty = computed(
  () => props.deck.oshiCardIds.length + props.deck.mainCardIds.length + props.deck.yellCardIds.length === 0,
);

watch(
  () => (oshi.value ? tintOf(oshi.value.image_key) : null),
  (tint) => { if (tint) shine(tint); },
  { immediate: true },
);

const open = (event: MouseEvent, card: Card) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  openCard(card);
};
const chooseOshi = () => {
  filter.clear(undefined, true);
  filter.filter.value.cardTypes.oshiCharacter = true;
  filter.draftFilter.value.cardTypes.oshiCharacter = true;
  showResults();
};
</script>

<template>
  <DeckWarnings :deck="deck" :cards="everyCard" />
  <div class="deck" data-deck-body>
    <aside>
      <div>
        <a
          v-if="oshi"
          :href="cardPath(oshi.image_key)"
          class="block rounded-xl"
          :aria-label="`${$t('Oshi')}: ${oshi.name ?? oshi.card_number}`"
          @click="open($event, oshi)"
        >
          <CardThumb :card="oshi" eager />
        </a>
        <button v-else-if="!readonly" type="button" class="slot" @click="chooseOshi">
          {{ $t("deck.chooseOshi") }}
        </button>
        <span v-else class="slot">{{ $t("deck.noOshi") }}</span>
      </div>
      <DeckTotals :deck="deck" />
    </aside>

    <div class="min-w-0">
      <div v-if="!readonly && !isEmpty" class="segments w-fit" role="group" :aria-label="$t('deck.view')">
        <button type="button" :aria-pressed="asList" @click="deckView = 'list'">
          {{ $t("deck.viewList") }}
        </button>
        <button type="button" :aria-pressed="!asList" @click="deckView = 'pictures'">
          {{ $t("deck.viewPictures") }}
        </button>
      </div>

      <div v-if="isEmpty" class="grid justify-items-center gap-2.5 px-6 py-12 text-center">
        <p>{{ $t("deck.empty") }}</p>
        <slot name="empty" />
      </div>
      <p v-else-if="isLoading && groups.length === 0" class="py-6 text-muted-foreground">
        {{ $t("Loading cards") }}…
      </p>

      <section v-for="group in rest" :key="group.key" :data-group="group.key">
        <h2 class="page-h2">{{ group.name }}<small>{{ group.count }}</small></h2>
        <ul v-if="asList" class="rows">
          <li v-for="{ card, count } in group.cards" :key="card.image_key">
            <a :href="cardPath(card.image_key)" class="thumb" tabindex="-1" aria-hidden="true" @click="open($event, card)">
              <CardThumb :card="card" />
            </a>
            <a :href="cardPath(card.image_key)" class="name" @click="open($event, card)">
              <b>{{ card.name }}</b>
              <small>
                {{ card.card_number }} {{ card.rarity_code }}
                <LimitLabel v-if="editor.isOver(card)" :limit="editor.limitOf(card)" inline />
              </small>
            </a>
            <CardPill :card="card" inline />
            <button
              v-if="count > 0"
              type="button"
              class="icon-btn"
              :aria-label="$t('deck.removeAllCopies', { name: card.name ?? card.card_number })"
              @click="editor.setCount(card, 0)"
            >
              <Trash2 aria-hidden="true" />
            </button>
          </li>
        </ul>
        <ul v-else class="pictures" :class="{ readonly }">
          <li v-for="{ card, count } in group.cards" :key="card.image_key">
            <div class="relative">
              <a
                :href="cardPath(card.image_key)"
                class="block rounded-xl"
                :aria-label="`${card.name ?? ''} ${card.card_number} ×${count}`"
                @click="open($event, card)"
              >
                <CardThumb :card="card" />
              </a>
              <span v-if="readonly" class="amount">×{{ count }}</span>
              <CardPill v-else :card="card" />
            </div>
            <small>{{ card.card_number }}</small>
          </li>
        </ul>
      </section>

      <section v-if="unresolvedCards.length">
        <h2 class="page-h2">{{ $t("deck.migration.unresolvedTitle") }}</h2>
        <ul class="pictures">
          <li v-for="entry in unresolvedCards" :key="entry.ref">
            <LostCard :entry="entry" :readonly="readonly" />
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.deck {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  align-items: start;
  gap: 0 48px;
  margin-top: 16px;
}
aside {
  position: sticky;
  top: 20px;
}
.pictures {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px 12px;
}
.pictures > li {
  padding-bottom: 34px;
}
.pictures small {
  display: block;
  margin-top: 30px;
  color: var(--muted-foreground);
  font-size: 12px;
  text-align: center;
}
.pictures.readonly > li {
  padding-bottom: 0;
}
.pictures.readonly small {
  margin-top: 4px;
}
.amount {
  position: absolute;
  z-index: 1;
  top: 6px;
  left: 6px;
  padding: 0 10px;
  border-radius: 99px;
  background: #15131a;
  color: #fff;
  font-weight: 800;
  line-height: 28px;
}
.rows {
  display: grid;
  gap: 6px;
}
.rows > li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 4px 6px 8px;
  border-radius: 14px;
  background: var(--card);
}
.rows .thumb {
  flex: none;
  width: 44px;
}
.rows .name {
  display: grid;
  flex: 1;
  align-content: center;
  min-width: 0;
  min-height: 48px;
  line-height: 1.25;
}
.rows .name > b {
  display: -webkit-box;
  overflow: hidden;
  font-size: 13.5px;
  line-height: 1.2;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.rows .name > small {
  overflow: hidden;
  color: var(--muted-foreground);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rows :deep(.pill > button) {
  min-width: 44px;
}
@media (max-width: 1000px) {
  .deck {
    grid-template-columns: 200px minmax(0, 1fr);
    gap: 0 28px;
  }
}
@media (max-width: 767px) {
  .deck {
    display: block;
  }
  aside {
    position: static;
    display: grid;
    grid-template-columns: 104px 1fr;
    gap: 18px;
    margin-bottom: 12px;
  }
  .pictures {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .pictures.readonly {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
  }
  .pictures.readonly small {
    display: none;
  }
}
</style>
