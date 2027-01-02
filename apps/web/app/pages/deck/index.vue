<script setup lang="ts">
/** The open deck (ADR 0017 D6). `/deck/{code}` beside it is a deck from a link. */
import { Ellipsis, Share2, Undo2 } from "lucide-vue-next";

const { t, locale } = useI18n();
const localePath = useLocalePath();
const decks = useDecks();
const dialogs = useDialogs();
const { closePage } = usePageNav();
const { show } = useNotice();
const { deckName } = useDeckNames();

const deck = decks.currentDeck;

useSeoMeta({ title: () => (deck.value ? deckName(deck.value) : t("Deck")), robots: "noindex, nofollow" });
useHead({ htmlAttrs: { lang: locale.value } });

const create = () => {
  decks.addDeck(decks.createNewDeck(t("deck.newName")));
  show(t("deck.started"), {
    action: { label: t("deck.nameIt"), run: () => dialogs.open("rename", decks.currentId.value!) },
  });
};
const undo = () => {
  if (decks.undo()) show(t("deck.undone"));
};
</script>

<template>
  <div class="page">
    <PageClose />
    <template v-if="deck">
      <h1 class="page-title">{{ deckName(deck) }}</h1>
      <p v-if="deck.author" class="mt-1 text-[17px] text-muted-foreground">
        {{ $t("Author") }}: {{ deck.author }}
      </p>
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" class="btn" @click="dialogs.open('share', deck.id)">
          <Share2 aria-hidden="true" />{{ $t("deck.share") }}
        </button>
        <NuxtLink :to="localePath('/decks')" class="btn">{{ $t("deck.myDecks") }}</NuxtLink>
        <button type="button" class="btn" :disabled="!decks.canUndo.value" @click="undo">
          <Undo2 aria-hidden="true" />{{ $t("deck.undo") }}
        </button>
        <button
          type="button"
          class="btn"
          :aria-label="$t('Options')"
          data-deck-menu
          @click="dialogs.open('deck-menu', deck.id)"
        >
          <Ellipsis aria-hidden="true" />
        </button>
      </div>
      <DeckBody :deck="deck">
        <template #empty>
          <button type="button" class="btn btn-primary" @click="closePage">
            {{ $t("deck.addCards") }}
          </button>
        </template>
      </DeckBody>
    </template>

    <template v-else>
      <h1 class="page-title">{{ $t("deck.noneOpen") }}</h1>
      <p class="my-3">{{ $t("deck.noneOpenHint") }}</p>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" @click="create">{{ $t("New Deck") }}</button>
        <NuxtLink :to="localePath('/decks')" class="btn">
          {{ $t("deck.myDecks") }} ({{ decks.decks.value.length }})
        </NuxtLink>
        <button type="button" class="btn" @click="dialogs.open('import')">
          {{ $t("deck.openLink") }}
        </button>
      </div>
    </template>
  </div>
</template>
