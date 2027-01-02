<script setup lang="ts">
/**
 * Brand, event rules, language, menu. Everything else is in the bar at the bottom, in reach of
 * a thumb, or in the menu (ADR 0017 D5).
 *
 * On every page but the card list it also has the way back, and stays at the top while the page
 * scrolls under it. A cross floating over the page lay on the menu on a phone, and on whatever
 * had scrolled below it.
 */
import { ArrowLeft, Languages, Menu } from "lucide-vue-next";

const { locale, locales } = useI18n();
const localePath = useLocalePath();
const dialogs = useDialogs();
const route = useRoute();
const { closePage } = usePageNav();

const isPage = computed(() => route.path !== localePath("/"));
/** Something is scrolled under it, so it needs a ground of its own. */
const over = ref(false);
useEventListener(window, "scroll", () => { over.value = window.scrollY > 4; }, { passive: true });

useEventListener(window, "keydown", (event: KeyboardEvent) => {
  // Esc in a field clears or leaves the field. A dialog takes its own.
  if (event.key !== "Escape" || event.defaultPrevented) return;
  if (!isPage.value || dialogs.current.value) return;
  if ((event.target as Element | null)?.closest?.("input, textarea, select, [role='listbox']")) return;
  event.preventDefault();
  closePage();
});

const languageName = computed(
  () => locales.value.find((entry) => entry.code === locale.value)?.name ?? locale.value,
);
</script>

<template>
  <header class="top" :class="{ page: isPage, over }">
    <button v-if="isPage" type="button" class="top-link back" :aria-label="$t('bar.back')" data-back @click="closePage">
      <ArrowLeft class="size-6" aria-hidden="true" />
    </button>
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
  /* A long press on the page below would select the brand. */
  -webkit-user-select: none;
  user-select: none;
  display: flex;
  align-items: center;
  gap: 2px;
  height: 60px;
  padding: 0 max(24px, env(safe-area-inset-right)) 0 max(24px, env(safe-area-inset-left));
}
.top.page {
  position: sticky;
  z-index: 30;
  top: 0;
}
.top.page::before {
  content: "";
  position: absolute;
  z-index: -1;
  inset: 0;
  border-bottom: 1px solid var(--border);
  background: color-mix(in oklab, var(--background) 96%, transparent);
  opacity: 0;
  transition: opacity 0.15s;
}
.top.page.over::before {
  opacity: 1;
}
.back {
  width: 48px;
  margin-left: -14px;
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
