/**
 * `node split-notices.mjs <archive.json> <out-dir>` — the two notice lists the API serves,
 * from the committed archive. Local development only: `holo-data build` writes the
 * published ones, and `pipeline/tests/test_notices.py` checks the two agree.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [archivePath, outDir] = process.argv.slice(2);
const { notices } = JSON.parse(readFileSync(archivePath, "utf8"));
const envelope = { generated_at: "2026-01-01T00:00:00Z", schema_version: 1 };

const current = notices
  .filter((notice) => !notice.ended_on)
  .flatMap(({ key: _key, official_ids: ids, ...rest }) => ids.map((id) => ({ ...rest, id })));
const past = notices
  .filter((notice) => notice.ended_on)
  .sort((a, b) => (a.last_seen < b.last_seen ? 1 : -1));

const write = (name, list) =>
  writeFileSync(join(outDir, name), JSON.stringify({ ...envelope, notices: list }, null, 2));
write("notices.json", current);
write("past-notices.json", past);
