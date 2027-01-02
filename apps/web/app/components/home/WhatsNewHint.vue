<script setup lang="ts">
/**
 * One line for players who knew the old site, once (ADR 0017 D8).
 *
 * Someone returning has a stored choice or a deck. Someone new has neither, and a note about
 * what changed would mean nothing to them.
 */
import { X } from "lucide-vue-next";

const KEY = "hololive-ocg-wiki-hint-2027";
const localePath = useLocalePath();
const shown = useState<boolean>("whatsNewHint", () => {
  try {
    if (localStorage.getItem(KEY)) return false;
    return ["hololive-ocg-wiki-decks", "card-density", "show-original", "nuxt-color-mode"].some(
      (key) => localStorage.getItem(key) !== null,
    );
  } catch {
    return false;
  }
});

/**
 * Noted at the first showing and not at the first tap: "once" includes whoever ignores it. It
 * also keeps this visit's own stored choices from making a new player look like an old one.
 */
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
