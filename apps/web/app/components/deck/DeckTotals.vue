<script setup lang="ts">
/** How far each section is, in numbers, a bar and words. */
import { SECTIONS } from "~/composables/deckSections";
import type { Deck } from "~/types/deck";

const props = defineProps<{ deck: Deck }>();
const { t } = useI18n();
const { sectionName } = useDeckEditor();

const sections = computed(() =>
  SECTIONS.map((section) => {
    const count = props.deck[section.field].length;
    const left = section.limit - count;
    return {
      key: section.key,
      name: sectionName(section.key),
      count,
      limit: section.limit,
      part: Math.min(1, count / section.limit),
      words:
        left === 0
          ? `✓ ${t("deck.complete")}`
          : left < 0
            ? t("deck.tooMany", { count: -left })
            : t("deck.toGo", { count: left }),
    };
  }),
);
</script>

<template>
  <div class="totals">
    <div v-for="section in sections" :key="section.key" :data-section="section.key">
      <span>{{ section.name }}</span>
      <b>{{ section.count }}<i>/{{ section.limit }}</i></b>
      <u :style="{ '--part': section.part }" aria-hidden="true" />
      <small>{{ section.words }}</small>
    </div>
  </div>
</template>

<style scoped>
.totals {
  display: grid;
  gap: 12px;
  margin-top: 16px;
}
.totals > div {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: baseline;
}
b {
  font-size: 22px;
  font-weight: 850;
  font-variant-numeric: tabular-nums;
}
i {
  color: var(--muted-foreground);
  font-size: 15px;
  font-style: normal;
  font-weight: 500;
}
u {
  position: relative;
  grid-column: 1 / -1;
  height: 8px;
  overflow: hidden;
  border: 1px solid var(--border-strong);
  border-radius: 9px;
}
u::before {
  content: "";
  position: absolute;
  inset: 0;
  background: var(--foreground);
  transform: scaleX(var(--part));
  transform-origin: 0 0;
  transition: transform 0.3s;
}
small {
  grid-column: 1 / -1;
  padding-top: 4px;
  color: var(--muted-foreground);
}
@media (max-width: 767px) {
  .totals {
    gap: 8px;
    margin: 0;
  }
}
</style>
