<script setup lang="ts">
/** Paste a deck link or code. It shows the deck; saving is a separate step there. */
import { codeFromText } from "~/composables/useDeckNames";

const localePath = useLocalePath();
const dialogs = useDialogs();
const { go } = usePageNav();

const text = ref("");
const failed = ref(false);
watch(() => dialogs.current.value?.name, () => { failed.value = false; });

const look = () => {
  const code = codeFromText(text.value);
  failed.value = code === null;
  if (code === null) return;
  text.value = "";
  go(localePath({ name: "deck-code", params: { code } }));
};
</script>

<template>
  <AppDialog name="import" :title="$t('deck.openLink')">
    <form class="grid gap-3.5 px-5 py-4" @submit.prevent="look">
      <label class="field-label">
        {{ $t("deck.pasteLink") }}
        <textarea
          v-model="text"
          class="field"
          required
          autocapitalize="off"
          autocomplete="off"
          spellcheck="false"
        />
      </label>
      <p v-if="failed" role="alert">
        <b>{{ $t("errors.deck.invalidCode") }}.</b> {{ $t("errors.deck.invalidCodeDetail") }}
      </p>
      <button type="submit" class="btn btn-primary">{{ $t("deck.look") }}</button>
      <p class="text-[13px] text-muted-foreground">{{ $t("deck.lookHint") }}</p>
    </form>
  </AppDialog>
</template>
