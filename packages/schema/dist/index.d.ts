/**
 * DO NOT EDIT — generated from the pydantic models in packages/schema/src/holo_schema/.
 *
 * Regenerate with `make generate`. `make check` fails if this file is stale.
 */

// The canonical contract — what the pipeline writes and D1 stores.
export type {
  Card,
  CardCollection,
  Art,
  Keyword,
  OshiSkill,
  OshiStageSkill,
  Translation,
  Translations,
  TranslatedArt,
  TranslatedKeyword,
  TranslatedOshiSkill,
  QaItem,
  RelatedCards,
} from './card.d.ts';

// The API response shape — one card, one locale, flattened.
export type {
  LocalizedCard,
  LocalizedArt,
  LocalizedKeyword,
  LocalizedOshiSkill,
  LocalizedOshiStageSkill,
} from './localized-card.d.ts';

// Rules notices: not cards, served by /api/notices and /api/notices/past.
export type { Notice, NoticeCollection, NoticeTranslation } from './notice.d.ts';
export type { ArchivedNotice, PastNoticeCollection } from './past-notice.d.ts';
// What the site knows beyond the cards (ADR 0017). Each may be missing.
export type { FeaturedSet, Spotlight } from './spotlight.d.ts';
export type { CardTints } from './card-tints.d.ts';
export type { CardUpdate, UpdateLog } from './updates.d.ts';

// Enum types and their runtime values.
export * from './enums.ts';
