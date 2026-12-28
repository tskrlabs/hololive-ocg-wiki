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

// Enum types and their runtime values.
export * from './enums.ts';
