/** Finding a deck in whatever somebody pasted, and fitting its picture (ADR 0017 D6). */
import { describe, expect, it } from "vitest";

import { encode } from "../app/composables/deckCode";
import { pictureColumns } from "../app/composables/deckPicture";
import { codeFromText } from "../app/composables/useDeckNames";

const code = encode({
  id: "大会-1", name: "大会 ~", author: "", version: "0.9.0", cardRefFormat: "image-key",
  oshiCardIds: ["hBP01/hBP01-001_OSR"], mainCardIds: [], yellCardIds: [],
});

describe("codeFromText", () => {
  it.each([
    ["a code", code],
    ["a link", `https://hololive-ocg-wiki.tskrlabs.com/tc/deck/${code}`],
    ["a link the browser has escaped", `https://x.test/en/deck/${encodeURIComponent(code)}`],
    ["a link with more behind it", `https://x.test/en/deck/${code}?utm=1#x`],
    ["a chat message", `look at this!\nhttps://x.test/en/deck/${code} what do you think`],
    ["a code in a sentence", `my deck: ${code}`],
  ])("finds it in %s", (_name, text) => {
    expect(codeFromText(text)).toBe(code);
  });

  it.each(["", "hello", "https://x.test/en/deck/", "https://x.test/en/deck/not-a-deck-at-all"])(
    "says there is none in %j",
    (text) => expect(codeFromText(text)).toBeNull(),
  );
});

it("fits every deck into its picture", () => {
  const [width, height, gap] = [826, 690, 12];
  for (let count = 1; count <= 71; count++) {
    const columns = pictureColumns(count, width, height, gap);
    const card = (width - (columns - 1) * gap) / columns;
    expect(Math.ceil(count / columns) * (card * (559 / 400) + gap) - gap).toBeLessThanOrEqual(height);
  }
});
