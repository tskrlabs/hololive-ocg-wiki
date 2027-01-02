/**
 * `/api/info` and `/api/status` — the two editorial/telemetry artifacts, served from R2.
 *
 * **These are new in Phase 5, and they close a hole Phase 4 left.** `holo-data publish`
 * uploads `info.json` and `holo-data seed` uploads `status.json`, both into the
 * *private* `hololive-ocg-wiki-artifacts` bucket — and until now **nothing could read
 * either one**. Phase 4 built the seven card endpoints and stopped there, so the site
 * had no way to render its own about dialog or its status page.
 *
 * v1 got them from two places D11 exists to kill: `info.json` from
 * `raw.githubusercontent.com/…/main/public/info.json` (a live production dependency on a
 * git URL, which breaks the moment a repo is renamed or made private — this one is
 * private until launch) and `status.json` from a copy committed into `public/`, which
 * was therefore always as stale as the last deploy.
 *
 * Same shape as `filter-options`: fetch the object, stream the bytes through, 404 with a
 * written message when it is absent. The bucket stays private, which is what keeps the
 * 21 MB `cards.json` sitting next to these unreachable.
 */

import { Hono } from "hono";
import type { Context } from "hono";

import type { Env } from "../types.ts";
import {
  failure,
  INFO_TTL,
  LOOK_MISSING_TTL,
  LOOK_TTL,
  NOTICES_TTL,
  STATUS_TTL,
} from "../lib/respond.ts";

export const artifacts = new Hono<{ Bindings: Env }>();

/**
 * Stream one artifact out of R2.
 *
 * Not parsed and re-serialised: the Worker has no reason to look inside, so the bytes R2
 * holds are the bytes the client gets. A missing object is a 404 with a message naming
 * the command that produces it — the realistic cause is a working directory that has not
 * published yet, not a malformed request, and the reader is usually the maintainer.
 */
async function stream(
  c: Context<{ Bindings: Env }>,
  key: string,
  ttl: number,
  hint: string,
): Promise<Response> {
  const object = await c.env.ARTIFACTS.get(key);
  if (!object) return failure(c, 404, `no ${key} published — run \`${hint}\``);

  c.header("Cache-Control", `public, max-age=${ttl}`);
  c.header("Content-Type", "application/json; charset=utf-8");
  return c.body(object.body);
}

/**
 * `/api/info` — the about/disclaimer panel's editorial copy.
 *
 * Committed at `content/info.json` and uploaded by `publish`, so it is reviewed as a
 * diff rather than edited in a dashboard. It deliberately carries **no facts about the
 * card data**: v1's copy embedded "Our database has 2448 cards (June 19, 2026)" in its
 * prose, hand-updated and therefore permanently wrong. The card count comes from
 * `/api/status` instead.
 */
artifacts.get("/info", (c) => stream(c, "info.json", INFO_TTL, "holo-data publish"));

/**
 * `/api/status` — what the last seed actually did.
 *
 * Written by `seed` rather than `publish` (D11), because it describes a *database diff*
 * — knowledge `publish` cannot have. It records D1's own reported `rows_written`, so it
 * is an audit record of the run rather than a restatement of the estimate.
 *
 * The site reads it twice: the status page renders the new/changed lists, and the info
 * dialog takes `counts.total` and `generated_at` from it for the card count and
 * last-updated date.
 */
artifacts.get("/status", (c) =>
  stream(c, "status.json", STATUS_TTL, "holo-data seed --confirm"),
);

/**
 * A list of rules notices, or an empty one when the artifact is absent.
 *
 * Empty rather than a 404: "no notices published" and "no notices exist" are the same
 * answer to a caller, and a site that renders a notices section should not have to treat a
 * 404 as success.
 *
 * Served from R2 rather than D1 for the `filter-options` reason (ADR 0004): a handful of
 * records, the same answer for every user until the next pipeline run, nothing that needs
 * an index. Keeping them out of `cards` also avoids dropping `NOT NULL` from `card_number`
 * and `rarity_code` on a populated table — see `holo_schema.notice`.
 */
async function noticeList(c: Context<{ Bindings: Env }>, key: string): Promise<Response> {
  const object = await c.env.ARTIFACTS.get(key);
  c.header("Cache-Control", `public, max-age=${NOTICES_TTL}`);
  if (!object) return c.json({ generated_at: null, schema_version: 1, notices: [] });

  c.header("Content-Type", "application/json; charset=utf-8");
  return c.body(object.body);
}

/**
 * `/api/notices` — rules notices that are on the official card list **now**.
 *
 * ⚠️ **The length of `notices` is a contract.** An external count adds it to
 * `/api/status`'s `counts.total` and compares the sum with the official list, so it must
 * hold one entry per official entry and never an ended notice. Those are at
 * `/api/notices/past`. Pinned by `tests/notices.test.ts`.
 */
artifacts.get("/notices", (c) => noticeList(c, "notices.json"));

/**
 * `/api/notices/past` — notices the official site has removed (ADR 0015).
 *
 * A separate object as well as a separate path. `/api/notices` streams its object without
 * reading it, so an ended notice inside `notices.json` would reach every caller, whichever
 * version of this Worker was deployed.
 */
artifacts.get("/notices/past", (c) => noticeList(c, "past-notices.json"));

/**
 * What the site knows beyond the cards (ADR 0017), or the empty version of it.
 *
 * Empty rather than a 404, for the reason the notices are: the site draws without any of
 * these, and a card update published by an older pipeline leaves all three out. An error
 * would only teach the client to ignore errors here.
 */
async function optional(
  c: Context<{ Bindings: Env }>,
  key: string,
  empty: Record<string, unknown>,
): Promise<Response> {
  const object = await c.env.ARTIFACTS.get(key);
  c.header("Cache-Control", `public, max-age=${object ? LOOK_TTL : LOOK_MISSING_TTL}`);
  if (!object) return c.json({ schema_version: 1, ...empty });

  c.header("Content-Type", "application/json; charset=utf-8");
  return c.body(object.body);
}

/** `/api/spotlight`: the newest set, the copy limits that are not 4, the depth art. */
artifacts.get("/spotlight", (c) =>
  optional(c, "spotlight.json", { generated_at: null, copy_limits: {}, depth: {} }),
);

/** `/api/card-tints`: two colours per card. Large, so the site asks for it on its own. */
artifacts.get("/card-tints", (c) =>
  optional(c, "card-tints.json", { generated_at: null, tints: {} }),
);

/** `/api/updates`: what each card update changed, newest first. */
artifacts.get("/updates", (c) => optional(c, "updates.json", { updates: [] }));
