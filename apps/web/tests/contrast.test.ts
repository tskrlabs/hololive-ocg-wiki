/**
 * No card can make text hard to read (ADR 0017 D4).
 *
 * The palette takes its hue from a card, so a pair that passes today could fail with a card that
 * comes out next year. This reads the real values out of `tailwind.css` and checks every pair at
 * every hue, in both themes, against WCAG AA.
 */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { lightChroma } from "../app/composables/useLight";

const css = readFileSync(new URL("../app/assets/css/tailwind.css", import.meta.url), "utf8");
const pill = readFileSync(new URL("../app/components/card/CardPill.vue", import.meta.url), "utf8");

const block = (selector: string) => {
  const from = css.indexOf(`\n${selector} {`);
  return Object.fromEntries(
    [...css.slice(from, css.indexOf("\n}", from)).matchAll(/--([\w-]+):\s*([^;]+);/g)].map(
      (match) => [match[1]!, match[2]!],
    ),
  );
};
const light = block(":root");
const themes = { light, dark: { ...light, ...block(".dark") } };

type Rgb = [number, number, number];

/** oklch to linear sRGB, cut off at the edges as browsers do on an sRGB screen. */
function rgb(l: number, c: number, h: number): Rgb {
  const a = c * Math.cos((h * Math.PI) / 180);
  const b = c * Math.sin((h * Math.PI) / 180);
  const L = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const M = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const S = (l - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    4.0767416621 * L - 3.3077115913 * M + 0.2309699292 * S,
    -1.2684380046 * L + 2.6097574011 * M - 0.3413193965 * S,
    -0.0041960863 * L - 0.7034186147 * M + 1.707614701 * S,
  ].map((value) => Math.max(0, Math.min(1, value))) as Rgb;
}
const luminance = ([r, g, b]: Rgb) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
const contrast = (a: Rgb, b: Rgb) => {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
};

function colour(theme: Record<string, string>, name: string, hue: number): Rgb {
  const value = theme[name]!;
  const other = /^var\(--([\w-]+)\)$/.exec(value);
  if (other) return colour(theme, other[1]!, hue);
  const [, l, c, h] = /^oklch\(([\d.]+) ([\d.]+) (.+)\)$/.exec(value)!;
  return rgb(Number(l), Number(c), h === "var(--hue)" ? hue : Number(h));
}

const HUES = Array.from({ length: 360 }, (_, i) => i);
const SURFACES = ["background", "card", "secondary", "muted", "accent"];

describe.each(Object.entries(themes))("%s", (_name, theme) => {
  const worst = (text: string, surface: string) =>
    Math.min(...HUES.map((h) => contrast(colour(theme, text, h), colour(theme, surface, h))));

  it.each(SURFACES)("text and quiet text pass on %s", (surface) => {
    expect(worst("foreground", surface)).toBeGreaterThanOrEqual(4.5);
    expect(worst("muted-foreground", surface)).toBeGreaterThanOrEqual(4.5);
  });

  it.each(SURFACES)("what shows a state passes 3 to 1 on %s", (surface) => {
    expect(worst("border-strong", surface)).toBeGreaterThanOrEqual(3);
  });

  it("filled buttons pass", () => {
    expect(worst("primary-foreground", "primary")).toBeGreaterThanOrEqual(4.5);
    expect(worst("destructive-foreground", "destructive")).toBeGreaterThanOrEqual(4.5);
  });

  it("text passes on the light behind the page, in any colour it can have", () => {
    // The page's hue and the light's can differ, so each text is checked against every light.
    const texts = ["foreground", "muted-foreground"].flatMap((name) =>
      [0, 90, 180, 270].map((h) => colour(theme, name, h)),
    );
    const lights = ["light-1", "light-2"].flatMap((level) =>
      [0, 60, 120, 400].flatMap((chroma) =>
        HUES.map((h) =>
          rgb(Number(theme[level]), lightChroma(chroma) * Number(theme["light-chroma"]), h),
        ),
      ),
    );
    const worstPair = Math.min(...lights.map((back) => Math.min(...texts.map((ink) => contrast(ink, back)))));
    expect(worstPair).toBeGreaterThanOrEqual(4.5);
  });
});

it("white passes on the card control in any card's colour", () => {
  const level = Number(/--tone: oklch\(([\d.]+) var\(--c\)/.exec(pill)![1]);
  for (const chroma of [0, 0.05, 0.09, 0.13]) {
    for (const h of HUES) {
      expect(contrast([1, 1, 1], rgb(level, chroma, h))).toBeGreaterThanOrEqual(4.5);
    }
  }
});
