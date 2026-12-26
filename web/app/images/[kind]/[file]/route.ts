import { getCloudflareContext } from "@opennextjs/cloudflare";
import { env } from "@/lib/db";
// Only images of matches that are currently shown are served, even if an old file is still in the bucket.
// Served images are kept in Cloudflare's edge cache for a day, so repeated views do not read the bucket again.
export async function GET(req: Request, { params }: { params: Promise<{ kind: string; file: string }> }) {
  const { kind, file } = await params, key = /^([0-9a-f]{24})\.webp$/.exec(file)?.[1];
  if (!key || (kind !== "full" && kind !== "thumb")) return new Response("Not found", { status: 404 });
  const headers = { "Content-Type": "image/webp", "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff", ETag: `"${key}"` };
  if (req.headers.get("if-none-match")?.includes(key)) return new Response(null, { status: 304, headers });
  const cache = (globalThis.caches as unknown as { default?: Cache } | undefined)?.default, url = new URL(req.url), id = `${url.origin}/images/${kind}/${key}.webp`;
  const hit = cache && (await cache.match(id));
  if (hit) return hit;
  const { DB, BUCKET } = await env();
  if (!(await DB.prepare("SELECT 1 ok FROM images WHERE key=?").bind(key).first())) return new Response("Not found", { status: 404 });
  const o = await BUCKET.get(`${kind}/${key}.webp`);
  if (!o) return new Response("Not found", { status: 404 });
  const res = new Response(o.body, { headers });
  if (cache) (await getCloudflareContext({ async: true })).ctx.waitUntil(cache.put(id, res.clone()));
  return res;
}
