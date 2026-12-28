/**
 * The rules-notice endpoints.
 *
 * `/api/notices` has a consumer outside this repo: a count that compares the official list
 * with `/api/status`'s `counts.total` plus the length of `notices`. An ended notice in that
 * list, or a missing current one, makes the two disagree for no reason.
 */

import { strict as assert } from "node:assert";
import { test } from "node:test";

// The route module, not the app: `index.ts` reaches code Node cannot strip types from.
import { artifacts } from "../src/routes/artifacts.ts";

type Body = { notices: Record<string, unknown>[] };

/** An R2 bucket holding exactly these objects. */
function env(objects: Record<string, unknown>) {
  return {
    ALLOWED_ORIGINS: "",
    ARTIFACTS: {
      get: async (key: string) =>
        key in objects ? { body: new Response(JSON.stringify(objects[key])).body } : null,
    },
  } as never;
}

const envelope = { generated_at: "2026-12-28T00:00:00Z", schema_version: 1 };
const listed = (id: string) => ({ id, image_key: `sele/${id}`, translations: { ja: { name: "x" } } });
const ended = { key: "old", image_key: "sele/old", ended_on: "2026-11-18" };

async function get(path: string, objects: Record<string, unknown>): Promise<Body> {
  const response = await artifacts.request(path, {}, env(objects));
  assert.equal(response.status, 200);
  return (await response.json()) as Body;
}

const published = {
  "notices.json": { ...envelope, notices: [listed("3331"), listed("3400")] },
  "past-notices.json": { ...envelope, notices: [ended] },
};

test("`notices` holds one entry per official entry, and nothing ended", async () => {
  const { notices } = await get("/notices", published);
  assert.deepEqual(notices.map((n) => n.id), ["3331", "3400"]);
  assert.ok(notices.every((n) => !("ended_on" in n)));
});

test("ended notices have their own endpoint", async () => {
  const { notices } = await get("/notices/past", published);
  assert.deepEqual(notices.map((n) => n.key), ["old"]);
});

test("the file published before the archive existed still works", async () => {
  const objects = { "notices.json": { ...envelope, notices: [listed("3331")] } };
  assert.equal((await get("/notices", objects)).notices.length, 1);
  assert.deepEqual((await get("/notices/past", objects)).notices, []);
});

test("an unpublished bucket is an empty list, not an error", async () => {
  assert.deepEqual((await get("/notices", {})).notices, []);
});
