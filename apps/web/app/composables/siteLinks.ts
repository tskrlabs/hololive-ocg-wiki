/** Places outside the site, each written down once. */
export const GITHUB_URL = "https://github.com/tskrlabs/hololive-ocg-wiki";
export const KOFI_URL = "https://ko-fi.com/lichingchester";
export const OFFICIAL_CARD_LIST = "https://hololive-official-cardgame.com/cardlist/";
export const DECK_RULES_URL = "https://hololive-official-cardgame.com/rules/deck-building-rule/";

/** The official page of one card. */
export const officialCardUrl = (id: string): string =>
  `${OFFICIAL_CARD_LIST}?id=${encodeURIComponent(id)}`;

/**
 * The Discord invite, from `/api/info`, which can change without a release. Invites expire, and
 * one written into the site would be wrong until the next deploy. Empty until it is known.
 */
export const useDiscordUrl = () => {
  const url = useState<string>("discordUrl", () => "");
  if (!url.value) {
    void $fetch<{ "discord-invite-url"?: string }>("/api/info")
      .then((info) => { url.value = info["discord-invite-url"] ?? ""; })
      .catch(() => {});
  }
  return url;
};
