/**
 * The light: two soft colours behind the page, from the card in front of you (ADR 0017 D4).
 *
 * `SpotlightLight.vue` draws it. A new colour fades in over the old one; animating the colour
 * itself repainted two screen-sized gradients on every frame. During a fast swipe only the last
 * colour counts.
 */
import type { Tint } from "~/composables/useLook";

export interface Light {
  hue: number;
  chroma: number;
}

/** Art is paler than light should be, and very vivid art is louder. */
export const lightChroma = (thousandths: number): number =>
  Math.max(0.07, Math.min(0.19, (thousandths / 1000) * 1.45));

const FADE = 460;
let busy: ReturnType<typeof setTimeout> | undefined;
let waiting: Tint | null = null;
let tintTimer: ReturnType<typeof setTimeout> | undefined;

export const useLight = () => {
  const lights = useState<[Light, Light] | null>("light", () => null);

  const shine = (tint: Tint) => {
    const [h1, c1, h2, c2] = tint;
    const now = lights.value;
    if (now && now[0].hue === h1 && now[1].hue === h2 && now[0].chroma === lightChroma(c1)) {
      waiting = null;
      return;
    }

    // The page's own greys carry the hue too. That restyles everything, so it waits until a
    // swipe has settled.
    clearTimeout(tintTimer);
    const paint = () => document.documentElement.style.setProperty("--hue", String(h1));
    if (now) tintTimer = setTimeout(paint, 180);
    else paint();

    if (busy) {
      waiting = tint;
      return;
    }
    lights.value = [
      { hue: h1, chroma: lightChroma(c1) },
      { hue: h2, chroma: lightChroma(c2) },
    ];
    busy = setTimeout(() => {
      busy = undefined;
      const next = waiting;
      waiting = null;
      if (next) shine(next);
    }, FADE);
  };

  return { lights, shine };
};
