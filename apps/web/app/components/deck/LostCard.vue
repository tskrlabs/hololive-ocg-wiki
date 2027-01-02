<script setup lang="ts">
/**
 * A place in a deck whose card could not be found (ADR 0014). Shown and not dropped: a deck
 * that quietly loses a card is worse than one that says so.
 */
import type { UnresolvedDeckCard } from "~/composables/useDeckCards";

defineProps<{ entry: UnresolvedDeckCard; readonly?: boolean }>();
const editor = useDeckEditor();
const localePath = useLocalePath();
</script>

<template>
  <div class="slot-card" data-lost>
    <div class="slot">
      <b>{{ $t("deck.migration.unresolvedTitle") }}</b>
      <span class="select-all">{{ entry.cardNumber ?? `#${entry.originalId}` }} ×{{ entry.count }}</span>
      <span class="text-muted-foreground">
        {{ entry.cardNumber ? $t("deck.migration.unresolvedDetail") : $t("deck.migration.unresolvedUnknown") }}
      </span>
      <NuxtLink
        v-if="entry.setCode"
        :to="localePath({ path: '/', query: { set_code: entry.setCode } })"
        class="text-link inline-flex min-h-11 items-center"
      >
        {{ $t("deck.migration.unresolvedBrowseSet", { set: entry.setCode }) }}
      </NuxtLink>
    </div>
    <button v-if="!readonly" type="button" class="btn mt-2 w-full" @click="editor.removeRef(entry.ref)">
      {{ $t("deck.migration.unresolvedRemove") }}
    </button>
  </div>
</template>

<style scoped>
.slot {
  aspect-ratio: auto;
  min-height: 200px;
}
</style>
