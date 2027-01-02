/**
 * The picture of a deck, drawn in the player's browser (ADR 0017 D6). Nothing is uploaded.
 *
 * ⚠️ A canvas holding an image from another origin cannot be saved unless that origin allows it,
 * and card images come from their own host. `canDrawCards` tries one first. Until the host sends
 * the header (docs/infra.md), the share dialog has no picture and no button for one.
 */
import type { Tint } from "~/composables/useLook";

export interface PictureDeck {
  name: string;
  author?: string;
  /** "Oshi 1/1", "Main Deck 50/50", "Cheer 20/20" */
  totals: string[];
  oshi: string | null;
  cards: { imageKey: string | null; count: number }[];
  tint: Tint;
  site: string;
}

const RATIO = 559 / 400;

/**
 * Asked for with `?canvas`, so it is its own entry in every cache. Card images are kept for a
 * year, and a copy kept from before the header existed would fail for as long.
 */
const load = (url: string): Promise<HTMLImageElement | null> =>
  new Promise((resolve) => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.onload = () => resolve(image);
    image.onerror = () => resolve(null);
    image.src = `${url}?canvas`;
  });

let allowed: Promise<boolean> | null = null;
export const canDrawCards = (sampleUrl: string): Promise<boolean> =>
  (allowed ??= load(sampleUrl).then((image) => {
    if (!image) allowed = null; // It may have been the network: ask again next time.
    return image !== null;
  }));

/** The fewest columns that fit every card in the space. */
export function pictureColumns(count: number, width: number, height: number, gap: number): number {
  let columns = 4;
  for (; columns < 16; columns++) {
    const card = (width - (columns - 1) * gap) / columns;
    if (Math.ceil(count / columns) * (card * RATIO + gap) - gap <= height) break;
  }
  return columns;
}

export async function drawDeck(
  deck: PictureDeck,
  imageUrl: (key: string) => string,
): Promise<HTMLCanvasElement> {
  const canvas = document.createElement("canvas");
  canvas.width = 1200;
  canvas.height = 900;
  const ctx = canvas.getContext("2d")!;
  const font = getComputedStyle(document.body).fontFamily;
  await document.fonts.ready;

  const [hue, , hue2] = deck.tint;
  const back = ctx.createLinearGradient(0, 0, 1200, 900);
  back.addColorStop(0, `oklch(0.3 0.07 ${hue})`);
  back.addColorStop(1, `oklch(0.16 0.04 ${hue2})`);
  ctx.fillStyle = back;
  ctx.fillRect(0, 0, 1200, 900);

  const card = (x: number, y: number, width: number, image: HTMLImageElement | null, r: number) => {
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(x, y, width, width * RATIO, r);
    ctx.clip();
    if (image) ctx.drawImage(image, x, y, width, width * RATIO);
    else {
      ctx.fillStyle = "#ffffff22";
      ctx.fill();
    }
    ctx.restore();
  };

  ctx.fillStyle = "#fff";
  ctx.font = `800 46px ${font}`;
  let name = deck.name;
  while (ctx.measureText(name).width > 1110 && name.length > 2) name = `${name.slice(0, -2)}…`;
  ctx.fillText(name, 40, 74);
  ctx.font = `600 22px ${font}`;
  ctx.fillText([deck.author, deck.totals.join("   ")].filter(Boolean).join("   ·   "), 40, 112);

  const left = deck.oshi ? 334 : 40;
  if (deck.oshi) card(40, 146, 270, await load(imageUrl(deck.oshi)), 14);

  const [width, height, gap] = [1160 - left, 690, 12];
  const columns = pictureColumns(deck.cards.length, width, height, gap);
  const size = (width - (columns - 1) * gap) / columns;
  const images = await Promise.all(
    deck.cards.map(({ imageKey }) => (imageKey ? load(imageUrl(imageKey)) : null)),
  );
  deck.cards.forEach(({ count }, i) => {
    const x = left + (i % columns) * (size + gap);
    const y = 146 + Math.floor(i / columns) * (size * RATIO + gap);
    card(x, y, size, images[i] ?? null, 8);
    const r = Math.max(15, size * 0.15);
    ctx.fillStyle = "#15131a";
    ctx.beginPath();
    ctx.roundRect(x + 5, y + 5, r * 2.4, r * 1.5, r);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = `800 ${r}px ${font}`;
    ctx.textAlign = "center";
    ctx.fillText(`×${count}`, x + 5 + r * 1.2, y + 5 + r * 1.1);
    ctx.textAlign = "left";
  });

  ctx.font = `500 18px ${font}`;
  ctx.fillStyle = "#ffffffd0";
  ctx.fillText(deck.site, 40, 872);
  return canvas;
}
