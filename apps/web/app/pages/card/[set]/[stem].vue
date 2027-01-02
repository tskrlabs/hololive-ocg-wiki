<script setup lang="ts">
/**
 * A card's page (ADR 0009 D6, ADR 0017 D2).
 *
 * `/{locale}/card/{set}/{stem}`: the two segments are `image_key` verbatim. One page however it
 * is reached. From the list it is drawn at once from what the list knew, and the Q&A follows;
 * opened cold, it waits for the card.
 */
import type { Card, Locales } from "~/types/card";
import { cardDescription, cardTitle, cardImageUrl } from "@holo/schema/card-meta";

const route = useRoute();
const { locale, t } = useI18n();
const localePath = useLocalePath();
const cardQuery = useCardQuery();
const cardImage = useCardImage();
const { preview } = useCardMorphState();
const { enabled: showOriginal } = useShowOriginal();
const { shine } = useLight();
const { tintOf } = useLook();
const { siteUrl, imageBaseUrl } = useRuntimeConfig().public;

const set = computed(() => String(route.params.set ?? ""));
const stem = computed(() => String(route.params.stem ?? ""));
const key = computed(() => `${set.value}/${stem.value}`);

/** The card as far as it is known without asking. */
const known = (): Card | null =>
  cardQuery.peekCardByKey(key.value, locale.value as Locales)
  ?? (preview.value?.image_key === key.value && preview.value.locale === locale.value
    ? preview.value
    : null);

const card = shallowRef<Card | null>(known());
/**
 * A card that does not exist is **permanent** and a fetch that failed is **retryable**, and they
 * need different words (#38 §5).
 */
const status = ref<"loading" | "ready" | "notFound" | "error">(card.value ? "ready" : "loading");
/** The list leaves out the Q&A, so until the full card is here it is not "none". */
const full = ref(false);

async function load() {
  const wanted = key.value;
  const language = locale.value as Locales;
  full.value = false;
  card.value = known();
  status.value = card.value ? "ready" : "loading";
  try {
    const found = await cardQuery.getCardByKey(set.value, stem.value, language);
    // Moved on while this was in flight.
    if (wanted !== key.value || language !== locale.value) return;
    card.value = found ?? null;
    status.value = found ? "ready" : "notFound";
  } catch {
    if (wanted !== key.value) return;
    // Offline after the list loaded: a card without its Q&A beats no card.
    if (!card.value) status.value = "error";
  }
  full.value = true;
}

// ⚠️ Not awaited. The page must exist before anything is fetched, or a card would have nothing
// to grow into and the screen would stand still for as long as the request takes (ADR 0017 D3).
void load();
// The language switches in place, and so does one version of a card for another.
watch([key, locale], load);

watch([key, () => tintOf(key.value)], () => shine(tintOf(key.value)), { immediate: true });

/** `h1` takes the focus, so a screen reader starts at the card's name. */
const title = ref<HTMLElement | null>(null);
onMounted(() => title.value?.focus({ preventScroll: true }));

/**
 * The page's `<head>`, from the same function the Worker injects with (D8).
 *
 * This is the half that runs after hydration. unhead *adopts* the Worker's tags rather
 * than duplicating them — it keys existing `<head>` children by `dedupeKey` on mount — so
 * these update those elements in place, **provided both sides emit the same values**. A
 * mismatch would be cloaking, which is why neither side writes its own tag list.
 */
watchEffect(() => {
  if (!card.value) {
    // Only once it is known: while loading, the Worker's own tags are the right ones.
    if (status.value === "notFound") useSeoMeta({ title: t("Card not found") });
    return;
  }

  const description = cardDescription(card.value);
  const image = cardImageUrl(card.value.image_key, imageBaseUrl);
  // `cardTitle()` already ends in "| Hololive OCG Wiki", and `nuxt-seo-utils` appends
  // the site name to any `title` it is given — which produced it twice. `titleTemplate`
  // opts this page out, because the shared function has to own the whole string: the
  // Worker injects a `<title>` with no template to apply.
  const title = cardTitle(card.value);

  useSeoMeta({
    title,
    titleTemplate: "%s",
    description,
    ogType: "article",
    ogTitle: title,
    ogDescription: description,
    ogUrl: `${siteUrl}/${locale.value}/card/${card.value.image_key}`,
    ogImage: image,
    ogSiteName: "Hololive OCG Wiki",
    twitterCard: "summary_large_image",
    twitterTitle: title,
    twitterDescription: description,
    twitterImage: image,
  });
});
</script>

