<script setup lang="ts">
/**
 * A deck from a link: to look at, and to save when the reader says so (ADR 0017 D6).
 *
 * ⚠️ The route and the code are frozen. Links to decks are in chats nobody can edit, back to the
 * first version of the site, and `deckCode.decode` still reads all of them.
 */
import { Share2 } from "lucide-vue-next";

import { decode } from "~/composables/deckCode";
import { sameDeck } from "~/composables/decks-states";

const { t, locale } = useI18n();
const route = useRoute();
const localePath = useLocalePath();
const decks = useDecks();
const editor = useDeckEditor();
const dialogs = useDialogs();
const { go } = usePageNav();
const { show } = useNotice();
const { deckName } = useDeckNames();

const code = computed(() => String(route.params.code ?? ""));
const deck = computed(() => decode(code.value));

/** What the reader already has under the same id. */
const mine = computed(() => (deck.value ? decks.find(deck.value.id) : null));
const isSaved = computed(() => !!deck.value && !!mine.value && sameDeck(mine.value, deck.value));

const title = computed(() => {
  if (!deck.value) return t("errors.deck.invalidCode");
  const name = deckName(deck.value);
  return deck.value.author ? `${name} by ${deck.value.author}` : name;
});
const description = computed(() => {
  if (!deck.value) return t("errors.deck.invalidCodeDetail");
  const counts = {
    deckName: deckName(deck.value),
    mainCount: deck.value.mainCardIds.length,
    yellCount: deck.value.yellCardIds.length,
    oshiCount: deck.value.oshiCardIds.length,
  };
  return deck.value.author
    ? t("deck.seo.descriptionWithAuthor", { ...counts, author: deck.value.author })
    : t("deck.seo.description", counts);
});
useSeoMeta({
  title,
  description,
  robots: "noindex, nofollow",
  ogTitle: title,
  ogDescription: description,
  ogType: "website",
  twitterCard: "summary",
  twitterTitle: title,
  twitterDescription: description,
});
useHead({ htmlAttrs: { lang: locale.value } });

const save = (how: "new" | "copy" | "replace") => {
  if (!deck.value) return;
  decks.saveShared(deck.value, how);
  show(t(how === "replace" ? "Deck updated successfully" : "Deck imported successfully"), {
    action: editor.undoAction(),
  });
  go(localePath("/deck"));
};
const openMine = () => {
  decks.setCurrentDeck(deck.value!.id);
  go(localePath("/deck"));
};
</script>

<template>
  <div class="page">
    <PageClose />
    <template v-if="deck">
      <p><span class="state">{{ $t("deck.shared") }}</span></p>
      <h1 class="page-title mt-2">{{ deckName(deck) }}</h1>
      <p v-if="deck.author" class="mt-1 text-[17px] text-muted-foreground">
        {{ $t("Author") }}: {{ deck.author }}
      </p>

      <!-- The old site replaced the saved deck here without a word. -->
      <div v-if="mine && !isSaved" class="ask" data-ask>
        <b>{{ $t("deck.haveOther") }}</b>
        <span>{{ $t("deck.nothingChangesYet") }}</span>
      </div>

      <div class="mt-3 flex flex-wrap gap-2">
        <button v-if="isSaved" type="button" class="btn btn-primary" @click="openMine">
          {{ $t("deck.alreadySaved") }}
        </button>
        <template v-else-if="mine">
          <button type="button" class="btn btn-primary" @click="save('copy')">
            {{ $t("deck.saveCopy") }}
          </button>
          <button type="button" class="btn" @click="save('replace')">
            {{ $t("deck.replaceMine") }}
          </button>
        </template>
        <button v-else type="button" class="btn btn-primary" @click="save('new')">
          {{ $t("deck.saveToMine") }}
        </button>
        <button type="button" class="btn" @click="dialogs.open('share', `code:${code}`)">
          <Share2 aria-hidden="true" />{{ $t("deck.share") }}
        </button>
      </div>
      <DeckBody :deck="deck" readonly />
    </template>

    <template v-else>
      <h1 class="page-title">{{ $t("errors.deck.invalidCode") }}</h1>
      <p class="my-3">{{ $t("errors.deck.invalidCodeDetail") }}</p>
      <button type="button" class="btn" @click="dialogs.open('import')">
        {{ $t("deck.tryAnother") }}
      </button>
    </template>
  </div>
</template>

<style scoped>
.ask {
  display: grid;
  gap: 4px;
  margin-top: 12px;
  padding: 12px 16px;
  border: 2px solid var(--foreground);
  border-radius: 14px;
  background: var(--card);
}
</style>
