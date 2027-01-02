/**
 * Rules notices: the official event rules, current and ended (ADR 0015).
 *
 * A notice is not a card. It has no number, is in no deck and no search result, and comes
 * from its own endpoints. The one thing it shares with cards is the `card_sets` value, and
 * that is the join the box above the results uses. Which cards are legal is decided by that
 * tag on the cards, never by reading the text here.
 */

import type {
  ArchivedNotice,
  Notice,
  NoticeCollection,
  PastNoticeCollection,
} from "@holo/schema";

export type AnyNotice = Notice | ArchivedNotice;

/** How the official list marks an event in `card_sets`, which also holds the products. */
export const USABLE_PREFIX = "【使用可能カード】";

const OFFICIAL_CARD_LIST = "https://hololive-official-cardgame.com/cardlist/";

export interface NoticeText {
  title: string;
  /** Null when this locale has no translation: the caller shows the original and says so. */
  body: string | null;
  original: { title: string; body: string };
  isSource: boolean;
}

export function noticeText(notice: AnyNotice, locale: string): NoticeText {
  const source = notice.translations.ja!;
  const local = notice.translations[locale];
  return {
    title: local?.name ?? source.name,
    body: local?.body ?? null,
    original: { title: source.name, body: source.body ?? "" },
    isSource: locale === "ja",
  };
}

/**
 * The event's name. The fallback is for a file published before `event_names` existed: the
 * filter value without its leading 【使用可能カード】.
 */
export function noticeEvent(notice: AnyNotice, locale: string): string {
  const named = notice.event_names?.[locale] ?? notice.event_names?.ja;
  if (named) return named;
  return (notice.card_sets ?? [])
    .map((set) => set.replace(/^【[^】]*】\s*/, "") || set)
    .join(" / ");
}

/** The current notices that explain this set filter. */
export function noticesForSet(notices: readonly Notice[], set: string): Notice[] {
  return set ? notices.filter((notice) => notice.card_sets?.includes(set)) : [];
}

/**
 * Past notices, minus any that is also current.
 *
 * The two lists are separate responses with a day's cache each, so a browser can briefly
 * hold a list from before a notice ended and one from after.
 */
export function pastOnly(
  past: readonly ArchivedNotice[],
  current: readonly Notice[],
): ArchivedNotice[] {
  const identity = (n: AnyNotice) => `${n.image_key}\n${n.translations.ja?.body ?? ""}`;
  const listed = new Set(current.map(identity));
  return past.filter((notice) => !listed.has(identity(notice)));
}

/**
 * Where to read it on the official site.
 *
 * A current notice has its own page. An ended one does not, and its old id may now belong
 * to something else, so that links to the card list.
 */
export function officialNoticeUrl(notice: AnyNotice): string {
  return "id" in notice && !("ended_on" in notice)
    ? `${OFFICIAL_CARD_LIST}?id=${encodeURIComponent(notice.id)}`
    : OFFICIAL_CARD_LIST;
}

/** Stable across a renumbering, so a shared `#anchor` keeps working. */
export function noticeAnchor(notice: AnyNotice): string {
  return "key" in notice ? notice.key : notice.image_key.split("/").pop()!;
}

/** The days it was seen on the list, or null for a file that predates the dates. */
export function noticeDates(notice: AnyNotice, locale: string): string | null {
  if (!notice.first_seen || !notice.last_seen) return null;
  const format = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(locale === "tc" ? "zh-TW" : locale, {
      year: "numeric",
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  const [first, last] = [format(notice.first_seen), format(notice.last_seen)];
  return first === last ? first : `${first} – ${last}`;
}

/**
 * Both lists, each fetched once and only when something asks.
 *
 * On demand because most visits never pick an event filter, and every `/api` call is a
 * billed Worker request.
 */
export const useNotices = () => {
  const current = useState<Notice[] | null>("notices-current", () => null);
  const past = useState<ArchivedNotice[] | null>("notices-past", () => null);

  const loadCurrent = async () => {
    if (current.value) return;
    current.value = (await $fetch<NoticeCollection>("/api/notices")).notices ?? [];
  };

  const loadPast = async () => {
    if (past.value) return;
    past.value = (await $fetch<PastNoticeCollection>("/api/notices/past")).notices ?? [];
  };

  return { current, past, loadCurrent, loadPast };
};
