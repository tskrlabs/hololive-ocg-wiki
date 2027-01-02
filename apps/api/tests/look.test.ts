/** The optional files behind the site's look (ADR 0017): served as published, or empty. */
import { strict as assert } from "node:assert";
import { test } from "node:test";

import { artifacts } from "../src/routes/artifacts.ts";

const env = (objects: Record<string, unknown>) =>
  ({
    ARTIFACTS: {
      get: async (key: string) =>
        key in objects ? { body: new Response(JSON.stringify(objects[key])).body } : null,
    },
  }) as never;

for (const [path, key, empty] of [
  ["/spotlight", "spotlight.json", { copy_limits: {}, depth: {} }],
  ["/card-tints", "card-tints.json", { tints: {} }],
  ["/updates", "updates.json", { updates: [] }],
] as const) {
  test(`${path} streams ${key}`, async () => {
    const response = await artifacts.request(path, {}, env({ [key]: { marker: 1 } }));
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { marker: 1 });
  });

  test(`${path} is empty, not an error, before the first publish`, async () => {
    const response = await artifacts.request(path, {}, env({}));
    assert.equal(response.status, 200);
    const body = (await response.json()) as Record<string, unknown>;
    for (const [name, value] of Object.entries(empty)) assert.deepEqual(body[name], value);
    // Kept briefly, so a first publish is not hidden for an hour.
    assert.equal(response.headers.get("cache-control"), "public, max-age=300");
  });
}
