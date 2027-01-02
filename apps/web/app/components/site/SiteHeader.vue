<script setup lang="ts">
/**
 * Brand, event rules, language, menu. Everything else is in the bar at the bottom, in reach of
 * a thumb, or in the menu (ADR 0017 D5).
 */
import { Languages, Menu } from "lucide-vue-next";

const { locale, locales } = useI18n();
const localePath = useLocalePath();
const dialogs = useDialogs();

const languageName = computed(
  () => locales.value.find((entry) => entry.code === locale.value)?.name ?? locale.value,
);
</script>

<template>
  <header class="top">
    <NuxtLink :to="localePath('/')" class="brand">Hololive OCG Wiki</NuxtLink>
    <NuxtLink :to="localePath('/event-rules')" class="top-link wide">
      {{ $t("eventRules.title") }}
    </NuxtLink>
    <button
      type="button"
      class="top-link"
      :aria-label="`${$t('Change language')}: ${languageName}`"
      @click="dialogs.open('language')"
    >
      <Languages class="size-5" aria-hidden="true" />
      <span class="wide">{{ languageName }}</span>
    </button>
    <button type="button" class="top-link" :aria-label="$t('More')" @click="dialogs.open('menu')">
      <Menu class="size-5" aria-hidden="true" />
    </button>
  </header>
</template>

<style scoped>
.top {
  display: flex;
  align-items: center;
  gap: 2px;
  height: 60px;
  padding: 0 max(24px, env(safe-area-inset-right)) 0 max(24px, env(safe-area-inset-left));
}
.brand {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  margin-right: auto;
  font-weight: 800;
  font-stretch: 115%;
  letter-spacing: -0.01em;
  white-space: nowrap;
}
.top-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-width: 44px;
  min-height: 44px;
  padding: 0 12px;
  border-radius: 99px;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}
.top-link:hover {
  background: var(--accent);
}
@media (max-width: 767px) {
  .top {
    height: 52px;
    padding: 0 6px 0 16px;
  }
  .wide {
    display: none;
  }
}
</style>
