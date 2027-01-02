#!/usr/bin/env node
/**
 * Serve the built site to a phone on the same network, with the real cards (`make phone`).
 *
 * `make dev` and `make preview` run on local fixtures: a few hundred cards, and a dev server
 * that is slower than the site. Judging an animation on a real phone needs the real build and
 * the full card list. So this serves `.output/public` and passes `/api` on to the live site.
 *
 * **It cannot write anything.** Only GET and HEAD are passed on, the public API has no other
 * methods, and no Cloudflare credentials are involved. Answers are kept in memory, so trying
 * the same card ten times costs the live database one read.
 *
 * **Files the live site does not have yet** come from this computer (ADR 0017): the colours, the
 * newest set and the update history from `holo-data build`, and the soft and depth pictures. Set
 * `LOOK_DIR` to where a build put them. Without them the site shows its neutral colours.
 *
 * Images are asked for at `/img`, so that the deck picture can be tried before the image host
 * allows it. `make phone` builds the site that way.
 *
 * Not the Worker: card pages are served without their injected metadata. Use `make preview`
 * for that.
 */
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { homedir, networkInterfaces } from "node:os";
import { extname, join, normalize, sep } from "node:path";
import { fileURLToPath } from "node:url";

const PORT = Number(process.env.PORT ?? 3100);
const API_ORIGIN = process.env.API_ORIGIN ?? "https://hololive-ocg-wiki.tskrlabs.com";
const SITE_DIR =
  process.env.SITE_DIR ?? fileURLToPath(new URL("../.output/public", import.meta.url));

/** Made on this computer, in the order they are looked for. */
const LOOK_DIR = process.env.LOOK_DIR ?? join(homedir(), ".holo-data", "spotlight");
const DEPTH_DIR = process.env.HOLO_DEPTH_DIR ?? join(homedir(), ".holo-data", "depth");
const CONTENT_DIR = fileURLToPath(new URL("../../../content", import.meta.url));
const IMAGE_ORIGIN = "https://img.hololive-ocg-wiki.tskrlabs.com";

const LOCAL_API = {
  "/api/spotlight": join(LOOK_DIR, "spotlight.json"),
  "/api/card-tints": join(LOOK_DIR, "card-tints.json"),
  "/api/updates": join(CONTENT_DIR, "updates.json"),
};

/** A file below a folder, or null. `..` does not get out. */
function inside(folder, name) {
  const path = normalize(join(folder, decodeURIComponent(name)));
  return path.startsWith(folder + sep) && existsSync(path) && statSync(path).isFile() ? path : null;
}

const localImage = (name) =>
  name.startsWith("depth/")
    ? inside(DEPTH_DIR, name.slice("depth/".length))
    : name.startsWith("soft/")
      ? inside(LOOK_DIR, name)
      : inside(join(LOOK_DIR, "webp"), name);

const TYPES = {
  ".css": "text/css",
  ".html": "text/html; charset=utf-8",
  ".ico": "image/x-icon",
  ".js": "text/javascript",
  ".json": "application/json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
};

/** @type {Map<string, Promise<{ status: number, type: string, body: Buffer }>>} */
const answers = new Map();

function fromLiveApi(url) {
  const known = answers.get(url);
  if (known) return known;
  const answer = fetch(`${API_ORIGIN}${url}`).then(async (response) => ({
    status: response.status,
    type: response.headers.get("content-type") ?? "application/json",
    body: Buffer.from(await response.arrayBuffer()),
  }));
  answers.set(url, answer);
  // Only a success is worth keeping: a 404 can be fixed and a 429 passes.
  answer.then(
    ({ status }) => (status < 200 || status > 299) && answers.delete(url),
    () => answers.delete(url),
  );
  return answer;
}

/** The file for a path, or the SPA shell, which is what the Worker's fallback serves. */
function fileFor(pathname) {
  const path = normalize(join(SITE_DIR, decodeURIComponent(pathname)));
  if (path === SITE_DIR || path.startsWith(SITE_DIR + sep)) {
    if (existsSync(path) && statSync(path).isFile()) return path;
    const index = join(path, "index.html");
    if (existsSync(index)) return index;
  }
  return join(SITE_DIR, "200.html");
}

if (!existsSync(join(SITE_DIR, "200.html"))) {
  console.error(`✗ no built site in ${SITE_DIR}. Run 'make phone', which builds it first.`);
  process.exit(1);
}

const server = createServer(async (request, response) => {
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.writeHead(405).end();
    return;
  }
  try {
    const { pathname } = new URL(request.url, "http://local");
    if (LOCAL_API[pathname] && existsSync(LOCAL_API[pathname])) {
      response.writeHead(200, { "content-type": "application/json", "cache-control": "no-cache" });
      createReadStream(LOCAL_API[pathname]).pipe(response);
      return;
    }
    if (pathname.startsWith("/img/")) {
      const name = pathname.slice("/img/".length);
      const image = localImage(name);
      if (image) {
        response.writeHead(200, { "content-type": "image/webp", "cache-control": "max-age=3600" });
        createReadStream(image).pipe(response);
      } else {
        response.writeHead(302, { location: `${IMAGE_ORIGIN}/${name}` }).end();
      }
      return;
    }
    if (pathname.startsWith("/api/")) {
      const { status, type, body } = await fromLiveApi(request.url);
      response.writeHead(status, { "content-type": type }).end(body);
      return;
    }
    const file = fileFor(pathname);
    response.writeHead(200, {
      "content-type": TYPES[extname(file)] ?? "application/octet-stream",
      // Hashed names never change; everything else must follow the next build.
      "cache-control": /\/_(nuxt|fonts)\//.test(pathname)
        ? "public, max-age=31536000, immutable"
        : "no-cache",
    });
    createReadStream(file).pipe(response);
  } catch (error) {
    console.error(`✗ ${request.url}: ${error.message}`);
    if (!response.headersSent) response.writeHead(502);
    response.end();
  }
});

server.on("error", (error) => {
  console.error(
    error.code === "EADDRINUSE"
      ? `✗ port ${PORT} is in use. Try 'PORT=3200 make phone'.`
      : `✗ ${error.message}`,
  );
  process.exit(1);
});

server.listen(PORT, "0.0.0.0", () => {
  // Wi-Fi and cable only: a VPN or a container bridge has an address too, and a phone on the
  // home network cannot reach either.
  const addresses = Object.entries(networkInterfaces())
    .filter(([name]) => /^(en|eth|wl|wi-?fi)/i.test(name))
    .flatMap(([, entries]) => entries ?? [])
    .filter((entry) => entry.family === "IPv4" && !entry.internal)
    .map((entry) => `http://${entry.address}:${PORT}`);
  console.log("\nReal cards from the live site, read only. Ctrl-C stops it.\n");
  console.log("  on a phone on the same Wi-Fi:");
  for (const address of addresses) console.log(`    ${address}`);
  if (addresses.length === 0) console.log("    (no network found)");
  console.log(`  on this computer:\n    http://localhost:${PORT}\n`);
});
