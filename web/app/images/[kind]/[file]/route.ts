import { env } from "@/lib/db";
// Only images of matches that are currently shown are served, even if an old file is still in the bucket.
export async function GET(req: Request, { params }: { params: Promise<{ kind: string; file: string }> }) {
  const { kind, file } = await params, key = /^([0-9a-f]{24})\.webp$/.exec(file)?.[1];
  if (!key || (kind !== "full" && kind !== "thumb")) return new Response("Not found", { status: 404 });
  const { DB, BUCKET } = await env();
  if (!(await DB.prepare("SELECT 1 ok FROM images WHERE key=?").bind(key).first())) return new Response("Not found", { status: 404 });
  const headers = { "Content-Type": "image/webp", "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff", ETag: `"${key}"` };
  if (req.headers.get("if-none-match")?.includes(key)) return new Response(null, { status: 304, headers });
  const o = await BUCKET.get(`${kind}/${key}.webp`);
  return o ? new Response(o.body, { headers }) : new Response("Not found", { status: 404 });
}
