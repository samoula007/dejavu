// Loads data/site.sql and the images into the local copies of D1 and R2 that Wrangler keeps in .wrangler/.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { getPlatformProxy } from "wrangler";

const r = spawnSync("npx", ["wrangler", "d1", "execute", "DB", "--local", "--yes", "--file", "data/site.sql"], { encoding: "utf8", maxBuffer: 2 ** 28, env: { ...process.env, CI: "1" } });
if (r.status !== 0) { console.error(r.error ?? "", r.stdout.slice(-3000), r.stderr); process.exit(1); }

const { env, dispose } = await getPlatformProxy<{ BUCKET: R2Like }>();
interface R2Like {
  list(o: { cursor?: string; limit?: number }): Promise<{ objects: { key: string }[]; truncated: boolean; cursor?: string }>;
  put(key: string, v: Uint8Array, o: { httpMetadata: { contentType: string } }): Promise<unknown>;
  delete(keys: string[]): Promise<void>;
}
const wanted = new Map((JSON.parse(readFileSync("data/images.json", "utf8")) as { key: string; file: string }[]).map((f) => [f.key, f.file]));
const have = new Set<string>();
for (let cursor: string | undefined; ;) {
  const page = await env.BUCKET.list({ limit: 1000, ...(cursor ? { cursor } : {}) });
  for (const o of page.objects) have.add(o.key);
  if (!page.truncated) break;
  cursor = page.cursor;
}
const add = [...wanted].filter(([k]) => !have.has(k)), old = [...have].filter((k) => !wanted.has(k));
let next = 0;
await Promise.all(Array.from({ length: 8 }, async () => {
  for (let i = next++; i < add.length; i = next++) {
    const [key, file] = add[i]!;
    await env.BUCKET.put(key, readFileSync(file), { httpMetadata: { contentType: "image/webp" } });
  }
}));
for (let i = 0; i < old.length; i += 1000) await env.BUCKET.delete(old.slice(i, i + 1000));
await dispose();
console.log(`Local store ready: ${wanted.size.toLocaleString("en-US")} image files (${add.length} added, ${old.length} removed).`);
