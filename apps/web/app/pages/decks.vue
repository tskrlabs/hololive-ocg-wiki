<script setup lang="ts">
/** Every saved deck, and a file to keep them in (ADR 0017 D6). */
import { Copy, Pencil, Share2, Trash2, Undo2 } from "lucide-vue-next";

import type { Deck } from "~/types/deck";
import type { Card, Locales } from "~/types/card";

const { t, locale } = useI18n();
const localePath = useLocalePath();
const decks = useDecks();
const editor = useDeckEditor();
const dialogs = useDialogs();
const cardQuery = useCardQuery();
const { go } = usePageNav();
const { show } = useNotice();
const { deckName } = useDeckNames();

useSeoMeta({ title: t("deck.myDecks"), robots: "noindex, nofollow" });
useHead({ htmlAttrs: { lang: locale.value } });

/** One picture per deck, fetched together. */
const oshi = ref<Map<string, Card>>(new Map());
watch(
  [() => decks.decks.value.map((deck) => deck.oshiCardIds[0] ?? ""), locale],
  async ([refs]) => {
    const keys = [...new Set(refs.filter((ref) => ref.includes("/")))];
    if (keys.length === 0) return;
    const cards = await cardQuery.getCardsByKeys(keys, locale.value as Locales).catch(() => []);
    oshi.value = new Map(cards.map((card) => [card.image_key, card]));
  },
  { immediate: true },
);
const oshiOf = (deck: Deck) => oshi.value.get(deck.oshiCardIds[0] ?? "") ?? null;

const open = (deck: Deck) => {
  decks.setCurrentDeck(deck.id);
  go(localePath("/deck"));
};
const create = () => {
  decks.addDeck(decks.createNewDeck(t("deck.newName")));
  const id = decks.currentId.value!;
  show(t("deck.started"), {
    action: { label: t("deck.nameIt"), run: () => dialogs.open("rename", id) },
  });
  go(localePath("/"));
};
const duplicate = (deck: Deck) => {
  const copy = decks.duplicateDeck(deck.id);
  if (copy) show(t("deck.duplicated", { name: deckName(copy) }), { action: editor.undoAction() });
};
const remove = (deck: Deck) => {
  decks.deleteDeck(deck.id);
  show(t("deck.deleted", { name: deckName(deck) }), { action: editor.undoAction() });
};
const undo = () => {
  if (decks.undo()) show(t("deck.undone"));
};

const saveBackup = () => {
  const day = new Date().toISOString().slice(0, 10);
  downloadBlob(
    new Blob([decks.exportDecks()], { type: "application/json" }),
    `hololive-ocg-decks-${day}.json`,
  );
  show(t("deck.backupSaved", { count: decks.decks.value.length }));
};
const restore = async (event: Event) => {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  const count = decks.restoreDecks(await file.text());
  // So that choosing the same file again is a change again.
  input.value = "";
  if (count === null) show(t("deck.notABackup"));
  else if (count === 0) show(t("deck.nothingToRestore"));
  else show(t("deck.restored", { count }), { action: editor.undoAction() });
};
</script>

<template>
  <div class="page">
    <PageClose />
    <h1 class="page-title">{{ $t("deck.myDecks") }}</h1>
    <div class="mt-3 flex flex-wrap gap-2">
      <button type="button" class="btn btn-primary" @click="create">{{ $t("New Deck") }}</button>
      <button type="button" class="btn" @click="dialogs.open('import')">{{ $t("deck.openLink") }}</button>
      <button type="button" class="btn" :disabled="!decks.canUndo.value" @click="undo">
        <Undo2 aria-hidden="true" />{{ $t("deck.undo") }}
      </button>
    </div>

    <ul v-if="decks.decks.value.length" class="decks" data-decks>
      <li
        v-for="deck in decks.decks.value"
        :key="deck.id"
        :class="{ current: deck.id === decks.currentId.value }"
      >
        <div>
          <CardThumb v-if="oshiOf(deck)" :card="oshiOf(deck)!" />
          <span v-else class="slot"><span class="sr-only">{{ $t("deck.noOshi") }}</span></span>
        </div>
        <div class="min-w-0">
          <h2 class="page-h3 [overflow-wrap:anywhere]">{{ deckName(deck) }}</h2>
          <p v-if="deck.author" class="text-[13px] text-muted-foreground">{{ deck.author }}</p>
          <p class="text-[13px]">
            {{
              decks.sections
                .map((s) => `${editor.sectionName(s.key)} ${deck[s.field].length}/${s.limit}`)
                .join(" · ")
            }}
          </p>
          <span v-if="deck.id === decks.currentId.value" class="state state-on">
            {{ $t("deck.openNow") }}
          </span>
          <div class="mt-2 flex flex-wrap gap-0.5">
            <button type="button" class="btn btn-primary" @click="open(deck)">
              {{ $t("deck.openDeck") }}
            </button>
            <button
              type="button"
              class="icon-btn"
              :aria-label="`${$t('deck.share')}: ${deckName(deck)}`"
              @click="dialogs.open('share', deck.id)"
            >
              <Share2 aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-btn"
              :aria-label="`${$t('deck.duplicate')}: ${deckName(deck)}`"
              @click="duplicate(deck)"
            >
              <Copy aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-btn"
              :aria-label="`${$t('deck.rename')}: ${deckName(deck)}`"
              @click="dialogs.open('rename', deck.id)"
            >
              <Pencil aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-btn"
              :aria-label="`${$t('Delete')}: ${deckName(deck)}`"
              @click="remove(deck)"
            >
              <Trash2 aria-hidden="true" />
            </button>
          </div>
        </div>
      </li>
    </ul>
    <p v-else class="mt-4 text-muted-foreground">{{ $t("deck.none") }}</p>

    <h2 class="page-h2">{{ $t("deck.backup") }}</h2>
    <p class="max-w-[68ch]">{{ $t("deck.backupHint") }}</p>
    <div class="mt-3 flex flex-wrap gap-2">
      <button type="button" class="btn" :disabled="!decks.decks.value.length" @click="saveBackup">
        {{ $t("deck.saveBackup") }}
      </button>
      <label class="btn focus-within:outline-2 focus-within:outline-offset-2">
        {{ $t("deck.restore") }}
        <input class="sr-only" type="file" accept=".json,application/json" data-restore @change="restore" />
      </label>
    </div>
  </div>
</template>

<style scoped>
.decks {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(310px, 100%), 1fr));
  gap: 12px;
  margin-top: 14px;
}
.decks > li {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr);
  gap: 10px;
  padding: 12px 10px;
  border: 2px solid transparent;
  border-radius: 16px;
  background: var(--card);
}
.decks > li.current {
  border-color: var(--foreground);
}
.decks .slot {
  border-radius: 8px;
}
.decks .btn {
  padding: 6px 12px;
}
</style>
