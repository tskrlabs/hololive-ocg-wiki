/**
 * Going to the results after a search or a filter change, from wherever it was asked.
 *
 * On the list it scrolls to them: the newest set is above, and a search that changes something
 * below the screen looks like nothing happened.
 */
export const useResults = () => {
  const { go } = usePageNav();
  const localePath = useLocalePath();
  const route = useRoute();
  const { calm } = useCalm();
  /** Set while the results should be brought into view. `CardGrid` answers it. */
  const wanted = useState<boolean>("resultsWanted", () => false);

  const showResults = () => {
    wanted.value = true;
    if (route.path !== localePath("/")) go(localePath("/"));
  };

  /** Scroll to the results if they were asked for. */
  const arrive = (element: HTMLElement | null) => {
    if (!wanted.value || !element) return;
    wanted.value = false;
    window.scrollTo({
      top: element.getBoundingClientRect().top + window.scrollY - 8,
      behavior: calm.value ? "instant" : "smooth",
    });
  };

  return { showResults, arrive, wanted };
};
