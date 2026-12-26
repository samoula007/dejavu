// Applies content.yaml and the final classification in data/freeze to the imported data, and writes data/site.sql.
import { existsSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { ContentError, parseContent } from "../lib/content.ts";
import { createHash } from "node:crypto";
import { FreezeError, parseFreeze } from "../lib/freeze.ts";
import type { Rights } from "../lib/licences.ts";
import { PART, type Category } from "../lib/parts.ts";
import { buildSite } from "../lib/site-data.ts";
import type { Frame } from "../lib/statistics.ts";
import type { Article, Facts, ImportedMatch } from "../lib/types.ts";

const out = resolve("data"), src = join(out, "import.sqlite");
if (!existsSync(src)) { console.error("No imported data yet. Run: npm run import"); process.exit(1); }
const db = new DatabaseSync(src, { readOnly: true });
const articles = new Map<string, Article>();
for (const r of db.prepare("SELECT json FROM articles").iterate()) { const a = JSON.parse(r.json as string) as Article; articles.set(a.id, a); }
const ids = new Set(db.prepare("SELECT id FROM matches").all().map((r) => r.id as string));
const facts = JSON.parse(db.prepare("SELECT json FROM facts").get()!.json as string) as Facts;
function* matches() { for (const r of db.prepare("SELECT json FROM matches ORDER BY rowid").iterate()) yield JSON.parse(r.json as string) as ImportedMatch; }

try {
  const content = parseContent(readFileSync("content.yaml", "utf8"), { matches: ids, articles: new Set(articles.keys()), licences: new Set([...articles.values()].map((a) => a.license)) });
  // The frozen classification is kept private: set FREEZE_DIR to it (default: ../data/freeze_2026-12-25, then data/freeze).
  const fz = resolve(process.env.FREEZE_DIR ?? (existsSync("../data/freeze_2026-12-25/DejaVu_Final.csv") ? "../data/freeze_2026-12-25" : join(out, "freeze")));
  const file = join(fz, "DejaVu_Final.csv"), sums = join(fz, "SHA256SUMS");
  // Never build a public site without the classification: it decides what is hidden and held back.
  if (!existsSync(file)) throw new FreezeError([`no DejaVu_Final.csv in ${fz}. Set FREEZE_DIR to the private freeze`]);
  let freeze = null;
  if (existsSync(file)) {
    const src = readFileSync(file), wanted = existsSync(sums) ? /^([0-9a-f]{64}) +DejaVu_Final\.csv$/m.exec(readFileSync(sums, "utf8"))?.[1] : undefined;
    if (wanted && createHash("sha256").update(src).digest("hex") !== wanted) throw new FreezeError(["the file differs from its checksum in SHA256SUMS"]);
    freeze = parseFreeze(src.toString("utf8"), ids);
    const manifest = join(fz, "manifest.json");
    if (existsSync(manifest)) freeze.review.frozenOn = String(JSON.parse(readFileSync(manifest, "utf8")).frozen_at ?? "").slice(0, 10);
  }
  // Totals of all case reports searched, for the rates on the statistics page.
  const corpus = join(resolve(process.env.SOURCE_DIR ?? "../detection-run"), "results/full_run/frame.sqlite");
  let frame: Frame | null = null;
  if (existsSync(corpus)) {
    const c = new DatabaseSync(corpus, { readOnly: true }), start = 2018;
    c.exec("CREATE TEMP TABLE wanted(pmcid TEXT PRIMARY KEY)");
    const add = c.prepare("INSERT INTO wanted VALUES(?)");
    for (const id of articles.keys()) add.run(id);
    frame = {
      years: new Map(c.prepare("SELECT year, count(*) n FROM frame GROUP BY 1").all().map((r) => [r.year as number, r.n as number])),
      journals: new Map(c.prepare("SELECT journal, count(*) n FROM frame WHERE year>=? GROUP BY 1").all(start).map((r) => [r.journal as string, r.n as number])),
      article: new Map(c.prepare("SELECT f.pmcid, f.year, f.journal FROM frame f JOIN wanted w ON w.pmcid=f.pmcid").all().map((r) => [r.pmcid as string, { year: r.year as number, journal: r.journal as string }])),
    };
    c.close();
  }
  if (!existsSync("licences.json")) throw new FreezeError(["no licences.json. Run: node --no-warnings scripts/licences.ts"]);
  const rights = JSON.parse(readFileSync("licences.json", "utf8")) as Record<string, Rights>;
  const site = buildSite(matches(), articles, facts, content, new Date().toLocaleDateString("sv-SE"), freeze, frame, rights);
  writeFileSync(join(out, "site.sql"), site.sql.join("\n") + "\n");
  rmSync(join(out, "public.sql"), { force: true });
  const tmp = join(out, "site.sqlite.part");
  rmSync(tmp, { force: true });
  const s = new DatabaseSync(tmp);
  s.exec("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; BEGIN;");
  for (const q of site.sql) s.exec(q);
  s.exec("COMMIT");
  s.close();
  renameSync(tmp, join(out, "site.sqlite"));
  const files = [
    ...[...site.images].map((k) => ({ key: `full/${k}.webp`, file: join(out, "images/full", k.slice(0, 2), `${k}.webp`) })),
    ...[...site.thumbs].map((k) => ({ key: `thumb/${k}.webp`, file: join(out, "images/thumb", k.slice(0, 2), `${k}.webp`) })),
  ];
  writeFileSync(join(out, "images.json"), JSON.stringify(files));
  const n = (v: number) => v.toLocaleString("en-US");
  console.log(`Shown: ${n(site.shown)} matches. Hidden: ${n(site.hidden)}.`);
  for (const [c, v] of Object.entries(site.byPart) as [Category, number][]) console.log(`  ${`${PART[c].name || PART[c].study}`.padEnd(34)} ${n(v).padStart(5)}`);
  console.log(freeze ? `Held back for a further check: ${site.held}.` : "No data/freeze/DejaVu_Final.csv found, so no plate is classified.");
  console.log(`Kept off the site until a person has checked them: ${site.pending.length}.`);
  console.log(`Shown without images because of a licence: ${site.unlicensed}. Shown side by side only (no-derivatives licence): ${site.still}.`);
  console.log(`Shown without images, to protect a patient: ${site.withheld}.`);
  console.log(`Example on the method page: ${site.opener ?? "none"}.`);
} catch (e) {
  if (e instanceof ContentError || e instanceof FreezeError) { console.error(`\n${e.message}\n\nNothing was changed.`); process.exit(1); }
  throw e;
}
