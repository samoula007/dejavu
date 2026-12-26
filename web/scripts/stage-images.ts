// Puts the images listed in data/images.json (only those of shown, non-private plates) into the built site's
// static assets, so Cloudflare serves them from its edge cache without running the Worker. Run after build:worker.
import { existsSync, linkSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

const list = JSON.parse(readFileSync("data/images.json", "utf8")) as { key: string; file: string }[];
const root = resolve(".open-next/assets/images");
if (!existsSync(resolve(".open-next/assets"))) { console.error("No .open-next/assets. Run: npm run build:worker"); process.exit(1); }
rmSync(root, { recursive: true, force: true });
for (const { key, file } of list) {
  if (!/^(full|thumb)\/[0-9a-f]{24}\.webp$/.test(key)) { console.error(`Unexpected image key: ${key}`); process.exit(1); }
  const to = join(root, key);
  mkdirSync(dirname(to), { recursive: true });
  linkSync(file, to);
}
console.log(`${list.length} images staged as static assets.`);
