<script setup lang="ts">
/** "! limit 4", on a card with more copies than that. It only says so (ADR 0017 D6). */
defineProps<{
  limit: number;
  /** In a line of text, and not above a card's control. */
  inline?: boolean;
}>();
</script>

<template>
  <span class="limit" :class="{ inline }" data-over>
    <IconWarning />{{ $t("deck.limitLabel", { limit }) }}
  </span>
</template>

<style scoped>
/* Dark with a white edge in both themes: it lies on art, which may be either. */
.limit {
  --mark: #16131c;
  position: absolute;
  top: -16px;
  left: 50%;
  padding: 0 9px 0 7px;
  border-radius: 99px;
  background: #16131c;
  box-shadow: 0 0 0 2px #fff;
  color: #fff;
  font-size: 12.5px;
  font-weight: 800;
  line-height: 22px;
  white-space: nowrap;
  pointer-events: none;
  translate: -50% 0;
}
.limit.inline {
  --mark: var(--card);
  position: static;
  display: inline-block;
  background: none;
  box-shadow: inset 0 0 0 1.5px currentColor;
  color: var(--foreground);
  line-height: 21px;
  translate: none;
}
</style>
