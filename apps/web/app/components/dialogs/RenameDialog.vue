<script setup lang="ts">
const decks = useDecks();
const dialogs = useDialogs();

const id = computed(() =>
  dialogs.current.value?.name === "rename" ? (dialogs.current.value.arg ?? "") : null,
);
const name = ref("");
const author = ref("");
watch(
  id,
  (now) => {
    const deck = now === null ? null : decks.find(now);
    if (!deck) return;
    name.value = deck.name ?? "";
    author.value = deck.author ?? "";
  },
  { immediate: true },
);

const save = () => {
  const deck = id.value === null ? null : decks.find(id.value);
  if (!deck) return;
  // An emptied name keeps the old one: a deck nobody can find in a list is no use.
  const next = { name: name.value.trim() || (deck.name ?? ""), author: author.value.trim() };
  if (next.name !== deck.name || next.author !== (deck.author ?? "")) decks.updateDeck(deck.id, next);
  dialogs.close();
};
</script>

<template>
  <AppDialog name="rename" :title="$t('deck.rename')">
    <form class="grid gap-3.5 px-5 py-4" @submit.prevent="save">
      <label class="field-label">
        {{ $t("Deck Name") }}
        <input v-model="name" class="field" maxlength="80" autocomplete="off" />
      </label>
      <label class="field-label">
        {{ $t("Author") }} ({{ $t("deck.authorHint") }})
        <input v-model="author" class="field" maxlength="60" autocomplete="off" />
      </label>
      <button type="submit" class="btn btn-primary">{{ $t("deck.save") }}</button>
    </form>
  </AppDialog>
</template>
