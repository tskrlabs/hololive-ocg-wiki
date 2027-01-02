/**
 * Every word of the interface, in all seven languages (#57, #58).
 *
 * A missing string shows as its own dotted path, in production, in one language, and nothing
 * else notices. These compare the files with each other and with what the code asks for.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { LOCALES } from "@holo/schema/enums";

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url));

function flatten(node: Record<string, unknown>, path = ""): [string, string][] {
  return Object.entries(node).flatMap(([key, value]) =>
    typeof value === "string"
      ? [[path + key, value] as [string, string]]
      : flatten(value as Record<string, unknown>, `${path}${key}.`),
  );
}
const strings = Object.fromEntries(
  LOCALES.map((locale) => [
    locale,
    new Map(flatten(JSON.parse(readFileSync(at(`../i18n/locales/${locale}.json`), "utf8")))),
  ]),
);
const english = strings.en!;

/** Names from the card data, generated and checked elsewhere (`make check-schema`). */
const isCardData = (key: string) => /^(sets|names|tags)\./.test(key);

function sources(dir: string): string {
  return readdirSync(dir)
    .map((entry) => {
      const path = join(dir, entry);
      if (statSync(path).isDirectory()) return sources(path);
      return /\.(vue|ts)$/.test(entry) ? readFileSync(path, "utf8") : "";
    })
    .join("\n");
}
const code = sources(at("../app"));

describe("the seven languages", () => {
  it.each(LOCALES.filter((locale) => locale !== "en"))("%s has the same strings as English", (locale) => {
    const keys = (map: Map<string, string>) =>
      [...map.keys()].filter((key) => !isCardData(key)).sort();
    expect(keys(strings[locale]!)).toEqual(keys(english));
  });

  it.each(LOCALES)("%s keeps every {placeholder}, and has no empty string", (locale) => {
    const holes = (text: string) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort().join();
    const wrong = [...strings[locale]!].filter(
      ([key, text]) => !text.trim() || (english.has(key) && holes(text) !== holes(english.get(key)!)),
    );
    expect(wrong).toEqual([]);
  });

  /** The site's name, and the game's own terms, which are printed in English on the cards. */
  const isGameTerm = (key: string) =>
    /^(nuxtSiteConfig|fields|cardTypes|keywordType|bloomLevel|rarity|bar)\./.test(key)
    || ["Oshi", "Main Deck", "Deck", "Filter"].includes(key);

  it.each(LOCALES.filter((locale) => locale !== "en"))("%s has nothing left in English", (locale) => {
    const left = [...strings[locale]!].filter(
      ([key, text]) =>
        !isCardData(key) && !isGameTerm(key) && text === english.get(key) && /[a-z]{2}/i.test(text),
    );
    expect(left).toEqual([]);
  });
});

describe("the code and the words", () => {
  it("asks only for strings that exist", () => {
    const asked = [...code.matchAll(/\bt\(\s*(["'])((?:(?!\1).)+)\1/g)].map((match) => match[2]!);
    expect(asked.length).toBeGreaterThan(200);
    expect([...new Set(asked)].filter((key) => !key.endsWith(".") && !english.has(key)))
      .toEqual([]);
  });
});
