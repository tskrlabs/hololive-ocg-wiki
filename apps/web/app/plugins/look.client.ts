/** What the stylesheet has to know before the first page is drawn. */
export default defineNuxtPlugin(() => {
  const root = document.documentElement;
  const { calm, system } = useCalm();
  const query = window.matchMedia("(prefers-reduced-motion: reduce)");
  query.addEventListener("change", () => {
    system.value = query.matches;
  });
  watch(calm, (still) => { root.dataset.motion = still ? "calm" : "full"; }, { immediate: true });

  // Firefox draws the glass bar without its blur while a box that scrolls by itself lies behind
  // it, as the hand does. The stylesheet makes the bar nearly solid there.
  root.toggleAttribute("data-firefox", /Firefox\//.test(navigator.userAgent));

  void useLook().load();
});
