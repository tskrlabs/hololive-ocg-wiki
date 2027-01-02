<script setup lang="ts">
/** What can be done to a whole deck. Nothing asks "Sure?": everything has Undo. */
import { Copy, Eraser, Pencil, Square, Trash2 } from "lucide-vue-next";

const { t } = useI18n();
const decks = useDecks();
const dialogs = useDialogs();
const { show } = useNotice();
const { undoAction } = useDeckEditor();
const { deckName } = useDeckNames();

const deck = computed(() =>
  dialogs.current.value?.name === "deck-menu" ? decks.find(dialogs.current.value.arg ?? "") : null,
);
const last = ref(deck.value);
watch(deck, (now) => { if (now) last.value = now; });

const duplicate = () => {
  const copy = last.value && decks.duplicateDeck(last.value.id);
  dialogs.close();
  if (copy) show(t("deck.duplicated", { name: deckName(copy) }), { action: undoAction() });
};
const stop = () => {
  decks.setCurrentDeck(null);
  dialogs.close();
};
const clear = () => {
  const count = decks.clearDeck();
  dialogs.close();
  if (count) show(t("deck.cleared", { count }), { action: undoAction() });
};
const remove = () => {
  const gone = last.value;
  if (!gone) return;
  decks.deleteDeck(gone.id);
  dialogs.close();
  show(t("deck.deleted", { name: deckName(gone) }), { action: undoAction() });
};
</script>

<template>
  <AppDialog name="deck-menu" :title="last ? deckName(last) : ''" place="bottom">
    <div v-if="last" class="menu-list">
      <button type="button" @click="dialogs.open('rename', last.id)">
        <Pencil aria-hidden="true" />{{ $t("deck.rename") }}
      </button>
      <button type="button" @click="duplicate">
        <Copy aria-hidden="true" />{{ $t("deck.duplicate") }}
      </button>
      <button type="button" @click="stop">
        <Square aria-hidden="true" />{{ $t("deck.stopBuilding") }}
      </button>
      <hr />
      <button type="button" @click="clear">
        <Eraser aria-hidden="true" />
        <span>{{ $t("deck.clear") }}<br /><small>{{ $t("deck.canUndo") }}</small></span>
      </button>
      <button type="button" @click="remove">
        <Trash2 aria-hidden="true" />
        <span>{{ $t("Delete") }}<br /><small>{{ $t("deck.canUndo") }}</small></span>
      </button>
    </div>
  </AppDialog>
</template>
