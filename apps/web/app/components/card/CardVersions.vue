<script setup lang="ts">
/**
 * The other art of this card number. 86% of cards have some.
 *
 * Going from one to another replaces the page: Back should lead out, not through every version
 * someone looked at.
 */
import type { Card, Locales } from "~/types/card";

const props = defineProps<{ card: Card }>();
const { locale } = useI18n();
const cardQuery = useCardQuery();
const { cardPath, openCard } = useCardRoute();

const versions = ref<Card[]>([]);
const load = async () => {
  const number = props.card.card_number;
  try {
    const found = await cardQuery.getCardsByCardNumber(number, locale.value as Locales);
    if (number === props.card.card_number) versions.value = found;
  } catch {
    // The page is complete without them.
    versions.value = [];
  }
};
watch([() => props.card.card_number, locale], load, { immediate: true });

const open = (event: MouseEvent, card: Card) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  if (card.image_key !== props.card.image_key) openCard(card, { replace: true });
};
</script>

<template>
  <div v-if="versions.length > 1">
    <h2 class="page-h2">{{ $t("Same Number Cards") }}</h2>
    <ul class="flex flex-wrap gap-3.5 p-1" data-versions>
      <li v-for="version in versions" :key="version.image_key">
        <a
          :href="cardPath(version.image_key)"
          class="version"
          :aria-current="version.image_key === card.image_key ? 'true' : undefined"
          :aria-label="`${version.name ?? ''} ${version.card_number} ${version.rarity_code}`"
          @click="open($event, version)"
        >
          <CardThumb :card="version" />
          <small>{{ version.rarity_code }}</small>
        </a>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.version {
  display: block;
  width: 72px;
  border-radius: 8px;
  text-align: center;
}
.version > small {
  display: block;
  margin-top: 6px;
  font-weight: 700;
}
.version[aria-current] :deep(.art) {
  outline: 3px solid var(--foreground);
  outline-offset: 2px;
}
.version[aria-current] > small::before {
  content: "✓ ";
}
</style>
