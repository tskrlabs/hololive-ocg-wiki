<script setup lang="ts">
/** A deck as a link, a code, a card list, and a picture where the browser may make one. */
import { Copy, Download, Image as ImageIcon, Share2 } from "lucide-vue-next";

import { decode } from "~/composables/deckCode";
import { canDrawCards, drawDeck } from "~/composables/deckPicture";
import type { Deck } from "~/types/deck";

const { t, locale } = useI18n();
const decks = useDecks();
const dialogs = useDialogs();
const { copy } = useCopyText();
const { show } = useNotice();
const { deckName } = useDeckNames();
const { sectionName } = useDeckEditor();
const { tintOf } = useLook();
const cardImage = useCardImage();
const { siteUrl } = useRuntimeConfig().public;

const deck = shallowRef<Deck | null>(null);
const open = computed(() => dialogs.current.value?.name === "share");
watch(
  () => dialogs.current.value,
  (now) => {
    if (now?.name !== "share") return;
    const arg = now.arg ?? "";
    deck.value = arg.startsWith("code:") ? decode(arg.slice(5)) : decks.find(arg);
  },
  { immediate: true },
);

const name = computed(() => (deck.value ? deckName(deck.value) : ""));
const link = computed(() => (deck.value ? decks.deckLink(deck.value) : null));
const { groups, oshi, unresolvedCards, isLoading, asText } = useDeckGroups(() =>
  open.value ? deck.value : null,
);
const text = computed(() => asText(name.value, deck.value?.author));

/* ------------------------------------------------------------- the picture */

const picture = shallowRef<HTMLCanvasElement | null>(null);
const pictureUrl = ref("");
/** `no` while the image host does not allow it: then nothing about a picture is shown. */
const pictures = ref<"asking" | "yes" | "no">("asking");
let run = 0;

watch([open, isLoading, groups, locale], async () => {
  const mine = ++run;
  picture.value = null;
  pictureUrl.value = "";
  const cards = groups.value.flatMap((group) => group.cards);
  if (!open.value || isLoading.value || !deck.value || cards.length === 0) return;

  const sample = oshi.value ?? cards[0]!.card;
  const can = await canDrawCards(cardImage(sample.image_key));
  if (mine !== run) return;
  pictures.value = can ? "yes" : "no";
  if (!can) return;

  const from = deck.value;
  const canvas = await drawDeck(
    {
      name: name.value,
      author: from.author,
      totals: decks.sections.map((s) => `${sectionName(s.key)} ${from[s.field].length}/${s.limit}`),
      oshi: oshi.value?.image_key ?? null,
      cards: [
        ...groups.value
          .filter((group) => group.key !== "oshi")
          .flatMap((group) => group.cards)
          .map(({ card, count }) => ({ imageKey: card.image_key as string | null, count })),
        ...unresolvedCards.value.map(({ count }) => ({ imageKey: null, count })),
      ],
      tint: tintOf(sample.image_key),
      site: siteUrl.replace(/^https?:\/\//, ""),
    },
    cardImage,
  ).catch(() => null);
  if (mine !== run || !canvas) return;
  picture.value = canvas;
  pictureUrl.value = canvas.toDataURL("image/webp", 0.85);
});

const asBlob = () =>
  new Promise<Blob>((resolve, reject) =>
    picture.value?.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("no picture")))),
  );
const savePicture = async () => {
  const file = name.value.replace(/[^\p{L}\p{N} _-]/gu, "").trim() || "deck";
  try {
    downloadBlob(await asBlob(), `${file}.png`);
  } catch {
    show(t("deck.pictureFailed"));
  }
};
const canCopyPicture = typeof ClipboardItem !== "undefined" && !!navigator.clipboard?.write;
const copyPicture = async () => {
  try {
    // The promise goes in as it is: Safari only allows it in the same tap.
    await navigator.clipboard.write([new ClipboardItem({ "image/png": asBlob() })]);
    show(t("deck.pictureCopied"), { onBar: true });
  } catch {
    show(t("clipboard.failed"), { onBar: true });
  }
};
const canShare = typeof navigator.share === "function";
const shareNative = () => {
  // Rejects when the player closes the sheet, which is an answer and not an error.
  void navigator.share({ url: link.value!.url, title: name.value }).catch(() => {});
};

/** What a Discord message holds without paying. */
const DISCORD_LIMIT = 2000;
</script>

<template>
  <AppDialog name="share" :title="`${$t('deck.share')}: ${name}`" place="bottom">
    <div v-if="deck && link" class="grid gap-3.5 px-5 py-4">
      <template v-if="pictures === 'yes'">
        <img
          v-if="pictureUrl"
          :src="pictureUrl"
          :alt="$t('deck.pictureOf', { name })"
          width="1200"
          height="900"
          class="h-auto w-full rounded-xl"
          data-picture
        />
        <div v-else class="aspect-[4/3] w-full animate-pulse rounded-xl bg-muted" />
        <div class="flex flex-wrap gap-2">
          <button type="button" class="btn btn-primary" :disabled="!picture" @click="savePicture">
            <Download aria-hidden="true" />{{ $t("deck.savePicture") }}
          </button>
          <button
            v-if="canCopyPicture"
            type="button"
            class="btn"
            :disabled="!picture"
            @click="copyPicture"
          >
            <ImageIcon aria-hidden="true" />{{ $t("deck.copyPicture") }}
          </button>
        </div>
      </template>

      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          class="btn"
          :class="{ 'btn-primary': pictures !== 'yes' }"
          data-copy-link
          @click="copy(link.url, $t('deck.linkCopied'))"
        >
          <Copy aria-hidden="true" />{{ $t("deck.copyLink") }}
        </button>
        <button type="button" class="btn" @click="copy(link.code, $t('deck.codeCopied'))">
          <Copy aria-hidden="true" />{{ $t("deck.copyCode") }}
        </button>
        <button type="button" class="btn" @click="copy(text, $t('deck.listCopied'))">
          <Copy aria-hidden="true" />{{ $t("deck.copyList") }}
        </button>
        <button v-if="canShare" type="button" class="btn" @click="shareNative">
          <Share2 aria-hidden="true" />{{ $t("More") }}
        </button>
      </div>
      <p class="text-[13px] text-muted-foreground">
        {{ $t("deck.linkHint") }}
        <template v-if="link.url.length > DISCORD_LIMIT">{{ $t("deck.linkTooLong") }}</template>
      </p>
    </div>
  </AppDialog>
</template>
