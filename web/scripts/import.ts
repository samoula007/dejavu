// Reads the study output (never writes to it), extracts and optimises the images, and stores
// everything in data/import.sqlite and data/images. Run through `npm run import`.
import { createHash } from "node:crypto";
import { createReadStream, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { DatabaseSync } from "node:sqlite";
import sharp from "sharp";
import { parseCsv, readData, toAlterations, toArticle, toTier, wilson, type RawArticle } from "../lib/parse.ts";
import { fillMask, measure } from "../lib/pixels.ts";
import type { Facts, Img, ImportedMatch, Side, Tier } from "../lib/types.ts";

const FORMAT = "v3"; // change when image processing changes, so files are rebuilt
const args = new Map(process.argv.slice(2).map((a) => a.replace(/^--/, "").split("=") as [string, string]));
const source = resolve(args.get("source") ?? process.env.SOURCE_DIR ?? "../detection-run");
const out = resolve(args.get("out") ?? "data");
const run = join(source, "results/full_run");
if (!existsSync(join(run, "review"))) {
  console.error(`No review files in ${run}/review. Pass --source=/path/to/detection-run.`);
  process.exit(1);
}

interface RawMatch {
  id: string; a: string; b: string; a2: string; b2: string; points: [number, number, number, number][];
  cluster: { id: number } | null;
  metrics: { tier: string; agreement: number; blocks_agreeing: number; blocks: number; keypoints: number; overlap_a: number; overlap_b: number; transform: string; rotation: number; scale: number; local_difference: number; inverted: boolean };
  A: RawArticle; B: RawArticle;
  links: { earlier: string; order_known: boolean; months_apart: number | null; shared_authors: string[]; authors_known: boolean; later_cites_earlier: boolean; same_journal: boolean; same_country: boolean };
}

const used = new Set<string>();
const pathOf = (kind: "full" | "thumb", key: string) => join(out, "images", kind, key.slice(0, 2), `${key}.webp`);
const bytesOf = (uri: string) => Buffer.from(uri.slice(uri.indexOf(",") + 1), "base64");
const keyOf = (b: Buffer, variant: string) => createHash("sha256").update(FORMAT).update(variant).update(b).digest("hex").slice(0, 24);
function save(path: string, data: Buffer) {
  mkdirSync(join(path, ".."), { recursive: true });
  writeFileSync(`${path}.part`, data);
  renameSync(`${path}.part`, path);
}
const pending = new Map<string, Promise<void>>();

async function plain(uri: string): Promise<Img> {
  const src = bytesOf(uri), key = keyOf(src, "plain");
  used.add(key);
  const meta = await sharp(src).metadata();
  if (!pending.has(key)) pending.set(key, (async () => {
    if (!existsSync(pathOf("full", key))) save(pathOf("full", key), await sharp(src).webp({ quality: 84, effort: 3 }).toBuffer());
    if (!existsSync(pathOf("thumb", key)))
      save(pathOf("thumb", key), await sharp(src).resize({ width: 360, height: 360, fit: "inside", withoutEnlargement: true }).webp({ quality: 70, effort: 3 }).toBuffer());
  })());
  await pending.get(key);
  return { key, w: meta.width, h: meta.height };
}

/** The warped image: grey filler becomes transparent, and its tone is measured against the fixed image. */
async function warped(fixedUri: string, movingUri: string) {
  const src = bytesOf(movingUri), key = keyOf(src, "warped");
  used.add(key);
  const m = await sharp(src).removeAlpha().toColourspace("srgb").raw().toBuffer({ resolveWithObject: true });
  const { width: w, height: h } = m.info;
  const f = await sharp(bytesOf(fixedUri)).removeAlpha().toColourspace("srgb").resize(w, h, { fit: "fill" }).raw().toBuffer();
  const mask = fillMask(m.data, w, h);
  const { tone, cover } = measure(f, m.data, mask, w, h);
  if (!existsSync(pathOf("full", key))) {
    const rgba = Buffer.alloc(w * h * 4);
    for (let i = 0; i < w * h; i++) {
      rgba[i * 4] = m.data[i * 3]!; rgba[i * 4 + 1] = m.data[i * 3 + 1]!; rgba[i * 4 + 2] = m.data[i * 3 + 2]!;
      rgba[i * 4 + 3] = mask[i] ? 0 : 255;
    }
    save(pathOf("full", key), await sharp(rgba, { raw: { width: w, height: h, channels: 4 } }).webp({ quality: 84, effort: 3 }).toBuffer());
  }
  return { img: { key, w, h } satisfies Img, tone, cover };
}

async function convert(x: RawMatch): Promise<ImportedMatch> {
  const [a, b, a2, w] = await Promise.all([plain(x.a), plain(x.b), plain(x.a2), warped(x.a2, x.b2)]);
  const m = x.metrics, q = x.links, aFirst = q.earlier !== x.B.id;
  const sideA: Side = { article: x.A.id, label: x.A.label ?? "", caption: (x.A.caption ?? "").trim(), img: a, aligned: a2 };
  const sideB: Side = { article: x.B.id, label: x.B.label ?? "", caption: (x.B.caption ?? "").trim(), img: b, aligned: w.img };
  return {
    id: x.id, tier: toTier(m.tier), earlier: aFirst ? sideA : sideB, later: aFirst ? sideB : sideA, moving: aFirst ? "later" : "earlier",
    orderKnown: q.order_known, monthsApart: q.months_apart, sharedAuthors: q.shared_authors, authorsKnown: q.authors_known,
    laterCitesEarlier: q.later_cites_earlier, sameJournal: q.same_journal, sameCountry: q.same_country,
    points: aFirst ? x.points : x.points.map(([xa, ya, xb, yb]) => [xb, yb, xa, ya]),
    alterations: toAlterations(m.transform, m.inverted), transform: m.transform, rotation: m.rotation, scale: m.scale,
    agreement: m.agreement, blocks: m.blocks, blocksAgreeing: m.blocks_agreeing, keypoints: m.keypoints,
    overlapEarlier: aFirst ? m.overlap_a : m.overlap_b, overlapLater: aFirst ? m.overlap_b : m.overlap_a,
    localDifference: m.local_difference, cluster: x.cluster?.id ?? null, tone: w.tone, cover: w.cover,
  };
}

async function readItems(file: string): Promise<RawMatch[]> {
  const lines = createInterface({ input: createReadStream(file, "utf8"), crlfDelay: Infinity });
  for await (const line of lines) {
    const d = readData(line);
    if (d) { lines.close(); return d.items as RawMatch[]; }
  }
  throw new Error(`${file}: no "const DATA=" line`);
}

function readFacts(prepared: number): Facts {
  const json = (p: string) => JSON.parse(readFileSync(join(run, p), "utf8"));
  const s = json("results/summary.json"), v = json("validation/summary_test.json");
  const md = readFileSync(join(run, "validation/summary_test.md"), "utf8");
  const flaggedByTier: Record<Tier, number> = { strong: 0, weaker: 0, layout: 0 };
  let flagged = 0;
  for (const r of parseCsv(readFileSync(join(run, "results/candidate_pairs.csv"), "utf8"))) { flagged++; flaggedByTier[toTier(r.tier!)]++; }
  const negatives = [...md.matchAll(/^\| ([^|]+) \| (\d+) \| (\d+)\/\d+ \(/gm)].map((m) => ({ name: m[1]!, n: Number(m[2]), strong: Number(m[3]) }))
    .filter((r) => !(r.name in v.families) && r.name !== "ALL");
  const sensitivity = Object.entries(v.families as Record<string, { n: number; strong: number; retrieved: number }>)
    .filter(([name]) => name !== "ALL").map(([name, f]) => ({ name, n: f.n, found: f.strong, retrieved: f.retrieved }));
  const n = sensitivity.reduce((t, r) => t + r.n, 0), found = sensitivity.reduce((t, r) => t + r.found, 0), ci = wilson(found, n);
  const selection: Facts["selection"] = {};
  for (const r of parseCsv(readFileSync(join(run, "results/review_selection.csv"), "utf8"))) selection[r.stratum!] = { taken: Number(r.selected), of: Number(r.stratum_size) };
  let blindCheck: Facts["blindCheck"] = null;
  const labels = join(source, "results/fp_analysis/labels.csv");
  if (existsSync(labels)) {
    const l = parseCsv(readFileSync(labels, "utf8")).map((r) => r.label);
    const same = l.filter((x) => x === "same").length, unsure = l.filter((x) => x === "unsure").length, f = l.length - same - unsure;
    const c = wilson(f, l.length);
    blindCheck = { n: l.length, false: f, same, unsure, low: c[0], high: c[1] };
  }
  return {
    articles: s.articles, figures: s.figures.done, images: s.panels.photo, candidatePairs: s.verify.pairs, opened: s.verify.opened,
    flagged, flaggedByTier, prepared, selection, checkedOn: String(s.retractions.checked).slice(0, 10),
    papersPerYear: parseCsv(readFileSync(join(run, "results/annual_denominators.csv"), "utf8")).map((r) => ({ year: Number(r.year), papers: Number(r.frame) })),
    sensitivity, sensitivityAll: { n, found, low: ci[0], high: ci[1] }, negatives, blindCheck,
  };
}

const t0 = Date.now();
mkdirSync(out, { recursive: true });
const tmp = join(out, "import.sqlite.part"), final = join(out, "import.sqlite");
rmSync(tmp, { force: true });
const db = new DatabaseSync(tmp);
db.exec(`PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
CREATE TABLE articles(id TEXT PRIMARY KEY, json TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE matches(id TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE facts(id INTEGER PRIMARY KEY CHECK(id=1), json TEXT NOT NULL);`);
const putArticle = db.prepare("INSERT OR IGNORE INTO articles VALUES(?,?)"), putMatch = db.prepare("INSERT INTO matches VALUES(?,?)");

const files = readdirSync(join(run, "review")).filter((f) => /^review_\d+\.html$/.test(f)).sort();
let total = 0;
for (const f of files) {
  const items = await readItems(join(run, "review", f));
  const results: ImportedMatch[] = new Array(items.length);
  let next = 0;
  await Promise.all(Array.from({ length: 6 }, async () => {
    for (let i = next++; i < items.length; i = next++) {
      const x = items[i]!;
      try { results[i] = await convert(x); } catch (e) { throw new Error(`${f}, match ${x.id}: ${(e as Error).message}`); }
    }
  }));
  db.exec("BEGIN");
  items.forEach((x, i) => {
    for (const r of [x.A, x.B]) { const a = toArticle(r); putArticle.run(a.id, JSON.stringify(a)); }
    putMatch.run(x.id, JSON.stringify(results[i]));
  });
  db.exec("COMMIT");
  pending.clear();
  total += items.length;
  console.log(`${f}  ${total} matches  ${Math.round((Date.now() - t0) / 1000)} s`);
}
db.prepare("INSERT INTO facts VALUES(1,?)").run(JSON.stringify(readFacts(total)));
db.close();
renameSync(tmp, final);

// Drop images that no longer belong to any match.
let kept = 0, dropped = 0, size = 0;
for (const kind of ["full", "thumb"]) for (const d of readdirSync(join(out, "images", kind))) for (const f of readdirSync(join(out, "images", kind, d))) {
  const p = join(out, "images", kind, d, f);
  if (used.has(f.replace(/\.webp$/, ""))) { kept++; size += statSync(p).size; } else { rmSync(p); dropped++; }
}
console.log(`Imported ${total} matches. ${kept} image files, ${Math.round(size / 1e6)} MB${dropped ? `, ${dropped} old files removed` : ""}.`);