<template>
  <div v-if="status === 'ready' && card" class="card-page">
    <PageClose />
    <div class="left">
      <div class="hold">
        <CardArt
          :src="cardImage(card.image_key)"
          :alt="card.name ?? card.card_number"
          :card-key="card.image_key"
          :rarity="card.rarity_code"
        />
      </div>
    </div>

    <article class="right" data-reading>
      <h1 ref="title" class="page-title" tabindex="-1">
        <CopyText :text="card.name ?? card.card_number" />
      </h1>
      <p
        v-if="showOriginal && locale !== 'ja' && card.original?.name"
        lang="ja"
        class="original-name"
      >
        <CopyText :text="card.original.name" />
      </p>
      <p class="numbers">
        <CopyText :text="card.card_number" />
        <CopyText :text="$t(`rarity.${card.rarity_code}`)" />
      </p>

      <CardActions :card="card" class="mt-3 mb-4" />
      <p class="mb-3.5 text-[13px] text-muted-foreground">{{ $t("card.copyHint") }}</p>

      <CardFacts :card="card" />
      <CardSkills :card="card" />
      <CardVersions :card="card" />
      <CardQna :card="card" :loading="!full" />
    </article>
  </div>

  <div v-else-if="status === 'loading'" class="card-page" aria-busy="true">
    <PageClose />
    <div class="left"><div class="hold"><div class="art animate-pulse" /></div></div>
    <div class="right grid content-start gap-3">
      <div class="h-14 w-2/3 animate-pulse rounded-2xl bg-muted" />
      <div v-for="n in 4" :key="n" class="h-24 animate-pulse rounded-2xl bg-card" />
    </div>
  </div>

  <!-- Gone and not coming back. The Worker answers a real 404 for it, so a crawler agrees. -->
  <div v-else class="page">
    <PageClose />
    <template v-if="status === 'notFound'">
      <h1 class="page-title">{{ $t("Card not found") }}</h1>
      <p class="my-3">{{ $t("errors.card.notFound.detail") }}</p>
      <NuxtLink :to="localePath('/')" class="btn">{{ $t("Card List") }}</NuxtLink>
    </template>
    <template v-else>
      <h1 class="page-title">{{ $t("errors.cards.offline.title") }}</h1>
      <p class="my-3">{{ $t("errors.cards.offline.detail") }}</p>
      <button type="button" class="btn" @click="load">{{ $t("errors.retry") }}</button>
    </template>
  </div>
</template>

<style scoped>
.card-page {
  display: grid;
  grid-template-columns: minmax(0, 420px) minmax(0, 1fr);
  align-items: start;
  gap: 0 64px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 8px 32px calc(190px + env(safe-area-inset-bottom));
}
.card-page > :deep(.page-close) {
  float: none;
  grid-area: 1 / 2;
  justify-self: end;
  margin: 0;
}
.left {
  position: sticky;
  top: 20px;
  grid-area: 1 / 1;
}
.hold {
  width: min(100%, 58dvh);
  margin: 0 auto;
}
.right {
  grid-area: 1 / 2;
  min-width: 0;
}
.page-title:focus {
  outline: 0;
}
.original-name {
  margin-top: 6px;
  color: var(--muted-foreground);
  font-size: 17px;
  line-height: 1.4;
}
.numbers {
  display: flex;
  flex-wrap: wrap;
  gap: 0 14px;
  margin-top: 6px;
  font-variant-numeric: tabular-nums;
}
.numbers :deep(.copy) {
  display: inline-flex;
  align-items: center;
  min-width: 44px;
  min-height: 44px;
}
@media (max-width: 1000px) {
  .card-page {
    gap: 0 36px;
  }
}
/* A phone: the art stays at the top, and the text slides up over it. */
@media (max-width: 767px) {
  .card-page {
    display: block;
    padding: 0 0 calc(170px + env(safe-area-inset-bottom));
  }
  .left {
    top: 8px;
    padding: 0 20px;
  }
  .hold {
    width: min(74vw, 48dvh);
  }
  .right {
    position: relative;
    z-index: 1;
    margin-top: 18px;
    padding: 18px 16px 0;
    border-radius: 24px 24px 0 0;
    background: var(--background);
  }
  .page-title {
    font-size: clamp(32px, 10vw, 50px);
    padding-right: 0;
  }
  .card-page > :deep(.page-close) {
    position: fixed;
    top: max(52px, env(safe-area-inset-top));
    right: 10px;
  }
}
</style>
