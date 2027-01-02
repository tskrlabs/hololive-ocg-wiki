<script setup lang="ts">
/** An exact number of copies, in one tap. */
import { Trash2 } from "lucide-vue-next";

import { amountChoices } from "~/composables/copyRules";
import type { Card } from "~/types/card";

const dialogs = useDialogs();
const editor = useDeckEditor();
const { limits } = useLook();

/** The card itself, because the control that opened this already had it. */
const card = useState<Card | null>("amountCard", () => null);
const count = computed(() => (card.value ? editor.countOf(card.value) : 0));
const other = computed(() => (card.value ? editor.otherArt(card.value) : 0));
const choices = computed(() => (card.value ? amountChoices(card.value, limits.value) : []));

const choose = (amount: number) => {
  const chosen = card.value;
  dialogs.close();
  if (chosen) editor.setCount(chosen, amount);
};
</script>

<template>
  <AppDialog name="amount" :title="card?.name ?? ''" place="bottom">
    <template #title>
      {{ card?.name }}
      <small class="text-[13px] font-medium text-muted-foreground">
        {{ card?.card_number }} {{ card?.rarity_code }}
      </small>
    </template>
    <div v-if="card" class="grid gap-3.5 px-5 py-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <CardPill :card="card" inline />
        <span v-if="other" class="text-[13px] text-muted-foreground">
          {{ $t("deck.moreOtherArt", { count: other }) }}
        </span>
      </div>
      <div class="numbers">
        <button
          v-for="choice in choices"
          :key="choice"
          type="button"
          :aria-pressed="choice === count"
          @click="choose(choice)"
        >
          {{ choice }}
        </button>
      </div>
      <button v-if="count" type="button" class="btn" @click="choose(0)">
        <Trash2 aria-hidden="true" />{{ $t("deck.removeCount", { count }) }}
      </button>
    </div>
  </AppDialog>
</template>

<style scoped>
.numbers {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 8px;
}
.numbers > button {
  min-height: 58px;
  border: 1px solid var(--border-strong);
  border-radius: 14px;
  font-size: 20px;
  font-weight: 800;
}
.numbers > [aria-pressed="true"] {
  background: var(--foreground);
  color: var(--background);
}
</style>
