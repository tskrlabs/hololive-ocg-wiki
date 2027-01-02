/**
 * Every button and link has a name, whatever it shows (#51).
 *
 * Read from the templates: a button with nothing but an icon in it is silent to a screen reader
 * unless it says `aria-label`, and that is easy to forget and impossible to see.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parse, type TemplateChildNode } from "@vue/compiler-dom";
import { describe, expect, it } from "vitest";

const files = (dir: string): string[] =>
  readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) return entry === "ui" ? [] : files(path);
    return entry.endsWith(".vue") ? [path] : [];
  });

type Node = TemplateChildNode & { tag?: string; props?: { name: string; rawName?: string; arg?: { content: string } }[]; children?: Node[] };
const has = (node: Node, name: string) =>
  !!node.props?.some((prop) => prop.name === name || prop.arg?.content === name);
/** Text, an interpolation, a slot, or a component that carries its own. */
const speaks = (node: Node): boolean => {
  if (node.type === 2) return !!(node as unknown as { content: string }).content.trim();
  if (node.type === 5) return true;
  if (node.type !== 1) return false;
  if (has(node, "aria-hidden")) return false;
  if (node.tag === "slot" || node.tag === "CopyText") return true;
  return (node.children ?? []).some(speaks);
};

const silent: string[] = [];
let seen = 0;
for (const path of files(fileURLToPath(new URL("../app", import.meta.url)))) {
  const source = readFileSync(path, "utf8");
  const walk = (node: Node) => {
    if (["button", "a", "NuxtLink"].includes(node.tag ?? "")) {
      seen++;
      const named = has(node, "aria-label") || has(node, "aria-hidden") || speaks(node)
        || (node.children ?? []).some((child) => child.tag === "img" && has(child, "alt"));
      if (!named) silent.push(`${path.split("/app/").at(-1)}:${node.loc.start.line}`);
    }
    (node.children ?? []).forEach(walk);
  };
  for (const node of parse(source, { parseMode: "sfc" } as never).children as Node[]) {
    if (node.tag === "template") {
      const inner = parse(source.slice(node.loc.start.offset, node.loc.end.offset)).children as Node[];
      inner.forEach(walk);
    }
  }
}

describe("controls", () => {
  it("all have a name", () => {
    expect(seen).toBeGreaterThan(80);
    expect(silent).toEqual([]);
  });
});
