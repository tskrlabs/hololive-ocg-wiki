<script setup lang="ts">
/** The official rulings about this card, with the cards each one names. */
import type { Card, Locales } from "~/types/card";

const props = defineProps<{ card: Card; loading?: boolean }>();
const { t, locale } = useI18n();
const cardQuery = useCardQuery();
const { openCard } = useCardRoute();
const { show } = useNotice();

const items = computed(() => props.card.qa_items ?? []);

/** A ruling names a card number, which is several cards. The first one will do. */
const openNumber = async (cardNumber: string) => {
  try {
    const [found] = await cardQuery.getCardsByCardNumbers([cardNumber], locale.value as Locales);
    if (found) openCard(found);
    else show(t("Card not found"));
  } catch {
    show(t("errors.cards.offline.title"));
  }
};
</script>

<template>
  <div>
    <h2 class="page-h2">Q&amp;A</h2>
    <p v-if="loading && items.length === 0" class="text-muted-foreground">{{ $t("Loading") }}…</p>
    <p v-else-if="items.length === 0" class="text-muted-foreground">{{ $t("card.noQna") }}</p>
    <div v-else class="grid gap-2.5" data-qna>
      <section v-for="(item, i) in items" :key="i" class="panel">
        <header class="-mr-2.5 flex min-h-11 items-center justify-between">
          <span class="text-[13px] font-bold text-muted-foreground">{{ item.title }}</span>
          <CopyButton
            :text="`${item.title}\nQ: ${item.question}\nA: ${item.answer}`"
            :label="item.title ?? 'Q&A'"
          />
        </header>
        <CopyText
          v-if="item.question"
          tag="p"
          :text="item.question"
          class="font-bold whitespace-pre-line"
        />
        <CopyText
          v-if="item.answer"
          tag="p"
          :text="item.answer"
          class="mt-1.5 whitespace-pre-line"
        />
        <div v-if="item.related_cards?.card_number?.length" class="mt-2 flex flex-wrap gap-1.5">
          <button
            v-for="number in item.related_cards.card_number"
            :key="number"
            type="button"
            class="chip"
            @click="openNumber(number)"
          >
            {{ number }}
          </button>
        </div>
      </section>
    </div>
  </div>
</template>
