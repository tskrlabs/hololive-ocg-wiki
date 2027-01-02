<script setup lang="ts">
/**
 * One line for players who knew the old site, once (ADR 0017 D8).
 *
 * To someone new, a note about what changed would mean nothing. A small script in the page's
 * head (`nuxt.config.ts`) marks them before anything else writes to storage, so here a missing
 * mark means "was here before, and has not seen this".
 */
import { X } from "lucide-vue-next";

import { HINT_KEY } from "~/constants/app";

const KEY = HINT_KEY;
const localePath = useLocalePath();
const shown = useState<boolean>("whatsNewHint", () => {
  try {
    return localStorage.getItem(KEY) === null;
  } catch {
    return false;
  }
});

/** Noted at the first showing and not at the first tap: "once" includes whoever ignores it. */
onMounted(() => {
  try {
    localStorage.setItem(KEY, "shown");
  } catch {
    // Without storage it may show again. There is nothing to remember it with.
  }
});
const hide = () => {
  shown.value = false;
};
</script>

<template>
  <aside v-if="shown" class="hint" data-hint>
    <p>
      <b>{{ $t("hint.title") }}</b> {{ $t("hint.text") }}
      <NuxtLink :to="localePath('/guide')" class="text-link inline-block py-2" @click="hide">
        {{ $t("hint.link") }}
      </NuxtLink>
    </p>
    <button type="button" class="icon-btn" :aria-label="$t('Close')" @click="hide">
      <X aria-hidden="true" />
    </button>
  </aside>
</template>

<style scoped>
.hint {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(760px, calc(100vw - 32px));
  margin: 4px auto 10px;
  padding: 6px 6px 6px 18px;
  border: 1px solid var(--border-strong);
  border-radius: 16px;
  background: var(--card);
}
.hint > p {
  flex: 1;
}
</style>
