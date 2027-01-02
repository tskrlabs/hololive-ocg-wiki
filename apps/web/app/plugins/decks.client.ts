/** Reads the decks before any page does, and follows what other tabs write. */
import { STORAGE_KEY } from "~/composables/decks-states";

export default defineNuxtPlugin((nuxtApp) => {
  const decks = useDecks();
  const converted = decks.load();

  // Two tabs each had their own copy, and the one saved last won. Now a change in one is in the
  // other before it can be overwritten.
  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY || event.key === null) decks.load();
  });

  // Said once, after the page is there to say it on (ADR 0014). Nothing to confirm: the deck
  // holds the cards it always meant to.
  if (converted > 0) {
    nuxtApp.hook("app:mounted", () => {
      useNotice().show(nuxtApp.$i18n.t("deck.migration.updated", { count: converted }));
    });
  }
});
